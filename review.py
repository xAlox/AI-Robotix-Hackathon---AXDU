#!/usr/bin/env python3
"""Review one paper folder or a whole collection with a single command.

    python review.py path/to/collection            # every paper sub-folder (with a PDF or README)
    python review.py path/to/collection/01_paper   # one paper
    python review.py path --out outputs --model claude-opus-5-5 --effort medium --workers 2

Outputs (per paper): outputs/<paper_id>/dossier.md, dossier.json, validation.json, analysis/step_NN.py|.out.txt
Collection:          outputs/collection_summary.md, collection_summary.json, run_report.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from reviewer.config import DEFAULT_MODELS, Config, load_dotenv  # noqa: E402


# Sub-folders with these names are parts of one paper (data, supplements, code...), not separate papers.
PART_DIR = re.compile(r"^(data|datos|dataset|supp|si$|si[_\- ]|code|codigo|scripts?|src|fig|tab|raw|docs?|materials?|"
                      r"appendi|analysis|results|notebooks?|extended|source|other|misc|extra)", re.IGNORECASE)


def _has_pdf(d: Path, top_only: bool = False) -> bool:
    from reviewer.ingest import is_junk
    files = d.iterdir() if top_only else d.rglob("*.pdf")
    return any(p.is_file() and p.suffix.lower() == ".pdf" and not is_junk(p.relative_to(d).as_posix())
               for p in files)


def _looks_like_paper(d: Path) -> bool:
    return _has_pdf(d) or any((d / n).is_file() for n in ("README.md", "README.txt", "readme.md", "README"))


def find_papers(path: Path, skipped: list[str] | None = None) -> list[Path]:
    """A collection (one sub-folder per paper) or a single paper folder. Junk folders (__MACOSX, hidden),
    loose files at the collection root and folders with neither a PDF nor a README are not papers."""
    from reviewer.ingest import is_junk
    path = path.resolve()
    if path.is_file():
        return [path.parent] if path.suffix.lower() == ".pdf" else []
    subdirs = [d for d in sorted(path.iterdir()) if d.is_dir() and not is_junk(d.name + "/x")]
    cands = [d for d in subdirs if not PART_DIR.match(d.name) and _looks_like_paper(d)]
    single = _has_pdf(path, top_only=True)
    # A paper folder may contain a sub-folder with PDFs; a collection root may contain a loose PDF.
    if cands and (not single or len(cands) >= 2):
        if skipped is not None:
            skipped += [d.name for d in subdirs if d not in cands]
        return cands
    if single or _has_pdf(path):
        return [path]
    # one more level down (e.g. an extracted ZIP with a top-level folder)
    papers: list[Path] = []
    for d in subdirs:
        papers += find_papers(d, skipped) if d.is_dir() and not _has_pdf(d, top_only=True) else []
    return papers


def _saved_result(out_dir: Path) -> dict:
    """A paper's result as review.py wrote it (dossier, citation check, run statistics)."""
    def load(name: str) -> dict:
        f = out_dir / name
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    log = load("run_log.json")
    return {"paper_id": out_dir.name, "dossier": load("dossier.json") or None, "validation": load("validation.json"),
            "stats": log.get("stats", {}), "error": log.get("error")}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(description="Evidence-traced scientific paper reviewer")
    ap.add_argument("path", help="A paper folder (contains paper.pdf) or a collection of paper folders")
    ap.add_argument("--out", default="outputs", help="Output folder (default: outputs)")
    ap.add_argument("--provider", default=os.environ.get("REVIEW_PROVIDER", "auto"), choices=["auto", "gemini", "claude"],
                    help="auto = Gemini if GEMINI_API_KEY/GOOGLE_API_KEY is set, else Claude")
    ap.add_argument("--model", default=os.environ.get("REVIEW_MODEL"),
                    help=f"Model ID (default: {DEFAULT_MODELS['gemini']} for Gemini, {DEFAULT_MODELS['claude']} for Claude)")
    ap.add_argument("--effort", default=os.environ.get("REVIEW_EFFORT", "medium"),
                    choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-turns", type=int, default=24, help="Maximum tool-using turns per paper")
    ap.add_argument("--workers", type=int, default=3, help="Papers reviewed in parallel")
    ap.add_argument("--language", default="English", help="Language of the dossiers (e.g. English, Spanish)")
    ap.add_argument("--no-fetch", action="store_true", help="Do not download resources cited by the paper")
    ap.add_argument("--no-summary", action="store_true", help="Skip the collection summary")
    ap.add_argument("--summary-only", action="store_true",
                    help="Review nothing: write the collection summary from the dossiers already in --out")
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    load_dotenv(Path.cwd() / ".env")
    has_gemini = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    has_claude = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    provider = args.provider
    if provider == "auto":
        provider = "gemini" if has_gemini or not has_claude else "claude"
    if provider == "gemini" and not has_gemini:
        print("No Gemini key found. Set GEMINI_API_KEY (environment or .env next to review.py), "
              "or use --provider claude with ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2
    if provider == "claude" and not has_claude:
        print("No Anthropic key found. Set ANTHROPIC_API_KEY (environment or .env next to review.py).", file=sys.stderr)
        return 2

    from reviewer.agent import PaperReviewer
    from reviewer.backends import make_backend
    from reviewer.collection import summarize_collection
    from reviewer.render import collection_markdown, dossier_markdown

    if not Path(args.path).exists():
        print(f"Path not found: {args.path}", file=sys.stderr)
        return 1
    skipped: list[str] = []
    papers = find_papers(Path(args.path), skipped)
    if not papers:
        print(f"No paper folders (with a PDF or a README) found under {args.path}", file=sys.stderr)
        return 1
    if skipped:
        print(f"Not reviewed (no PDF or README, or a data/supplement folder): {', '.join(skipped)}")
    out_root = Path(args.out).resolve()
    if args.summary_only:
        done = [p for p in papers if (out_root / p.name / "dossier.json").is_file()]
        if len(done) < 2:
            print(f"--summary-only needs the dossiers of at least two of these papers in {out_root}.", file=sys.stderr)
            return 1
        if len(done) < len(papers):
            print(f"No dossier in {out_root} for: {', '.join(p.name for p in papers if p not in done)}")
        papers = done
    for p in papers:
        if out_root == p or p in out_root.parents:
            print(f"The output folder {out_root} must be outside the paper folder {p}.", file=sys.stderr)
            return 2
    names = [p.name for p in papers]
    if len(set(names)) != len(names):
        print("Two paper folders have the same name; their outputs would collide. Rename one.", file=sys.stderr)
        return 2
    out_root.mkdir(parents=True, exist_ok=True)
    cfg = Config(provider=provider, model=args.model or DEFAULT_MODELS[provider], effort=args.effort,
                 max_turns=args.max_turns, allow_fetch=not args.no_fetch, language=args.language)
    lock = threading.Lock()

    print(f"{'Summarizing' if args.summary_only else 'Reviewing'} {len(papers)} paper(s) with {cfg.provider}:"
          f"{cfg.model} (effort {cfg.effort}) -> {out_root}")
    t_start = time.time()

    def run_one(paper: Path) -> dict:
        def log(msg: str) -> None:
            with lock:
                print(f"[{paper.name[:28]}] {msg}", flush=True)
        log("start")
        out_dir = out_root / paper.name
        result = PaperReviewer(make_backend(cfg, log), cfg, log=log).review(paper, out_dir)
        (out_dir / "dossier.json").write_text(json.dumps(result.get("dossier"), indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(result.get("validation"), indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "run_log.json").write_text(json.dumps({k: result[k] for k in ("paper_id", "error", "stats", "tool_log")},
                                                         indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        (out_dir / "dossier.md").write_text(dossier_markdown(result), encoding="utf-8")
        st = result["stats"]
        log(f"done in {st['wall_seconds']} s, est. ${st['cost_usd']:.2f}"
            + (f" - ERROR {result['error']}" if result.get("error") else ""))
        return result

    if args.summary_only:
        results = [_saved_result(out_root / p.name) for p in papers]
    elif args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(run_one, papers))
    else:
        results = [run_one(p) for p in papers]

    summary, sum_report, sum_stats = None, None, {"cost_usd": 0.0, "seconds": 0.0}
    if not args.no_summary and len(results) > 1:
        print("Writing collection summary...")
        try:
            summary, sum_report, sum_stats = summarize_collection(
                make_backend(cfg), cfg, results, {p.name: p for p in papers}, out_root)
        except Exception as exc:  # noqa: BLE001
            print(f"Collection summary failed: {exc}", file=sys.stderr)
        (out_root / "collection_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_root / "collection_summary.md").write_text(collection_markdown(summary, results, sum_report), encoding="utf-8")

    total = time.time() - t_start
    if args.summary_only:   # the papers' own run_report.json stays as it was
        print(f"Collection summary written in {total:.0f} s, est. ${sum_stats['cost_usd']:.2f}. See {out_root}")
        return 0 if summary else 1
    report = {
        "provider": cfg.provider, "model": cfg.model, "effort": cfg.effort, "papers": len(results),
        "cost_note": "estimated at paid list prices; the Gemini free tier costs nothing",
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
