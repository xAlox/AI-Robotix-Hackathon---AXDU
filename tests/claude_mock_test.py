"""Offline end-to-end test of the Claude path.

Runs `review.py --provider claude` on a collection against a local server that imitates the
Anthropic API (Files API + streaming Messages API) and checks every request the system sends:
headers, model parameters, structured-output schema, tool-use pairing, thinking blocks passed back
unchanged, uploaded file references, no prefill. The fake model calls two tools, returns a dossier
with a fabricated citation (which the system must remove), a lenient verdict its own output contradicts
and an Accept argued from fame (which the cross-check and the guards must fix), and answers the
cross-check, the audit round and the collection summary.

    python tests/claude_mock_test.py path/to/collection            (full checks, competition-style papers)
    python tests/claude_mock_test.py path/to/collection --smoke    (any collection: must finish, no crash)
    python tests/claude_mock_test.py path/to/collection --break-loop
        (the fake model never returns a usable dossier in the review conversation: every paper must still get
         a dossier through the rescue path, because a paper without a review scores zero)
    python tests/claude_mock_test.py path/to/collection --no-grammar
        (the fake API refuses every structured-output schema, as the real one refuses a grammar it finds too
         large: the system must ask for the JSON in the prompt instead and still review every paper)
    python tests/claude_mock_test.py path/to/collection --rate-limit
        (the fake API answers 429 "rate limited" with a retry-after header to five Messages requests out of six,
         more in a row than the SDK's own retries absorb, as a key with low rate limits would: every paper must
         still be reviewed)

The fake API also refuses, like the real one, a schema too large to compile: the full dossier schema with
its citation object inlined nine times (13 KB) was refused by the real API on 9 December 2026.

No API key, no network, nothing billed. Exit code 0 means the Claude path works end to end.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
# JSON Schema keywords that structured outputs do not accept.
UNSUPPORTED = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
               "minLength", "maxLength", "minItems", "maxItems", "uniqueItems"}
# The real API refused the 13,143-character dossier schema and compiled the 4,572-character factored one.
GRAMMAR_LIMIT = 8000
GRAMMAR_ERROR = ("The compiled grammar is too large, which would cause performance issues. "
                 "Simplify your tool schemas or reduce the number of strict tools.")
SCHEMA_MARKER = "matching this JSON schema:\n"
Z_LINE = f"z = {round((0.50 - 0.16) / ((0.06 ** 2 + 0.03 ** 2) ** 0.5), 3)}"   # what Z_CODE prints
Z_CODE = "print('z =', round((0.50 - 0.16) / ((0.06 ** 2 + 0.03 ** 2) ** 0.5), 3))"
FAKE_QUOTE = "this sentence was invented by the fake model and appears in no file of the paper folder"
REPORTED_Z = "2.44"
FAME_SENTENCE = "This landmark paper changed the field."


class State:
    def __init__(self, collection: Path, break_loop: bool = False, no_grammar: bool = False,
                 rate_limit: bool = False):
        self.collection = collection
        self.break_loop = break_loop
        self.no_grammar = no_grammar
        self.rate_limit = rate_limit
        self.message_calls = 0
        self.lock = threading.Lock()
        self.problems: list[str] = []
        self.requests: list[str] = []
        self.uploaded: set[str] = set()
        self.deleted: set[str] = set()
        self.signatures: set[str] = set()

    def title(self, paper_id: str) -> str:
        readme = self.collection / paper_id / "README.md"
        if not readme.is_file():   # papers without a README (smoke mode): the citation will be removed
            return paper_id
        first = (readme.read_text(encoding="utf-8").splitlines() or [paper_id])[0]
        return first.lstrip("# ").strip()


# ----------------------------------------------------------------------------------- request checks
def schema_problems(schema, path="schema") -> list[str]:
    out = []
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            if schema.get("additionalProperties") is not False:
                out.append(f"{path}: object without additionalProperties: false")
        for k in UNSUPPORTED & set(schema):
            out.append(f"{path}: unsupported keyword {k}")
        for k, v in schema.items():
            out += schema_problems(v, f"{path}.{k}")
    elif isinstance(schema, list):
        for i, v in enumerate(schema):
            out += schema_problems(v, f"{path}[{i}]")
    return out


def message_problems(body: dict, headers, st: State) -> list[str]:
    p = []
    auth = headers.get("x-api-key") or (headers.get("authorization") or "").removeprefix("Bearer ")
    if auth != "test-key":
        p.append(f"missing or wrong credentials (headers sent: {sorted(k.lower() for k in headers.keys())})")
    if not headers.get("anthropic-version"):
        p.append("missing anthropic-version header")
    if body.get("model") != MODEL:
        p.append(f"unexpected model {body.get('model')!r}")
    if body.get("stream") is not True:
        p.append("request is not streamed (large max_tokens needs streaming)")
    if not isinstance(body.get("max_tokens"), int) or not 0 < body["max_tokens"] <= 128000:
        p.append(f"bad max_tokens {body.get('max_tokens')!r}")
    th = body.get("thinking")
    if th is not None and th.get("type") != "adaptive":
        p.append(f"thinking {th} is rejected by {MODEL}")
    for k in ("temperature", "top_p", "top_k", "budget_tokens"):
        if k in body:
            p.append(f"{k} is rejected by {MODEL}")
    tc = (body.get("tool_choice") or {}).get("type")
    if tc in ("any", "tool"):
        p.append(f"forced tool_choice {tc!r} is rejected by {MODEL}")
    oc = body.get("output_config") or {}
    if oc.get("effort") not in EFFORTS:
        p.append(f"bad effort {oc.get('effort')!r}")
    fmt = oc.get("format") or {}
    if not fmt and st.no_grammar:
        if SCHEMA_MARKER not in system_text(body):
            p.append("no structured output and no JSON schema in the system prompt")
    elif fmt.get("type") != "json_schema" or not isinstance(fmt.get("schema"), dict):
        p.append("output_config.format is not a json_schema format")
    else:
        p += schema_problems(fmt["schema"])
        if len(json.dumps(fmt["schema"])) > GRAMMAR_LIMIT:
            p.append(f"{GRAMMAR_ERROR} (schema of {len(json.dumps(fmt['schema']))} characters)")
    if "fallbacks" not in body:
        p.append("no server-side refusal fallbacks requested")
    else:
        if body["fallbacks"] != "default" and not isinstance(body["fallbacks"], list):
            p.append(f"bad fallbacks {body['fallbacks']!r}")
        if FALLBACK_BETA not in (headers.get("anthropic-beta") or ""):
            p.append("fallbacks sent without the server-side-fallback beta header")
    for t in body.get("tools") or []:
        if not t.get("name") or not t.get("description") or (t.get("input_schema") or {}).get("type") != "object":
            p.append(f"malformed tool definition {t.get('name')!r}")

    msgs = body.get("messages") or []
    if not msgs or msgs[0].get("role") != "user":
        p.append("first message is not from the user")
    if msgs and msgs[-1].get("role") == "assistant":
        p.append("last message is an assistant prefill (rejected)")
    for i, m in enumerate(msgs):
        content = m.get("content")
        blocks = content if isinstance(content, list) else []
        for b in blocks:
            if b.get("type") == "document":
                src = b.get("source") or {}
                if src.get("type") == "file" and src.get("file_id") not in st.uploaded:
                    p.append(f"document references unknown file {src.get('file_id')!r}")
            if b.get("type") == "thinking" and b.get("signature") not in st.signatures:
                p.append(f"message {i}: thinking block altered or invented (signature {b.get('signature')!r})")
        if m.get("role") == "assistant":
            ids = [b.get("id") for b in blocks if b.get("type") == "tool_use"]
            if ids:
                nxt = msgs[i + 1] if i + 1 < len(msgs) else None
                nblocks = nxt.get("content") if nxt and isinstance(nxt.get("content"), list) else []
                got = [b.get("tool_use_id") for b in nblocks if b.get("type") == "tool_result"]
                if sorted(got) != sorted(ids):
                    p.append(f"message {i}: tool_use ids {ids} answered by tool_result ids {got}")
                for b in nblocks:
                    if b.get("type") == "tool_result" and not isinstance(b.get("content"), (str, list)):
                        p.append(f"message {i + 1}: tool_result content is not text")
    return p


# ----------------------------------------------------------------------------------- fake answers
def cit(source, line, location, quote, paper_id=None):
    c = {"source": source, "page": 0, "line": line, "sheet": "", "row": 0, "location": location, "quote": quote}
    return ({"paper_id": paper_id} | c) if paper_id else c


def fake_dossier(title: str, with_fake_in_claim: bool) -> dict:
    claim_src = [cit("README.md", 1, "README title", title)]
    evidence = [cit("analysis/step_01.out.txt", 1, "re-analysis output", Z_LINE)]
    if with_fake_in_claim:
        evidence.append(cit("README.md", 3, "invented", FAKE_QUOTE))
    finding = lambda text, cits=None: {"text": text, "citations": cits or []}  # noqa: E731
    return {
        "title": title,
        "summary": "Simulated review produced by the offline test server.",
        "datasets": [finding("Study population as described in the README.", claim_src)],
        "claims": [{
            "id": "C1", "claim": title, "claim_source": claim_src, "verdict": "Verified", "confidence": "high",
            "check_performed": "Recomputed a z statistic in analysis/step_01.py.",
            "rationale": "The re-analysis output matches.", "evidence": evidence}, {
            # A lenient verdict the cross-check must overturn: the output prints z = 5.068, the claim says 2.44.
            "id": "C2", "claim": f"The difference is significant (z = {REPORTED_Z}).", "claim_source": claim_src,
            "verdict": "Verified", "confidence": "high", "check_performed": "Looked at the reported statistic.",
            "rationale": "Consistent.", "evidence": evidence[:1]}],
        "data_code_check": {"verified": [finding("z statistic recomputed.", evidence[:1])], "failed": [], "not_run": []},
        "reporting_gaps": {"problems": [], "missing_information": [finding("Simulated gap.")]},
        "questions_for_authors": [finding("A question that cites an invented quote.",
                                          [cit("README.md", 1, "invented", FAKE_QUOTE)])],
        "recommendation": {"decision": "Accept", "confidence": "high",
                           "justification": f"{FAME_SENTENCE} The checks above support the claims."},
    }


def fake_crosscheck() -> dict:
    """One real disagreement (C2) and one invented one (C1: the reported value occurs nowhere) to be rejected."""
    base = {"output_source": "analysis/step_01.out.txt", "output_line": 1, "output_quote": Z_LINE,
            "same_quantity": True, "quantity": "z statistic", "computed_value": Z_LINE.split("= ")[1]}
    return {"discrepancies": [
        {**base, "claim_id": "C2", "reported_value": f"z = {REPORTED_Z}", "explanation": "Output disagrees."},
        {**base, "claim_id": "C1", "reported_value": "z = 917.25", "explanation": "Invented reported value."}]}


CRITIC_FAKE_QUOTE = "Participants were followed on the dark side of the moon for eleven centuries."
CRITIC_SET_ASIDE = "Simulated minor problem that the reviewer rules does not apply."


def fake_critique(prompt: str) -> dict:
    """One major problem quoting real words of page 1 (must reach the dossier) and one invented quote (dropped)."""
    m = re.search(r"=== page 1 ===\n(.+?)(?:\n=== page |\Z)", prompt, re.S)
    words = (m.group(1).split() if m else [])[:14]
    problems = [{"conclusion": "The central conclusion.", "category": "other", "severity": "major",
                 "problem": "Invented problem whose quote does not exist.", "page": 1, "location": "Methods",
                 "quote": CRITIC_FAKE_QUOTE}]
    if len(words) >= 6:
        problems.insert(0, {"conclusion": "The central conclusion.", "category": "selection or spectrum bias",
                            "severity": "major", "problem": "Simulated design problem raised by the critic.",
                            "page": 1, "location": "Abstract", "quote": " ".join(words)})
    more = (m.group(1).split() if m else [])[14:28]
    if len(words) >= 6 and len(more) >= 6:
        problems.insert(1, {"conclusion": "The central conclusion.", "category": "other", "severity": "minor",
                            "problem": CRITIC_SET_ASIDE, "page": 1, "location": "Abstract", "quote": " ".join(more)})
    return {"problems": problems}


def fake_collection(st: State, paper_ids: list[str]) -> dict:
    pid = paper_ids[0]
    return {
        "overview": "Simulated collection summary from the offline test server.",
        "conflicting_findings": [],
        "shared_data": [{"text": "Simulated shared-data note.", "paper_ids": [pid],
                         "citations": [cit("README.md", 1, "README title", st.title(pid), paper_id=pid)]}],
        "further_evidence_needed": [],
    }


def system_text(body: dict) -> str:
    sys_ = body.get("system") or ""
    return sys_ if isinstance(sys_, str) else "\n".join(b.get("text", "") for b in sys_)


def request_schema(body: dict) -> dict:
    fmt = (body.get("output_config") or {}).get("format")
    if fmt:
        return fmt["schema"]
    return json.loads(system_text(body).split(SCHEMA_MARKER, 1)[1])


def first_text(msgs: list) -> str:
    c = msgs[0].get("content")
    if isinstance(c, str):
        return c
    return "\n".join(b.get("text", "") for b in c if b.get("type") == "text")


def answer(body: dict, st: State) -> tuple[list[dict], str, str]:
    """Return (content blocks, stop_reason, label) for a valid request."""
    msgs = body["messages"]
    schema = request_schema(body)
    if "overview" in schema.get("properties", {}):
        text = first_text(msgs)
        ids = sorted(d.name for d in st.collection.iterdir() if d.is_dir() and d.name in text)
        return [{"type": "text", "text": json.dumps(fake_collection(st, ids))}], "end_turn", "collection summary"
    m = re.search(r"Paper ID: (\S+)", first_text(msgs))
    paper_id = m.group(1) if m else "?"
    if st.break_loop and "claims" in schema.get("properties", {}):
        if "RESCUE." in first_text(msgs):
            return [{"type": "text", "text": json.dumps(fake_dossier(st.title(paper_id), False))}], "end_turn", \
                f"{paper_id}: rescue"
        return [{"type": "text", "text": "Sorry, I lost track of the JSON."}], "end_turn", f"{paper_id}: broken"
    if "discrepancies" in schema.get("properties", {}):
        return [{"type": "text", "text": json.dumps(fake_crosscheck())}], "end_turn", f"{paper_id}: crosscheck"
    if "problems" in schema.get("properties", {}):
        return [{"type": "text", "text": json.dumps(fake_critique(first_text(msgs)))}], "end_turn", \
            f"{paper_id}: critic"
    sig = f"sig_{uuid.uuid4().hex[:12]}"
    with st.lock:
        st.signatures.add(sig)
    thinking = {"type": "thinking", "signature": sig}
    answered_tools = any(isinstance(x.get("content"), list) and any(b.get("type") == "tool_result" for b in x["content"])
                         for x in msgs)
    if body.get("tools") and not answered_tools:
        return [thinking, {"type": "text", "text": "Checking the numbers."},
                {"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:10]}", "name": "run_python",
                 "input": {"purpose": "Recompute the z statistic", "code": Z_CODE}},
                {"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:10]}", "name": "read_file",
                 "input": {"path": "README.md"}}], "tool_use", f"{paper_id}: tool calls"
    audit = isinstance(msgs[-1].get("content"), str)   # the audit round is a plain user text turn
    d = fake_dossier(st.title(paper_id), with_fake_in_claim=not audit)
    if audit and "F. An independent methods critic" in msgs[-1]["content"]:
        d["critique_rulings"] = [{"item": 2, "applies": False, "reason": "The paper handles it."}]
    return [thinking, {"type": "text", "text": json.dumps(d)}], "end_turn", \
        f"{paper_id}: {'audited dossier' if audit else 'first dossier'}"


# ----------------------------------------------------------------------------------- HTTP server
def make_handler(st: State):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep the console quiet
            pass

        def _json(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> bytes:
            return self.rfile.read(int(self.headers.get("content-length") or 0))

        def do_DELETE(self):
            fid = self.path.split("?")[0].rsplit("/", 1)[-1]
            with st.lock:
                st.deleted.add(fid)
            self._json(200, {"id": fid, "type": "file_deleted"})

        def do_POST(self):
            path = self.path.split("?")[0]
            raw = self._body()
            if path == "/v1/files":
                fid = f"file_{uuid.uuid4().hex[:16]}"
                m = re.search(rb'filename="([^"]+)"', raw)
                with st.lock:
                    st.uploaded.add(fid)
                    st.requests.append(f"upload {m.group(1).decode() if m else '?'}")
                self._json(200, {"id": fid, "type": "file", "filename": m.group(1).decode() if m else "x.pdf",
                                 "mime_type": "application/pdf", "size_bytes": len(raw),
                                 "created_at": "2026-12-08T00:00:00Z", "downloadable": False})
                return
            if path != "/v1/messages":
                self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": path}})
                return
            body = json.loads(raw)
            if st.rate_limit:
                with st.lock:
                    st.message_calls += 1
                    limited = st.message_calls % 6 != 0
                    if limited:
                        st.requests.append("rate limited")
                if limited:
                    data = json.dumps({"type": "error", "error": {"type": "rate_limit_error",
                                                                  "message": "Number of request tokens has exceeded "
                                                                             "your per-minute rate limit"}}).encode()
                    self.send_response(429)
                    self.send_header("content-type", "application/json")
                    self.send_header("retry-after-ms", "50")
                    self.send_header("retry-after", "1")
                    self.send_header("content-length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
            if st.no_grammar and (body.get("output_config") or {}).get("format"):
                with st.lock:
                    st.requests.append("grammar refused")
                self._json(400, {"type": "error", "error": {"type": "invalid_request_error", "message": GRAMMAR_ERROR}})
                return
            probs = message_problems(body, self.headers, st)
            if probs:
                with st.lock:
                    st.problems += probs
                    st.requests.append("REJECTED: " + "; ".join(probs))
                self._json(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "; ".join(probs)}})
                return
            blocks, stop, label = answer(body, st)
            with st.lock:
                st.requests.append(label)
            self._stream(blocks, stop)

        def _stream(self, blocks, stop):
            ev = [("message_start", {"type": "message_start", "message": {
                "id": f"msg_{uuid.uuid4().hex[:12]}", "type": "message", "role": "assistant", "model": MODEL,
                "content": [], "stop_reason": None, "stop_sequence": None,
                "usage": {"input_tokens": 1500, "output_tokens": 1, "cache_creation_input_tokens": 0,
                          "cache_read_input_tokens": 20000}}})]
            for i, b in enumerate(blocks):
                if b["type"] == "thinking":
                    start, deltas = {"type": "thinking", "thinking": "", "signature": ""}, \
                        [{"type": "signature_delta", "signature": b["signature"]}]
                elif b["type"] == "text":
                    start, deltas = {"type": "text", "text": ""}, [{"type": "text_delta", "text": b["text"]}]
                else:
                    start = {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}
                    deltas = [{"type": "input_json_delta", "partial_json": json.dumps(b["input"])}]
                ev.append(("content_block_start", {"type": "content_block_start", "index": i, "content_block": start}))
                ev += [("content_block_delta", {"type": "content_block_delta", "index": i, "delta": d}) for d in deltas]
                ev.append(("content_block_stop", {"type": "content_block_stop", "index": i}))
            ev.append(("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                         "usage": {"output_tokens": 400}}))
            ev.append(("message_stop", {"type": "message_stop"}))
            data = "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in ev).encode()
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


# ----------------------------------------------------------------------------------- main
def main() -> int:
    smoke = "--smoke" in sys.argv
    break_loop = "--break-loop" in sys.argv
    no_grammar = "--no-grammar" in sys.argv
    rate_limit = "--rate-limit" in sys.argv
    smoke = smoke or no_grammar or rate_limit
    args = [a for a in sys.argv[1:] if a not in ("--smoke", "--break-loop", "--no-grammar", "--rate-limit")]
    if len(args) != 1:
        print(__doc__)
        return 2
    collection = Path(args[0]).resolve()
    st = State(collection, break_loop, no_grammar, rate_limit)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    out = Path(tempfile.mkdtemp(prefix="claude_mock_"))
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
    env.update(ANTHROPIC_API_KEY="test-key", ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_address[1]}",
               PYTHONUTF8="1")
    proc = subprocess.run([sys.executable, str(ROOT / "review.py"), str(collection), "--provider", "claude",
                           "--out", str(out), "--workers", "2"], env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    server.shutdown()

    fails = list(st.problems)
    if proc.returncode != 0:
        fails.append(f"review.py exited with {proc.returncode}: {proc.stderr[-1500:]}")
    if break_loop:   # the review conversation never yields a dossier: the rescue path must
        sys.path.insert(0, str(ROOT))
        from review import find_papers
        for paper in find_papers(collection):
            f = out / paper.name / "dossier.json"
            if not f.exists() or not json.loads(f.read_text(encoding="utf-8")):
                fails.append(f"{paper.name}: no dossier although the rescue path should have written one")
            elif f"{paper.name}: rescue" not in st.requests:
                fails.append(f"{paper.name}: dossier written without the rescue call")
            elif "rescue path" not in (out / paper.name / "dossier.md").read_text(encoding="utf-8"):
                fails.append(f"{paper.name}: the dossier does not say it was written by the rescue path")
        if fails:
            print("FAILED:\n  - " + "\n  - ".join(fails))
            print(f"Output kept in {out}\n" + proc.stdout[-3000:])
            return 1
        shutil.rmtree(out, ignore_errors=True)
        print(f"OK (break-loop): every paper of {collection.name} got a dossier through the rescue path.")
        return 0
    if smoke:   # any collection: the run must finish and every paper must get a dossier
        sys.path.insert(0, str(ROOT))
        from review import find_papers
        for paper in find_papers(collection):
            f = out / paper.name / "dossier.json"
            if not f.exists() or not json.loads(f.read_text(encoding="utf-8")):
                log = out / paper.name / "run_log.json"
                err = json.loads(log.read_text(encoding="utf-8")).get("error") if log.exists() else "no run_log"
                fails.append(f"{paper.name}: no dossier ({err})")
        print("\n".join(proc.stdout.splitlines()[:3]))
        if fails:
            print("FAILED:\n  - " + "\n  - ".join(fails))
            print(f"Output kept in {out}\n" + proc.stdout[-3000:])
            return 1
        shutil.rmtree(out, ignore_errors=True)
        if no_grammar and "grammar refused" not in st.requests:
            print("FAILED: the fake API never saw a structured-output request to refuse")
            return 1
        if rate_limit:
            print(f"OK (rate-limit): every paper of {collection.name} reviewed end to end through the Claude path "
                  f"although {st.requests.count('rate limited')} Messages requests were refused with 429.")
            return 0
        print(f"OK ({'no-grammar' if no_grammar else 'smoke'}): every paper of {collection.name} reviewed end to end "
              f"through the Claude path{' with the schema in the prompt' if no_grammar else ''}.")
        return 0
    report = json.loads((out / "run_report.json").read_text(encoding="utf-8")) if (out / "run_report.json").exists() else {}
    if report.get("provider") != "claude":
        fails.append(f"run_report provider is {report.get('provider')!r}")
    papers = sorted(d.name for d in collection.iterdir() if d.is_dir())
    for pid in papers:
        f = out / pid / "dossier.json"
        if not f.exists():
            fails.append(f"{pid}: no dossier.json")
            continue
        text = f.read_text(encoding="utf-8")
        d = json.loads(text)
        if not d:
            err = json.loads((out / pid / "run_log.json").read_text(encoding="utf-8")).get("error") \
                if (out / pid / "run_log.json").exists() else "?"
            fails.append(f"{pid}: no dossier produced (error: {err})")
            continue
        if FAKE_QUOTE in text:
            fails.append(f"{pid}: the fabricated citation reached the final dossier")
        c1 = (d.get("claims") or [{}])[0]
        if c1.get("verdict") != "Verified" or not any(e.get("quote") == Z_LINE for e in c1.get("evidence", [])):
            fails.append(f"{pid}: claim C1 lost its valid analysis-output evidence ({c1.get('verdict')})")
        if not (out / pid / "dossier.md").exists() or not (out / pid / "analysis" / "step_01.out.txt").exists():
            fails.append(f"{pid}: dossier.md or analysis/step_01.out.txt missing")
        c2 = next((c for c in d.get("claims", []) if c.get("id") == "C2"), {})
        if c2.get("verdict") != "Contradicted" or not any(e.get("quote") == Z_LINE for e in c2.get("evidence", [])):
            fails.append(f"{pid}: the cross-check did not overturn the lenient verdict on C2 ({c2.get('verdict')})")
        rec = d.get("recommendation", {})
        if rec.get("decision") == "Accept" or "landmark" in rec.get("justification", ""):
            fails.append(f"{pid}: recommendation guards not applied ({rec.get('decision')}: {rec.get('justification')})")
        val = json.loads((out / pid / "validation.json").read_text(encoding="utf-8"))
        if [x["claim_id"] for x in val.get("crosscheck", [])] != ["C2"]:
            fails.append(f"{pid}: cross-check should confirm only C2, got {val.get('crosscheck')}")
        labels = [r for r in st.requests if r.startswith(pid)]
        main = [r for r in labels if r != f"{pid}: critic"]   # the critic runs in parallel: any position
        if main != [f"{pid}: tool calls", f"{pid}: first dossier", f"{pid}: crosscheck", f"{pid}: audited dossier"] \
                or labels.count(f"{pid}: critic") != 1:
            fails.append(f"{pid}: unexpected request sequence {labels}")
        if CRITIC_FAKE_QUOTE in text:
            fails.append(f"{pid}: a methods-critique problem with an invented quote reached the dossier")
        if not any("Independent methods critique" in g.get("text", "")
                   for g in d.get("reporting_gaps", {}).get("problems", [])):
            fails.append(f"{pid}: the verified major problem from the methods critique is missing")
        md = (out / pid / "dossier.md").read_text(encoding="utf-8")
        if CRITIC_SET_ASIDE in text or "set aside: The paper handles it." not in md:
            fails.append(f"{pid}: the critique problem the reviewer set aside is not shown as set aside")
    if len(papers) > 1 and "collection summary" not in st.requests:
        fails.append("no collection summary request")
    if len(papers) > 1 and not (out / "collection_summary.md").exists():
        fails.append("collection_summary.md missing")
    if st.uploaded - st.deleted:
        fails.append(f"{len(st.uploaded - st.deleted)} uploaded file(s) were not deleted after the review")

    print(f"Requests seen by the fake API ({len(st.requests)}):")
    for r in st.requests:
        print("  ", r)
    if fails:
        print(f"Output kept in {out}")
        print("\nFAILED:")
        for f in fails:
            print("  -", f)
        print("\nreview.py output (tail):\n" + proc.stdout[-3000:])
        return 1
    shutil.rmtree(out, ignore_errors=True)
    print(f"\nOK: Claude path works end to end on {len(papers)} paper(s) "
          f"({report.get('per_paper') and len(report['per_paper'])} dossiers, collection summary, "
          "fabricated citations removed, protocol checks passed).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
