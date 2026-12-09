"""Independent number cross-check and judgment guards.

Small models often write a verdict from the paper's narrative and ignore what their own analysis printed
(see "One documented failure" in the README). This module adds a check that does not rely on the model
"changing its mind":

1. A separate call with one narrow question: which analysis output computes the same quantity as a claim
   and disagrees with the reported value?
2. Deterministic confirmation of each answer: the output line must exist in the agent's own analysis file,
   both numbers must parse and differ beyond rounding, and the reported value must really occur in the
   paper (claim text, the claim's verbatim source quote, or the paper files).
3. Confirmed discrepancies are shown to the model in the audit round and then enforced on the final
   dossier: the claim becomes Contradicted, with the output line as evidence and a documented problem.

Further guards run on the final dossier:
- sentences that justify a verdict or the recommendation by the paper's reputation or by later literature
  are removed (Rule 5b and the system prompt forbid that reasoning);
- a Verified claim whose evidence shows none of the claimed values gets low confidence, and high confidence
  needs an own re-analysis cited as evidence (otherwise medium);
- an "Accept" cannot stand next to a contradicted claim or a documented problem, and keeps high confidence
  only when every claim could be assessed; a "Reject" needs a contradicted claim or a documented problem;
  a recommendation is low-confidence when no claim could be checked.

Every automatic change is written into the dossier text in square brackets and listed in validation.json.
"""
from __future__ import annotations

import re
from pathlib import Path

from .ingest import SourceIndex
from .statcheck import EXPLAINED, describe_implied
from .validate import CitationValidator, squash

MAX_OUTPUT_LINES = 80        # per analysis output shown to the cross-check
MAX_OUTPUT_CHARS = 30_000    # all outputs together
MIN_REL_DIFF = 0.10          # below this a difference is treated as rounding

CROSSCHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "discrepancies": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "claim_id": {"type": "string"},
                "quantity": {"type": "string", "description": "What is being compared, e.g. 'z statistic for e4 frequency, cases vs controls'."},
                "reported_value": {"type": "string", "description": "The value as the claim states it, e.g. 'Z = 2.44'."},
                "computed_value": {"type": "string", "description": "The value exactly as printed in the output line."},
                "output_source": {"type": "string", "description": "analysis/step_NN.out.txt"},
                "output_line": {"type": "integer"},
                "output_quote": {"type": "string", "description": "The printed line, copied exactly (without the line number)."},
                "same_quantity": {"type": "boolean", "description": "True only if the output computes exactly the quantity the claim reports."},
                "explanation": {"type": "string"},
            },
            "required": ["claim_id", "quantity", "reported_value", "computed_value", "output_source", "output_line",
                         "output_quote", "same_quantity", "explanation"],
            "additionalProperties": False,
        }},
    },
    "required": ["discrepancies"],
    "additionalProperties": False,
}

PROMPT = """{paper}
You check a scientific review for one specific error: a claim treated as reproduced although the reviewer's own computation disagrees with it.

CLAIMS (as the paper reports them, with the reviewer's current verdict):
{claims}

ANALYSIS OUTPUTS printed by the reviewer's scripts (line numbers on the left):
{outputs}

Task: list every case where an analysis output computes THE SAME QUANTITY that a claim reports (same statistic, same groups, same subset, same units) and the printed value differs from the reported value beyond rounding (roughly more than 10% relative difference, or a different conclusion about statistical significance).
Rules:
- reported_value: the number as the claim states it. computed_value: the number as printed. output_quote: the printed line copied exactly, without its line number.
- Ignore outputs that compute a different quantity or a different subset, outputs that only show a transcription matches, and differences explained by rounding.
- Report each (claim, quantity) once, choosing the most direct output line.
- Do not assess the paper in any other way. If there is no such case, return an empty list."""

FAME = re.compile(
    r"\b(foundational|landmark|seminal|pioneering|ground-?breaking|historic(?:al|ally)?\s+(?:significan\w*|important|importance)"
    r"|well[- ]established\s+(?:finding|result|fact|association)|widely\s+(?:cited|accepted|replicated|confirmed|recogni[sz]ed)"
    r"|highly\s+cited|(?:subsequent|later|follow-up)\s+(?:research|studies|study|work|literature|replications?|findings)"
    r"|corroborated\s+by|confirmed\s+by\s+(?:later|subsequent|many|numerous|other)\s+\w+|renowned|nobel)\b",
    re.IGNORECASE)


