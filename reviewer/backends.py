"""Model backends. Each runs the same tool-using review loop on a different provider.

A backend exposes:
  start(system, pdfs, task, stats)      -> conversation state (uploads PDFs, builds the first message)
  run(conv, executor, stats, max_turns) -> parsed dossier dict, or None
  add_user_text(conv, text)
  cleanup(conv)
  complete_json(prompt, schema, effort, stats) -> dict   (single call, no tools; used for the collection summary)
"""
from __future__ import annotations

import base64
import json
import logging
import re
import time
from pathlib import Path

from .config import Config, cost_usd
from .schema import DOSSIER_SCHEMA, compact
from .tools import TOOLS, ToolExecutor

FREE_GEMINI_CHAIN = ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]
# Models whose quota ran out in this process (e.g. a free-tier daily limit). Shared by all workers.
_EXHAUSTED: set[str] = set()
# A 429 asking us to wait longer than this is a quota that will not come back during the run.
_QUOTA_WAIT_LIMIT = 120
BUDGET_NOTE ="Tool budget reached. Do not call more tools: reply now with the complete final dossier JSON."
JSON_ONLY = "Reply with the final dossier as JSON only, matching the required schema."


def parse_json(text: str) -> dict | None:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return None
    return None


def _describe(name: str, args: dict) -> str:
    if name == "run_python":
        return str(args.get("purpose", ""))[:100]
    if name == "search":
        return repr(args.get("query", ""))[:100]
    if name == "read_file":
        return f"{args.get('path')} {args.get('sheet') or ''} {args.get('start') or ''}-{args.get('end') or ''}"
    return str(args.get("url", ""))[:100]


def _add_usage(stats: dict, model: str, usage: dict) -> None:
    for k, v in usage.items():
        stats["usage"][k] = stats["usage"].get(k, 0) + v
    stats["cost_usd"] += cost_usd(model, usage)
    stats["models"].add(model)
    stats["calls"] += 1


# =============================================================================================== Claude
CLAUDE_ATTEMPTS = 8   # Messages calls per request before giving up (each also retried by the SDK itself)


