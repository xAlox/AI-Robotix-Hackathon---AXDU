# Purpose: Examine responder consistency and chi-square tests
# Run with the paper folder as working directory.
import pandas as pd
from scipy import stats

df = pd.read_csv('data/trial_participants.csv')
# Contingency table for CSV responder column
ct_csv = pd.crosstab(df['arm'], df['responder'])
print("Contingency table (CSV responder):")
print(ct_csv)
res_csv = stats.chi2_contingency(ct_csv)
print("Chi2 p-value (CSV responder):", res_csv.pvalue)

# Contingency table for calculated responder (change >= 5)
df['calc_resp'] = (df['sbp_baseline'] - df['sbp_week12'] >= 5).astype(int)
ct_calc = pd.crosstab(df['arm'], df['calc_resp'])
print("\nContingency table (calculated change >= 5):")
print(ct_calc)
res_calc = stats.chi2_contingency(ct_calc)
print("Chi2 p-value (calculated change >= 5):", res_calc.pvalue)

# Contingency table for paper reported responders: drug 45/60, placebo 30/60 (40% i.e. 24/60 or 30/75? Paper says 30 of 60 (40%))
# Wait! 30 of 60 is 50%, but paper says 30 of 60 participants (40%). 40% of 60 is 24.
print("\nPaper says: 45/60 (75%) drug, 30/60 (40%) placebo. Note 30/60 is 50%, not 40%!")
table_paper = [[45, 15], [24, 36]] # if 40% of 60 = 24
print("If placebo responders = 24 (40% of 60):")
print(stats.chi2_contingency(table_paper))

table_paper_30 = [[45, 15], [30, 30]] # if 30/60 (50%)
print("If placebo responders = 30 (30/60):")
print(stats.chi2_contingency(table_paper_30))
