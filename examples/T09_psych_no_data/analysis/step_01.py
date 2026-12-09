# Purpose: Check p-values corresponding to reported test statistics
# Run with the paper folder as working directory.
import scipy.stats as stats
import numpy as np

# F(1, 38) = 2.95
f_val = 2.95
p_f = 1 - stats.f.cdf(f_val, 1, 38)

# t(38) = 2.71
t_val = 2.71
p_t = 2 * (1 - stats.t.cdf(abs(t_val), 38))

# chi2(1, N = 40) = 3.20
chi2_val = 3.20
p_chi2 = 1 - stats.chi2.cdf(chi2_val, 1)

# r(38) = .45, p = .30
r_val = 0.45
# t for correlation: r * sqrt(df) / sqrt(1 - r^2)
t_r = r_val * np.sqrt(38) / np.sqrt(1 - r_val**2)
p_r = 2 * (1 - stats.t.cdf(abs(t_r), 38))

print(f"F(1,38)=2.95 -> p = {p_f:.4f} (reported .03)")
print(f"t(38)=2.71 -> p = {p_t:.4f} (reported .010)")
print(f"chi2(1)=3.20 -> p = {p_chi2:.4f} (reported .07)")
print(f"r(38)=0.45 -> t={t_r:.4f}, p = {p_r:.4f} (reported .30)")
