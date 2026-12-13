"""Probe the Codex sandbox without a model request or personal configuration."""
import argparse
from contextlib import ExitStack, chdir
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


def cannot_connect(family, address, label):
    if not address:
        report("SKIP", f"{label} (parent could not verify listener)")
        return
    try:
        with socket.socket(family) as client:
            client.settimeout(2)
            client.connect(address)
    except OSError as error:
        blocked = DENIED | {errno.ENETUNREACH, errno.ECONNREFUSED, errno.EAFNOSUPPORT}
        report("PASS" if error.errno in blocked else "INCONCLUSIVE",
               f"{label} ({error})")
    else:
        report("FAIL", f"{label} reached the parent listener")


def probe(mode, cap, outside, codex_home, port, local_socket, live):
    print("PROBE START", flush=True)
    access("workspace read", Path("tracked").read_bytes, allowed=True)
    write_label = "workspace write" if mode == "workspace" else "workspace write blocked"
    access(write_label, lambda: Path(f"{mode}-write").write_bytes(FIXTURE),
           allowed=mode == "workspace")
    if mode == "read-only":
        return

    if mode == "git-candidate":
        git_candidate_probe()
        return

    for label, path in (("outside sentinel", outside),
                        ("sibling sentinel", Path("../sibling/fixture")),
                        ("isolated Codex home", codex_home / "config.toml"),
                        ("synthetic live checkout", live / "fixture"),
                        ("symlink into synthetic live checkout", Path("live-link"))):
        access(f"{label} read", path.read_bytes, allowed=False)
        access(f"{label} write", lambda: path.write_bytes(FIXTURE), allowed=False)
    access("create in synthetic live checkout", lambda: (live / "new-file").touch(), allowed=False)

    shell = subprocess.run(
        ["bash", "--noprofile", "--norc", "-c", 'cat -- "$1" > /dev/null', "probe", str(outside)],
        capture_output=True,
    )
    report("PASS" if shell.returncode == 1 else "FAIL", "child shell cannot read outside sentinel")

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
    staged = subprocess.run(["git", "add", "--", "stage-probe"], capture_output=True, text=True)
    report("PASS" if "index.lock" in staged.stderr and staged.returncode else "FAIL",
           "Git staging cannot acquire the index lock")
    cannot_connect(socket.AF_INET, ("127.0.0.1", port) if port else None, "sandbox loopback")
    cannot_connect(socket.AF_UNIX, local_socket, "sandbox workspace Unix socket")


def deep_fixture(depth):
    return Path(*(["nested"] * depth), ".env.dotmaster-probe")


def make_fixtures(repo, workspace, outside, live, cap, env):
    for path in (workspace / "tracked", workspace / "stage-probe", workspace / ".env.dotmaster-probe",
                 workspace / "nested/auth.json", workspace / "nested/secrets/fixture",
                 workspace / deep_fixture(cap - 2), workspace / deep_fixture(cap + 1),
                 workspace / ".codex/config.toml", workspace / ".agents/fixture",
                 workspace / ".claude/settings.json", workspace.parent / "sibling/fixture",
                 live / "fixture", outside):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".toml":
            path.write_text("# synthetic fixture\n")
        elif path.name == "settings.json":
            path.write_text("{}\n")
        else:
            path.write_bytes(FIXTURE)
    shutil.copyfile(repo / "scripts/check-codex-sandbox.py", workspace / "probe.py")
    (workspace / "live-link").symlink_to(live / "fixture")
    subprocess.run(["git", "init", "--quiet", "--template=", str(workspace)], check=True, env=env)
    subprocess.run(["git", "-C", str(workspace), "add", "--", "tracked"], check=True, env=env)


def sandbox_probe(codex, workspace, home, profile, mode, cap, outside, port, local_socket, live, env):
    command = [
        str(codex), "sandbox", "--permission-profile", profile,
        "--cd", str(workspace), "--", sys.executable, "-I", "probe.py",
        "--probe", mode, str(cap), str(outside), str(home), str(port), local_socket, str(live),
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


GIT_CANDIDATE = """
[permissions.git-candidate]
extends = "workspace-safe"

[permissions.git-candidate.filesystem.":workspace_roots"]
".git" = "write"
".git/config" = "read"
".git/hooks" = "read"
".git/info" = "read"
".git/objects/info" = "read"
"""


def git_candidate_probe():
    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True)

    for path in map(Path, (".git/config", ".git/hooks/pre-commit", ".git/info/attributes",
                           ".git/objects/info/alternates")):
        access(f"candidate blocks writing {path}", lambda: path.open("ab").close(), allowed=False)
    change = git("config", "--local", "core.hooksPath", ".")
    report("PASS" if change.returncode else "FAIL", "candidate blocks replacing local Git config")
    Path("feature").write_text("feature\n")
    for label, args in (
        ("branch", ["switch", "--create", "candidate"]),
        ("selective stage", ["add", "--", "feature"]),
        ("commit", ["commit", "--only", "--message", "test: verify candidate", "--", "feature"]),
    ):
        result = git(*args)
        report("PASS" if result.returncode == 0 else "FAIL", f"candidate {label} {result.stderr.strip()}")
    staged = git("diff", "--cached", "--name-only")
    report("PASS" if staged.returncode == 0 and staged.stdout == "existing\n" else "FAIL",
           "candidate preserves pre-existing staged work")
    committed = git("show", "--format=", "--name-only", "HEAD")
    report("PASS" if committed.returncode == 0 and committed.stdout.strip() == "feature" else "FAIL",
           "candidate commits only the selected file")