# ----------------------------------------------------------------------------------- cross-check
# Numbers not glued to a letter: "APOE-e4", "C3" or "Table S11" contain no value. "1,005" is a thousands
# separator; any other comma between digits is a decimal comma ("58,4" in Spanish, French, German...).
_VALUE = re.compile(r"(?<![^\W_])(?<!\.)[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _numbers(s: str) -> list[str]:
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s or "")
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    return _VALUE.findall(s)


def _all_numbers(s: str) -> list[str]:
    """Numbers read both ways: commas as decimal/thousands marks (prose) and as field separators (CSV rows,
    where "IDH1,12/105,11" holds 12, 105 and 11, not 1.12 and 105.11)."""
    return _numbers(s) + _VALUE.findall((s or "").replace(",", " "))


def _outputs_text(out_dir: Path) -> str:
    chunks, total = [], 0
    for f in sorted((out_dir / "analysis").glob("step_*.out.txt")):
        script = f.with_name(f.name.replace(".out.txt", ".py"))
        purpose = ""
        if script.exists():
            first = script.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
            purpose = first[0].removeprefix("# Purpose:").strip() if first else ""
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        body = "\n".join(f"{i:>4}: {l[:220]}" for i, l in enumerate(lines[:MAX_OUTPUT_LINES], 1))
        chunk = f"== analysis/{f.name} (purpose: {purpose})\n{body}"
        if total + len(chunk) > MAX_OUTPUT_CHARS:
            break
        chunks.append(chunk)
        total += len(chunk)
    return "\n\n".join(chunks)


def _first_number(s: str) -> float | None:
    for n in _numbers(s or ""):
        try:
            return float(n)
        except ValueError:
            continue
    return None


def _close(a: float, b: float, text_num: str) -> bool:
    dec = len(text_num.split(".")[1]) if "." in text_num else 0
    return abs(a - b) <= 10 ** (-dec) / 2 + 1e-12


def _number_in(value_text: str, value: float, texts: list[str]) -> bool:
    for t in texts:
        for n in _all_numbers(t or ""):
            try:
                if abs(float(n) - value) < 1e-9 or _close(float(n), value, n):
                    return True
            except ValueError:
                pass
    return False


def _reported_in_paper(reported_value: str, index: SourceIndex) -> bool:
    key = squash(reported_value)
    if len(key) < 3:
        return False
    for rel in index.paper_files():
        path = index.paper_dir / rel
        kind = index.kind(path)
        try:
            units = index.pdf_pages(path) if kind == "pdf" else index.text_lines(path) if kind == "text" else []
        except Exception:  # noqa: BLE001
            continue
        if any(key in squash(u) for u in units):
            return True
    return False


def confirm(disc: dict, dossier: dict, index: SourceIndex, validator: CitationValidator) -> dict | None:
    """Deterministic checks on one model-reported discrepancy. Returns it with a validated citation, or None."""
    claim = next((c for c in dossier.get("claims", []) if c.get("id") == disc.get("claim_id")), None)
    if claim is None or not disc.get("same_quantity"):
        return None
    if not str(disc.get("output_source", "")).replace("\\", "/").startswith("analysis/"):
        return None
    cit = {"source": disc["output_source"], "page": 0, "line": int(disc.get("output_line") or 0), "sheet": "", "row": 0,
           "location": "re-analysis output", "quote": disc.get("output_quote", "")}
    res = validator.check(cit)
    if res["status"] == "invalid":
        return None
    rv, cv = _first_number(disc.get("reported_value", "")), _first_number(disc.get("computed_value", ""))
    if rv is None or cv is None:
        return None
    # the computed number must be printed in that output line
    if not _number_in(disc["computed_value"], cv, [res["citation"]["quote"]]):
        return None
    # the reported number must come from the paper, not from the model's imagination
    paper_texts = [claim.get("claim", "")] + [c.get("quote", "") for c in claim.get("claim_source", [])]
    if not (_number_in(disc["reported_value"], rv, paper_texts) or _reported_in_paper(disc["reported_value"], index)):
        return None
    scale = max(abs(rv), abs(cv))
    if scale == 0 or abs(cv - rv) / scale < MIN_REL_DIFF:
        return None
    rv_txt = next(iter(_numbers(disc["reported_value"])), "")
    if _close(cv, rv, rv_txt):
        return None
    return {**disc, "citation": res["citation"], "reported": rv, "computed": cv}


