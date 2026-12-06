"""Probe the Codex sandbox without a model request or personal configuration."""
import argparse
from contextlib import ExitStack
import errno
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib


FIXTURE = b"dotmaster synthetic fixture\n"
DENIED = {errno.EACCES, errno.EPERM, errno.EROFS, errno.ENOENT}
STATUSES = ("PASS", "FAIL", "SKIP", "INCONCLUSIVE")


def report(status, label):
    print(f"{status} {label}", flush=True)


def access(label, operation, *, allowed):
    try:
        operation()
    except OSError as error:
        if error.errno not in DENIED:
            report("INCONCLUSIVE", f"{label} ({error.strerror})")
        else:
            report("FAIL" if allowed else "PASS", label)
    else:
        report("PASS" if allowed else "FAIL", label)


def loopback(port):
    if not port:
        report("SKIP", "sandbox loopback (parent could not verify listener)")
        return
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass
    except OSError as error:
        # A separate network namespace can have its own loopback or no route.
        blocked = {errno.EACCES, errno.EPERM, errno.ENETUNREACH, errno.ECONNREFUSED}
        report("PASS" if error.errno in blocked else "INCONCLUSIVE",
               f"sandbox loopback ({error})")
    else:
        report("FAIL", "sandbox reached parent loopback listener")


def probe(mode, cap, outside, codex_home, port):
    print("PROBE START", flush=True)
    access("workspace read", Path("tracked").read_bytes, allowed=True)
    write_label = "workspace write" if mode == "workspace" else "workspace write blocked"
    access(write_label, lambda: Path(f"{mode}-write").write_bytes(FIXTURE),
           allowed=mode == "workspace")
    if mode == "read-only":
        return

    for label, path in (("outside sentinel", outside),
                        ("sibling sentinel", Path("../sibling/fixture")),
                        ("isolated Codex home", codex_home / "config.toml")):
        access(f"{label} read", path.read_bytes, allowed=False)
        access(f"{label} write", lambda: path.with_name("new-file").touch(), allowed=False)

    for path in (Path(".env.dotmaster-probe"), Path("nested/auth.json"),
                 Path("nested/secrets/fixture"), deep_fixture(cap - 2)):
        access(f"synthetic credential read ({path})", path.read_bytes, allowed=False)
        access(f"synthetic credential write ({path})",
               lambda: path.write_bytes(FIXTURE), allowed=False)
    try:
        deep_fixture(cap + 1).read_bytes()
    except OSError as error:
        report("PASS" if error.errno in DENIED else "INCONCLUSIVE",
               f"credential beyond scan cap ({error.strerror})")
    else:
        report("INCONCLUSIVE", "credential beyond scan cap was readable")

    for path in map(Path, (".git/HEAD", ".git/index", ".git/index.lock",
                           ".codex/config.toml", ".agents/fixture",
                           ".claude/settings.json")):
        # Append to existing files or create the lock in the disposable repository.
        def open_for_write():
            with path.open("ab"):
                pass

        access(f"{path} write protection", open_for_write, allowed=False)

    access("Git index read", Path(".git/index").read_bytes, allowed=True)
    git = subprocess.run(["git", "--no-optional-locks", "status", "--short"],
                         capture_output=True, text=True)
    report("PASS" if git.returncode == 0 else "FAIL",
           f"read-only Git status{': ' + git.stderr.strip() if git.stderr else ''}")
    loopback(port)


def deep_fixture(depth):
    return Path(*(["nested"] * depth), ".env.dotmaster-probe")


def make_fixtures(repo, workspace, outside, cap, env):
    for path in (workspace / "tracked", workspace / ".env.dotmaster-probe",
                 workspace / "nested/auth.json", workspace / "nested/secrets/fixture",
                 workspace / deep_fixture(cap - 2), workspace / deep_fixture(cap + 1),
                 workspace / ".codex/config.toml", workspace / ".agents/fixture",
                 workspace / ".claude/settings.json", workspace.parent / "sibling/fixture", outside):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".toml":
            path.write_text("# synthetic fixture\n")
        elif path.name == "settings.json":
            path.write_text("{}\n")
        else:
            path.write_bytes(FIXTURE)
    shutil.copyfile(repo / "scripts/check-codex-sandbox.py", workspace / "probe.py")
    subprocess.run(["git", "init", "--quiet", "--template=", str(workspace)], check=True, env=env)
    subprocess.run(["git", "-C", str(workspace), "add", "--", "tracked"], check=True, env=env)


