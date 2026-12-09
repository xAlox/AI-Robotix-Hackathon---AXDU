"""Collection-level synthesis across all reviewed papers, with validated citations."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .config import Config
from .ingest import SourceIndex
from .schema import COLLECTION_SCHEMA
from .validate import CitationValidator

PROMPT = """You are given the validated review dossiers of several scientific papers that were reviewed independently.
Write the collection-level summary:
- overview: 3-6 sentences on the fields and topics covered, how the papers relate to each other, and the overall state of the evidence (how many claims were verified, contradicted or could not be assessed, and the problems that recur across papers).
- conflicting_findings: findings that disagree across papers, including a claim one paper supports and another undermines, or the same quantity reported differently. If the papers are on unrelated topics, say so in the overview and list only genuine conflicts (an empty list is fine).
- shared_data: only items that involve TWO OR MORE papers of this collection (the same cohorts, datasets, samples, assays, reagents or analysis pipelines). A single paper's own data does not belong here; an empty list is fine.
- further_evidence_needed: one item for each paper that has contradicted claims, claims that cannot be assessed or documented problems, naming the claim IDs and the specific data, code or analyses that would settle them; then any cross-paper items.
Rules: base every statement on the dossiers only. Every item must list the paper_ids it concerns and at least one citation copied EXACTLY (same paper_id, source, page/line/sheet/row and quote) from the dossiers below. Write in {language}. Reply with JSON only.

DOSSIERS:
"""


def _compact(result: dict) -> dict:
    d = result.get("dossier") or {}
    return {
        "paper_id": result["paper_id"],
        "title": d.get("title"),
        "summary": d.get("summary"),
        "datasets": d.get("datasets", []),
        "claims": [{k: c.get(k) for k in ("id", "claim", "claim_source", "verdict", "confidence", "rationale", "evidence")}
                   for c in d.get("claims", [])],
        "problems": d.get("reporting_gaps", {}).get("problems", []),
        "missing_information": d.get("reporting_gaps", {}).get("missing_information", []),
        "recommendation": d.get("recommendation"),
    }


def summarize_collection(backend, cfg: Config, results: list[dict],
                         paper_dirs: dict[str, Path], out_root: Path) -> tuple[dict | None, dict, dict]:
    usable = [r for r in results if r.get("dossier")]
    if not usable:
        return None, {"total": 0, "ok": 0, "corrected": 0, "invalid": 0}, {"cost_usd": 0.0, "seconds": 0.0}
    payload = json.dumps([_compact(r) for r in usable], ensure_ascii=False)
    t0 = time.time()
    call_stats = {"calls": 0, "api_seconds": 0.0, "usage": {}, "cost_usd": 0.0, "models": set()}
    summary = backend.complete_json(PROMPT.replace("{language}", cfg.language) + payload,
                                    COLLECTION_SCHEMA, "low", call_stats)
    stats = {"cost_usd": round(call_stats["cost_usd"], 4), "seconds": round(time.time() - t0, 1)}
    if summary is None:
        raise RuntimeError("the model did not return a parsable collection summary")

    validators = {pid: CitationValidator(SourceIndex(p, out_root / pid)) for pid, p in paper_dirs.items()}
    report = {"total": 0, "ok": 0, "corrected": 0, "invalid": 0}
    for key in ("conflicting_findings", "shared_data", "further_evidence_needed"):
        for item in summary.get(key, []):
            kept = []
            for c in item.get("citations", []):
                report["total"] += 1
                v = validators.get(c.get("paper_id"))
                if v is None:
                    report["invalid"] += 1
                    continue
                res = v.check(c)
                if res["status"] == "invalid":
                    report["invalid"] += 1
                    continue
                report[res["status"]] += 1
                fixed = res["citation"]
                fixed["paper_id"] = c.get("paper_id")
                kept.append(fixed)
            item["citations"] = kept
    return summary, report, stats
