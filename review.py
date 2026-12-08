#!/usr/bin/env python3
"""Review one paper folder or a whole collection with a single command.

    python review.py path/to/collection            # every sub-folder that contains a PDF
    python review.py path/to/collection/01_paper   # one paper
    python review.py path --out outputs --model claude-opus-5-5 --effort medium --workers 2

Outputs (per paper): outputs/<paper_id>/dossier.md, dossier.json, validation.json, analysis/step_NN.py|.out.txt
Collection:          outputs/collection_summary.md, collection_summary.json, run_report.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from reviewer.config import DEFAULT_MODEL, Config, load_dotenv  # noqa: E402


def find_papers(path: Path) -> list[Path]:
    path = path.resolve()
    if any(p.suffix.lower() == ".pdf" for p in path.iterdir() if p.is_file()):
        return [path]
    papers = [d for d in sorted(path.iterdir())
              if d.is_dir() and not d.name.startswith(".") and any(d.rglob("*.pdf"))]
    if not papers:
        # one more level down (e.g. an extracted ZIP with a top-level folder)
        for d in sorted(path.iterdir()):
            if d.is_dir():
                papers += [s for s in sorted(d.iterdir()) if s.is_dir() and any(s.rglob("*.pdf"))]
    return papers


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(description="Evidence-traced scientific paper reviewer")
    ap.add_argument("path", help="A paper folder (contains paper.pdf) or a collection of paper folders")
    ap.add_argument("--out", default="outputs", help="Output folder (default: outputs)")
    ap.add_argument("--model", default=os.environ.get("REVIEW_MODEL", DEFAULT_MODEL))
    ap.add_argument("--effort", default=os.environ.get("REVIEW_EFFORT", "medium"),
                    choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-turns", type=int, default=24, help="Maximum tool-using turns per paper")
    ap.add_argument("--workers", type=int, default=1, help="Papers reviewed in parallel")
    ap.add_argument("--language", default="English", help="Language of the dossiers (e.g. English, Spanish)")
    ap.add_argument("--no-fetch", action="store_true", help="Do not download resources cited by the paper")
    ap.add_argument("--no-summary", action="store_true", help="Skip the collection summary")
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    load_dotenv(Path.cwd() / ".env")
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        print("No Anthropic credentials found. Set ANTHROPIC_API_KEY in the environment or in a .env file "
              "next to review.py.", file=sys.stderr)
        return 2

    import anthropic  # noqa: E402 - after credentials are loaded

    from reviewer.agent import PaperReviewer
    from reviewer.collection import summarize_collection
    from reviewer.render import collection_markdown, dossier_markdown

    papers = find_papers(Path(args.path))
    if not papers:
        print(f"No paper folders with a PDF found under {args.path}", file=sys.stderr)
        return 1
    out_root = Path(args.out).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    cfg = Config(model=args.model, effort=args.effort, max_turns=args.max_turns,
                 allow_fetch=not args.no_fetch, language=args.language)
    client = anthropic.Anthropic(max_retries=4)
    lock = threading.Lock()

    print(f"Reviewing {len(papers)} paper(s) with {cfg.model} (effort {cfg.effort}) -> {out_root}")
    t_start = time.time()

    def run_one(paper: Path) -> dict:
        def log(msg: str) -> None:
            with lock:
                print(f"[{paper.name[:28]}] {msg}", flush=True)
        log("start")
        out_dir = out_root / paper.name
        result = PaperReviewer(client, cfg, log=log).review(paper, out_dir)
        (out_dir / "dossier.json").write_text(json.dumps(result.get("dossier"), indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(result.get("validation"), indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "run_log.json").write_text(json.dumps({k: result[k] for k in ("paper_id", "error", "stats", "tool_log")},
                                                         indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        (out_dir / "dossier.md").write_text(dossier_markdown(result), encoding="utf-8")
        st = result["stats"]
        log(f"done in {st['wall_seconds']} s, est. ${st['cost_usd']:.2f}"
            + (f" - ERROR {result['error']}" if result.get("error") else ""))
        return result

    if args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(run_one, papers))
    else:
        results = [run_one(p) for p in papers]

    summary, sum_report, sum_stats = None, None, {"cost_usd": 0.0, "seconds": 0.0}
    if not args.no_summary and len(results) > 1:
        print("Writing collection summary...")
        try:
            summary, sum_report, sum_stats = summarize_collection(
                client, cfg, results, {p.name: p for p in papers}, out_root)
        except Exception as exc:  # noqa: BLE001
            print(f"Collection summary failed: {exc}", file=sys.stderr)
        (out_root / "collection_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_root / "collection_summary.md").write_text(collection_markdown(summary, results, sum_report), encoding="utf-8")

    total = time.time() - t_start
    report = {
        "model": cfg.model, "effort": cfg.effort, "papers": len(results),
        "total_wall_seconds": round(total, 1),
        "total_cost_usd": round(sum(r["stats"]["cost_usd"] for r in results) + sum_stats["cost_usd"], 4),
        "per_paper": [{"paper_id": r["paper_id"], "error": r["error"], **{k: r["stats"][k] for k in
                       ("wall_seconds", "cost_usd", "calls", "tool_calls", "models", "usage")},
                       "citations": r.get("validation")} for r in results],
        "collection_summary": sum_stats,
    }
    for p in report["per_paper"]:
        if p["citations"]:
            p["citations"] = {k: v for k, v in p["citations"].items() if k != "issues"}
    (out_root / "run_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"Finished {len(results)} paper(s) in {total:.0f} s, est. ${report['total_cost_usd']:.2f}. See {out_root}")
    return 0 if all(r.get("dossier") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
