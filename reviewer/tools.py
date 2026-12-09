"""Tools the reviewing model can call. Every result is addressable so it can be cited."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .ingest import SourceIndex

MAX_RESULT_CHARS = 14_000
MAX_FETCH_BYTES = 100_000_000
FETCH_SECONDS = 150   # a download that takes longer is abandoned, so a slow server cannot stall a review

RSCRIPT = shutil.which("Rscript")
R_NOTE = ("R is available: run R code with subprocess.run(['Rscript', path], capture_output=True, text=True)"
          if RSCRIPT else "R is not installed, so re-implement R code in Python")

TOOLS = [
    {
        "name": "read_file",
        "description": (
            "Read a file from the paper folder (or a file you created under analysis/ or fetched/). "
            "PDF: returns the text of pages start..end (1-based PDF page index; default 1-3). "
            "Text/code/CSV: returns numbered lines start..end (default 1-200). "
            "Spreadsheet (.xlsx/.xls) or R data (.rda/.rds): without `sheet` lists sheets/objects with sizes and "
            "previews the first one; with `sheet` returns numbered rows start..end (row 1 = first row, default 1-40). "
            "Quote text exactly as returned here when you cite it."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the paper folder, e.g. 'paper.pdf', 'data/table_1.csv'."},
                "start": {"type": "integer", "description": "First page/line/row (1-based)."},
                "end": {"type": "integer", "description": "Last page/line/row (inclusive)."},
                "sheet": {"type": "string", "description": "Sheet name (spreadsheets) or object name (R data)."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "search",
        "description": (
            "Case-insensitive search across the paper folder and the resources fetched for this paper: PDF pages, "
            "text/code files and spreadsheet rows. "
            "Returns each hit's exact address (file + page, line, or sheet/row) and surrounding text. "
            "Use it to confirm the exact wording and location of anything you intend to cite."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to find (or a regular expression if regex=true)."},
                "path": {"type": "string", "description": "Optional: restrict to one file."},
                "regex": {"type": "boolean", "description": "Treat query as a Python regular expression."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "run_python",
        "description": (
            "Run a self-contained Python 3 script to re-do an analysis (pandas, numpy, scipy, statsmodels, "
            "scikit-learn, lifelines, openpyxl, xlrd, pyreadr, pyarrow (parquet), pyreadstat (.sav/.dta) and h5py "
            f"(.h5/.h5ad) are available; {R_NOTE}). The working directory is the paper folder, so use relative paths "
            "like 'data/x.csv'; files extracted from archives open with their listed path 'unzipped/...'. Nothing "
            "persists between runs, and each run is stopped after a few minutes. Never write into the paper folder: "
            "to run the authors' own code, copy it and its inputs to tempfile.mkdtemp() first. Print every "
            "number you will rely on, with a label. The script and its output are saved as analysis/step_NN.py and "
            "analysis/step_NN.out.txt; cite the output file and quote the printed line as evidence."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "purpose": {"type": "string", "description": "One line: which claim/number this checks."},
                "code": {"type": "string", "description": "Complete Python script."},
            },
            "required": ["purpose", "code"],
        },
    },
    {
        "name": "fetch_cited_resource",
        "description": (
            "Download a public dataset, code file or supplement that the paper itself cites (Rule 5a-ii). Allowed: "
            "URLs that appear in the paper folder (paper text or README); files inside a GitHub repository whose URL "
            "appears there; records the paper cites by accession number or data DOI, on the repository's own site "
            "(the inventory lists them with URLs to start from, e.g. GEO: the record summary "
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=gds&id=200012345&retmode=json and the "
            "files under https://ftp.ncbi.nlm.nih.gov/geo/series/GSE12nnn/GSE12345/matrix/ and .../suppl/; Zenodo "
            "https://zenodo.org/api/records/ID, "
            "figshare https://api.figshare.com/v2/articles/ID, ClinicalTrials.gov "
            "https://clinicaltrials.gov/api/v2/studies/NCT01234567, any data DOI via https://doi.org/DOI); and file "
            "links listed in a record fetched that way. Never use this for reviews, commentaries, corrections, "
            "retractions or re-analyses by other people. Files over 100 MB are refused. The file is saved under "
            "fetched/ for read_file and run_python (use the path printed in the result)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "reason": {"type": "string", "description": "Which claim needs it."},
            },
            "required": ["url", "reason"],
        },
    },
]

BLOCKED_URL_WORDS = ("pubpeer", "retractionwatch", "retraction", "erratum", "correction", "comment", "reply", "publons",
                     "f1000", "peerj.com/reviews", "openreview", "/reviews", "replication", "reanalysis",
                     "re-analysis", "letter-to", "hypothes.is", "scite.ai")


# Public records a paper can cite by identifier instead of URL (Rule 5a-ii names "a dataset accession number").
ACCESSION = re.compile(
    r"\b(GSE\d{3,}|GSM\d{3,}|GDS\d{3,}|GPL\d{2,}"              # GEO
    r"|[SED]R[APRSXZ]\d{5,}|PRJ[NED][A-Z]\d+|SAM[NED][A-Z]?\d{5,}"  # SRA / ENA / DDBJ, BioProject, BioSample
    r"|E-[A-Z]{4}-\d+|S-[A-Z]{4}\d+"                              # ArrayExpress / BioStudies
    r"|EGA[SD]\d{8,}|phs\d{6}"                                    # EGA, dbGaP (controlled access: landing page)
    r"|PXD\d{6}|MTBLS\d+|MSV\d{9}|syn\d{6,}|NCT\d{8}|ISRCTN\d{8})\b", re.IGNORECASE)
# DOIs of data and code repositories (not of articles: a cited article is not a dataset).
DATA_DOI = re.compile(r"\b10\.(?:5281/zenodo\.\d+|6084/m9\.figshare\.[\w.]+|5061/dryad\.\w+|17605/osf\.io/\w+"
                      r"|7910/dvn/\w+|17632/[\w.]+|24433/\w+|15468/[\w.-]+|25386/genetics\.\w+|3886/[\w.]+)",
                      re.IGNORECASE)
# Sites of public data and code repositories; identifiers and derived links are honoured only on these.
DATA_HOSTS = ("ncbi.nlm.nih.gov", "ebi.ac.uk", "ddbj.nig.ac.jp", "zenodo.org", "figshare.com", "datadryad.org",
              "osf.io", "dataverse.harvard.edu", "dataverse.org", "data.mendeley.com", "synapse.org",
              "clinicaltrials.gov", "isrctn.com", "github.com", "githubusercontent.com", "gitlab.com",
              "bitbucket.org", "doi.org", "proteomexchange.org", "massive.ucsd.edu", "icpsr.umich.edu",
              "openicpsr.org", "pangaea.de", "openneuro.org", "physionet.org")


def cited_records(text: str) -> list[str]:
    """Accession numbers and data DOIs found in a text, lower-cased, in order of first appearance."""
    out: list[str] = []
    for m in list(ACCESSION.finditer(text)) + list(DATA_DOI.finditer(text)):
        v = m.group(0).lower().rstrip(".")
        if v not in out:
            out.append(v)
    return out


# GEO accessions -> (Entrez UID offset in db=gds, FTP folder). The GEO web pages answer scripts with a CAPTCHA,
# so records are read through NCBI's machine interfaces: E-utilities for the summary, the FTP site for files.
GEO_KINDS = {"GSE": (200_000_000, "series"), "GPL": (100_000_000, "platforms"), "GSM": (300_000_000, "samples"),
             "GDS": (0, "datasets")}


def _geo_uid(r: str) -> int:
    return GEO_KINDS[r[:3]][0] + int(r[3:])


def record_urls(rec: str) -> list[str]:
    """Where to start fetching a cited record (shown in the inventory)."""
    r = rec.upper()
    if r[:3] in GEO_KINDS:
        folder = GEO_KINDS[r[:3]][1]
        stem = r[:-3] + "nnn" if len(r) > 6 else r[:3] + "nnn"
        base = f"https://ftp.ncbi.nlm.nih.gov/geo/{folder}/{stem}/{r}/"
        urls = [f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=gds&id={_geo_uid(r)}&retmode=json"]
        urls += [base + "matrix/", base + "suppl/"] if r.startswith("GSE") else [base]
        return urls
    if re.match(r"(?:[SED]R[APRSXZ]|PRJ|SAM)", r):
        return [f"https://www.ebi.ac.uk/ena/portal/api/filereport?accession={r}&result=read_run"
                f"&fields=run_accession,fastq_ftp,submitted_ftp"]
    if re.match(r"E-[A-Z]{4}-\d+|S-[A-Z]{4}\d+", r):
        return [f"https://www.ebi.ac.uk/biostudies/api/v1/studies/{r}/info"]
    if r.startswith("PXD"):
        return [f"https://www.ebi.ac.uk/pride/ws/archive/v2/projects/{r}"]
    if r.startswith("MTBLS"):
        return [f"https://www.ebi.ac.uk/metabolights/ws/studies/{r}"]
    if r.startswith("NCT"):
        return [f"https://clinicaltrials.gov/api/v2/studies/{r}"]
    if r.startswith("ISRCTN"):
        return [f"https://www.isrctn.com/{r}"]
    if r.startswith("SYN"):
        return [f"https://www.synapse.org/Synapse:{rec} (often needs an account: if refused, the data cannot be fetched)"]
    if r.startswith(("EGA", "PHS")):
        return [f"(controlled access: {r} cannot be downloaded; cite it as the access route)"]
    if r.startswith("MSV"):
        return [f"https://massive.ucsd.edu/ProteoSAFe/dataset.jsp?accession={r}"]
    m = re.match(r"10\.5281/ZENODO\.(\d+)", r)
    if m:
        return [f"https://zenodo.org/api/records/{m.group(1)}"]
    m = re.match(r"10\.6084/M9\.FIGSHARE\.(\d+)", r)
    if m:
        return [f"https://api.figshare.com/v2/articles/{m.group(1)}"]
    return [f"https://doi.org/{rec}"]


def _record_forms(rec: str) -> list[str]:
    """Substrings that identify the cited record inside a repository URL."""
    forms = [rec]
    if rec[:3].upper() in GEO_KINDS:
        forms.append(f"db=gds&id={_geo_uid(rec.upper())}&")
    m = re.match(r"10\.5281/zenodo\.(\d+)", rec)
    if m:
        forms += [f"zenodo.org/records/{m.group(1)}", f"zenodo.org/record/{m.group(1)}",
                  f"zenodo.org/api/records/{m.group(1)}"]
    m = re.match(r"10\.6084/m9\.figshare\.(\d+)", rec)
    if m:
        forms += [f"/articles/{m.group(1)}", f"figshare.{m.group(1)}"]
    m = re.match(r"10\.17605/osf\.io/(\w+)", rec)
    if m:
        forms += [f"osf.io/{m.group(1)}", f"api.osf.io/v2/nodes/{m.group(1)}"]
    if rec.startswith("syn"):
        forms += [f"synapse:{rec}", f"entity/{rec}"]
    return forms


BOT_CHECK = ("recaptcha", "captcha", "cf-challenge", "challenge-platform", "are you a robot", "verify you are human",
             "unusual traffic")


def _bot_check(data: bytes, ctype: str) -> bool:
    """True when a site answered with a bot check instead of the record (it must not be saved or cited)."""
    if "html" not in ctype.lower():
        return False
    head = data[:20_000].decode("utf-8", "replace").lower()
    return any(w in head for w in BOT_CHECK)


def _on_data_host(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    return any(host == h or host.endswith("." + h) for h in DATA_HOSTS)


def _clip(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[... output truncated at {limit} characters; narrow the range or print less ...]"


class ToolExecutor:
    def __init__(self, index: SourceIndex, timeout: int = 180, allow_fetch: bool = True):
        self.index = index
        self.timeout = timeout
        self.allow_fetch = allow_fetch
        self.step = 0
        self.analysis_dir = index.out_dir / "analysis"
        self.fetch_dir = index.out_dir / "fetched"
        self.log: list[dict] = []
        self._allowed_text: str | None = None
        self._derived: set[str] = set()   # file links listed in records fetched from data repositories

    # ---------------------------------------------------------------- dispatch
    def run(self, name: str, args: dict) -> tuple[str, bool]:
        try:
            if name == "read_file":
                out = self.read_file(args.get("path", ""), args.get("start"), args.get("end"), args.get("sheet"))
            elif name == "search":
                out = self.search(args.get("query", ""), args.get("path"), bool(args.get("regex")))
            elif name == "run_python":
                out = self.run_python(args.get("code", ""), args.get("purpose", ""))
            elif name == "fetch_cited_resource":
                out = self.fetch(args.get("url", ""), args.get("reason", ""))
            else:
                return f"Unknown tool {name}", True
            self.log.append({"tool": name, "args": {k: v for k, v in args.items() if k != "code"}, "ok": True})
            return _clip(out), False
        except Exception as exc:  # noqa: BLE001
            self.log.append({"tool": name, "args": {k: v for k, v in args.items() if k != "code"}, "ok": False,
                             "error": str(exc)})
            return f"Error: {type(exc).__name__}: {exc}", True

    # ---------------------------------------------------------------- read_file
    def read_file(self, rel: str, start=None, end=None, sheet=None) -> str:
        path = self.index.resolve(rel)
        if path is None:
            names = [r for r, _ in self.index.all_files()]
            more = f"\n... and {len(names) - 150} more" if len(names) > 150 else ""
            return f"File not found: {rel!r}. Available files:\n" + "\n".join(names[:150]) + more
        rel = self.index.rel(path)
        kind = self.index.kind(path)
        if kind == "pdf":
            pages = self.index.pdf_pages(path)
            s = max(1, int(start or 1))
            e = min(len(pages), int(end or s + 2))
            parts = [f"{rel}: {len(pages)} pages. Showing PDF pages {s}-{e}."]
            for i in range(s, e + 1):
                parts.append(f"\n===== {rel} | page {i} =====\n{pages[i - 1]}")
            return "\n".join(parts)
        if kind in ("text", "notebook", "docx"):
            lines = self.index.text_lines(path)
            s = max(1, int(start or 1))
            e = min(len(lines), int(end or s + 199))
            body = "\n".join(f"{i:>5}: {lines[i - 1]}" for i in range(s, e + 1))
            return f"{rel}: {len(lines)} lines. Showing lines {s}-{e}.\n{body}"
        if kind in ("sheet", "rdata"):
            cells = self.index.table_cells(path)
            label = "sheet" if kind == "sheet" else "object"
            if not sheet:
                summary = "\n".join(f"- {label} {name!r}: {len(rows)} rows x {max((len(r) for r in rows[:50]), default=0)} cols"
                                    for name, rows in cells.items())
                first = next(iter(cells), None)
                preview = self._rows(rel, first, cells.get(first, []), 1, 15) if first else ""
                return f"{rel} ({kind}).\n{summary}\n\nPreview of first {label}:\n{preview}"
            if sheet not in cells:
                return f"No {label} named {sheet!r} in {rel}. Available: {list(cells)}"
            rows = cells[sheet]
            s = max(1, int(start or 1))
            e = min(len(rows), int(end or s + 39))
            return self._rows(rel, sheet, rows, s, e)
        return f"{rel} is a binary file ({path.suffix}); open it with run_python if a library can read it."

    @staticmethod
    def _rows(rel, sheet, rows, s, e) -> str:
        out = [f"{rel} | {sheet!r}: {len(rows)} rows. Showing rows {s}-{e}."]
        for i in range(s, min(e, len(rows)) + 1):
            out.append(f"row {i}: " + " | ".join(rows[i - 1]))
        return "\n".join(out)

    # ---------------------------------------------------------------- search
    def search(self, query: str, rel: str | None = None, regex: bool = False, max_hits: int = 30) -> str:
        if not query.strip():
            return "Empty query."
        pattern = re.compile(query if regex else re.escape(query), re.IGNORECASE)
        loose = None if regex else re.compile(r"\s*".join(re.escape(ch) for ch in query if not ch.isspace()), re.IGNORECASE)
        if rel:
            path = self.index.resolve(rel)
            if path is None:
                return f"File not found: {rel!r}"
            paths = [path]
        else:   # the paper folder, extracted archives, and the resources fetched for this paper
            paths = [p for _, p in self.index.all_files()]
            if self.fetch_dir.is_dir():
                paths += sorted(f for f in self.fetch_dir.rglob("*") if f.is_file())
        hits: list[str] = []
        for path in paths:
            r = self.index.rel(path)
            kind = self.index.kind(path)
            if kind == "pdf":
                for pno, text in enumerate(self.index.pdf_pages(path), 1):
                    flat = " ".join(text.split())
                    for m in list(pattern.finditer(flat)) or (list(loose.finditer(flat)) if loose else []):
                        a, b = max(0, m.start() - 160), min(len(flat), m.end() + 160)
                        hits.append(f"{r} | page {pno}: ...{flat[a:b]}...")
                        if len(hits) >= max_hits:
                            break
            elif kind in ("text", "notebook", "docx"):
                if rel is None and path.stat().st_size > 8_000_000:
                    continue  # large text files only when searched explicitly
                for lno, line in enumerate(self.index.text_lines(path), 1):
                    if pattern.search(line):
                        hits.append(f"{r} | line {lno}: {line.strip()[:400]}")
                        if len(hits) >= max_hits:
                            break
            elif kind in ("sheet", "rdata"):
                if rel is None and path.stat().st_size > 8_000_000:
                    continue  # large tables only when searched explicitly
                for name, rows in self.index.table_rows(path).items():
                    for rno, row in enumerate(rows, 1):
                        if pattern.search(row):
                            hits.append(f"{r} | {name!r} row {rno}: {row[:400]}")
                            if len(hits) >= max_hits:
                                break
            if len(hits) >= max_hits:
                break
        if not hits:
            return f"No matches for {query!r}." + (" (Files over 8 MB are skipped unless you pass path.)" if rel is None else "")
        return f"{len(hits)} match(es) for {query!r}:\n" + "\n".join(hits[:max_hits])

    # ---------------------------------------------------------------- run_python
    def _local_paths(self, text: str) -> str:
        """Machine-specific paths in warnings and tracebacks become relative, so outputs do not reveal the
        reviewer's folders or user name and read the same on every machine."""
        for path, short in ((self.index.out_dir, ""), (self.index.paper_dir, ""), (Path.home(), "~")):
            for form in (str(path), path.as_posix()):
                if len(form) > 3:
                    text = re.sub(re.escape(form) + r"([\\/])?",
                                  lambda m, s=short: (s + "/" if s else "") if m.group(1) else (s or "."), text,
                                  flags=re.IGNORECASE)
        return text

    def run_python(self, code: str, purpose: str) -> str:
        self.step += 1
        self.analysis_dir.mkdir(parents=True, exist_ok=True)
        stem = f"step_{self.step:02d}"
        script = self.analysis_dir / f"{stem}.py"
        out_file = self.analysis_dir / f"{stem}.out.txt"
        header = (f"# Purpose: {purpose}\n# Run with the paper folder as working directory; paths under fetched/, "
                  "unzipped/ and analysis/ are in this paper's output folder.\n")
        script.write_text(header + code, encoding="utf-8")
        # Fetched resources, extracted archives and earlier outputs live in the output folder. The copy that runs
        # gets their absolute location (unless the paper folder has a folder of that name); the saved script keeps
        # the portable relative paths, so no local path is written into it.
        out = self.index.out_dir.as_posix()
        names = "|".join(n for n in ("fetched", "unzipped", "analysis") if not (self.index.paper_dir / n).exists())
        run_code = re.sub(rf"""(['"])(?:\./)?({names})/""", lambda m: f"{m.group(1)}{out}/{m.group(2)}/", code) \
            if names else code
        runner = self.analysis_dir / f".{stem}.run.py"
        runner.write_text(header + run_code, encoding="utf-8")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", MPLBACKEND="Agg",
                   OUT_DIR=str(self.analysis_dir))
        for secret in [k for k in env if k.endswith("_API_KEY") or k.endswith("_TOKEN")]:
            env.pop(secret, None)
        try:
            proc = subprocess.run([sys.executable, str(runner)], cwd=self.index.paper_dir, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=self.timeout, env=env)
            output = proc.stdout
            if proc.stderr.strip():
                output += "\n[stderr]\n" + proc.stderr[-4000:]
            status = f"exit code {proc.returncode}"
        except subprocess.TimeoutExpired as exc:
            output = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            status = f"timed out after {self.timeout}s"
        finally:
            runner.unlink(missing_ok=True)
        output = self._local_paths(output).rstrip() or "(no output)"
        out_file.write_text(output + "\n", encoding="utf-8")
        lines = output.splitlines()
        numbered = "\n".join(f"{i:>4}: {l}" for i, l in enumerate(lines[:400], 1))
        more = f"\n[... {len(lines) - 400} more lines in the file ...]" if len(lines) > 400 else ""
        return (f"Saved script analysis/{stem}.py; {status}. Output saved as analysis/{stem}.out.txt "
                f"(cite this path with the line number and quote the printed line):\n{numbered}{more}")

    # ---------------------------------------------------------------- fetch
    def _folder_text(self) -> str:
        if self._allowed_text is None:
            chunks = []
            for f in self.index.paper_files():
                p = self.index.paper_dir / f
                k = self.index.kind(p)
                try:
                    if k == "pdf":
                        chunks.extend(self.index.pdf_pages(p))
                    elif k in ("text", "notebook"):
                        chunks.extend(self.index.text_lines(p))
                except Exception:  # noqa: BLE001
                    pass
            self._allowed_text = " ".join(" ".join(chunks).split()).lower()
        return self._allowed_text

    def _url_allowed(self, url: str) -> tuple[bool, str]:
        low = url.lower()
        if any(w in low for w in BLOCKED_URL_WORDS):
            return False, "URL looks like a third-party assessment, correction or comment (Rule 5b)."
        text = self._folder_text()
        bare = re.sub(r"^https?://(www\.)?", "", low).rstrip("/")
        if bare and bare in text:
            return True, "URL appears in the paper folder."
        u = urllib.parse.urlparse(url)
        parts = [p for p in u.path.split("/") if p]
        repo = None
        if u.netloc == "raw.githubusercontent.com" and len(parts) >= 2:
            repo = f"github.com/{parts[0]}/{parts[1]}".lower()
        elif u.netloc == "api.github.com" and len(parts) >= 3 and parts[0] == "repos":
            repo = f"github.com/{parts[1]}/{parts[2]}".lower()
        elif u.netloc in ("github.com", "www.github.com") and len(parts) >= 2:
            repo = f"github.com/{parts[0]}/{parts[1]}".lower()
        if repo and repo in text:
            return True, f"File inside cited repository {repo}."
        if _on_data_host(url):
            plain = urllib.parse.unquote(low)
            for rec in cited_records(text):
                if any(f in plain for f in _record_forms(rec)):
                    return True, f"Record {rec} is cited in the paper folder."
            if low.rstrip("/") in self._derived and not urllib.parse.urlparse(low).netloc.endswith("doi.org"):
                return True, "File listed in a cited record fetched earlier."
        return False, ("Only URLs cited in the paper folder, files inside a cited GitHub repository, and records the "
                       "paper cites by accession number or data DOI (on the repository's own site) may be fetched.")

    def fetch(self, url: str, reason: str) -> str:
        if not self.allow_fetch:
            return "Fetching is disabled for this run (--no-fetch)."
        ok, why = self._url_allowed(url)
        if not ok:
            return f"Refused: {why}"
        self.fetch_dir.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "paper-reviewer/0.1 (research reproducibility)"})
        t0, chunks, size = time.time(), [], 0
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - URL checked above
            ctype = resp.headers.get("Content-Type", "")
            length = int(resp.headers.get("Content-Length") or 0)
            if length > MAX_FETCH_BYTES:
                return f"Refused: file of {length / 1e6:.0f} MB, larger than {MAX_FETCH_BYTES // 1_000_000} MB."
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_FETCH_BYTES:
                    return f"Refused: file larger than {MAX_FETCH_BYTES // 1_000_000} MB."
                if time.time() - t0 > FETCH_SECONDS:
                    total = f" of {length / 1e6:.1f} MB" if length else ""
                    return (f"Not saved: the download was stopped after {FETCH_SECONDS} s ({size / 1e6:.1f} MB"
                            f"{total} received, the server is slow). Use a smaller file or the record's summary, or "
                            "mark the claims that need this file Cannot be assessed, citing where the paper gives it.")
        data = b"".join(chunks)
        segments = [s for s in urllib.parse.urlparse(url).path.split("/") if s]   # a folder URL takes its own name
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", segments[-1] if segments else "download")[:80]
        suffix = Path(name).suffix.lower()
        if "html" in ctype and suffix not in (".html", ".htm"):
            name += ".html"
        elif suffix in ("", ".fcgi", ".cgi", ".php", ".asp", ".aspx", ".jsp", ".pl") or suffix[1:].isdigit():
            # an API answer such as /studies/NCT01234567 or esummary.fcgi: give it a readable extension
            name += ".json" if "json" in ctype else ".xml" if "xml" in ctype else ".txt"
        dest = self.fetch_dir / name
        n = 1
        while dest.exists():
            dest = self.fetch_dir / f"{n}_{name}"
            n += 1
        if _bot_check(data, ctype):
            return ("Not saved: the site answered with a bot check (CAPTCHA) instead of the record. Use the "
                    "machine-readable URLs the inventory lists for this record (an API or FTP address); if there are "
                    "none, report the resource as not retrievable, citing the sentence that gives it.")
        if dest.suffix == ".json" and len(data) < 5_000_000:   # one field per line, so a citation can name the line
            try:
                data = json.dumps(json.loads(data), indent=1, ensure_ascii=False).encode("utf-8")
            except ValueError:
                pass
        dest.write_bytes(data)
        if _on_data_host(url) and len(data) < 20_000_000 and any(t in ctype for t in ("html", "json", "xml", "text")):
            body = data.decode("utf-8", "replace")
            listed = re.findall(r"https?://[^\s\"'<>)\]]+", body)
            listed += [urllib.parse.urljoin(url, h) for h in re.findall(r"href=[\"']([^\"'#]+)", body)]
            self._derived.update(u.lower().rstrip(".,;/") for u in listed if _on_data_host(u))
        return (f"Saved {len(data):,} bytes ({ctype or 'unknown type'}) as fetched/{dest.name} ({why}). "
                f"Read it with read_file path='fetched/{dest.name}', search it, or open it in run_python as "
                f"'fetched/{dest.name}'.")
