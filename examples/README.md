# Example reviews

Two complete, **unedited** outputs of `review.py` on synthetic papers with planted errors. They show what a review looks like and let anyone check the traceability claim without an API key.

| Folder | Paper | What was planted | Recommendation |
| --- | --- | --- | --- |
| [`T01_planted_errors`](T01_planted_errors/dossier.md) | Randomized trial of an antihypertensive drug | a mean difference and P value the individual data do not reproduce; 30/60 reported as 40%; n = 60 vs 58; a correction notice that changes a hazard ratio | Reject |
| [`T08_estudio_español`](T08_estudio_español/dossier.md) | Spanish-language cohort with decimal commas | mean age 58,4 reported, 49.9 in the data | Major revision |

Each folder holds what the system writes for a paper: `dossier.md` (the review), `dossier.json` (the same, structured), `validation.json` (the citation check), `run_log.json` (every model call and tool call, with time, tokens and cost) and `analysis/step_NN.py` / `.out.txt` (every re-analysis script and its printed output, which the dossier cites as evidence).

**How they were made.** Papers built by `tests/make_test_papers.py`, reviewed with

```bash
python review.py test_papers_judgment --out outputs_judgment --workers 2
```

on the Gemini API free tier (the dossier header lists the models actually used), with the code of commit `2df3b3c`. The judgment guards added later (see the main README) would not change these two reviews.

**Check them yourself.** The papers are generated with fixed random seeds, so a fresh build gives the same files. This re-checks all 44 citations against them, at their exact page, line or row:

```bash
python tests/make_test_papers.py test_papers
python tests/check_examples.py test_papers
```

All data in these papers are invented.
