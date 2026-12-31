"""One gateway for every model call: two slots, a privacy switch and a call log."""

import json
import os
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime
from operator import itemgetter
from pathlib import Path
from typing import Any, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from moi_brain.config import CLOUD_FEATURES, Settings, Slot
from moi_brain.vectors import normalized

SlotName = Literal["fast", "smart", "vision"]
ModelType = TypeVar("ModelType", bound=BaseModel)
TIMEOUT_SECONDS = 180.0
# Embedding runs while items are stored, so a model that hangs must not hold reading up for long.
EMBED_TIMEOUT_SECONDS = 20.0
MAX_ERROR_FEEDBACK = 1500


class LlmError(Exception):
    """A model call failed or returned something unusable."""


class RateLimited(LlmError):
    """The model's provider is taking no more calls for now: a limit of the account is used up."""


class InvalidReply(LlmError):
    """The model answered, twice, with something that is not the JSON asked for."""


class PrivacyBlocked(LlmError):
    """The call carries your content but its slot is hosted and the privacy switch is off."""


def strip_fence(content: str) -> str:
    """Remove a surrounding Markdown code fence if the model added one."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def json_object_text(content: str) -> str:
    """The outermost JSON object in a reply, tolerating prose around it."""
    text = strip_fence(content)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


# Work nobody is waiting on: while a provider's limit holds, it is not sent at all, so what is left of the limit goes
# to what you ask for yourself.
BACKGROUND_TASKS = ("tag", "mentions", "summarize", "update", "write")
# A refusal that names no time holds background work back this long; a named time is believed, however far off.
LIMIT_SECONDS = 60.0
MAX_PROVIDER_WORDS = 240
TRACKING = re.compile(r"\?utm_\S*")


def provider_words(response: httpx.Response) -> tuple[str, dict[str, Any]]:
    """What a provider said when it refused a call, in its own words, with the details it sent along."""
    try:
        body = response.json()
    except ValueError:
        body = {}
    error = body.get("error") if isinstance(body, dict) else None
    details = error if isinstance(error, dict) else {"message": str(error or "")}
    return TRACKING.sub("", str(details.get("message") or response.reason_phrase or "")).strip()[:MAX_PROVIDER_WORDS], details


def limit_lifts(response: httpx.Response, details: dict[str, Any], now: float) -> float:
    """When a provider that refused a call for its limit takes calls again, in epoch seconds. Providers say it as
    Retry-After or X-RateLimit-Reset: seconds from now, or a moment in seconds or milliseconds."""
    metadata = details.get("metadata") if isinstance(details.get("metadata"), dict) else {}
    sent = metadata.get("headers") if isinstance(metadata.get("headers"), dict) else {}
    stated = {str(name).lower(): value for name, value in [*sent.items(), *response.headers.items()]}
    for name in ("retry-after", "x-ratelimit-reset"):
        try:
            number = float(stated[name])
        except (KeyError, TypeError, ValueError):
            continue
        if number > 1e11:
            return number / 1000
        return number if number > 1e9 else now + number
    return now + LIMIT_SECONDS


def clock_words(moment: float) -> str:
    """A time of day as you would say it here: 16:00, with the day when it is not today."""
    local = datetime.fromtimestamp(moment).astimezone()
    return f"{local:%H:%M}" if local.date() == datetime.now().astimezone().date() else f"{local:%a %H:%M}"


# The call log keeps one older file beside it, so it never grows past about twice this.
MAX_LOG_BYTES = 5_000_000


def readable_line(line: str) -> dict[str, Any] | None:
    """One log line, or None for a line cut short by a crash."""
    try:
        return json.loads(line)
    except ValueError:
        return None


class Gateway:
    def __init__(self, settings: Settings, log_path: Path, http: httpx.Client):
        self.settings = settings
        self.log_path = log_path
        self.http = http
        self.log_lock = threading.Lock()
        # What this thread's model calls have cost so far, for budgets such as an agent run's.
        self.costs = threading.local()
        # An agent run you let a hosted model read item text for: only its own thread may.
        self.cloud_run = threading.local()
        # Per provider and model whose limit is used up: when it lifts and what to tell you meanwhile.
        self.limited: dict[str, tuple[float, str]] = {}

    def slot(self, slot_name: SlotName) -> Slot:
        slot = getattr(self.settings, slot_name)
        if slot is None:
            raise LlmError(f"no {slot_name} model is set up")
        return slot

    def complete(
        self,
        slot_name: SlotName,
        task: str,
        messages: list[dict[str, Any]],
        contains_user_content: bool,
        json_mode: bool = False,
    ) -> str:
        slot = self.slot(slot_name)
        if self.settings.local_only and not slot.is_local:
            raise PrivacyBlocked(f"openMoi is in local only mode and the {slot_name} slot is a hosted model; start a local model or say /model privacy hybrid")
        if contains_user_content and not slot.is_local and not self.content_allowed(task):
            raise PrivacyBlocked(
                f"{task} needs your content but the {slot_name} slot is a hosted model; "
                "start a local model, or allow it with /model privacy cloud (or cloud for one feature)"
            )
        limit_key = f"{slot.base_url} {slot.model}"
        held = self.limited.get(limit_key)
        if held and task in BACKGROUND_TASKS and time.time() < held[0]:
            raise RateLimited(held[1])
        payload: dict[str, Any] = {**slot.extra, "model": slot.model, "messages": messages, "temperature": 0.2}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"x-moi-task": task}
        if slot.api_key_env:
            headers["authorization"] = f"Bearer {os.environ.get(slot.api_key_env, '')}"
        try:
            response = self.http.post(
                f"{slot.base_url.rstrip('/')}/chat/completions", json=payload, headers=headers, timeout=TIMEOUT_SECONDS
            )
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except httpx.ConnectError as error:
            self.log(task, slot_name, slot, {}, contains_user_content, str(error))
            raise LlmError(f"nothing is listening at {slot.base_url} for the {slot_name} slot; is the model server (Ollama) running?") from error
        except httpx.HTTPStatusError as error:
            said, details = provider_words(error.response)
            self.log(task, slot_name, slot, {}, contains_user_content, f"{error.response.status_code} {said}")
            if error.response.status_code != 429:
                raise LlmError(f"{task} failed on the {slot_name} slot: {error.response.status_code} {said}") from error
            lifts = limit_lifts(error.response, details, time.time())
            message = f"its provider is taking no more calls until {clock_words(lifts)} ({said}). Wait until then, raise the limit with the provider, or link another model with /model"
            self.limited[limit_key] = (lifts, message)
            raise RateLimited(message) from error
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            self.log(task, slot_name, slot, {}, contains_user_content, str(error))
            raise LlmError(f"{task} failed on the {slot_name} slot: {error}") from error
        # An answer means the limit is not in the way any more (you waited, or raised it): background work goes on.
        self.limited.pop(limit_key, None)
        self.log(task, slot_name, slot, body.get("usage") or {}, contains_user_content, None)
        return content or ""

    def embed(self, task: str, texts: list[str]) -> list[list[float]] | None:
        """Vectors from the embedding slot, unit length, in the order given; None when there is no slot, it may not see
        your content, or it failed (the caller then uses hashed vectors)."""
        slot = self.settings.embed
        if slot is None or not texts or (not slot.is_local and (self.settings.local_only or not self.content_allowed(task))):
            return None
        headers = {"x-moi-task": task}
        if slot.api_key_env:
            headers["authorization"] = f"Bearer {os.environ.get(slot.api_key_env, '')}"
        try:
            response = self.http.post(f"{slot.base_url.rstrip('/')}/embeddings", json={"model": slot.model, "input": texts}, headers=headers, timeout=EMBED_TIMEOUT_SECONDS)
            response.raise_for_status()
            body = response.json()
            vectors = [entry["embedding"] for entry in sorted(body["data"], key=itemgetter("index"))]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            self.log(task, "embed", slot, {}, True, str(error))
            return None
        self.log(task, "embed", slot, body.get("usage") or {}, True, None)
        return [normalized([float(value) for value in vector]) for vector in vectors] if len(vectors) == len(texts) else None

    def complete_json(
        self,
        slot_name: SlotName,
        task: str,
        messages: list[dict[str, Any]],
        contains_user_content: bool,
        model_type: type[ModelType],
    ) -> ModelType:
        """A reply validated against model_type, with one retry that shows the model its mistake."""
        conversation = list(messages)
        error_text = ""
        for _ in range(2):
            content = self.complete(slot_name, task, conversation, contains_user_content, json_mode=True)
            try:
                return model_type.model_validate_json(json_object_text(content))
            except ValidationError as error:
                error_text = str(error)[:MAX_ERROR_FEEDBACK]
                conversation = [
                    *conversation,
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": f"That reply was invalid: {error_text}\nReply again with valid JSON only."},
                ]
        raise InvalidReply(f"{task} returned invalid JSON twice: {error_text}")

    def complete_text(
        self, slot_name: SlotName, task: str, messages: list[dict[str, str]], contains_user_content: bool
    ) -> str:
        return strip_fence(self.complete(slot_name, task, messages, contains_user_content))

    def log(
        self,
        task: str,
        slot_name: str,
        slot: Slot,
        usage: dict[str, Any],
        contains_user_content: bool,
        error: str | None,
    ) -> None:
        tokens_in = int(usage.get("prompt_tokens") or 0)
        tokens_out = int(usage.get("completion_tokens") or 0)
        cost = (tokens_in * slot.input_cost_per_million + tokens_out * slot.output_cost_per_million) / 1_000_000
        self.costs.total = getattr(self.costs, "total", 0.0) + cost
        line = {
            "ts": datetime.now(UTC).isoformat(),
            "task": task,
            "slot": slot_name,
            "model": slot.model,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost_usd": round(cost, 6),
            "contained_user_content": contains_user_content,
            "error": error,
        }
        with self.log_lock:
            if self.log_path.exists() and self.log_path.stat().st_size > MAX_LOG_BYTES:
                os.replace(self.log_path, self.log_path.with_name(f"{self.log_path.name}.1"))
            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(f"{json.dumps(line)}\n")

    def content_allowed(self, task: str) -> bool:
        """Whether item text may go to a hosted model for a task: cloud mode, a cloud feature you named, or an agent
        run you opted in, on its own thread."""
        named = {name for feature in self.settings.cloud_features for name in CLOUD_FEATURES.get(feature, ())}
        return self.settings.allow_content_to_hosted or task in named or bool(getattr(self.cloud_run, "on", False))

    def cloud_for_this_thread(self, on: bool) -> None:
        self.cloud_run.on = on

    def spent(self) -> float:
        """What this thread's model calls have cost so far, in dollars."""
        return getattr(self.costs, "total", 0.0)

    def recent_calls(self, limit: int = 20) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        with self.log_lock, self.log_path.open(encoding="utf-8") as handle:
            lines = deque(handle, maxlen=limit)
        return [call for call in (readable_line(line) for line in lines) if call is not None]
