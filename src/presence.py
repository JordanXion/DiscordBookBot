"""Turn a saved status into a Discord activity.

Kept apart from the command so the mapping can be tested without Discord.
"""

from __future__ import annotations

from urllib.parse import urlparse

import discord

from .repos.bot_status import SavedStatus

KINDS = ("custom", "playing", "watching", "listening", "competing", "streaming")

# Discord drops activity names and custom status text past 128 characters.
TEXT_LIMIT = 128

_ACTIVITY_TYPES = {
    "watching": discord.ActivityType.watching,
    "listening": discord.ActivityType.listening,
    "competing": discord.ActivityType.competing,
}


class StatusError(ValueError):
    """The requested status cannot be shown."""


def validate(kind: str, text: str, url: str | None = None) -> SavedStatus:
    """Normalize a /status set request, raising StatusError if it is unusable."""
    kind = kind.strip().lower()
    text = text.strip()
    url = (url or "").strip() or None
    if kind not in KINDS:
        raise StatusError(f"Unknown status type: {kind}")
    if not text:
        raise StatusError("Status text can't be empty.")
    if len(text) > TEXT_LIMIT:
        raise StatusError(f"Status text can be at most {TEXT_LIMIT} characters.")
    if kind != "streaming":
        # The URL only means something for streaming; do not store it otherwise.
        return SavedStatus(kind, text, None)
    if url is None:
        raise StatusError("Streaming needs a URL (Twitch or YouTube).")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise StatusError("The streaming URL must start with https://.")
    return SavedStatus(kind, text, url)


def build_activity(status: SavedStatus) -> discord.BaseActivity:
    if status.kind == "custom":
        return discord.CustomActivity(name=status.text)
    if status.kind == "playing":
        return discord.Game(name=status.text)
    if status.kind == "streaming":
        return discord.Streaming(name=status.text, url=status.url or "")
    if status.kind in _ACTIVITY_TYPES:
        return discord.Activity(type=_ACTIVITY_TYPES[status.kind], name=status.text)
    raise StatusError(f"Unknown status type: {status.kind}")
