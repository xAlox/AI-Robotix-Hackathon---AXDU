# Review dossier: T09_psych_no_data

**Paper:** A Ten-Minute Breathing Exercise Improves Exam Performance in Undergraduates

**Run:** models claude-opus-5-5 · 158.6 s · 5 model calls · 1 tool calls · est. $0.43
**Citation check:** 43 of 43 citations validated against the source files (0 corrected, 0 removed).

## 1. Summary

The paper reports a study of 40 first-year psychology students (20 per group). Students chose for themselves whether to do a ten-minute breathing exercise or read a neutral text. The authors report that the breathing group scored higher on the exam (F(1,38)=2.95, p=.03) and had lower state anxiety (t(38)=2.71, p=.010). They also report that more breathing-group students found the exam easy (chi2=3.20, p=.07) and that sleep correlated with exam score (r=.45, p=.30), and they conclude that 'sleep did not explain the group difference'. They conclude that the exercise causes better exam performance and should be offered before every exam.

**Data used by the study**

- 40 first-year psychology student volunteers who chose their own group (breathing n=20, control n=20). The individual data are not shared.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "Forty first-year psychology students volunteered. At sign-up, each student chose whether to join the breathing group or the control group"
  - `T09_psych_no_data/README.md` (line 5, Files): "- `paper.pdf`: the article (the individual data are not shared)"

## 2. Main claims

C1. The breathing group scored higher on the exam (M=71.2, SD=9.8 vs M=66.1, SD=9.0), F(1,38)=2.95, p=.03.
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
   - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Students who did the exercise scored higher on the exam than controls, F(1, 38) = 2.95, p = .03"
C2. State anxiety was lower in the breathing group, t(38)=2.71, p=.010.
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "State anxiety was lower in the breathing group, t(38) = 2.71, p = .010."
C3. More breathing-group students described the exam as easy (13/20 vs 7/20), chi2(1, N=40)=3.20, p=.07.
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07."
C4. Sleep correlated with exam score, r(38)=.45, p=.30, 'so sleep did not explain the group difference'.
   - `T09_psych_no_data/paper.pdf` (p. 2, Results, paragraph 1): "minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
C5. The breathing exercise causally improves exam performance because this was a controlled experiment, and it should be offered before every exam.
   - `T09_psych_no_data/paper.pdf` (p. 2, Discussion): "Because the effect was found in a controlled experiment, it is causal. Universities should offer the exercise before every exam."

## 3. Evidence check

| Claim | Verdict | Confidence |
| --- | --- | --- |
| C1 | Contradicted | high |
| C2 | Verified | medium |
| C3 | Contradicted | high |
| C4 | Contradicted | high |
| C5 | Contradicted | high |

### C1: CONTRADICTED (confidence: high)

**Check performed:** Recomputed the p-value for F(1,38)=2.95, and recomputed the test statistic from the reported means and SDs with n=20 per group.

**Rationale:** The reported means and SDs give F=2.94, which matches the reported F. That F corresponds to p=.094, not p=.03. No one-sided or corrected test is described that could explain the gap. The primary outcome is therefore not significant at .05.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 1, output line 1): "p for F(1,38)=2.95: 0.094"
- `T09_psych_no_data/analysis/step_01.out.txt` (line 2, output line 2): "t from means/SDs: 1.714 F=t^2: 2.938 p: 0.0946"

### C2: VERIFIED (confidence: medium)

**Check performed:** Recomputed the two-tailed p-value for t(38)=2.71.

**Rationale:** Only the statistic–p-value consistency could be checked, and it matches (p=.010). Group means and SDs are not reported. The result would not survive a Bonferroni correction across 12 outcomes (.05/12≈.004). Self-selected groups preclude a causal reading.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 4, output line 4): "p for t(38)=2.71: 0.01"
- `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "their anxiety was lower, t(38) = 2.71, p = .010"

### C3: CONTRADICTED (confidence: high)

**Check performed:** Recomputed the chi-square from the 2x2 table, with and without Yates correction.

**Rationale:** The counts give chi2=3.60 (p=.058) without correction and chi2=2.50 (p=.114) with Yates correction. Neither matches the reported 3.20, although 3.20 is consistent with the reported p=.07. The result is non-significant under every version, so the significance conclusion is unchanged.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 5, output line 5): "chi2 uncorrected: 3.6 p: 0.0578"
- `T09_psych_no_data/analysis/step_01.out.txt` (line 6, output line 6): "chi2 Yates: 2.5 p: 0.1138"
- `T09_psych_no_data/analysis/step_01.out.txt` (line 7, output line 7): "p for chi2(1)=3.20: 0.0736"

### C4: CONTRADICTED (confidence: high)

**Check performed:** Recomputed the p-value for r=.45 with df=38.

**Rationale:** r=.45 with df=38 gives p=.0036, not .30. The inference is also unsupported: a strong pooled correlation makes sleep a plausible confounder, and sleep was never compared between the groups.

**Evidence:**
- `T09_psych_no_data/analysis/step_01.out.txt` (line 8, output line 8): "r=.45 t: 3.106 p: 0.0036"

### C5: CONTRADICTED (confidence: high)

**Check performed:** Compared the design described in the Methods with the causal claim, and used the recomputed exam p-value.

**Rationale:** Groups were self-selected rather than randomised, so causal inference is not supported. The exam effect is also not significant (p=.094).

**Evidence:**
- `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "each student chose whether to join the breathing group or the control group"
- `T09_psych_no_data/analysis/step_01.out.txt` (line 1, output line 1): "p for F(1,38)=2.95: 0.094"

