"""The reviewing agent: Claude reads the paper, re-does the analysis with tools, writes a cited dossier."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import anthropic

from .config import Config, cost_usd
from .ingest import SourceIndex
from .schema import DOSSIER_SCHEMA
from .tools import TOOLS, ToolExecutor
from .validate import failure_hints, validate_dossier

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_DOC_PAGES = 100          # PDFs larger than this are read through tools only
MAX_ATTACHED_SUPP_PAGES = 60  # total supplement pages attached as documents

SYSTEM_PROMPT = """You are a meticulous scientific reviewer. Your job is to REPRODUCE and VERIFY a paper, not to summarize it: take the paper, its data and its methods, redo the analysis step by step where the materials allow, compare what you get with what the authors reported, and write a review dossier in which every statement points to its exact source.

## Evidence you may use
- Everything in the paper folder: the paper, README, data/, supplements/ (including any correction or erratum placed there; when a correction changes a number, use the corrected value and say so).
- Public datasets, code or records that the paper itself cites, via fetch_cited_resource, only when needed to redo an analysis.
- NEVER look for or use other people's assessments of the paper (peer reviews, commentaries, replication studies, corrections or retractions found elsewhere, re-analyses). Reach your own conclusions.
- Data files in the folder may be transcriptions of the paper's own tables (the README says so). Treat them as a check on transcription and arithmetic, not as independent confirmation.

## How to work
1. Read the paper, the README and every supplement. Identify the 4-8 central claims: the main conclusions in the abstract and the key quantitative results behind them.
2. For each claim, check it as deeply as the materials allow, in this order:
   a. Re-derive it from supplied data with run_python (recompute counts, percentages, frequencies, tests such as chi-square/Fisher/t-tests, confidence intervals, AUC/C statistics, survival estimates, effect sizes) and compare with the reported value.
   b. If only summary numbers exist, recompute what they imply (e.g. a p-value from reported counts, a percentage from n/N, a CI from an estimate and SE) and check internal consistency between abstract, text, tables, figure legends and corrections.
   c. Check whether methods can support the claim (design, sample size, multiple testing, confounding, circularity, overstated causal language).
3. Assign a verdict:
   - Verified: your own re-computation or cross-check reproduces the claim within rounding, and the method supports it.
   - Contradicted: the evidence conflicts with the claim (numbers do not reproduce beyond rounding, internal inconsistency, a correction changes it, or the analysis cannot support the conclusion).
   - Cannot be assessed: the data or code needed are not available or cannot be run. Never guess. Say exactly what is missing.
   Confidence must match the strength of the evidence.
4. Data and code check: list what you re-ran and reproduced, what failed to reproduce, and what could not be run (and why).
5. Reporting gaps: keep documented PROBLEMS (errors, inconsistencies, statistical flaws) separate from MISSING INFORMATION (things not reported or not available).
6. Questions for the authors, and a recommendation (Accept / Minor revision / Major revision / Reject) with a confidence level.

## Citations (scored strictly: a fabricated citation scores zero for its claim)
- Cite every claim, verdict, finding, gap and question. A citation = source file + exact address + verbatim quote.
- PDF: `page` is the 1-based PDF page index (the page order in the file, NOT the printed journal page number). Put section/table/figure names in `location`.
- Text, CSV and code files: `line`. Spreadsheets and R data: `sheet` and `row`, as shown by read_file. Analysis results: source = 'analysis/step_NN.out.txt', `line` = the printed line, quote = that printed line.
- `quote` must be copied exactly from what you saw in that place (5-40 words, or the exact cells/printed line). Do not paraphrase inside quotes and do not merge text from different places into one quote. Figure contents that are not text cannot be quoted: quote the figure legend instead.
- Use the search tool to confirm the exact wording and address of anything you are not sure about. Every citation is machine-checked against the files after you finish; wrong addresses are corrected and unfindable quotes are deleted.

## Efficiency (speed and cost are scored)
- Use parallel tool calls when checks are independent. Aim for about 8-16 tool calls in total.
- In run_python print only the numbers you need, with labels; do not dump whole tables.
- Do not re-read the attached PDFs with read_file unless you need exact wording for a citation; use search instead.

