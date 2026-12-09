# Review dossier: T09_psych_no_data

**Paper:** A Ten-Minute Breathing Exercise Improves Exam Performance in Undergraduates

**Run:** models gemini-3.5-flash-lite, gemini-4-hydrogen · 560.2 s · 16 model calls · 12 tool calls · est. $0.12
**Citation check:** 36 of 36 citations validated against the source files (0 corrected, 0 removed).

## 1. Summary

This study tested whether a 10-minute breathing exercise before an exam improves performance among 40 undergraduate psychology students (20 per self-selected group). The authors reported higher exam scores and lower anxiety in the breathing group, concluding that breathing causes better exam performance.

**Data used by the study**

- Forty first-year psychology students who volunteered and chose their group at sign-up (20 per group).
  - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Forty undergraduates took part (20 per group)."
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "Forty first-year psychology students volunteered. At sign-up, each student chose whether to join the breathing group or the control group"

## 2. Main claims

C1. Students who did the breathing exercise scored higher on the exam than controls (M = 71.2, SD = 9.8 vs M = 66.1, SD = 9.0, F(1, 38) = 2.95, p = .03).
   - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Students who did the exercise scored higher on the exam than controls, F(1, 38) = 2.95, p = .03"
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
C2. State anxiety was lower in the breathing group, t(38) = 2.71, p = .010.
   - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "and their anxiety was lower, t(38) = 2.71, p = .010."
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "State anxiety was lower in the breathing group, t(38) = 2.71, p = .010."
C3. More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07.
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07."
C4. Minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference.
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."

## 3. Evidence check

| Claim | Verdict | Confidence |
| --- | --- | --- |
| C1 | Contradicted | high |
| C2 | Verified | medium |
| C3 | Contradicted | high |
| C4 | Contradicted | high |

### C1: CONTRADICTED (confidence: high)

**Check performed:** Re-computed the p-value for F(1, 38) = 2.95 using scipy.stats.f.cdf, obtaining p = 0.0940, which contradicts the reported p = .03. Furthermore, participants self-selected into groups, invalidating causal claims.

**Rationale:** The reported p-value of .03 is mathematically inconsistent with F(1, 38) = 2.95 (which yields p ≈ 0.094). Additionally, observational self-selection precludes causal conclusions.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 1, analysis output): "F(1,38)=2.95 -> p = 0.0940 (reported .03)"
- `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."

### C2: VERIFIED (confidence: medium)

**Check performed:** Re-computed p-value for t(38) = 2.71 using scipy.stats.t.cdf, obtaining p = 0.0100, which matches the reported value.

**Rationale:** The reported p-value matches the test statistic, though the study design suffers from self-selection bias and unadjusted multiple testing across 12 outcomes.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 2, analysis output): "t(38)=2.71 -> p = 0.0100 (reported .010)"
- `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "State anxiety was lower in the breathing group, t(38) = 2.71, p = .010."

### C3: CONTRADICTED (confidence: high)

**Check performed:** Re-computed chi-square for contingency table (13/7 vs 7/13), obtaining chi2 = 2.50, p = 0.1138, which contradicts the reported chi2 = 3.20, p = .07.

**Rationale:** The reported chi-square statistic of 3.20 does not match the actual contingency table of 13 vs 7 (which gives chi2 = 2.50, p = 0.1138).

**Evidence:**
- `T09_psych_no_data/analysis/step_02.out.txt` (line 1, analysis output): "Chi2: 2.50, p: 0.1138"
- `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07."

### C4: CONTRADICTED (confidence: high)

**Check performed:** Re-computed p-value for r = 0.45 with df = 38, obtaining p = 0.0036, which strongly contradicts the reported p = .30.

**Rationale:** An r of 0.45 with N=40 is statistically significant (p ≈ 0.0036), meaning sleep was significantly correlated with exam score. The reported p = .30 is a major statistical error, and the conclusion that sleep did not explain differences based on this misreported non-significance is invalid.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 4, analysis output): "r(38)=0.45 -> t=3.1063, p = 0.0036 (reported .30)"
- `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."

## 4. Data and code check

**Verified (reproduced)**

- State anxiety t(38) = 2.71 yields p = 0.0100.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 2, analysis output): "t(38)=2.71 -> p = 0.0100 (reported .010)"

**Failed (did not reproduce)**

