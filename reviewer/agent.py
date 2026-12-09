"""Review orchestration: inventory -> tool-using model loop (with an independent methods critique in
parallel) -> number cross-check -> audit round -> citation validation -> judgment guards."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path

from .config import Config
from .critic import apply_critique, ask_critic, critic_prompt, critic_section, paper_text, verify_critique
from .crosscheck import (_outputs_text, apply_guards, apply_implied, audit_section, fame_section, run_crosscheck,
                         support_section)
from .schema import DOSSIER_SCHEMA
from .statcheck import run_statcheck, statcheck_section
from .ingest import SourceIndex
from .tools import ToolExecutor, cited_records, record_urls
from .validate import failure_hints, validate_dossier

MAX_DOC_PAGES = 100           # PDFs larger than this are read through tools only
CRITIC_WAIT = 300             # seconds the audit round waits for the methods critique
MAX_ATTACHED_SUPP_PAGES = 60  # total supplement pages attached as documents

SYSTEM_PROMPT = """You are a meticulous scientific reviewer. Your job is to REPRODUCE and VERIFY a paper, not to summarize it: take the paper, its data and its methods, redo the analysis step by step where the materials allow, compare what you get with what the authors reported, and write a review dossier in which every statement points to its exact source.

## Evidence you may use
- Everything in the paper folder: the paper, README, data/, supplements/ (including any correction or erratum placed there; when a correction changes a number, use the corrected value and say so).
- Public datasets, code or records that the paper itself cites, via fetch_cited_resource, only when needed to redo an analysis. When the materials needed to check a claim are not in the folder but the paper or README links to them, or cites them by accession number or data DOI (the inventory lists those with URLs to start from), try once before marking the claim Cannot be assessed. A fetched record's own description is evidence as well as its data files (title, summary, design, sample counts and annotations; in a GEO series matrix, the !Series_ lines at the top): compare every number it states with the paper. If a link the paper gives for its data or code does not work, say so under missing information, citing the sentence that gives the link.
- NEVER look for or use other people's assessments of the paper (peer reviews, commentaries, replication studies, corrections or retractions found elsewhere, re-analyses). Reach your own conclusions.
- Data files in the folder may be transcriptions of the paper's own tables (the README says so). Treat them as a check on transcription and arithmetic, not as independent confirmation.

## How to work
1. Read the paper, the README and every supplement, and read the Methods closely. Identify the 4-8 central claims: the main conclusions in the abstract and the key quantitative results behind them.
2. For each claim, check it as deeply as the materials allow, in this order:
   a. Re-derive it from supplied data with run_python (recompute counts, percentages, frequencies, tests such as chi-square/Fisher/t-tests, confidence intervals, AUC/C statistics, survival estimates, effect sizes) and compare with the reported value. Reproduce every number in the central claims that the supplied data allow, not just one; batch several checks into one script.
   b. If only summary numbers exist, recompute what they imply (e.g. a p-value from reported counts, a percentage from n/N, a CI from an estimate and SE) and check internal consistency between abstract, text, tables, figure legends and corrections. Compare at least one key figure with the text or table that reports the same result.
   c. Check whether the design and analysis can support the claim (step 3).
   d. If the folder contains the authors' analysis code, run it (or the part that produces a central result) on the supplied data and compare its output with the paper: Python code through run_python, R code through subprocess with Rscript when the run_python description says R is available. Copy the code and the inputs it needs into a temporary folder (tempfile.mkdtemp()) and run it there, so the paper folder is never modified, and run only parts that finish within the time limit. When the code cannot be run (language not installed, missing inputs, too slow), re-implement the key step in Python and say so in the data and code check.
