# Purpose: Verify responder counts by arm in CSV
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('data/trial_participants.csv')
print(df[df['arm'] == 'placebo']['responder'].value_counts())
print(df[df['arm'] == 'drug']['responder'].value_counts())
