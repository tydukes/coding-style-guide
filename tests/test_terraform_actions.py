"""Exercise the GitHub Actions deployment example from the Terraform guide."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

GUIDE = Path(__file__).resolve().parents[1] / "docs/02_language_guides/terraform.md"
SECTION = "### GitHub Actions Terraform Workflow"


@pytest.fixture(scope="module")
def workflow():
    section = GUIDE.read_text(encoding="utf-8").split(SECTION, 1)[1]
    return yaml.safe_load(section.split("```yaml\n", 1)[1].split("```", 1)[0])


@pytest.mark.parametrize(
    "job,branch,environment",
    [
        ("apply-dev", "develop", "dev"),
        ("apply-prod", "main", "prod"),
        ("terratest", "main", "integration"),
    ],
)
def test_push_gates(workflow, job, branch, environment):
    jobs = workflow["jobs"]
    assert branch in workflow["on"]["push"]["branches"]
    assert (
        jobs[job]["if"]
        == f"github.event_name == 'push' && github.ref == 'refs/heads/{branch}'"
    )
    assert jobs[job]["environment"] == environment
    assert {"test", "security", "lint", "validate"} <= set(jobs[job]["needs"])
    if job.startswith("apply-"):
        assert jobs[job]["env"]["TARGET"] == environment
        assert ("terratest" in jobs[job]["needs"]) == (branch == "main")


def test_privileged_jobs(workflow):
    jobs = workflow["jobs"]
    assert workflow["permissions"] == {"contents": "read"}
    aws_jobs = {
        name
        for name, job in jobs.items()
        if job.get("permissions", {}).get("id-token") == "write"
    }
    assert aws_jobs == {"apply-dev", "apply-prod", "terratest", "drift-detection"}
    for name, job in jobs.items():
        for step in job["steps"]:
            if step.get("uses", "").startswith("aws-actions/"):
                assert name in aws_jobs
            if step.get("uses", "").startswith("actions/upload-artifact"):
                assert step["with"]["path"] in {"test-results.xml", "results.sarif"}
    assert jobs["publish-sarif"]["permissions"]["security-events"] == "write"
    tag = jobs["tag-release"]
    assert tag["needs"] == "apply-prod"
    assert tag["if"] == jobs["apply-prod"]["if"]
    assert tag["permissions"] == {"contents": "write"}


def test_comment_is_static(workflow, tmp_path):
    job = workflow["jobs"]["plan-comment"]
    assert job["permissions"] == {"pull-requests": "write"}
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository"
        in job["if"]
    )
    write, comment = job["steps"]
    subprocess.run(["bash", "-ec", write["run"]], cwd=tmp_path, check=True)
    assert "deferred" in (tmp_path / "plan.txt").read_text()
    assert "readFileSync('plan.txt'" in comment["with"]["script"]


def run_step(script, tmp_path, status):
    """Supply a fake CLI with a replacement, an update and private diagnostics."""
    stub = tmp_path / "terraform"
    stub.write_text("""#!/bin/bash
set -eu
echo 'private diagnostic' >&2
case "$1" in
  plan)
    [[ "$*" == *"-var-file=environments/$TARGET.tfvars"* ]]
    if [[ "$*" == *-detailed-exitcode* ]]; then
      [[ "$*" == *-refresh-only* ]]
      exit "$STATUS"
    fi
    echo private > "${3#-out=}"
    exit "$STATUS" ;;
  show)
    test -s "$3"
    echo '{"resource_changes":[{"change":{"actions":["delete","create"]}},
      {"change":{"actions":["update"]}}],"outputs":"private"}' ;;
  apply)
    test -s "$2"
    echo applied > applied
    echo private ;;
  *) exit 99 ;;
esac
""")
    stub.chmod(0o700)
    result = subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=tmp_path,
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "TMPDIR": str(tmp_path),
            "STATUS": str(status),
            "TARGET": "dev",
            "GITHUB_OUTPUT": str(tmp_path / "output"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        },
        capture_output=True,
        text=True,
    )
    assert "private" not in result.stdout + result.stderr
    assert result.returncode == (0 if status == 2 else status)


@pytest.mark.parametrize("status", [0, 1])
def test_private_apply(workflow, tmp_path, status):
    jobs = workflow["jobs"]
    assert jobs["apply-dev"]["steps"] == jobs["apply-prod"]["steps"]
    run_step(jobs["apply-dev"]["steps"][-1]["run"], tmp_path, status)
    assert not list(tmp_path.rglob("plan"))
    assert (tmp_path / "applied").exists() == (status == 0)
    if status == 0:
        assert (tmp_path / "summary").read_text() == "Create: 1, update: 1, delete: 1\n"


@pytest.mark.parametrize("status", [0, 1, 2, 42])
def test_drift(workflow, tmp_path, status):
    assert workflow["on"]["schedule"][0]["cron"]
    job = workflow["jobs"]["drift-detection"]
    assert (
        job["if"]
        == "github.event_name == 'schedule' && github.ref == 'refs/heads/main'"
    )
    assert job["strategy"]["fail-fast"] is False
    plan, report = job["steps"][-2:]
    assert report["if"] == "steps.plan.outputs.drift == 'true'"
    run_step(plan["run"], tmp_path, status)
    output = tmp_path / "output"
    if status in (0, 2):
        assert output.read_text().strip() == (
            "drift=true" if status == 2 else "drift=false"
        )
    else:
        assert not output.exists()
