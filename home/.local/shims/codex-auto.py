"""Start autonomous Codex only inside an explicitly provisioned KVM guest."""

import os
from pathlib import Path
import stat
import subprocess
import sys


def guest_enabled(marker, uid):
    info = marker.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        return False
    if uid == 0 or marker.read_text().strip() != str(uid):
        return False
    detected = subprocess.run(["/usr/bin/systemd-detect-virt", "--vm"],
                              capture_output=True, text=True, timeout=5)
    return detected.returncode == 0 and detected.stdout.strip() == "kvm"


def launch(arguments):
    if not guest_enabled(Path("/etc/dotmaster-codex-guest"), os.getuid()):
        raise ValueError("requires an enabled KVM guest account")
    home = Path.home().resolve(strict=True)
    workspace = home / "workspace"
    if workspace.resolve(strict=True) != workspace or workspace not in Path.cwd().parents:
        raise ValueError("start in a separate guest checkout beneath ~/workspace")
    selected = arguments and arguments[0] in {"resume", "fork", "exec", "e", "review"}
    for arg in arguments:
        if arg == "--":
            break
        if not selected and arg in {"cloud", "remote-control", "app-server", "exec-server"}:
            raise ValueError("use local guest execution")
        if arg.startswith(("-C", "-c", "-p", "-P")) or arg.partition("=")[0] in {
            "--cd", "--add-dir", "--worktree", "--config", "--profile", "--permission-profile",
            "--remote", "--remote-auth-token-env", "--cloud", "--env", "--enable", "--disable",
            "--ignore-user-config",
        }:
            raise ValueError("use local guest execution without directory or configuration overrides")
    binary = home / ".local/bin/codex"
    if binary.samefile(Path(__file__).with_name("codex")):
        raise ValueError("executable points back to the shim")
    # The guest owns the daemon and the checkout. Never inherit remote Docker settings.
    env = {key: os.environ[key] for key in ("PATH", "USER", "TERM", "LANG", "SHELL") if key in os.environ}
    env.update(HOME=str(home), CODEX_HOME=str(home / ".codex"), DOCKER_HOST="unix:///run/docker.sock")
    options = ["--ask-for-approval", "never", "--sandbox", "danger-full-access"]
    os.execve(binary, [str(binary), *options, *arguments], env)


if __name__ == "__main__":
    try:
        launch(sys.argv[1:])
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"codex auto blocked: {error}", file=sys.stderr)
        sys.exit(126)
