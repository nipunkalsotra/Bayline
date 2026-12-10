"""Copy the frozen comparison cases from an already verified exposed primary package."""

import argparse
import hashlib
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    subset = json.loads(Path(__file__).with_name("comparison_subset.json").read_text())
    oracles = json.loads((args.primary / "action_oracle.json").read_text())["threads"]
    ids = subset["thread_ids"]
    payloads = {
        f"{kind}/{case_id}.json": (args.primary / kind / f"{case_id}.json").read_bytes()
        for case_id in ids
        for kind in ("threads", "labels")
    }
    selected_oracles = {"threads": {case_id: oracles[case_id] for case_id in ids}}
    payloads["action_oracle.json"] = (json.dumps(selected_oracles, indent=2, sort_keys=True) + "\n").encode()
    manifest = "".join(
        sorted(f"{hashlib.sha256(content).hexdigest()}  {path}\n" for path, content in payloads.items())
    )
    if hashlib.sha256(manifest.encode()).hexdigest() != subset["subset_manifest_sha256"]:
        raise ValueError("Primary case inputs differ from the frozen comparison subset")
    os.umask(0o077)
    args.out.mkdir(mode=0o700)
    for name, content in payloads.items():
        path = args.out / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
    (args.out / "SUBSET.sha256").write_text(manifest)


if __name__ == "__main__":
    main()
