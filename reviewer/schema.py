"""JSON schemas for the review dossier and the collection summary (used as structured outputs)."""
from __future__ import annotations

VERDICTS = ["Verified", "Contradicted", "Cannot be assessed"]
DECISIONS = ["Accept", "Minor revision", "Major revision", "Reject"]
CONFIDENCE = ["high", "medium", "low"]


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


CITATION = _obj({
    "source": {"type": "string", "description": "File path relative to the paper folder, e.g. 'paper.pdf', "
                                                "'supplements/correction.pdf', 'data/table_1.csv', 'analysis/step_03.out.txt'."},
    "page": {"type": "integer", "description": "1-based PDF page index for PDFs, else 0."},
    "line": {"type": "integer", "description": "1-based line number for text/code/analysis output, else 0."},
    "sheet": {"type": "string", "description": "Sheet or R object name for spreadsheets/R data, else ''."},
    "row": {"type": "integer", "description": "1-based row for spreadsheets/R data, else 0."},
    "location": {"type": "string", "description": "Human-readable place, e.g. 'Results, paragraph 2', 'Table 2', 'Figure 3 legend'."},
    "quote": {"type": "string", "description": "Verbatim text copied from that exact place (5-40 words, or the exact cells/printed line)."},
})

FINDING = _obj({
    "text": {"type": "string"},
    "citations": {"type": "array", "items": CITATION},
})

CLAIM = _obj({
    "id": {"type": "string", "description": "C1, C2, ..."},
    "claim": {"type": "string", "description": "The paper's claim, stated precisely with its key numbers."},
    "claim_source": {"type": "array", "items": CITATION, "description": "Where the paper makes the claim."},
    "verdict": {"type": "string", "enum": VERDICTS},
    "confidence": {"type": "string", "enum": CONFIDENCE},
    "check_performed": {"type": "string", "description": "What was re-done or cross-checked, and the result versus the reported value."},
    "rationale": {"type": "string", "description": "Why this verdict; what evidence is missing if it cannot be assessed."},
    "evidence": {"type": "array", "items": CITATION, "description": "Citations supporting the verdict (paper, data, code, analysis output)."},
})

DOSSIER_SCHEMA = _obj({
    "title": {"type": "string"},
    "summary": {"type": "string", "description": "What the paper claims, 150 words or fewer."},
    "datasets": {"type": "array", "items": FINDING,
                 "description": "Cohorts/datasets/samples the study uses (name, size), with citations."},
    "claims": {"type": "array", "items": CLAIM},
    "data_code_check": _obj({
        "verified": {"type": "array", "items": FINDING},
        "failed": {"type": "array", "items": FINDING},
        "not_run": {"type": "array", "items": FINDING},
    }),
    "reporting_gaps": _obj({
        "problems": {"type": "array", "items": FINDING,
                     "description": "Documented problems: errors, inconsistencies, flawed methods or statistics."},
        "missing_information": {"type": "array", "items": FINDING,
                                "description": "Information that is absent (unreported parameters, unavailable data/code)."},
    }),
    "questions_for_authors": {"type": "array", "items": FINDING},
    "recommendation": _obj({
        "decision": {"type": "string", "enum": DECISIONS},
        "confidence": {"type": "string", "enum": CONFIDENCE},
        "justification": {"type": "string"},
    }),
    "critique_rulings": {"type": "array", "items": _obj({
        "item": {"type": "integer", "description": "Number of the problem in the methods critique."},
        "applies": {"type": "boolean"},
        "reason": {"type": "string", "description": "One sentence: why it applies, or why it does not."},
    }), "description": "Only when an independent methods critique is shown to you: your ruling on each of its "
                       "problems, by number. Otherwise an empty list."},
})

COLLECTION_CITATION = _obj({
    "paper_id": {"type": "string"},
    "source": {"type": "string"},
    "page": {"type": "integer"},
    "line": {"type": "integer"},
    "sheet": {"type": "string"},
    "row": {"type": "integer"},
    "location": {"type": "string"},
    "quote": {"type": "string"},
})

COLLECTION_FINDING = _obj({
    "text": {"type": "string"},
    "paper_ids": {"type": "array", "items": {"type": "string"}},
    "citations": {"type": "array", "items": COLLECTION_CITATION},
})

COLLECTION_SCHEMA = _obj({
    "overview": {"type": "string", "description": "3-6 sentences on the collection as a whole."},
    "conflicting_findings": {"type": "array", "items": COLLECTION_FINDING},
    "shared_data": {"type": "array", "items": COLLECTION_FINDING},
    "further_evidence_needed": {"type": "array", "items": COLLECTION_FINDING},
})


def compact(schema: dict) -> dict:
    """The same schema with every object sub-schema that appears more than once moved into $defs and
    referenced, so a constrained-decoding grammar compiles it once instead of once per use.

    The Claude API refuses a structured-output schema whose compiled grammar is too large; the dossier
    schema inlines its citation object nine times and is refused in full (13 KB), but compiles at 4.5 KB
    with the repeats factored out. Gemini receives the schema unchanged.
    """
    import copy
    import json

    def key(s: dict) -> str:
        return json.dumps(s, sort_keys=True)

    counts: dict[str, int] = {}

    def count(s) -> None:
        if isinstance(s, dict):
            if s.get("type") == "object":
                counts[key(s)] = counts.get(key(s), 0) + 1
            for v in s.values():
                count(v)
        elif isinstance(s, list):
            for v in s:
                count(v)

    count(schema)
    names: dict[str, str] = {}
    defs: dict[str, dict] = {}

    def rewrite(s, root: bool = False):
        if isinstance(s, dict):
            k = key(s)
            if not root and s.get("type") == "object" and counts.get(k, 0) > 1:
                if k not in names:
                    names[k] = f"object_{len(names) + 1}"
                    defs[names[k]] = rewrite(copy.deepcopy(s), root=True)
                return {"$ref": f"#/$defs/{names[k]}"}
            return {kk: rewrite(v) for kk, v in s.items()}
        if isinstance(s, list):
            return [rewrite(v) for v in s]
        return s

    out = rewrite(copy.deepcopy(schema), root=True)
    if defs:
        out["$defs"] = defs
    return out