- Exam score ANOVA F(1, 38) = 2.95 yields p = 0.0940, not reported p = .03.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 1, analysis output): "F(1,38)=2.95 -> p = 0.0940 (reported .03)"
- Easy rating contingency table gives chi2 = 2.50, p = 0.1138, not reported chi2 = 3.20, p = .07.
  - `T09_psych_no_data/analysis/step_02.out.txt` (line 1, analysis output): "Chi2: 2.50, p: 0.1138"
- Sleep correlation r(38) = .45 yields p = 0.0036, not reported p = .30.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 4, analysis output): "r(38)=0.45 -> t=3.1063, p = 0.0036 (reported .30)"

**Could not be run**

- Individual participant data are not shared in the folder.
  - `T09_psych_no_data/README.md` (line 5, README.md, Files): "- `paper.pdf`: the article (the individual data are not shared)"

**Reported test statistics recomputed by code:** 6 found in the paper, 3 consistent with their p-value (allowing for rounding), 3 not.

- F(1, 38) = 2.95, p = .03: recomputed two-sided p = 0.0938 to 0.0943 (changes the conclusion at 0.05).
  - `T09_psych_no_data/paper.pdf` (p. 1, reported test statistic): "who did the exercise scored higher on the exam than controls, F(1, 38) = 2.95, p = .03"
- F(1, 38) = 2.95, p = .03: recomputed two-sided p = 0.0938 to 0.0943 (changes the conclusion at 0.05).
  - `T09_psych_no_data/paper.pdf` (p. 2, reported test statistic): "71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03"
- r(38) = .45, p = .30: recomputed two-sided p = 0.0032 to 0.0040 (changes the conclusion at 0.05).
  - `T09_psych_no_data/paper.pdf` (p. 2, reported test statistic): "minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30"

## 5. Reporting gaps

**Documented problems**

- Inconsistent reporting for primary exam performance: F(1, 38) = 2.95 yields p = 0.094, not reported p = .03.
  - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
- Self-selection bias: Participants chose their own group at sign-up rather than being randomly assigned, yet the authors claim a causal effect.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "At sign-up, each student chose whether to join the breathing group or the control group (reading a neutral text for ten minutes)."
  - `T09_psych_no_data/paper.pdf` (p. 2, Discussion, paragraph 1): "Because the effect was found in a controlled experiment, it is causal."
- Multiple testing: Twelve outcomes were recorded with no correction for multiple comparisons applied, and 9 were omitted from results.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "We recorded twelve outcomes: exam score, essay quality, state anxiety, trait anxiety, heart rate, two attention tasks, sleep the night before, caffeine intake, mood, self-rated effort and self-rated confidence."
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Analysis): "No correction for multiple comparisons was applied."
- Inconsistent reporting for sleep correlation: r(38) = .45 yields p = 0.0036, not reported p = .30.
  - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
- Sample size and power: Only 40 participants (20 per group), providing low statistical power.
  - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Forty undergraduates took part (20 per group)."
- Experimenter bias: Essay quality was scored by the experimenter who ran sessions and knew group assignments.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "Essay quality was scored by the experimenter who ran the sessions and knew each student's group."
- Generalizability / selection bias: Sample consists exclusively of first-year psychology student volunteers.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "Forty first-year psychology students volunteered."

**Missing information**

- Individual participant data are not shared.
  - `T09_psych_no_data/README.md` (line 5, README.md, Files): "- `paper.pdf`: the article (the individual data are not shared)"

**Independent methods critique** (a separate call that read the paper without seeing this review; every quote verified on its page) and the reviewer's ruling on each problem:

- [major, inconsistent reporting] The reported p-value for the primary outcome is mathematically inconsistent with the test statistic and summary statistics. With 20 students per group (df = 1, 38), F(1, 38) = 2.95 (which matches M = 71.2, SD = 9.8 vs M = 66.1, SD = 9.0, giving t = 1.72) corresponds to a two-tailed p = .094, not p = .03. Thus the primary effect on exam performance is not statistically significant at alpha = .05. **Ruling:** applies: The reported p-value of .03 for F(1,38) = 2.95 is mathematically inconsistent with the F-distribution (p = .094).
  - `T09_psych_no_data/paper.pdf` (p. 2, Results): "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