def _retry_after(exc, attempt: int) -> float:
    """Seconds to wait before retrying: the API's retry-after header when it sends one, else exponential backoff."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    for key, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        try:
            value = float(headers.get(key)) * scale
        except (TypeError, ValueError):
            continue
        if value >= 0:
            return min(max(value, 0.2), 120.0)
    return min(5.0 * 2 ** attempt, 90.0)


class ClaudeBackend:
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, cfg: Config, log=print):
        import anthropic
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(max_retries=4)
        self.cfg = cfg
        self.log = log
        self.use_fallbacks = cfg.use_fallbacks
        self.use_format = True   # structured outputs; off if the API refuses a schema's grammar

    def start(self, system: str, pdfs: list[tuple[str, Path]], task: str, stats: dict) -> dict:
        conv = {"system": system, "messages": [], "uploaded": []}
        blocks = []
        for rel, path in pdfs:
            try:
                meta = self.client.files.upload(file=(path.name, path.read_bytes(), "application/pdf"))
                conv["uploaded"].append(meta.id)
                source = {"type": "file", "file_id": meta.id}
            except Exception as exc:  # noqa: BLE001
                self.log(f"    Files API upload failed for {rel} ({exc}); sending inline.")
                source = {"type": "base64", "media_type": "application/pdf",
                          "data": base64.standard_b64encode(path.read_bytes()).decode("ascii")}
            blocks.append({"type": "document", "source": source, "title": rel})
        conv["messages"].append({"role": "user", "content": blocks + [{"type": "text", "text": task}]})
        return conv

    def add_user_text(self, conv: dict, text: str) -> None:
        conv["messages"].append({"role": "user", "content": text})

    def cleanup(self, conv: dict) -> None:
        for fid in conv.get("uploaded", []):
            try:
                self.client.files.delete(fid)
            except Exception:  # noqa: BLE001
                pass

    def _call(self, conv: dict, tools_enabled: bool, stats: dict, schema: dict = DOSSIER_SCHEMA,
              effort: str | None = None, with_tools: bool = True):
        schema = compact(schema)
        output_config = {"effort": effort or self.cfg.effort}
        system = conv.get("system") or ""
        if self.use_format:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        else:   # the schema goes in the prompt instead; parse_json reads the reply
            system = (system + "\n\n" if system else "") + (
                "Reply with your final answer as one JSON object only (no prose, no code fence), matching this "
                "JSON schema:\n" + json.dumps(schema))
        params = dict(
            model=self.cfg.model, max_tokens=self.cfg.max_tokens, messages=conv["messages"],
            output_config=output_config, cache_control={"type": "ephemeral"},
        )
        if system:
            params["system"] = system
        if with_tools:
            params["tools"] = TOOLS
            if not tools_enabled:
                params["tool_choice"] = {"type": "none"}
        if self.use_fallbacks:
            params["betas"] = [self.FALLBACK_BETA]
            params["fallbacks"] = "default"
        t0 = time.time()
        try:
            resp = self._stream(params)
        except self.anthropic.BadRequestError as exc:
            if self.use_fallbacks and "fallback" in str(exc).lower():
                self.log("    Server-side fallbacks not accepted; continuing without them.")
                self.use_fallbacks = False
                return self._call(conv, tools_enabled, stats, schema, effort, with_tools)
            if self.use_format and re.search(r"grammar|schema", str(exc), re.IGNORECASE):
                self.log("    Structured-output schema not accepted; asking for the JSON in the prompt instead.")
                self.use_format = False
                return self._call(conv, tools_enabled, stats, schema, effort, with_tools)
            raise
        stats["api_seconds"] += time.time() - t0
        u = resp.usage
        _add_usage(stats, getattr(resp, "model", None) or self.cfg.model, {
            "input_tokens": u.input_tokens or 0, "output_tokens": u.output_tokens or 0,
            "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
            "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0})
        if resp.stop_reason == "refusal":
            details = getattr(resp, "stop_details", None)
            raise RuntimeError(f"model declined the request ({getattr(details, 'category', None)})")
        return resp

    def _stream(self, params: dict):
        """One Messages call. A rate limit (429), an overload (5xx, 529) or a dropped connection is waited out, as
        long as the API asks, instead of failing the paper: a key with low rate limits must still review them all."""
        for attempt in range(CLAUDE_ATTEMPTS):
            try:
                with self.client.beta.messages.stream(**params) as stream:
                    return stream.get_final_message()
            except (self.anthropic.APIStatusError, self.anthropic.APIConnectionError) as exc:
                code = getattr(exc, "status_code", None)
                retryable = code is None or code in (408, 409, 429) or code >= 500
                if not retryable or attempt == CLAUDE_ATTEMPTS - 1:
                    raise
                wait = _retry_after(exc, attempt)
                self.log(f"    API {code or 'connection'} error ({type(exc).__name__}); retrying in {wait:.0f} s "
                         f"(attempt {attempt + 2} of {CLAUDE_ATTEMPTS}).")
                time.sleep(wait)
        raise RuntimeError("unreachable")

    def run(self, conv: dict, executor: ToolExecutor, stats: dict, max_turns: int) -> dict | None:
        turns, retries = 0, 0
        while True:
            resp = self._call(conv, turns < max_turns, stats)
            conv["messages"].append({"role": "assistant", "content": list(resp.content)})
            tool_uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
            if tool_uses and resp.stop_reason == "tool_use":
                turns += 1
                results = []
                for tu in tool_uses:
                    args = tu.input if isinstance(tu.input, dict) else {}
                    self.log(f"    [{turns:>2}] {tu.name}: {_describe(tu.name, args)}")
                    out, is_err = executor.run(tu.name, args)
                    results.append({"type": "tool_result", "tool_use_id": tu.id, "content": out, "is_error": is_err})
                if turns >= max_turns:
                    results.append({"type": "text", "text": BUDGET_NOTE})
                conv["messages"].append({"role": "user", "content": results})
                continue
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            dossier = None if resp.stop_reason == "max_tokens" else parse_json(text)
            if dossier is not None or retries >= 2:
                return dossier
            retries += 1
            turns = max_turns
            self.add_user_text(conv, "Your reply was cut off. Reply again with the complete dossier JSON, more concisely."
                               if resp.stop_reason == "max_tokens" else JSON_ONLY)

    def complete_json(self, prompt: str, schema: dict, effort: str, stats: dict) -> dict | None:
        conv = {"system": None, "messages": [{"role": "user", "content": prompt}]}
        resp = self._call(conv, False, stats, schema=schema, effort=effort, with_tools=False)
        return parse_json("".join(b.text for b in resp.content if getattr(b, "type", "") == "text"))


# =============================================================================================== Gemini
class GeminiBackend:
    LEVELS = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH", "xhigh": "XHIGH", "max": "XHIGH"}

    def __init__(self, cfg: Config, log=print):
        from google import genai
        from google.genai import errors, types
        logging.getLogger("google_genai.types").setLevel(logging.ERROR)
        self.genai, self.types, self.errors = genai, types, errors
        self.client = genai.Client()
        self.cfg = cfg
        self.log = log
        # When a model is overloaded (503), move down this chain of models instead of failing.
        self.chain = list(dict.fromkeys([cfg.model] + [m for m in FREE_GEMINI_CHAIN if cfg.fallback_models]))
        self.model = self.chain[0]
        self.combine_schema = True   # tools + JSON schema in one request (Gemini 3/4); falls back if refused
        self.use_thinking = True
        self.tools = [types.Tool(function_declarations=[
            types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["input_schema"])
            for t in TOOLS])]

    # ------------------------------------------------------------------ conversation
    def start(self, system: str, pdfs: list[tuple[str, Path]], task: str, stats: dict) -> dict:
        t = self.types
        conv = {"system": system, "contents": [], "uploaded": []}
        parts = []
        for rel, path in pdfs:
            try:
                f = self.client.files.upload(file=str(path), config={"mime_type": "application/pdf", "display_name": rel})
                for _ in range(60):
                    state = getattr(f.state, "value", f.state)
                    if state != "PROCESSING":
                        break
                    time.sleep(1)
                    f = self.client.files.get(name=f.name)
                conv["uploaded"].append(f.name)
                doc = t.Part.from_uri(file_uri=f.uri, mime_type="application/pdf")
            except Exception as exc:  # noqa: BLE001
                self.log(f"    File upload failed for {rel} ({exc}); sending inline.")
                doc = t.Part.from_bytes(data=path.read_bytes(), mime_type="application/pdf")
            parts += [t.Part.from_text(text=f"Attached PDF document: {rel}"), doc]
        parts.append(t.Part.from_text(text=task))
        conv["contents"].append(t.Content(role="user", parts=parts))
        return conv

    def add_user_text(self, conv: dict, text: str) -> None:
        conv["contents"].append(self.types.Content(role="user", parts=[self.types.Part.from_text(text=text)]))

    def cleanup(self, conv: dict) -> None:
        for name in conv.get("uploaded", []):
            try:
                self.client.files.delete(name=name)
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------------ API call with retries
    def _config(self, conv: dict, tools_enabled: bool, schema: dict | None, effort: str | None, with_tools: bool):
        t = self.types
        kw = {"max_output_tokens": self.cfg.max_tokens}
        if conv.get("system"):
            kw["system_instruction"] = conv["system"]
        if with_tools:
            kw["tools"] = self.tools
            kw["automatic_function_calling"] = t.AutomaticFunctionCallingConfig(disable=True)
            if not tools_enabled:
                kw["tool_config"] = t.ToolConfig(function_calling_config=t.FunctionCallingConfig(mode="NONE"))
        if schema is not None:
            kw["response_mime_type"] = "application/json"
            kw["response_json_schema"] = schema
        if self.use_thinking:
            kw["thinking_config"] = t.ThinkingConfig(thinking_level=self.LEVELS.get(effort or self.cfg.effort, "MEDIUM"))
        return t.GenerateContentConfig(**kw)

    def _switch_model(self, reason: str = "is overloaded") -> bool:
        """Next usable model in the chain; after the last one, wait and start again from the most capable.
        Models whose quota is exhausted are skipped. Returns False when no other model is usable."""
        usable = [m for m in self.chain if m not in _EXHAUSTED]
        if not usable or usable == [self.model]:
            return False
        i = self.chain.index(self.model)
        order = self.chain[i + 1:] + self.chain[:i + 1]
        nxt = next(m for m in order if m in usable)
        if self.chain.index(nxt) <= i:
            self.log("    No more models further down the chain; waiting 30 s and starting again from the top.")
            time.sleep(30)
        self.log(f"    {self.model} {reason}; switching to {nxt}.")
        self.model = nxt
        return True

    def _generate(self, conv, tools_enabled, stats, schema=None, effort=None, with_tools=True):
        delay = 5.0
        overloaded = 0
        for attempt in range(40):
            if self.model in _EXHAUSTED and not self._switch_model("has no quota left"):
                raise RuntimeError(f"Quota exhausted on every model in the chain: {', '.join(self.chain)}")
            t0 = time.time()
            try:
                resp = self.client.models.generate_content(
                    model=self.model, contents=conv["contents"],
                    config=self._config(conv, tools_enabled, schema, effort, with_tools))
            except self.errors.APIError as exc:
                code = getattr(exc, "code", None)
                msg = str(exc)
                if code == 400 and self.use_thinking and "think" in msg.lower():
                    self.log("    Model rejected the thinking setting; continuing without it.")
                    self.use_thinking = False
                    continue
                if code == 400 and schema is not None and with_tools and self.combine_schema:
                    self.log("    Tools + JSON schema not accepted together; switching to a separate final formatting call.")
                    self.combine_schema = False
                    raise _SchemaRefused() from exc
                if code == 503:
                    overloaded += 1
                    if overloaded >= 2 and self._switch_model():
                        overloaded, delay = 0, 5.0
                        continue
                m = re.search(r"retry(?:Delay)?['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", msg)
                asked = float(m.group(1)) + 1 if m else None
                if code == 429 and ((asked or 0) > _QUOTA_WAIT_LIMIT or re.search(r"per ?day", msg, re.I)):
                    # A daily (or similar long) quota: waiting is pointless, use another model.
                    _EXHAUSTED.add(self.model)
                    if self._switch_model("has no quota left"):
                        overloaded, delay = 0, 5.0
                        continue
                    raise RuntimeError(f"Quota exhausted on every model in the chain: {', '.join(self.chain)}") from exc
                if code in (429, 500, 502, 503, 504) and attempt < 39:
                    wait = min(asked or delay, 90)
                    self.log(f"    {code} from the API (rate limit or overload); waiting {wait:.0f} s.")
                    time.sleep(wait)
                    delay = min(delay * 2, 60)
                    continue
                raise
            stats["api_seconds"] += time.time() - t0
            u = resp.usage_metadata
            prompt = (getattr(u, "prompt_token_count", 0) or 0) + (getattr(u, "tool_use_prompt_token_count", 0) or 0)
            cached = getattr(u, "cached_content_token_count", 0) or 0
            _add_usage(stats, self.model, {
                "input_tokens": max(prompt - cached, 0),
                "output_tokens": (getattr(u, "candidates_token_count", 0) or 0) + (getattr(u, "thoughts_token_count", 0) or 0),
                "cache_read_input_tokens": cached})
            return resp
        raise RuntimeError("API kept failing after retries")

    @staticmethod
    def _parts(resp):
        cand = resp.candidates[0] if resp.candidates else None
        if cand is None or cand.content is None:
            reason = getattr(cand, "finish_reason", None) if cand else getattr(resp, "prompt_feedback", None)
            return None, [], str(reason)
        return cand.content, list(cand.content.parts or []), str(getattr(cand, "finish_reason", ""))

    # ------------------------------------------------------------------ agent loop
    def run(self, conv: dict, executor: ToolExecutor, stats: dict, max_turns: int) -> dict | None:
        t = self.types
        turns, retries = 0, 0
        while True:
            tools_enabled = turns < max_turns
            try:
                resp = self._generate(conv, tools_enabled, stats,
                                      schema=DOSSIER_SCHEMA if self.combine_schema else None)
            except _SchemaRefused:
                continue
            content, parts, finish = self._parts(resp)
            if content is None:
                if retries >= 2:
                    raise RuntimeError(f"empty response from the model (finish reason: {finish})")
                retries += 1
                self.add_user_text(conv, "Continue the review." if tools_enabled else JSON_ONLY)
                continue
            conv["contents"].append(content)
            calls = [p.function_call for p in parts if getattr(p, "function_call", None)]
            if calls:
                turns += 1
                out_parts = []
                for fc in calls:
                    args = dict(fc.args or {})
                    self.log(f"    [{turns:>2}] {fc.name}: {_describe(fc.name, args)}")
                    out, is_err = executor.run(fc.name, args)
                    out_parts.append(t.Part.from_function_response(
                        name=fc.name, id=getattr(fc, "id", None), response={"error" if is_err else "output": out}))
                if turns >= max_turns:
                    out_parts.append(t.Part.from_text(text=BUDGET_NOTE))
                conv["contents"].append(t.Content(role="user", parts=out_parts))
                continue
            text = "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False))
            dossier = parse_json(text) if "MAX_TOKENS" not in finish else None
            if dossier is None and not self.combine_schema:
                dossier = self._format_call(conv, stats)
            if dossier is not None or retries >= 2:
                return dossier
            retries += 1
            turns = max_turns
            self.add_user_text(conv, JSON_ONLY)

    def _format_call(self, conv: dict, stats: dict) -> dict | None:
        """Final call constrained to the dossier schema, with tool calling switched off."""
        self.add_user_text(conv, JSON_ONLY)
        try:
            resp = self._generate(conv, False, stats, schema=DOSSIER_SCHEMA, with_tools=False)
        except self.errors.APIError:
            resp = self._generate(conv, False, stats, schema=DOSSIER_SCHEMA, with_tools=True)
        content, parts, _ = self._parts(resp)
        if content is not None:
            conv["contents"].append(content)
        return parse_json("".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False)))

    def complete_json(self, prompt: str, schema: dict, effort: str, stats: dict) -> dict | None:
        conv = {"system": None, "contents": []}
        self.add_user_text(conv, prompt)
        resp = self._generate(conv, False, stats, schema=schema, effort=effort, with_tools=False)
        _, parts, _ = self._parts(resp)
        return parse_json("".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False)))


class _SchemaRefused(Exception):
    pass


def make_backend(cfg: Config, log=print):
    return GeminiBackend(cfg, log) if cfg.provider == "gemini" else ClaudeBackend(cfg, log)