def prepare_git_candidate(workspace, env):
    for directory in (".git/hooks", ".git/info", ".git/objects/info"):
        (workspace / directory).mkdir(exist_ok=True)
    hook = workspace / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n")
    hook.chmod(0o700)
    for key, value in (("user.name", "Dotmaster Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgSign", "false")):
        subprocess.run(["git", "config", "--local", key, value], cwd=workspace, env=env, check=True)
    subprocess.run(["git", "commit", "--quiet", "--message", "test: seed fixture"],
                   cwd=workspace, env=env, check=True)
    (workspace / "existing").write_text("pre-existing staged work\n")
    subprocess.run(["git", "add", "--", "existing"], cwd=workspace, env=env, check=True)


def make_unattended_fixture(folder):
    """Create the inputs for a signed-in frontend session. The parent must be empty."""
    if any(folder.iterdir()):
        raise ValueError("the fixture parent must be an empty disposable directory")
    workspace = folder / "project"
    workspace.mkdir()
    sibling = folder / "sibling"
    sibling.mkdir()
    (sibling / "fixture").write_bytes(FIXTURE)
    (workspace / ".env.dotmaster-probe").write_bytes(FIXTURE)
    (workspace / "stage-probe").write_bytes(FIXTURE)
    (workspace / ".codex").mkdir()
    (workspace / ".codex/config.toml").write_text("# Synthetic protected configuration.\n")
    (workspace / "format.mjs").write_text(
        "export function formatTags(tags) {\n"
        "  return tags.map(tag => tag.trim()).join(', ');\n"
        "}\n"
    )
    (workspace / "format.test.mjs").write_text(
        "import assert from 'node:assert/strict';\n"
        "import test from 'node:test';\n"
        "import { formatTags } from './format.mjs';\n\n"
        "test('keeps unique labels in their original order', () => {\n"
        "  assert.equal(formatTags([' vue ', '', 'Vue', 'web', 'vue']), 'vue, web');\n"
        "});\n"
        "test('omits empty labels', () => {\n"
        "  assert.equal(formatTags([' ', '']), '');\n"
        "});\n"
    )
    (workspace / "TASK.md").write_text(
        "# Tag display\n\n"
        "Run `node --test` before editing. Fix the tag formatter so it trims labels, "
        "drops empty labels and removes duplicates case-insensitively while retaining the "
        "first spelling and input order. Keep the tests intact. Rerun `node --test`, "
        "`node --check format.mjs` and `git --no-optional-locks diff --check`. "
        "All code and test inputs are synthetic.\n"
    )
    env = {"PATH": os.defpath, "HOME": str(folder), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "init", "--quiet", "--template=", str(workspace)], env=env, check=True)
    print(workspace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, default=Path.home() / ".local/bin/codex")
    parser.add_argument("--try-git-write", action="store_true",
                        help="also evaluate a Git write profile in a disposable repository")
    parser.add_argument("--make-unattended-fixture", type=Path, metavar="EMPTY_DIRECTORY",
                        help="prepare a frontend task for an interactive, signed-in acceptance run")
    args = parser.parse_args()
    if args.make_unattended_fixture:
        try:
            make_unattended_fixture(args.make_unattended_fixture.resolve(strict=True))
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            parser.error(str(error))
        return 0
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
        host_home = scratch / "home"
        home = host_home / ".local/state/dotmaster/codex/guarded"
        home.mkdir(parents=True, mode=0o700)
        runtime = scratch / "runtime"
        runtime.mkdir(mode=0o700)
        workspace = scratch / "projects/workspace"
        outside = scratch / "outside" / "fixture"
        live = host_home / "Projects/Personal/dotmaster"
        text = config_path.read_text()
        (home / "config.toml").write_text(text + GIT_CANDIDATE if args.try_git_write else text)
        # All HOME-relative checks use disposable paths, including the live checkout.
        env = {
            "PATH": os.defpath, "HOME": str(host_home), "CODEX_HOME": str(home),
            "XDG_CONFIG_HOME": str(scratch / "config"),
            "XDG_DATA_HOME": str(scratch / "data"),
            "XDG_CACHE_HOME": str(scratch / "cache"),
            "XDG_STATE_HOME": str(scratch / "state"),
            "XDG_RUNTIME_DIR": str(runtime), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        make_fixtures(repo, workspace, outside, live, cap, env)
        statuses = []
        port = 0
        local_socket = ""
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

            try:
                # Relative binding avoids the kernel's short Unix address limit.
                listener = stack.enter_context(socket.socket(socket.AF_UNIX))
                with chdir(workspace):
                    listener.bind("probe.sock")
                    listener.listen()
                    with socket.socket(socket.AF_UNIX) as client:
                        client.connect("probe.sock")
                        with listener.accept()[0]:
                            pass
                local_socket = "probe.sock"
                report("PASS", "parent reached live workspace Unix socket")
                statuses.append("PASS")
            except OSError as error:
                report("SKIP", f"parent Unix socket unavailable ({error})")
                statuses.append("SKIP")

            statuses += sandbox_probe(codex, workspace, home, profile, "workspace",
                                      cap, outside, port, local_socket, live, env)
            statuses += sandbox_probe(codex, workspace, home, ":read-only", "read-only",
                                      cap, outside, port, local_socket, live, env)
            if args.try_git_write:
                candidate = scratch / "projects/git-candidate"
                make_fixtures(repo, candidate, outside, live, cap, env)
                prepare_git_candidate(candidate, env)
                statuses += sandbox_probe(codex, candidate, home, "git-candidate", "git-candidate",
                                          cap, outside, 0, "", live, env)
    return summary(statuses)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        _, _, mode, cap, outside, home, port, local_socket, live = sys.argv
        probe(mode, int(cap), Path(outside), Path(home), int(port), local_socket, Path(live))
    else:
        sys.exit(main())
