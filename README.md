# Evidence-Traced Paper Reviewer

An AI system that **reproduces** scientific papers instead of summarizing them. For each paper folder it reads the paper, its supplements, data and code, re-does the analyses that the materials allow, and writes a review dossier in which **every finding points to an exact, machine-verified source location**.

Built for the AI Robotix Hackathon (Kaggle, December 2026).

---

## Quick start (one command)

```bash
pip install -r requirements.txt
# put your key in .env (see .env.example) or export ANTHROPIC_API_KEY=...
python review.py path/to/collection
```

`path/to/collection` can be a whole collection (one sub-folder per paper) or a single paper folder in the competition format:

```
<paper_id>/
  paper.pdf
  README.md
  data/          (optional: tables, datasets, code)
  supplements/   (optional)
```

Useful options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--out DIR` | `outputs` | Where results are written |
| `--model ID` | `claude-opus-5-5` | Any Claude model ID (`claude-sonnet-5-5` is about 2x cheaper) |
| `--effort LEVEL` | `medium` | `low`, `medium`, `high`, `xhigh`, `max` |
| `--workers N` | `1` | Papers reviewed in parallel |
| `--max-turns N` | `24` | Tool-using turns per paper |
| `--language L` | `English` | Language of the dossiers (e.g. `Spanish`) |
| `--no-fetch` | off | Do not download resources cited by the paper |

**Environment variables:** `ANTHROPIC_API_KEY` (required). Optional `REVIEW_MODEL`, `REVIEW_EFFORT`. A `.env` file next to `review.py` is read automatically. No key is stored in this repository.

**Requirements:** Python 3.10+ and the packages in `requirements.txt`. R is not needed: R data files (`.rda`, `.rds`) are read with `pyreadr`, and R analyses are re-implemented in Python.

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
```

Each dossier contains: **Summary** (150 words or fewer), **Main claims** (numbered, each with where the paper makes it), **Evidence check** (Verified / Contradicted / Cannot be assessed, with confidence, the check performed, and citations), **Data and code check** (reproduced / failed / could not be run), **Reporting gaps** (documented problems kept separate from missing information), **Questions for the authors**, and a **Recommendation** (Accept / Minor revision / Major revision / Reject) with confidence.

Every citation has the form `paper_id/source` + page, line or sheet/row + location + verbatim quote, for example:

```
`01_Meigs_2008_Type_2_Diabetes/paper.pdf` (p. 1, Abstract): "The C statistic was 0.534 without the genotype score and 0.581 with it"
`01_Meigs_2008_Type_2_Diabetes/analysis/step_02.out.txt` (line 4): "Sex-only model C statistic: 0.534 -> 0.581"
```

---

## How it works

```
paper folder ──► 1. Ingest ──► 2. Review agent (Claude + tools) ──► 3. Citation validator ──► 4. Repair round ──► 5. Render
                                       │   read_file / search / run_python / fetch_cited_resource
                                       └── every result is saved and addressable (page, line, row)
```

### 1. Ingest (deterministic)
`reviewer/ingest.py` turns every file into addressable units: **PDF pages** (1-based page index, text via PyMuPDF), **lines** of text/CSV/code/notebooks, and **rows** of spreadsheets (`.xlsx`, `.xls`) and R data objects (`.rda`, `.rds`). An inventory of the folder (file types, sizes, sheet dimensions, the first words of every PDF page, and the full content of small text files such as the README and CSVs) is given to the model up front.

### 2. Review agent
`reviewer/agent.py` sends the paper PDF (and small supplements such as corrections) as PDF documents, so the model sees tables, figures and layout, plus the inventory. Claude then works as a reproducibility reviewer with four tools (`reviewer/tools.py`):

- `read_file`: numbered pages, lines or spreadsheet rows, so anything it reads has an exact address.
- `search`: finds the exact wording and address of a passage across PDFs, text and tables.
- `run_python`: runs a re-analysis script (pandas, scipy, statsmodels, scikit-learn, lifelines) with the paper folder as working directory. Script and output are saved as `analysis/step_NN.py` / `.out.txt` and cited like any other source.
- `fetch_cited_resource`: downloads public data or code **that the paper itself cites** (Rule 5a-ii). It refuses any URL that does not appear in the paper folder (except files inside a cited GitHub repository) and anything that looks like a review, comment, correction, retraction or re-analysis (Rule 5b).

The system prompt fixes the method: identify 4-8 central claims; re-derive each from the supplied data where possible (recompute counts, percentages, tests, confidence intervals, C statistics, survival estimates); otherwise check what the reported numbers imply and their internal consistency (abstract vs. text vs. tables vs. corrections); judge whether the method supports the claim; and say **Cannot be assessed** instead of guessing when the data are not available. Data files that only transcribe the paper's own tables are treated as checks on transcription and arithmetic, not as independent confirmation.

The final answer is constrained to a JSON schema (`reviewer/schema.py`) through structured outputs, so the dossier always has every required section.

### 3. Citation validator (the key to traceability)
`reviewer/validate.py` checks **every** citation against the real files after the model finishes:

- The quote must occur at the cited page / line / row (Unicode-, ligature-, hyphenation- and whitespace-tolerant matching; numeric-aware matching for table rows, so `0.9` matches a cell `0.900`).
- If the quote exists elsewhere in the same file, the address is **corrected** (e.g. a printed journal page number instead of the PDF page index).
- If the quote cannot be found anywhere, the citation is **removed**. A claim marked Verified or Contradicted that is left with no valid evidence is **downgraded to Cannot be assessed**.

A fabricated citation therefore never reaches the dossier.

### 4. Repair round
Before dropping anything, the failing citations are sent back to the model once, with the checker's findings; it can search the files and fix or withdraw them. The validator then runs again and removes whatever is still invalid.

### 5. Rendering and collection summary
`reviewer/render.py` writes the Markdown dossier. `reviewer/collection.py` makes one extra call over all dossiers for conflicting findings, shared data and further evidence needed; its citations are validated the same way.

### Speed and cost design
- Prompt caching on the whole conversation prefix: each turn re-reads the paper at cache prices.
- PDFs are uploaded once through the Files API and referenced by ID.
- The model is asked to batch independent tool calls and print only the numbers it needs.
- A hard cap on tool turns per paper (`--max-turns`).
- Optional parallel review of papers (`--workers`).

---

## Run details

**Models:** `claude-opus-5-5` (Anthropic API) for the review and the collection summary; adaptive thinking, effort `medium`. Server-side refusal fallback enabled (`server-side-fallback-2026-07-01`, `fallbacks: "default"`), so if the main model declines a request, the API re-runs it on its default fallback model. No other API providers.

**Starter collection (5 papers):** _to be filled in from `outputs/run_report.json` after the final run._

| Paper | Time (s) | Cost (USD) | Citations valid |
| --- | --- | --- | --- |
| _pending_ | | | |

---

## One documented failure

_To be written from the final run (see the Writeup)._

---

## Limitations
- R code is not executed; R analyses are re-implemented in Python.
- Image-only content (plots without text) can be inspected by the model but cannot be quoted, so citations point to figure legends.
- `run_python` executes model-written code on the local machine with a timeout; run the system on papers you trust, ideally in a container or virtual environment.

## Credits
Anthropic Python SDK, PyMuPDF, RapidFuzz, pandas, NumPy, SciPy, statsmodels, scikit-learn, lifelines, openpyxl, xlrd, pyreadr. No third-party code was copied into this repository.
