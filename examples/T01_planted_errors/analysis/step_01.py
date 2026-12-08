# Purpose: Check dataset baseline numbers, SBP changes, t-test, and responder counts
# Run with the paper folder as working directory.
import pandas as pd
import numpy as np
from scipy import stats

df = pd.read_csv('data/trial_participants.csv')
print("Total rows:", len(df))
print("Arm counts:")
print(df['arm'].value_counts())

# Baseline SBP
print("\nBaseline SBP mean:")
print(df.groupby('arm')['sbp_baseline'].mean())

# Week 12 SBP
print("\nWeek 12 SBP mean:")
print(df.groupby('arm')['sbp_week12'].mean())

# Change in SBP (baseline - week12 or week12 - baseline?)
# Abstract: "Mean SBP fell by 12.4 mmHg with drug X and by 4.1 mmHg with placebo"
df['sbp_change'] = df['sbp_baseline'] - df['sbp_week12'] # positive value = fall in SBP
print("\nMean SBP fall (baseline - week12):")
print(df.groupby('arm')['sbp_change'].mean())
print("\nStd SBP fall:")
print(df.groupby('arm')['sbp_change'].std())

drug_change = df[df['arm'] == 'drug']['sbp_change']
placebo_change = df[df['arm'] == 'placebo']['sbp_change']

diff_mean = drug_change.mean() - placebo_change.mean()
# Two-sample t-test
ttest_ind = stats.ttest_ind(drug_change, placebo_change)
# Welch's t-test or pooled t-test?
ttest_welch = stats.ttest_ind(drug_change, placebo_change, equal_var=False)

# Let's compute CI for difference in means
n1, n2 = len(drug_change), len(placebo_change)
s1, s2 = drug_change.std(ddof=1), placebo_change.std(ddof=1)
s_pooled = np.sqrt(((n1 - 1)*s1**2 + (n2 - 1)*s2**2) / (n1 + n2 - 2))
se_diff_pooled = s_pooled * np.sqrt(1/n1 + 1/n2)
se_diff_unpooled = np.sqrt(s1**2/n1 + s2**2/n2)

t_crit_pooled = stats.t.ppf(0.975, df=n1+n2-2)
ci_pooled = (diff_mean - t_crit_pooled * se_diff_pooled, diff_mean + t_crit_pooled * se_diff_pooled)

print(f"Diff mean: {diff_mean:.4f}")
print(f"Pooled t-test p-value: {ttest_ind.pvalue:.6f}")
print(f"Pooled 95% CI: {ci_pooled[0]:.4f} to {ci_pooled[1]:.4f}")

# Responder analysis
print("\nResponder column in CSV vs calculated responder (change >= 5):")
df['calc_responder'] = (df['sbp_change'] >= 5.0).astype(int)
print("CSV responder values count:")
print(df.groupby(['arm', 'responder']).size())

print("Calculated responder values count (sbp_baseline - sbp_week12 >= 5):")
print(df.groupby(['arm', 'calc_responder']).size())

