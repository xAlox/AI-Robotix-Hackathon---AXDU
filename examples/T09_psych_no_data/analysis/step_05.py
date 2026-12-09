# Purpose: Verify critique_rulings list length
# Run with the paper folder as working directory.
import json

critique_rulings = [
  {"item": 1, "applies": True, "reason": "The reported p-value of .03 for F(1,38) = 2.95 is mathematically inconsistent with the F-distribution (p = .094)."},
  {"item": 2, "applies": True, "reason": "Participants self-selected into groups at sign-up rather than being randomly assigned, introducing confounding."},
  {"item": 3, "applies": True, "reason": "The authors draw causal conclusions and policy recommendations from a non-randomized observational design."},
  {"item": 4, "applies": True, "reason": "Twelve outcomes were measured without any correction for multiple comparisons, and 9 were omitted from results."},
  {"item": 5, "applies": True, "reason": "The reported correlation r = .45 for N = 40 yields p = .0036, contradicting the reported p = .30."},
  {"item": 6, "applies": True, "reason": "The small sample size of 40 participants (20 per group) provides low statistical power."},
  {"item": 7, "applies": True, "reason": "Essay quality was scored by an unblinded experimenter who knew group assignments."},
  {"item": 8, "applies": True, "reason": "The sample consists exclusively of first-year psychology student volunteers, limiting generalizability."}
]

print(len(critique_rulings))
