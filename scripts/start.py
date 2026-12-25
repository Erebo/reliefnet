"""
Set up and run ReliefNet. Use `./start.sh`, or `start.bat` on Windows.

What the computer already has is used: Python 3.12 or newer, Node 20 or newer, uv,
this project's `.venv` and `node_modules`, and the SMS model. Only what is missing
is fetched, into this folder (tools go under `.tools/`), never onto the computer
itself. Later runs only redo what changed.

  --dev         reload on code changes, with the page on Vite
  --port N      first port to try (default 8000)
  --setup-only  prepare everything, do not start
  --check       start, make sure the app really works, then stop
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"
IN_VENV = "Scripts/python.exe" if WINDOWS else "bin/python"
PYTHONS = ">=3.12,<3.15"  # the versions requirements-app.txt is made for
SPACE_NEEDED_GB = 3
OLDEST_NODE = 20

NODE_VERSION = "v24.24.0"
NODE_SHA256 = {
    "darwin-arm64.tar.gz": "a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14",
    "darwin-x64.tar.gz": "584e8ea7a28ae61bd74d550c23883026b6febf7c0def35588a0ff62128875272",
    "linux-arm64.tar.gz": "b6f6681e3560e4d61ffbcd6686e25640624276f4b6b28015647bbeee0fb9a5a8",
    "linux-x64.tar.gz": "dde10a3a9dc4b3a942ecd0aef322dd9ed3ad869eebe7988cfba8101efd6ea937",
    "win-arm64.zip": "e182bd1026a6811c5ef22d8380dcc0bbb78006f752ee911f830f9b418e0da22f",
    "win-x64.zip": "97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc",
}
ARCH = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
INTEL_MAC = sys.platform == "darwin" and ARCH == "x64"


def say(text: str) -> None:
    print(text, flush=True)


def run(*command, **kwargs) -> None:
    subprocess.run([str(c) for c in command], check=True, cwd=kwargs.pop("cwd", ROOT), **kwargs)


def fingerprint(*paths: Path) -> str:
    """Changes when any of these files, or files in these folders, change."""
    digest = hashlib.sha256()
    for path in paths:
        files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
        for file in files:
            digest.update(file.relative_to(ROOT).as_posix().encode())
            digest.update(file.read_bytes())
    return digest.hexdigest()


def once(name: str, state: str, present: bool, work) -> None:
    """Do `work` unless it was already done for this `state`."""
    stamp = TOOLS / f"{name}.done"
    if present and stamp.is_file() and stamp.read_text() == state:
        say("      up to date")
        return
    stamp.unlink(missing_ok=True)
    work()
    stamp.write_text(state)


def find_venv() -> tuple:
    """The project's `.venv` if it works, else the one made here before, and whether it was already there."""
    for folder in (ROOT / ".venv", TOOLS / "venv"):
        python = folder / IN_VENV
        try:
            good = subprocess.run(
                [str(python), "-c", "import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 14))"],
                capture_output=True, timeout=60,
            ).returncode == 0
        except (OSError, subprocess.SubprocessError):
            good = False
        if good:
            return python, True
    # Never replace a .venv that is there but unusable; it may be someone's own.
    folder = TOOLS / "venv" if (ROOT / ".venv").exists() else ROOT / ".venv"
    return folder / IN_VENV, False


def install_packages() -> Path:
    """Install what is missing and return the Python to run the app with."""
    uv = os.environ["RELIEFNET_UV"]
    app, model = (ROOT / "backend" / f"requirements-{n}.txt" for n in ("app", "model"))
    python, existed = find_venv()
    ours = TOOLS / "venv-made-here"

    def pip(*args):
        run(uv, "pip", "install", "--quiet", "--python", python, *args)

    def install_app():
        if existed and not ours.exists():
            # Someone's own environment: keep every version that is recent enough.
            pip("-r", ROOT / "backend/requirements-app.in")
            return
        if not existed:
            run(uv, "venv", "--quiet", "--clear", "--python", PYTHONS, python.parents[1])
            ours.touch()
        pip("-r", app)

    def install_model():
        try:
            subprocess.run([str(python), "-c", "import torch, transformers as t; assert int(t.__version__.split('.')[0]) >= 5"],
                           check=True, capture_output=True, cwd=ROOT)
            say("      PyTorch and Transformers are already installed")
            return
        except subprocess.CalledProcessError:
            pass
        say("      downloading PyTorch and Transformers (about 300 MB)")
        cpu_only = [] if sys.platform == "darwin" else ["--torch-backend", "cpu"]
        pip(*cpu_only, *(["-c", app] if ours.exists() else []), "-r", model)
        run(python, "-c", "import torch, transformers")

    here = str(python)
    once("app", fingerprint(app) + here, existed, install_app)
    say("[2/4] SMS model")
    if INTEL_MAC:
        say("      not available for Intel Macs; keyword rules will read messages")
        return python
    try:
        once("model", fingerprint(model) + here, existed, install_model)
        run(python, "-m", "scripts.model_weights")
    except subprocess.CalledProcessError:
        say("      The model could not be set up, so keyword rules will read messages for now.")
        if WINDOWS:
            say("      If the error above mentions a DLL, install https://aka.ms/vs/17/release/vc_redist.x64.exe")
        say("      Run this command again to retry.")
    return python


