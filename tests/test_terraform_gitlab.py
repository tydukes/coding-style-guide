"""Exercise the GitLab example with the guide's shell code and stubbed services."""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

GUIDE = Path(__file__).resolve().parents[1] / "docs/02_language_guides/terraform.md"
SECTION = GUIDE.read_text(encoding="utf-8").split("### GitLab CI Terraform Pipeline\n")[
    1
]
PIPELINE = yaml.safe_load(SECTION.split("```yaml\n")[1].split("```")[0])
BASE = PIPELINE[".terraform_base"]
DRIFT = PIPELINE["drift-detection"]
SUMMARY = PIPELINE["mr-summary"]


def run_shell(directory, script, **variables):
    """Run only extracted script fragments with an isolated environment."""
    return subprocess.run(
        ["bash", "-c", script],
        env={"PATH": os.environ["PATH"], "TMPDIR": str(directory), **variables},
        cwd=directory,
        capture_output=True,
        text=True,
    )


def test_protected_environments():
    pushes = PIPELINE["workflow"]["rules"][1]["if"]
    assert '"develop"' in pushes and "$CI_DEFAULT_BRANCH" in pushes
    assert BASE["tags"] == ["protected-terraform"]
    assert not {"cache", "artifacts"} & BASE.keys()
    for job in ("apply:dev", "apply:staging", "apply:prod", ".destroy_template"):
        (rule,) = PIPELINE[job]["rules"]
        assert rule["when"] == "manual"
        condition = rule["if"]
        assert '$CI_PIPELINE_SOURCE == "push"' in condition
        assert '$CI_COMMIT_REF_PROTECTED == "true"' in condition
        branch = "$CI_DEFAULT_BRANCH" if job == "apply:prod" else '"develop"'
        assert f"$CI_COMMIT_BRANCH == {branch}" in condition
    for job in ("validate", "mr-summary"):
        assert PIPELINE[job]["extends"] == ".terraform"
        assert "-backend=false" in str(PIPELINE[job]["script"])
        for config in (PIPELINE[job], PIPELINE[".terraform"]):
            assert not {"environment", "tags", "id_tokens", "secrets"} & config.keys()
    assert SUMMARY["rules"] == [{"if": '$CI_PIPELINE_SOURCE == "merge_request_event"'}]
    assert SUMMARY["artifacts"] == {
        "access": "developer",
        "reports": {"terraform": "plan-summary.json"},
        "expire_in": "1 day",
    }
    for job in (".apply_template", ".destroy_template", "drift-detection"):
        assert "artifacts" not in PIPELINE[job]


@pytest.mark.parametrize("status", [0, 1])
def test_mock_summary(tmp_path, status):
    changes = [
        {"change": {"actions": actions, "after": {"secret": "private-value"}}}
        for actions in (["delete", "create"], ["update"], ["no-op"])
    ]
    event = {"type": "test_plan", "test_plan": {"resource_changes": changes}}
    stub = 'terraform() { echo "$EVENT"; return "$STATUS"; }\n'
    result = run_shell(
        tmp_path,
        stub + SUMMARY["script"][-1],
        EVENT=json.dumps(event),
        STATUS=str(status),
    )
    assert result.returncode == status
    assert "private-value" not in result.stdout + result.stderr
    report = tmp_path / "plan-summary.json"
    if status:
        assert not report.exists()
        return
    assert json.loads(report.read_text()) == {
        "create": 1,
        "update": 1,
        "delete": 1,
    }


@pytest.mark.parametrize("environment", ["dev", "staging", "prod"])
@pytest.mark.parametrize(
    "plan_status,curl_status,expected", [(0, 0, 0), (1, 0, 1), (2, 0, 0), (2, 22, 22)]
)
def test_drift(tmp_path, environment, plan_status, curl_status, expected):
    assert DRIFT["parallel"]["matrix"] == [{"ENVIRONMENT": ["dev", "staging", "prod"]}]
    assert '$CI_PIPELINE_SOURCE == "schedule"' in DRIFT["rules"][0]["if"]
    stub = r"""
terraform() {
  if [ "$1" = init ]; then
    test "$TF_HTTP_ADDRESS" = "https://example.org/projects/11/terraform/state/$ENVIRONMENT"
    test "$TF_HTTP_LOCK_ADDRESS" = "$TF_HTTP_ADDRESS/lock"
    test "$TF_HTTP_UNLOCK_ADDRESS" = "$TF_HTTP_LOCK_ADDRESS"
    test "$TF_HTTP_LOCK_METHOD:$TF_HTTP_UNLOCK_METHOD" = POST:DELETE
    return 0
  fi
  [[ "$*" == *"-var-file=environments/$ENVIRONMENT.tfvars"* ]] || return 99
  echo 'private-value'
  return "$PLAN_STATUS"
}
curl() {
  [[ "$*" == *"PRIVATE-TOKEN: test-token"* ]] || return 98
  [[ "$*" == *"https://example.org/projects/22/issues"* ]] || return 97
  touch issue
  return "$CURL_STATUS"
}
"""
    script = stub + BASE["before_script"][-1] + "\n" + DRIFT["script"][0]
    result = run_shell(
        tmp_path,
        script,
        ENVIRONMENT=environment,
        TF_HTTP_USERNAME="bot",
        TF_HTTP_PASSWORD="example",
        STATE_PROJECT_ID="11",
        CI_PROJECT_ID="22",
        CI_API_V4_URL="https://example.org",
        CI_JOB_URL="https://example.org/job",
        DRIFT_ISSUE_TOKEN="test-token",
        PLAN_STATUS=str(plan_status),
        CURL_STATUS=str(curl_status),
    )
    assert result.returncode == expected, result.stderr
    assert "private-value" not in result.stdout + result.stderr
    assert (tmp_path / "issue").exists() == (plan_status == 2)
    assert not any(path.is_dir() for path in tmp_path.iterdir())
