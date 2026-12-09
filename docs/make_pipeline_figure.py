#!/usr/bin/env python3
"""Draw docs/pipeline.png, the pipeline figure used in the README, the Kaggle Writeup and the video.

    python docs/make_pipeline_figure.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

OUT = Path(__file__).resolve().parent / "pipeline.png"

INK, MUTED = "#1f2328", "#59636e"
MODEL = ("#ddf4ff", "#0969da")    # fill, edge: stages where a model answers
CODE = ("#dafbe1", "#1a7f37")     # stages that are plain code
INPUT = ("#f6f8fa", "#8c959f")

W, H = 16, 9
fig = plt.figure(figsize=(W, H), dpi=120)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")
plt.rcParams["font.family"] = "DejaVu Sans"


BOXES = []   # (patch, title, body): checked at the end so that no text overflows its box


def box(x, y, w, h, title, lines, colors):
    fill, edge = colors
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.18",
                           facecolor=fill, edgecolor=edge, linewidth=2.2)
    ax.add_patch(patch)
    t = ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="top", fontsize=17, fontweight="bold", color=INK)
    b = ax.text(x + w / 2, y + h - 0.82, "\n".join(lines), ha="center", va="top", fontsize=13.5, color=MUTED,
                linespacing=1.3)
    BOXES.append((patch, t, b))
    return (x, y, w, h)


def arrow(a, b, side_a="r", side_b="l", rad=0.0, at_b=None):
    def pt(bx, side):
        x, y, w, h = bx
        return {"r": (x + w, y + h / 2), "l": (x, y + h / 2), "b": (x + w / 2, y), "t": (x + w / 2, y + h)}[side]
    ax.add_patch(FancyArrowPatch(pt(a, side_a), at_b or pt(b, side_b), arrowstyle="-|>", mutation_scale=22,
                                 linewidth=2.2, color=MUTED, connectionstyle=f"arc3,rad={rad}", shrinkA=4, shrinkB=4))


ax.text(0.5, 8.45, "Evidence-Traced Paper Reviewer", fontsize=32, fontweight="bold", color=INK, va="center")
ax.text(0.5, 7.8, "Reproduce, don't summarize: every finding cites a page, line or row that code has checked.",
        fontsize=17, color=MUTED, va="center")

y1, h1, ym, hm, y2, h2 = 5.0, 2.25, 3.25, 1.45, 1.0, 1.95
folder = box(0.35, y1, 2.45, h1, "Paper folder", ["PDF, README,", "data, code,", "supplements"], INPUT)
ingest = box(3.2, y1, 2.9, h1, "1  Ingest", ["each file becomes", "pages, lines and", "rows to cite"], CODE)
agent = box(6.5, y1, 3.0, h1, "2  Review agent", ["re-runs analyses:", "read_file, search,", "run_python,",
                                                   "fetch_cited_resource"], MODEL)
valid = box(9.9, y1, 2.85, h1, "3  Citations", ["each quote found at", "its address or", "removed: nothing",
                                                 "fabricated"], CODE)
cross = box(13.15, y1, 2.5, h1, "4  Numbers", ["model cross-check,", "checked by code;", "p-values", "recomputed"],
            MODEL)
critic = box(6.5, ym, 3.0, hm, "2b  Methods critic", ["never sees the review;", "quotes checked"], MODEL)
audit = box(13.15, y2, 2.5, h2, "5  Audit round", ["the model rules", "on each problem", "and fixes its review"],
            MODEL)
guards = box(9.9, y2, 2.85, h2, "6  Guards", ["fixed rules: a", "computed mismatch", "is Contradicted"], CODE)
out = box(0.35, y2, 9.15, h2, "7  Dossier per paper + collection summary",
          ["Verified / Contradicted / Cannot be assessed, each with exact citations;",
           "problems, questions for the authors, a recommendation and its confidence"], CODE)

arrow(folder, ingest)
arrow(ingest, agent)
arrow(agent, valid)
arrow(valid, cross)
arrow(cross, audit, "b", "t")
arrow(audit, guards, "l", "r")
arrow(guards, out, "l", "r")
arrow(ingest, critic, "b", "l", rad=0.3)
arrow(critic, audit, "r", "t", rad=-0.2, at_b=(13.6, y2 + h2))

for i, (colors, label) in enumerate(((MODEL, "a model answers"), (CODE, "plain code checks the answers"))):
    x = 0.5 + i * 3.4
    ax.add_patch(FancyBboxPatch((x, 0.3), 0.45, 0.32, boxstyle="round,pad=0.01,rounding_size=0.06",
                                facecolor=colors[0], edgecolor=colors[1], linewidth=1.8))
    ax.text(x + 0.62, 0.46, label, fontsize=14, color=MUTED, va="center")
ax.text(15.65, 0.46, "Claude API: 298 of 298 citations valid, 1-3 min per paper",
        fontsize=14, color=MUTED, va="center", ha="right")

fig.canvas.draw()
renderer = fig.canvas.get_renderer()
for patch, *texts in BOXES:
    frame = patch.get_window_extent(renderer)
    for t in texts:
        e = t.get_window_extent(renderer)
        assert frame.x0 + 8 <= e.x0 and e.x1 <= frame.x1 - 8 and frame.y0 + 6 <= e.y0, \
            f"text overflows its box: {t.get_text()!r}"
fig.savefig(OUT, dpi=120, facecolor="white")
print(f"wrote {OUT}")