## 4. Data and code check

**Verified (reproduced)**

- The exam F is consistent with the reported means and SDs (F=2.94).
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 2, line 2): "t from means/SDs: 1.714 F=t^2: 2.938 p: 0.0946"
- The anxiety t(38)=2.71 gives p=.010, as reported.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 4, line 4): "p for t(38)=2.71: 0.01"

**Failed (did not reproduce)**

- The exam p-value is .094, not the reported .03.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 1, line 1): "p for F(1,38)=2.95: 0.094"
- The chi-square from the 13/20 vs 7/20 counts is 3.60 (or 2.50 with Yates correction), not the reported 3.20.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 5, line 5): "chi2 uncorrected: 3.6 p: 0.0578"
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 6, line 6): "chi2 Yates: 2.5 p: 0.1138"
- The p-value for r=.45 with df=38 is .0036, not the reported .30.
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 8, line 8): "r=.45 t: 3.106 p: 0.0036"

**Could not be run**

- No raw-data reanalysis was possible because individual data are not shared, and no analysis code is provided.
  - `T09_psych_no_data/README.md` (line 5, Files): "- `paper.pdf`: the article (the individual data are not shared)"

**Reported test statistics recomputed by code:** 6 found in the paper, 3 consistent with their p-value (allowing for rounding), 3 not.

- F(1, 38) = 2.95, p = .03: recomputed two-sided p = 0.0938 to 0.0943 (changes the conclusion at 0.05).
  - `T09_psych_no_data/paper.pdf` (p. 1, reported test statistic): "who did the exercise scored higher on the exam than controls, F(1, 38) = 2.95, p = .03"
- F(1, 38) = 2.95, p = .03: recomputed two-sided p = 0.0938 to 0.0943 (changes the conclusion at 0.05).
  - `T09_psych_no_data/paper.pdf` (p. 2, reported test statistic): "71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03"
- r(38) = .45, p = .30: recomputed two-sided p = 0.0032 to 0.0040 (changes the conclusion at 0.05).
  - `T09_psych_no_data/paper.pdf` (p. 2, reported test statistic): "minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30"

## 5. Reporting gaps

**Documented problems**

- Group assignment was self-selected, not randomised, so groups may differ in motivation, ability or anxiety (selection bias and confounding). This weakens C1, C2 and C5.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "At sign-up, each student chose whether to join the breathing group or the control group"
- Causal language and a policy recommendation are drawn from a non-randomised comparison that the paper calls a 'controlled experiment' (C5).
  - `T09_psych_no_data/paper.pdf` (p. 2, Discussion): "Because the effect was found in a controlled experiment, it is causal. Universities should offer the exercise before every exam."
- The exam p-value is misreported: F(1,38)=2.95 gives p=.094, not .03, in both the abstract and the Results. The primary outcome is not significant (C1, C5).
  - `T09_psych_no_data/paper.pdf` (p. 2, Results): "than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03"
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 1, line 1): "p for F(1,38)=2.95: 0.094"
- The correlation p-value is misreported: r(38)=.45 gives p=.0036, not .30. Sleep is then a plausible confounder that was never compared between groups, so the claim that 'sleep did not explain the group difference' is unsupported (C4, C5).
  - `T09_psych_no_data/paper.pdf` (p. 2, Results): "minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 8, line 8): "r=.45 t: 3.106 p: 0.0036"
- The chi-square does not reproduce from the reported counts: 3.60 uncorrected or 2.50 with Yates correction, versus the reported 3.20 (C3).
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 5, line 5): "chi2 uncorrected: 3.6 p: 0.0578"
- Twelve outcomes were recorded with no multiple-comparison correction, and most are not reported (selective reporting risk). The anxiety result (p=.010) would not survive a Bonferroni correction (.05/12≈.004) (C2).
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "We recorded twelve outcomes: exam score, essay quality, state anxiety, trait anxiety, heart rate, two attention tasks"
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Analysis): "No correction for multiple comparisons was applied."
- Essay quality was scored by an experimenter who knew each student's group (unblinded rating), and its results are not reported.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "Essay quality was scored by the experimenter who ran the sessions and knew each student's group."
- The sample is small and unrepresentative: 20 volunteers per group from one course. Power to detect d=0.5 is about 34%, and the results do not generalise to 'every exam' (C1, C5).
  - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Forty undergraduates took part (20 per group)."
  - `T09_psych_no_data/analysis/step_01.out.txt` (line 9, line 9): "power d=0.5 n=20/group: 0.338"

**Missing information**

