#!/usr/bin/env python3
"""Unit tests of the judgment guards and the evidence-support check (no API key, no files).

    python tests/guards_test.py
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reviewer.crosscheck import _all_numbers, apply_guards, support_section, unsupported_values  # noqa: E402
from reviewer.critic import apply_critique  # noqa: E402
from reviewer.statcheck import check_text  # noqa: E402


def cit(source: str, quote: str) -> dict:
    return {"source": source, "page": 0, "line": 1, "sheet": "", "row": 0, "location": "", "quote": quote}


def claim(cid: str, text: str, verdict: str = "Verified", confidence: str = "high", evidence=None) -> dict:
    return {"id": cid, "claim": text, "claim_source": [cit("paper.pdf", text)], "verdict": verdict,
            "confidence": confidence, "check_performed": "", "rationale": "Checked.", "evidence": evidence or []}


def dossier(claims, decision="Accept", confidence="high", problems=()) -> dict:
    return {"claims": claims, "reporting_gaps": {"problems": list(problems), "missing_information": []},
            "questions_for_authors": [], "recommendation": {"decision": decision, "confidence": confidence,
                                                            "justification": "Sound."}}


def guarded(d: dict) -> tuple[dict, list[str]]:
    d = copy.deepcopy(d)
    report = {"issues": []}
    apply_guards(d, [], report)
    return d, [f"{i['where']}: {i['problem']}" for i in report["issues"]]


OUT = "analysis/step_01.out.txt"
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def header_line_is_not_evidence():
    d, issues = guarded(dossier([claim("C1", "Median sensitivity was 73% for stage II and 43% for stage I.",
                                       evidence=[cit(OUT, "Median sensitivity by stage across cancer types:")])]))
    assert d["claims"][0]["confidence"] == "low", d["claims"][0]
    assert "C1" in support_section(dossier([claim("C1", "73% and 43%", evidence=[cit(OUT, "Stage results:")])]))
    assert d["recommendation"]["confidence"] == "medium", d["recommendation"]


@case
def fraction_shows_percentage():
    c = claim("C1", "A median sensitivity of 70% across eight cancer types.",
              evidence=[cit(OUT, "Median sensitivity: 0.7046594982078853")])
    assert unsupported_values(c) == [], unsupported_values(c)
    d, issues = guarded(dossier([c]))
    assert d["claims"][0]["confidence"] == "high" and not issues, issues


@case
def rounding_and_csv_rows():
    assert not unsupported_values(claim("C1", "Mean age 33 years vs 53 years",
                                        evidence=[cit("paper.pdf", "IDH1 mutant patients (n=12) 33.2 67% M")]))
    assert not unsupported_values(claim("C1", "IDH1 mutations in 12% of GBMs (18 of 149)",
                                        evidence=[cit("data/t2.csv", "IDH1,12/105,11,0/22,0,0/22,0,11,<0.01")]))
    assert "12" in _all_numbers("IDH1,12/105,11") and "58.4" in _all_numbers("edad media 58,4 años")


@case
def thresholds_are_not_claimed_values():
    assert unsupported_values(claim("C1", "The difference was significant (P < 0.001).",
                                    evidence=[cit(OUT, "p = 3.2e-05")])) == []


@case
def high_needs_own_analysis():
    d, issues = guarded(dossier([claim("C1", "The C statistic was 0.581.",
                                       evidence=[cit("data/table_3.csv", "Sex,0.534,0.502,0.565,0.581")])]))
    assert d["claims"][0]["confidence"] == "medium", d["claims"][0]
    assert d["recommendation"]["confidence"] == "medium", d["recommendation"]


@case
def accept_with_documented_problem_is_minor_revision():
    d, _ = guarded(dossier([claim("C1", "n = 120", evidence=[cit(OUT, "rows: 120")])],
                           problems=[{"text": "Controls were healthy volunteers only.", "citations": []}]))
    assert d["recommendation"]["decision"] == "Minor revision", d["recommendation"]


@case
def reject_without_evidence_is_major_revision():
    d, _ = guarded(dossier([claim("C1", "2.3-fold increase", verdict="Cannot be assessed")], decision="Reject"))
    assert (d["recommendation"]["decision"], d["recommendation"]["confidence"]) == ("Major revision", "low")


@case
def clean_review_is_untouched():
    d0 = dossier([claim("C1", "Mean steps 7211 vs 6229", evidence=[cit(OUT, "programme 7210.82 control 6228.69")])])
    d, issues = guarded(d0)
    assert d == d0 and not issues, issues


def critique_item(severity: str, quote: str, problem: str) -> dict:
    return {"conclusion": "Main result", "category": "selection or spectrum bias", "severity": severity,
            "problem": problem, "citation": cit("paper.pdf", quote)}


@case
def critique_adds_only_new_major_problems():
    d = dossier([claim("C1", "n = 120", evidence=[cit(OUT, "rows: 120")])],
                problems=[{"text": "Controls were healthy blood donors, so specificity is overestimated.",
                           "citations": [cit("paper.pdf", "controls were healthy blood donors without disease")]}])
    report = {"issues": []}
    added = apply_critique(d, [
        critique_item("major", "controls were healthy blood donors without disease", "Spectrum bias in controls."),
        critique_item("major", "a different sentence", "Specificity overestimated: controls were healthy blood donors."),
        critique_item("minor", "only twelve women per group", "Small subgroups."),
        critique_item("major", "tuned and evaluated on the same 1,005 patients", "No independent validation set."),
    ], report)
    texts = [g["text"] for g in d["reporting_gaps"]["problems"]]
    assert added == 1 and any("No independent validation" in t for t in texts), texts
    d2, _ = guarded(d)
    assert d2["recommendation"]["decision"] == "Minor revision", d2["recommendation"]


@case
def critique_rulings_are_respected():
    d = dossier([claim("C1", "n = 120", evidence=[cit(OUT, "rows: 120")])])
    d["critique_rulings"] = [{"item": 1, "applies": False, "reason": "The authors validate on a second cohort."},
                             {"item": 2, "applies": True, "reason": "Only 12 women per group."}]
    crit = [critique_item("major", "tuned and evaluated on the same 1,005 patients", "No independent validation."),
            critique_item("minor", "only twelve women per group", "Subgroups too small for the sex comparison."),
            critique_item("minor", "the assay was run once", "No technical replicates.")]
    added = apply_critique(d, crit, {"issues": []})
    texts = [g["text"] for g in d["reporting_gaps"]["problems"]]
    assert added == 1 and "Subgroups too small" in texts[0], texts           # set aside, applies, not ruled (minor)
    assert crit[0]["ruling"] == {"applies": False, "reason": "The authors validate on a second cohort."}
    assert crit[2]["ruling"] is None and "critique_rulings" not in d


@case
def statcheck_recomputes_reported_p_values():
    text = ("scored higher, F(1, 38) = 2.95, p = .03, and anxiety was lower, t(38) = 2.71, p = .010. "
            "Easy: chi2(1, N = 40) = 3.20, p = .07; sleep r(38) = .45, p = .30. One-sided t(20) = 1.80, p = .043. "
            "Main effect F(1, 120) = 25.3, p < .001; Z = 2.44, P = 0.014; z = 5.33, p = 1.0 × 10−7.")
    res = {r["statistic"]: r for r in check_text(text)}
    flagged = sorted(k for k, r in res.items() if not r["consistent"] and not r["one_tailed_only"])
    assert flagged == ["F(1, 38) = 2.95, p = .03", "r(38) = .45, p = .30"], flagged
    assert all(res[k]["gross"] for k in flagged)
    assert res["t(20) = 1.80, p = .043"]["one_tailed_only"]
    assert len(res) == 8, sorted(res)


@case
def statistic_smaller_than_its_estimates_allow():
    from reviewer.crosscheck import apply_implied
    from reviewer.statcheck import check_implied
    bad = ("The frequency in the 30 patients (0.50 ± 0.06) differed from the frequency in the 91 controls "
           "(0.16 ± 0.03; Z = 2.44, P = 0.014).")
    fine = [  # SDs (a small minimum), a consistent Wald test, a rank test, three groups, unrelated quantities
        "Group A scored higher (M = 5.2 ± 1.1) than group B (M = 4.1 ± 1.3), t(58) = 3.5, p < .001.",
        "Mean BP fell from 140.2 ± 2.1 to 131.9 ± 2.0 mmHg (t(59) = 2.9, p = .005).",
        "Scores were 12.0 ± 0.5 vs 9.0 ± 0.4 (Mann-Whitney z = 2.1, p = .04).",
        "Three groups: 1.0 ± 0.1, 2.0 ± 0.1 and 3.0 ± 0.1; z = 1.2.",
        "Ages were 45 ± 10 and 47 ± 9 years; z = 0.4.",
    ]
    found = check_implied(bad)
    assert len(found) == 1 and found[0]["implied_min"] > 4 and found[0]["statistic"] == "Z = 2.44", found
    assert all(not check_implied(t) for t in fine), [check_implied(t) for t in fine]
    r = {**found[0], "consistent": False, "one_tailed_only": False, "gross": False, "implied_by_estimates": True,
         "citation": cit("paper.pdf", found[0]["quote"])}
    r.pop("quote")
    d = dossier([claim("C1", bad), claim("C2", "The cohort had 121 participants.")], decision="Accept")
    report = {"issues": []}
    assert apply_implied(d, [r], report) == 1
    assert d["claims"][0]["verdict"] == "Contradicted" and d["claims"][1]["verdict"] == "Verified"
    assert any("2.44" in g["text"] for g in d["reporting_gaps"]["problems"])
    assert any("Z = 2.44" in q["text"] for q in d["questions_for_authors"])
    explained = dossier([claim("C1", bad)])
    explained["claims"][0]["rationale"] = "The Z comes from a test that accounts for clustering within families."
    apply_implied(explained, [r], {"issues": []})
    assert explained["claims"][0]["verdict"] == "Verified" and explained["claims"][0]["confidence"] == "low"


@case
def misquoted_number_is_replaced_by_the_source_wording():
    import tempfile
    from pathlib import Path
    from reviewer.ingest import SourceIndex
    from reviewer.validate import CitationValidator
    d = Path(tempfile.mkdtemp())
    (d / "notes.txt").write_text("Header line\nThe mean difference was 6.3 mmHg (95% CI 2.1 to 10.5) in the "
                                 "treated group compared with placebo.\n", encoding="utf-8")
    v = CitationValidator(SourceIndex(d, Path(tempfile.mkdtemp())))
    base = {"source": "notes.txt", "page": 0, "line": 2, "sheet": "", "row": 0, "location": ""}
    wrong = v.check({**base, "quote": "The mean difference was 8.3 mmHg (95% CI 2.1 to 10.5) in the treated group"})
    assert wrong["status"] == "corrected" and "6.3" in wrong["citation"]["quote"], wrong
    assert "8.3" not in wrong["citation"]["quote"]
    typo = v.check({**base, "quote": "The mean diference was 6.3 mmHg (95% CI 2.1 to 10.5) in the treated group"})
    assert typo["status"] == "ok" and typo["citation"]["quote"].startswith("The mean diference"), typo
    moved = v.check({**base, "line": 1, "quote": "The mean difference was 8.3 mmHg (95% CI 2.1 to 10.5) in the "
                                                   "treated group"})
    assert moved["citation"]["line"] == 2 and "6.3" in moved["citation"]["quote"], moved


@case
def cited_records_can_be_fetched_and_nothing_else():
    """Rule 5a-ii: a record the paper cites by accession number or data DOI may be fetched from its repository;
    the same identifier on another site, an uncited record, or a third-party assessment may not."""
    import tempfile
    from reviewer.ingest import SourceIndex
    from reviewer.tools import ToolExecutor, cited_records
    d = Path(tempfile.mkdtemp())
    (d / "README.md").write_text(
        "# Paper\nData availability: expression data are in GEO under accession GSE123456; code is archived at "
        "Zenodo (doi:10.5281/zenodo.7654321). The trial was registered as NCT01234567. Genotypes are in dbGaP "
        "(phs000007). We thank the 2019 cohort (see doi:10.1056/NEJMoa0804742).\n", encoding="utf-8")
    ex = ToolExecutor(SourceIndex(d, Path(tempfile.mkdtemp())))
    text = ex._folder_text()
    assert cited_records(text) == ["gse123456", "nct01234567", "phs000007", "10.5281/zenodo.7654321"], \
        cited_records(text)
    allowed = [
        "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE123456",
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=gds&id=200123456&retmode=json",
        "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE123nnn/GSE123456/suppl/GSE123456_counts.csv.gz",
        "https://doi.org/10.5281/zenodo.7654321",
        "https://zenodo.org/api/records/7654321",
        "https://zenodo.org/records/7654321/files/analysis.R?download=1",
        "https://clinicaltrials.gov/api/v2/studies/NCT01234567",
    ]
    refused = [
        "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE999999",     # not cited
        "https://example.com/mirror/GSE123456.csv",                          # cited id, not a data repository
        "https://pubpeer.com/publications/GSE123456",                        # third-party assessment
        "https://zenodo.org/records/7654321/files/correction_notice.pdf",    # a correction (Rule 5b)
        "https://doi.org/10.1056/NEJMoa0804742",                             # an article DOI is not a dataset
        "https://zenodo.org/api/records/1111111",                            # another record
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=gds&id=2001234567&retmode=json",  # other UID
    ]
    for u in allowed:
        assert ex._url_allowed(u)[0], ("should be allowed", u, ex._url_allowed(u))
    for u in refused:
        assert not ex._url_allowed(u)[0], ("should be refused", u)
    # every URL the inventory suggests for a cited record is allowed
    from reviewer.tools import _bot_check, record_urls
    for rec in cited_records(text):
        for u in record_urls(rec):
            if u.startswith("https://"):
                assert ex._url_allowed(u)[0], ("inventory URL refused", u)
    assert record_urls("gse2034")[0].endswith("db=gds&id=200002034&retmode=json")
    assert record_urls("gse2034")[1] == "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE2nnn/GSE2034/matrix/"
    assert record_urls("gpl96")[0].endswith("id=100000096&retmode=json")
    # a bot-check page is never saved as a fetched resource
    assert _bot_check(b"<html><head><base href='https://www.google.com/recaptcha/challengepage/'>", "text/html")
    assert not _bot_check(b"<html><body>Series GSE123456: 286 samples</body></html>", "text/html; charset=utf-8")
    assert not _bot_check(b'{"captcha": "is just a word in JSON"}', "application/json")
    # a file link listed in a record fetched from a repository may be fetched; an article DOI listed there may not
    ex._derived.update({"https://ndownloader.figshare.com/files/998877", "https://doi.org/10.1000/other.paper"})
    assert ex._url_allowed("https://ndownloader.figshare.com/files/998877")[0]
    assert not ex._url_allowed("https://doi.org/10.1000/other.paper")[0]


def main() -> int:
    failed = 0
    for fn in CASES:
        try:
            fn()
            print(f"ok   {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {fn.__name__}: {exc}")
    print("OK: all guard tests passed." if not failed else f"FAILED: {failed} guard test(s).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
