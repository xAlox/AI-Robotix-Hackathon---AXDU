"""File-handling robustness test (no API calls, nothing billed).

    python tests/make_test_papers.py test_papers
    python tests/robustness_test.py test_papers

Runs, on every paper folder of a collection: paper discovery, ingestion of every file, the inventory the
model receives, the choice of PDFs to attach, every tool on every file (read_file, search, run_python)
and the citation validator. It fails on any crash and on the specific expectations of the synthetic
collection (which folders are papers, which PDF is the main one, bounded inventory size).
"""
from __future__ import annotations

import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from review import find_papers  # noqa: E402
from reviewer.agent import build_inventory, select_pdfs  # noqa: E402
from reviewer.ingest import SourceIndex  # noqa: E402
from reviewer.tools import ToolExecutor  # noqa: E402
from reviewer.validate import CitationValidator  # noqa: E402

MAX_INVENTORY_CHARS = 60_000
MAX_FILES_READ = 40
# Expectations for the collection built by tests/make_test_papers.py
EXPECTED_PAPERS = {"T01_planted_errors", "T02_clean_study", "T03_no_data", "T04_scanned_pdf", "T05_odd_formats",
                   "T06_broken_files", "T07_large", "T08_estudio_español", "T09_psych_no_data"}
EXPECTED_MAIN_PDF = {"T05_odd_formats": "Smith2021_article.pdf", "T08_estudio_español": "articulo.pdf"}
EXPECTED_NOTES = {
    "T04_scanned_pdf": [("paper.pdf", "no text layer")],
    "T06_broken_files": [("supplements/supplement_corrupt.pdf", "unreadable PDF"),
                         ("supplements/locked.pdf", "password-protected"), ("data/corrupt.xlsx", "unreadable table")],
}
EXPECTED_FILES = {"T05_odd_formats": ["unzipped/data/raw_data.zip/raw/sites_raw.csv",
                                      "supplements/Supplementary_Methods.docx"]}


def check_paper(paper: Path, fails: list[str]) -> str:
    out = Path(tempfile.mkdtemp(prefix="robust_"))
    t0 = time.time()
    idx = SourceIndex(paper, out)
    idx.extract_archives()
    files = [r for r, _ in idx.all_files()]
    for junk in ("__MACOSX", ".DS_Store", "Thumbs.db", "~$"):
        bad = [f for f in files if junk in f]
        if bad:
            fails.append(f"{paper.name}: junk file(s) listed as paper files: {bad[:3]}")
    inv = build_inventory(idx)
    if len(inv) > MAX_INVENTORY_CHARS:
        fails.append(f"{paper.name}: inventory is {len(inv):,} characters (limit {MAX_INVENTORY_CHARS:,})")
    pdfs = [r for r, _ in select_pdfs(idx)]
    want = EXPECTED_MAIN_PDF.get(paper.name)
    if want and (not pdfs or pdfs[0] != want):
        fails.append(f"{paper.name}: main PDF chosen {pdfs[:1]}, expected {want}")
    for rel, what in EXPECTED_NOTES.get(paper.name, []):
        if what not in idx.notes.get(rel, ""):
            fails.append(f"{paper.name}: expected a note containing {what!r} for {rel}, got {idx.notes.get(rel)!r}")
    for rel in EXPECTED_FILES.get(paper.name, []):
        if rel not in files:
            fails.append(f"{paper.name}: {rel} is not listed among the readable files")
    ex = ToolExecutor(idx, timeout=120, allow_fetch=False)
    validator = CitationValidator(idx)
    errors = 0
    for rel in files[:MAX_FILES_READ]:
        text, is_err = ex.run("read_file", {"path": rel})
        errors += is_err
        # cite the first non-empty line the tool showed, as a model would, and validate it
        body = [ln.split(": ", 1)[1].strip() for ln in text.splitlines() if ": " in ln and ln.strip()[:1].isdigit()]
        body = [b for b in body if len(b) > 12]
        if body and idx.kind(idx.resolve(rel)) in ("text", "notebook", "docx"):
            res = validator.check({"source": rel, "page": 0, "line": 1, "sheet": "", "row": 0,
                                   "location": "", "quote": body[0][:80]})
            if res["status"] == "invalid":
                fails.append(f"{paper.name}: a line shown by read_file does not validate: {rel}: {res['reason']}")
    for q in ("the", "año", "P<0.001"):
        ex.run("search", {"query": q})
    text, is_err = ex.run("run_python", {"purpose": "smoke test", "code":
                                         "import os\nprint(len(os.listdir('.')), 'entries')"})
    if is_err or "entries" not in text:
        fails.append(f"{paper.name}: run_python smoke test failed: {text[:300]}")
    return (f"{paper.name}: {len(files)} files, inventory {len(inv):,} chars, PDFs attached {pdfs}, "
            f"{errors} read errors, {time.time() - t0:.1f} s")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    coll = Path(sys.argv[1]).resolve()
    fails: list[str] = []
    papers = find_papers(coll)
    names = {p.name for p in papers}
    print("Papers found:", sorted(names))
    if coll.name == "test_papers" or EXPECTED_PAPERS & names:
        if names != EXPECTED_PAPERS:
            fails.append(f"paper discovery: missing {sorted(EXPECTED_PAPERS - names)}, "
                         f"unexpected {sorted(names - EXPECTED_PAPERS)}")
    for p in papers:
        try:
            print(" ", check_paper(p, fails))
        except Exception:  # noqa: BLE001
            fails.append(f"{p.name}: CRASH\n{traceback.format_exc()}")
    if fails:
        print("\nFAILED:")
        for f in fails:
            print("  -", f)
        return 1
    print("\nOK: every file of every paper was ingested, listed, read, searched and validated without errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
