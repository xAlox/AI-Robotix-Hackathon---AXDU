# Purpose: Check age distribution and group means
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('datos/pacientes.csv')
print(df['edad'].describe())
print("Mean age among diabetics:", df[df['diabetes'] == 1]['edad'].mean())
print("Mean age among non-diabetics:", df[df['diabetes'] == 0]['edad'].mean())