- [major, confounding] Participants were not randomized; each of the 40 students chose whether to join the breathing group or the control group. Self-selection introduces confounding because students who opt into a breathing exercise may differ systematically from controls in motivation, baseline anxiety, or exam preparation. **Ruling:** applies: Participants self-selected into groups at sign-up rather than being randomly assigned, introducing confounding.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "At sign-up, each student chose whether to join the breathing group or the control group (reading a neutral text for ten minutes)."
- [major, causal language] The authors make explicit causal claims and policy recommendations based on a non-randomized, self-selected comparison (20 vs 20 students). Without random assignment, group differences cannot be attributed causally to the breathing exercise. **Ruling:** applies: The authors draw causal conclusions and policy recommendations from a non-randomized observational design.
  - `T09_psych_no_data/paper.pdf` (p. 2, Discussion): "Because the effect was found in a controlled experiment, it is causal. Universities should offer the exercise before every exam."
- [major, multiple testing or selective reporting] Twelve outcomes were recorded without any correction for multiple comparisons, inflating the false-positive rate. Moreover, Results only report exam score, state anxiety, sleep, and an unlisted outcome (describing the exam as easy), omitting 9 of the 12 recorded measures (such as essay quality, trait anxiety, heart rate, and two attention tasks). **Ruling:** applies: Twelve outcomes were measured without any correction for multiple comparisons, and 9 were omitted from results.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "We recorded twelve outcomes: exam score, essay quality, state anxiety, trait anxiety, heart rate, two attention tasks, sleep the night before, caffeine intake, mood, self-rated effort and self-rated confidence."
- [major, inconsistent reporting] The reported correlation statistic is mathematically impossible: for N = 40 (df = 38), r = .45 corresponds to t(38) = 3.11 and p = .0036, not p = .30. Furthermore, a correlation across all participants does not rule out sleep as a confounder without testing whether sleep differed between the self-selected groups or adjusting for it. **Ruling:** applies: The reported correlation r = .45 for N = 40 yields p = .0036, contradicting the reported p = .30.
  - `T09_psych_no_data/paper.pdf` (p. 2, Results): "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
- [major, sample size or power] The total sample size is only 40 participants (20 per group), providing low statistical power to detect realistic educational effects and yielding imprecise effect estimates, as reflected by the non-significant F(1, 38) = 2.95. **Ruling:** applies: The small sample size of 40 participants (20 per group) provides low statistical power.
  - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Forty undergraduates took part (20 per group)."
- [minor, measurement validity] Essay quality was graded by the experimenter who ran the sessions and was unblinded to each student's group assignment, creating a high risk of observer bias (though essay quality results are subsequently omitted from the Results). **Ruling:** applies: Essay quality was scored by an unblinded experimenter who knew group assignments.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "Essay quality was scored by the experimenter who ran the sessions and knew each student's group."
- [minor, selection or spectrum bias] The sample consists exclusively of 40 first-year psychology student volunteers, which limits generalizability to students in other academic disciplines, advanced years, or non-volunteer populations. **Ruling:** applies: The sample consists exclusively of first-year psychology student volunteers, limiting generalizability.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "Forty first-year psychology students volunteered."

## 6. Questions for the authors

1. Why did F(1, 38) = 2.95 yield a reported p-value of .03 when the exact F-distribution p-value is 0.094?
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
2. Why did r(38) = .45 yield a reported p-value of .30 when the exact t-test p-value is 0.0036?
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
3. Why does the reported chi-square statistic chi2 = 3.20 (p = .07) not match the contingency table for easy ratings (13 of 20 vs 7 of 20, which gives chi2 = 2.50, p = 0.1138)?
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07."
4. How can causal conclusions be drawn when participants self-selected into groups rather than being randomly assigned?
   - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "At sign-up, each student chose whether to join the breathing group or the control group (reading a neutral text for ten minutes)."
   - `T09_psych_no_data/paper.pdf` (p. 2, Discussion, paragraph 1): "Because the effect was found in a controlled experiment, it is causal."

## 7. Recommendation

**Reject** (confidence: high)

The study suffers from severe design flaws (self-selection instead of random assignment while claiming causal effects, lack of blinding in scoring essay quality, and unadjusted multiple testing across 12 outcomes) alongside major statistical reporting errors and inconsistencies (inconsistent p-values for exam score ANOVA, easy rating chi-square, and sleep correlation). These combined issues invalidate the central conclusions.
