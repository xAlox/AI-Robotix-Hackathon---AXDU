"""Markdown rendering of dossiers and the collection summary."""
from __future__ import annotations


def fmt_citation(paper_id: str, c: dict) -> str:
    addr = []
    if c.get("page"):
        addr.append(f"p. {c['page']}")
    if c.get("line"):
        addr.append(f"line {c['line']}")
    if c.get("sheet"):
        addr.append(f"sheet '{c['sheet']}'")
    if c.get("row"):
        addr.append(f"row {c['row']}")
    loc = (c.get("location") or "").strip()
    if loc.lower() in {a.lower() for a in addr}:   # "line 2" as the location of line 2 says nothing new
        loc = ""
    where = ", ".join(addr + ([loc] if loc else []))
    quote = (c.get("quote") or "").replace("\n", " ").strip()
    pid = c.get("paper_id") or paper_id
    return f"`{pid}/{c.get('source', '?')}` ({where}): \"{quote}\""


def _cits(paper_id: str, cits: list, indent: str = "  ") -> str:
    if not cits:
        return f"{indent}- _No validated citation._"
    return "\n".join(f"{indent}- {fmt_citation(paper_id, c)}" for c in cits)


def _findings(paper_id: str, items: list, empty: str = "_None._") -> str:
    if not items:
        return empty
    out = []
    for it in items:
        out.append(f"- {it.get('text', '').strip()}")
        out.append(_cits(paper_id, it.get("citations", [])))
    return "\n".join(out)


VERDICT_MARK = {"Verified": "VERIFIED", "Contradicted": "CONTRADICTED", "Cannot be assessed": "CANNOT BE ASSESSED"}


def dossier_markdown(result: dict) -> str:
    pid = result["paper_id"]
    d = result.get("dossier") or {}
    st = result.get("stats", {})
    val = result.get("validation") or {}
    lines = [f"# Review dossier: {pid}", ""]
    if d.get("title"):
        lines += [f"**Paper:** {d['title']}", ""]
    lines += [
        f"**Run:** models {', '.join(st.get('models', [])) or 'n/a'} · {st.get('wall_seconds', 0)} s · "
        f"{st.get('calls', 0)} model calls · {st.get('tool_calls', 0)} tool calls · est. ${st.get('cost_usd', 0):.2f}",
        f"**Citation check:** {val.get('ok', 0) + val.get('corrected', 0)} of {val.get('total', 0)} citations validated "
        f"against the source files ({val.get('corrected', 0)} corrected, {val.get('invalid', 0)} removed).",
    ]
    edits = [f"{i['where']}: {i['problem']}" for i in val.get("issues", [])
             if i.get("problem", "").startswith(("verdict", "reputation", "recommendation", "methods critique", "written by", "summary"))]
    if edits:
        lines.append("**Automatic judgment checks:** " + "; ".join(edits) + ".")
    lines.append("")
    if result.get("error"):
        lines += [f"> **The automated review did not complete:** {result['error']}", ""]
    if not d:
        return "\n".join(lines)

    lines += ["## 1. Summary", "", d.get("summary", "").strip(), ""]
    if d.get("datasets"):
        lines += ["**Data used by the study**", "", _findings(pid, d["datasets"]), ""]

    claims = d.get("claims", [])
    lines += ["## 2. Main claims", ""]
    for c in claims:
        lines.append(f"{c.get('id')}. {c.get('claim', '').strip()}")
        lines.append(_cits(pid, c.get("claim_source", []), indent="   "))
    lines.append("")

    lines += ["## 3. Evidence check", "",
              "| Claim | Verdict | Confidence |", "| --- | --- | --- |"]
    for c in claims:
        lines.append(f"| {c.get('id')} | {c.get('verdict')} | {c.get('confidence')} |")
    lines.append("")
    for c in claims:
        lines += [f"### {c.get('id')}: {VERDICT_MARK.get(c.get('verdict'), c.get('verdict'))} "
                  f"(confidence: {c.get('confidence')})", ""]
        if c.get("check_performed"):
            lines += [f"**Check performed:** {c['check_performed'].strip()}", ""]
        if c.get("rationale"):
            lines += [f"**Rationale:** {c['rationale'].strip()}", ""]
        lines += ["**Evidence:**", _cits(pid, c.get("evidence", []), indent=""), ""]

    dc = d.get("data_code_check", {})
    lines += ["## 4. Data and code check", "",
              "**Verified (reproduced)**", "", _findings(pid, dc.get("verified", [])), "",
              "**Failed (did not reproduce)**", "", _findings(pid, dc.get("failed", [])), "",
              "**Could not be run**", "", _findings(pid, dc.get("not_run", [])), ""]

    allstat = val.get("statcheck") or []
    stat = [r for r in allstat if not r.get("implied_by_estimates")]
    implied = [r for r in allstat if r.get("implied_by_estimates")]
    if stat:
        from .statcheck import fmt_p
        bad = [r for r in stat if not r.get("consistent") and not r.get("one_tailed_only")]
        lines += [f"**Reported test statistics recomputed by code:** {len(stat)} found in the paper, "
                  f"{len(stat) - len(bad)} consistent with their p-value (allowing for rounding"
                  f"{'; one-sided where only that matches' if any(r.get('one_tailed_only') for r in stat) else ''}), "
                  f"{len(bad)} not.", ""]
        for r in bad:
            lines.append(f"- {r['statistic']}: recomputed two-sided p = {fmt_p(r['computed_p'])}"
                         f"{' (changes the conclusion at 0.05)' if r.get('gross') else ''}.")
            lines.append(_cits(pid, [r["citation"]]))
        if bad:
            lines.append("")
    if implied:
        from .statcheck import describe_implied
        lines += [f"**Reported statistics checked against the estimates reported with them (by code):** {len(implied)} "
                  "smaller than those estimates allow.", ""]
        for r in implied:
            lines.append(f"- {describe_implied(r)}.")
            lines.append(_cits(pid, [r["citation"]]))
        lines.append("")

    rg = d.get("reporting_gaps", {})
    lines += ["## 5. Reporting gaps", "",
              "**Documented problems**", "", _findings(pid, rg.get("problems", [])), "",
              "**Missing information**", "", _findings(pid, rg.get("missing_information", [])), ""]

    crit = val.get("critique") or []
    if crit:
        lines += ["**Independent methods critique** (a separate call that read the paper without seeing this review; "
                  "every quote verified on its page) and the reviewer's ruling on each problem:", ""]
        for p in crit:
            r = p.get("ruling")
            if r and r.get("applies"):
                ruling = "applies" + (f": {r['reason'].strip()}" if r.get("reason") else "")
            elif r:
                ruling = "set aside" + (f": {r['reason'].strip()}" if r.get("reason") else "")
            else:
                ruling = "not ruled on" + ("; added to the documented problems" if p.get("added") else "")
            ruling = ruling.rstrip(".") + "."
            lines.append(f"- [{p.get('severity')}, {p.get('category')}] {p.get('problem', '').strip()} "
                         f"**Ruling:** {ruling}")
            lines.append(_cits(pid, [p["citation"]] if p.get("citation") else []))
        lines.append("")

    lines += ["## 6. Questions for the authors", ""]
    for i, q in enumerate(d.get("questions_for_authors", []), 1):
        lines.append(f"{i}. {q.get('text', '').strip()}")
        lines.append(_cits(pid, q.get("citations", []), indent="   "))
    lines.append("")

    rec = d.get("recommendation", {})
    lines += ["## 7. Recommendation", "",
              f"**{rec.get('decision', 'n/a')}** (confidence: {rec.get('confidence', 'n/a')})", "",
              rec.get("justification", "").strip(), ""]
    return "\n".join(lines)


