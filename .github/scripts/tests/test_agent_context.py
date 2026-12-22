# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What a stranger can make an agent read."""

from __future__ import annotations

import agent_context as ac
import pytest

ARMED = "2026-12-01T12:00:00Z"


def note(who: str, at: str = "2026-12-01T10:00:00Z", edited: str | None = None) -> dict:
    return {"author": {"login": who}, "body": f"de {who}", "createdAt": at, "lastEditedAt": edited}


def thread(*comments: dict, author: str = "marin", edited: str | None = None) -> dict:
    return {**note(author, edited=edited), "title": "t", "comments": {"nodes": list(comments)}}


def test_only_the_author_and_the_maintainer_are_read():
    kept, left_out = ac.readable(
        thread(note("marin"), note("inconnu"), note("qdonnars")), "qdonnars", ARMED
    )
    assert [c["author"]["login"] for c in kept] == ["marin", "qdonnars"]
    assert left_out == 1


def test_what_comes_after_the_request_is_not_read():
    late = "2026-12-01T12:00:01Z"
    kept, _ = ac.readable(
        thread(note("marin", at=late), note("marin", edited=late)), "qdonnars", ARMED
    )
    assert kept == []


def test_an_issue_swapped_after_the_request_stops_the_run():
    with pytest.raises(SystemExit):
        ac.check_untouched(thread(edited="2026-12-01T12:00:01Z"), "qdonnars", ARMED)
    ac.check_untouched(thread(edited="2026-12-01T11:59:00Z"), "qdonnars", ARMED)


def test_images_are_recognised_by_content_and_host():
    assert ac.image_extension(b"\x89PNG\r\n\x1a\n0000") == "png"
    assert ac.image_extension(b"<html><head>") is None
    text = "![a](https://github.com/user-attachments/assets/1-2) ![b](https://evil.example/x.png)"
    assert ac.IMAGE_URL.findall(text) == ["https://github.com/user-attachments/assets/1-2"]
