"""Freeze a checkout without staging it, and record the evaluation and build inputs."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def runtime_file(path):
    parts = path.parts
    if parts[0] in {"agent", "schema", "deploy", "mock-tools"}:
        return "tests" not in parts
    if parts[0] == "web":
        return len(parts) > 1 and parts[1] not in {"e2e", "tests"}
    if len(parts) == 1:
        return (
            path.suffix in {".yml", ".yaml", ".lock", ".toml", ".json"}
            or "Docker" in path.name
            or path.name in {".dockerignore", "README.md"}
        )
    return str(path) in {
        "eval/run_dev.py",
        "eval/score.py",
        "eval/requirements.txt",
    }


def freeze(repo, dest):
    dest.mkdir(mode=0o700)
    snapshot = dest / "source"
    snapshot.mkdir()
    candidates = sorted(
        {
            Path(raw)
            for raw in git(repo, "ls-files", "-co", "--exclude-standard", "-z").decode().split("\0")
            if raw
        }
    )
    files = {}
    for path in candidates:
        source = repo / path
        if not source.is_file():
            continue
        target = snapshot / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if runtime_file(path):
            files[str(path)] = digest(target)
    manifest = dest / "runtime.sha256"
    manifest.write_text("".join(f"{checksum}  {path}\n" for path, checksum in sorted(files.items())))
    diff = git(repo, "diff", "HEAD", "--binary")
    (dest / "working-tree.patch").write_bytes(diff)
    document = {
        "git_head": git(repo, "rev-parse", "HEAD").decode().strip(),
        "branch": git(repo, "branch", "--show-current").decode().strip(),
        "working_tree_diff_sha256": hashlib.sha256(diff).hexdigest(),
        "source_manifest_sha256": digest(manifest),
        "source_files": files,
        "contract_documents": {
            filename: digest(snapshot / filename) for filename in ("BRIEF.md", "STARTER_README.md")
        },
    }
    (dest / "manifest.json").write_text(json.dumps(document, indent=2) + "\n")
    for path in sorted(snapshot.rglob("*"), reverse=True):
        path.chmod(0o500 if path.is_dir() else 0o400)
    snapshot.chmod(0o500)
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = freeze(args.repo.resolve(), args.out.resolve())
    print(result["source_manifest_sha256"])


if __name__ == "__main__":
    main()