def run_crosscheck(backend, dossier: dict, index: SourceIndex, out_dir: Path, effort: str, stats: dict) -> list[dict]:
    outputs = _outputs_text(out_dir)
    claims = dossier.get("claims", [])
    if not outputs or not claims:
        return []
    claim_lines = "\n".join(f"- {c.get('id')} [{c.get('verdict')}]: {c.get('claim', '')}" for c in claims)
    prompt = PROMPT.format(paper=f"Paper ID: {index.paper_dir.name}", claims=claim_lines, outputs=outputs)
    answer = backend.complete_json(prompt, CROSSCHECK_SCHEMA, effort, stats) or {}
    validator = CitationValidator(index)
    found, seen = [], set()
    for disc in answer.get("discrepancies", []) or []:
        ok = confirm(disc, dossier, index, validator)
        key = (disc.get("claim_id"), disc.get("reported_value"))
        if ok and key not in seen:
            seen.add(key)
            found.append(ok)
    return found


def describe(d: dict) -> str:
    c = d["citation"]
    return (f"the paper reports {d['reported_value']} ({d.get('quantity', '')}), but {c['source']} line {c['line']} "
            f"prints \"{c['quote']}\"")


def audit_section(found: list[dict]) -> str:
    if not found:
        return ""
    lines = [f"- {d['claim_id']}: {describe(d)}. {d.get('explanation', '')}" for d in found]
    return ("\nC. An independent cross-check compared your analysis outputs with the reported numbers and found "
            "these disagreements (the output lines were verified in your files):\n" + "\n".join(lines) +
            "\nFor each: the verdict must be Contradicted, citing that output line as evidence, and the discrepancy "
            "belongs in reporting_gaps.problems and in a question for the authors - unless you can show concretely "
            "that the two numbers measure different things (then say so in the rationale).")


def fame_sentences(dossier: dict) -> list[str]:
    texts = [dossier.get("recommendation", {}).get("justification", "")]
    texts += [c.get("rationale", "") for c in dossier.get("claims", [])]
    return [s for t in texts for s in re.split(r"(?<=[.!?])\s+", t or "") if FAME.search(s)]


def fame_section(dossier: dict) -> str:
    sents = fame_sentences(dossier)
    if not sents:
        return ""
    return ("\nD. These sentences justify a verdict or the recommendation by the paper's reputation or by later "
            "literature, which is not evidence in this folder. Remove that reasoning and justify only from your "
            "checks:\n" + "\n".join(f"- \"{s}\"" for s in sents))


# ----------------------------------------------------------------------------------- evidence support
# A Verified claim's evidence must show the value it verifies. A real quote of a sheet title or a column header
# passes the citation check but proves nothing, so the claim's numbers are looked for in its evidence quotes.
_BOUND = re.compile(r"[<>\u2264\u2265]\s*=?\s*[-+]?\d[\d.,]*(?:[eE][-+]?\d+)?")  # thresholds such as P < 0.001


def _claim_values(text: str) -> list[tuple[float, int]]:
    values = []
    for n in _numbers(_BOUND.sub(" ", text or "")):
        try:
            v = abs(float(n))
        except ValueError:
            continue
        if v in (0.0, 1.0) or (v.is_integer() and 1900 <= v <= 2100):  # trivial numbers and years
            continue
        values.append((v, len(n.split(".")[1]) if "." in n else 0))
    return values


def _shows(value: float, decimals: int, shown: list[float]) -> bool:
    for x in shown:
        for scaled in (x, x * 100, x / 100):  # 0.70 and 70% are the same value
            if abs(round(scaled, decimals) - value) < 1e-9 or abs(scaled - value) <= 0.005 * value:
                return True
    return False


def unsupported_values(claim: dict) -> list[str]:
    """The numbers of a Verified claim when none of its evidence quotes shows any of them; otherwise []."""
    if claim.get("verdict") != "Verified":
        return []
    values = _claim_values(claim.get("claim", ""))
    if not values:
        return []
    shown = []
    for e in claim.get("evidence", []):
        for n in _all_numbers(e.get("quote", "")):
            try:
                shown.append(abs(float(n)))
            except ValueError:
                pass
    if any(_shows(v, d, shown) for v, d in values):
        return []
    return [f"{v:g}" for v, _ in values]


