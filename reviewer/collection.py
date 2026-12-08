"""Collection-level synthesis across all reviewed papers, with validated citations."""
from __future__ import annotations

import json
import time
from pathlib import Path

import anthropic

from .config import Config, cost_usd
from .ingest import SourceIndex
from .schema import COLLECTION_SCHEMA
from .validate import CitationValidator

PROMPT = """You are given the validated review dossiers of several scientific papers that were reviewed independently.
Write the collection-level summary:
- conflicting_findings: findings that disagree across papers (or with each other within the collection), including claims one paper supports and another undermines. If the papers are on unrelated topics, say so in the overview and list only genuine conflicts (an empty list is fine).
- shared_data: studies that use the same cohorts, datasets, samples, assays or analysis pipelines (name them).
- further_evidence_needed: the most important additional data, code or analyses that would settle the claims that could not be assessed or were contradicted.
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
        "claims": [{k: c.get(k) for k in ("id", "claim", "verdict", "confidence", "rationale", "evidence")}
                   for c in d.get("claims", [])],
        "problems": d.get("reporting_gaps", {}).get("problems", []),
        "missing_information": d.get("reporting_gaps", {}).get("missing_information", []),
        "recommendation": d.get("recommendation"),
    }


def summarize_collection(client: anthropic.Anthropic, cfg: Config, results: list[dict],
                         paper_dirs: dict[str, Path], out_root: Path) -> tuple[dict | None, dict, dict]:
    stats = {"cost_usd": 0.0, "seconds": 0.0}
    usable = [r for r in results if r.get("dossier")]
    if not usable:
        return None, {"total": 0, "ok": 0, "corrected": 0, "invalid": 0}, stats
    payload = json.dumps([_compact(r) for r in usable], ensure_ascii=False)
    t0 = time.time()
    with client.messages.stream(
        model=cfg.model,
        max_tokens=16000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": COLLECTION_SCHEMA}},
        messages=[{"role": "user", "content": PROMPT.replace("{language}", cfg.language) + payload}],
    ) as stream:
        resp = stream.get_final_message()
    stats["seconds"] = round(time.time() - t0, 1)
    u = resp.usage
    stats["cost_usd"] = round(cost_usd(cfg.model, {
        "input_tokens": u.input_tokens or 0, "output_tokens": u.output_tokens or 0,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0}), 4)
    text = "".join(b.text for b in resp.content if b.type == "text")
    summary = json.loads(text)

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