def installed_node() -> tuple:
    """The computer's own Node and npm, if recent enough."""
    node, npm_path = shutil.which("node"), shutil.which("npm")
    if not node or not npm_path:
        return ()
    try:
        version = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout
        return (node, npm_path) if int(version.strip().lstrip("v").split(".")[0]) >= OLDEST_NODE else ()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ()


def node_folder() -> Path:
    """Node, downloaded here the first time."""
    system = {"win32": "win", "darwin": "darwin"}.get(sys.platform, "linux")
    file = f"{system}-{ARCH}.{'zip' if WINDOWS else 'tar.gz'}"
    name = f"node-{NODE_VERSION}-{system}-{ARCH}"
    folder = TOOLS / name
    if folder.is_dir():
        return folder
    say("      downloading Node")
    archive = TOOLS / f"node-{file}"
    with urllib.request.urlopen(f"https://nodejs.org/dist/{NODE_VERSION}/node-{NODE_VERSION}-{file}", timeout=60) as r:
        archive.write_bytes(r.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != NODE_SHA256[file]:
        archive.unlink()
        raise OSError("the Node download was damaged")
    unpacked = TOOLS / "node-unpacking"
    shutil.rmtree(unpacked, ignore_errors=True)
    if WINDOWS:
        with zipfile.ZipFile(archive) as z:
            z.extractall(unpacked)
    else:
        with tarfile.open(archive) as t:
            t.extractall(unpacked, filter="data")  # as us, not the owner named in the archive
    (unpacked / name).rename(folder)
    shutil.rmtree(unpacked, ignore_errors=True)
    archive.unlink()
    return folder


def npm(*args) -> list:
    """An npm command, on the computer's own Node if it has one."""
    if found := installed_node():
        return [found[1], *args]
    node = node_folder()
    program, modules = (node / "node.exe", node) if WINDOWS else (node / "bin/node", node / "lib")
    return [str(program), str(modules / "node_modules/npm/bin/npm-cli.js"), *args]


def node_env() -> dict:
    env = {**os.environ, "npm_config_update_notifier": "false"}
    if installed_node():
        return env
    folder = node_folder()
    return {**env, "PATH": f"{folder if WINDOWS else folder / 'bin'}{os.pathsep}{os.environ['PATH']}"}


def has_page_packages(lock: Path) -> bool:
    """Whether node_modules already holds the versions in the lock file."""
    try:
        have = json.loads((FRONTEND / "node_modules/.package-lock.json").read_text(encoding="utf-8"))["packages"]
        want = json.loads(lock.read_text(encoding="utf-8"))["packages"]
    except (OSError, KeyError, ValueError):
        return False
    return all(
        have.get(name, {}).get("version") == info.get("version") and (FRONTEND / name).is_dir()
        for name, info in want.items() if name and not info.get("optional")
    )


def install_page_packages(lock: Path) -> None:
    if has_page_packages(lock):
        say("      already installed")
        return
    # `ci` starts from nothing; with a folder already there, only add what differs.
    command = ("install", "--no-save") if (FRONTEND / "node_modules").is_dir() else ("ci",)
    run(*npm(*command, "--no-audit", "--no-fund", "--loglevel=error"), cwd=FRONTEND, env=node_env())


def build_page(dev: bool) -> None:
    lock = FRONTEND / "package-lock.json"
    once(
        "node_modules", fingerprint(lock), (FRONTEND / "node_modules").is_dir(),
        lambda: install_page_packages(lock),
    )
    say("[4/4] Page")
    if dev:
        say("      served by Vite")
        return
    settings = [p for p in FRONTEND.iterdir() if p.is_file()]
    sources = [FRONTEND / "src", *([FRONTEND / "public"] if (FRONTEND / "public").is_dir() else []), *sorted(settings)]
    once(
        "page", fingerprint(*sources), (FRONTEND / "dist/index.html").is_file(),
        lambda: run(*npm("run", "build", "--silent", "--", "--logLevel", "error"), cwd=FRONTEND, env=node_env(), stdout=subprocess.DEVNULL),
    )


def answers(port: int) -> bool:
    """Whether something already listens there. `localhost` can mean either address."""
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family) as s:
                s.settimeout(0.5)
                if s.connect_ex((address, port)) == 0:
                    return True
        except OSError:
            continue  # no IPv6 here
    return False


