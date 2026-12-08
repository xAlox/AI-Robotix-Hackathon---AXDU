# Purpose: Check columns and nulls in trial_participants.csv
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('data/trial_participants.csv')
print("Columns:", df.columns.tolist())
print("Null counts:\n", df.isnull().sum())
