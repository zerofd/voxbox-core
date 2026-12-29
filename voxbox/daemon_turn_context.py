"""Conversation-history and speech-gate helpers that shape a turn."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from voxbox.daemon import VoxboxDaemon

logger = logging.getLogger(__name__)


def is_forget_command(transcript: str) -> bool:
    return transcript.lower().strip(" .!?") in {
        "forget this conversation",
        "clear this conversation",
        "start a new conversation",
    }


def forget_if_asked(daemon: VoxboxDaemon, transcript: str) -> None:
    if is_forget_command(transcript):
        daemon._history.clear()


def restore_history(daemon: VoxboxDaemon) -> None:
    _ = daemon


def persist_exchange(daemon: VoxboxDaemon, transcript: str, reply: str, is_local: bool) -> None:
    _ = (daemon, transcript, reply, is_local)


def gate_reply(
    daemon: VoxboxDaemon, reply_text: str, transcript: str
) -> tuple[str, list[dict[str, Any]]]:
    try:
        return daemon.components.speech_gate.gate(reply_text, user_text=transcript)
    except TypeError:
        return daemon.components.speech_gate.gate(reply_text)


def query_memory(daemon: VoxboxDaemon, transcript: str) -> list[Any]:
    if daemon.components.memory is None:
        return []
    try:
        return list(daemon.components.memory.search(transcript, limit=6))
    except (RuntimeError, ValueError, OSError) as exc:
        logger.debug("Memory search skipped for turn: %s", exc)
        return []
