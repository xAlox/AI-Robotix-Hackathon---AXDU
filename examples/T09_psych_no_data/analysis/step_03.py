# Purpose: Verify p-value for chi2 = 3.20
# Run with the paper folder as working directory.
import scipy.stats as stats
print(1 - stats.chi2.cdf(3.20, 1))
