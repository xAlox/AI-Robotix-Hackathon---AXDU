# Collection summary

| Paper | Recommendation | Verified | Contradicted | Cannot be assessed | Valid citations | Time (s) | Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T01_planted_errors | Reject (high) | 0 | 4 | 1 | 40/40 | 176.7 | 0.47 |
| T02_clean_study | Minor revision (medium) | 4 | 0 | 0 | 27/27 | 64.5 | 0.28 |
| T08_estudio_español | Major revision (medium) | 2 | 1 | 1 | 28/28 | 91.1 | 0.26 |
| T09_psych_no_data | Reject (high) | 1 | 4 | 0 | 43/43 | 158.6 | 0.43 |

## Overview

The collection contains four unrelated papers: a blood-pressure drug trial (T01), a workplace walking programme trial (T02), a Spanish primary-care study of diabetes prevalence (T08) and a non-randomised psychology study of a breathing exercise (T09). They share no topics, cohorts or data, so no genuine cross-paper conflicts arise. Across 18 claims, 7 were verified, 9 contradicted and 2 could not be assessed. All four claims in T02 were verified. T01 had four of five claims contradicted by its own participant data, T09 had four of five contradicted by recomputed statistics, and T08 had its mean age contradicted. Recurring problems are reported statistics that do not reproduce, causal or generalised conclusions that outrun the design, and missing methodological details such as randomisation, diagnostic criteria and adverse-event data.

## Conflicting findings across papers

_None identified._

## Studies that share data, cohorts or methods

_None identified._

## Further evidence needed

- T01: C1, C2, C3 and C5 are contradicted and C4 cannot be assessed. Settling them requires the authors' analysis code, the analysis population (ITT or per-protocol) and participant flow explaining the n=58, and an explanation of the responder flag versus the SBP-drop definition. C4 additionally needs adverse-event data with event definitions, counts, follow-up times and a description of the Cox model. _(papers: T01_planted_errors)_
  - `T01_planted_errors/analysis/step_01.out.txt` (line 3, output): "diff_placebo_minus_drug 2.35 CI -1.96 6.66 t -1.081 p 0.28198"
  - `T01_planted_errors/data/trial_participants.csv` (line 1, header): "participant_id,arm,sbp_baseline,sbp_week12,responder"
- T02: all claims are verified, but the self-report bias affecting C1–C3 is documented. Objective (device-measured) step data and details of randomisation, follow-up and baseline characteristics would let the size of this bias be judged. _(papers: T02_clean_study)_
  - `T02_clean_study/paper.pdf` (p. 2, Limitations): "The study was short and step counts were self-reported."
- T08: C2 (mean age) is contradicted and C4 cannot be assessed. The authors need to explain the 58.4 vs 49.9 year discrepancy. C4 needs diagnostic criteria for diabetes, a reported confidence interval and an age-comparable reference prevalence. _(papers: T08_estudio_español)_
  - `T08_estudio_español/analysis/step_01.out.txt` (line 2, output): "mean age 49.92 sd 9.42 missing 0"
- T09: C1, C3, C4 and C5 are contradicted. Settling them requires the individual data and analysis code, a between-group comparison of sleep, results for all twelve outcomes with multiple-comparison correction, and anxiety means and SDs (C2). The causal claim (C5) would require a randomised design. _(papers: T09_psych_no_data)_
  - `T09_psych_no_data/README.md` (line 5, Files): "- `paper.pdf`: the article (the individual data are not shared)"
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 1, output line 1): "p for F(1,38)=2.95: 0.094"

_Collection citations validated: 6 of 6 (0 removed)._
