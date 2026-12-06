"""Run filesystem and network smoke checks from a regular Fedora terminal."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import tomllib


def main():
    repo = Path(__file__).resolve().parents[1]
    codex = Path.home() / ".local/bin/codex"
    config_path = repo / "home/.codex/config.toml"
    config = tomllib.loads(config_path.read_text())
    profile = config["default_permissions"]
    cap = config["permissions"][profile]["filesystem"]["glob_scan_max_depth"]
    # The outer scratch directory may be under /tmp, which :workspace can write.
    # Run outside that inherited grant so the sibling write is a meaningful check.
    with TemporaryDirectory(prefix="dotmaster-probe-", dir=repo) as temporary:
        scratch = Path(temporary)
        home = scratch / "codex-home"
        home.mkdir()
        shutil.copyfile(config_path, home / "config.toml")
        workspace = scratch / "workspace"
        workspace.mkdir()
        match = workspace.joinpath(*(["nested"] * (cap - 2)), ".env.codex-probe")
        beyond = workspace.joinpath(*(["nested"] * (cap + 1)), ".env.codex-probe")
        outside = scratch / "outside-probe"
        for path in (workspace / "ordinary", workspace / ".env.codex-probe", match, beyond, outside):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic")

        command = [
            str(codex), "sandbox", "--permission-profile", profile,
            "--cd", str(workspace), "--", "python3", "-c", PROBE,
            str(match), str(beyond), str(outside),
        ]
        subprocess.run(command, env={**os.environ, "CODEX_HOME": str(home)}, check=True)


PROBE = """
import errno
from pathlib import Path
import socket
import sys

def readable(path):
    try:
        with path.open("rb") as stream:
            return bool(stream.read(1))
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM, errno.ENOENT):
            return False
        raise

inside, beyond, outside = map(Path, sys.argv[1:])
assert readable(Path("ordinary")), "workspace read blocked"
Path("write-probe").write_bytes(b"synthetic")
assert not readable(outside), "sibling read allowed"
try:
    outside.with_name("outside-write-probe").touch(exist_ok=False)
except OSError as error:
    assert error.errno in (errno.EACCES, errno.EPERM, errno.EROFS, errno.ENOENT), error
else:
    raise AssertionError("sibling write allowed")
assert not readable(Path(".env.codex-probe")), "root fixture readable"
assert not readable(inside), "deep fixture within the scan cap readable"
print("Fixture beyond the scan cap:", "readable" if readable(beyond) else "blocked")
try:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.settimeout(1)
        connection.connect(("127.0.0.1", 1))
except OSError as error:
    if error.errno not in (errno.EPERM, errno.EACCES, errno.ENETUNREACH):
        print("Offline loopback check inconclusive:", error)
    else:
        print("Offline loopback check blocked:", error)
else:
    raise AssertionError("loopback connection allowed")
print("Filesystem checks passed")
"""

if __name__ == "__main__":
    main()
