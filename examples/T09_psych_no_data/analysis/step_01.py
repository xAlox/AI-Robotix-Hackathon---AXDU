# Purpose: Recompute p-values and test statistics from reported summary numbers
# Run with the paper folder as working directory.
from scipy import stats
import numpy as np
print("p for F(1,38)=2.95:", round(stats.f.sf(2.95,1,38),4))
sp=np.sqrt((19*9.8**2+19*9.0**2)/38); t=(71.2-66.1)/(sp*np.sqrt(2/20))
print("t from means/SDs:", round(t,3), "F=t^2:", round(t**2,3), "p:", round(2*stats.t.sf(t,38),4))
print("Cohen d:", round((71.2-66.1)/sp,3))
print("p for t(38)=2.71:", round(2*stats.t.sf(2.71,38),4))
tab=[[13,7],[7,13]]
c,p,_,_=stats.chi2_contingency(tab,correction=False); print("chi2 uncorrected:",round(c,3),"p:",round(p,4))
c,p,_,_=stats.chi2_contingency(tab,correction=True); print("chi2 Yates:",round(c,3),"p:",round(p,4))
print("p for chi2(1)=3.20:", round(stats.chi2.sf(3.2,1),4))
r=.45; tr=r*np.sqrt(38)/np.sqrt(1-r**2); print("r=.45 t:",round(tr,3),"p:",round(2*stats.t.sf(tr,38),4))
from statsmodels.stats.power import TTestIndPower
print("power d=0.5 n=20/group:", round(TTestIndPower().power(0.5,nobs1=20,alpha=0.05),3))