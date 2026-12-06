"""Test launcher argument forwarding and directory guards with fake binaries."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


REPO = Path(__file__).resolve().parents[1]
SHIMS = REPO / "home/.local/shims"
FAKE_BINARY = """#!/usr/bin/env python3
import json
import os
import sys
print(json.dumps([os.getcwd(), sys.argv[1:]]))
"""


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="dotmaster-launchers-", dir=REPO)
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.root = self.home / "Projects/Personal"
        self.project = self.root / "project with spaces"
        self.project.mkdir(parents=True)
        self.work = self.home / "Projects/Work/project"
        self.work.mkdir(parents=True)
        self.outside = self.home / "Projects/Personal-other/project"
        self.outside.mkdir(parents=True)
        self.escape = self.project / "escape"
        self.escape.symlink_to(self.outside, target_is_directory=True)
        self.bin = self.home / ".local/bin"
        self.bin.mkdir(parents=True)
        self.shims = self.home / "shims"
        self.shims.mkdir()
        for tool in ("codex", "claude"):
            binary = self.bin / tool
            binary.write_text(FAKE_BINARY)
            binary.chmod(0o700)
            (self.shims / tool).symlink_to(SHIMS / tool)

    def launch(self, tool, *arguments, cwd=None):
        return subprocess.run(
            [self.shims / tool, *arguments], cwd=cwd or self.project,
            env={"HOME": str(self.home), "PATH": os.defpath},
            capture_output=True, text=True, timeout=5,
        )

    def assert_forwarded(self, tool, arguments, expected, cwd=None):
        result = self.launch(tool, *arguments, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [str(cwd or self.project), expected])

    def test_codex_allowlist(self):
        for arguments, expected in [
            ([], []), (["Explain this"], ["--", "Explain this"]),
            (["--", "--search"], ["--", "--search"]),
            (["--", "resume"], ["--", "resume"]),
            (["resume"], ["resume"]),
            (["review", "--uncommitted"], ["review", "--uncommitted"]),
            (["mcp", "list"], ["mcp", "list"]),
        ]:
            with self.subTest(arguments=arguments):
                self.assert_forwarded("codex", arguments, expected)

    def test_claude_strict_settings(self):
        for arguments in ([], ["--", "mcp"], ["--", "--settings"]):
            with self.subTest(arguments=arguments):
                result = self.launch("claude", *arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                cwd, forwarded = json.loads(result.stdout)
                self.assertEqual(cwd, str(self.project))
                self.assertEqual(forwarded[0], "--settings")
                self.assertEqual(json.loads(forwarded[1]), {
                    "autoMemoryEnabled": False,
                    "sandbox": {"enabled": True, "failIfUnavailable": True,
                                "allowUnsandboxedCommands": False},
                })
                self.assertEqual(forwarded[2:], arguments)

    def test_disallowed_arguments(self):
        for tool, attempts in {
            "codex": [
                ["--"], ["--config=approval_policy=on-request"], ["-C", "."],
                ["resume", "--all"], ["resume", "name"], ["review", "--base", "main"],
                ["review", "--uncommitted", "--trust"], ["mcp", "list", "--json"],
                ["mcp", "add"], ["exec", "test"], ["--", "prompt", "--search"],
                ["--dangerously-bypass-approvals-and-sandbox"],
            ],
            "claude": [
                ["--"], ["--settings", "{}"], ["--add-dir", "."],
                ["--permission-mode", "bypassPermissions"], ["--mcp-config", "fixture"],
                ["--dangerously-skip-permissions"], ["-p", "test"], ["mcp", "list"],
                ["--", "prompt", "--verbose"],
            ],
        }.items():
            for arguments in attempts:
                with self.subTest(tool=tool, arguments=arguments):
                    result = self.launch(tool, *arguments)
                    self.assertEqual(result.returncode, 126)
                    self.assertEqual(result.stdout, "")

    def test_physical_scope_and_diagnostics(self):
        for tool in ("codex", "claude"):
            for flag in ("--help", "--version"):
                self.assert_forwarded(tool, [flag], [flag], cwd=self.work)
            for cwd in (self.root, self.outside, self.escape):
                with self.subTest(tool=tool, cwd=cwd):
                    result = self.launch(tool, "--help", cwd=cwd)
                    self.assertEqual(result.returncode, 126)
                    self.assertIn("blocked", result.stderr)

    def test_binary_missing_and_recursion(self):
        for tool in ("codex", "claude"):
            binary = self.bin / tool
            binary.unlink()
            result = self.launch(tool, "--version")
            self.assertEqual(result.returncode, 127)
            binary.symlink_to(self.shims / tool)
            result = self.launch(tool, "--version")
            self.assertEqual(result.returncode, 126)
            self.assertIn("points back to the shim", result.stderr)


if __name__ == "__main__":
    unittest.main()
