"""Recompute reported p-values from their test statistics, by code (in the spirit of statcheck).

Papers in psychology, the social sciences and much of biology report tests as "t(28) = 2.20, p = .036",
"F(2, 57) = 3.41, p = .04", "chi2(1, N = 90) = 4.5, p = .03", "r(48) = .32, p = .02" or "z = 2.44, p = .015".
The statistic and its degrees of freedom determine the two-sided p-value, so a mismatch is a reporting error that
needs no data to find. Rounding is allowed for: the statistic and the p-value may each be off by half a unit in
their last reported decimal. A result that only matches as a one-sided test is not flagged.

Every match is a verbatim quote from a page of the main PDF, so each finding is traceable. The inconsistent ones go
to the audit round; the reviewer decides whether they belong in the documented problems.
"""
from __future__ import annotations

import math
import re
import unicodedata

from .ingest import SourceIndex

MAX_RESULTS = 60
NUM = r"[-−–]?\s?\d*\.?\d+"
P_PART = (r"[,;:]?\s*\(?\s*[pP]\s*(?:-?\s*value)?\s*(?P<op>[<>=≤≥])\s*"
          r"(?P<p>\d*\.?\d+(?:\s*[×x\*]\s*10\s*(?:\^)?\s*[-−–]\s*\d+|[eE][-−–]\d+)?)")
PATTERNS = {
    "t": re.compile(r"\bt\s*\(\s*(?P<df1>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<x>" + NUM + ")" + P_PART),
    "F": re.compile(r"\bF\s*\(\s*(?P<df1>\d+(?:\.\d+)?)\s*,\s*(?P<df2>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<x>" + NUM + ")"
                    + P_PART),
    "chi2": re.compile(r"(?:χ\s*2|chi\s*-?\s*squared?|chi2|X\s*2)\s*\(\s*(?P<df1>\d+)\s*(?:,\s*[nN]\s*=\s*[\d,]+\s*)?\)"
                       r"\s*=\s*(?P<x>" + NUM + ")" + P_PART, re.I),
    "r": re.compile(r"\br\s*\(\s*(?P<df1>\d+)\s*\)\s*=\s*(?P<x>" + NUM + ")" + P_PART),
    "z": re.compile(r"\b[zZ]\s*=\s*(?P<x>" + NUM + ")" + P_PART),
}


def _num(s: str) -> float:
    return float(s.replace("−", "-").replace("–", "-").replace(" ", ""))


def _decimals(s: str) -> int:
    s = s.strip()
    return len(s.split(".")[1]) if "." in s else 0


def _parse_p(s: str) -> tuple[float, float]:
    """(value, half-width of its rounding interval)."""
    s = s.replace("−", "-").replace("–", "-").replace(" ", "")
    m = re.match(r"(\d*\.?\d+)(?:[×x\*]10\^?-(\d+)|[eE]-(\d+))?$", s)
    if not m:
        return float("nan"), 0.0
    mant, exp = m.group(1), m.group(2) or m.group(3)
    scale = 10.0 ** -int(exp) if exp else 1.0
    return float(mant) * scale, 0.5 * 10.0 ** -_decimals(mant) * scale


def _p_two_sided(kind: str, x: float, df1: float, df2: float) -> float:
    from scipy import stats
    if kind == "t":
        return float(2 * stats.t.sf(abs(x), df1))
    if kind == "F":
        return float(stats.f.sf(x, df1, df2))
    if kind == "chi2":
        return float(stats.chi2.sf(x, df1))
    if kind == "r":
        r = min(abs(x), 0.999999)
        return float(2 * stats.t.sf(r * math.sqrt(df1 / (1 - r * r)), df1))
    return float(2 * stats.norm.sf(abs(x)))


def _p_range(kind: str, xs: str, df1: float, df2: float) -> tuple[float, float]:
    """Smallest and largest p the statistic allows, given rounding to its reported decimals."""
    x = abs(_num(xs))
    h = 0.5 * 10.0 ** -_decimals(xs.replace("−", "").replace("-", ""))
    lo, hi = max(x - h, 0.0), x + h
    if kind == "r":
        hi = min(hi, 0.999999)
    return _p_two_sided(kind, hi, df1, df2), _p_two_sided(kind, lo, df1, df2)


