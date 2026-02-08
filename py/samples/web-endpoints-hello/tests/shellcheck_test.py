# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# SPDX-License-Identifier: Apache-2.0

"""Shellcheck integration test for all shell scripts in the sample.

Runs ``shellcheck -x`` on every ``.sh`` file in the project root and
``scripts/`` directory. Skips gracefully if shellcheck is not installed.

Run with::

    cd py/samples/web-endpoints-hello
    uv run pytest tests/shellcheck_test.py -v
"""

import shutil
import subprocess  # noqa: S404 - used to invoke shellcheck on trusted local scripts
from pathlib import Path

import pytest

SAMPLE_ROOT = Path(__file__).resolve().parent.parent

_SCRIPT_DIRS = [
    SAMPLE_ROOT,
    SAMPLE_ROOT / "scripts",
]


def _collect_shell_scripts() -> list[Path]:
    """Collect all .sh files from the sample root and scripts/ directory."""
    scripts: list[Path] = []
    for directory in _SCRIPT_DIRS:
        if directory.is_dir():
            scripts.extend(sorted(directory.glob("*.sh")))
    return scripts


SHELL_SCRIPTS = _collect_shell_scripts()
SHELLCHECK = shutil.which("shellcheck")


@pytest.mark.skipif(SHELLCHECK is None, reason="shellcheck not installed")
@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=[s.name for s in SHELL_SCRIPTS])
def test_shellcheck(script: Path) -> None:
    """Each shell script passes shellcheck with no warnings."""
    result = subprocess.run(  # noqa: S603 - trusted input: shellcheck binary + local script paths  # ty: ignore[no-matching-overload]  # type: ignore[reportCallIssue]
        [SHELLCHECK, "-x", str(script)],  # type: ignore[reportArgumentType]
        capture_output=True,
        text=True,
        cwd=str(SAMPLE_ROOT),
    )
    assert result.returncode == 0, f"shellcheck failed for {script.name}:\n{result.stdout}\n{result.stderr}"  # noqa: S101
