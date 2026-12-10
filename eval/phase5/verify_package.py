"""Verify and unpack an explicitly supplied, independently sealed benchmark."""

import argparse
import subprocess
import sys
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath

from freeze import digest

TOP_LEVEL = {"PACKAGE.sha256", "PUBLIC_CONTRACT.sha256", "README.md", "validate_dataset.py"}


def verify_manifest(root, manifest):
    for entry in (root / manifest).read_text().splitlines():
        _, name = entry.split("  ", 1)
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or not (root / path).is_file():
            raise ValueError(f"Unsafe or missing manifest entry {name!r}")
    subprocess.run(["sha256sum", "--strict", "-c", manifest], cwd=root, check=True)


def verify(archive, checksum, destination, split, candidate):
    actual = digest(archive)
    if actual != checksum.lower():
        raise ValueError(f"Archive checksum mismatch. Observed {actual}")
    counts = Counter()
    names = set()
    with tarfile.open(archive, mode="r:gz") as bundle:
        members = bundle.getmembers()
        for member in members:
            path = PurePosixPath(member.name)
            if not (
                str(path) == member.name
                and not path.is_absolute()
                and path.parts
                and ".." not in path.parts
                and member.name not in names
                and (member.isfile() or member.isdir())
                and (member.name in TOP_LEVEL or path.parts[0] in {split, "public_contract"})
            ):
                raise ValueError(f"Unsafe or unexpected archive entry {member.name!r}")
            names.add(member.name)
            if member.isfile():
                counts[str(path.parent)] += 1
        destination.mkdir(mode=0o700)
        bundle.extractall(destination, filter="data")
    print(f"SHA-256 {actual}", flush=True)
    print(dict(sorted(counts.items())), flush=True)
    for root, manifest in (
        (destination, "PACKAGE.sha256"),
        (destination, "PUBLIC_CONTRACT.sha256"),
        (destination / split, "MANIFEST.sha256"),
    ):
        verify_manifest(root, manifest)
    contracts = destination / "public_contract"
    for source in sorted(p for p in contracts.rglob("*") if p.is_file()):
        relative = source.relative_to(contracts)
        if source.read_bytes() != (candidate / relative).read_bytes():
            raise ValueError(f"Packaged contract differs for {relative}")
        print(f"Byte-identical public contract {relative}")
    subprocess.run(
        [sys.executable, "validate_dataset.py", "--dataset", split, "--contracts", "public_contract"],
        cwd=destination,
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--split", choices=["primary", "reserve"], required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    verify(args.archive.resolve(), args.sha256, args.out.resolve(), args.split, args.candidate.resolve())


if __name__ == "__main__":
    main()
