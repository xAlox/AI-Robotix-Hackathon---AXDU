# Purpose: Verify trial participant data and primary outcome calculations
# Run with the paper folder as working directory.
import pandas as pd
import numpy as np
from scipy import stats

df = pd.read_csv('data/trial_participants.csv')
print("Columns:", df.columns.tolist())
print("Shape:", df.shape)

# Let's check arms
print("Arm counts:\n", df['arm'].value_counts())

# Calculate change in SBP (sbp_week12 - sbp_baseline or baseline - week12? Let's check definition: "mean SBP fell by 12.4 mmHg with drug X and by 4.1 mmHg with placebo")
# Let's see what sbp_baseline - sbp_week12 gives:
df['change_sbp'] = df['sbp_baseline'] - df['sbp_week12']

drug_change = df[df['arm'] == 'drug']['change_sbp']
placebo_change = df[df['arm'] == 'placebo']['change_sbp']

print("Drug X change in SBP mean:", drug_change.mean(), "std:", drug_change.std(), "n:", len(drug_change))
print("Placebo change in SBP mean:", placebo_change.mean(), "std:", placebo_change.std(), "n:", len(placebo_change))

diff = drug_change.mean() - placebo_change.mean()
t_stat, p_val = stats.ttest_ind(drug_change, placebo_change)
print(f"Difference: {diff:.2f}, t-stat: {t_stat:.4f}, p-val: {p_val}")

# Confidence interval for difference in means
se_diff = np.sqrt(drug_change.var()/len(drug_change) + placebo_change.var()/len(placebo_change))
ci_low = diff - 1.96 * se_diff
ci_high = diff + 1.96 * se_diff
print(f"95% CI: {ci_low:.2f} to {ci_high:.2f}")

# Responders (SBP reduction of at least 5 mmHg)
# Let's check responder column vs calculated change >= 5
df['calc_responder'] = (df['change_sbp'] >= 5).astype(int)
print("Responder column counts by arm:\n", pd.crosstab(df['arm'], df['responder']))
print("Calc responder counts by arm:\n", pd.crosstab(df['arm'], df['calc_responder']))

# Baseline characteristics: age? Wait, is age in trial_participants.csv?
print(df.head())