def _consistent(op: str, p: float, half: float, pmin: float, pmax: float) -> bool:
    if op in "<≤":
        return pmin <= p
    if op in ">≥":
        return pmax >= p
    if p == 0:                     # "p = .000" means p < .0005
        return pmin < half
    return pmin <= p + half and pmax >= p - half


def _significant(op: str, p: float) -> bool | None:
    """What the reported p says about significance at 0.05 (None when it does not say)."""
    if op in "<≤":
        return True if p <= 0.05 else None
    if op in ">≥":
        return False if p >= 0.05 else None
    return p < 0.05


def check_text(text: str) -> list[dict]:
    """Every reported test in the text, with the p-value recomputed from the statistic."""
    text = unicodedata.normalize("NFKC", text or "")
    out, seen = [], set()
    for kind, rx in PATTERNS.items():
        for m in rx.finditer(text):
            g = m.groupdict()
            try:
                df1 = float(g.get("df1") or 0)
                df2 = float(g.get("df2") or 0)
                if kind in ("t", "r", "chi2", "F") and df1 <= 0 or kind == "F" and df2 <= 0:
                    continue
                p, half = _parse_p(g["p"])
                if math.isnan(p) or p > 1:
                    continue
                pmin, pmax = _p_range(kind, g["x"], df1, df2)
            except (ValueError, ZeroDivisionError, OverflowError):
                continue
            if kind == "r" and abs(_num(g["x"])) > 1:
                continue
            key = (m.start(), kind)
            if key in seen:
                continue
            seen.add(key)
            ok = _consistent(g["op"], p, half, pmin, pmax)
            one_tailed = not ok and _consistent(g["op"], p, half, pmin / 2, pmax / 2)
            reported_sig = _significant(g["op"], p)
            gross = (not ok and not one_tailed and reported_sig is not None
                     and reported_sig != (pmin < 0.05 if reported_sig else pmax < 0.05))
            start = text.rfind(" ", 0, max(m.start() - 60, 0)) + 1 if m.start() > 60 else 0
            quote = " ".join(text[start:m.end()].split())
            out.append({"test": kind, "statistic": " ".join(m.group(0).split()), "reported_p": f"p {g['op']} {g['p']}",
                        "computed_p": pmin if abs(pmin - pmax) < 1e-12 else (pmin, pmax), "consistent": ok,
                        "one_tailed_only": one_tailed, "gross": gross, "quote": quote, "pos": m.start()})
    out.sort(key=lambda r: r["pos"])
    return out


def run_statcheck(index: SourceIndex, main_rel: str | None) -> list[dict]:
    """Check every reported test on every page of the main PDF."""
    if not main_rel:
        return []
    results = []
    for page_no, page in enumerate(index.pdf_pages(index.paper_dir / main_rel), 1):
        for r in check_text(page):
            r.pop("pos", None)
            r["citation"] = {"source": main_rel, "page": page_no, "line": 0, "sheet": "", "row": 0,
                             "location": "reported test statistic", "quote": r.pop("quote")}
            results.append(r)
            if len(results) >= MAX_RESULTS:
                return results
    return results


def fmt_p(v) -> str:
    if isinstance(v, (tuple, list)):
        return f"{_fmt(v[0])} to {_fmt(v[1])}"
    return _fmt(v)


def _fmt(x: float) -> str:
    return f"{x:.2e}" if x < 0.0001 else f"{x:.4f}"


def statcheck_section(results: list[dict]) -> str:
    bad = [r for r in results if not r["consistent"] and not r["one_tailed_only"]]
    if not bad:
        return ""
    lines = []
    for r in bad:
        c = r["citation"]
        lines.append(f"- {c['source']} p. {c['page']}: \"{c['quote']}\" -> recomputed two-sided p = "
                     f"{fmt_p(r['computed_p'])}{' (changes the conclusion at 0.05)' if r['gross'] else ''}")
    return ("\nG. Reported test statistics whose p-value does not match the statistic (recomputed by code, allowing "
            "for rounding):\n" + "\n".join(lines) +
            "\nCheck each one (a corrected test, adjusted degrees of freedom or a one-sided test can explain a "
            "mismatch if the paper says so). If it is a real inconsistency, add it to reporting_gaps.problems with "
            "that citation and take it into account in the verdict of the claim it supports.")
