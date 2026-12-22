# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Write the ``ohmywind-skipper`` skill as a zip, to import or attach by hand.

    uv run python scripts/build_skill_zip.py [ohmywind-skipper.zip]

Same content, same bytes: see ``openwind_mcp_core.skill``.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from openwind_mcp_core.skill import SKILL_NAME, skill_zip_bytes

if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else f"{SKILL_NAME}.zip")
    data = skill_zip_bytes()
    target.write_bytes(data)
    print(f"{target}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
