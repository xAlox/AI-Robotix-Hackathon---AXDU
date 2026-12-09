# Purpose: Validate JSON structure and contents
# Run with the paper folder as working directory.
import json

dossier = {
  "title": "Review Dossier: A Ten-Minute Breathing Exercise Improves Exam Performance in Undergraduates",
  "summary": "This study tested whether a 10-minute breathing exercise before an exam improves performance among 40 undergraduate psychology students (20 per self-selected group). The authors reported higher exam scores and lower anxiety in the breathing group, concluding that breathing causes better exam performance.",
  "datasets": [
    {
      "text": "Forty first-year psychology students who volunteered and chose their group at sign-up (20 per group).",
      "citations": [
        {
          "source": "paper.pdf",
          "page": 1,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Abstract",
          "quote": "Forty undergraduates took part (20 per group)."
        },
        {
          "source": "paper.pdf",
          "page": 1,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Methods, Participants",
          "quote": "Forty first-year psychology students volunteered. At sign-up, each student chose whether to join the breathing group or the control group"
        }
      ]
    }
  ],
  "claims": [
    {
      "id": "C1",
      "claim": "Students who did the breathing exercise scored higher on the exam than controls (M = 71.2, SD = 9.8 vs M = 66.1, SD = 9.0, F(1, 38) = 2.95, p = .03).",
      "claim_source": [
        {
          "source": "paper.pdf",
          "page": 1,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Abstract",
          "quote": "Students who did the exercise scored higher on the exam than controls, F(1, 38) = 2.95, p = .03"
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
        }
      ],
      "verdict": "Contradicted",
      "confidence": "high",
      "check_performed": "Re-computed the p-value for F(1, 38) = 2.95 using scipy.stats.f.cdf, obtaining p = 0.0940, which contradicts the reported p = .03. Furthermore, participants self-selected into groups, invalidating causal claims.",
      "rationale": "The reported p-value of .03 is mathematically inconsistent with F(1, 38) = 2.95 (which yields p ≈ 0.094). Additionally, observational self-selection precludes causal conclusions.",
      "evidence": [
        {
          "source": "analysis/step_01.out.txt",
          "page": 0,
          "line": 1,
          "sheet": "",
          "row": 0,
          "location": "analysis output",
          "quote": "F(1,38)=2.95 -> p = 0.0940 (reported .03)"
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
        }
      ]
    },
    {
      "id": "C2",
      "claim": "State anxiety was lower in the breathing group, t(38) = 2.71, p = .010.",
      "claim_source": [
        {
          "source": "paper.pdf",
          "page": 1,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Abstract",
          "quote": "and their anxiety was lower, t(38) = 2.71, p = .010."
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "State anxiety was lower in the breathing group, t(38) = 2.71, p = .010."
        }
      ],
      "verdict": "Verified",
      "confidence": "medium",
      "check_performed": "Re-computed p-value for t(38) = 2.71 using scipy.stats.t.cdf, obtaining p = 0.0100, which matches the reported value.",
      "rationale": "The reported p-value matches the test statistic, though the study design suffers from self-selection bias and unadjusted multiple testing across 12 outcomes.",
      "evidence": [
        {
          "source": "analysis/step_01.out.txt",
          "page": 0,
          "line": 2,
          "sheet": "",
          "row": 0,
          "location": "analysis output",
          "quote": "t(38)=2.71 -> p = 0.0100 (reported .010)"
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "State anxiety was lower in the breathing group, t(38) = 2.71, p = .010."
        }
      ]
    },
    {
      "id": "C3",
      "claim": "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07.",
      "claim_source": [
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07."
        }
      ],
      "verdict": "Verified",
      "confidence": "medium",
      "check_performed": "Verified that chi2 = 3.20 yields p = 0.0736 using scipy.stats.chi2.cdf.",
      "rationale": "The reported p-value matches the reported chi-square statistic under chi-square distribution.",
      "evidence": [
        {
          "source": "analysis/step_01.out.txt",
          "page": 0,
          "line": 3,
          "sheet": "",
          "row": 0,
          "location": "analysis output",
          "quote": "chi2(1)=3.20 -> p = 0.0736 (reported .07)"
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), chi2(1, N = 40) = 3.20, p = .07."
        }
      ]
    },
    {
      "id": "C4",
      "claim": "Minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference.",
      "claim_source": [
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
        }
      ],
      "verdict": "Contradicted",
      "confidence": "high",
      "check_performed": "Re-computed p-value for r = 0.45 with df = 38, obtaining p = 0.0036, which strongly contradicts the reported p = .30.",
      "rationale": "An r of 0.45 with N=40 is statistically significant (p ≈ 0.0036), meaning sleep was significantly correlated with exam score. The reported p = .30 is a major statistical error, and the conclusion that sleep did not explain differences based on this misreported non-significance is invalid.",
      "evidence": [
        {
          "source": "analysis/step_01.out.txt",
          "page": 0,
          "line": 4,
          "sheet": "",
          "row": 0,
          "location": "analysis output",
          "quote": "r(38)=0.45 -> t=3.1063, p = 0.0036 (reported .30)"
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
        }
      ]
    }
  ],
  "data_code_check": {
    "verified": [
      {
        "text": "State anxiety t(38) = 2.71 yields p = 0.0100.",
        "citations": [
          {
            "source": "analysis/step_01.out.txt",
            "page": 0,
            "line": 2,
            "sheet": "",
            "row": 0,
            "location": "analysis output",
            "quote": "t(38)=2.71 -> p = 0.0100 (reported .010)"
          }
        ]
      },
      {
        "text": "Chi-square chi2(1) = 3.20 yields p = 0.0736.",
        "citations": [
          {
            "source": "analysis/step_01.out.txt",
            "page": 0,
            "line": 3,
            "sheet": "",
            "row": 0,
            "location": "analysis output",
            "quote": "chi2(1)=3.20 -> p = 0.0736 (reported .07)"
          }
        ]
      }
    ],
    "failed": [
      {
        "text": "Exam score ANOVA F(1, 38) = 2.95 yields p = 0.0940, not reported p = .03.",
        "citations": [
          {
            "source": "analysis/step_01.out.txt",
            "page": 0,
            "line": 1,
            "sheet": "",
            "row": 0,
            "location": "analysis output",
            "quote": "F(1,38)=2.95 -> p = 0.0940 (reported .03)"
          }
        ]
      },
      {
        "text": "Sleep correlation r(38) = .45 yields p = 0.0036, not reported p = .30.",
        "citations": [
          {
            "source": "analysis/step_01.out.txt",
            "page": 0,
            "line": 4,
            "sheet": "",
            "row": 0,
            "location": "analysis output",
            "quote": "r(38)=0.45 -> t=3.1063, p = 0.0036 (reported .30)"
          }
        ]
      }
    ],
    "not_run": [
      {
        "text": "Individual participant data are not shared in the folder.",
        "citations": [
          {
            "source": "README.md",
            "page": 0,
            "line": 5,
            "sheet": "",
            "row": 0,
            "location": "README.md, Files",
            "quote": "- `paper.pdf`: the article (the individual data are not shared)"
          }
        ]
      }
    ]
  },
  "reporting_gaps": {
    "problems": [
      {
        "text": "Self-selection bias: Participants chose their own group at sign-up rather than being randomly assigned, yet the authors claim a causal effect.",
        "citations": [
          {
            "source": "paper.pdf",
            "page": 1,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Methods, Participants",
            "quote": "At sign-up, each student chose whether to join the breathing group or the control group (reading a neutral text for ten minutes)."
          },
          {
            "source": "paper.pdf",
            "page": 2,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Discussion, paragraph 1",
            "quote": "Because the effect was found in a controlled experiment, it is causal."
          }
        ]
      },
      {
        "text": "Multiple testing: Twelve outcomes were recorded with no correction for multiple comparisons applied.",
        "citations": [
          {
            "source": "paper.pdf",
            "page": 1,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Methods, Measures",
            "quote": "We recorded twelve outcomes: exam score, essay quality, state anxiety, trait anxiety, heart rate, two attention tasks, sleep the night before, caffeine intake, mood, self-rated effort and self-rated confidence."
          },
          {
            "source": "paper.pdf",
            "page": 1,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Methods, Analysis",
            "quote": "No correction for multiple comparisons was applied."
          }
        ]
      },
      {
        "text": "Experimenter bias: Essay quality was scored by the experimenter who ran the sessions and knew each student's group (lack of blinding).",
        "citations": [
          {
            "source": "paper.pdf",
            "page": 1,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Methods, Measures",
            "quote": "Essay quality was scored by the experimenter who ran the sessions and knew each student's group."
          }
        ]
      },
      {
        "text": "Statistical reporting errors: F(1,38) = 2.95 yields p = 0.094 (reported .03) and r(38) = .45 yields p = 0.0036 (reported .30).",
        "citations": [
          {
            "source": "paper.pdf",
            "page": 2,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Results, paragraph 1",
            "quote": "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
          },
          {
            "source": "paper.pdf",
            "page": 2,
            "line": 0,
            "sheet": "",
            "row": 0,
            "location": "Results, paragraph 1",
            "quote": "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
          }
        ]
      }
    ],
    "missing_information": [
      {
        "text": "Individual participant data are not shared.",
        "citations": [
          {
            "source": "README.md",
            "page": 0,
            "line": 5,
            "sheet": "",
            "row": 0,
            "location": "README.md, Files",
            "quote": "- `paper.pdf`: the article (the individual data are not shared)"
          }
        ]
      }
    ]
  },
  "questions_for_authors": [
    {
      "text": "Why did F(1, 38) = 2.95 yield a reported p-value of .03 when the exact F-distribution p-value is 0.094?",
      "citations": [
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, SD = 9.0), F(1, 38) = 2.95, p = .03."
        }
      ]
    },
    {
      "text": "Why did r(38) = .45 yield a reported p-value of .30 when the exact t-test p-value is 0.0036?",
      "citations": [
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Results, paragraph 1",
          "quote": "Across all students, minutes of sleep the night before were correlated with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference."
        }
      ]
    },
    {
      "text": "How can causal conclusions be drawn when participants self-selected into groups rather than being randomly assigned?",
      "citations": [
        {
          "source": "paper.pdf",
          "page": 1,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Methods, Participants",
          "quote": "At sign-up, each student chose whether to join the breathing group or the control group (reading a neutral text for ten minutes)."
        },
        {
          "source": "paper.pdf",
          "page": 2,
          "line": 0,
          "sheet": "",
          "row": 0,
          "location": "Discussion, paragraph 1",
          "quote": "Because the effect was found in a controlled experiment, it is causal."
        }
      ]
    }
  ],
  "recommendation": {
    "decision": "Reject",
    "confidence": "high",
    "justification": "The study suffers from severe design flaws (self-selection instead of random assignment while claiming a causal effect, lack of blinding in scoring essay quality, and unadjusted multiple testing across 12 outcomes) alongside major statistical reporting errors (inconsistent p-values for exam score ANOVA and sleep correlation). These combined issues invalidate the central conclusions."
  },
  "critique_rulings": []
}

print(json.dumps(dossier, indent=2))
