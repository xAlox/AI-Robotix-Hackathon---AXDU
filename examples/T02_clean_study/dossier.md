# Review dossier: T02_clean_study

**Paper:** A Workplace Walking Programme and Daily Step Counts

**Run:** models claude-opus-5-5 · 64.5 s · 6 model calls · 2 tool calls · est. $0.28
**Citation check:** 27 of 27 citations validated against the source files (0 corrected, 0 removed).

## 1. Summary

The paper reports a randomized comparison of a workplace walking programme with usual practice in 300 office workers (150 per arm). Mean daily steps were 7211 in the programme arm and 6229 in the control arm, a difference of 982 steps (95% CI 635 to 1329; P<0.001, Welch t-test). In the programme arm 54.7% (82/150) reached 7000 steps per day, against 30.0% (45/150) of controls. Across all participants, daily steps were inversely correlated with BMI (Pearson r = -0.55). The authors acknowledge that the study was short and that step counts were self-reported.

**Data used by the study**

- data/steps.csv: one row per participant (n=300; 150 per arm), with intervention, daily_steps, bmi and meets_7000; no missing values.
  - `T02_clean_study/data/steps.csv` (line 1, header): "id,intervention,daily_steps,bmi,meets_7000"
  - `T02_clean_study/analysis/step_01.out.txt` (line 1, output): "n 300 {0: 150, 1: 150}"

## 2. Main claims

C1. Mean daily steps were 7211 (programme) vs 6229 (control), a difference of 982 steps.
   - `T02_clean_study/paper.pdf` (p. 1, Abstract): "Mean daily steps were 7211 in the programme arm and 6229 in the control arm (difference 982 steps"
C2. The difference has a 95% CI of 635 to 1329 and P<0.001 (Welch t-test).
   - `T02_clean_study/paper.pdf` (p. 1, Abstract): "95% CI 635 to 1329; P<0.001, Welch t-test"
C3. 82/150 (54.7%) in the programme arm and 45/150 (30.0%) in the control arm reached 7000 steps per day.
   - `T02_clean_study/paper.pdf` (p. 2, Table 1): "Reached 7000 steps, n (%) 82 (54.7%) 45 (30.0%)"
C4. Across all participants, daily steps were inversely correlated with BMI (Pearson r = -0.55).
   - `T02_clean_study/paper.pdf` (p. 1, Abstract): "Across all participants, daily steps were inversely correlated with body-mass index (Pearson r = -0.55)."

## 3. Evidence check

| Claim | Verdict | Confidence |
| --- | --- | --- |
| C1 | Verified | high |
| C2 | Verified | high |
| C3 | Verified | high |
| C4 | Verified | high |

### C1: VERIFIED (confidence: high)

**Check performed:** Recomputed the arm means from data/steps.csv: 7210.8 vs 6228.7, difference 982.1.

**Rationale:** The numbers match within rounding. Because steps were self-reported in an unblinded trial, the real-world size of the effect may be overstated (see problems).

**Evidence:**
- `T02_clean_study/analysis/step_01.out.txt` (line 3, output): "mean prog 7210.8 ctrl 6228.7 diff 982.1"
- `T02_clean_study/paper.pdf` (p. 2, Table 1): "Daily steps, mean 7211 6229"

### C2: VERIFIED (confidence: high)

**Check performed:** Ran a Welch t-test and computed the Welch–Satterthwaite CI: t = 5.575, p = 5.6e-08, CI 635.5 to 1328.8 (df = 295.2).

**Rationale:** The CI and P value reproduce within rounding, and the method matches the one stated in the Methods.

**Evidence:**
- `T02_clean_study/analysis/step_01.out.txt` (line 5, output): "CI 635.5 to 1328.8 df 295.2"
- `T02_clean_study/analysis/step_01.out.txt` (line 4, output): "welch t 5.575 p 5.58e-08"
- `T02_clean_study/paper.pdf` (p. 1, Methods): "Differences in means were tested with Welch's t-test"

### C3: VERIFIED (confidence: high)

**Check performed:** Counted meets_7000 in each arm and re-derived it from daily_steps >= 7000: 82 (54.7%) and 45 (30.0%). The flag and the raw steps agree.

**Rationale:** Exact match. The result is subject to the same self-report bias as C1.

**Evidence:**
- `T02_clean_study/analysis/step_01.out.txt` (line 6, output): "arm 1 meets 82 54.7 recomputed>=7000 82"
- `T02_clean_study/analysis/step_01.out.txt` (line 7, output): "arm 0 meets 45 30.0 recomputed>=7000 45"

