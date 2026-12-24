# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The ``ohmywind-skipper`` skill: one ``SKILL.md``, two ways to hand it out.

The server serves it through the Skills extension of MCP
(``io.modelcontextprotocol/skills``), so an assistant that knows the extension
gets it with the connector and follows its updates. The others take it as a
zip, from ``skill_zip_bytes()``: ChatGPT inside a plug-in, Claude and Vibe by
hand. Both read ``skills/ohmywind-skipper/``, the only copy.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

SKILL_NAME = "ohmywind-skipper"
SKILLS_DIR = Path(__file__).parent / "skills"

# The oldest date a zip can carry. The content is what identifies a build, so
# the archive changes only when the skill does.
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def skill_zip_bytes() -> bytes:
    """The skill as a zip holding one ``ohmywind-skipper/`` folder.

    The same bytes on every machine: fixed dates and permissions, sorted
    names, and no compression, whose output depends on the zlib at hand.
    """
    root = SKILLS_DIR / SKILL_NAME
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            entry = zipfile.ZipInfo(path.relative_to(SKILLS_DIR).as_posix(), _ZIP_DATE)
            entry.create_system = 3  # Unix, or the permissions below mean nothing
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, path.read_bytes())
    return buffer.getvalue()
