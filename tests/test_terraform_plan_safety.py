"""Exercise the documented filters against a real local plan, without cloud access."""

import json
import os
import subprocess
from pathlib import Path

import pytest

GUIDE = Path(__file__).resolve().parents[1] / "docs/02_language_guides/terraform.md"
CANARY = "private-canary-471"
CONFIG = f"""
resource "terraform_data" "local" {{
  input = "{CANARY}"
}}

output "token" {{
  value     = "{CANARY}"
  sensitive = true
}}

output "internal_label" {{
  value = "{CANARY}"
}}
"""


def run_deployment(tmp_path, config):
    """Run the guide's Bash block with a local backend and isolated environment."""
    (tmp_path / "main.tf").write_text(config, encoding="utf-8")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "TMPDIR": str(scratch)}
    subprocess.run(
        ["terraform", "init", "-backend=false", "-input=false"],
        check=True,
        cwd=tmp_path,
        env=env,
        capture_output=True,
    )
    script = (
        GUIDE.read_text(encoding="utf-8")
        .split("```bash\n# protected-deploy.sh\n", 1)[1]
        .split("\n```", 1)[0]
    )
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert CANARY not in result.stdout + result.stderr
    assert not list(scratch.iterdir())
    return result


@pytest.mark.parametrize(
    "region, sensitive, expected",
    [
        ("us-east-1", False, {"deployment_region": "us-east-1"}),
        ("us-west-2", True, {}),
        (CANARY, False, {}),
        (None, False, {}),
    ],
)
def test_private_deployment(tmp_path, region, sensitive, expected):
    """Only approved fields survive projection and private files are removed."""
    config = CONFIG
    if region is not None:
        config += f"""
output "deployment_region" {{
  value     = "{region}"
  sensitive = {str(sensitive).lower()}
}}
"""
    run_deployment(tmp_path, config).check_returncode()
    assert json.loads((tmp_path / "plan-summary.json").read_text()) == {
        "create": 1,
        "update": 0,
        "delete": 0,
    }
    assert json.loads((tmp_path / "public-outputs.json").read_text()) == expected


def test_failed_plan(tmp_path):
    """A missing input must fail without publishing diagnostics or leftover files."""
    result = run_deployment(
        tmp_path, CONFIG + f'variable "{CANARY}" {{ type = string }}'
    )
    assert result.returncode != 0
    assert not list(tmp_path.glob("*.json"))
