# Purpose: Check Table 1 baseline comparison with CSV
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('data/trial_participants.csv')
print("Table 1 Baseline SBP: Drug X = 152.3, Placebo = 151.9")
print("CSV Baseline SBP mean:", df.groupby('arm')['sbp_baseline'].mean())
print("Table 1 Age: Drug X = 54.1, Placebo = 53.8")
print("Does CSV have age?", 'age' in df.columns)
