from __future__ import annotations

import discord
import pytest

from src.presence import KINDS, StatusError, build_activity, validate
from src.repos.bot_status import SavedStatus


def test_every_kind_builds_the_matching_activity() -> None:
    expected = {
        "custom": discord.ActivityType.custom,
        "playing": discord.ActivityType.playing,
        "watching": discord.ActivityType.watching,
        "listening": discord.ActivityType.listening,
        "competing": discord.ActivityType.competing,
        "streaming": discord.ActivityType.streaming,
    }
    assert set(KINDS) == set(expected)
    for kind, activity_type in expected.items():
        url = "https://twitch.tv/someone" if kind == "streaming" else None
        activity = build_activity(validate(kind, "books", url))
        assert activity.type == activity_type
        assert activity.to_dict()["type"] == activity_type.value


def test_custom_status_shows_the_text_as_its_state() -> None:
    activity = build_activity(SavedStatus("custom", "Reading Dune"))
    assert isinstance(activity, discord.CustomActivity)
    assert activity.to_dict()["state"] == "Reading Dune"


def test_streaming_keeps_its_url() -> None:
    saved = validate("streaming", "live", " https://youtube.com/@x ")
    activity = build_activity(saved)
    assert isinstance(activity, discord.Streaming)
    assert activity.url == "https://youtube.com/@x"


def test_url_is_dropped_for_other_kinds() -> None:
    assert validate("playing", "chess", "https://twitch.tv/x").url is None


@pytest.mark.parametrize(
    ("kind", "text", "url"),
    [
        ("streaming", "live", None),
        ("streaming", "live", "twitch.tv/x"),
        ("streaming", "live", "javascript:alert(1)"),
        ("playing", "   ", None),
        ("playing", "x" * 129, None),
        ("dancing", "x", None),
    ],
)
def test_bad_requests_are_rejected(kind: str, text: str, url: str | None) -> None:
    with pytest.raises(StatusError):
        validate(kind, text, url)
