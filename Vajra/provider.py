import json
import os
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
from openai import APIStatusError, OpenAI, RateLimitError


def find_env_file() -> Optional[str]:
    """Find .env file in CWD, package root, or user home directory ~/.vajra/.env."""
    candidates = [
        os.path.join(os.getcwd(), ".env"),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
        os.path.join(os.path.expanduser("~"), ".vajra", ".env"),
        os.path.join(os.path.expanduser("~"), ".env"),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


# Load from the best discovered env file
_env_path = find_env_file()
if _env_path:
    load_dotenv(_env_path)
else:
    load_dotenv()

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "sarvam-105b")


def api_key() -> str:
    """Read API key from environment or .env, raising RuntimeError if unset."""
    for var in ("SARVAM_API_KEY","OPENAI_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "Vajra_API_KEY", "VAJRA_API_KEY"):
        if os.environ.get(var):
            return os.environ[var]
    env_file = find_env_file()
    if env_file and os.path.isfile(env_file):
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                for var in ("SARVAM_API_KEY","OPENAI_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "Vajra_API_KEY", "VAJRA_API_KEY"):
                    if line.strip().startswith(f"{var}="):
                        val = line.strip().split("=", 1)[1].strip().strip('"\'')
                        if val:
                            return val
    raise RuntimeError("No API key set: define SARVAM_API_KEY or OPENAI_API_KEY, GEMINI_API_KEY, or OPENROUTER_API_KEY in .env or environment.")


def base_url() -> Optional[str]:
    """Read base URL from environment or .env, normalizing any trailing chat/completions."""
    raw_url: Optional[str] = None
    for var in ("OPENAI_BASE_URL", "API_ROOT", "BASE_URL"):
        if os.environ.get(var):
            raw_url = os.environ[var]
            break

    if not raw_url:
        env_file = find_env_file()
        if env_file and os.path.isfile(env_file):
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    for var in ("OPENAI_BASE_URL", "API_ROOT", "BASE_URL"):
                        if line.strip().startswith(f"{var}="):
                            val = line.strip().split("=", 1)[1].strip().strip('"\'')
                            if val:
                                raw_url = val
                                break
                    if raw_url:
                        break

    if not raw_url:
        return None

    url = raw_url.strip()
    # Normalize: strip trailing /chat/completions if present since OpenAI SDK appends it automatically
    if url.endswith("/chat/completions"):
        url = url[:-len("/chat/completions")]
    elif url.endswith("/chat/completions/"):
        url = url[:-len("/chat/completions/")]

    return url.rstrip("/") + "/"


def is_google_provider() -> bool:
    """Check if active base URL or model points to Google / Gemini endpoint."""
    url = (base_url() or "").lower()
    model = (os.environ.get("Vajra_MODEL") or os.environ.get("DEFAULT_MODEL") or "").lower()
    return "generativelanguage.googleapis.com" in url or "google" in url or "gemini" in model


def get_client() -> OpenAI:
    """Instantiate an OpenAI-compatible client with configured key and base URL."""
    return OpenAI(
        api_key=api_key(),
        base_url=base_url(),
        timeout=600.0,
        max_retries=3,
    )


def _to_wire(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Map neutral format messages to OpenAI-compatible wire messages."""
    wire: List[Dict[str, Any]] = []
    call_ids: List[str] = []
    is_google = is_google_provider()

    for msg in messages:
        role = msg.get("role")
        if role == "user":
            wire.append({"role": "user", "content": msg.get("text", "")})
        elif role == "assistant":
            text = msg.get("text")
            entry: Dict[str, Any] = {
                "role": "assistant",
                "content": text or "",
            }

            if msg.get("tool_calls"):
                entry["tool_calls"] = []

                for tc in msg["tool_calls"]:
                    call_id = tc.get("signature") or f"call_{len(call_ids)}"
                    call_ids.append(call_id)

                    args = tc.get("args", {})
                    arg_str = (
                        json.dumps(args)
                        if isinstance(args, dict)
                        else str(args)
                    )

                    tool_call: Dict[str, Any] = {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": arg_str,
                        },
                    }

                    # Preserve Gemini thought_signature / extra_content across tool turns
                    if tc.get("extra_content"):
                        tool_call["extra_content"] = tc["extra_content"]
                    elif tc.get("thought_signature"):
                        tool_call["extra_content"] = {
                            "google": {
                                "thought_signature": tc["thought_signature"]
                            }
                        }
                    elif is_google:
                        # Fallback for Google thinking models when signature is missing (e.g. parallel calls or resumed sessions)
                        tool_call["extra_content"] = {
                            "google": {
                                "thought_signature": "skip_thought_signature_validator"
                            }
                        }

                    entry["tool_calls"].append(tool_call)

            wire.append(entry)
        elif role == "tool":
            tid = msg.get("signature") or (call_ids.pop(0) if call_ids else "call_0")
            wire.append({
                "role": "tool",
                "tool_call_id": tid,
                "name": msg.get("name", ""),
                "content": str(msg.get("text", "")),
            })
    return wire


def _execute_completion(
    client: OpenAI,
    model: str,
    wire_msgs: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
    max_tokens: Optional[int] = None,
    temperature: float = 0.4,
) -> Any:
    """Execute chat completion call via the OpenAI client."""
    kwargs: Dict[str, Any] = {
        "model": model,
        "messages": wire_msgs,
        "temperature": temperature,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    elif os.environ.get("MAX_TOKENS"):
        try:
            kwargs["max_tokens"] = int(os.environ["MAX_TOKENS"])
        except ValueError:
            pass

    if tools:
        kwargs["tools"] = [{"type": "function", "function": t.get("schema", t)} for t in tools]

    return client.chat.completions.create(**kwargs)


def complete(
    model: Optional[str] = None,
    system: str = "",
    messages: Optional[List[Dict[str, Any]]] = None,
    tools: Optional[List[Dict[str, Any]]] = None,
    max_tokens: Optional[int] = None,
    temperature: float = 0.4,
) -> Dict[str, Any]:
    """Execute one model turn and parse text, tool calls, and token usage."""
    active_model = model or os.environ.get("Vajra_MODEL") or os.environ.get("DEFAULT_MODEL") or DEFAULT_MODEL
    wire_msgs = ([{"role": "system", "content": system}] if system else []) + _to_wire(messages or [])
    client = get_client()

    try:
        response = _execute_completion(
            client=client,
            model=active_model,
            wire_msgs=wire_msgs,
            tools=tools,
            max_tokens=max_tokens,
            temperature=temperature,
        )
    except (RateLimitError, APIStatusError) as exc:
        status_code = getattr(exc, "status_code", 429)
        fallback = os.getenv("FALLBACK_MODEL")
        if status_code == 429 and fallback and active_model != fallback:
            response = _execute_completion(
                client=client,
                model=fallback,
                wire_msgs=wire_msgs,
                tools=tools,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        else:
            raise

    choice = (response.choices or [None])[0]
    msg = getattr(choice, "message", None)
    text = getattr(msg, "content", "") or ""

    tool_calls: List[Dict[str, Any]] = []
    raw_tool_calls = getattr(msg, "tool_calls", None) or []
    for tc in raw_tool_calls:
        fn = getattr(tc, "function", None)
        fn_name = getattr(fn, "name", "") if fn else ""
        raw_args = getattr(fn, "arguments", "{}") if fn else "{}"

        if isinstance(raw_args, str):
            try:
                fn_args = json.loads(raw_args)
            except Exception:
                fn_args = {"raw": raw_args}
        elif isinstance(raw_args, dict):
            fn_args = raw_args
        else:
            fn_args = {}

        # Signature fallback: tc.id or extra fields
        sig = getattr(tc, "id", None)
        if not sig and hasattr(tc, "model_extra") and tc.model_extra:
            sig = tc.model_extra.get("thoughtSignature") or tc.model_extra.get("id")

        # Extract Gemini thought signature and extra_content
        extra_content = getattr(tc, "extra_content", None)
        if extra_content is None and hasattr(tc, "model_dump"):
            dumped = tc.model_dump()
            extra_content = dumped.get("extra_content")

        thought_signature = None
        if isinstance(extra_content, dict):
            thought_signature = extra_content.get("google", {}).get("thought_signature") or extra_content.get("thought_signature")

        if not thought_signature and hasattr(tc, "model_extra") and tc.model_extra:
            extra = tc.model_extra.get("extra_content")
            if isinstance(extra, dict):
                thought_signature = extra.get("google", {}).get("thought_signature")
                if not extra_content:
                    extra_content = extra
            if not thought_signature:
                thought_signature = tc.model_extra.get("thought_signature") or tc.model_extra.get("thoughtSignature")

        tool_calls.append({
            "name": fn_name,
            "args": fn_args,
            "signature": sig or f"call_{len(tool_calls)}",
            "extra_content": extra_content,
            "thought_signature": thought_signature,
        })

    usage_obj = getattr(response, "usage", None)
    input_tokens = getattr(usage_obj, "prompt_tokens", 0) if usage_obj else 0
    output_tokens = getattr(usage_obj, "completion_tokens", 0) if usage_obj else 0

    return {
        "text": text,
        "tool_calls": tool_calls,
        "usage": {
            "input": input_tokens or 0,
            "output": output_tokens or 0,
        },
    }