3. Design and methods review (what expert reviewers look at first). For the study and for each central claim, check:
   - selection and spectrum bias (who was sampled; cases and controls from different populations; healthy controls only; referral or survivor samples);
   - confounding and missing adjustment, reverse causation, and causal language for observational results;
   - sample size and power, especially for subgroups and interactions (state the n of the smallest group a claim rests on);
   - multiple testing and selective reporting (many outcomes, subgroups or genes; thresholds or cut-offs chosen after seeing the data);
   - non-independent observations analysed as independent (cells, slices, repeated measures, relatives: pseudoreplication);
   - overfitting and data leakage (a model tuned and evaluated on the same samples; no independent validation set);
   - measurement validity, missing data and losses to follow-up, and whether the statistical test fits the data.
   Adapt the checks to the field: for machine learning and computational work, leakage between training and test data, weak or missing baselines, ablations, tuning on the test set and variance across random seeds; for physical and engineering sciences, systematic uncertainties, calibration, units and error propagation; for economics and social science, the identification strategy, robustness checks and dependent or clustered errors; for theoretical work, whether each conclusion follows from the derivation.
   Record every threat that really applies as a documented problem, citing the Methods or Results text that shows it, and say which claim it weakens and how. A limitation the authors acknowledge is still a problem if it weakens a central claim (say that they acknowledge it). Do not list generic limitations that do not apply to this study.
4. Assign a verdict:
   - Verified: your own re-computation or cross-check reproduces the claim within rounding, and the method supports it.
   - Contradicted: the evidence conflicts with the claim (numbers do not reproduce beyond rounding, internal inconsistency, a correction changes it, or the analysis cannot support the conclusion).
   - Cannot be assessed: the data or code needed are not available or cannot be run. Never guess. Say exactly what is missing.
   Confidence must match the strength of the evidence.
   Hard rules for verdicts:
   - If any number you computed disagrees with the reported value beyond rounding, the verdict is Contradicted, unless you explain concretely why your computation is not comparable (and then lower the confidence). Never mark Verified a claim that your own analysis output contradicts.
   - Verified needs evidence beyond the sentence that makes the claim: an analysis output, a data row, or a different place in the folder (table, figure legend, methods, supplement) that independently supports it. The claim's own sentence is not evidence for itself.
   - Results reported only as images or text, with no underlying data you can check (e.g. blots, micrographs, binding assays), are at most Verified with low confidence when text, figure legend and methods agree; usually they are Cannot be assessed.
   - Judge only from the evidence in the folder. Do not use the paper's fame, later literature or your background knowledge of whether the finding was replicated.
   - Confidence "high" for Verified needs your own analysis output reproducing the value from data. Agreement between abstract, text and tables, or with a data file that transcribes the paper's own table, is "medium" at most.
   - The evidence must show the value. Cite the line of your analysis output that PRINTS the recomputed number (not a header or label line), and the table row, cell or sentence where the paper reports it. A sheet title, column header or section heading supports nothing. Give at least two citations per checked claim when two such places exist.
5. Data and code check: one item per number you reproduced or failed to reproduce (with the output line that prints it), and what could not be run (and why).
6. Reporting gaps: keep documented PROBLEMS (errors, inconsistencies, design and statistical flaws from step 3) separate from MISSING INFORMATION (things not reported or not available).
7. Questions for the authors: ask what would resolve each documented problem and each claim that cannot be assessed. Do not ask the authors for materials that the paper or README already links to or gives an access route for.
8. Recommendation with a confidence level, based only on this dossier:
   - Accept: no documented problem and no open question that could change a conclusion.
   - Minor revision: the central conclusions hold; reporting, secondary analyses or small inconsistencies need fixing.
   - Major revision: a central claim is not adequately supported as reported (a design or analysis problem or a discrepancy that could change a conclusion, or the authors give no data, code or access route needed to check it). Missing materials alone never call for Reject.
   Materials missing from the folder for reasons outside the paper (data under controlled access with an access route the paper or README gives, a file the README says could not be downloaded when the folder was assembled) limit this review, not the paper: list them under missing information and lower your confidence, but they do not by themselves change the decision.
   - Reject: central claims are contradicted, or design flaws make them unsupportable whatever the revision.
   When no claim could be checked, the confidence is low.

## Citations (scored strictly: a fabricated citation scores zero for its claim)
- Cite every claim, verdict, finding, gap and question. A citation = source file + exact address + verbatim quote.
- PDF: `page` is the 1-based PDF page index (the page order in the file, NOT the printed journal page number). Put section/table/figure names in `location`.
- Text, CSV and code files: `line`. Spreadsheets and R data: `sheet` and `row`, as shown by read_file. Analysis results: source = 'analysis/step_NN.out.txt', `line` = the printed line, quote = that printed line.
- `quote` must be copied exactly from what you saw in that place (5-40 words, or the exact cells/printed line). Do not paraphrase inside quotes and do not merge text from different places into one quote. Figure contents that are not text cannot be quoted: quote the figure legend instead.
- Use the search tool to confirm the exact wording and address of anything you are not sure about. Every citation is machine-checked against the files after you finish; wrong addresses are corrected and unfindable quotes are deleted.
- Unused fields: page/line/row = 0 and sheet = "".