## Output
When you are done, reply with the final dossier as JSON that matches the required schema, written in {language}. No text outside the JSON."""


def _blocks_to_params(content) -> list:
    """Assistant content to send back unchanged (thinking blocks included)."""
    return list(content)


def _usage_dict(u) -> dict:
    return {
        "input_tokens": getattr(u, "input_tokens", 0) or 0,
        "output_tokens": getattr(u, "output_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
    }


class PaperReviewer:
    def __init__(self, client: anthropic.Anthropic, cfg: Config, log=print):
        self.client = client
        self.cfg = cfg
        self.log = log
        self.use_fallbacks = cfg.use_fallbacks

    # ------------------------------------------------------------------ inputs
    def _inventory(self, index: SourceIndex) -> str:
        lines = [f"Paper ID: {index.paper_dir.name}", "", "Files in the paper folder:"]
        for rel in index.paper_files():
            path = index.paper_dir / rel
            kind = index.kind(path)
            size = path.stat().st_size
            desc = f"- {rel} ({kind}, {size:,} bytes)"
            try:
                if kind == "pdf":
                    pages = index.pdf_pages(path)
                    desc += f", {len(pages)} PDF pages. First words of each page:"
                    for i, t in enumerate(pages, 1):
                        desc += f"\n    page {i}: {' '.join(t.split())[:90]!r}"
                elif kind in ("sheet", "rdata"):
                    if size <= 30_000_000:
                        parts = [f"{n!r} {r} rows x {c} cols" for n, r, c in index.table_summary(path)]
                        desc += "; " + "; ".join(parts[:30])
                elif kind in ("text", "notebook") and size <= 6_000:
                    body = index.text_lines(path)
                    desc += ", full content:\n" + "\n".join(f"    {i:>4}: {l}" for i, l in enumerate(body, 1))
                elif kind in ("text", "notebook"):
                    desc += f", {len(index.text_lines(path))} lines (use read_file)"
            except Exception as exc:  # noqa: BLE001
                desc += f" [could not inspect: {exc}]"
            lines.append(desc)
        return "\n".join(lines)

    def _document_blocks(self, index: SourceIndex, uploaded: list[str]) -> tuple[list, list[str]]:
        """Attach the paper (and small supplements) as PDF documents so the model sees figures and layout."""
        pdfs = [rel for rel in index.paper_files() if index.kind(index.paper_dir / rel) == "pdf"]
        main = [r for r in pdfs if Path(r).name.lower() == "paper.pdf"] or pdfs[:1]
        others = [r for r in pdfs if r not in main]
        attached, blocks, supp_pages = [], [], 0
        for rel in main + others:
            path = index.paper_dir / rel
            n = len(index.pdf_pages(path))
            if n > MAX_DOC_PAGES or path.stat().st_size > 30_000_000:
                continue
            if rel not in main:
                if supp_pages + n > MAX_ATTACHED_SUPP_PAGES:
                    continue
                supp_pages += n
            source = None
            try:
                meta = self.client.files.upload(file=(Path(rel).name, path.read_bytes(), "application/pdf"))
                uploaded.append(meta.id)
                source = {"type": "file", "file_id": meta.id}
            except Exception as exc:  # noqa: BLE001 - fall back to inline base64
                self.log(f"    Files API upload failed for {rel} ({exc}); sending inline.")
                source = {"type": "base64", "media_type": "application/pdf",
                          "data": base64.standard_b64encode(path.read_bytes()).decode("ascii")}
            blocks.append({"type": "document", "source": source, "title": rel})
            attached.append(rel)
        return blocks, attached

    # ------------------------------------------------------------------ API call
    def _call(self, messages: list, tools_enabled: bool, stats: dict):
        params = dict(
            model=self.cfg.model,
            max_tokens=self.cfg.max_tokens,
            system=SYSTEM_PROMPT.replace("{language}", self.cfg.language),
            messages=messages,
            tools=TOOLS,
            output_config={"effort": self.cfg.effort,
                           "format": {"type": "json_schema", "schema": DOSSIER_SCHEMA}},
            cache_control={"type": "ephemeral"},
        )
        if not tools_enabled:
            params["tool_choice"] = {"type": "none"}
        if self.use_fallbacks:
            params["betas"] = [FALLBACK_BETA]
            params["fallbacks"] = "default"
        t0 = time.time()
        try:
            with self.client.beta.messages.stream(**params) as stream:
                resp = stream.get_final_message()
        except anthropic.BadRequestError as exc:
            if self.use_fallbacks and "fallback" in str(exc).lower():
                self.log("    Server-side fallbacks not accepted for this account/model; continuing without them.")
                self.use_fallbacks = False
                return self._call(messages, tools_enabled, stats)
            raise
        stats["api_seconds"] += time.time() - t0
        stats["calls"] += 1
        model_used = getattr(resp, "model", self.cfg.model) or self.cfg.model
        u = _usage_dict(resp.usage)
        for k, v in u.items():
            stats["usage"][k] = stats["usage"].get(k, 0) + v
        stats["cost_usd"] += cost_usd(model_used, u)
        stats["models"].add(model_used)
        return resp

    @staticmethod
    def _final_json(resp) -> dict | None:
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        if not text:
            return None
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):]
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start:end + 1])
                except json.JSONDecodeError:
                    return None
        return None

    def _run_loop(self, messages, executor: ToolExecutor, stats: dict, max_turns: int) -> dict | None:
        turns = 0
        retries = 0
        while True:
            tools_enabled = turns < max_turns
            resp = self._call(messages, tools_enabled, stats)
            if resp.stop_reason == "refusal":
                details = getattr(resp, "stop_details", None)
                raise RuntimeError(f"model declined the request ({getattr(details, 'category', None)})")
            messages.append({"role": "assistant", "content": _blocks_to_params(resp.content)})
            tool_uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
            if tool_uses and resp.stop_reason == "tool_use":
                turns += 1
                results = []
                for tu in tool_uses:
                    args = tu.input if isinstance(tu.input, dict) else {}
                    self.log(f"    [{turns:>2}] {tu.name}: {self._describe(tu.name, args)}")
                    out, is_err = executor.run(tu.name, args)
                    results.append({"type": "tool_result", "tool_use_id": tu.id, "content": out, "is_error": is_err})
                if turns >= max_turns:
                    results.append({"type": "text", "text": "Tool budget reached. Do not call more tools: reply now "
                                                            "with the complete final dossier JSON."})
                messages.append({"role": "user", "content": results})
                continue
            dossier = None if resp.stop_reason == "max_tokens" else self._final_json(resp)
            if dossier is not None:
                return dossier
            if retries >= 2:
                return None
            retries += 1
            turns = max_turns  # no more tools: just the JSON
            messages.append({"role": "user", "content": (
                "Your reply was cut off. Reply again with the complete dossier JSON, more concisely."
                if resp.stop_reason == "max_tokens" else "Reply with the final dossier as JSON only.")})

    @staticmethod
    def _describe(name: str, args: dict) -> str:
        if name == "run_python":
            return args.get("purpose", "")[:100]
        if name == "search":
            return repr(args.get("query", ""))[:100]
        if name == "read_file":
            return f"{args.get('path')} {args.get('sheet') or ''} {args.get('start') or ''}-{args.get('end') or ''}"
        return args.get("url", "")[:100]

    # ------------------------------------------------------------------ public
    def review(self, paper_dir: Path, out_dir: Path) -> dict:
        out_dir.mkdir(parents=True, exist_ok=True)
        index = SourceIndex(paper_dir, out_dir)
        executor = ToolExecutor(index, timeout=self.cfg.python_timeout, allow_fetch=self.cfg.allow_fetch)
        stats = {"calls": 0, "api_seconds": 0.0, "usage": {}, "cost_usd": 0.0, "models": set()}
        t0 = time.time()
        uploaded: list[str] = []
        dossier, error, validation = None, None, None
        try:
            inventory = self._inventory(index)
            docs, attached = self._document_blocks(index, uploaded)
            task = (
                f"{inventory}\n\nAttached as PDF documents (in this order): {', '.join(attached) or 'none'}.\n\n"
                "Review this paper following your instructions: identify the central claims, re-do the analyses the "
                "materials allow, and return the cited dossier JSON."
            )
            messages = [{"role": "user", "content": docs + [{"type": "text", "text": task}]}]
            dossier = self._run_loop(messages, executor, stats, self.cfg.max_turns)
            if dossier is None:
                raise RuntimeError("the model did not return a parsable dossier")

            # Repair round: show the model the citations that failed and let it fix them.
            report = validate_dossier(json.loads(json.dumps(dossier)), index, drop_invalid=False)
            if report["invalid"] and self.cfg.repair_turns > 0:
                self.log(f"    {report['invalid']} of {report['total']} citations failed validation; repair round.")
                messages.append({"role": "user", "content": (
                    "An automatic checker compared every citation in your dossier with the files. These citations "
                    "could not be found at all (the quote does not occur in that file):\n"
                    + failure_hints(report, index)
                    + "\n\nFix each one: use search/read_file to find the exact wording and address, or remove the "
                      "citation (and change the verdict to 'Cannot be assessed' if no valid evidence remains). "
                      "Then reply with the complete corrected dossier JSON.")})
                repaired = self._run_loop(messages, executor, stats, self.cfg.repair_turns)
                if repaired:
                    dossier = repaired
            validation = validate_dossier(dossier, index, drop_invalid=True)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            self.log(f"    ERROR: {error}")
        finally:
            for fid in uploaded:
                try:
                    self.client.files.delete(fid)
                except Exception:  # noqa: BLE001
                    pass
        stats["models"] = sorted(stats["models"])
        stats["wall_seconds"] = round(time.time() - t0, 1)
        stats["cost_usd"] = round(stats["cost_usd"], 4)
        stats["tool_calls"] = len(executor.log)
        return {"paper_id": paper_dir.name, "dossier": dossier, "validation": validation, "error": error,
                "stats": stats, "tool_log": executor.log}
