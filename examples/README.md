# Example reviews

Three complete, **unedited** outputs of `review.py` on synthetic papers with planted errors. They show what a review looks like and let anyone check the traceability claim without an API key.

| Folder | Paper | What was planted | Recommendation |
| --- | --- | --- | --- |
| [`T01_planted_errors`](T01_planted_errors/dossier.md) | Randomized trial of an antihypertensive drug | a mean difference and P value the individual data do not reproduce; 30/60 reported as 40%; n = 60 vs 58; a correction notice that changes a hazard ratio | Reject |
| [`T08_estudio_español`](T08_estudio_español/dossier.md) | Spanish-language cohort with decimal commas | mean age 58,4 reported, 49.9 in the data | Major revision |
| [`T09_psych_no_data`](T09_psych_no_data/dossier.md) | Psychology experiment, no data shared | two p-values that do not match their test statistics; self-selected groups, unblinded scoring, twelve outcomes without correction, causal language | Reject |

Each folder holds what the system writes for a paper: `dossier.md` (the review), `dossier.json` (the same, structured), `validation.json` (the citation check, the methods critique and the statistics check), `run_log.json` (every model call and tool call, with time, tokens and cost) and `analysis/step_NN.py` / `.out.txt` (every re-analysis script and its printed output, which the dossier cites as evidence).

T01 and T09 show the full current pipeline: the independent methods critique with the reviewer's ruling on each problem (section 5), and the reported test statistics recomputed by code (section 4).

**How they were made.** Papers built by `tests/make_test_papers.py`, reviewed on the Gemini API free tier (the dossier header lists the models actually used). T01 and T09 with the code of commit `ebb1c76`:

```bash
python review.py test_papers_retest_a --out outputs_examples --workers 2   # a folder holding T01 and T09
```

T08 with the code of commit `2df3b3c` (`python review.py test_papers_judgment --out outputs_judgment --workers 2`); the checks added since would not change its verdicts.

**Check them yourself.** The papers are generated with fixed random seeds, so a fresh build gives the same files. This re-checks all 82 citations against them, at their exact page, line or row:

```bash
python tests/make_test_papers.py test_papers
python tests/check_examples.py test_papers
```

All data in these papers are invented.
