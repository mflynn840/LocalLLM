from dataclasses import dataclass

from services.openhands.fuzzy_stuck import (
    fuzzy_repetition,
    install_fuzzy_stuck_detection,
)


@dataclass
class ActionEvent:
    id: str
    source: str
    tool_name: str
    action: object


@dataclass
class ObservationEvent:
    source: str
    tool_name: str
    observation: object


class FakeDetector:
    action_observation_threshold = 3
    alternating_pattern_threshold = 6

    def __init__(self, events):
        self.events = events

    def _event_eq(self, left, right):
        return left == right

    def _is_stuck_repeating_action_observation(self, actions, observations):
        threshold = self.action_observation_threshold
        return (
            len(actions) >= threshold
            and len(observations) >= threshold
            and all(self._event_eq(actions[0], item) for item in actions[:threshold])
            and all(self._event_eq(observations[0], item) for item in observations[:threshold])
        )

    def _is_stuck_alternating_action_observation(self, _events):
        return False

    def _events_since_last_user_message(self):
        return self.events

    def _collect_actions_and_observations(self, events, max_needed):
        actions = [item for item in reversed(events) if isinstance(item, ActionEvent)][:max_needed]
        observations = [item for item in reversed(events) if isinstance(item, ObservationEvent)][:max_needed]
        return actions, observations

    def _invalid_calls_share_response(self, _actions):
        return False


install_fuzzy_stuck_detection(FakeDetector)


def test_normalizes_numbered_variants_and_matches_high_similarity():
    assert fuzzy_repetition(
        {"command": "unity capture ARRAY_DETAIL10"},
        {"command": "unity capture ARRAY_DETAIL11"},
    )
    assert fuzzy_repetition(
        "a long command that repeats the same structure with a changed field 10",
        "a long command that repeats the same structure with a changed field 17",
    )
    assert fuzzy_repetition(
        "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo sierra",
        "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo tango",
    )
    assert not fuzzy_repetition("git status --short", "unity editor playmode start")


def test_detects_numbered_action_and_repetitive_observation_and_nudges_once():
    events = []
    for index in range(10, 13):
        events.extend([
            ActionEvent(
                id=f"action-{index}",
                source="agent",
                tool_name="terminal",
                action={"command": f"unity command capture ARRAY_DETAIL{index}"},
            ),
            ObservationEvent(
                source="environment",
                tool_name="terminal",
                observation=(f"ARRAY_DETAIL{index}: " + "data(char) " * 60)[:600],
            ),
        ])

    detector = FakeDetector(events)
    nudge = detector.get_action_observation_nudge()
    assert nudge and "near-identical inputs" in nudge
    assert detector.get_action_observation_nudge() is None
    assert detector._is_stuck_repeating_action_observation(
        *detector._collect_actions_and_observations(events, 3)
    )


def test_repeated_task_polls_are_not_classified_as_action_observation_loops():
    events = []
    for index in range(3):
        events.extend([
            ActionEvent(
                id=f"poll-{index}",
                source="agent",
                tool_name="task_poll",
                action={"task_ids": ["task-1"], "wait_seconds": 30},
            ),
            ObservationEvent(
                source="environment",
                tool_name="task_poll",
                observation={"status": "running", "task_id": "task-1"},
            ),
        ])

    detector = FakeDetector(events)
    actions, observations = detector._collect_actions_and_observations(events, 3)
    assert not detector._is_stuck_repeating_action_observation(actions, observations)
    assert detector.get_action_observation_nudge() is None