def collection_markdown(summary: dict, results: list[dict], report: dict | None) -> str:
    lines = ["# Collection summary", ""]
    lines += ["| Paper | Recommendation | Verified | Contradicted | Cannot be assessed | Valid citations | Time (s) | Cost (USD) |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in results:
        d = r.get("dossier") or {}
        claims = d.get("claims", [])
        cnt = {v: sum(1 for c in claims if c.get("verdict") == v) for v in ("Verified", "Contradicted", "Cannot be assessed")}
        val = r.get("validation") or {}
        rec = d.get("recommendation", {})
        st = r.get("stats", {})
        lines.append(f"| {r['paper_id']} | {rec.get('decision', 'n/a')} ({rec.get('confidence', '-')}) | {cnt['Verified']} | "
                     f"{cnt['Contradicted']} | {cnt['Cannot be assessed']} | {val.get('ok', 0) + val.get('corrected', 0)}/"
                     f"{val.get('total', 0)} | {st.get('wall_seconds', 0)} | {st.get('cost_usd', 0):.2f} |")
    lines.append("")
    if not summary:
        lines += ["_The collection-level synthesis could not be generated._"]
        return "\n".join(lines)
    lines += ["## Overview", "", summary.get("overview", "").strip(), ""]
    for key, title in (("conflicting_findings", "Conflicting findings across papers"),
                       ("shared_data", "Studies that share data, cohorts or methods"),
                       ("further_evidence_needed", "Further evidence needed")):
        lines += [f"## {title}", ""]
        items = summary.get(key, [])
        if not items:
            lines += ["_None identified._", ""]
            continue
        for it in items:
            pids = ", ".join(it.get("paper_ids", []))
            lines.append(f"- {it.get('text', '').strip()}" + (f" _(papers: {pids})_" if pids else ""))
            lines.append(_cits("", it.get("citations", [])))
        lines.append("")
    if report:
        lines += [f"_Collection citations validated: {report.get('ok', 0) + report.get('corrected', 0)} of "
                  f"{report.get('total', 0)} ({report.get('invalid', 0)} removed)._", ""]
    return "\n".join(lines)
