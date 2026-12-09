# Purpose: Recompute n, mean age, diabetes prevalence
# Run with the paper folder as working directory.
import pandas as pd
from statsmodels.stats.proportion import proportion_confint
d=pd.read_csv('datos/pacientes.csv')
print('n rows',len(d),'unique ids',d.id.nunique())
print('mean age',round(d.edad.mean(),2),'sd',round(d.edad.std(),2),'missing',d.edad.isna().sum())
k=int(d.diabetes.sum());print('diabetes n',k,'pct',round(100*k/len(d),2))
lo,hi=proportion_confint(k,len(d),method='wilson');print('wilson95',round(lo*100,1),round(hi*100,1))
