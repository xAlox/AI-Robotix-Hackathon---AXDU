# Evidence-Traced Paper Reviewer

[![tests](https://github.com/xAlox/evidence-traced-paper-reviewer/actions/workflows/tests.yml/badge.svg)](https://github.com/xAlox/evidence-traced-paper-reviewer/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

An AI system that **reproduces** scientific papers instead of summarizing them. For each paper folder it reads the paper, its supplements, data and code, re-does the analyses that the materials allow, and writes a review dossier in which **every finding points to an exact, machine-verified source location**.

Built for the AI Robotix Hackathon (Kaggle, December 2026).

- **Traceable:** every citation (file + page, line or row + verbatim quote) is checked against the real files; what cannot be found is removed, never shown.
- **Reproduces, not summarizes:** the agent re-runs analyses in Python on the supplied data, and its scripts and printed outputs are saved and cited as evidence.
- **Judgment that does not depend on the model agreeing:** an independent methods critic looks for design flaws without seeing the review, an independent number cross-check catches computed disagreements, and deterministic guards turn them into "Contradicted" and keep the recommendation consistent with the evidence.
- **Free and robust:** runs on the Gemini free tier or on Claude (tested on the real API: the five starter papers for $2.04 in under six minutes), moves to the next model when one is overloaded or out of quota, and handles messy folders (archives, Word, Excel, scanned or locked PDFs, 1,500-file folders).

![The pipeline: a paper folder is ingested into citable pages, lines and rows; a review agent re-runs the analyses; code checks every citation, number and verdict; an independent methods critic and an audit round feed deterministic guards; the output is a dossier per paper and a collection summary.](docs/pipeline.png)

**See an example:** [`examples/`](examples/) holds four complete, unedited reviews by `claude-opus-5-5` of synthetic papers with a known answer (three with planted errors, one clean) and their [collection summary](examples/collection_summary.md).

## Contents

- [At a glance](#at-a-glance): the rubric, criterion by criterion, with the evidence
- [Quick start (one command)](#quick-start-one-command): install, keys, recommended settings, options
- [Output](#output): what is written for each paper and for the collection
- [How it works](#how-it-works)
  - [1. Ingest](#1-ingest-deterministic) · [2. Review agent](#2-review-agent) · [2b. Methods critique](#2b-independent-methods-critique-in-parallel) · [3. Citation validator](#3-citation-validator-the-key-to-traceability)
  - [4. Number cross-check](#4-independent-number-cross-check-the-key-to-judgment) · [5. Audit round](#5-audit-round) · [6. Guards](#6-final-validation-and-judgment-guards) · [7. Collection summary](#7-rendering-and-collection-summary) · [Speed and cost design](#speed-and-cost-design)
- [Run details](#run-details): models, time and cost per paper and per collection
  - [Starter collection on the Claude API](#starter-collection-on-the-claude-api) · [Opus or Sonnet on papers with a known answer](#opus-or-sonnet-on-papers-with-a-known-answer) · [Claude and the Gemini free tier compared](#claude-and-the-gemini-free-tier-compared)
- [Documented failures](#documented-failures)
  - [1. A verdict the agent's own numbers contradicted](#1-a-verdict-the-agents-own-numbers-contradicted)
  - [2. A Claude path that passed every offline test and failed on the real API](#2-a-claude-path-that-passed-every-offline-test-and-failed-on-the-real-api)
  - [3. A download that "worked" but saved a CAPTCHA](#3-a-download-that-worked-but-saved-a-captcha)
- [Testing](#testing)
  - [Synthetic papers with a known answer](#synthetic-papers-with-a-known-answer) · [What each test checks](#what-each-test-checks)
- [Competition rules](#competition-rules) · [Repository layout](#repository-layout) · [Limitations](#limitations) · [Credits](#credits) · [License](#license)

## At a glance

Where each criterion of the evaluation rubric is addressed, and the measured evidence:

| Criterion | What the system does | Evidence |
| --- | --- | --- |
| **Review quality** | Re-derives the paper's numbers from the supplied data with saved Python scripts, runs the authors' code when given, fetches data the paper cites, recomputes every reported test statistic, and runs an independent methods critique | Every planted error found in the [examples](examples/) (4 in T01, 1 in T08, 6 in T09) plus two we did not plant; on the starter papers, the reported Z = 2.44 of Strittmatter contradicted by its own numbers and two count inconsistencies in Parsons ([Run details](#run-details)) |
| **Traceability** | Every citation (file + page, line or row + verbatim quote) is checked against the real file by code; a wrong address is corrected, a quote found nowhere is removed | 298 of 298 citations valid in the Claude runs (160 on the starter papers, 138 in the examples), none removed; [`tests/check_examples.py`](tests/check_examples.py) re-checks the examples offline |
| **Judgment under uncertainty** | "Cannot be assessed" when the evidence is missing; deterministic guards turn a computed disagreement into Contradicted and keep the recommendation consistent with the verdicts | No false alarm on the clean paper (T02); controlled-access papers (Meigs, Mathys) reviewed as Cannot be assessed with low confidence instead of guessed |
| **Speed** | Papers in parallel, the methods critic in a background thread, prompt caching, a cap on tool turns | 65-177 s per paper on Claude; the five starter papers in 349 s |
| **Cost** | Cached paper context, one short cross-check call, plain-code checks | $0.26-0.60 per paper on Claude (measured); $0 on the Gemini free tier |
| **Reproducibility** | One command on a paper folder or a collection; keys from environment variables; any folder layout | Eight offline tests (no key), seven of them in CI on Python 3.11 and 3.14 |
| **Writeup clarity** | Every stage explained with its reason; three failures documented with what went wrong, why, and the fix that worked | [How it works](#how-it-works), [Documented failures](#documented-failures), [Run details](#run-details) |

<sub>[↑ Back to contents](#contents)</sub>

---

## Quick start (one command)

```bash
pip install -r requirements.txt
# put your key in .env (see .env.example) or export GEMINI_API_KEY=...   (or ANTHROPIC_API_KEY=...)
python review.py path/to/collection
```

The system runs on **Google Gemini** (default) or **Anthropic Claude**. With `--provider auto` (default) it uses Gemini when `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) is set, otherwise Claude with `ANTHROPIC_API_KEY`.

**Recommended settings** (measured on 9 December 2026, see [Run details](#run-details)):

| Key | Command | Per paper |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` (default Claude model: found every planted error) | `python review.py path/to/collection --provider claude` (`claude-opus-5-5`) | 65-177 s, $0.26-0.47 on the synthetic papers |
| `ANTHROPIC_API_KEY` (about 60% cheaper; missed one planted error of ten, see [Opus or Sonnet](#opus-or-sonnet-on-papers-with-a-known-answer)) | `python review.py path/to/collection --provider claude --model claude-sonnet-5-5` | 58-63 s, $0.17-0.18 on the synthetic papers; 86-146 s, $0.27-0.60 on the starter papers |
| `GEMINI_API_KEY` (default provider) | `python review.py path/to/collection` (`gemini-4-hydrogen`, then smaller models when overloaded) | $0 on the free tier; slower and more lenient when the free tier falls back to its smallest model |

`path/to/collection` can be a whole collection (one sub-folder per paper) or a single paper folder in the competition format:

```
<paper_id>/
  paper.pdf
  README.md
  data/          (optional: tables, datasets, code)
  supplements/   (optional)
```

Other layouts work too: a main PDF with another name (`article.pdf`, `Smith2021.pdf`; supplements and appendices are recognised by name), no README, a folder with a README but no PDF, nested data folders, a collection inside one extra folder (an extracted ZIP). Loose files at the collection root (instructions, a sources list, even a PDF), `__MACOSX`, hidden folders and folders with neither a PDF nor a README are not treated as papers; skipped folders are listed when the run starts.

Useful options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--out DIR` | `outputs` | Where results are written |
| `--provider P` | `auto` | `gemini`, `claude` or `auto` |
| `--model ID` | `gemini-4-hydrogen` / `claude-opus-5-5` | Any model ID of the chosen provider |
| `--effort LEVEL` | `medium` | `low`, `medium`, `high`, `xhigh`, `max` |
| `--workers N` | `3` | Papers reviewed in parallel |
| `--max-turns N` | `24` | Tool-using turns per paper |
| `--language L` | `English` | Language of the dossiers (e.g. `Spanish`) |
| `--no-fetch` | off | Do not download resources cited by the paper |
| `--summary-only` | off | Review nothing: write the collection summary from the dossiers already in `--out` |

**Environment variables:** `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) for Gemini, or `ANTHROPIC_API_KEY` for Claude. Optional `REVIEW_PROVIDER`, `REVIEW_MODEL`, `REVIEW_EFFORT`. A `.env` file next to `review.py` is read automatically. No key is stored in this repository.

**Requirements:** Python 3.11+ (the tests run on 3.11 and 3.14) and the packages in `requirements.txt`. R is not needed: R data files (`.rda`, `.rds`) are read with `pyreadr`, and R analyses are re-implemented in Python.

<sub>[↑ Back to contents](#contents)</sub>

## Output

```
outputs/
  collection_summary.md / .json   conflicts across papers, shared data, further evidence needed
  run_report.json                 time, tokens and cost per paper
  <paper_id>/
    dossier.md                    the review dossier (human-readable)
    dossier.json                  the same, structured
    validation.json               result of the citation check (what was corrected or removed)
    run_log.json                  every tool call, timing, tokens, cost
    analysis/step_NN.py           every re-analysis script the agent ran ...
    analysis/step_NN.out.txt      ... and its printed output (cited as evidence)
    fetched/                      public resources the paper cites, if any were downloaded
    unzipped/                     contents of archives found in the paper folder, if any
```

A complete example, with its analysis scripts and outputs, is in [`examples/T01_planted_errors/`](examples/T01_planted_errors/dossier.md), and a collection summary in [`examples/collection_summary.md`](examples/collection_summary.md).

Each dossier contains: **Summary** (150 words or fewer), **Main claims** (numbered, each with where the paper makes it), **Evidence check** (Verified / Contradicted / Cannot be assessed, with confidence, the check performed, and citations), **Data and code check** (reproduced / failed / could not be run), **Reporting gaps** (documented problems kept separate from missing information), **Questions for the authors**, and a **Recommendation** (Accept / Minor revision / Major revision / Reject) with confidence.

Every citation has the form `paper_id/source` + page, line or sheet/row + location + verbatim quote, for example:

```
`T01_planted_errors/paper.pdf` (p. 1, Abstract): "Mean SBP fell by 12.4 mmHg with drug X and by 4.1 mmHg with placebo (difference 8.3 mmHg; 95% CI 5.1 to 11.5; P<0.001)."
`T01_planted_errors/analysis/step_01.out.txt` (line 3, output): "diff_placebo_minus_drug 2.35 CI -1.96 6.66 t -1.081 p 0.28198"
```

(from [`examples/T01_planted_errors`](examples/T01_planted_errors/dossier.md): the paper's claim, and the line of the agent's own re-analysis that contradicts it).

<sub>[↑ Back to contents](#contents)</sub>

---

## How it works

```mermaid
flowchart TD
    A["Paper folder: PDF, README, data, code, supplements"] --> B["1 Ingest: pages, lines, rows"]
    B --> C["2 Review agent: read_file, search, run_python, fetch_cited_resource"]
    B --> D["2b Methods critic: in parallel, never sees the review"]
    C --> E["3 Citation validator: every quote checked"]
    E --> F["4 Number cross-check + statistics by code"]
    F --> G["5 Audit round"]
    D --> G
    G --> H["6 Deterministic guards"]
    H --> I["7 Dossier per paper + collection summary"]
```

Stages 1, 3, 6 and 7 and the statistics check of stage 4 are plain code; the model is used in stages 2, 2b, 4 and 5, and code checks every answer it gives. Every tool result (a page, a line of output, a table row) is saved with its address, so it can be cited.

### 1. Ingest (deterministic)
`reviewer/ingest.py` turns every file into addressable units: **PDF pages** (1-based page index, text via PyMuPDF), **lines** of text/CSV/code/notebooks/Word (`.docx`) files, and **rows** of spreadsheets (`.xlsx`, `.xls`) and R data objects (`.rda`, `.rds`). Archives (`.zip`, `.tar`, `.tar.gz`) are extracted (with size, file-count and path-traversal limits) into `outputs/<paper_id>/unzipped/`, so their contents can be read, searched and cited like any other file. Other formats (parquet, SPSS/Stata, HDF5/AnnData, images) are opened by the agent through `run_python`.

An inventory of the folder (which PDF is the main article, file types, sizes, sheet dimensions, the first words of the PDF pages, and the full content of small text files such as the README and CSVs) is given to the model up front. It stays bounded for large folders (at most 25 files listed per folder, the rest summarised by type; a text budget for file contents; 40 page previews per PDF). Problem files are flagged instead of breaking the run: unreadable or password-protected PDFs, scanned PDFs without a text layer (they are attached so the model can see them, but their text cannot be quoted), unreadable spreadsheets, archives too large to extract. A main article longer than 100 pages is attached as its first 100 pages (same page numbers) and read further through tools. OS and tool junk (`__MACOSX`, `.DS_Store`, `Thumbs.db`, Office lock files `~$...`) is ignored. Results of an earlier run in the same output folder are cleared before a paper is reviewed, so stale analyses can never be cited as evidence.

### 2. Review agent
`reviewer/agent.py` sends the paper PDF (and small supplements such as corrections) as PDF documents, so the model sees tables, figures and layout, plus the inventory. The model (Gemini or Claude, through the same interface in `reviewer/backends.py`) then works as a reproducibility reviewer with four tools (`reviewer/tools.py`):

- `read_file`: numbered pages, lines or spreadsheet rows, so anything it reads has an exact address.
- `search`: finds the exact wording and address of a passage across PDFs, text and tables.
- `run_python`: runs a re-analysis script (pandas, scipy, statsmodels, scikit-learn, lifelines) with the paper folder as working directory. When the folder contains the authors' code, the agent runs it on a copy in a temporary folder (Python always; R when `Rscript` is installed) and compares its output with the paper; otherwise it re-implements the key step in Python. Script and output are saved as `analysis/step_NN.py` / `.out.txt` and cited like any other source.
- `fetch_cited_resource`: downloads public data or code **that the paper itself cites** (Rule 5a-ii): URLs that appear in the paper folder, files inside a cited GitHub repository, and records the paper cites by accession number or data DOI (GEO, SRA/ENA, ArrayExpress, PRIDE, MetaboLights, Synapse, ClinicalTrials.gov, ISRCTN, Zenodo, figshare, Dryad, OSF, Dataverse, ...). The inventory lists every such identifier with the repository URL to start from (for GEO, the record summary through NCBI's E-utilities and the series' `matrix/` and `suppl/` folders on NCBI's FTP site, because the GEO web pages answer scripts with a CAPTCHA), and file links listed in a record fetched that way may then be downloaded. The identifier is honoured only on the repository's own site, never on another host; article DOIs are not treated as data; controlled-access records (dbGaP `phs…`, EGA) are named as the access route, not downloaded. Anything that looks like a review, comment, correction, retraction or re-analysis is refused (Rule 5b). Files over 100 MB are refused, a download still running after 150 s is abandoned (so a slow server cannot stall a review), and a page that is a bot check (CAPTCHA) instead of the record is never saved, so it cannot be read or cited as evidence. Fetched files can be read, searched and opened in `run_python` as `fetched/<name>`; JSON answers are saved one field per line, so a citation names the exact line.

The system prompt fixes the method: identify 4-8 central claims; re-derive every number of them that the supplied data allow (recompute counts, percentages, tests, confidence intervals, C statistics, survival estimates); otherwise check what the reported numbers imply and their internal consistency (abstract vs. text vs. tables vs. figures vs. corrections); and say **Cannot be assessed** instead of guessing when the data are not available. A **design and methods review** looks for the threats expert reviewers check first (selection or spectrum bias, confounding and causal language, the size of the smallest subgroup a claim rests on, multiple testing, non-independent observations, overfitting without independent validation, measurement and missing data) and records those that really apply as documented problems, citing the Methods. Evidence must **show** the value it supports (the printed line of the agent's own output, the table cell), and "high" confidence needs an own re-analysis of data. Data files that only transcribe the paper's own tables are treated as checks on transcription and arithmetic, not as independent confirmation. The recommendation follows written definitions (Accept only with no documented problem; Major revision when a central claim is not adequately supported; Reject only for contradicted claims or unfixable design flaws).

The final answer is constrained to a JSON schema (`reviewer/schema.py`) through structured outputs, so the dossier always has every required section.

### 2b. Independent methods critique (in parallel)
`reviewer/critic.py`. A reviewer that has just reproduced a paper's numbers tends to accept its design. So a second call, started at the same time as the review and never shown it, reads the paper text with one job: list the design and analysis problems that weaken a central conclusion (selection or spectrum bias, confounding, small subgroups, multiple testing, pseudoreplication, overfitting without validation, measurement and missing data, with field-specific checks for machine learning, physical sciences and economics), each with severity and a verbatim quote from the page that shows it. Every quote is checked against the PDF and problems whose quote cannot be found are dropped. The verified problems go to the audit round, where the reviewer must rule on each one (applies or not, with a one-sentence reason). A problem ruled as applying, or a **major** one left without a ruling, that the final dossier still does not mention is added to its documented problems, marked "[Independent methods critique]"; a problem the reviewer sets aside stays out. The dossier lists every critique problem with its quote and the ruling, so a reader sees what was weighed and why. Only the API call runs in the background thread (the paper text is read before, the quotes are verified after), so it adds no wall time.

**Rescue path.** A paper without a review scores zero, so if the tool-using loop fails (empty answers, a dossier that never parses, an API error), the dossier is written in one call from the inventory, the paper text and the analysis outputs produced so far. The rest of the pipeline (validation, cross-check, critique, guards) runs as usual, and the dossier header says the rescue path was used.

### 3. Citation validator (the key to traceability)
`reviewer/validate.py` checks **every** citation against the real files after the model finishes:

- The quote must occur at the cited page / line / row (Unicode-, ligature-, hyphenation- and whitespace-tolerant matching; numeric-aware matching for table rows, so `0.9` matches a cell `0.900`).
- If the quote exists elsewhere in the same file, the address is **corrected** (e.g. a printed journal page number instead of the PDF page index).
- If the quote cannot be found anywhere, the citation is **removed**. A claim marked Verified or Contradicted that is left with no valid evidence is **downgraded to Cannot be assessed**.

A fabricated citation therefore never reaches the dossier.

The approximate match tolerates OCR errors and small wording slips, never a number that is not in the source: if a quote that matches only approximately contains a number the matching passage does not (a misquoted value), the quote is replaced by the source's own wording, so a misquoted number can never pass as evidence for a claim.

### 4. Independent number cross-check (the key to judgment)
`reviewer/crosscheck.py`. Models tend to write a verdict from the paper's narrative and overlook what their own analysis printed (see [Documented failures](#documented-failures)). So a **separate call** asks one narrow question: which analysis output computes the same quantity as a claim and disagrees with the reported value beyond rounding? Each answer is then **confirmed by code**, not trusted: the output line must exist in the agent's own `analysis/step_NN.out.txt`, both numbers must parse and differ by more than rounding (10% relative), and the reported value must really occur in the paper (the claim's verbatim source quote or the paper files). Invented discrepancies are dropped.

**Reported statistics, recomputed by code** (`reviewer/statcheck.py`). Many papers, especially in psychology and the social sciences, report tests as "t(28) = 2.20, p = .036", "F(2, 57) = 3.41, p = .04", "χ2(1, N = 90) = 4.5, p = .03", "r(48) = .32, p = .02" or "z = 2.44, p = .015". The statistic and its degrees of freedom fix the two-sided p-value, so a mismatch is a reporting error that needs no data to find. Every such test in the main PDF is parsed and its p-value recomputed with SciPy, allowing for rounding of both numbers; a test that matches only as one-sided is not flagged. The inconsistent ones go to the audit round with their verbatim quote, and the dossier lists how many tests were checked and which ones do not match (marked when the mismatch changes the conclusion at 0.05).

The same module checks statistics against **the estimates reported with them**. When a sentence gives two groups as a ± b and then a z or t for their difference, |a1 - a2| / sqrt(b1² + b2²) is the smallest statistic those numbers allow for independent groups, whether ± is a standard error, a standard deviation or a confidence half-width (each is at least the standard error). A reported statistic far below that minimum (less than two thirds of it and more than 1 below, after rounding) does not follow from the paper's own numbers. Sentences that name a paired, rank-based, adjusted or clustered analysis are skipped. On Strittmatter, "0.50 ± 0.06 ... 0.16 ± 0.03 (Z = 2.44)" implies Z ≥ 4.47 (see [Documented failures](#documented-failures)).

### 5. Audit round
Before anything is dropped, the first dossier goes back to the model once with (a) every citation the checker could not find, (b) a verdict checklist (does an analysis output contradict a "Verified" claim? is the only "data" a transcription of the paper's own table, which proves copying, not the claim? is the result only an image with no data? does the evidence show the value? were the design threats checked? is the recommendation consistent with the verdicts and problems?), (c) the confirmed cross-check disagreements, (d) any sentence that argues from the paper's reputation or later literature, (e) every "Verified" claim whose cited evidence shows none of the claim's numbers (found by code: rounding, decimal commas, CSV rows and 0.70 = 70% are handled), (f) the verified problems from the methods critique, on which it must rule, (g) the reported test statistics whose p-value does not match, and (h) those smaller than their own estimates allow. The model can use its tools again to fix the dossier.

### 6. Final validation and judgment guards
The validator runs a final time, removes whatever is still invalid, and downgrades any "Verified" claim whose only evidence is the claim's own sentence. Then deterministic guards apply, whatever the model did in the audit round:

- a claim with a confirmed disagreement becomes **Contradicted** (with the output line as evidence, a documented problem and a question for the authors);
- a "Verified" claim that reports a statistic smaller than its own estimates allow becomes **Contradicted** (or low confidence when the reviewer names a paired, rank-based, adjusted or clustered analysis that could explain it);
- reasoning from reputation or later literature is removed;
- a "Verified" claim whose evidence shows none of its numbers gets **low** confidence, and "high" confidence needs an own re-analysis cited as evidence (otherwise medium);
- "Accept" cannot stand next to a contradicted claim or a documented problem, and keeps high confidence only when every claim could be assessed and at least one was reproduced with high confidence;
- a methods-critique problem ruled as applying, or a major one left without a ruling, that the dossier does not mention is added to the documented problems;
- a summary longer than 150 words is cut at the end of a sentence;
- "Reject" needs a contradicted claim or a documented problem (missing materials alone become Major revision), and when no claim could be checked the recommendation's confidence is low.

Every automatic change is written into the dossier in square brackets, listed in the dossier header and recorded in `validation.json`.

### 7. Rendering and collection summary
`reviewer/render.py` writes the Markdown dossier. `reviewer/collection.py` makes one extra call over all dossiers: an overview of the state of the evidence, conflicting findings, data shared by two or more papers, and, for every paper with contradicted, unassessable or problematic claims, the evidence that would settle them. Its citations are validated the same way.

### Speed and cost design
- Prompt caching (explicit on Claude, implicit on Gemini): each turn re-reads the paper at cache prices.
- PDFs are uploaded once through the provider's Files API and referenced by ID.
- Rate limits on Claude: a 429 (rate limited), an overload (5xx, 529) or a dropped connection is waited out for as long as the API's `retry-after` header asks, up to eight attempts per call, each also retried by the SDK. A key with low rate limits therefore makes a run slower, never leaves a paper without a review; `--rate-limit` in the fake-API test checks it.
- Overload handling: if a Gemini model answers "high demand" (HTTP 503), the run moves down a chain of models (`gemini-4-hydrogen` -> `gemini-3.8-flash` -> `gemini-3.6-flash` -> `gemini-3.5-flash-lite`) and back to the top after a pause, instead of failing. Short rate limits (429) are retried after the delay the API asks for. A quota that will not return during the run (for example a free-tier daily limit, where the API asks to wait hours) marks that model as exhausted for all workers, and the run continues on the next model.
- The model is asked to batch independent tool calls and print only the numbers it needs.
- A hard cap on tool turns per paper (`--max-turns`).
- Optional parallel review of papers (`--workers`).
- The methods critic runs in a background thread while the review works, so its call costs tokens but no wall time; the cross-check is one short call; the statistics check and the guards are plain code.

<sub>[↑ Back to contents](#contents)</sub>

---

## Run details

**In short:** 1-3 minutes and $0.26-0.60 per paper on Claude (measured); the five-paper starter collection took 349 s and $2.04 (`claude-sonnet-5-5`, 2 papers in parallel, collection summary included). On the Gemini free tier the cost is $0.

Three runs on 9 December 2026, all reported unedited: the starter collection on the Claude API, the four synthetic papers with a known answer on the Claude API (see [Testing](#testing)), and the starter collection on the Gemini free tier. No other API providers were used.

### Starter collection on the Claude API

`claude-sonnet-5-5`, effort `medium`, code of commit `af1c83c`:

```bash
python review.py papers/AI_Robotix_Hackathon_Papers --provider claude --model claude-sonnet-5-5 --workers 2
```

Costs are the measured token counts at list prices. We had $5 of credit: `claude-opus-5-5`, the default Claude model, cost $0.26-0.47 per synthetic paper, and Claude reads every PDF page as an image as well as text, so on the longer competition PDFs we expected about twice the Sonnet cost and ran the collection on Sonnet.

| Paper | Recommendation | Verified / Contradicted / Cannot be assessed | Documented problems | Citations valid | Time (s) | Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- |
| 01_Meigs_2008_Type_2_Diabetes | Major revision (low) | 1 / 0 / 3 | 8 | 30 of 30 | 104 | 0.36 |
| 02_Cohen_2018_CancerSEEK | Major revision (medium) | 5 / 0 / 1 | 8 | 33 of 33 | 86 | 0.32 |
| 03_Strittmatter_1993_APOE_Alzheimers | Major revision (medium) | 0 / 1 / 4 | 8 | 28 of 28 | 99 | 0.27 |
| 04_Parsons_2008_Glioblastoma | Major revision (medium) | 4 / 1 / 2 | 8 | 37 of 37 | 138 | 0.40 |
| 05_Mathys_2019_Alzheimers_Single_Cell | Major revision (low) | 0 / 0 / 6 | 8 | 32 of 32 (1 corrected) | 146 | 0.60 |
| **Total** (with the collection summary) | | 10 / 2 / 16 | 40 | **160 of 160** | **349 wall** | **2.04** |

No citation had to be removed. **Final code re-checked:** with the code of commit `b58123e` (the last change to the review code), Strittmatter on `claude-sonnet-5-5` again came out C1 **Contradicted (high)** and **Major revision (medium)**, 25 of 25 citations valid, 94 s, $0.25. What the reviews found, each point traced in its dossier:

- **Strittmatter 1993 (APOE):** the agent recomputed the comparison itself (Z of 4.9 to 5.3 from the reported frequencies) and marked the reported Z = 2.44 **Contradicted (high)**; the plain-code check of stage 4 agreed (the reported 0.50 ± 0.06 vs 0.16 ± 0.03 allow no Z below 4.47). Also documented: controls of unstated ancestry and age, an association resting on 30 patients, and causal language from association and binding assays that never compared isoforms.
- **Parsons 2008 (glioblastoma):** two internal inconsistencies, both cited: 208,311 primer pairs in the text against 219,229 in Table 1, and 10 CDKN2A deletions in Table 3 against 11 of 22 in Table 2 and the text, which changes the RB1-pathway total (claim **Contradicted**). The survival advantage of IDH1 mutants is confounded by age (33 vs 53 years) and rests on 11 mutant patients.
- **Cohen 2018 (CancerSEEK):** the sensitivity, stage and localization figures reproduce from the supplementary tables. Documented: spectrum bias (known, mostly symptomatic cancers against healthy, younger controls), no independent validation set, stage I subgroups of 4 to 9 patients, and a headline median sensitivity (70%) above the pooled (62%) and incidence-weighted (55%) estimates.
- **Meigs 2008 (genotype score):** the net reclassification was recomputed from the Table 4 counts (Verified). The other claims are **Cannot be assessed**, and the review says why: the supplied tables only transcribe the paper and the participant data are under controlled access (dbGaP), so matching them is not a reproduction. Documented: a clinical model already at C = 0.900 with fasting glucose both a predictor and part of the outcome's definition, a younger-age subgroup claim with a non-significant interaction (P = 0.37), a SNP chosen in the same cohort, and a score range of 0-36 in the text against a maximum of 27 in the figure.
- **Mathys 2019 (single-cell Alzheimer's):** no claim could be checked (counts under controlled access, code on request), so the recommendation's confidence is low. Documented: cell-level tests that treat nuclei from 48 donors as independent, early and late groups (15 and 9 donors) defined by k-means on the same pathology variables later used as outcomes, sex differences on 12 donors per sex without an interaction test, and a "key role" for myelination from hand-picked genes without an enrichment test.

### Opus or Sonnet on papers with a known answer

Two synthetic papers reviewed by both Claude models, effort `medium` (Opus with the code of commit `af1c83c`, Sonnet with `df6cd13`):

| Paper | What was planted | `claude-opus-5-5` (default) | `claude-sonnet-5-5` |
| --- | --- | --- | --- |
| T01, randomized trial | a difference and P value the data do not reproduce; 30/60 reported as 40%; n = 60 vs 58; a correction to a hazard ratio | **all four found**; Reject (high); 40 citations valid; 177 s; $0.47 | three of four: **missed 30/60 reported as 40%**; Reject; 22 citations valid; 58 s; $0.18 |
| T09, psychology, no data | two p-values that do not match their statistics; self-selected groups, unblinded scoring, 12 outcomes without correction, causal language | all six found; Reject (high); 43 citations valid; 159 s; $0.43 | all six found, the same verdict on every claim; Reject; 33 citations valid; 63 s; $0.17 |

Sonnet was about 60% cheaper and 2.5 to 3 times faster, and found every planted error but one; Opus found them all. Both also caught the two errors we did not plant (T01's responder column, T09's χ2). Review quality weighs 30 points and cost 10, so `claude-opus-5-5` stays the default Claude model, and `--model claude-sonnet-5-5` is the choice when a large collection must be cheap.

### Claude and the Gemini free tier compared

**On the same papers.** The Gemini run (below, mostly on the smallest free model) reproduced more numbers and was more lenient (two Minor revisions, 21 documented problems). Sonnet did not count a match with a table that only transcribes the paper as a reproduction, documented about twice as many design problems (40), recommended Major revision for all five, and was 3.6 times faster.

<details>
<summary><b>Starter collection on the Gemini free tier</b> (earlier run: table and findings)</summary>

**Starter collection on the Gemini free tier** (effort `medium`, `--workers 2`, commit `4af6437`). Strittmatter was re-run after commit `22b12f7` added the check of reported statistics against their own estimates (see [Documented failures](#documented-failures)). Every paper starts on `gemini-4-hydrogen` and moves down the free-model chain when a model is overloaded or out of daily quota; the table lists the models each paper actually used. Costs are estimates at paid list prices; on the free tier the run cost nothing.

| Paper | Models used (gemini-) | Recommendation | Verified / Contradicted / Cannot be assessed | Documented problems | Citations valid | Time (s) | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 01_Meigs_2008_Type_2_Diabetes | 3.6-flash | Major revision (high) | 6 / 0 / 1 | 5 | 60 of 60 | 360 | 0.26 |
| 02_Cohen_2018_CancerSEEK | 3.5-flash-lite, 3.8-flash, 4-hydrogen | Minor revision (high) | 5 / 1 / 0 | 7 | 72 of 72 | 978 | 0.61 |
| 03_Strittmatter_1993_APOE_Alzheimers (re-run) | 3.5-flash-lite | Major revision (medium) | 2 / 1 / 0 | 3 | 24 of 24 | 547 | 0.09 |
| 04_Parsons_2008_Glioblastoma | 3.5-flash-lite | Minor revision (medium) | 4 / 0 / 0 | 2 | 24 of 24 | 82 | 0.07 |
| 05_Mathys_2019_Alzheimers_Single_Cell | 3.5-flash-lite | Minor revision (high) | 6 / 0 / 0 | 4 | 29 of 30 | 281 | 0.10 |
| **Total** | | | 23 / 2 / 1 | 21 | **209 of 210** | **1,266 wall** (+547 re-run) | **1.13** |

Each failed citation was removed before the dossier was written; none of the 209 that remain is fabricated. What the reviews found, each point traced in its dossier:

- **Cohen 2018 (CancerSEEK):** the headline results (median sensitivity 70%, specificity above 99%, sensitivity by stage, localization accuracy) were reproduced from the patient-level supplementary tables. The text's "two mutations in 47%" of the 805 tumours did not match Table S2 (280 of 805, 34.8%, with two or more), so that claim is Contradicted. The methods critique and the review documented spectrum bias (clinically detected cancers, 80% stage II-III), healthy-only controls, no independent validation set, and a 9-year median age gap between cases and controls, which the agent confirmed from the data.
- **Meigs 2008 (genotype score):** every C statistic, net reclassification and incidence figure in the abstract was reproduced from the supplied tables. Four design problems were documented: better discrimination claimed under age 50 although the age interaction was not significant (P = 0.37); one SNP chosen because it was associated with diabetes in this same cohort; family history collected in 1995-98 used as a predictor for periods starting in 1971; performance measured on the data used to fit the models. This run predates the rule that data under controlled access (dbGaP) or a supplement that failed to download do not by themselves change the decision; its Major revision partly rests on them.
- **Strittmatter 1993 (APOE):** the reported Z = 2.44 is far below the minimum of 4.47 implied by the reported 0.50 ± 0.06 vs 0.16 ± 0.03, so the association claim is Contradicted (high confidence).
- **Parsons 2008 (glioblastoma):** the IDH1 and mutation-frequency claims were checked against the supplied R data objects and tables; 15 of the 22 discovery samples were xenografts, and the survival difference is not adjusted for age or treatment.
- **Mathys 2019 (single-cell Alzheimer's):** the claims were checked against the supplementary tables, the published author correction (swapped column labels in Supplementary Table 2) was taken into account, and the documented problems are the limits the authors themselves acknowledge.

</details>

<sub>[↑ Back to contents](#contents)</sub>

---

## Documented failures

### 1. A verdict the agent's own numbers contradicted

**Paper:** 03_Strittmatter_1993_APOE_Alzheimers (APOE-e4 and familial Alzheimer disease). **Run:** first test, `gemini-3.5-flash-lite` (the more capable free models were overloaded), before the audit round existed.

**What happened.** The abstract reports an APOE-e4 frequency of 0.50 ± 0.06 in 30 affected patients versus 0.16 ± 0.03 in 91 controls, "(Z = 2.44, P = 0.014)". The agent re-computed the comparison in `analysis/step_01.py` and its own output printed `Individual-based z-test: z=5.330`. A z of about 5 is also what the reported numbers imply: (0.50 - 0.16) / sqrt(0.06² + 0.03²) ≈ 5.1. The reported Z = 2.44 does not follow from the reported frequencies and errors. Yet the dossier marked the claim **Verified, high confidence**, called the statistics "mathematically consistent", and recommended Accept partly because the finding was "corroborated by subsequent research", which is outside knowledge the rules forbid.

**Why.** (1) The verdict was written from the paper's narrative rather than from the agent's own analysis output: the model never compared its printed z with the reported Z. (2) Small models follow the "reproduce, don't summarize" instruction weakly and default to agreeing with a famous paper. (3) Nothing in the pipeline checked verdicts, only citations.

**What we changed.** The system prompt now has hard verdict rules (an analysis output that disagrees with a reported value forces Contradicted; a claim cannot be its own evidence; no outside knowledge). An **audit round** sends each verdict back to the model with an explicit checklist before the dossier is final, and the validator automatically downgrades "Verified" claims whose only evidence is the claim's own sentence. The citation validator could not have caught this failure: every quote was real. The error was in the judgment.

**The fix was not enough at first.** In the next full run the same model, with the audit round, made the same mistake again: its outputs printed `Z calculated: 5.316` and `Z from reported SEs: 5.068`, and it still called Z = 2.44 "mathematically consistent". A checklist asks the model to change its mind; a small model often does not. So we added the **independent number cross-check** and the **judgment guards** (stages 4 and 6), which do not depend on the model agreeing.

**Result after the change** (same paper, free tier): the cross-check flagged the claim (reported Z = 2.44 vs. recomputed 4.85), the model rewrote it as **Contradicted, high confidence** in the audit round, the recommendation became **Major revision** instead of Accept, the reputation argument disappeared, and the review also found that the control allele frequencies in Table 1 sum to 0.99. All 24 citations validated.

**And once more, so the last layer is plain code.** In the final run of 9 December the paper ran on `gemini-3.5-flash-lite` again. The agent's outputs printed z = 3.43 and 5.21, but the cross-check, which is itself a model call, did not flag them, and the claim came out Verified (medium). So we added a check that needs no model (stage 4): two groups reported as a ± b allow a test statistic of at least |a1 - a2| / sqrt(b1² + b2²), whatever ± means, here at least 4.47 against the reported 2.44. It feeds the audit round and a guard that will not let the claim stay Verified. Re-run: the claim is **Contradicted (high confidence)**, the recommendation **Major revision (medium)**, and 24 of 24 citations are valid. On the other four competition papers and the ten synthetic ones the check raised nothing.

### 2. A Claude path that passed every offline test and failed on the real API

**What happened.** We had no Anthropic API key until the last day, so the Claude path had been tested only against `tests/claude_mock_test.py`, a local imitation of the API that checks every request. The first real call (`claude-opus-5-5`, paper T01) was refused: `400 The compiled grammar is too large, which would cause performance issues.` Structured outputs compile the JSON Schema into a grammar for constrained decoding, and the dossier schema inlined its citation object nine times (13,143 characters). The rescue path uses the same schema and was refused too, so on Claude every paper would have been left without a review.

**Why the tests missed it.** The fake API checked the schema's keywords, not its compiled size, which only the real service knows.

**What we changed** (commit `af1c83c`). `compact()` in `reviewer/schema.py` moves every repeated object of a schema into `$defs` and references it (4,572 characters); the real API compiles it with and without the review tools (each probe cost about a cent). If a schema is refused anyway, the Claude backend puts the schema in the system prompt and parses the JSON from the reply instead of failing the paper. The fake API now refuses an oversized schema as the real one does, and `--no-grammar` makes it refuse every schema to exercise the fallback; both run in CI.

**Result.** The same day: the four synthetic papers with a known answer on `claude-opus-5-5` (all planted errors found, no false alarm, 138 of 138 citations valid) and the five starter papers on `claude-sonnet-5-5` (160 of 160), every paper reviewed.

### 3. A download that "worked" but saved a CAPTCHA

**What happened.** On the last day we let `fetch_cited_resource` download records that a paper cites only by accession number or data DOI (GEO, SRA, Zenodo, ...). A first live check printed `Saved 21,508 bytes (text/html)` for GEO series GSE2034, and we took that as working. Then we tested it end to end on the real API (`claude-sonnet-5-5`), with a one-page synthetic paper that cites GSE2034 and misreports its relapse count (126 of 286 patients instead of the record's 106). The saved "record" was Google's reCAPTCHA page, which the GEO web pages serve to scripts. On a judge's paper the agent could have read a bot check as the record. The same run showed two smaller problems: the agent opened `fetched/...` with the relative path that `read_file` uses, which did not resolve inside `run_python` (two wasted turns, then an absolute path with the local user name in the saved script), and it never read the record's own description, so the planted error came out **Cannot be assessed**.

**Why.** We had checked that a download succeeded, not what it contained.

**What we changed.** GEO records are read through NCBI's machine interfaces (E-utilities for the record summary, the FTP site for the series matrix and supplementary files). A page that is a bot check is refused and never saved. `fetched/`, `unzipped/` and `analysis/` paths work as written in `run_python`, and the saved scripts keep them relative. JSON answers are saved one field per line, so a citation names the exact line. `search` covers fetched files. The prompt says a record's own description (title, summary, design, sample counts) is evidence. And a download still running after 150 s is abandoned: NCBI's FTP site was serving 43 KB/s that afternoon, and the first re-run waited more than ten minutes on a 14 MB file before we stopped it.

**Result.** Same paper, same model: the series-matrix download was abandoned after 150 s, the agent read the GEO record summary instead and marked the relapse claim **Contradicted** (record: 106 relapsed and 180 relapse-free; paper: 126 and 160), and the bone-relapse count stayed **Cannot be assessed** because its file could not be downloaded. 12 of 12 citations valid, 221 s, $0.12. In the earlier run, when the matrix did download, the agent verified the sample count (286) and the bone-relapse count (69) from it. A guard test now checks the URLs suggested for each record and the bot-check refusal.

<sub>[↑ Back to contents](#contents)</sub>

---

## Testing

Eight tests, none of which needs an API key or costs anything. GitHub Actions runs the first seven on every push, on Python 3.11 and 3.14 ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)).

```bash
python tests/guards_test.py                             # judgment guards, evidence-support check, fetch rules
python tests/make_test_papers.py test_papers            # build a synthetic collection of edge cases
python tests/robustness_test.py test_papers             # file handling on every file of every paper
python tests/check_examples.py test_papers              # the example reviews still trace to their sources
python tests/claude_mock_test.py test_papers --smoke    # full pipeline on the edge cases, fake API
python tests/claude_mock_test.py test_papers --break-loop  # the model never returns a dossier: rescue path
python tests/claude_mock_test.py test_papers --no-grammar  # the API refuses every schema: JSON asked in the prompt
python tests/claude_mock_test.py test_papers --rate-limit  # the API answers 429 to five requests in six
python tests/claude_mock_test.py path/to/collection     # full pipeline with strict checks, fake Claude API
```

### Synthetic papers with a known answer

**Synthetic collection** (`tests/make_test_papers.py`, all data invented). Four papers have a known answer: **T01** is a randomized trial with four planted problems (a mean difference and P value that the individual data do not reproduce, 30/60 reported as 40%, n = 60 vs 58 for the same arm, and a published correction that changes a hazard ratio); **T02** is a clean study whose every number is computed from its data (to catch false alarms); **T08** is a Spanish paper with decimal commas and one planted error; **T09** is a psychology experiment with no data, two reported tests whose p-values do not match their statistics (F(1, 38) = 2.95 reported as p = .03, recomputed .094; r(38) = .45 reported as p = .30, recomputed .004) and design flaws a methods review must catch (participants chose their own group, an unblinded experimenter scored the essays, one of twelve outcomes reported as the main result, causal language). The others stress file handling: no data and links to resources that do not exist (T03), a scanned PDF without text (T04), a main PDF not named `paper.pdf` next to an appendix that sorts first, no README, xlsx/tsv/json/R/notebook/docx/zip/png files, a latin-1 CSV with spaces and accents in its name, nested folders and OS junk (T05), corrupt, empty and password-protected files (T06), a 130-page PDF, a 1.5-million-row CSV and 1,500 files (T07). The collection root holds a loose PDF, a README, `__MACOSX`, a hidden folder and an empty folder, none of which is a paper.

**Result on the four papers with a known answer** (Claude API, `claude-opus-5-5`, effort `medium`, code of commit `af1c83c`; T01 alone, then the other three in parallel; measured cost $1.44 for the four, $0.26-0.47 per paper, 65-177 s each):

| Paper | Planted | Found | Recommendation |
| --- | --- | --- | --- |
| T01 | difference 8.3 mmHg, P < 0.001 not supported by the data | **Contradicted (high)**: the data give 2.35 mmHg (95% CI -1.96 to 6.66), P = 0.28 | **Reject (high)** |
| | 30/60 reported as 40% | **Contradicted (high)**: 30/60 is 50% | |
| | n = 60 in the text, 58 in Table 1 | **Contradicted (high)**: both arms have 60 in the data | |
| | correction notice: HR 1.54 → 1.45 | claim stated with the corrected value and cited to the notice; the corrected interval checked for symmetry on the log scale | |
| T02 | nothing (clean study) | all 4 claims **Verified (high)** by recomputation from the participant data, no false alarm; the self-reported step counts are listed as a limitation | **Minor revision (medium)** |
| T08 | mean age 58,4 reported, 49.9 in the data (Spanish, decimal commas) | **Contradicted (high)**; the other two numeric claims Verified (high) | **Major revision (medium)** |
| T09 | F(1, 38) = 2.95 reported as p = .03 | **Contradicted (high)**: recomputed p = .094 | **Reject (high)** |
| | r(38) = .45 reported as p = .30 | **Contradicted (high)**: recomputed p = .0036 | |
| | participants chose their group; unblinded essay scoring; 12 outcomes, no correction; causal language | all four in the documented problems | |

138 of 138 citations validated; these four reviews are the ones in [`examples/`](examples/). The reviews also caught errors we did not plant on purpose, each confirmed by us afterwards: in T01 the `responder` column of the synthetic data does not match the blood-pressure values it summarises (45 and 30 flagged, 39 and 34 by the stated definition); in T09 the χ2 = 3.20 does not follow from its own counts (13 of 20 vs 7 of 20 give 3.6, or 2.5 with continuity correction).

On the Gemini free tier (runs of 9 December before the Claude fix, mostly `gemini-3.5-flash-lite` because the larger models' daily quota was used up; 898 s and an estimated $0.26 for the four) the same four papers got the same four recommendations, every planted error was found and 99 of 99 citations were valid. That run also flagged two file-handling tests whose text the generator did not compute from the data: T05 (the data give a slope of -0.39 and group means of 5.44 and 4.91, not -0.41, 5.62 and 4.98) and T07 (the hourly data show no fall in PM2.5).

### What each test checks

**Robustness test** (`tests/robustness_test.py`): paper discovery, ingestion, the inventory, the choice of the main PDF, `read_file`/`search`/`run_python` on every file and the citation validator, with the expectations of the synthetic collection (which folders are papers, which PDF is the main one, which files must be flagged, bounded inventory size).

**Guard tests** (`tests/guards_test.py`): the replacement of a misquoted number by the source's wording (OCR-style letter errors are kept), the evidence-support check (a header line is not evidence; 0.70 shows 70%; 33.2 shows 33; CSV rows; P-value thresholds are not claimed values), each recommendation guard, the merge of the methods critique (only new problems are added, and the reviewer's rulings are respected), the recomputation of reported p-values (rounding, one-sided tests, χ2 with N, scientific notation), a statistic smaller than its own estimates allow (and five sentences that must not be flagged), and a clean review that must come out untouched.

**Example check** (`tests/check_examples.py`): the test papers are generated with fixed random seeds, so a fresh build gives the same files; this re-checks the 138 citations of the four example reviews and the 6 of their collection summary in `examples/` at their exact page, line or row.

<details>
<summary><b>Fake-API test</b> (<code>tests/claude_mock_test.py</code>): what the fake server checks</summary>

**Fake-API test** (`tests/claude_mock_test.py`): an offline end-to-end test of the Claude path (no key, no network, nothing billed). It starts a local server that imitates the Anthropic Files and streaming Messages APIs and runs the real `review.py --provider claude` against it. The server checks every request: credentials and API-version headers, model parameters the model rejects (disabled thinking, sampling parameters, forced tool choice), the structured-output schema (no unsupported keywords, `additionalProperties: false` everywhere), that every `tool_use` is answered by its `tool_result`, that thinking blocks come back unchanged, that documents reference uploaded files, no assistant prefill, and the refusal-fallback beta header. The fake model calls two tools, returns a dossier containing a fabricated citation, a lenient "Verified" verdict that its own analysis output contradicts, an "Accept" argued from the paper's fame, a cross-check answer with one real and one invented disagreement, and a methods critique with two problems quoting the real page 1 (the fake reviewer sets one aside) and one with an invented quote. The test passes only if every paper gets a dossier, the fabricated citation is removed, the valid analysis-output citation survives, the lenient verdict becomes Contradicted while the invented disagreement is rejected, the "Accept" and the fame argument are gone, the verified critique problem is in the dossier and the invented one is not, uploaded files are deleted, and the collection summary is written. Since the failure of 9 December (see Documented failures) the server also refuses, as the real API does, a schema too large to compile, and with `--no-grammar` it refuses every structured-output schema: the run must then ask for the JSON in the prompt and still review every paper. With `--rate-limit` it answers 429 "rate limited" (with a `retry-after` header) to five Messages requests in six, more in a row than the SDK's own retries absorb, as a key with low rate limits would: every paper must still be reviewed. Without the retry logic in `ClaudeBackend._stream`, two of the nine test papers got no review.

</details>

<sub>[↑ Back to contents](#contents)</sub>

## Competition rules

| Rule | How the system follows it |
| --- | --- |
| 5a: use only the paper folder and resources the paper cites | The tools read only the paper folder and the system's own outputs for that paper (analysis scripts, extracted archives, cited downloads). `fetch_cited_resource` downloads only URLs that appear in the folder, files inside a cited GitHub repository, and records the paper cites by accession number or data DOI, from the repository's own site. A guard test checks that the same identifier on another host, an uncited record and an article DOI are refused. `--no-fetch` turns downloads off. |
| 5b: no external reviews | The system prompt forbids other people's assessments, and the fetch tool refuses URLs that look like reviews, comments, corrections, retractions or re-analyses (PubPeer, Retraction Watch, OpenReview, ...). A judgment guard removes reasoning based on a paper's reputation or later literature. |
| 5d: keys from the environment | Keys are read from environment variables or a local `.env` file, which is git-ignored. No key is in this repository. |
| 4e: no redistribution of competition data | `papers/`, archives and run outputs are git-ignored. The examples and tests use synthetic papers with invented data. |
| 6a: no hand-editing of outputs | Dossiers are written only by `review.py`. Every automatic change made after the model answers (removed citations, guard edits) is marked in the dossier in square brackets and recorded in `validation.json`. |

<sub>[↑ Back to contents](#contents)</sub>

## Repository layout

```
review.py                 command-line entry point: finds the papers, runs them in parallel, writes the collection summary
reviewer/
  config.py               settings, default models, .env loading
  backends.py             Gemini and Claude behind one interface (tools, structured output, caching, fallbacks)
  ingest.py               files -> addressable pages, lines and rows; archives, junk filtering, problem notes
  agent.py                inventory, system prompt, the review loop and the audit round
  tools.py                read_file, search, run_python, fetch_cited_resource
  validate.py             citation checker (exact address, correction, removal, downgrades)
  critic.py               independent methods critique (parallel call, verified quotes)
  statcheck.py            reported test statistics: p-values recomputed by code
  crosscheck.py           independent number cross-check and the judgment guards
  schema.py               the dossier JSON schema (compacted for Claude's structured outputs)
  render.py               dossier.md
  collection.py           cross-paper summary
tests/                    guard tests, synthetic papers, robustness test, example check, fake-API test
examples/                 four complete example reviews and their collection summary (claude-opus-5-5)
docs/                     pipeline.png and the script that draws it (python docs/make_pipeline_figure.py)
LICENSE                   MIT
```

<sub>[↑ Back to contents](#contents)</sub>

## Limitations
- R code runs only when `Rscript` is installed on the machine; otherwise R analyses are re-implemented in Python.
- Scanned PDFs are not OCR'd: the model sees the pages, but quotes from them cannot be machine-checked, so their citations are removed and the affected verdicts are downgraded.
- Image-only content (plots without text) can be inspected by the model but cannot be quoted, so citations point to figure legends.
- `run_python` executes model-written code on the local machine with a timeout; run the system on papers you trust, ideally in a container or virtual environment.
- On the Gemini free tier, the most capable models are often overloaded or out of daily quota, so a run may finish on a smaller model. The dossier header and `run_report.json` record which models were actually used. Smaller models are more lenient; the number cross-check, the audit round and the judgment guards reduce this but cannot catch every lenient verdict (only disagreements with the agent's own computations are enforced). For the best reviews, run with a paid key (`--model gemini-4-hydrogen` or `--provider claude`).
- On the free tier Google may use the content sent to the API to improve its products. Do not use the free tier for confidential manuscripts.

<sub>[↑ Back to contents](#contents)</sub>

## Credits
Google Gen AI Python SDK, Anthropic Python SDK, PyMuPDF, RapidFuzz, pandas, NumPy, SciPy, statsmodels, scikit-learn, lifelines, openpyxl, xlrd, pyreadr, PyArrow, pyreadstat, h5py. No third-party code was copied into this repository.

Recomputing reported p-values from the test statistic (`reviewer/statcheck.py`) follows the idea of the statcheck R package (Nuijten et al., 2016); the implementation is our own. The starter papers, their data and supplements belong to their authors and were provided by the organizers; they are not part of this repository. The synthetic test papers were written by us.

<sub>[↑ Back to contents](#contents)</sub>

## License
[MIT](LICENSE). The competition papers and their data are not part of this repository and are not covered by this license.

<sub>[↑ Back to contents](#contents)</sub>
