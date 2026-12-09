# Purpose: Check alternative SBP change definition
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('data/trial_participants.csv')
df['diff_w12_base'] = df['sbp_week12'] - df['sbp_baseline']
print("Drug w12 - base mean:", df[df['arm']=='drug']['diff_w12_base'].mean())
print("Placebo w12 - base mean:", df[df['arm']=='placebo']['diff_w12_base'].mean())
