# Purpose: Check if 12.4 or 4.1 appears in changes
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('data/trial_participants.csv')
print("Let's check if any rows match 12.4 or 4.1 change:")
df['change'] = df['sbp_baseline'] - df['sbp_week12']
print(df[df['change'] == 12.4])
print(df[df['change'] == 4.1])
