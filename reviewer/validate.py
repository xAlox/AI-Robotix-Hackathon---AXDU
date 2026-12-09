"""Deterministic citation checker.

Every citation the model writes is checked against the actual file: the quoted text must really be at the
cited page / line / row. Wrong page or line numbers are corrected when the quote is found elsewhere in the
same file; citations whose quote cannot be found anywhere are removed, and a claim left without valid
evidence is downgraded to "Cannot be assessed". A fabricated citation therefore never reaches the dossier.

An approximate match tolerates OCR errors and small wording slips, but never a number that is not in the source:
when the quote matches only approximately and contains a number the matching passage does not, the quote is replaced
by the source's own wording, so a misquoted value can never pass as evidence.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from rapidfuzz import fuzz

from .ingest import SourceIndex

FUZZY_OK = 92       # partial_ratio needed for an approximate (whitespace/OCR-tolerant) match
MIN_SQUASHED = 6    # shorter quotes must match exactly on the cited unit

_NUM = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def squash(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("­", "")
    s = re.sub(r"[‐-―−]", "-", s)
    return re.sub(r"[\W_]+", "", s)


def _numbers(s: str) -> list[str]:
    return _NUM.findall(s.replace(",", ""))


def _numeric_row_match(quote: str, cells: list[str]) -> bool:
    """Every number in the quote equals (after rounding to the quoted precision) a number in the row,
    and every word token of the quote occurs in the row text."""
    q_nums = _numbers(quote)
    if not q_nums:
        return False
    cell_vals = []
    for c in cells:
        for n in _numbers(c):
            try:
                cell_vals.append(float(n))
            except ValueError:
                pass
    for qn in q_nums:
        try:
            qv = float(qn)
        except ValueError:
            return False
        dec = len(qn.split(".")[1]) if "." in qn else 0
        if not any(abs(round(v, dec) - qv) < 10 ** (-dec) / 2 + 1e-12 or abs(v - qv) < 1e-9 for v in cell_vals):
            return False
    row_sq = squash(" ".join(cells))
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z]+", quote) if len(w) > 2]
    return all(squash(w) in row_sq for w in words)


def _match(quote_sq: str, unit: str) -> int:
    """0 = no match, 2 = exact (squashed substring), 1 = fuzzy."""
    unit_sq = squash(unit)
    if quote_sq and quote_sq in unit_sq:
        return 2
    if len(quote_sq) >= 20 and fuzz.partial_ratio(quote_sq, unit_sq) >= FUZZY_OK:
        return 1
    return 0


def _aligned_span(quote_sq: str, unit: str) -> str:
    """The passage of `unit` that best matches the squashed quote, verbatim and cut at word boundaries."""
    chars, idx = [], []
    for i, ch in enumerate(unit):
        for t in squash(ch):
            chars.append(t)
            idx.append(i)
    unit_sq = "".join(chars)
    if not unit_sq or not quote_sq:
        return ""
    al = fuzz.partial_ratio_alignment(quote_sq, unit_sq)
    if al is None or al.dest_end <= al.dest_start:
        return ""
    a, b = idx[al.dest_start], idx[al.dest_end - 1] + 1
    while a > 0 and not unit[a - 1].isspace():
        a -= 1
    while b < len(unit) and not unit[b].isspace():
        b += 1
    return " ".join(unit[a:b].split())


def _numbers_differ(quote: str, unit: str, quote_sq: str) -> str:
    """For an approximate match: the source's own wording when the quote has a number that the matching passage
    does not (a misquoted value), else ''. Letters may differ (OCR errors, ligatures); numbers may not."""
    span = _aligned_span(quote_sq, unit)
    if span and not set(_numbers(quote)) <= set(_numbers(span)):
        return span
    return ""


class CitationValidator:
    def __init__(self, index: SourceIndex):
        self.index = index

    def check(self, cit: dict) -> dict:
        """Return {"status": "ok"|"corrected"|"invalid", "reason": str, "citation": fixed_citation}."""
        c = dict(cit)
        quote = (c.get("quote") or "").strip().strip('"').strip("“”")
        c["quote"] = quote
        q_sq = squash(quote)
        path = self.index.resolve(c.get("source", ""))
        if path is None:
            return {"status": "invalid", "reason": f"source file {c.get('source')!r} does not exist", "citation": c}
        c["source"] = self.index.rel(path)
        if not q_sq:
            return {"status": "invalid", "reason": "empty quote", "citation": c}
        kind = self.index.kind(path)
        if kind == "pdf":
            return self._check_units(c, q_sq, quote, self.index.pdf_pages(path), "page")
        if kind in ("text", "notebook", "docx"):
            return self._check_units(c, q_sq, quote, self.index.text_lines(path), "line", window=2)
        if kind in ("sheet", "rdata"):
            return self._check_table(c, q_sq, quote, path)
        return {"status": "invalid", "reason": "binary file cannot be quoted", "citation": c}

    # PDF pages or text lines --------------------------------------------------------------
    def _check_units(self, c, q_sq, quote, units, field, window=0):
        n = len(units)
        cited = int(c.get(field) or 0)
        # 1) the cited unit (text lines: allow a small window, and multi-line quotes)
        if 1 <= cited <= n:
            lo, hi = max(1, cited - window), min(n, cited + window)
            block = "\n".join(units[lo - 1:hi])
            if len(q_sq) < MIN_SQUASHED:
                ok = q_sq in squash(units[cited - 1]) or (field == "line" and _numeric_row_match(quote, [units[cited - 1]]))
                if ok:
                    return {"status": "ok", "reason": "", "citation": c}
            else:
                m = _match(q_sq, block) or (2 if field == "line" and _numeric_row_match(quote, [block]) else 0)
                if m == 1:
                    span = _numbers_differ(quote, block, q_sq)
                    if span:
                        c["quote"] = span
                        for i in range(lo, hi + 1):
                            if squash(span)[:20] in squash(units[i - 1]):
                                c[field] = i
                                break
                        return {"status": "corrected", "reason": "quote replaced by the source's own wording "
                                "(its numbers differed)", "citation": c}
                if m:
                    if window and q_sq not in squash(units[cited - 1]):
                        for i in range(lo, hi + 1):
                            if q_sq[:20] in squash(units[i - 1]):
                                c[field] = i
                                break
                    return {"status": "ok" if m == 2 else "ok", "reason": "" if m == 2 else "approximate match",
                            "citation": c}
                # quote spanning a page break
                if field == "page" and cited < n and q_sq in squash(units[cited - 1] + units[cited]):
                    return {"status": "ok", "reason": "spans next page", "citation": c}
        # 2) search the whole file and correct the address
        if len(q_sq) >= MIN_SQUASHED:
            best, best_i = 0, 0
            for i, u in enumerate(units, 1):
                m = _match(q_sq, u)
                if m > best:
                    best, best_i = m, i
                    if m == 2:
                        break
            if best:
                old = c.get(field)
                c[field] = best_i
                reason = f"{field} {old} -> {best_i}"
                if best == 1:
                    span = _numbers_differ(quote, units[best_i - 1], q_sq)
                    if span:
                        c["quote"] = span
                        reason += "; quote replaced by the source's own wording (its numbers differed)"
                return {"status": "corrected", "reason": reason, "citation": c}
        elif field == "line":
            for i, u in enumerate(units, 1):
                if _numeric_row_match(quote, [u]):
                    old = c.get(field)
                    c[field] = i
                    return {"status": "corrected", "reason": f"line {old} -> {i}", "citation": c}
        return {"status": "invalid", "reason": f"quote not found in {c['source']}", "citation": c}

    # Spreadsheets / R objects ---------------------------------------------------------------
    def _check_table(self, c, q_sq, quote, path: Path):
        tables = self.index.table_cells(path)
        sheet = c.get("sheet") or ""
        row = int(c.get("row") or 0)

        def row_ok(cells):
            text = " | ".join(cells)
            return q_sq in squash(text) or _numeric_row_match(quote, cells)

        if sheet in tables and 1 <= row <= len(tables[sheet]):
            if row_ok(tables[sheet][row - 1]):
                return {"status": "ok", "reason": "", "citation": c}
        # header-qualified quote: allow header row + cited row together
        if sheet in tables and 1 <= row <= len(tables[sheet]) and tables[sheet]:
            if row_ok(tables[sheet][0] + tables[sheet][row - 1]):
                return {"status": "ok", "reason": "matched with header row", "citation": c}
        order = ([sheet] if sheet in tables else []) + [s for s in tables if s != sheet]
        for s in order:
            for i, cells in enumerate(tables[s], 1):
                if row_ok(cells):
                    old = (c.get("sheet"), c.get("row"))
                    c["sheet"], c["row"] = s, i
                    return {"status": "corrected", "reason": f"{old} -> ({s!r}, {i})", "citation": c}
        return {"status": "invalid", "reason": f"quote not found in any sheet of {c['source']}", "citation": c}


# --------------------------------------------------------------------------- dossier-level pass
def _iter_citation_lists(dossier: dict):
    """Yield (label, list_of_citations, owner_dict, key) for every citation list in a dossier."""
    for item in dossier.get("datasets", []):
        yield "dataset", item.get("citations", []), item, "citations"
    for cl in dossier.get("claims", []):
        yield f"{cl.get('id')} claim_source", cl.get("claim_source", []), cl, "claim_source"
        yield f"{cl.get('id')} evidence", cl.get("evidence", []), cl, "evidence"
    for key in ("verified", "failed", "not_run"):
        for item in dossier.get("data_code_check", {}).get(key, []):
            yield f"data_code_check.{key}", item.get("citations", []), item, "citations"
    for key in ("problems", "missing_information"):
        for item in dossier.get("reporting_gaps", {}).get(key, []):
            yield f"reporting_gaps.{key}", item.get("citations", []), item, "citations"
    for item in dossier.get("questions_for_authors", []):
        yield "question", item.get("citations", []), item, "citations"


def validate_dossier(dossier: dict, index: SourceIndex, drop_invalid: bool) -> dict:
    """Check every citation. Returns a report; when drop_invalid, removes invalid citations in place and
    downgrades claims whose verdict is no longer backed by any valid citation."""
    v = CitationValidator(index)
    report = {"total": 0, "ok": 0, "corrected": 0, "invalid": 0, "issues": []}
    for label, cits, owner, key in list(_iter_citation_lists(dossier)):
        kept = []
        for cit in cits:
            res = v.check(cit)
            report["total"] += 1
            if res["status"] == "invalid":
                report["invalid"] += 1
                report["issues"].append({"where": label, "citation": cit, "problem": res["reason"]})
                if not drop_invalid:
                    kept.append(cit)
                continue
            report[res["status"]] += 1
            if res["status"] == "corrected":
                report["issues"].append({"where": label, "citation": cit, "problem": "address corrected: " + res["reason"]})
            kept.append(res["citation"])
        owner[key] = kept
    if drop_invalid:
        for cl in dossier.get("claims", []):
            # A claim cannot verify itself: evidence that only repeats the claim's own sentence is circular.
            own = {(c.get("source"), squash(c.get("quote", ""))) for c in cl.get("claim_source", [])}
            ev = [(c.get("source"), squash(c.get("quote", ""))) for c in cl.get("evidence", [])]
            if cl.get("verdict") == "Verified" and ev and all(e in own for e in ev):
                cl["verdict"] = "Cannot be assessed"
                cl["confidence"] = "low"
                cl["rationale"] = (cl.get("rationale", "") + " [Automatic downgrade: the only evidence cited is the "
                                   "claim's own sentence, which cannot verify itself.]").strip()
                report["issues"].append({"where": cl.get("id"), "problem": "verdict downgraded: circular evidence"})
            if cl.get("verdict") in ("Verified", "Contradicted") and not cl.get("evidence"):
                cl["rationale"] = (cl.get("rationale", "") + " [Automatic downgrade: the evidence cited for a '"
                                   + cl["verdict"] + "' verdict could not be validated against the source files.]").strip()
                cl["verdict"] = "Cannot be assessed"
                cl["confidence"] = "low"
                report["issues"].append({"where": cl.get("id"), "problem": "verdict downgraded: no valid evidence"})
    return report


def failure_hints(report: dict, index: SourceIndex, limit: int = 25) -> str:
    """Human-readable list of invalid citations for the repair round."""
    lines = []
    for issue in report["issues"]:
        if "citation" not in issue or issue["problem"].startswith("address corrected"):
            continue
        cit = issue["citation"]
        lines.append(f"- [{issue['where']}] source={cit.get('source')!r} page={cit.get('page')} line={cit.get('line')} "
                     f"sheet={cit.get('sheet')!r} row={cit.get('row')} quote={cit.get('quote')!r} -> {issue['problem']}")
        if len(lines) >= limit:
            break
    return "\n".join(lines)