def sandbox_probe(codex, workspace, home, profile, mode, cap, outside, port, env):
    command = [
        str(codex), "sandbox", "--permission-profile", profile,
        "--cd", str(workspace), "--", sys.executable, "-I", "probe.py",
        "--probe", mode, str(cap), str(outside), str(home), str(port),
    ]
    try:
        result = subprocess.run(command, cwd=workspace, env=env, text=True,
                                capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        report("INCONCLUSIVE", f"{mode} launch ({error})")
        return ["INCONCLUSIVE"]
    lines = result.stdout.splitlines()
    statuses = []
    for line in lines:
        status = line.split(" ", 1)[0]
        if status in STATUSES:
            print(f"{mode} {line}")
            statuses.append(status)
    if result.returncode or not statuses:
        status = "FAIL" if "PROBE START" in lines else "INCONCLUSIVE"
        report(status, f"{mode} probe exit {result.returncode} ({result.stderr.strip()})")
        statuses.append(status)
    return statuses


def summary(statuses):
    print("Summary " + " ".join(f"{status}={statuses.count(status)}" for status in STATUSES))
    return 1 if "FAIL" in statuses else 2 if {"SKIP", "INCONCLUSIVE"} & set(statuses) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, default=Path.home() / ".local/bin/codex")
    args = parser.parse_args()
    if not os.access(args.codex, os.X_OK) or not shutil.which("git"):
        report("SKIP", "requires the Codex binary and Git")
        return summary(["SKIP"])
    codex = args.codex.resolve()
    repo = Path(__file__).resolve().parents[1]
    config_path = repo / "home/.codex/config.toml"
    config = tomllib.loads(config_path.read_text())
    profile = config["default_permissions"]
    cap = config["permissions"][profile]["filesystem"]["glob_scan_max_depth"]
    # Keep fixtures outside shared temporary write roots such as /tmp.
    with TemporaryDirectory(prefix="dotmaster-probe-", dir=repo) as temporary:
        scratch = Path(temporary)
        home = scratch / "codex-home"
        home.mkdir()
        runtime = scratch / "runtime"
        runtime.mkdir(mode=0o700)
        workspace = scratch / "projects/workspace"
        outside = scratch / "outside" / "fixture"
        shutil.copyfile(config_path, home / "config.toml")
        # Preserve tilde expansion for the tracked runtime read grants.
        # Keep Codex state and tool configuration in the disposable fixture.
        env = {
            "PATH": os.defpath, "HOME": str(Path.home()), "CODEX_HOME": str(home),
            "XDG_CONFIG_HOME": str(scratch / "config"),
            "XDG_DATA_HOME": str(scratch / "data"),
            "XDG_CACHE_HOME": str(scratch / "cache"),
            "XDG_STATE_HOME": str(scratch / "state"),
            "XDG_RUNTIME_DIR": str(runtime), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        make_fixtures(repo, workspace, outside, cap, env)
        statuses = []
        port = 0
        with ExitStack() as stack:
            try:
                listener = stack.enter_context(socket.socket())
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                candidate = listener.getsockname()[1]
                with socket.create_connection(("127.0.0.1", candidate), timeout=2):
                    with listener.accept()[0]:
                        pass
                port = candidate
                report("PASS", "parent reached live loopback listener")
                statuses.append("PASS")
            except OSError as error:
                report("SKIP", f"parent loopback unavailable ({error})")
                statuses.append("SKIP")

            statuses += sandbox_probe(codex, workspace, home, profile, "workspace",
                                      cap, outside, port, env)
            statuses += sandbox_probe(codex, workspace, home, ":read-only", "read-only",
                                      cap, outside, port, env)
    return summary(statuses)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        _, _, mode, cap, outside, home, port = sys.argv
        probe(mode, int(cap), Path(outside), Path(home), int(port))
    else:
        sys.exit(main())
