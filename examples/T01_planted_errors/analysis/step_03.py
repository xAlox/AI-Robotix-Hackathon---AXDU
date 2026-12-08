# Purpose: Compute detailed summary stats from CSV
# Run with the paper folder as working directory.
import pandas as pd
import numpy as np

df = pd.read_csv('data/trial_participants.csv')
print("Baseline SBP in CSV by arm:")
print(df.groupby('arm')['sbp_baseline'].agg(['mean', 'std', 'count']))
print("\nWeek 12 SBP in CSV by arm:")
print(df.groupby('arm')['sbp_week12'].agg(['mean', 'std', 'count']))

df['change'] = df['sbp_baseline'] - df['sbp_week12']
print("\nChange in SBP in CSV by arm:")
print(df.groupby('arm')['change'].agg(['mean', 'std', 'count']))
