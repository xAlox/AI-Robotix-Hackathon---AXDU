# Purpose: Verify chi2 calculation for easy rating
# Run with the paper folder as working directory.
import scipy.stats as stats
import numpy as np

# Chi2 contingency table for easy:
# Group 1 (breathing): easy=13, not=7
# Group 2 (control): easy=7, not=13
table = [[13, 7], [7, 13]]
chi2, p, dof, ex = stats.chi2_contingency(table)
print(f"Chi2: {chi2:.2f}, p: {p:.4f}")
