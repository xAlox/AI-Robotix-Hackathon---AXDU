# Purpose: Recompute SBP change, t-test, CI, responder counts, baseline means
# Run with the paper folder as working directory.
import pandas as pd, numpy as np
from scipy import stats
d=pd.read_csv('data/trial_participants.csv')
d['chg']=d.sbp_week12-d.sbp_baseline
for a in ['drug','placebo']:
    s=d[d.arm==a]
    print(a,'n',len(s),'baseline_mean',round(s.sbp_baseline.mean(),2),'mean_change',round(s.chg.mean(),2),'sd',round(s.chg.std(),2),'flag_responders',int(s.responder.sum()),'derived_responders(drop>=5)',int((s.chg<=-5).sum()),'flagged_but_drop<5',int(((s.responder==1)&(s.chg>-5)).sum()))
x=d[d.arm=='drug'].chg; y=d[d.arm=='placebo'].chg
t=stats.ttest_ind(x,y); diff=y.mean()-x.mean()
se=np.sqrt(x.var()/len(x)+y.var()/len(y)); df=len(x)+len(y)-2
print('diff_placebo_minus_drug',round(diff,2),'CI',round(diff-stats.t.ppf(.975,df)*se,2),round(diff+stats.t.ppf(.975,df)*se,2),'t',round(t.statistic,3),'p',round(t.pvalue,5))
print('fisher flagged 45/60 vs 30/60 p',round(stats.fisher_exact([[45,15],[30,30]])[1],5))