### C4: VERIFIED (confidence: high)

**Check performed:** Computed Pearson r between daily steps and BMI over all 300 participants: -0.553.

**Rationale:** Reproduces the reported value. The association is observational, and the paper does not interpret it causally.

**Evidence:**
- `T02_clean_study/analysis/step_01.out.txt` (line 8, output): "pearson r -0.553"
- `T02_clean_study/paper.pdf` (p. 2, Results): "Correlation between daily steps and BMI: r = -0.55."

## 4. Data and code check

**Verified (reproduced)**

- Arm means and difference (7210.8, 6228.7, 982.1) reproduced.
  - `T02_clean_study/analysis/step_01.out.txt` (line 3, output): "mean prog 7210.8 ctrl 6228.7 diff 982.1"
- Welch CI (635.5 to 1328.8) and P value reproduced.
  - `T02_clean_study/analysis/step_01.out.txt` (line 5, output): "CI 635.5 to 1328.8 df 295.2"
- Counts reaching 7000 steps (82 and 45) reproduced.
  - `T02_clean_study/analysis/step_01.out.txt` (line 6, output): "arm 1 meets 82 54.7 recomputed>=7000 82"
  - `T02_clean_study/analysis/step_01.out.txt` (line 7, output): "arm 0 meets 45 30.0 recomputed>=7000 45"
- Pearson r of -0.553 reproduced.
  - `T02_clean_study/analysis/step_01.out.txt` (line 8, output): "pearson r -0.553"

**Failed (did not reproduce)**

_None._

**Could not be run**

- No author code is supplied, so every analysis was re-implemented in Python.
  - `T02_clean_study/README.md` (line 6, Files): "- `data/steps.csv`: one row per participant"

## 5. Reporting gaps

**Documented problems**

- The outcome is self-reported step counts in an unblinded behavioural intervention. Participants in the programme arm may over-report more than controls, which would inflate the 982-step difference (C1, C2) and the 54.7% vs 30.0% threshold result (C3). The authors acknowledge this limitation, but the size of the bias cannot be judged from the text.
  - `T02_clean_study/paper.pdf` (p. 2, Limitations): "The study was short and step counts were self-reported."
- The steps–BMI correlation (C4) pools both randomized arms, and the arms differ in steps. The correlation is cross-sectional and does not show that steps affect BMI.
  - `T02_clean_study/paper.pdf` (p. 1, Methods): "the correlation is Pearson's r over all participants."

**Missing information**

- The paper does not describe the randomization method, allocation concealment, eligibility criteria, programme content, follow-up duration, losses to follow-up, baseline characteristics, SDs, or a pre-specified primary outcome.
  - `T02_clean_study/paper.pdf` (p. 1, Abstract): "We randomized 300 office workers to a walking programme or usual practice (150 per arm)."

**Independent methods critique** (a separate call that read the paper without seeing this review; every quote verified on its page) and the reviewer's ruling on each problem:

- [minor, measurement validity] The primary outcome was self-reported step counts. Participants in a walking programme cannot be blinded to their allocation. Programme participants may over-report steps more than controls, which would inflate the 982-step difference and the 54.7% vs 30.0% threshold result. The authors acknowledge this, but the size of any such reporting bias cannot be judged from the text. **Ruling:** applies: Step counts were self-reported in an unblinded trial, as the Limitations state, so differential over-reporting could inflate C1–C3; this is now listed under problems, and the effect size should be read with caution.
  - `T02_clean_study/paper.pdf` (p. 2, Limitations): "The study was short and step counts were self-reported."

## 6. Questions for the authors

1. How were step counts measured and reported? Do you have any objective (device-measured) validation of the self-reports?
   - `T02_clean_study/paper.pdf` (p. 2, Limitations): "The study was short and step counts were self-reported."
2. Please describe the randomization method, allocation concealment, follow-up duration, dropouts, and baseline balance, including BMI by arm.
   - `T02_clean_study/paper.pdf` (p. 1, Abstract): "We randomized 300 office workers to a walking programme or usual practice (150 per arm)."
3. Does the steps–BMI correlation hold within each arm?
   - `T02_clean_study/paper.pdf` (p. 1, Methods): "the correlation is Pearson's r over all participants."

## 7. Recommendation

**Minor revision** (confidence: medium)

Every reported number (means, difference, Welch CI, P value, counts reaching 7000 steps, Pearson r) reproduces exactly from the supplied participant-level data. The remaining issues are the acknowledged self-report bias, which may inflate the effect size, and missing trial-method details. Neither overturns the stated conclusions.