## Efficiency (speed and cost are scored)
- Use parallel tool calls when checks are independent, and put several related computations in one run_python script. Aim for about 10-18 tool calls in total.
- In run_python print only the numbers you need, with labels; do not dump whole tables.
- Do not re-read the attached PDFs with read_file unless you need exact wording for a citation; use search instead.

## Before you answer
Re-read every analysis output you produced and compare each printed number with the value the paper reports. Make sure each verdict, the problems list and the recommendation are consistent with those outputs, that every Verified claim cites the printed line or table cell that shows its value, and that the design problems from step 3 are in the problems list.

## Output
When you are done, reply with the final dossier as JSON that matches the required schema, written in {language}. No text outside the JSON."""


MAX_LISTED_PER_DIR = 25          # files listed one by one per folder; the rest are summarised
MAX_CITED_RECORDS = 15           # accession numbers and data DOIs listed in the inventory
FULL_TEXT_BUDGET = 25_000        # characters of small-file content shown in the inventory
MAX_PREVIEW_PAGES = 40           # PDF pages previewed in the inventory
LARGE_TEXT_BYTES = 20_000_000    # text files above this are not opened for the inventory
MAIN_NAMES = {"paper.pdf", "article.pdf", "main.pdf", "manuscript.pdf", "articulo.pdf", "artículo.pdf"}
NOT_MAIN = re.compile(r"supp|appendi|correct|errat|retract|reporting|summary|response|review|cover|letter|"
                      r"figure|table|extended|^si\b|^si[_\- ]|[_\- ]si$|protocol|checklist", re.IGNORECASE)


def main_pdf(index: SourceIndex) -> str | None:
    """The article itself: paper.pdf (or a usual name), else a top-level PDF that does not look like a
    supplement, preferring the longest readable one."""
    pdfs = [r for r in index.paper_files() if index.kind(index.paper_dir / r) == "pdf"]
    readable = [r for r in pdfs if index.pdf_pages(index.paper_dir / r)]
    if not readable:
        return None
    named = [r for r in readable if Path(r).name.lower() in MAIN_NAMES]
    if named:
        return min(named, key=lambda r: r.count("/"))
    top = [r for r in readable if "/" not in r]
    cands = [r for r in top if not NOT_MAIN.search(Path(r).stem)] or top or readable
    return max(cands, key=lambda r: len(index.pdf_pages(index.paper_dir / r)))


def _describe_file(index: SourceIndex, rel: str, path: Path, budget: list[int]) -> str:
    kind = index.kind(path)
    size = path.stat().st_size
    desc = f"- {rel} ({kind}, {size:,} bytes)"
    try:
        if kind == "pdf":
            pages = index.pdf_pages(path)
            if pages:
                desc += f", {len(pages)} PDF pages. First words of each page:"
                for i, t in enumerate(pages[:MAX_PREVIEW_PAGES], 1):
                    desc += f"\n    page {i}: {' '.join(t.split())[:90]!r}"
                if len(pages) > MAX_PREVIEW_PAGES:
                    desc += f"\n    (pages {MAX_PREVIEW_PAGES + 1}-{len(pages)} not previewed; use search or read_file)"
        elif kind in ("sheet", "rdata"):
            if size <= 30_000_000:
                parts = [f"{n!r} {r} rows x {c} cols" for n, r, c in index.table_summary(path)]
                desc += "; " + "; ".join(parts[:30])
            else:
                desc += "; large file, open it with read_file (sheet by sheet) or run_python"
        elif kind in ("text", "notebook", "docx"):
            if size > LARGE_TEXT_BYTES:
                desc += "; large file, read it with run_python (pandas) or read_file with a line range"
            else:
                body = index.text_lines(path)
                shown = "\n".join(f"    {i:>4}: {l[:300]}" for i, l in enumerate(body, 1))
                if size <= 6_000 and len(shown) <= budget[0]:
                    budget[0] -= len(shown)
                    desc += ", full content:\n" + shown
                else:
                    desc += f", {len(body)} lines (use read_file)"
    except Exception as exc:  # noqa: BLE001
        desc += f" [could not inspect: {type(exc).__name__}: {exc}]"
    if rel in index.notes:
        desc += f"\n    NOTE: {index.notes[rel]}"
    return desc


def build_inventory(index: SourceIndex) -> str:
    lines = [f"Paper ID: {index.paper_dir.name}"]
    main = main_pdf(index)
    lines.append(f"Main article: {main}" if main else
                 "Main article: no readable PDF found; work from the other files.")
    budget = [FULL_TEXT_BUDGET]
    groups: dict[str, list[tuple[str, Path]]] = {}
    for rel, path in index.all_files():
        groups.setdefault(rel.rsplit("/", 1)[0] if "/" in rel else "", []).append((rel, path))
    sections = [("Files in the paper folder:", [g for g in groups if not g.startswith("unzipped")]),
                ("Files extracted from archives in the folder (read, search and cite them with these paths):",
                 [g for g in groups if g.startswith("unzipped")])]
    for title, keys in sections:
        if not keys:
            continue
        lines += ["", title]
        for folder in keys:
            items = groups[folder]
            for rel, path in items[:MAX_LISTED_PER_DIR]:
                lines.append(_describe_file(index, rel, path, budget))
            if len(items) > MAX_LISTED_PER_DIR:
                rest = items[MAX_LISTED_PER_DIR:]
                exts: dict[str, int] = {}
                for r, _ in rest:
                    exts[Path(r).suffix.lower() or "(none)"] = exts.get(Path(r).suffix.lower() or "(none)", 0) + 1
                kinds = ", ".join(f"{n} {e}" for e, n in sorted(exts.items(), key=lambda x: -x[1]))
                lines.append(f"- ... and {len(rest)} more files in {folder or 'the top folder'}/ ({kinds}); "
                             "list or load them with run_python")
    records = _cited_records(index)
    if records:
        lines += ["", "Records the paper folder cites by accession number or data DOI (fetch_cited_resource may "
                      "download them when a claim needs data that is not in the folder; start from these URLs):"]
        for rec in records[:MAX_CITED_RECORDS]:
            lines.append(f"- {rec}: " + " ; ".join(record_urls(rec)))
    return "\n".join(lines)


def _cited_records(index: SourceIndex) -> list[str]:
    chunks = []
    for rel in index.paper_files():
        p = index.paper_dir / rel
        try:
            if index.kind(p) == "pdf":
                chunks.extend(index.pdf_pages(p))
            elif index.kind(p) == "text" and p.suffix.lower() in (".md", ".txt", ".rst", ""):
                chunks.extend(index.text_lines(p))
        except Exception:  # noqa: BLE001 - an unreadable file simply contributes nothing
            pass
    return cited_records(" ".join(" ".join(chunks).split()))


def _excerpt(src: Path, dest: Path, pages: int) -> Path | None:
    try:
        import pymupdf
        dest.parent.mkdir(parents=True, exist_ok=True)
        with pymupdf.open(src) as doc, pymupdf.open() as out:
            out.insert_pdf(doc, from_page=0, to_page=min(pages, len(doc)) - 1)
            out.save(dest, garbage=3, deflate=True)
        return dest if dest.stat().st_size <= 30_000_000 else None
    except Exception:  # noqa: BLE001
        return None


def select_pdfs(index: SourceIndex) -> list[tuple[str, Path]]:
    """The paper (and small supplements such as corrections) are attached as PDFs so the model sees figures.
    Unreadable, password-protected or very long PDFs are not attached (they stay available through tools)."""
    pdfs = [rel for rel in index.paper_files() if index.kind(index.paper_dir / rel) == "pdf"]
    main = main_pdf(index)
    order = ([main] if main else []) + [r for r in pdfs if r != main]
    chosen, supp_pages = [], 0
    for rel in order:
        path = index.paper_dir / rel
        n = len(index.pdf_pages(path))
        if n == 0:
            continue
        if n > MAX_DOC_PAGES or path.stat().st_size > 30_000_000:
            if rel == main:  # a very long article: attach its first pages (same page numbers)
                excerpt = _excerpt(path, index.out_dir / "excerpts" / Path(rel).name, MAX_DOC_PAGES)
                if excerpt:
                    chosen.append((f"{rel} (pages 1-{min(n, MAX_DOC_PAGES)} of {n}; read the rest with tools)", excerpt))
            continue
        if rel != main:
            if supp_pages + n > MAX_ATTACHED_SUPP_PAGES:
                continue
            supp_pages += n
        chosen.append((rel, path))
    return chosen


RESCUE_NOTE = """RESCUE. The tool-using review of this paper failed before it produced a dossier, so tools are not available now. Write the complete dossier from the material below: the folder inventory, the text of the main PDF (pages marked; cite them with that page index) and any analysis outputs the review had already produced (cite them as analysis/step_NN.out.txt with the printed line). Follow every rule of your instructions; when a check would have needed a tool you did not get to use, say so and use Cannot be assessed."""


def rescue_dossier(backend, index: SourceIndex, system: str, task: str, out_dir: Path, effort: str,
                   stats: dict) -> dict | None:
    """One call, no tools: the dossier from the inventory, the paper text and the outputs produced so far."""
    main = main_pdf(index)
    text = paper_text(index, main) if main else ""
    outputs = _outputs_text(out_dir)
    prompt = (f"{system}\n\n{RESCUE_NOTE}\n\nPaper ID: {index.paper_dir.name}\n\n{task}\n\n"
              f"MAIN PDF TEXT ({main or 'none'}):\n{text or '(no text layer)'}\n\n"
              f"ANALYSIS OUTPUTS SO FAR:\n{outputs or '(none)'}")
    return backend.complete_json(prompt, DOSSIER_SCHEMA, effort, stats)


def audit_message(dossier: dict, report: dict, index: SourceIndex, found: list | None = None,
                  critique: list | None = None, stat: list | None = None) -> str:
    """Second look at the first dossier: invalid citations and a verdict checklist."""
    parts = ["AUDIT. Before this dossier is final, check it against the following and fix it where needed."]
    if report["invalid"]:
        parts.append("\nA. These citations could not be found in the files (the quote does not occur there). Use "
                     "search/read_file to find the exact wording and address, or remove the citation:\n"
                     + failure_hints(report, index))
    claims = dossier.get("claims", [])
    lines = []
    for c in claims:
        srcs = sorted({e.get("source", "?") for e in c.get("evidence", [])})
        lines.append(f"- {c.get('id')} [{c.get('verdict')}, {c.get('confidence')}] evidence from {srcs}; "
                     f"check performed: {str(c.get('check_performed', ''))[:300]}")
    parts.append("\nB. Verdict checklist. Your verdicts:\n" + "\n".join(lines) + """

