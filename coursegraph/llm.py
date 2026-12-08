"""Chat model access, with an on-disk response cache.

Two providers are supported and the model name picks between them: a name of the
form "organisation/model" goes to NVIDIA's hosted API, any other name goes to the
Anthropic API. RAG and baseline always use the same model, so the comparison holds
whichever one is configured.

The cache serves two purposes named in our reflection report: it keeps evaluation
runs repeatable and inside rate limits, and it means a question that has been
asked once still answers if the external service is slow or down during a demo.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from coursegraph import config


class MissingAPIKey(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    model: str              # the model that served the request, as reported by the API
    stop_reason: str
    input_tokens: int
    output_tokens: int


def is_api_model(model: str) -> bool:
    return "/" not in model


def available_models() -> dict[str, str]:
    """The models in config.MODELS whose API key is set, with their display names."""
    usable = {m: name for m, name in config.MODELS.items()
              if (config.ANTHROPIC_API_KEY if is_api_model(m) else config.NVIDIA_API_KEY)}
    return usable or {config.CHAT_MODEL: config.CHAT_MODEL}


def model_name(model: str) -> str:
    return config.MODELS.get(model, model)


def to_messages(system: str, history: list[dict], user: str) -> list[BaseMessage]:
    """Build a message list from a system prompt, prior turns and the new user turn.

    `history` is a list of {"role": "user" | "assistant", "content": str}.
    """
    msgs: list[BaseMessage] = [SystemMessage(content=system)]
    for turn in history:
        cls = HumanMessage if turn["role"] == "user" else AIMessage
        msgs.append(cls(content=turn["content"]))
    msgs.append(HumanMessage(content=user))
    return msgs


# --- Anthropic ----------------------------------------------------------------

@lru_cache(maxsize=1)
def _anthropic_client():
    if not config.ANTHROPIC_API_KEY:
        raise MissingAPIKey(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and paste a key "
            "from the Anthropic Console (https://console.anthropic.com)."
        )
    import anthropic

    return anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)


def _api_request(model: str, messages: list[BaseMessage]) -> dict:
    """The arguments for one API-model call. The app and the evaluation both build their calls here."""
    # No temperature: the API model rejects non-default sampling settings.
    return {
        "model": model,
        "max_tokens": config.API_MAX_TOKENS,
        "output_config": {"effort": config.API_EFFORT},
        "system": "\n\n".join(m.content for m in messages if m.type == "system"),
        "messages": [
            {"role": "user" if m.type == "human" else "assistant", "content": m.content}
            for m in messages
            if m.type != "system"
        ],
    }


def _stream_api(model: str, messages: list[BaseMessage]) -> Iterator[str]:
    import anthropic

    try:
        # The SDK retries rate limits and server errors itself.
        with _anthropic_client().messages.stream(**_api_request(model, messages)) as stream:
            yield from stream.text_stream
            final = stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise MissingAPIKey("The Anthropic API rejected ANTHROPIC_API_KEY. Check the key in .env.") from exc
    if final.stop_reason == "refusal":
        raise RuntimeError("The model declined to answer this question.")


def _complete_api(model: str, messages: list[BaseMessage]) -> Completion:
    response = _anthropic_client().with_options(timeout=180.0).messages.create(**_api_request(model, messages))
    return Completion(
        text="".join(block.text for block in response.content if block.type == "text"),
        model=response.model,
        stop_reason=response.stop_reason,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


# --- NVIDIA -------------------------------------------------------------------

@lru_cache(maxsize=4)
def _nvidia_client(model: str):
    if not config.NVIDIA_API_KEY:
        raise MissingAPIKey(
            "NVIDIA_API_KEY is not set. Copy .env.example to .env and paste a key "
            "from https://build.nvidia.com."
        )
    from langchain_nvidia_ai_endpoints import ChatNVIDIA

    return ChatNVIDIA(
        model=model,
        api_key=config.NVIDIA_API_KEY,
        base_url=config.NVIDIA_BASE_URL,
        temperature=config.TEMPERATURE,
        max_completion_tokens=config.MAX_TOKENS,
    )


def _nvidia_request(model: str, messages: list[BaseMessage], stream: bool) -> dict:
    roles = {"system": "system", "human": "user", "ai": "assistant"}
    return {
        "model": model,
        "messages": [{"role": roles[m.type], "content": m.content} for m in _for_model(model, messages)],
        "temperature": config.TEMPERATURE,
        "max_tokens": config.MAX_TOKENS,
        "stream": stream,
        **NVIDIA_EXTRA.get(model, {}),
    }


def _nvidia_post(payload: dict, stream: bool):
    """POST to NVIDIA's chat endpoint, waiting out the free tier's rate limit (HTTP 429)."""
    import requests

    if not config.NVIDIA_API_KEY:
        raise MissingAPIKey("NVIDIA_API_KEY is not set. Add it to .env (from https://build.nvidia.com).")
    headers = {"Authorization": f"Bearer {config.NVIDIA_API_KEY}",
               "Accept": "text/event-stream" if stream else "application/json"}
    for attempt in range(6):
        response = requests.post(f"{config.NVIDIA_BASE_URL}/chat/completions", json=payload,
                                 headers=headers, timeout=180, stream=stream)
        if response.status_code == 429 and attempt < 5:
            time.sleep(10 * (attempt + 1))
            continue
        if response.status_code in (401, 403):
            raise MissingAPIKey("NVIDIA rejected NVIDIA_API_KEY. Check the key in .env.")
        if not response.ok:
            raise RuntimeError(f"NVIDIA API error {response.status_code}: {response.text[:300]}")
        return response
    raise AssertionError("unreachable")


def stream_events(lines) -> Iterator[str]:
    """The text pieces in a server-sent event stream ("data: {...}" lines, ending "data: [DONE]")."""
    for raw in lines:
        line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        event = json.loads(data)
        for choice in event.get("choices", []):
            piece = (choice.get("delta") or {}).get("content")
            if piece:
                yield piece


def _stream_nvidia(model: str, messages: list[BaseMessage]) -> Iterator[str]:
    response = _nvidia_post(_nvidia_request(model, messages, stream=True), stream=True)
    yield from stream_events(response.iter_lines())


def _for_model(model: str, messages: list[BaseMessage]) -> list[BaseMessage]:
    """Gemma's chat format has no system role, so its instructions go at the top of the first user turn."""
    if "gemma" not in model or not messages or messages[0].type != "system":
        return messages
    system, rest = messages[0].content, list(messages[1:])
    first = next((i for i, m in enumerate(rest) if m.type == "human"), None)
    if first is None:
        return [HumanMessage(content=system)] + rest
    rest[first] = HumanMessage(content=f"{system}\n\n{rest[first].content}")
    return rest


