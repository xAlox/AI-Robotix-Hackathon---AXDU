# Purpose: Verify patient count, mean age, and diabetes prevalence from CSV
# Run with the paper folder as working directory.
import pandas as pd
df = pd.read_csv('datos/pacientes.csv')
print("N:", len(df))
print("Mean age:", df['edad'].mean())
print("Diabetes sum:", df['diabetes'].sum())
print("Diabetes mean (prevalence):", df['diabetes'].mean() * 100)
