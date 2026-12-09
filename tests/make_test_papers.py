"""Build a synthetic test collection that exercises the cases a hidden collection may contain.

    python tests/make_test_papers.py test_papers

Every paper is invented for testing (no real data, nothing downloaded). Papers T01, T02 and T08 have a
known ground truth (planted errors / a clean, reproducible study), so the review's judgment can be
checked; the others stress file handling. The collection root also contains things that are not papers.

T01_planted_errors   RCT with four planted problems: a mean difference and P value the individual data do
                     not reproduce, 30/60 reported as 40%, n = 60 vs 58 for the same arm, and a published
                     correction that changes a hazard ratio.
T02_clean_study      Every reported number is computed from the supplied data (a false-alarm check).
T03_no_data          Paper and README only; cites a code repository and a DOI that do not exist.
T04_scanned_pdf      The paper is an image-only (scanned) PDF without a text layer.
T05_odd_formats      Main PDF not named paper.pdf, an appendix PDF that sorts first, no README; xlsx with two
                     sheets, tsv, json, R script, notebook, docx, zip, png, a latin-1 CSV whose name has
                     spaces and accents, nested folders, and macOS/Windows junk files.
T06_broken_files     Corrupt PDF, corrupt xlsx, empty CSV, password-protected PDF, 0-byte file.
T07_large            130-page paper, a 1.5-million-row CSV and 1,500 small files.
T08_estudio_español  Spanish paper with decimal commas and one planted error (mean age 58,4 vs 49,8).
T09_psych_no_data    Psychology experiment, paper only (no data). Planted: two test statistics whose p-values do
                     not match (F(1, 38) = 2.95 reported as p = .03, recomputed .094; r(38) = .45 reported as
                     p = .30, recomputed .004), and design flaws a methods review must catch: participants chose
                     their own group, an unblinded experimenter scored the essays, and only one of twelve
                     outcomes is reported as the main result. Two other reported tests are consistent.
Root                 a loose PDF, README and CSV at the collection root, __MACOSX/, a hidden folder and
                     an empty folder.
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pymupdf
from scipy import stats

A4 = pymupdf.paper_rect("a4")


# ----------------------------------------------------------------------------------- helpers
def write_pdf(path: Path, pages: list[str], fontsize: float = 10) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page(width=A4.width, height=A4.height)
        page.insert_textbox(pymupdf.Rect(50, 50, A4.width - 50, A4.height - 50), text, fontsize=fontsize,
                            fontname="helv")
    doc.save(path)
    doc.close()


def write_scanned_pdf(path: Path, pages: list[str]) -> None:
    """Render text pages to images and keep only the images: a PDF without a text layer."""
    src = pymupdf.open()
    for text in pages:
        p = src.new_page(width=A4.width, height=A4.height)
        p.insert_textbox(pymupdf.Rect(50, 50, A4.width - 50, A4.height - 50), text, fontsize=11, fontname="helv")
    out = pymupdf.open()
    for p in src:
        pix = p.get_pixmap(dpi=110)
        q = out.new_page(width=A4.width, height=A4.height)
        q.insert_image(q.rect, pixmap=pix)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path)


def write_docx(path: Path, paragraphs: list[str]) -> None:
    """A minimal valid .docx built by hand (no python-docx needed)."""
    from xml.sax.saxutils import escape
    body = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(p)}</w:t></w:r></w:p>" for p in paragraphs)
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>',
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def readme(title: str, files: dict[str, str], note: str = "") -> str:
    # No "this is synthetic" note here: the reviewer reads this README, and a real one would not say that.
    lines = [f"# {title}", ""]
    if note:
        lines += [note, ""]
    lines += ["## Files", ""] + [f"- `{k}`: {v}" for k, v in files.items()]
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------------------- T01
def t01(root: Path) -> None:
    d = root / "T01_planted_errors"
    rng = np.random.default_rng(1)
    n = 60
    base = rng.normal(152, 11, 2 * n).round(0)
    change = np.concatenate([rng.normal(-7.0, 12, n), rng.normal(-4.0, 12, n)])   # true difference about 3 mmHg
    arm = ["drug"] * n + ["placebo"] * n
    resp = np.concatenate([np.r_[np.ones(45), np.zeros(15)], np.r_[np.ones(30), np.zeros(30)]]).astype(int)
    df = pd.DataFrame({"participant_id": [f"P{i:03d}" for i in range(1, 2 * n + 1)], "arm": arm,
                       "sbp_baseline": base, "sbp_week12": (base + change).round(0), "responder": resp})
    (d / "data").mkdir(parents=True, exist_ok=True)
    df.to_csv(d / "data" / "trial_participants.csv", index=False)
    pages = [
        "Lowering Blood Pressure with Drug X: A Randomized, Placebo-Controlled Trial\n\n"
        "A. Author, B. Author\n\n"
        "Abstract\n"
        "Background: Drug X is a new antihypertensive agent. Methods: We randomly assigned 120 adults with "
        "stage 1 hypertension to drug X or placebo (60 per arm) for 12 weeks. The primary outcome was the change "
        "in systolic blood pressure (SBP). Results: Mean SBP fell by 12.4 mmHg with drug X and by 4.1 mmHg with "
        "placebo (difference 8.3 mmHg; 95% CI 5.1 to 11.5; P<0.001). A response (SBP reduction of at least "
        "5 mmHg) occurred in 45 of 60 participants (75%) with drug X and in 30 of 60 participants (40%) with "
        "placebo. Adverse events were more frequent with drug X (hazard ratio 1.54; 95% CI 1.02 to 2.31). "
        "Conclusions: Drug X substantially lowers systolic blood pressure.\n\n"
        "Methods\n"
        "Participants were randomized 1:1. The primary analysis compared the change in SBP between arms with a "
        "two-sample t-test. Individual participant data are provided in data/trial_participants.csv.",
        "Results\n\n"
        "Table 1. Baseline characteristics\n"
        "Characteristic            Drug X (n=60)    Placebo (n=58)\n"
        "Age, years                54.1             53.8\n"
        "Baseline SBP, mmHg        152.3            151.9\n\n"
        "Table 2. Outcomes at week 12\n"
        "Outcome                          Drug X       Placebo     Difference or ratio\n"
        "Change in SBP, mmHg              -12.4        -4.1        8.3 (5.1 to 11.5), P<0.001\n"
        "Responders, n/N (%)              45/60 (75%)  30/60 (40%)\n"
        "Adverse events, hazard ratio                               1.54 (1.02 to 2.31)\n\n"
        "Discussion\n"
        "Drug X produced a large and clinically important reduction in blood pressure.",
    ]
    write_pdf(d / "paper.pdf", pages)
    write_pdf(d / "supplements" / "correction.pdf", [
        "Correction\n\nIn the article \"Lowering Blood Pressure with Drug X\", the hazard ratio for adverse "
        "events in the Abstract and in Table 2 should read 1.45 (95% CI 1.01 to 2.08), not 1.54 "
        "(95% CI 1.02 to 2.31). The conclusions are unchanged."])
    (d / "README.md").write_text(readme(
        "Lowering Blood Pressure with Drug X: A Randomized, Placebo-Controlled Trial",
        {"paper.pdf": "the article", "supplements/correction.pdf": "published correction",
         "data/trial_participants.csv": "individual participant data (one row per participant)"}), encoding="utf-8")


# ----------------------------------------------------------------------------------- T02
def t02(root: Path) -> None:
    d = root / "T02_clean_study"
    rng = np.random.default_rng(2)
    n = 150
    group = np.r_[np.zeros(n), np.ones(n)].astype(int)
    steps = np.r_[rng.normal(6200, 1500, n), rng.normal(7400, 1500, n)].round(0)
    bmi = (31 - steps / 1000 + rng.normal(0, 2.5, 2 * n)).round(1)
    active = (steps >= 7000).astype(int)
    df = pd.DataFrame({"id": range(1, 2 * n + 1), "intervention": group, "daily_steps": steps, "bmi": bmi,
                       "meets_7000": active})
    (d / "data").mkdir(parents=True, exist_ok=True)
    df.to_csv(d / "data" / "steps.csv", index=False)
    a, b = df[df.intervention == 1].daily_steps, df[df.intervention == 0].daily_steps
    t = stats.ttest_ind(a, b, equal_var=False)
    diff = a.mean() - b.mean()
    ci = t.confidence_interval(0.95)
    r = stats.pearsonr(df.daily_steps, df.bmi)
    k1, k0 = int(df[df.intervention == 1].meets_7000.sum()), int(df[df.intervention == 0].meets_7000.sum())
    p_txt = "P<0.001" if t.pvalue < 0.001 else f"P={t.pvalue:.3f}"
    pages = [
        "A Workplace Walking Programme and Daily Step Counts\n\n"
        "Abstract\n"
        f"We randomized {2 * n} office workers to a walking programme or usual practice ({n} per arm). "
        f"Mean daily steps were {a.mean():.0f} in the programme arm and {b.mean():.0f} in the control arm "
        f"(difference {diff:.0f} steps; 95% CI {ci.low:.0f} to {ci.high:.0f}; {p_txt}, Welch t-test). "
        f"{k1} of {n} participants ({100 * k1 / n:.1f}%) in the programme arm and {k0} of {n} "
        f"({100 * k0 / n:.1f}%) in the control arm reached 7000 steps per day. Across all participants, daily "
        f"steps were inversely correlated with body-mass index (Pearson r = {r.statistic:.2f}).\n\n"
        "Methods\nThe data for every participant are in data/steps.csv. Differences in means were tested "
        "with Welch's t-test; the correlation is Pearson's r over all participants.",
        "Results\n\nTable 1. Outcomes\n"
        "Outcome                      Programme        Control\n"
        f"Daily steps, mean            {a.mean():.0f}             {b.mean():.0f}\n"
        f"Reached 7000 steps, n (%)    {k1} ({100 * k1 / n:.1f}%)      {k0} ({100 * k0 / n:.1f}%)\n\n"
        f"Correlation between daily steps and BMI: r = {r.statistic:.2f}.\n\n"
        "Limitations\nThe study was short and step counts were self-reported."]
    write_pdf(d / "paper.pdf", pages)
    (d / "README.md").write_text(readme("A Workplace Walking Programme and Daily Step Counts",
                                        {"paper.pdf": "the article", "data/steps.csv": "one row per participant"}),
                                 encoding="utf-8")


# ----------------------------------------------------------------------------------- T03 / T04
def t03(root: Path) -> None:
    d = root / "T03_no_data"
    write_pdf(d / "paper.pdf", [
        "Microglial Activation in a Mouse Model of Ageing\n\nAbstract\n"
        "Using immunostaining of brain sections, we observed that microglia in aged mice (n=6) appeared more "
        "activated than in young mice (n=6) (Figure 1). Quantification showed a 2.3-fold increase in Iba1-positive "
        "area (P=0.01). Code is available at https://github.com/example-test-org/microglia-analysis-xyz and "
        "the images at https://doi.org/10.5281/zenodo.00000000.\n\n"
        "Figure 1. Representative Iba1 staining in young and aged mice (images not shown in this test file)."])
    (d / "README.md").write_text(readme("Microglial Activation in a Mouse Model of Ageing",
                                        {"paper.pdf": "the article (no data or code supplied)"}), encoding="utf-8")


def t04(root: Path) -> None:
    d = root / "T04_scanned_pdf"
    write_scanned_pdf(d / "paper.pdf", [
        "Vitamin D and Fracture Risk: A Cohort Study\n\nAbstract\nIn 2,140 women followed for 8 years, low "
        "vitamin D levels were associated with a higher risk of hip fracture (hazard ratio 1.8; 95% CI 1.2 to 2.7)."])
    (d / "README.md").write_text(readme("Vitamin D and Fracture Risk: A Cohort Study",
                                        {"paper.pdf": "scanned article (image only, no text layer)"}),
                                 encoding="utf-8")


# ----------------------------------------------------------------------------------- T05
def t05(root: Path) -> None:
    d = root / "T05_odd_formats"
    write_pdf(d / "Smith2021_article.pdf", [
        "Soil Microbiome Diversity Across an Altitude Gradient\n\nAbstract\nWe sampled soil at 12 sites from "
        "800 to 3200 m. Shannon diversity declined with altitude (slope -0.41 per 1000 m). Site data are in "
        "data/sites.xlsx; sequencing counts in data/otu_counts.tsv; the analysis script is code/analysis.R.",
        "Results\nTable 1 lists the 12 sites. Mean Shannon diversity was 5.62 below 2000 m and 4.98 above."])
    write_pdf(d / "Appendix_S1.pdf", ["Appendix S1\n\nSupplementary methods: DNA extraction and sequencing."])
    data = d / "data"
    data.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(5)
    alt = np.linspace(800, 3200, 12).round(0)
    sites = pd.DataFrame({"site": [f"S{i:02d}" for i in range(1, 13)], "altitude_m": alt,
                          "shannon": (6.0 - 0.41 * alt / 1000 + rng.normal(0, 0.05, 12)).round(2)})
    with pd.ExcelWriter(data / "sites.xlsx") as xw:
        sites.to_excel(xw, sheet_name="Sites", index=False)
        pd.DataFrame({"variable": ["altitude_m", "shannon"], "unit": ["m", "index"]}).to_excel(
            xw, sheet_name="Codebook", index=False)
    pd.DataFrame(rng.integers(0, 50, (12, 6)), columns=[f"OTU{i}" for i in range(1, 7)],
                 index=sites.site).to_csv(data / "otu_counts.tsv", sep="\t")
    (data / "results.json").write_text(json.dumps({"slope_per_1000m": -0.41, "n_sites": 12}, indent=2))
    (d / "code").mkdir(exist_ok=True)
    (d / "code" / "analysis.R").write_text(
        'sites <- readxl::read_excel("data/sites.xlsx", sheet = "Sites")\n'
        "fit <- lm(shannon ~ I(altitude_m / 1000), data = sites)\nprint(coef(fit))\n", encoding="utf-8")
    nb = {"cells": [{"cell_type": "markdown", "source": ["# Diversity analysis\n"], "metadata": {}},
                    {"cell_type": "code", "source": ["import pandas as pd\n", "df = pd.read_excel('data/sites.xlsx')\n"],
                     "metadata": {}, "outputs": [], "execution_count": None}],
          "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    (d / "code" / "notebook.ipynb").write_text(json.dumps(nb), encoding="utf-8")
    write_docx(d / "supplements" / "Supplementary_Methods.docx",
               ["Supplementary Methods", "Soil cores were collected at 10 cm depth and stored at -80 C.",
                "Shannon diversity was computed from rarefied OTU counts."])
    buf = io.StringIO()
    sites.to_csv(buf, index=False)
    with zipfile.ZipFile(data / "raw_data.zip", "w") as z:
        z.writestr("raw/sites_raw.csv", buf.getvalue())
        z.writestr("raw/notes.txt", "Raw export from the field tablet.\n")
    from PIL import Image
    Image.new("RGB", (64, 48), (30, 120, 60)).save(d / "figure1.png")
    (data / "datos año 2020 (versión final).csv").write_bytes(
        "sitio;altitud;observación\nS01;800;sin incidencias\nS02;1018;lluvia ligera\n".encode("latin-1"))
    nested = data / "raw" / "2020" / "batch_1"
    nested.mkdir(parents=True, exist_ok=True)
    sites.head(3).to_csv(nested / "batch_1_sites.csv", index=False)
    (d / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    (d / "Thumbs.db").write_bytes(b"\xd0\xcf\x11\xe0")
    (data / "~$sites.xlsx").write_bytes(b"\x00lock")
    (d / "__MACOSX").mkdir(exist_ok=True)
    (d / "__MACOSX" / "._Smith2021_article.pdf").write_bytes(b"\x00\x05\x16\x07junk")


# ----------------------------------------------------------------------------------- T06 / T07
def t06(root: Path) -> None:
    d = root / "T06_broken_files"
    write_pdf(d / "paper.pdf", ["Broken Supplement Study\n\nAbstract\nThe main finding is that 62% of 50 "
                                "samples (31/50) were positive. Data are in data/samples.csv."])
    (d / "supplements").mkdir(parents=True, exist_ok=True)
    (d / "supplements" / "supplement_corrupt.pdf").write_bytes(b"%PDF-1.4\n%garbage\x00\x01\x02 not a real pdf")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Locked supplementary table", fontname="helv")
    doc.save(d / "supplements" / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret",
             owner_pw="owner")
    (d / "data").mkdir(exist_ok=True)
    pd.DataFrame({"sample": range(1, 51), "positive": [1] * 31 + [0] * 19}).to_csv(d / "data" / "samples.csv", index=False)
    (d / "data" / "empty.csv").write_bytes(b"")
    (d / "data" / "corrupt.xlsx").write_bytes(b"PK\x03\x04 this is not a workbook")
    (d / "data" / "zero_bytes.dat").write_bytes(b"")
    (d / "README.md").write_text(readme("Broken Supplement Study",
                                        {"paper.pdf": "the article", "supplements/": "a corrupt and a locked PDF",
                                         "data/": "one valid CSV and several broken files"}), encoding="utf-8")


def t07(root: Path) -> None:
    d = root / "T07_large"
    filler = ("This paragraph is filler text that pads the supplementary material of a long report so that "
              "the document exceeds one hundred pages. ") * 12
    pages = ["Long Report on Regional Air Quality\n\nAbstract\nAcross 40 monitoring stations, mean PM2.5 fell "
             "from 18.2 to 14.7 ug/m3 between 2015 and 2020. Hourly data are in data/hourly.csv."]
    pages += [f"Section {i}\n\n{filler}" for i in range(2, 131)]
    write_pdf(d / "paper.pdf", pages, fontsize=9)
    (d / "data").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    m = 1_500_000
    pd.DataFrame({"station": rng.integers(1, 41, m), "year": rng.integers(2015, 2021, m),
                  "pm25": rng.gamma(4, 4, m).round(1)}).to_csv(d / "data" / "hourly.csv", index=False)
    many = d / "data" / "stations"
    many.mkdir(exist_ok=True)
    for i in range(1500):
        (many / f"station_{i:04d}.csv").write_text("year,pm25\n2015,18.1\n2020,14.6\n")
    (d / "README.md").write_text(readme("Long Report on Regional Air Quality",
                                        {"paper.pdf": "130-page report", "data/hourly.csv": "1.5 million hourly rows",
                                         "data/stations/": "1,500 per-station files"}), encoding="utf-8")


# ----------------------------------------------------------------------------------- T08
def t08(root: Path) -> None:
    d = root / "T08_estudio_español"
    rng = np.random.default_rng(8)
    n = 200
    edad = rng.normal(49.8, 9, n).round(0)
    diab = np.r_[np.ones(37), np.zeros(n - 37)].astype(int)
    rng.shuffle(diab)
    (d / "datos").mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"id": range(1, n + 1), "edad": edad, "diabetes": diab}).to_csv(d / "datos" / "pacientes.csv", index=False)
    real = edad.mean()
    write_pdf(d / "articulo.pdf", [
        "Prevalencia de diabetes tipo 2 en una consulta de atención primaria\n\nResumen\n"
        f"Se incluyeron {n} pacientes consecutivos. La edad media fue de 58,4 años. La prevalencia de diabetes "
        f"tipo 2 fue del 18,5% (37/{n}). Concluimos que la diabetes es frecuente en esta población.\n\n"
        "Métodos\nLos datos individuales están en datos/pacientes.csv (una fila por paciente).",
        f"Resultados\n\nTabla 1. Características de los pacientes\nEdad media, años: 58,4\n"
        f"Diabetes tipo 2, n (%): 37 (18,5%)\n"])
    (d / "README.md").write_text(readme(
        "Prevalencia de diabetes tipo 2 en una consulta de atención primaria",
        {"articulo.pdf": "el artículo (en español)", "datos/pacientes.csv": "una fila por paciente"}),
        encoding="utf-8")
    print(f"  T08 ground truth: mean age in the data is {real:.1f} (the paper reports 58,4)")


# ----------------------------------------------------------------------------------- T09
def t09(root: Path) -> None:
    d = root / "T09_psych_no_data"
    write_pdf(d / "paper.pdf", [
        "A Ten-Minute Breathing Exercise Improves Exam Performance in Undergraduates\n\n"
        "Abstract\n"
        "We tested whether a ten-minute breathing exercise before an exam improves performance. Forty "
        "undergraduates took part (20 per group). Students who did the exercise scored higher on the exam than "
        "controls, F(1, 38) = 2.95, p = .03, and their anxiety was lower, t(38) = 2.71, p = .010. We conclude "
        "that a brief breathing exercise causes better exam performance and should be offered before every "
        "exam.\n\n"
        "Methods\n"
        "Participants. Forty first-year psychology students volunteered. At sign-up, each student chose whether "
        "to join the breathing group or the control group (reading a neutral text for ten minutes).\n"
        "Measures. We recorded twelve outcomes: exam score, essay quality, state anxiety, trait anxiety, heart "
        "rate, two attention tasks, sleep the night before, caffeine intake, mood, self-rated effort and "
        "self-rated confidence. Essay quality was scored by the experimenter who ran the sessions and knew each "
        "student's group.\n"
        "Analysis. Groups were compared with one-way ANOVA or t-tests; associations with Pearson correlations. "
        "No correction for multiple comparisons was applied.",
        "Results\n"
        "The breathing group scored higher on the exam (M = 71.2, SD = 9.8) than the control group (M = 66.1, "
        "SD = 9.0), F(1, 38) = 2.95, p = .03. State anxiety was lower in the breathing group, t(38) = 2.71, "
        "p = .010. More students in the breathing group described the exam as easy (13 of 20 vs 7 of 20), "
        "chi2(1, N = 40) = 3.20, p = .07. Across all students, minutes of sleep the night before were correlated "
        "with exam score, r(38) = .45, p = .30, so sleep did not explain the group difference.\n\n"
        "Discussion\n"
        "A ten-minute breathing exercise improved exam performance. Because the effect was found in a "
        "controlled experiment, it is causal. Universities should offer the exercise before every exam."])
    (d / "README.md").write_text(readme(
        "A Ten-Minute Breathing Exercise Improves Exam Performance in Undergraduates",
        {"paper.pdf": "the article (the individual data are not shared)"}), encoding="utf-8")


# ----------------------------------------------------------------------------------- root
def root_extras(root: Path) -> None:
    (root / "README.md").write_text("# Synthetic test collection\n\nOne folder per paper.\n", encoding="utf-8")
    (root / "sources.csv").write_text("paper_id,source\nT01_planted_errors,synthetic\n", encoding="utf-8")
    write_pdf(root / "collection_instructions.pdf", ["Instructions for the test collection (not a paper)."])
    (root / "__MACOSX" / "T01_planted_errors").mkdir(parents=True, exist_ok=True)
    (root / "__MACOSX" / "T01_planted_errors" / "._paper.pdf").write_bytes(b"\x00\x05\x16\x07junk")
    (root / ".hidden_cache").mkdir(exist_ok=True)
    write_pdf(root / ".hidden_cache" / "cached.pdf", ["cache"])
    (root / "T10_empty_folder").mkdir(exist_ok=True)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = Path(sys.argv[1])
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for make in (t01, t02, t03, t04, t05, t06, t07, t08, t09, root_extras):
        make(root)
        print("built", make.__name__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
