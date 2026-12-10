import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import requests
from dotenv import dotenv_values
from freeze import digest


def now():
    return datetime.now(UTC).isoformat()


def save_checksums(path, files):
    path.write_text("".join(f"{digest(item)}  {item.relative_to(path.parent)}\n" for item in files))


def verify_snapshot(source, manifest):
    for line in manifest.read_text().splitlines():
        checksum, name = line.split("  ", 1)
        if digest(source / name) != checksum:
            raise ValueError(f"Snapshot checksum changed for {name}")


parser = argparse.ArgumentParser()
parser.add_argument("candidate", type=Path)
parser.add_argument("threads", type=Path)
parser.add_argument("labels", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--faults", action="store_true")
parser.add_argument("--provider-env", type=Path)
parser.add_argument("--manifest", type=Path, required=True)
parser.add_argument("--dataset-sha256", required=True)
args = parser.parse_args()
os.umask(0o077)
root = Path(__file__).resolve().parent
src, dest = args.candidate.resolve(), args.output.resolve()
verify_snapshot(src, args.manifest)
dest.mkdir(mode=0o700)
threads = args.threads.resolve()
labels = args.labels.resolve()
shutil.copytree(threads, dest / "inputs")
shutil.copyfile(args.manifest, dest / "runtime.sha256")
shutil.copyfile(src / "mock-tools/data/slots.json", dest / "slots-initial.json")
order = sorted(p.stem for p in threads.glob("*.json"))
env = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "SSL_CERT_FILE") if key in os.environ}
env["PYTHONDONTWRITEBYTECODE"] = "1"
env["PYTHONUNBUFFERED"] = "1"
key = str(dotenv_values(args.provider_env).get("LLM_API_KEY") or "") if args.provider_env else ""
if args.provider_env and not key:
    raise SystemExit("Authorized Groq key unavailable")
settings = {
    "started": now(),
    "manifest_sha256": digest(args.manifest),
    "dataset_sha256": args.dataset_sha256,
    "seed": args.seed,
    "concurrency": 1,
    "failure_rate": 0.15 if args.faults else 0,
    "min_delay_ms": 1000 if args.faults else 0,
    "max_delay_ms": 3000 if args.faults else 0,
    "provider": "groq" if key else "disabled",
    "model": "openai/gpt-oss-20b",
    "routing": "uncertainty",
    "request_timeout_s": 120,
    "order": order,
}
(dest / "run.json").write_text(json.dumps(settings, indent=2) + "\n")
children = []


def launch(mode, import_path, child_env):
    with socket.socket() as listener, (dest / f"{mode}.log").open("wb") as log:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        process = subprocess.Popen(
            [
                sys.executable,
                str(root / "capture_service.py"),
                mode,
                str(listener.fileno()),
                str(dest),
                str(import_path),
            ],
            env={**env, **child_env},
            cwd=src,
            stdout=log,
            stderr=subprocess.STDOUT,
            pass_fds=(listener.fileno(),),
        )
        children.append(process)
        return f"http://127.0.0.1:{listener.getsockname()[1]}"


completed = False
try:
    tools = launch(
        "tools",
        src / "mock-tools",
        {
            "SEED": str(args.seed),
            "FAILURE_RATE": str(settings["failure_rate"]),
            "MIN_DELAY_MS": str(settings["min_delay_ms"]),
            "MAX_DELAY_MS": str(settings["max_delay_ms"]),
        },
    )
    agent = launch(
        "agent",
        src,
        {
            "APP_PROFILE": "grading",
            "MOCK_TOOLS_URL": tools,
            "LLM_API_KEY": key,
            "LLM_PROVIDER": "groq",
            "LLM_MODEL": settings["model"],
            "LLM_ROUTING": settings["routing"],
        },
    )
    settings["agent_url"] = agent
    settings["tools_url"] = tools
    (dest / "run.json").write_text(json.dumps(settings, indent=2) + "\n")
    for url in (tools + "/health", agent + "/healthz"):
        for _ in range(150):
            assert all(process.poll() is None for process in children), "service exited"
            try:
                response = requests.get(url, timeout=1)
                if response.ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError(f"service unavailable: {url}")
    assert response.json()["mode"] == ("groq" if key else "rules-only")
    with (dest / "runner.log").open("wb") as log:
        subprocess.run(
            [
                sys.executable,
                str(src / "eval/run_dev.py"),
                "--agent",
                agent + "/process",
                "--tools",
                tools,
                "--threads",
                str(dest / "inputs"),
                "--out",
                str(dest / "outputs"),
            ],
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    response = requests.get(tools + "/admin/tickets", timeout=15)
    response.raise_for_status()
    (dest / "tickets.json").write_bytes(response.content)
    assert sorted(p.stem for p in (dest / "outputs").glob("*.json")) == order
    # Seal the measurement before reading expected labels.
    paths = sorted(
        p for p in dest.rglob("*") if p.is_file() and p.name not in {"tools.log", "agent.log", "run.json"}
    )
    save_checksums(dest / "measurement.sha256", paths)
    with (dest / "official.json").open("wb") as report:
        subprocess.run(
            [
                sys.executable,
                str(src / "eval/score.py"),
                "--labels",
                str(labels),
                "--tools",
                tools,
                "--outputs",
                str(dest / "outputs"),
                "--json",
            ],
            env=env,
            stdout=report,
            check=True,
        )
    assert json.loads((dest / "official.json").read_text())["tools_checked"]
    verify_snapshot(src, args.manifest)
    completed = True
finally:
    for process in reversed(children):
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=15)
    settings["completed"] = now()
    settings["runner_ok"] = completed
    (dest / "run.json").write_text(json.dumps(settings, indent=2) + "\n")
    if completed:
        paths = sorted(p for p in dest.rglob("*") if p.is_file())
        save_checksums(dest / "complete.sha256", paths)
        for path in dest.rglob("*"):
            path.chmod(0o500 if path.is_dir() else 0o400)
        dest.chmod(0o500)
