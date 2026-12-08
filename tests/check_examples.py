#!/usr/bin/env python3
"""Re-check every citation of the example reviews in examples/ against the synthetic papers.

    python tests/make_test_papers.py test_papers
    python tests/check_examples.py test_papers

The example dossiers were produced by review.py from papers built by make_test_papers.py, which is seeded,
so a fresh build gives the same files. Each citation must still be found at its exact page, line or row.
No API key needed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reviewer.ingest import SourceIndex  # noqa: E402
from reviewer.validate import validate_dossier  # noqa: E402


def main() -> int:
    papers = Path(sys.argv[1] if len(sys.argv) > 1 else "test_papers")
    examples = sorted(p for p in (ROOT / "examples").iterdir() if (p / "dossier.json").exists())
    if not examples:
        print("No example dossiers found.")
        return 1
    failed = 0
    for ex in examples:
        src = papers / ex.name
        if not src.is_dir():
            print(f"{ex.name}: paper folder {src} not found (build it with tests/make_test_papers.py)")
            failed += 1
            continue
        index = SourceIndex(src, ex)  # analysis outputs are read from the example folder
        dossier = json.loads((ex / "dossier.json").read_text(encoding="utf-8"))
        report = validate_dossier(dossier, index, drop_invalid=False)
        bad = report.get("corrected", 0) + report.get("invalid", 0)
        print(f"{ex.name}: {report.get('ok', 0)} of {report.get('total', 0)} citations found at their exact address")
        failed += bad > 0 or report.get("total", 0) == 0
    if failed:
        print("FAILED: some example citations no longer match the source files.")
        return 1
    print("OK: every citation of every example review matches the source files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
