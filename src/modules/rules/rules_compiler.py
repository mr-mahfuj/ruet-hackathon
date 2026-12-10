"""Compile the desk's English rule texts into exact rules (Rule Language §§1.1, 1.7, 1.8).

Each enabled rule's text is sent to the Puku AI gateway (Anthropic Messages API
compatible) with the rule language and keyword table as context. The answer is
checked strictly; anything that does not fit raises CompilationFailed, which the
decide module answers with 422 COMPILATION_FAILED.
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

DEFAULT_BASE_URL = "https://api.sdk.puku.sh"
DEFAULT_MODEL = "puku-ai-2.8"
# Cloudflare in front of the gateway rejects requests without a normal User-Agent.
USER_AGENT = "curl/8.5.0"
# SPEC §5.1: 8 s per /decide request, compiling included. Leave headroom.
COMPILE_BUDGET_S = 6.5

OPERATORS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}
DECISIONS = {"APPROVE", "HOLD", "DECLINE"}
REASONS = {
    "ACCOUNT_TAKEOVER",
    "MULE_ACTIVITY",
    "SOCIAL_ENGINEERING_SCAM",
    "CARD_TESTING",
    "DORMANT_REACTIVATION",
    "NONE",
}
MAX_DEPTH = 8

_LANGUAGE_DOC = Path(__file__).resolve().parents[3] / "night_watch_rule_language.md"


class CompilationFailed(Exception):
    """The English of a ruleset could not be turned into rules."""


# Only the parts of the Rule Language a translator needs: a shorter prompt answers faster.
_REFERENCE_SECTIONS = (
    ("### 1.3 Conditions", "### 1.6 Features"),
    ("### 1.7 How the desk speaks", "### 1.8 When a ruleset"),
    ("## 02 KEYWORD TABLE", "## RUET CSE FEST 2K27"),
)


def _language_reference() -> str:
    text = _LANGUAGE_DOC.read_text(encoding="utf-8")
    parts = []
    for start_marker, end_marker in _REFERENCE_SECTIONS:
        start = text.find(start_marker)
        end = text.find(end_marker, start)
        if start < 0:
            continue
        parts.append(text[start:end if end > 0 else None])
    return "\n".join(parts)


INSTRUCTIONS = """You compile one fraud rule, spoken in English by a bank's risk desk, into the exact JSON rule language defined in the reference below.

Output ONLY one JSON object, no prose, no code fence:
{"when": <condition>, "then": {"decision": "APPROVE|HOLD|DECLINE", "reason": "<reason code>", "freeze": true|false}, "stop": true|false}

<condition> is {"fact": <keyword>, "op": <operator>, "value": <value>} or {"all": [...]} or {"any": [...]} or {"not": <condition>}.

Rules:
- Link every phrase to exactly one keyword of the keyword table (event.<path>, built-in facts, f.<feature>). Use the keyword exactly as written in the table.
- If a phrase names something the keyword table does not define (for example a risk score, or a feature window the table does not list), use the fact name "undefined.<short_snake_case_description>". Never substitute a near match.
- Boundaries: "X or more"/"at least X" -> gte; "X or less"/"no more than X" -> lte; "more than X" -> gt; "less than X" -> lt.
- "is not equal to"/"is something other than" -> neq. "it is not the case that ..." -> {"not": ...} over exactly the group it covers. "is missing or null" -> is_missing (value null).
- Preserve each spoken negation as its own not node. Rewriting not(eq true) as eq false changes the result for a missing fact.
- "is one of" -> in; "is none of" -> not_in; "contains any of these, ignoring case" -> contains_any. Keep list elements in order, exactly as quoted (case, spacing, Bangla kept).
- Quoted text values are strings, copied exactly. Numbers are JSON integers exactly as said. true/false are JSON booleans, null is JSON null. If the text names a different type ("the number 1", "the string \\"7000\\""), use that JSON type.
- Published enum values said in plain words map to the exact enum: "sent by RTGS" -> "RTGS", "elderly customers" -> "ELDERLY", "aged 60 or more" -> "60+".
- A "transfer to a payee they have never paid before" is counterparty.is_new eq true.
- "approve/hold/decline it" gives the decision. Reason: "as an account takeover" ACCOUNT_TAKEOVER, "as mule activity" MULE_ACTIVITY, "as a social engineering scam" SOCIAL_ENGINEERING_SCAM, "as card testing" CARD_TESTING, "as a dormant reactivation" DORMANT_REACTIVATION, "with no fraud reason" NONE.
- freeze is true only if the text says "freeze the account". stop is true for "don't check any further rules", false for "keep checking the rest".
- Say nothing extra: no condition that the text does not state.

