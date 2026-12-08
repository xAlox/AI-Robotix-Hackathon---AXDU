"""Read every file in a paper folder into addressable units (PDF pages, text lines, table rows).

Each unit has a stable address that citations can point to:
  PDF          -> (path, page)            page = 1-based PDF page index
  text / code  -> (path, line)            line = 1-based line number
  spreadsheet  -> (path, sheet, row)      row  = 1-based spreadsheet row (header is row 1)
  R data       -> (path, object, row)     row  = 1-based data row (column header is row 1)
"""
from __future__ import annotations

import json
import math
import re
import shutil
import tarfile
import zipfile
from pathlib import Path

TEXT_EXT = {".md", ".txt", ".csv", ".tsv", ".r", ".rd", ".py", ".json", ".yaml", ".yml",
            ".m", ".sh", ".do", ".sas", ".jl", ".rmd", ".qmd", ".tex", ".bib", ".log", ".html", ".htm",
            ".xml", ".sql", ".stan", ".ini", ".cfg", ".toml", ".csl", ""}
SHEET_EXT = {".xlsx", ".xlsm", ".xls"}
PDF_EXT = {".pdf"}
RDATA_EXT = {".rda", ".rdata", ".rds"}
NOTEBOOK_EXT = {".ipynb"}
DOCX_EXT = {".docx"}
ARCHIVE_SUFFIXES = (".zip", ".tar", ".tar.gz", ".tgz")

MAX_TABLE_ROWS = 300_000  # rows kept per sheet/object for search and validation
MAX_ARCHIVE_BYTES = 500_000_000   # uncompressed size extracted per archive
MAX_ARCHIVE_MEMBERS = 5_000
EXTRACT_DIR = "unzipped"          # archives are extracted under <out_dir>/unzipped/<archive path>/

# Files and folders that are never part of a paper: OS and editor artefacts, archive-tool leftovers.
JUNK_DIRS = {"__macosx", "__pycache__", ".git", ".ipynb_checkpoints", ".svn", ".idea", ".vscode"}
JUNK_FILES = {"thumbs.db", "desktop.ini", ".ds_store", "icon\r"}


