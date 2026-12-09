"""Independent methods critique.

Models that review a paper tend to agree with it: they check the numbers and accept the design. So a separate
call, made in parallel with the review and without seeing it, reads the paper text with one job: find the design
and analysis problems that weaken its central conclusions, each with a verbatim quote from the page that shows it.

Every quote is checked against the PDF; problems whose quote cannot be found are dropped. The verified problems are
shown to the reviewer in the audit round, which decides whether each one applies. A "major" problem the final
dossier still does not mention is added to its documented problems, marked as coming from this critique, so the
recommendation guards can take it into account.
"""
from __future__ import annotations

import re
from pathlib import Path

from .ingest import SourceIndex
from .validate import CitationValidator, squash

MAX_PAPER_CHARS = 90_000   # paper text sent to the critic
MAX_PROBLEMS = 8

CATEGORIES = ["selection or spectrum bias", "confounding", "causal language", "sample size or power",
              "multiple testing or selective reporting", "non-independent observations",
              "overfitting or no independent validation", "measurement validity", "missing data or attrition",
              "statistical method", "inconsistent reporting", "other"]

CRITIC_SCHEMA = {
    "type": "object",
    "properties": {
        "problems": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "conclusion": {"type": "string", "description": "The central conclusion of the paper this weakens."},
                "category": {"type": "string", "enum": CATEGORIES},
                "severity": {"type": "string", "enum": ["major", "minor"]},
                "problem": {"type": "string", "description": "What the problem is and why it matters, concretely, "
                                                            "with the numbers involved."},
                "page": {"type": "integer", "description": "1-based page index, as marked in the text."},
                "location": {"type": "string", "description": "Section, table or figure, e.g. 'Methods, Study design'."},
                "quote": {"type": "string", "description": "5-40 words copied exactly from that page that show the problem."},
            },
            "required": ["conclusion", "category", "severity", "problem", "page", "location", "quote"],
            "additionalProperties": False,
        }},
    },
    "required": ["problems"],
    "additionalProperties": False,
}

PROMPT = """{paper}
METHODS CRITIC. You are an expert methodologist. Review the design and analysis of the paper below; you have not seen any other review of it. Read the Methods and Results closely.

List the problems that really weaken a central conclusion of THIS paper. Look in particular for: selection or spectrum bias (who was sampled; cases and controls from different populations; healthy controls only); confounding and causal language for observational results; small samples, especially the smallest subgroup a conclusion rests on; multiple testing and selective reporting; non-independent observations analysed as independent (cells, slices, repeated measures: pseudoreplication); overfitting and models evaluated on the data they were tuned on, without independent validation; measurement validity, missing data and attrition; statistical tests that do not fit the data; numbers that are inconsistent between abstract, text and tables. Adapt to the field: for machine learning, data leakage, baselines, ablations and variance across seeds; for physical sciences, systematic uncertainties and calibration; for economics and social science, identification and robustness.

For each problem give: the conclusion it weakens; the category; the severity ("major" if it could change or invalidate a central conclusion, "minor" if it only limits it); what the problem is and why it matters, with the numbers involved; and ONE quote of 5-40 words copied exactly from the page that shows the problem, with that page's index as marked below.
Rules: only problems that this paper's own text demonstrates; no generic limitations; no outside knowledge about the paper, its authors or later literature. A limitation the authors acknowledge still counts if it weakens a central conclusion. At most {max_problems} problems, the most important first. An empty list is right for a sound study. Reply with JSON only.

PAPER TEXT ({source}; pages marked):
{text}"""


def paper_text(index: SourceIndex, rel: str) -> str:
    pages = index.pdf_pages(index.paper_dir / rel)
    chunks, total = [], 0
    for i, page in enumerate(pages, 1):
        chunk = f"=== page {i} ===\n{page.strip()}"
        if total + len(chunk) > MAX_PAPER_CHARS:
            break
        chunks.append(chunk)
        total += len(chunk)
    return "\n\n".join(chunks) if total > 500 else ""


def run_critic(backend, index: SourceIndex, main_rel: str | None, effort: str, stats: dict) -> list[dict]:
    """Ask for the design problems and keep those whose quote is found on the page (address corrected if needed)."""
    if not main_rel:
        return []
    text = paper_text(index, main_rel)
    if not text:
        return []
    prompt = PROMPT.format(paper=f"Paper ID: {index.paper_dir.name}", max_problems=MAX_PROBLEMS,
                           source=main_rel, text=text)
    answer = backend.complete_json(prompt, CRITIC_SCHEMA, effort, stats) or {}
    validator = CitationValidator(index)
    kept, seen = [], set()
    for p in (answer.get("problems") or [])[:MAX_PROBLEMS]:
        cit = {"source": main_rel, "page": int(p.get("page") or 0), "line": 0, "sheet": "", "row": 0,
               "location": p.get("location", ""), "quote": p.get("quote", "")}
        res = validator.check(cit)
        key = squash(p.get("quote", ""))
        if res["status"] == "invalid" or not key or key in seen:
            continue
        seen.add(key)
        kept.append({**{k: p.get(k, "") for k in ("conclusion", "category", "severity", "problem")},
                     "citation": res["citation"]})
    return kept


def critic_section(critique: list[dict]) -> str:
    if not critique:
        return ""
    lines = []
    for i, p in enumerate(critique, 1):
        c = p["citation"]
        lines.append(f"{i}. [{p['severity']}, {p['category']}] {p['problem']} (weakens: {p['conclusion']}) "
                     f"Evidence: {c['source']} p. {c['page']} ({c['location']}): \"{c['quote']}\"")
    return ("\nF. An independent methods critic read the paper without seeing your review and raised these design or "
            "analysis problems (each quote was verified on its page):\n" + "\n".join(lines) +
            "\nFor each one, decide whether it really applies. If it does, add it to reporting_gaps.problems with that "
            "citation, say which claim it weakens, and adjust the confidence and the recommendation. If it does not "
            "apply, leave it out.")


_WORD = re.compile(r"[a-z]{4,}")
_STOP = {"that", "this", "with", "from", "were", "which", "their", "there", "these", "those", "have", "been", "than",
         "into", "only", "also", "because", "between", "could", "would", "should", "study", "paper", "authors",
         "results", "data", "analysis", "conclusion", "claim", "problem", "about", "they", "does", "more", "most"}


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall((text or "").lower()) if w not in _STOP}


def _covered(problem: dict, findings: list[dict]) -> bool:
    """True if the dossier already documents this problem: same quoted passage, or a similar description."""
    q = squash(problem["citation"]["quote"])
    words = _words(problem["problem"])
    for f in findings:
        for c in f.get("citations", []):
            other = squash(c.get("quote", ""))
            if other and (q in other or other in q):
                return True
        mine = _words(f.get("text", ""))
        if words and mine and len(words & mine) / len(words | mine) >= 0.25:
            return True
    return False


def apply_critique(dossier: dict, critique: list[dict], report: dict) -> int:
    """Add each major problem the final dossier does not already document. Returns how many were added."""
    gaps = dossier.setdefault("reporting_gaps", {}).setdefault("problems", [])
    added = 0
    for p in critique:
        if p.get("severity") != "major" or _covered(p, gaps):
            continue
        gaps.append({"text": f"{p['problem']} This weakens: {p['conclusion']} [Independent methods critique; "
                             f"category: {p['category']}.]", "citations": [p["citation"]]})
        report["issues"].append({"where": "reporting_gaps", "problem": f"methods critique added a major "
                                 f"{p['category']} problem", "citation": p["citation"]})
        added += 1
    return added
