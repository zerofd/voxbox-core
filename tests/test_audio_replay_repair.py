"""Regression tests for noisy short-command repair."""

from __future__ import annotations

from voxbox.brain.speech_repair import repair_short_command
from voxbox.brain.vocabulary_live import correct_transcript


def test_short_command_repair_maps_noisy_list_variants() -> None:
    cases = {
        "List note": "list notes",
        "Mist reminders.": "list reminders",
        "Missed timers.": "list timers",
        "Missed reminders": "list reminders",
        "Mister timers": "list timers",
        "list note please": "list notes",
        "what are my note": "list notes",
        "show my notes": "list notes",
    }
    for heard, expected in cases.items():
        assert repair_short_command(heard) == expected


def test_short_command_repair_leaves_real_requests_untouched() -> None:
    untouched = (
        "set a timer for five minutes",
        "remind me at 5 pm to call the library",
        "remember the parcel is with alex",
        "what time is it",
        "missed the bus",
        "list of notes",
        "start walking dictation",
        "what were we talking about",
    )
    for text in untouched:
        assert repair_short_command(text) == text


def test_transcript_correction_repairs_without_vocabulary() -> None:
    assert correct_transcript(None, "Mist reminders.") == "list reminders"
    assert correct_transcript(None, "set a timer for five minutes") == "set a timer for five minutes"
