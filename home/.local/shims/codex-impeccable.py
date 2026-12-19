"""Embedded in the reviewed Codex hook command. Reads the event on stdin."""
import hashlib
import os
from pathlib import Path
import sys

# Impeccable 0.1.51, Linux x64. Review the engine before updating this pin.
expected = "0354725e3ddf16801514decb27d0a21d41c2451b524608065f07689cfa57c3d8"
home = Path.home()
if Path.cwd() != home / "Projects/Personal/trame":
    sys.exit(0)

launcher, action = sys.argv[1:]
if action != "hook":
    sys.exit("Only Impeccable hook events are supported")
engine = Path(launcher).parent / "bin/linux-x64/impeccable"
try:
    with engine.open("rb") as binary:
        if hashlib.file_digest(binary, "sha256").hexdigest() != expected:
            sys.exit("Impeccable engine changed. Review the update in Dotmaster.")
        # Execute the same open file and keep client credentials out of the engine.
        os.execve(binary.fileno(), [str(engine), action], {"HOME": str(home), "PATH": os.defpath})
except OSError as error:
    sys.exit(f"Impeccable hook unavailable: {error}")