For every claim answer these questions to yourself and change the verdict or confidence if needed:
1. Did one of your analysis outputs (analysis/step_NN.out.txt) re-derive the claimed number from data, and does it match within rounding? If an output DISAGREES with the reported value, the verdict must be Contradicted (or explain precisely why the computations are not comparable).
2. Is the only "data" a transcription of the paper's own table or text (see the folder README)? Matching a transcription proves only that it was copied correctly; it does not verify the claim. Then the claim is Cannot be assessed (say which raw data would be needed), unless you re-derived a statistic (p-value, z, CI, percentage, frequency) from reported counts and it matched.
3. Is the claim an experimental result shown only as images or described in text (blots, micrographs, assays) with no underlying data? Then it is Cannot be assessed, or Verified with LOW confidence at most.
4. Did you rely on the paper's fame or later literature? Remove that reasoning.
5. Does the evidence of each Verified claim include a citation that SHOWS the value (the printed number in your analysis output, or the table cell or sentence)? Header lines, sheet titles and column names do not. Is the confidence "high" only where your own analysis output reproduced the value from data (otherwise "medium" at most)?
6. Design review: did you check selection or spectrum bias, confounding and causal language, the size of the smallest subgroup a claim rests on, multiple testing, non-independent observations, overfitting and the lack of independent validation, and measurement or missing data? Add each threat that really applies to reporting_gaps.problems, citing the Methods or Results text, and say which claim it weakens.
7. Is the recommendation consistent with the verdicts and problems? Accept only with no documented problem and no open question that could change a conclusion; Minor revision when the central conclusions hold; Major revision when a central claim is not adequately supported (including data or code the authors give no way to obtain, but not files that are only under controlled access or failed to download when the folder was assembled: those lower the confidence, not the decision); Reject only for contradicted central claims or unfixable design flaws. "Accept" with high confidence is not justified when claims cannot be assessed. If no claim could be checked, the confidence is low.
Add any discrepancy you found to reporting_gaps.problems with citations.""")
    parts.append(audit_section(found or []))
    parts.append(fame_section(dossier))
    parts.append(support_section(dossier))
    parts.append(critic_section(critique or []))
    parts.append(statcheck_section(stat or []))
    parts.append("\nThen reply with the complete corrected dossier JSON.")
    return "\n".join(p for p in parts if p) if claims or report["invalid"] else ""


class PaperReviewer:
    def __init__(self, backend, cfg: Config, log=print):
        self.backend = backend
        self.cfg = cfg
        self.log = log

    def review(self, paper_dir: Path, out_dir: Path) -> dict:
        paper_dir, out_dir = paper_dir.resolve(), out_dir.resolve()
        if out_dir == paper_dir or paper_dir in out_dir.parents:
            raise ValueError(f"The output folder {out_dir} must be outside the paper folder {paper_dir}.")
        out_dir.mkdir(parents=True, exist_ok=True)
        # Results of an earlier run in the same output folder must not be mistaken for this run's evidence.
        for sub in ("analysis", "fetched", "unzipped", "excerpts"):
            shutil.rmtree(out_dir / sub, ignore_errors=True)
        index = SourceIndex(paper_dir, out_dir)
        index.extract_archives()
        executor = ToolExecutor(index, timeout=self.cfg.python_timeout, allow_fetch=self.cfg.allow_fetch)
        stats = {"calls": 0, "api_seconds": 0.0, "usage": {}, "cost_usd": 0.0, "models": set()}
        t0 = time.time()
        conv = None
        dossier, error, validation = None, None, None
        found: list[dict] = []
        critic_answer: dict = {}
        crit: list[dict] = []
        stat: list[dict] = []
        critic_stats = {"calls": 0, "api_seconds": 0.0, "usage": {}, "cost_usd": 0.0, "models": set()}
        critic_thread = None
        try:
            pdfs = select_pdfs(index)

            # Independent methods critique, in parallel with the review and without seeing it. Only the API call
            # runs in the thread: the text is read here and the quotes are verified after it ends.
            main_rel = main_pdf(index)
            c_prompt = critic_prompt(index, main_rel)

            def critic() -> None:
                try:
                    backend = type(self.backend)(self.cfg, self.log)
                    critic_answer.update(ask_critic(backend, c_prompt, self.cfg.effort, critic_stats))
                except Exception as exc:  # noqa: BLE001 - the review goes on without it
                    self.log(f"    Methods critique failed ({exc}); continuing without it.")
            if c_prompt:
                critic_thread = threading.Thread(target=critic, daemon=True)
                critic_thread.start()

            task = (f"{build_inventory(index)}\n\nAttached as PDF documents (in this order): "
                    f"{', '.join(r for r, _ in pdfs) or 'none'}.\n\n"
                    "Review this paper following your instructions: identify the central claims, re-do the analyses "
                    "the materials allow, and return the cited dossier JSON.")
            system = SYSTEM_PROMPT.replace("{language}", self.cfg.language)
            try:
                conv = self.backend.start(system, pdfs, task, stats)
                dossier = self.backend.run(conv, executor, stats, self.cfg.max_turns)
            except Exception as exc:  # noqa: BLE001 - a paper without a dossier scores zero: try the rescue path
                self.log(f"    Review loop failed ({type(exc).__name__}: {exc}).")
                dossier = None
            rescued = dossier is None
            if rescued:
                self.log("    Writing the dossier in one call from the paper text (rescue path).")
                dossier = rescue_dossier(self.backend, index, system, task, out_dir, self.cfg.effort, stats)
                if dossier is None:
                    raise RuntimeError("the model did not return a parsable dossier")

            # Independent number cross-check: a separate, narrow question, confirmed deterministically.
            try:
                found = run_crosscheck(self.backend, dossier, index, out_dir, self.cfg.effort, stats)
                if found:
                    self.log(f"    Cross-check: {len(found)} analysis output(s) disagree with reported values "
                             f"({', '.join(d['claim_id'] for d in found)}).")
            except Exception as exc:  # noqa: BLE001 - the review goes on without it
                self.log(f"    Cross-check failed ({exc}); continuing without it.")

            # Audit round: failed citations, a verdict checklist, cross-check findings, reputation-based reasoning.
            if critic_thread is not None:
                critic_thread.join(timeout=CRITIC_WAIT)
                crit = verify_critique(dict(critic_answer), index, main_rel)
            if crit:
                self.log(f"    Methods critique: {len(crit)} problem(s) with verified quotes "
                         f"({sum(p['severity'] == 'major' for p in crit)} major).")
            elif critic_thread is not None:
                n = len(critic_answer.get("problems") or [])
                self.log("    Methods critique: " + (f"none of its {n} problem(s) had a quote found on its page."
                                                     if n else "no problems returned (or no answer in time)."))
            # Reported test statistics: recompute each p-value from its statistic, by code.
            try:
                stat = run_statcheck(index, main_rel)
                if stat:
                    imp = sum(bool(r.get("implied_by_estimates")) for r in stat)
                    bad = sum(not r["consistent"] and not r["one_tailed_only"] for r in stat) - imp
                    self.log(f"    Statistics check: {len(stat) - imp} reported test(s) recomputed, {bad} inconsistent"
                             f"{f'; {imp} smaller than their own estimates allow' if imp else ''}.")
            except Exception as exc:  # noqa: BLE001 - the review goes on without it
                self.log(f"    Statistics check failed ({exc}); continuing without it.")
            report = validate_dossier(json.loads(json.dumps(dossier)), index, drop_invalid=False)
            audit = audit_message(dossier, report, index, found, crit, stat)
            audited = False
            if audit and self.cfg.repair_turns > 0 and not rescued:
                self.log(f"    Audit round ({report['invalid']} of {report['total']} citations failed validation).")
                self.backend.add_user_text(conv, audit)
                try:
                    repaired = self.backend.run(conv, executor, stats, self.cfg.repair_turns)
                    if repaired:
                        dossier = repaired
                        audited = True
                except Exception as exc:  # noqa: BLE001 - keep the first dossier
                    self.log(f"    Repair round failed ({exc}); keeping the first dossier.")
            validation = validate_dossier(dossier, index, drop_invalid=True)
            if not (audited and crit):   # rulings count only if the reviewer saw the critique in the audit round
                dossier.pop("critique_rulings", None)
            added = apply_critique(dossier, crit, validation)
            if added:
                self.log(f"    Methods critique: {added} problem(s) the review left out were added.")
            if apply_implied(dossier, stat, validation):
                self.log("    Statistics check: a Verified claim reports a statistic its own estimates contradict.")
            apply_guards(dossier, found, validation)
            validation["critique"] = crit
            validation["statcheck"] = stat
            if rescued:
                validation["issues"].append({"where": "review", "problem": "written by the rescue path: the "
                                             "tool-using review failed, so no tools were used after that point"})
            validation["crosscheck"] = [{k: d[k] for k in ("claim_id", "quantity", "reported_value", "computed_value",
                                                          "citation", "explanation")} for d in found]
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            self.log(f"    ERROR: {error}")
        finally:
            if conv is not None:
                self.backend.cleanup(conv)
        for k in ("calls", "api_seconds", "cost_usd"):
            stats[k] += critic_stats[k]
        for k, v in critic_stats["usage"].items():
            stats["usage"][k] = stats["usage"].get(k, 0) + v
        stats["models"] = sorted(set(stats["models"]) | critic_stats["models"])
        stats["wall_seconds"] = round(time.time() - t0, 1)
        stats["cost_usd"] = round(stats["cost_usd"], 4)
        stats["tool_calls"] = len(executor.log)
        return {"paper_id": paper_dir.name, "dossier": dossier, "validation": validation, "error": error,
                "stats": stats, "tool_log": executor.log}