REFERENCE:
"""


_SYSTEM_PROMPT = None


def _system_prompt() -> str:
    global _SYSTEM_PROMPT
    if _SYSTEM_PROMPT is None:
        _SYSTEM_PROMPT = INSTRUCTIONS + _language_reference()
    return _SYSTEM_PROMPT


def _call_gateway(text: str, timeout: float) -> str:
    key = os.environ.get("PUKU_API_KEY", "").strip()
    if not key:
        raise CompilationFailed("PUKU_API_KEY is not set")
    base = os.environ.get("PUKU_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    payload = {
        "model": os.environ.get("PUKU_MODEL", DEFAULT_MODEL),
        "max_tokens": 800,
        "temperature": 0,
        # The model thinks before answering by default, which costs seconds. Some gateway
        # backends honour this switch and answer in about 1.5 s.
        "thinking": {"type": "disabled"},
        "system": _system_prompt(),
        "messages": [{"role": "user", "content": f"Rule text:\n{text}"}],
    }
    request = urllib.request.Request(
        f"{base}/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "user-agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise CompilationFailed(f"gateway error: {exc}") from exc
    return "\n".join(
        block.get("text", "") for block in body.get("content", []) if block.get("type") == "text"
    )


def _extract_json(answer: str) -> dict:
    match = re.search(r"\{.*\}", answer, re.DOTALL)
    if not match:
        raise CompilationFailed("no JSON in model answer")
    try:
        data = json.loads(match.group(0))
    except ValueError as exc:
        raise CompilationFailed("model answer is not valid JSON") from exc
    if not isinstance(data, dict):
        raise CompilationFailed("model answer is not an object")
    return data


def _check_condition(node, depth: int = 0) -> None:
    if depth > MAX_DEPTH or not isinstance(node, dict):
        raise CompilationFailed("bad condition")
    if "all" in node or "any" in node:
        children = node.get("all", node.get("any"))
        if len(node) != 1 or not isinstance(children, list):
            raise CompilationFailed("bad group")
        for child in children:
            _check_condition(child, depth + 1)
        return
    if "not" in node:
        if len(node) != 1:
            raise CompilationFailed("bad not")
        _check_condition(node["not"], depth + 1)
        return
    if not isinstance(node.get("fact"), str) or node.get("op") not in OPERATORS:
        raise CompilationFailed("bad leaf")
    if node["op"] != "is_missing" and "value" not in node:
        raise CompilationFailed("leaf without value")
    if isinstance(node.get("value"), float):
        raise CompilationFailed("numbers in rules are whole")


def check_compiled(data: dict) -> dict:
    """Validate one compiled rule body and return it in canonical form."""
    then = data.get("then")
    if not isinstance(then, dict):
        raise CompilationFailed("missing then")
    if then.get("decision") not in DECISIONS or then.get("reason") not in REASONS:
        raise CompilationFailed("bad outcome")
    freeze = then.get("freeze", False)
    if not isinstance(freeze, bool) or not isinstance(data.get("stop"), bool):
        raise CompilationFailed("bad freeze or stop")
    _check_condition(data.get("when"))
    return {
        "when": data["when"],
        "then": {
            "decision": then["decision"],
            "reason": then["reason"],
            "freeze": freeze and then["decision"] == "DECLINE",
        },
        "stop": data["stop"],
    }


# Gateway latency varies a lot (measured 2.7 s to 10.2 s for the same text), so each
# text is sent several times at once and the first valid answer wins. If every copy
# fails quickly, a second wave is sent while time remains.
COPIES_PER_TEXT = 3
SECOND_WAVE_MIN_S = 2.0

_cache: dict = {}
_pool = ThreadPoolExecutor(max_workers=48)


def _attempt(text: str, deadline: float) -> dict:
    remaining = deadline - time.monotonic()
    if remaining < 0.5:
        raise CompilationFailed("no time left")
    compiled = check_compiled(_extract_json(_call_gateway(text, remaining)))
    # Quoted literals can contain the desk's wording without introducing an operator.
    wording = re.sub(r'"[^"]*"', '', text.lower())
    expected = wording.count("it is not the case that")
    if expected != _negations(compiled["when"]):
        raise CompilationFailed("translation changed explicit negation")
    return compiled


def _negations(node):
    if "not" in node:
        return 1 + _negations(node["not"])
    return sum(_negations(child) for child in node.get("all", node.get("any", [])))



def _compile_texts(texts: list, deadline: float) -> dict:
    """Compile every text before the deadline. Raises CompilationFailed if any text fails."""
    results = {t: _cache[t] for t in texts if t in _cache}
    pending = {}  # future -> text
    tries_left = {}

    def launch(text):
        for _ in range(COPIES_PER_TEXT):
            pending[_pool.submit(_attempt, text, deadline)] = text
        tries_left[text] = tries_left.get(text, 0) + COPIES_PER_TEXT

    waves = {}
    for text in texts:
        if text not in results:
            launch(text)
            waves[text] = 1

    while len(results) < len(texts):
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not pending:
            raise CompilationFailed("compilation timed out")
        done, _ = wait(list(pending), timeout=remaining, return_when=FIRST_COMPLETED)
        for future in done:
            text = pending.pop(future)
            tries_left[text] -= 1
            if text in results:
                continue
            try:
                results[text] = future.result()
                _cache[text] = results[text]
            except Exception:  # noqa: BLE001 - any failed copy just counts as a failed try
                if tries_left[text] == 0:
                    if waves[text] == 1 and deadline - time.monotonic() > SECOND_WAVE_MIN_S:
                        waves[text] = 2
                        launch(text)
                    else:
                        raise CompilationFailed("no valid translation")
    # Copies still running finish in the background; their answers are ignored.
    return results


def compile_ruleset(ruleset: dict, budget_s: float = COMPILE_BUDGET_S) -> dict:
    """Compile a ruleset from SESSION_START or RULES_UPDATE. Raises CompilationFailed."""
    if not isinstance(ruleset, dict) or not isinstance(ruleset.get("rules"), list):
        raise CompilationFailed("ruleset has no rules")
    default = ruleset.get("default") or {}
    rules = ruleset["rules"]
    # A disabled rule is skipped completely (Rule Language §1.2), so it is not compiled.
    texts = list(dict.fromkeys(r["text"] for r in rules if r.get("enabled")))
    bodies = _compile_texts(texts, time.monotonic() + budget_s) if texts else {}
    compiled_rules = []
    for rule in rules:
        entry = {"id": rule["id"], "priority": rule["priority"], "enabled": bool(rule.get("enabled"))}
        if entry["enabled"]:
            entry.update(bodies[rule["text"]])
        compiled_rules.append(entry)
    return {
        "version": ruleset.get("version"),
        "default": {
            "decision": default.get("decision", "APPROVE"),
            "reason": default.get("reason", "NONE"),
        },
        "rules": compiled_rules,
    }
