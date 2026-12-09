# Example reviews

Four complete, **unedited** outputs of `review.py` on synthetic papers with a known answer, written by `claude-opus-5-5` through the real Claude API. They show what a review looks like and let anyone check the traceability claim without an API key.

| Folder | Paper | What was planted | Recommendation | Citations | Time | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| [`T01_planted_errors`](T01_planted_errors/dossier.md) | Randomized trial of an antihypertensive drug | a mean difference and P value the individual data do not reproduce; 30/60 reported as 40%; n = 60 vs 58; a correction notice that changes a hazard ratio | Reject (high) | 40 | 177 s | $0.47 |
| [`T02_clean_study`](T02_clean_study/dossier.md) | Trial of a walking programme | nothing: every number is computed from the data (a false-alarm test) | Minor revision (medium) | 27 | 65 s | $0.28 |
| [`T08_estudio_español`](T08_estudio_español/dossier.md) | Spanish-language cohort with decimal commas | mean age 58,4 reported, 49.9 in the data | Major revision (medium) | 28 | 91 s | $0.26 |
| [`T09_psych_no_data`](T09_psych_no_data/dossier.md) | Psychology experiment, no data shared | two p-values that do not match their test statistics; self-selected groups, unblinded scoring, twelve outcomes without correction, causal language | Reject (high) | 43 | 159 s | $0.43 |

Every planted error was found, T02 got no false alarm, and all 138 citations are valid.

The reviews also found two errors we did not plant: the `responder` column of T01 does not match the blood-pressure values it summarises, and the χ2 = 3.20 of T09 does not follow from its own counts.

[`collection_summary.md`](collection_summary.md) is the collection-level summary of the four reviews (overview, conflicts, shared data, further evidence needed), written by `claude-opus-5-5` in 24 s for $0.11; its 6 citations are valid too.

Each folder holds what the system writes for a paper: `dossier.md` (the review), `dossier.json` (the same, structured), `validation.json` (the citation check, the methods critique and the statistics check), `run_log.json` (every model call and tool call, with time, tokens and cost) and `analysis/step_NN.py` / `.out.txt` (every re-analysis script and its printed output, which the dossier cites as evidence). Section 5 of each dossier shows the independent methods critique and the reviewer's ruling on each of its problems; section 4 of T09 shows the reported test statistics recomputed by code.

**How they were made.** Papers built by `tests/make_test_papers.py`, reviewed on 9 December 2026 with the code of commit `af1c83c`:

```bash
python review.py test_papers/T01_planted_errors --provider claude --model claude-opus-5-5 --out outputs_claude_t01
python review.py test_papers/T02_clean_study --provider claude --model claude-opus-5-5 --out outputs_claude_known   # and T08, T09
# the four output folders copied into one, then the collection summary from their dossiers:
python review.py test_papers --out examples --summary-only --provider claude --model claude-opus-5-5
```

**Check them yourself.** The papers are generated with fixed random seeds, so a fresh build gives the same files. This re-checks all 144 citations (138 in the reviews, 6 in the collection summary) against them, at their exact page, line or row:

```bash
python tests/make_test_papers.py test_papers
python tests/check_examples.py test_papers
```

All data in these papers are invented.
