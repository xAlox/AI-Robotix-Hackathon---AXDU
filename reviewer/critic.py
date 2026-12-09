"""Independent methods critique.

Models that review a paper tend to agree with it: they check the numbers and accept the design. So a separate
call, made in parallel with the review and without seeing it, reads the paper text with one job: find the design
and analysis problems that weaken its central conclusions, each with a verbatim quote from the page that shows it.

Every quote is checked against the PDF; problems whose quote cannot be found are dropped. The verified problems are
shown to the reviewer in the audit round, which rules on each one (applies or not, with a reason). A problem ruled
as applying, or a "major" one left without a ruling, that the final dossier still does not mention is added to its
documented problems, marked as coming from this critique, so the recommendation guards take it into account. Every
problem and its ruling are shown in the dossier.

Only the API call runs in the background thread: the paper text is read before it starts and the quotes are
verified after it ends, so PDF parsing never runs in two threads for one paper.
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


def critic_prompt(index: SourceIndex, main_rel: str | None) -> str:
    """The critic's prompt, or '' when the paper has no readable main PDF."""
    text = paper_text(index, main_rel) if main_rel else ""
    if not text:
        return ""
    return PROMPT.format(paper=f"Paper ID: {index.paper_dir.name}", max_problems=MAX_PROBLEMS, source=main_rel,
                         text=text)


def ask_critic(backend, prompt: str, effort: str, stats: dict) -> dict:
    return backend.complete_json(prompt, CRITIC_SCHEMA, effort, stats) or {}


def verify_critique(answer: dict, index: SourceIndex, main_rel: str | None) -> list[dict]:
    """Keep the problems whose quote is found on the page (address corrected if needed)."""
    if not main_rel:
        return []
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
            "\nFor each one, decide whether it really applies to this paper and record your ruling in "
            "critique_rulings (its number, applies true or false, and a one-sentence reason). If it applies, also add "
            "it to reporting_gaps.problems with that citation, say which claim it weakens, and adjust the confidence "
            "and the recommendation. If it does not apply (the paper handles it, the quote is misread, or it does not "
            "affect a central conclusion), say why in the reason and leave it out of the problems.")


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
    """Attach the reviewer's ruling to each critique problem and add to the documented problems those ruled as
    applying, or major and not ruled on, that the dossier does not already document. Returns how many were added."""
    rulings = {}
    for r in dossier.pop("critique_rulings", None) or []:
        if isinstance(r, dict) and isinstance(r.get("item"), int):
            rulings[r["item"]] = r
    gaps = dossier.setdefault("reporting_gaps", {}).setdefault("problems", [])
    added = 0
    for i, p in enumerate(critique, 1):
        r = rulings.get(i)
        p["ruling"] = {"applies": bool(r.get("applies")), "reason": str(r.get("reason", ""))} if r else None
        if r is not None and not r.get("applies"):
            continue
        if (r is None and p.get("severity") != "major") or _covered(p, gaps):
            continue
        gaps.append({"text": f"{p['problem']} This weakens: {p['conclusion']} [Independent methods critique; "
                             f"category: {p['category']}.]", "citations": [p["citation"]]})
        report["issues"].append({"where": "reporting_gaps", "problem": f"methods critique added a "
                                 f"{p['severity']} {p['category']} problem", "citation": p["citation"]})
        p["added"] = True
        added += 1
    return added