- The individual data and analysis code are not shared. The paper gives no anxiety means or SDs, no results for the other outcomes, no preregistration and no power analysis.
  - `T09_psych_no_data/README.md` (line 5, Files): "- `paper.pdf`: the article (the individual data are not shared)"

**Independent methods critique** (a separate call that read the paper without seeing this review; every quote verified on its page) and the reviewer's ruling on each problem:

- [major, selection or spectrum bias] Students chose their own group; there was no random assignment. Self-selected groups can differ in motivation, ability or anxiety, so the group difference cannot be attributed to the exercise. **Ruling:** applies: The Methods state that students chose their own group, so there was no randomisation.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "At sign-up, each student chose whether to join the breathing group or the control group"
- [major, causal language] The Discussion calls the study a 'controlled experiment' and the effect 'causal', yet allocation was self-selected. This is an observational group comparison, and the causal claim and the policy recommendation (offer it before every exam) are not supported. **Ruling:** applies: The Discussion asserts causality and makes a policy recommendation despite self-selected allocation.
  - `T09_psych_no_data/paper.pdf` (p. 2, Discussion): "Because the effect was found in a controlled experiment, it is causal. Universities should offer the exercise before every exam."
- [major, inconsistent reporting] F(1,38)=2.95 corresponds to p≈.09, not p=.03. The means (71.2 vs 66.1, SDs 9.8/9.0, n=20 each) also give F≈2.9, p≈.09. The primary outcome is therefore not significant. **Ruling:** applies: The recomputed p for F(1,38)=2.95 is .094, and the means and SDs give the same F.
  - `T09_psych_no_data/paper.pdf` (p. 2, Results): "than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03"
- [major, inconsistent reporting] r(38)=.45 with n=40 gives p≈.004, not .30. Moreover, a strong correlation between sleep and exam score suggests sleep is a potential confounder, which the paper never compares between groups. The inference that sleep does not explain the difference is unsupported. **Ruling:** applies: The recomputed p for r=.45 is .0036, and sleep was never compared between groups.
  - `T09_psych_no_data/paper.pdf` (p. 2, Results): "minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
- [major, multiple testing or selective reporting] Twelve outcomes were recorded with no correction for multiple comparisons. Only a few are reported; essay quality, attention tasks, heart rate and others are not reported. The anxiety result (p=.010) would not survive a Bonferroni correction (.05/12≈.004). **Ruling:** applies: Twelve outcomes were tested with no correction, most are unreported, and the anxiety p=.010 exceeds .05/12.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures/Analysis): "We recorded twelve outcomes: exam score, essay quality, state anxiety, trait anxiety, heart rate, two attention tasks"
- [minor, measurement validity] Essay quality was scored by an unblinded experimenter who knew each student's group, which introduces potential rater bias. Its results are also not reported. **Ruling:** applies: The essay rater knew group assignment and essay results are not reported; this is a secondary issue.
  - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Measures): "Essay quality was scored by the experimenter who ran the sessions and knew each student's group."
- [minor, sample size or power] Only 20 per group of volunteer first-year psychology students. This gives low power for a ~5-point difference, and the sample does not generalize to 'every exam'. **Ruling:** applies: With n=20 per group the power is about 34% for d=0.5, and the volunteer sample from one course does not support 'every exam'.
  - `T09_psych_no_data/paper.pdf` (p. 1, Abstract): "Forty undergraduates took part (20 per group)."

## 6. Questions for the authors

1. F(1,38)=2.95 corresponds to p=.094. Please correct the exam p-value and revise the conclusion accordingly.
   - `T09_psych_no_data/analysis/step_01.out.txt` (line 1, line 1): "p for F(1,38)=2.95: 0.094"
2. r(38)=.45 gives p≈.004. Please correct this value, compare sleep between the groups, and adjust the exam comparison for sleep.
   - `T09_psych_no_data/analysis/step_01.out.txt` (line 8, line 8): "r=.45 t: 3.106 p: 0.0036"
3. How was chi2=3.20 obtained when the 13/20 vs 7/20 counts give 3.60 (or 2.50 with Yates correction)?
   - `T09_psych_no_data/analysis/step_01.out.txt` (line 5, line 5): "chi2 uncorrected: 3.6 p: 0.0578"
4. Why were students allowed to choose their own group rather than being randomised? Can you report baseline comparisons between groups (e.g., prior grades, trait anxiety)?
   - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Participants): "each student chose whether to join the breathing group or the control group"
5. Please report all twelve outcomes, including blinded essay ratings, with a multiple-comparison correction. Please also share the individual data and code.
   - `T09_psych_no_data/paper.pdf` (p. 1, Methods, Analysis): "No correction for multiple comparisons was applied."

## 7. Recommendation

**Reject** (confidence: high)

I recommend rejection. Recomputed from the paper's own statistics, the primary exam result is not significant (p=.094 rather than .03). The sleep correlation p-value and the chi-square are misreported, and sleep is a plausible unexamined confounder. Self-selected allocation makes the causal claim and policy recommendation unsupportable whatever the revision. Uncorrected testing of twelve outcomes and unblinded scoring add further problems.