def is_junk(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    if any(p.startswith(".") or p.lower() in JUNK_DIRS for p in parts[:-1]):
        return True
    name = parts[-1]
    return name.startswith((".", "~$")) or name.lower() in JUNK_FILES


def _docx_paragraphs(path: Path) -> list[str]:
    """Paragraph text of a .docx (one line per paragraph), read from its XML without extra libraries."""
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    out = []
    for para in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        text = "".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", para))
        text = (text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", '"').replace("&apos;", "'"))
        if text.strip():
            out.append(text)
    return out


def fmt_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if math.isnan(v):
            return "NA"
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return format(v, ".10g")
    return str(v).strip()


class SourceIndex:
    """Lazy, cached access to the contents of one paper folder (plus the run's own outputs)."""

    def __init__(self, paper_dir: Path, out_dir: Path):
        self.paper_dir = paper_dir.resolve()
        self.out_dir = out_dir.resolve()
        self._pdf: dict[str, list[str]] = {}
        self._lines: dict[str, list[str]] = {}
        self._tables: dict[str, dict[str, list[str]]] = {}
        self._table_cells: dict[str, dict[str, list[list[str]]]] = {}
        self.notes: dict[str, str] = {}   # rel path -> problem reading it (shown in the inventory)
        self._files: list[str] | None = None

    # ---------- files ----------
    def paper_files(self) -> list[str]:
        if self._files is None:
            out = []
            for p in sorted(self.paper_dir.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(self.paper_dir).as_posix()
                    if not is_junk(rel):
                        out.append(rel)
            self._files = out
        return self._files

    def extracted_files(self) -> list[str]:
        """Files extracted from archives, as paths relative to the output folder (unzipped/...)."""
        base = self.out_dir / EXTRACT_DIR
        if not base.is_dir():
            return []
        return [p.relative_to(self.out_dir).as_posix() for p in sorted(base.rglob("*"))
                if p.is_file() and not is_junk(p.relative_to(base).as_posix())]

    def all_files(self) -> list[tuple[str, Path]]:
        """(citable path, absolute path) for every paper file and every file extracted from an archive."""
        return ([(r, self.paper_dir / r) for r in self.paper_files()]
                + [(r, self.out_dir / r) for r in self.extracted_files()])

    def extract_archives(self) -> list[str]:
        """Extract .zip/.tar(.gz) archives of the paper folder into <out_dir>/unzipped/<archive path>/ so that
        their contents can be read, searched and cited. Size, member-count and path-traversal limits apply."""
        done = []
        for rel in self.paper_files():
            if not rel.lower().endswith(ARCHIVE_SUFFIXES):
                continue
            src, dest = self.paper_dir / rel, self.out_dir / EXTRACT_DIR / rel
            shutil.rmtree(dest, ignore_errors=True)
            try:
                if rel.lower().endswith(".zip"):
                    with zipfile.ZipFile(src) as z:
                        infos = [i for i in z.infolist() if not i.is_dir() and not is_junk(i.filename)]
                        if len(infos) > MAX_ARCHIVE_MEMBERS or sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
                            self.notes[rel] = "archive too large to extract automatically; use run_python"
                            continue
                        root = dest.resolve()
                        for i in infos:
                            target = (dest / i.filename).resolve()
                            if root not in target.parents:
                                continue  # path traversal
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with z.open(i) as fin, open(target, "wb") as fout:
                                shutil.copyfileobj(fin, fout)
                else:
                    with tarfile.open(src) as t:
                        members = [m for m in t.getmembers() if m.isfile() and not is_junk(m.name)]
                        if len(members) > MAX_ARCHIVE_MEMBERS or sum(m.size for m in members) > MAX_ARCHIVE_BYTES:
                            self.notes[rel] = "archive too large to extract automatically; use run_python"
                            continue
                        dest.mkdir(parents=True, exist_ok=True)
                        t.extractall(dest, members=members, filter="data")
                done.append(rel)
            except Exception as exc:  # noqa: BLE001
                self.notes[rel] = f"could not be extracted ({type(exc).__name__}: {exc})"
        return done

    def resolve(self, rel: str) -> Path | None:
        rel = (rel or "").strip().strip("/").replace("\\", "/")
        if not rel:
            return None
        for root in (self.paper_dir, self.out_dir):
            cand = (root / rel).resolve()
            if cand.is_file() and (cand == root or root in cand.parents):
                return cand
        # tolerate a leading paper-folder name, e.g. "01_Meigs/paper.pdf"
        parts = rel.split("/", 1)
        if len(parts) == 2 and parts[0] == self.paper_dir.name:
            return self.resolve(parts[1])
        return None

    def rel(self, path: Path) -> str:
        path = path.resolve()
        for root in (self.paper_dir, self.out_dir):
            if root in path.parents:
                return path.relative_to(root).as_posix()
        return path.name

    @staticmethod
    def kind(path: Path) -> str:
        ext = path.suffix.lower()
        if ext in PDF_EXT:
            return "pdf"
        if ext in SHEET_EXT:
            return "sheet"
        if ext in RDATA_EXT:
            return "rdata"
        if ext in NOTEBOOK_EXT:
            return "notebook"
        if ext in DOCX_EXT:
            return "docx"
        if ext in TEXT_EXT or path.name.upper() in {"DESCRIPTION", "NAMESPACE", "LICENSE", "README"}:
            return "text"
        return "binary"

    # ---------- PDF ----------
    def pdf_pages(self, path: Path) -> list[str]:
        """Text of each page. Unreadable or password-protected PDFs give [] and a note; scanned PDFs give
        empty pages and a note."""
        key = str(path)
        if key not in self._pdf:
            import pymupdf
            pages: list[str] = []
            try:
                with pymupdf.open(path) as doc:
                    if doc.needs_pass and not doc.authenticate(""):
                        self.notes[self.rel(path)] = "password-protected PDF: cannot be read"
                    else:
                        pages = [page.get_text("text") for page in doc]
            except Exception as exc:  # noqa: BLE001
                self.notes[self.rel(path)] = f"unreadable PDF ({type(exc).__name__}: {exc})"
            if pages and not any(p.strip() for p in pages):
                self.notes[self.rel(path)] = ("no text layer (scanned image): its text cannot be quoted or "
                                              "machine-checked; describe what you see and cite the location only")
            self._pdf[key] = pages
        return self._pdf[key]

    # ---------- text ----------
    def text_lines(self, path: Path) -> list[str]:
        key = str(path)
        if key not in self._lines:
            if self.kind(path) == "notebook":
                lines: list[str] = []
                try:
                    nb = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                    for i, cell in enumerate(nb.get("cells", []), 1):
                        lines.append(f"# --- cell {i} ({cell.get('cell_type')}) ---")
                        lines.extend("".join(cell.get("source", [])).splitlines())
                except Exception as exc:  # noqa: BLE001
                    lines = [f"[could not parse notebook: {exc}]"]
                self._lines[key] = lines
            elif self.kind(path) == "docx":
                try:
                    self._lines[key] = _docx_paragraphs(path)
                except Exception as exc:  # noqa: BLE001
                    self.notes[self.rel(path)] = f"unreadable .docx ({type(exc).__name__})"
                    self._lines[key] = []
            else:
                self._lines[key] = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return self._lines[key]

    # ---------- tables (spreadsheets and R data) ----------
    def table_cells(self, path: Path) -> dict[str, list[list[str]]]:
        """{sheet_or_object: [[cell, ...] per row]} with row 1 = header/first row."""
        key = str(path)
        if key in self._table_cells:
            return self._table_cells[key]
        result: dict[str, list[list[str]]] = {}
        kind = self.kind(path)
        try:
            if kind == "sheet" and path.suffix.lower() == ".xls":
                import xlrd
                book = xlrd.open_workbook(str(path))
                for sh in book.sheets():
                    rows = []
                    for r in range(min(sh.nrows, MAX_TABLE_ROWS)):
                        rows.append([fmt_value(v) for v in sh.row_values(r)])
                    result[sh.name] = rows
            elif kind == "sheet":
                import openpyxl
                wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
                for ws in wb.worksheets:
                    rows = []
                    for i, row in enumerate(ws.iter_rows(values_only=True)):
                        if i >= MAX_TABLE_ROWS:
                            break
                        rows.append([fmt_value(v) for v in row])
                    while rows and not any(rows[-1]):
                        rows.pop()
                    result[ws.title] = rows
                wb.close()
            elif kind == "rdata":
                import pyreadr
                objs = pyreadr.read_r(str(path))
                for name, df in objs.items():
                    if df is None:
                        continue
                    df = df.reset_index()
                    rows = [[str(c) for c in df.columns]]
                    for rec in df.head(MAX_TABLE_ROWS).itertuples(index=False):
                        rows.append([fmt_value(v) for v in rec])
                    result[str(name)] = rows
        except Exception as exc:  # noqa: BLE001
            self.notes[self.rel(path)] = f"unreadable table ({type(exc).__name__}: {str(exc)[:120]})"
            result = {}
        self._table_cells[key] = result
        return result

    def table_rows(self, path: Path) -> dict[str, list[str]]:
        key = str(path)
        if key not in self._tables:
            self._tables[key] = {
                name: [" | ".join(c for c in row) for row in rows]
                for name, rows in self.table_cells(path).items()
            }
        return self._tables[key]

    def table_summary(self, path: Path) -> list[tuple[str, int, int]]:
        """(name, n_rows, n_cols) without loading huge files twice."""
        return [(name, len(rows), max((len(r) for r in rows[:50]), default=0))
                for name, rows in self.table_cells(path).items()]
