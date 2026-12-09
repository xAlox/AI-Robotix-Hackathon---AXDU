# Purpose: Inspect distribution of trial participant data
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('data/trial_participants.csv')
print(df.describe())