# Extra request fields some models need. Nemotron 3.5 reasons before answering by default;
# switched off, it answers directly, like the other small models this is compared with.
NVIDIA_EXTRA = {
    "nvidia/nemotron-3.5-lightning-30b-a3b": {"chat_template_kwargs": {"enable_thinking": False}},
}


def _complete_nvidia(model: str, messages: list[BaseMessage]) -> Completion:
    """One reply from NVIDIA's OpenAI-compatible endpoint, called directly.

    The LangChain wrapper keeps its own table of model addresses, which can go out of
    date (it sent Gemma to an address that no longer exists), so this posts to the
    standard endpoint with the model's name.
    """
    body = _nvidia_post(_nvidia_request(model, messages, stream=False), stream=False).json()
    choice = body["choices"][0]
    usage = body.get("usage") or {}
    return Completion(
        text=choice["message"].get("content") or "",
        model=body.get("model", model),
        stop_reason={"length": "max_tokens"}.get(choice.get("finish_reason"), choice.get("finish_reason") or ""),
        input_tokens=usage.get("prompt_tokens", 0),
        output_tokens=usage.get("completion_tokens", 0),
    )


# --- shared entry points ------------------------------------------------------

def _cache_key(model: str, messages: list[BaseMessage]) -> str:
    settings = (
        {"max_tokens": config.API_MAX_TOKENS, "effort": config.API_EFFORT}
        if is_api_model(model)
        else {"temperature": config.TEMPERATURE, "max_tokens": config.MAX_TOKENS}
    )
    payload = json.dumps(
        {"model": model, **settings, "messages": [[m.type, m.content] for m in messages]},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def stream(messages: list[BaseMessage], model: str | None = None, use_cache: bool = True) -> Iterator[str]:
    """Yield the reply text as it is generated. A cached reply arrives as a single piece."""
    model = model or config.CHAT_MODEL
    cache_file = config.CACHE_DIR / f"{_cache_key(model, messages)}.json"
    if use_cache and cache_file.exists():
        yield json.loads(cache_file.read_text(encoding="utf-8"))["reply"]
        return

    pieces: list[str] = []
    source = _stream_api(model, messages) if is_api_model(model) else _stream_nvidia(model, messages)
    for piece in source:
        pieces.append(piece)
        yield piece

    if use_cache:
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(
            json.dumps({"model": model, "reply": "".join(pieces)}, ensure_ascii=False), encoding="utf-8"
        )


def complete(messages: list[BaseMessage], model: str | None = None) -> Completion:
    """One uncached reply with the details the evaluation records: tokens, model, stop reason."""
    model = model or config.CHAT_MODEL
    return _complete_api(model, messages) if is_api_model(model) else _complete_nvidia(model, messages)


def chat(messages: list[BaseMessage], model: str | None = None, use_cache: bool = True) -> str:
    """Send messages to the chat model and return the whole reply."""
    return "".join(stream(messages, model=model, use_cache=use_cache))
