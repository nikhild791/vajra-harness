import json, os, time, urllib.error, urllib.request
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv

load_dotenv()

def api_key() -> str:
    """Read API key from environment or .env, raising RuntimeError if unset."""
    for var in ("Vajra_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY"):
        if os.environ.get(var):
            return os.environ[var]
    env_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if os.path.isfile(env_file):
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                for var in ("Vajra_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY"):
                    if line.strip().startswith(f"{var}="):
                        return line.strip().split("=", 1)[1].strip().strip('"\'')
    raise RuntimeError("No API key set: define Vajra_API_KEY or GEMINI_API_KEY.")


def _post(url: str, body: dict, retries: int = 5) -> dict:
    """Send JSON POST with exponential backoff on retryable HTTP / network errors."""
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key()}"}
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=600) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503) and attempt < retries - 1:
                time.sleep((2 ** attempt) * 2)
                continue
            raise RuntimeError(f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:400]}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < retries - 1:
                time.sleep((2 ** attempt) * 2)
                continue
            raise RuntimeError(f"Network error: {exc}") from exc
    raise RuntimeError("Max retries exceeded.")


def _to_wire(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Map neutral format messages to provider wire messages."""
    wire: List[Dict[str, Any]] = []
    # Echo stored signature / tool call id so the provider can correlate responses
    call_ids: List[str] = []
    for msg in messages:
        role = msg.get("role")
        if role == "user":
            wire.append({"role": "user", "content": msg.get("text", "")})
        elif role == "assistant":
            entry: Dict[str, Any] = {"role": "assistant", "content": msg.get("text") or ""}
            if msg.get("tool_calls"):
                entry["tool_calls"] = []
                for tc in msg["tool_calls"]:
                    sig = tc.get("signature") or f"call_{len(call_ids)}"
                    call_ids.append(sig)
                    args = tc.get("args", {})
                    arg_str = json.dumps(args) if isinstance(args, dict) else str(args)
                    entry["tool_calls"].append({"id": sig, "type": "function", "function": {"name": tc["name"], "arguments": arg_str}})
            wire.append(entry)
        elif role == "tool":
            tid = msg.get("signature") or (call_ids.pop(0) if call_ids else "call_0")
            wire.append({"role": "tool", "tool_call_id": tid, "name": msg.get("name", ""), "content": str(msg.get("text", ""))})
    return wire

def complete(
    model: Optional[str],
    system: str,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Execute one model turn and parse text, tool calls, and token usage."""
    active_model = model or os.environ.get("Vajra_MODEL")
    wire_msgs = ([{"role": "system", "content": system}] if system else []) + _to_wire(messages)
    body: Dict[str, Any] = {"model": active_model, "messages": wire_msgs, "temperature": 0.4, "max_tokens": 65536}
    if tools:
        body["tools"] = [{"type": "function", "function": t.get("schema", t)} for t in tools]

    try:
        data = _post(os.environ["API_ROOT"], body)
    except RuntimeError as exc:
        if "429" in str(exc) and active_model == os.getenv("DEFAULT_MODEL"):
            body["model"] = os.getenv("FALLBACK_MODEL")
            data = _post(os.getenv("API_ROOT"), body)
        else:
            raise

    msg = ((data.get("choices") or [{}])[0]).get("message") or {}
    tool_calls = [
        {"name": tc.get("function", {}).get("name", ""),
         "args": json.loads(tc.get("function", {}).get("arguments", "{}")) if isinstance(tc.get("function", {}).get("arguments"), str) else tc.get("function", {}).get("arguments", {}),
         "signature": tc.get("id") or tc.get("thoughtSignature")}
        for tc in (msg.get("tool_calls") or [])
    ]
    usage = data.get("usage") or {}
    return {
        "text": msg.get("content") or "",
        "tool_calls": tool_calls,
        "usage": {"input": usage.get("prompt_tokens", 0), "output": usage.get("completion_tokens", 0)},
    }
