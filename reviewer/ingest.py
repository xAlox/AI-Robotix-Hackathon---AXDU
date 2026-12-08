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
from pathlib import Path

TEXT_EXT = {".md", ".txt", ".csv", ".tsv", ".r", ".rd", ".py", ".json", ".yaml", ".yml",
            ".m", ".sh", ".do", ".sas", ".jl", ".rmd", ".qmd", ".tex", ".bib", ".log", ".html", ""}
SHEET_EXT = {".xlsx", ".xlsm", ".xls"}
PDF_EXT = {".pdf"}
RDATA_EXT = {".rda", ".rdata", ".rds"}
NOTEBOOK_EXT = {".ipynb"}

MAX_TABLE_ROWS = 300_000  # rows kept per sheet/object for search and validation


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

    # ---------- files ----------
    def paper_files(self) -> list[str]:
        out = []
        for p in sorted(self.paper_dir.rglob("*")):
            if p.is_file() and not p.name.startswith("."):
                out.append(p.relative_to(self.paper_dir).as_posix())
        return out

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
        if ext in TEXT_EXT or path.name.upper() in {"DESCRIPTION", "NAMESPACE", "LICENSE", "README"}:
            return "text"
        return "binary"

    # ---------- PDF ----------
    def pdf_pages(self, path: Path) -> list[str]:
        key = str(path)
        if key not in self._pdf:
            import pymupdf
            with pymupdf.open(path) as doc:
                self._pdf[key] = [page.get_text("text") for page in doc]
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
            result = {"__error__": [[f"could not read {path.name}: {exc}"]]}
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