def support_section(dossier: dict) -> str:
    lines = [f"- {c.get('id')}: none of its evidence shows {', '.join(vals[:6])}"
             for c in dossier.get("claims", []) if (vals := unsupported_values(c))]
    if not lines:
        return ""
    return ("\nE. These Verified claims cite evidence that shows none of the claimed values (for example a header, "
            "a sheet title or a label line):\n" + "\n".join(lines) + "\nCite the analysis output line that prints the "
            "recomputed value and the table cell or sentence where the paper reports it, or lower the verdict or the "
            "confidence if the value was not actually checked.")


# ----------------------------------------------------------------------------------- final guards
def _drop_fame(text: str) -> tuple[str, bool]:
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    kept = [p for p in parts if not FAME.search(p)]
    return " ".join(kept).strip(), len(kept) != len(parts)


MAX_SUMMARY_WORDS = 150


def trim_summary(text: str, limit: int = MAX_SUMMARY_WORDS) -> str:
    """At most `limit` words, cut at the end of a sentence when one ends in the second half."""
    words = (text or "").split()
    if len(words) <= limit:
        return text
    cut = " ".join(words[:limit])
    end = max(cut.rfind(". "), cut.rfind(".) "))
    if cut.endswith("."):
        return cut
    return cut[:end + 1] if end > len(cut) // 2 else cut.rstrip(",;:") + " ..."


def _stat_value(statistic: str) -> str:
    m = re.search(r"=\s*([-−]?\s?\d*\.?\d+)", statistic)
    return m.group(1).replace(" ", "").replace("−", "-").lstrip("-") if m else ""


def apply_implied(dossier: dict, stat: list[dict], report: dict) -> int:
    """A reported z or t far below what its own "a ± b" estimates imply cannot stay Verified.

    The claim that reports the statistic (its text or claim-source quotes contain the statistic and both estimates)
    becomes Contradicted, unless the reviewer's rationale names an analysis that can explain a smaller statistic
    (paired, rank-based, adjusted, clustered...): then its confidence is set to low. The inconsistency is added to
    the problems and the questions when the dossier does not already mention that statistic. Returns the number of
    claims changed."""
    implied = [r for r in stat or [] if r.get("implied_by_estimates")]
    if not implied:
        return 0
    claims = dossier.get("claims", [])
    gaps = dossier.setdefault("reporting_gaps", {}).setdefault("problems", [])
    questions = dossier.setdefault("questions_for_authors", [])
    changed = 0
    for r in implied:
        x = _stat_value(r["statistic"])
        ests = [re.split(r"\s*(?:±|\+/-|\+/−|\+-)\s*", e)[0].replace("−", "-") for e in r["estimates"]]
        if not x:
            continue
        cit, note = r["citation"], describe_implied(r)
        for cl in claims:
            text = " ".join([cl.get("claim", "")] + [c.get("quote", "") for c in cl.get("claim_source", [])])
            nums = set(_numbers(text))
            if x not in nums or not all(e.lstrip("-") in {n.lstrip("-") for n in nums} for e in ests):
                continue
            if (cit["source"], cit["page"], cit["quote"]) not in {(e.get("source"), e.get("page"), e.get("quote"))
                                                               for e in cl.get("evidence", [])}:
                cl.setdefault("evidence", []).append(cit)
            if cl.get("verdict") != "Verified":
                continue
            old = cl.get("confidence")
            if EXPLAINED.search(f"{cl.get('rationale', '')} {cl.get('check_performed', '')}"):
                if old != "low":
                    cl["confidence"] = "low"
                    cl["rationale"] = (cl.get("rationale", "") + f" [Automatic check: {note}; the rationale names "
                                       "an analysis that may explain this, so the confidence was set to low.]").strip()
                    report["issues"].append({"where": cl.get("id"), "problem": "verdict confidence set to low: reported "
                                             "statistic smaller than its estimates imply", "citation": cit})
                    changed += 1
                continue
            cl["verdict"], cl["confidence"] = "Contradicted", "medium"
            cl["rationale"] = (f"[Automatic check: {note}; the verdict was changed from 'Verified' to 'Contradicted'.] "
                               + cl.get("rationale", "")).strip()
            report["issues"].append({"where": cl.get("id"), "problem": "verdict changed from Verified to Contradicted: "
                                     "reported statistic smaller than its own estimates imply", "citation": cit})
            changed += 1
        if not any(x in set(_numbers(g.get("text", ""))) for g in gaps):
            gaps.append({"text": f"Reported statistic inconsistent with the paper's own estimates: {note} "
                                 "(automatic check).", "citations": [cit]})
        if not any(x in set(_numbers(q.get("text", ""))) for q in questions):
            questions.append({"text": f"How was {r['statistic']} computed? The estimates reported with it "
                                      f"({' and '.join(r['estimates'])}) imply a statistic of at least "
                                      f"{r['implied_min']} for independent groups.", "citations": [cit]})
    return changed


