# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The image installs exactly what ``uv.lock`` says, and nothing else.

The Space used to run ``pip install`` on open ranges: two builds of the same
commit could serve two sets of versions, and neither was the one the CI had
tested. It now installs with ``uv sync --frozen`` from this package's lockfile,
the file the CI installs from too.

What can still break is the chain between the three files edited apart: the
lockfile, the Dockerfile that reads it, and the sync workflow that ships both
to the Space. These tests hold the chain. That the lockfile follows the
``pyproject.toml`` of the vendored packages is checked by the CI
(``uv sync --locked``).
"""

from __future__ import annotations

import pathlib
import re
import tomllib

_HF_DIR = pathlib.Path(__file__).parents[1]
_DOCKERFILE = _HF_DIR / "Dockerfile"
_PYPROJECT = _HF_DIR / "pyproject.toml"
_LOCK = _HF_DIR / "uv.lock"
_WORKFLOW = _HF_DIR.parents[1] / ".github" / "workflows" / "sync-hf-space.yml"

# Vendored into the image by the sync workflow and built from there.
_LOCAL_PACKAGES = {"openwind-api", "openwind-mcp-core", "openwind-data"}


def _dockerfile() -> str:
    """The Dockerfile without its comments, continued lines joined."""
    lines = [x for x in _DOCKERFILE.read_text().splitlines() if not x.lstrip().startswith("#")]
    return "\n".join(lines).replace("\\\n", " ")


def _assembly_step() -> str:
    text = _WORKFLOW.read_text()
    match = re.search(r"- name: Assemble Space build context\n(.*?)\n      - name:", text, re.S)
    assert match, "the sync workflow no longer has its assembly step"
    return match.group(1)


def test_the_image_installs_from_the_lockfile() -> None:
    dockerfile = _dockerfile()
    assert re.search(r"^COPY .*\buv\.lock\b", dockerfile, re.M), "uv.lock is not in the image"
    syncs = re.findall(r"uv sync[^&\n]*", dockerfile)
    assert len(syncs) == 1, "one install, from the lockfile"
    assert "--frozen" in syncs[0]
    # The test tools stay out, and nothing points back at a source tree.
    assert "--no-dev" in syncs[0] and "--extra" not in syncs[0]
    assert "--no-editable" in syncs[0]


def test_nothing_else_is_installed_with_an_open_version() -> None:
    """``pip install`` is left for uv itself, at an exact version."""
    installs = re.findall(r"pip install ([^&\n]+)", _dockerfile())
    assert len(installs) == 1, installs
    assert re.fullmatch(r"uv==\d+\.\d+\.\d+", installs[0].strip()), installs


def test_the_build_tool_of_the_local_packages_is_pinned_too() -> None:
    """The lockfile does not cover build backends: a constraint does."""
    constraints = tomllib.loads(_PYPROJECT.read_text())["tool"]["uv"][
        "build-constraint-dependencies"
    ]
    assert any(re.fullmatch(r"hatchling==[\d.]+", c) for c in constraints), constraints


def test_the_sync_workflow_ships_the_lockfile() -> None:
    """It used to delete it, together with the pyproject it belongs to."""
    step = _assembly_step()
    for name in ("uv.lock", "pyproject.toml"):
        assert f'"$BUILD_DIR/{name}"' not in step, f"the workflow removes {name} from the Space"


def test_every_local_package_of_the_lock_is_vendored() -> None:
    """The lock names them by path (``../api``); the image must hold each one."""
    lock = tomllib.loads(_LOCK.read_text())
    local = {
        p["name"]: pathlib.PurePosixPath(p["source"]["editable"]).name
        for p in lock["package"]
        if "editable" in p["source"]
    }
    assert set(local) == _LOCAL_PACKAGES
    dockerfile, step = _dockerfile(), _assembly_step()
    for directory in local.values():
        assert f'"$BUILD_DIR/vendor/{directory}"' in step, (
            f"the sync workflow no longer vendorises {directory}, but the lock needs it"
        )
        assert re.search(rf"^COPY vendor/{directory} \S+/{directory}$", dockerfile, re.M), (
            f"{directory} is no longer copied into the image"
        )
