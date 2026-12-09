# Purpose: Reproduce all reported numbers
# Run with the paper folder as working directory.
import pandas as pd,numpy as np
from scipy import stats
d=pd.read_csv('data/steps.csv')
print('n',len(d),d.intervention.value_counts().to_dict())
print('missing',d.isna().sum().sum())
a=d[d.intervention==1].daily_steps;b=d[d.intervention==0].daily_steps
print('mean prog %.1f ctrl %.1f diff %.1f'%(a.mean(),b.mean(),a.mean()-b.mean()))
t=stats.ttest_ind(a,b,equal_var=False);print('welch t %.3f p %.2e'%(t.statistic,t.pvalue))
va,vb=a.var()/len(a),b.var()/len(b);se=np.sqrt(va+vb);df=(va+vb)**2/(va**2/149+vb**2/149)
q=stats.t.ppf(.975,df);print('CI %.1f to %.1f df %.1f'%(a.mean()-b.mean()-q*se,a.mean()-b.mean()+q*se,df))
for g in [1,0]:
    s=d[d.intervention==g];print('arm',g,'meets',s.meets_7000.sum(),'%.1f'%(100*s.meets_7000.mean()),'recomputed>=7000',(s.daily_steps>=7000).sum())
print('pearson r %.3f'%stats.pearsonr(d.daily_steps,d.bmi)[0])
