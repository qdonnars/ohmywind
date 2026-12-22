# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The ``ohmywind-skipper`` skill, as the server serves it and as a zip.

A host loads a skill only when its digest, its size and its frontmatter match
what the server announced, so these tests go through the SDK's own client,
which checks all three, rather than read the file on disk.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from mcp.client import Client
from mcp.extensions.skills.client import SkillsClientExtension

from openwind_mcp_core import build_server
from openwind_mcp_core.server import PLAN_UI_RESOURCE_URI
from openwind_mcp_core.skill import SKILL_NAME, SKILLS_DIR, skill_zip_bytes

SKILL_URI = f"skill://{SKILL_NAME}/SKILL.md"
SOURCE = SKILLS_DIR / SKILL_NAME / "SKILL.md"

# Named by the skill with "when it exists": it ships in a later version.
NOT_YET = {"check_passage"}


@pytest.fixture
def server():
    return build_server(adapter=object())


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_a_client_of_the_extension_loads_the_skill(server, mode: str) -> None:
    async with Client(server, mode=mode, extensions=[SkillsClientExtension()]) as client:
        skills = client.extension(SkillsClientExtension)
        (skill,) = (await skills.list_skills()).skills
        assert skill.uri == SKILL_URI
        assert skill.frontmatter["name"] == SKILL_NAME
        assert skill.frontmatter["description"].startswith("Prepares a sailing trip")
        # Raises when the digest, the size or the frontmatter disagree.
        file = await skills.read_file(skill, SKILL_URI)
        assert file.content == SOURCE.read_bytes()


async def test_a_client_without_the_extension_keeps_its_tools_and_widget(server) -> None:
    """To such a client the skill is one more resource in a list, no more."""
    async with Client(server, mode="legacy") as client:
        assert len((await client.list_tools()).tools) >= 5
        uris = {r.uri for r in (await client.list_resources()).resources}
        assert {PLAN_UI_RESOURCE_URI, SKILL_URI} <= uris
        assert (await client.read_resource(PLAN_UI_RESOURCE_URI)).contents


async def test_the_skill_names_only_what_the_tools_accept(server) -> None:
    text = SOURCE.read_text(encoding="utf-8")
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", text))
    arguments = set(tools["plan_passage"].input_schema["properties"])
    assert named - tools.keys() - arguments == NOT_YET - tools.keys()
    assert "Call `check_passage` when it exists" in text


def test_the_skill_carries_no_em_dash() -> None:
    assert "\u2014" not in SOURCE.read_text(encoding="utf-8")


def test_the_zip_holds_the_same_file_and_nothing_else() -> None:
    with zipfile.ZipFile(io.BytesIO(skill_zip_bytes())) as archive:
        assert archive.namelist() == [f"{SKILL_NAME}/SKILL.md"]
        assert archive.read(f"{SKILL_NAME}/SKILL.md") == SOURCE.read_bytes()
        # Fixed, or two builds of the same skill would differ.
        assert archive.infolist()[0].date_time == (1980, 1, 1, 0, 0, 0)


def test_the_script_writes_those_bytes(tmp_path: Path) -> None:
    script = Path(__file__).parents[1] / "scripts" / "build_skill_zip.py"
    target = tmp_path / "skill.zip"
    subprocess.run([sys.executable, str(script), str(target)], check=True, capture_output=True)
    assert target.read_bytes() == skill_zip_bytes()