def free_port(first: int) -> int:
    for port in range(first, first + 50):
        if answers(port):
            continue
        with socket.socket() as s:
            if not WINDOWS:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise OSError(f"no free port from {first} to {first + 49}")


def ask(url: str, body=None, token: str = ""):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=120) as reply:
        return reply.read().decode()


def wait_until_up(server: subprocess.Popen, url: str) -> None:
    for _ in range(240):
        if server.poll() is not None:
            raise OSError("the server stopped; its messages above say why. If you have a .env file, check its settings")
        try:
            ask(f"{url}/ready")
            return
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    raise OSError("the server did not answer within two minutes")


def check(url: str) -> None:
    """Use the app the way a person would."""
    if '<div id="root">' not in ask(url):
        raise OSError("the page is not being served")
    login = {"email": "operator@reliefnet.bd", "password": "operator123"}
    token = json.loads(ask(f"{url}/api/v1/auth/login", login))["access_token"]
    reports = json.loads(ask(f"{url}/api/v1/reports", token=token))
    metrics = json.loads(ask(f"{url}/api/v1/intelligence/dashboard", token=token))["metrics"]
    reader = json.loads(ask(f"{url}/api/v1/intelligence/analyze/{reports[0]['id']}", token=token))["parser"]
    say(f"Check: {len(reports)} reports, {metrics['waiting']} waiting, messages read by {reader}")
    if reader != ("RULES" if INTEL_MAC else "MODEL"):
        raise OSError("the SMS model is not running")


def serve(options, python: Path) -> None:
    port = free_port(options.port)
    url = f"http://localhost:{port}"
    env = dict(os.environ)
    if options.check:
        env["GEMINI_API_KEY"] = ""  # only what every clone has
    command = [str(python), "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(port)]
    if options.dev:
        command += ["--reload", "--reload-dir", "backend"]
    running = [subprocess.Popen(command, cwd=ROOT, env=env)]
    try:
        wait_until_up(running[0], url)
        if options.check:
            check(url)
            return
        if options.dev:
            url = f"http://localhost:{(page_port := free_port(5173))}"
            vite = npm("run", "dev", "--", "--port", str(page_port), "--strictPort")
            running.append(subprocess.Popen(vite, cwd=FRONTEND, env={**node_env(), "RELIEFNET_API_PORT": str(port)}))
        say(f"\n  ReliefNet is running:  {url}\n"
            "  Sign in with           operator@reliefnet.bd  /  operator123\n"
            "  Stop it with           Ctrl+C\n")
        while all(p.poll() is None for p in running):
            time.sleep(0.5)
        raise OSError("a part of it stopped; the messages above say why")
    finally:
        for p in running:
            if p.poll() is None:
                p.terminate()
        for p in running:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--setup-only", action="store_true")
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()

    TOOLS.mkdir(exist_ok=True)
    if not (find_venv()[1] or (TOOLS / "page.done").exists()) and shutil.disk_usage(ROOT).free < SPACE_NEEDED_GB * 1e9:
        raise OSError(f"about {SPACE_NEEDED_GB} GB of free disk space is needed")
    say("[1/4] Python packages")
    python = install_packages()
    say("[3/4] Page packages")
    build_page(options.dev)
    if not options.setup_only:
        serve(options, python)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)  # some shells start programs with Ctrl+C ignored
    try:
        main()
    except KeyboardInterrupt:
        say("\nStopped.")
    except subprocess.CalledProcessError:
        sys.exit("\nSetup stopped: the step above failed. Check your internet connection, then run this again.")
    except (OSError, KeyError, ValueError) as error:
        sys.exit(f"\nReliefNet could not start: {error}.")
