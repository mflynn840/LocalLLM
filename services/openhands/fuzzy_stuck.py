"""Fuzzy repetition checks for OpenHands' action/observation stuck detector."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any


ANSI_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
COMMAND_SENTINEL = re.compile(r"__OH_COMMAND_FINISHED_[A-Za-z0-9_-]+__?")
NUMBER = re.compile(r"\d+")
WHITESPACE = re.compile(r"\s+")
TOKEN = re.compile(r"[\w]+|[^\w\s]", re.UNICODE)
TASK_POLL_TOOL_NAMES = frozenset({"task_poll"})
FUZZY_SIMILARITY_THRESHOLD = 0.90
FUZZY_ORDER_SIMILARITY_THRESHOLD = 0.80
MAX_COMPARISON_CHARS = 50_000


def _plain(value: Any) -> Any:
    """Convert SDK/Pydantic objects into a stable, bounded JSON-like value."""
    if hasattr(value, "model_dump"):
        try:
            value = value.model_dump(mode="json", exclude={"id", "action_id", "tool_call_id"})
        except (TypeError, ValueError):
            value = value.model_dump()
    elif hasattr(value, "model_dump_json"):
        try:
            value = json.loads(value.model_dump_json())
        except (TypeError, ValueError, json.JSONDecodeError):
            return str(value)[:MAX_COMPARISON_CHARS]

    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value[:1000]]
    if isinstance(value, str):
        text = ANSI_ESCAPE.sub("", value)
        text = COMMAND_SENTINEL.sub("<command-finished>", text)
        text = NUMBER.sub("<number>", text)
        text = WHITESPACE.sub(" ", text).strip()
        return text[:MAX_COMPARISON_CHARS]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return "<number>"
    return str(value)[:MAX_COMPARISON_CHARS]


def _canonical(value: Any) -> str:
    return json.dumps(_plain(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fuzzy_repetition(left: Any, right: Any, threshold: float = FUZZY_SIMILARITY_THRESHOLD) -> bool:
    """Match exact, number-shifted, or highly similar, similarly ordered content."""
    left_text = _canonical(left)
    right_text = _canonical(right)
    if left_text == right_text:
        return True
    if not left_text or not right_text:
        return False
    left_sequence = TOKEN.findall(left_text.casefold())
    right_sequence = TOKEN.findall(right_text.casefold())
    left_tokens = Counter(left_sequence)
    right_tokens = Counter(right_sequence)
    shared = sum((left_tokens & right_tokens).values())
    total = sum(left_tokens.values()) + sum(right_tokens.values())
    if total == 0 or (2 * shared / total) < threshold:
        return False

    # A bag-of-words score can confuse reordered commands with the same words.
    # Adjacent-token shingles retain ordering while staying linear-time on long,
    # repetitive terminal output where edit-distance comparison is expensive.
    left_bigrams = Counter(zip(left_sequence, left_sequence[1:]))
    right_bigrams = Counter(zip(right_sequence, right_sequence[1:]))
    ordered_total = sum(left_bigrams.values()) + sum(right_bigrams.values())
    if ordered_total == 0:
        return False
    ordered_shared = sum((left_bigrams & right_bigrams).values())
    return (2 * ordered_shared / ordered_total) >= FUZZY_ORDER_SIMILARITY_THRESHOLD


def _event_source(event: Any) -> Any:
    return getattr(event, "source", None)


def _action_content(event: Any) -> Any:
    action = getattr(event, "action", None)
    if action is not None:
        return action
    tool_call = getattr(event, "tool_call", None)
    if tool_call is not None:
        return getattr(tool_call, "arguments", tool_call)
    return None


def install_fuzzy_stuck_detection(detector_class: type) -> None:
    """Augment the SDK detector while retaining its stock exact checks."""
    if getattr(detector_class, "_localllm_fuzzy_detection_installed", False):
        return

    original_event_eq = detector_class._event_eq
    original_action_observation = detector_class._is_stuck_repeating_action_observation
    original_alternating = detector_class._is_stuck_alternating_action_observation

    def event_eq(self, event1, event2):
        if original_event_eq(self, event1, event2):
            return True
        if type(event1) is not type(event2):
            return False

        event_type = type(event1).__name__
        source_matches = _event_source(event1) == _event_source(event2)
        if not source_matches:
            return False

        if event_type == "ActionEvent":
            tool_name = getattr(event1, "tool_name", None)
            if tool_name != getattr(event2, "tool_name", None):
                return False
            # Polling is allowed to repeat while background work is running;
            # it must not be treated as a fuzzy command loop.
            if tool_name in TASK_POLL_TOOL_NAMES:
                return False
            return fuzzy_repetition(_action_content(event1), _action_content(event2))

        if event_type == "ObservationEvent":
            if getattr(event1, "tool_name", None) != getattr(event2, "tool_name", None):
                return False
            return fuzzy_repetition(
                getattr(event1, "observation", None),
                getattr(event2, "observation", None),
            )

        if event_type == "AgentErrorEvent":
            return fuzzy_repetition(
                getattr(event1, "error", None), getattr(event2, "error", None)
            )
        return False

    def action_observation(self, last_actions, last_observations):
        threshold = self.action_observation_threshold
        recent_actions = last_actions[:threshold]
        if (
            len(recent_actions) >= threshold
            and all(getattr(action, "tool_name", None) in TASK_POLL_TOOL_NAMES for action in recent_actions)
        ):
            return False
        return original_action_observation(self, last_actions, last_observations)

    def alternating(self, events):
        threshold = self.alternating_pattern_threshold
        recent_actions = [
            event for event in reversed(events)
            if type(event).__name__ == "ActionEvent"
        ][:threshold]
        if (
            len(recent_actions) >= threshold
            and all(getattr(action, "tool_name", None) in TASK_POLL_TOOL_NAMES for action in recent_actions)
        ):
            return False
        return original_alternating(self, events)

    detector_class._event_eq = event_eq
    detector_class._is_stuck_repeating_action_observation = action_observation
    detector_class._is_stuck_alternating_action_observation = alternating

    def action_observation_nudge(self):
        threshold = self.action_observation_threshold
        events = self._events_since_last_user_message()
        actions, observations = self._collect_actions_and_observations(events, threshold)
        if len(actions) < threshold or len(observations) < threshold:
            return None
        if self._invalid_calls_share_response(actions[:threshold]):
            return None
        if not self._is_stuck_repeating_action_observation(actions, observations):
            return None

        action = actions[0]
        event_id = getattr(action, "id", None)
        if event_id is None or event_id == getattr(
            self, "_last_nudged_action_observation_event_id", None
        ):
            return None
        self._last_nudged_action_observation_event_id = event_id
        tool_name = getattr(action, "tool_name", "tool")
        return (
            f"Your last {threshold} calls to `{tool_name}` used identical or near-identical inputs "
            "and produced essentially the same result, even if a number in the command changed. "
            "Stop repeating this pattern. Inspect a different source or choose a different method, "
            "and make one evidence-based change before trying this tool again."
        )

    detector_class.get_action_observation_nudge = action_observation_nudge
    detector_class._localllm_fuzzy_detection_installed = True

