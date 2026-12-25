"""
Where the SMS model's weights are, and how to get them.

The weights are kept in Git LFS. A clone made without Git LFS has a small text
file in their place naming the real one by its hash. Running
`python -m scripts.model_weights` downloads that into `.models/`, outside version
control, so `git status` stays clean and a newer model is fetched after a pull.

Only the standard library is used here.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
TRACKED = ROOT / "backend" / "app" / "nlp" / "artifacts" / "model_state.pt"
DOWNLOADS = ROOT / ".models"
REPOSITORY = "https://github.com/Erebo/reliefnet"


def lfs_pointer(path: Path) -> Optional[Tuple[str, int]]:
    """The hash and size a Git LFS stand-in names, or None if `path` is the real file."""
    if not path.is_file() or path.stat().st_size > 1024:
        return None
    text = path.read_bytes().decode("utf-8", "ignore")
    oid, size = re.search(r"^oid sha256:([0-9a-f]{64})$", text, re.M), re.search(r"^size (\d+)$", text, re.M)
    return (oid[1], int(size[1])) if oid and size else None


def resolve(path: Path) -> Path:
    """`path`, or the downloaded file it stands in for."""
    pointer = lfs_pointer(path)
    return DOWNLOADS / f"{pointer[0]}.pt" if pointer else path


def _sources() -> list:
    """This clone's own GitHub repository first (it may be a fork), then the original."""
    try:
        url = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        url = ""
    match = re.search(r"github\.com[:/]+([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
    own = [f"https://github.com/{match[1]}"] if match else []
    return list(dict.fromkeys(own + [REPOSITORY]))


def _download(repository: str, oid: str, size: int, target: Path) -> None:
    kind = "application/vnd.git-lfs+json"
    ask = urllib.request.Request(
        f"{repository}.git/info/lfs/objects/batch",
        data=json.dumps({"operation": "download", "transfers": ["basic"],
                         "objects": [{"oid": oid, "size": size}]}).encode(),
        headers={"Accept": kind, "Content-Type": kind},
    )
    with urllib.request.urlopen(ask, timeout=30) as reply:
        found = json.load(reply)["objects"][0]
    if "actions" not in found:
        raise OSError(found.get("error", {}).get("message", "not found"))
    link = found["actions"]["download"]

    target.parent.mkdir(exist_ok=True)
    partial = target.with_name(f"{target.name}.{os.getpid()}.partial")
    digest, done, shown = hashlib.sha256(), 0, -1
    try:
        request = urllib.request.Request(link["href"], headers=link.get("header", {}))
        with urllib.request.urlopen(request, timeout=60) as reply, open(partial, "wb") as out:
            while chunk := reply.read(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if done * 10 // size > shown:
                    shown = done * 10 // size
                    print(f"      {shown * 10}% of {size / 1e6:.0f} MB", flush=True)
        if digest.hexdigest() != oid:
            raise OSError("the download was damaged")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def fetch() -> None:
    """Make sure the real weights are on disk."""
    pointer = lfs_pointer(TRACKED)
    if pointer is None:
        if TRACKED.is_file():
            return
        raise OSError(f"{TRACKED} is missing")
    target = resolve(TRACKED)
    if target.is_file():
        return
    problems = []
    for repository in _sources():
        try:
            _download(repository, *pointer, target)
            break
        except (OSError, KeyError, ValueError) as problem:
            problems.append(f"{repository}: {problem}")
    else:
        raise OSError("; ".join(problems))
    for old in DOWNLOADS.glob("*.pt"):
        if old != target:
            old.unlink()


if __name__ == "__main__":
    try:
        fetch()
    except OSError as error:
        sys.exit(f"The SMS model could not be downloaded ({error}).")
