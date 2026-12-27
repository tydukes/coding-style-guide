"""Extract and validate the Terraform guide's runnable examples."""

import subprocess
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_code_ratio import analyze_markdown_file

MARKER = "# runnable:"
GUIDE = Path(__file__).resolve().parents[1] / "docs/02_language_guides/terraform.md"
# Keep this list explicit so deleting or misspelling a marker cannot skip a check.
FILES = {
    "vpc-network/main.tf",
    "vpc-network/vpc_validation.tftest.hcl",
    "vpc-network/variables.tf",
    "vpc-network/outputs.tf",
    "validation/variables.tf",
}


def hcl_blocks(markdown: str) -> Iterator[list[str]]:
    """Yield closed HCL blocks, rejecting misplaced markers and Python metadata."""
    start = None
    lines = markdown.splitlines(keepends=True)
    for index, line in enumerate(lines):
        fence = line.strip()
        if start is None:
            if fence == "```hcl":
                start = index + 1
            elif line.startswith(MARKER):
                raise ValueError(f"{GUIDE}:{index + 1}: expected an HCL fence")
            continue

        if fence == '"""':
            raise ValueError(f"{GUIDE}:{index + 1}: use HCL comments for metadata")
        if not fence.startswith("```"):
            continue
        if fence != "```":
            raise ValueError(f"{GUIDE}:{start}: missing closing fence")
        yield lines[start:index]
        start = None

    if start is not None:
        raise ValueError(f"{GUIDE}:{start}: missing closing fence")


def extract_examples(markdown: str) -> dict[str, str]:
    """Collect each required file exactly once."""
    files = {}
    for block in hcl_blocks(markdown):
        if not block or not block[0].startswith(MARKER):
            continue
        name = block[0].removeprefix(MARKER).strip()
        if name not in FILES or name in files:
            raise ValueError(f"Unexpected or duplicate example: {name}")
        if not any(row.strip() and not row.lstrip().startswith("#") for row in block):
            raise ValueError(f"{name}: empty example")
        files[name] = "".join(block)

    if missing := FILES - files.keys():
        raise ValueError(f"Missing runnable files: {sorted(missing)}")
    return files


def main() -> None:
    """Verify each module without configuring a backend or deploying resources."""
    files = extract_examples(GUIDE.read_text(encoding="utf-8"))
    _, _, ratio = analyze_markdown_file(GUIDE)
    print(f"Terraform code-to-text ratio: {ratio:.2f}")
    if ratio < 3:
        raise SystemExit("Terraform guide must meet the 3:1 code-to-text ratio")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(content, encoding="utf-8")

        for module in sorted(root.iterdir()):
            print(f"Checking {module.name}", flush=True)
            for args in (
                ["fmt", "-check", "-diff"],
                ["init", "-backend=false", "-input=false"],
                ["validate"],
            ):
                subprocess.run(["terraform", *args], cwd=module, check=True)
            if module.name == "vpc-network":
                subprocess.run(
                    ["terraform", "test", "-filter=vpc_validation.tftest.hcl"],
                    cwd=module,
                    check=True,
                )


if __name__ == "__main__":
    main()