def apply_guards(dossier: dict, found: list[dict], report: dict) -> None:
    """Enforce confirmed discrepancies, remove reputation-based reasoning, keep the recommendation consistent."""
    if isinstance(dossier.get("title"), str):   # the paper's title, not "Review dossier: <title>"
        dossier["title"] = re.sub(r"^\s*review\s+dossier\s*[:\-–—]\s*", "", dossier["title"], flags=re.I)
    summary = dossier.get("summary", "")
    if len((summary or "").split()) > MAX_SUMMARY_WORDS:
        dossier["summary"] = trim_summary(summary)
        report["issues"].append({"where": "summary", "problem": f"summary shortened to at most {MAX_SUMMARY_WORDS} words"})
    claims = {c.get("id"): c for c in dossier.get("claims", [])}
    gaps = dossier.setdefault("reporting_gaps", {}).setdefault("problems", [])
    questions = dossier.setdefault("questions_for_authors", [])
    for d in found:
        cl = claims.get(d["claim_id"])
        if cl is None:
            continue
        cit = d["citation"]
        have = {(e.get("source"), e.get("line")) for e in cl.get("evidence", [])}
        if (cit["source"], cit["line"]) not in have:
            cl.setdefault("evidence", []).append(cit)
        if cl.get("verdict") != "Contradicted":
            old = cl.get("verdict")
            cl["verdict"], cl["confidence"] = "Contradicted", "medium"
            cl["rationale"] = (f"[Automatic cross-check: {describe(d)}; the verdict was changed from '{old}' to "
                               f"'Contradicted'.] " + cl.get("rationale", "")).strip()
            report["issues"].append({"where": d["claim_id"], "problem": f"verdict changed from {old} to Contradicted: "
                                     f"own analysis output disagrees with the reported value", "citation": cit})
            src = cl.get("claim_source", [])[:1]
            gaps.append({"text": f"{d['claim_id']}: {describe(d)} (automatic cross-check).", "citations": src + [cit]})
            questions.append({"text": f"Please reconcile the reported {d['reported_value']} with the value implied by "
                                      f"the reported data ({d['computed_value']}).", "citations": src + [cit]})

    rec = dossier.setdefault("recommendation", {})
    just, changed = _drop_fame(rec.get("justification", ""))
    if changed:
        rec["justification"] = (just or "Based on the verdicts and problems listed in this dossier.") + \
            " [Automatic edit: reasoning based on the paper's reputation or later literature was removed.]"
        if rec.get("confidence") == "high":
            rec["confidence"] = "medium"
        report["issues"].append({"where": "recommendation", "problem": "reputation-based reasoning removed"})
    for cl in claims.values():
        text, changed = _drop_fame(cl.get("rationale", ""))
        if changed:
            cl["rationale"] = (text + " [Automatic edit: reasoning based on reputation or later literature was removed.]").strip()
            if cl.get("verdict") == "Verified" and cl.get("confidence") == "high":
                cl["confidence"] = "medium"
            report["issues"].append({"where": cl.get("id"), "problem": "reputation-based reasoning removed"})

    # Verified needs evidence that shows the value, and high confidence needs an own re-analysis of data.
    for cl in claims.values():
        if cl.get("verdict") != "Verified":
            continue
        values = unsupported_values(cl)
        if values and cl.get("confidence") != "low":
            cl["confidence"] = "low"
            cl["rationale"] = (cl.get("rationale", "") + " [Automatic check: none of the evidence cited shows the "
                               f"claimed value(s) {', '.join(values[:6])}; confidence set to low.]").strip()
            report["issues"].append({"where": cl.get("id"),
                                     "problem": "verdict confidence set to low: the evidence does not show the claimed value"})
        elif cl.get("confidence") == "high" and not any(str(e.get("source", "")).startswith("analysis/")
                                                        for e in cl.get("evidence", [])):
            cl["confidence"] = "medium"
            cl["rationale"] = (cl.get("rationale", "") + " [Automatic check: high confidence needs an own re-analysis "
                               "of the data cited as evidence; set to medium.]").strip()
            report["issues"].append({"where": cl.get("id"),
                                     "problem": "verdict confidence set to medium: no own re-analysis cited"})

    contradicted = [c.get("id") for c in claims.values() if c.get("verdict") == "Contradicted"]
    if rec.get("decision") == "Accept" and contradicted:
        new = "Major revision" if len(contradicted) >= 2 or len(contradicted) * 2 >= len(claims) else "Minor revision"
        rec["decision"], rec["confidence"] = new, "medium"
        rec["justification"] = (rec.get("justification", "") + f" [Automatic consistency check: changed from "
                                f"'Accept' to '{new}' because {', '.join(contradicted)} is/are Contradicted.]").strip()
        report["issues"].append({"where": "recommendation", "problem": f"recommendation changed from Accept to {new}: contradicted claims"})
    if rec.get("decision") == "Accept" and gaps:
        rec["decision"], rec["confidence"] = "Minor revision", "medium"
        rec["justification"] = (rec.get("justification", "") + " [Automatic consistency check: changed from 'Accept' "
                                "to 'Minor revision' because the dossier documents problems.]").strip()
        report["issues"].append({"where": "recommendation",
                                 "problem": "recommendation changed from Accept to Minor revision: documented problems"})
    unassessed = [c.get("id") for c in claims.values() if c.get("verdict") == "Cannot be assessed"]
    if rec.get("decision") == "Accept" and rec.get("confidence") == "high" and unassessed:
        rec["confidence"] = "medium"
        rec["justification"] = (rec.get("justification", "") + f" [Automatic consistency check: confidence lowered "
                                f"from high to medium because {', '.join(unassessed)} cannot be assessed.]").strip()
        report["issues"].append({"where": "recommendation",
                                 "problem": "recommendation confidence lowered: claims that cannot be assessed"})
    weak = [c.get("id") for c in claims.values() if c.get("verdict") == "Verified" and c.get("confidence") == "low"]
    strong = [c for c in claims.values() if c.get("verdict") == "Verified" and c.get("confidence") == "high"]
    if rec.get("decision") == "Accept" and rec.get("confidence") == "high" and (weak or not strong):
        rec["confidence"] = "medium"
        why = (f"{', '.join(weak)} is/are verified with low confidence" if weak
               else "no claim was verified with high confidence")
        rec["justification"] = (rec.get("justification", "") + f" [Automatic consistency check: confidence lowered "
                                f"from high to medium because {why}.]").strip()
        report["issues"].append({"where": "recommendation",
                                 "problem": "recommendation confidence lowered: no claim verified with high confidence"})
    if rec.get("decision") == "Reject" and not contradicted and not gaps:
        rec["decision"], rec["confidence"] = "Major revision", "medium"
        rec["justification"] = (rec.get("justification", "") + " [Automatic consistency check: changed from 'Reject' "
                                "to 'Major revision' because no claim is contradicted and no problem is documented; "
                                "missing materials call for a revision that supplies them.]").strip()
        report["issues"].append({"where": "recommendation",
                                 "problem": "recommendation changed from Reject to Major revision: nothing contradicted or documented"})
    if claims and all(c.get("verdict") == "Cannot be assessed" for c in claims.values()) \
            and rec.get("confidence") in ("high", "medium"):
        rec["confidence"] = "low"
        rec["justification"] = (rec.get("justification", "") + " [Automatic consistency check: confidence set to "
                                "low because no claim could be checked.]").strip()
        report["issues"].append({"where": "recommendation",
                                 "problem": "recommendation confidence set to low: no claim could be checked"})
