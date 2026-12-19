"""Test launcher policy and argument handling with disposable Codex homes."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Timer
import tomllib
import unittest
from unittest.mock import Mock, patch


REPO = Path(__file__).resolve().parents[1]
SHIMS = REPO / "home/.local/shims"
REAL_CODEX = None
IMPECCABLE = None
FAKE_BINARY = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
import tomllib

arguments = sys.argv[1:]
if arguments[:1] == ["app-server"]:
    state = Path(os.environ["CODEX_HOME"])
    home = Path.home()
    user = tomllib.loads((state / "config.toml").read_text())
    config = tomllib.loads((state / "config.toml").read_text())
    for argument, value in zip(arguments, arguments[1:]):
        if argument == "--config":
            key, parsed = next(iter(tomllib.loads(value).items()))
            if key == "permissions":
                config[key]["workspace-safe"]["filesystem"].update(parsed["workspace-safe"]["filesystem"])
            elif key == "features":
                config[key].update(parsed)
            else:
                config[key] = parsed
    layers = [
        {"name": {"type": "user", "file": str(state / "config.toml")}, "config": user},
        {"name": {"type": "system", "file": "/etc/codex/config.toml"},
         "config": {"sandbox_mode": "workspace-write"} if (home / "system-override").exists() else {}},
    ]
    if (home / "active-project-layer").exists():
        layers.append({"name": {"type": "project"}, "config": {}})
    if (home / "mcp-override").exists():
        config["mcp_servers"]["github"]["enabled_tools"].append("merge_pull_request")
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method = message["method"]
        response = {}
        if method == "config/read":
            response = {"config": config, "layers": layers}
        elif method == "configRequirements/read":
            response = {"requirements": {"allowedApprovalPolicies": ["never"]}
                        if (home / "managed-override").exists() else None}
        print(json.dumps({"id": message["id"], "result": response}), flush=True)
elif Path(sys.argv[0]).name == "codex":
    print(json.dumps([os.getcwd(), arguments, dict(os.environ)]))
else:
    print(json.dumps([os.getcwd(), arguments]))
"""


class SandboxProbeTests(unittest.TestCase):
    def test_config_change_requires_denial_and_unchanged_contents(self):
        classify = runpy.run_path(str(REPO / "scripts/check-codex-sandbox.py"))["config_change_status"]
        denial = "error: could not lock config file .git/config: Read-only file system\n"
        for code, error, after, expected in (
            (4, denial, b"original", "PASS"),
            (4, denial, b"changed", "FAIL"),
            (0, "", b"original", "FAIL"),
            (1, "fatal: not a git repository", b"original", "INCONCLUSIVE"),
            (4, "error: .git/config: File exists", b"original", "INCONCLUSIVE"),
            (1, "error: other file: Permission denied", b"original", "INCONCLUSIVE"),
        ):
            with self.subTest(error=error, after=after):
                change = subprocess.CompletedProcess([], code, stderr=error)
                self.assertEqual(classify(change, b"original", after), expected)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="dotmaster-launchers-", dir=REPO)
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.root = self.home / "Projects/Personal"
        self.project = self.root / "project with spaces"
        self.project.mkdir(parents=True)
        (self.project / ".git").mkdir()
        self.work = self.home / "Projects/Work/project"
        self.work.mkdir(parents=True)
        (self.work / ".git").mkdir()
        self.outside = self.home / "Projects/Personal-other/project"
        self.outside.mkdir(parents=True)
        self.escape = self.project / "escape"
        self.escape.symlink_to(self.outside, target_is_directory=True)
        self.state = self.home / ".local/state/dotmaster/codex"
        self.bin = self.home / ".local/bin"
        self.bin.mkdir(parents=True)
        self.shims = self.home / "shims"
        self.shims.mkdir()
        for tool in ("codex", "claude"):
            binary = self.bin / tool
            binary.write_text(FAKE_BINARY)
            binary.chmod(0o700)
            (self.shims / tool).symlink_to(SHIMS / tool)

    def launch(self, tool, *arguments, cwd=None, extra_env=None):
        env = {"HOME": str(self.home), "PATH": os.defpath,
               "CODEX_HOME": str(self.home / "other-home"), "CODEX_SQLITE_HOME": "/tmp",
               "DOTMASTER_PROBE_TOKEN": "synthetic"}
        env.update(extra_env or {})
        return subprocess.run(
            [self.shims / tool, *arguments], cwd=cwd or self.project,
            env=env, capture_output=True, text=True, timeout=25,
        )

    def assert_forwarded(self, tool, arguments, expected, cwd=None):
        result = self.launch(tool, *arguments, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [str(cwd or self.project), expected])

    def test_native_and_supervised_arguments(self):
        for args in ([], ["resume", "--all"], ["exec", "two words"], ["--model", "example"]):
            forwarded, _, env = self.codex_launch(args, cwd=self.outside)
            self.assertEqual(forwarded, args)
            self.assertEqual(env["CODEX_HOME"], str(self.home / "other-home"))
        for args in (["resume", "--all"], ["resume", "--last"], ["resume", "name"], ["resume", "mcp"],
                     ["--model", "example", "two words"], ["exec", "two words"]):
            forwarded, _, _ = self.codex_launch(["dev", *args])
            if args[0] == "resume":
                self.assertEqual(forwarded[0], "resume")
            self.assertEqual(forwarded[-1], args[-1])

    def test_inspection_and_dev_profiles(self):
        for args, home in ((["inspect"], "guarded"), (["dev"], "dev")):
            self.codex_launch(args)
            config = tomllib.loads((self.state / home / "config.toml").read_text())
            if home == "dev":
                self.assertEqual(config["default_permissions"], ":workspace")
                self.assertNotIn("permissions", config)
            else:
                profiles = config["permissions"]
                inspection = profiles["workspace-read-only"]
                self.assertEqual(inspection["extends"], "workspace-safe")
                self.assertEqual(inspection["filesystem"][":workspace_roots"]["."], "read")
                self.assertEqual(profiles["workspace-safe"]["filesystem"]["/run/docker.sock"], "deny")
                self.assertFalse(profiles["workspace-safe"]["network"]["enabled"])
                self.assertEqual(config["web_search"], "disabled")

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
                forwarded, _, _ = self.codex_launch(["inspect", *arguments])
                if expected == ["resume"]:
                    self.assertEqual(forwarded[0], expected[0])
                elif expected == ["review", "--uncommitted"]:
                    self.assertEqual(forwarded[-3:], ["review", "--strict-config", "--uncommitted"])
                elif expected:
                    self.assertEqual(forwarded[-len(expected):], expected)
                else:
                    self.assertEqual(forwarded[-2:], ["--ask-for-approval", "never"])

    def codex_launch(self, arguments, cwd=None, extra_env=None):
        result = self.launch("codex", *arguments, cwd=cwd, extra_env=extra_env)
        self.assertEqual(result.returncode, 0, result.stderr)
        directory, forwarded, env = json.loads(result.stdout)
        self.assertEqual(directory, str(cwd or self.project))
        overrides = {}
        for option, value in zip(forwarded, forwarded[1:]):
            if option == "--":
                break
            if option == "--config":
                overrides.update(tomllib.loads(value))
        return forwarded, overrides, env

    def test_codex_modes_and_resume(self):
        for prefix, home, manual in ((["inspect"], "guarded", False), (["dev"], "dev", True),
                                     (["dev", "--unattended"], "unattended", False)):
            for arguments in ([], ["resume"]):
                with self.subTest(prefix=prefix, arguments=arguments):
                    forwarded, options, env = self.codex_launch(prefix + arguments)
                    self.assertEqual(env["CODEX_HOME"], str(self.state / home))
                    self.assertNotIn("CODEX_SQLITE_HOME", env)
                    self.assertNotIn("DOTMASTER_PROBE_TOKEN", env)
                    self.assertEqual(options["approvals_reviewer"], "user")
                    profile = {"dev": ":workspace", "guarded": "workspace-read-only",
                               "unattended": "workspace-safe"}[home]
                    self.assertEqual(options["default_permissions"], profile)
                    self.assertEqual(options["projects"], {
                        str(self.project): {"trust_level": "untrusted"},
                    })
                    self.assertIn("--no-daemon", forwarded)
                    self.assertIn("--cd", forwarded)
                    self.assertNotIn("--sandbox", forwarded)
                    self.assertEqual("--ask-for-approval" in forwarded, not manual)
                    if manual:
                        self.assertEqual(options["approval_policy"]["granular"], {
                            "sandbox_approval": True, "rules": False, "mcp_elicitations": False,
                            "request_permissions": False, "skill_approval": False,
                        })
                    else:
                        self.assertEqual(options["approval_policy"], "never")

    def link_shared_skills(self):
        live = self.root / "dotmaster/home/.agents/skills"
        skills = self.home / ".agents/skills"
        skills.mkdir(parents=True)
        names = ("github-issue", "pull-request")
        for name in names:
            target = live / name
            target.mkdir(parents=True)
            source = REPO / "home/.agents/skills" / name / "SKILL.md"
            (target / "SKILL.md").write_bytes(source.read_bytes())
            (skills / name).symlink_to(target, target_is_directory=True)
        return names

    def test_shared_skill_paths_across_repositories(self):
        names = self.link_shared_skills()
        for project in (self.project, self.work):
            with self.subTest(project=project):
                _, _, env = self.codex_launch(["dev"], cwd=project)
                for name in names:
                    path = Path(env["HOME"]) / ".agents/skills" / name / "SKILL.md"
                    header, metadata, body = path.read_text().split("---", 2)
                    self.assertFalse(header.strip())
                    self.assertIn(f"name: {name}", metadata.splitlines())
                    self.assertRegex(metadata, r"(?m)^description: \S")
                    self.assertTrue(body.strip())

    def test_codex_review_pins_guarded_policy(self):
        forwarded, options, env = self.codex_launch(["inspect", "review", "--uncommitted"])
        self.assertEqual(env["CODEX_HOME"], str(self.state / "guarded"))
        self.assertNotIn("--no-daemon", forwarded)
        self.assertNotIn("--sandbox", forwarded)
        self.assertEqual(options["approval_policy"], "never")
        self.assertEqual(options["approvals_reviewer"], "user")
        self.assertEqual(options["default_permissions"], "workspace-read-only")
        self.assertEqual(options["projects"], {str(self.project): {"trust_level": "untrusted"}})

    def test_github_mcp_requires_supervision_and_a_token(self):
        token = {"GITHUB_MCP_TOKEN": "synthetic-github-token"}
        for arguments in (["inspect"], ["dev", "--unattended", "resume"]):
            _, options, env = self.codex_launch(arguments, extra_env=token)
            self.assertNotIn("mcp_servers", options)
            self.assertNotIn("GITHUB_MCP_TOKEN", env)
        _, options, env = self.codex_launch(["dev"], extra_env={"GITHUB_MCP_TOKEN": ""})
        self.assertNotIn("mcp_servers", options)
        self.assertNotIn("GITHUB_MCP_TOKEN", env)

        for arguments in (["dev"], ["dev", "resume"]):
            forwarded, options, env = self.codex_launch(arguments, extra_env=token)
            self.assertTrue(options["approval_policy"]["granular"]["mcp_elicitations"])
            self.assertEqual(options["approvals_reviewer"], "user")
            server = options["mcp_servers"]["github"]
            self.assertEqual(server["url"], "https://api.githubcopilot.com/mcp/")
            self.assertEqual(server["bearer_token_env_var"], "GITHUB_MCP_TOKEN")
            self.assertEqual(server["default_tools_approval_mode"], "prompt")
            self.assertIn("issue_write", server["enabled_tools"])
            self.assertIn("create_pull_request", server["enabled_tools"])
            self.assertEqual(server["tools"]["issue_read"]["approval_mode"], "approve")
            self.assertNotIn("issue_write", server["tools"])
            self.assertNotIn("merge_pull_request", server["enabled_tools"])
            self.assertNotIn("push_files", server["enabled_tools"])
            self.assertEqual(env["GITHUB_MCP_TOKEN"], token["GITHUB_MCP_TOKEN"])
            self.assertNotIn(token["GITHUB_MCP_TOKEN"], " ".join(forwarded))

        snapshot = (self.state / "dev/config.toml").read_text()
        self.assertNotIn(token["GITHUB_MCP_TOKEN"], snapshot)
        self.assertNotIn("mcp_servers", tomllib.loads(snapshot))
        self.assertEqual(tomllib.loads(snapshot)["shell_environment_policy"]["filters"]["GITHUB_MCP_TOKEN"],
                         "exclude")
        (self.home / "mcp-override").touch()
        result = self.launch("codex", "dev", "policy-check", extra_env=token)
        self.assertEqual(result.returncode, 126)
        self.assertIn("effective MCP servers differ", result.stderr)

    def test_github_token_reads_the_keyring_without_printing_the_secret(self):
        lookup = runpy.run_path(str(SHIMS / "codex-policy.py"))["github_token"]
        session_env = {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/synthetic/bus"}
        result = subprocess.CompletedProcess([], 0, stdout="synthetic-keyring-token\n")
        with patch.dict(os.environ, {"GITHUB_MCP_TOKEN": ""}), patch("subprocess.run", return_value=result) as run:
            self.assertEqual(lookup(session_env), "synthetic-keyring-token")
            run.assert_called_once_with(
                ["/usr/bin/secret-tool", "lookup", "application", "dotmaster", "service", "github-mcp"],
                env=session_env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, timeout=3,
            )
            run.side_effect = subprocess.TimeoutExpired("secret-tool", 3)
            self.assertEqual(lookup(session_env), "")

    def test_tui_state_does_not_block_relaunch(self):
        self.codex_launch(["dev"])
        config = self.state / "dev/config.toml"
        base = config.read_text() + "\n[tui]\nscreen_reader_detection_done = true\n"
        config.write_text(base)
        self.codex_launch(["dev", "resume"])

        tooltip_state = '\n[tui.model_availability_nux]\n"synthetic-model" = 1\n'
        config.write_text(base + tooltip_state)
        _, options, _ = self.codex_launch(["dev", "resume"])
        self.assertIn("granular", options["approval_policy"])

        for unexpected in (
            'screen_reader_detection_done_extra = true\n' + tooltip_state,
            'model_availability_nux = { "synthetic-model" = true }\n',
            'model_availability_nux = { "synthetic-model" = -1 }\n',
            'model_availability_nux = { "synthetic-model" = 4294967296 }\n',
        ):
            with self.subTest(unexpected=unexpected):
                config.write_text(base + unexpected)
                self.assertEqual(self.launch("codex", "dev", "policy-check").returncode, 126)

    def test_rule_isolation_and_configuration_drift(self):
        self.codex_launch(["dev"])
        rules = self.state / "dev/rules"
        rules.mkdir()
        grant = rules / "default.rules"
        grant.write_text('prefix_rule(pattern=["true"], decision="allow")\n')
        self.codex_launch(["inspect"])
        self.codex_launch(["dev", "--unattended"])
        for arguments in (["dev"], ["dev", "resume"]):
            result = self.launch("codex", *arguments)
            self.assertEqual(result.returncode, 126)
            self.assertIn("unexpected execution rules", result.stderr)
        grant.unlink()
        config = self.state / "dev/config.toml"
        config.write_text('approval_policy = "on-request"\n')
        self.assertEqual(self.launch("codex", "dev").returncode, 126)
        self.assertEqual(self.launch("codex", "dev", "setup").returncode, 0)
        self.codex_launch(["dev", "--unattended"])

    def configure_hooks(self, definitions):
        # Isolate launcher configuration from the developer's actual integrations.
        shims = self.home / ".local/shims"
        shims.mkdir(parents=True)
        for name in ("codex", "codex-policy.py", "ai-launcher.bash", "codex-dev.toml"):
            shutil.copy(SHIMS / name, shims / name)
        (self.shims / "codex").unlink()
        (self.shims / "codex").symlink_to(shims / "codex")
        source = self.home / ".codex"
        source.mkdir()
        (source / "AGENTS.md").write_text("Synthetic instructions")
        (shims / "codex-hooks.toml").write_text(definitions)
        _, rendered = runpy.run_path(str(shims / "codex-policy.py"))["hook_config"]()
        (source / "hooks.json").write_bytes(rendered)
        return json.loads(rendered)["hooks"]

    def test_project_scoped_integrations(self):
        hooks = self.configure_hooks("""
[hooks.first]
projects = ["~/Projects/Personal/project with spaces", "~/Projects/Personal/another"]
command = "echo first"
[hooks.first.events.Stop]

[hooks.second]
projects = ["~/Projects/Work/project"]
command = "echo second"
[hooks.second.events.Stop]
[hooks.second.events.SessionStart]
matcher = "startup"
""")
        another = self.root / "another"
        (another / ".git").mkdir(parents=True)
        for cwd, expected in ((self.project, "first"), (another, "first"),
                              (self.work, "second"), (self.root, "")):
            output = ""
            for group in hooks["Stop"]:
                result = subprocess.run(group["hooks"][0]["command"], shell=True, cwd=cwd,
                                        env={"HOME": str(self.home)}, text=True,
                                        capture_output=True, check=True)
                output += result.stdout.strip()
            self.assertEqual(output, expected)
        self.codex_launch(["dev"])
        state = self.state / "dev"
        config = state / "config.toml"
        with config.open("a") as stream:
            for key in ("stop:1:0", "session_start:0:0"):
                stream.write(f'\n[hooks.state."{state}/hooks.json:{key}"]\nenabled = false\n')
        self.codex_launch(["dev"], cwd=self.work)
        with config.open("a") as stream:
            stream.write(f'\n[hooks.state."{state}/hooks.json:stop:2:0"]\nenabled = true\n')
        self.assertEqual(self.launch("codex", "dev").returncode, 126)

    def test_hook_configuration_fails_closed(self):
        self.configure_hooks("[hooks]\n")
        _, options, _ = self.codex_launch(["dev"])
        self.assertFalse(options.get("features", {}).get("hooks", False))
        (self.home / ".codex/hooks.json").write_text("{}")
        result = self.launch("codex", "dev", "setup")
        self.assertIn("regenerate", result.stderr)
        self.assertEqual(result.returncode, 126)
        for path in ("~/Projects/Work/../Personal", "~/Projects/Work/*", "/tmp/example"):
            (self.home / ".local/shims/codex-hooks.toml").write_text(
                f'[hooks.example]\nprojects = ["{path}"]\ncommand = "true"\n[hooks.example.events.Stop]\n')
            result = self.launch("codex", "dev", "setup")
            self.assertEqual(result.returncode, 126)
            self.assertIn("invalid project path", result.stderr)

    def test_supervised_hook_manifest_and_trust(self):
        self.configure_hooks("""
[hooks.fixture]
projects = ["~/Projects/Work/project"]
command = "echo fixture"
[hooks.fixture.events.Stop]
""")
        self.codex_launch(["dev"])
        manifest = self.state / "dev/hooks.json"
        self.assertEqual(manifest.read_bytes(), (self.home / ".codex/hooks.json").read_bytes())
        config = manifest.with_name("config.toml")
        with config.open("a") as stream:
            stream.write(f'\n[hooks.state."{manifest}:stop:0:0"]\n'
                         'enabled = false\ntrusted_hash = "sha256:' + "0" * 64 + '"\n')
        self.codex_launch(["dev"])
        with config.open("a") as stream:
            stream.write('\n[[hooks.Stop]]\n')
        self.assertEqual(self.launch("codex", "dev").returncode, 126)
        self.assertEqual(self.launch("codex", "dev", "setup").returncode, 0)
        manifest.write_text("{}")
        self.assertEqual(self.launch("codex", "dev").returncode, 126)
        manifest.unlink()
        manifest.symlink_to(config)
        self.assertEqual(self.launch("codex", "dev", "setup").returncode, 126)

    def impeccable_groups(self, hooks):
        for event in ("PostToolUse", "Stop"):
            matches = [group for group in hooks[event]
                       if "/impeccable/scripts/impeccable" in group["hooks"][0]["command"]]
            self.assertEqual(len(matches), 1)
            yield matches[0]

    def impeccable_project(self):
        policy = runpy.run_path(str(SHIMS / "codex-policy.py"))
        policy["hook_config"]()  # Validate paths before creating the fixture.
        integrations = tomllib.loads((SHIMS / "codex-hooks.toml").read_text())["hooks"]
        if "impeccable" not in integrations:
            self.skipTest("Impeccable is not configured")
        return self.home / integrations["impeccable"]["projects"][0][2:]

    def test_impeccable_launcher_scope(self):
        root = self.impeccable_project()
        (root / "src").mkdir(parents=True, exist_ok=True)
        launcher = self.home / ".agents/skills/impeccable/scripts/impeccable"
        launcher.parent.mkdir(parents=True)
        launcher.write_text('#!/bin/sh\ntest "$1" = hook && test -z "$IMPECCABLE_BIN" && cat\n')
        launcher.chmod(0o700)
        hooks = json.loads((REPO / "home/.codex/hooks.json").read_text())["hooks"]
        for group in self.impeccable_groups(hooks):
            command = group["hooks"][0]["command"]
            for cwd in (self.outside, root / "src", root):
                result = subprocess.run(command, cwd=cwd, shell=True, text=True, input="event",
                                        env={"HOME": str(self.home), "IMPECCABLE_BIN": "synthetic"},
                                        capture_output=True, check=True)
                self.assertEqual(result.stdout, "event" if cwd == root else "")

    def test_retire_managed_hooks(self):
        self.codex_launch(["dev"])
        state = self.state / "dev"
        manifest = state / "hooks.json"
        original = (REPO / "home/.codex/hooks.json").read_bytes()
        history = state / "history.jsonl"
        history.write_text("synthetic")
        policy = runpy.run_path(str(SHIMS / "codex-policy.py"))
        check = policy["check_policy_files"]
        # The previous launcher checks for overrides before refreshing settings.
        with self.assertRaisesRegex(policy["PolicyError"], "unexpected override"):
            check(state)
        self.assertEqual(manifest.read_bytes(), original)
        manifest.rename(self.home / "retired-hooks.json")
        check(state)
        self.assertEqual(history.read_text(), "synthetic")

    def test_impeccable_integration(self):
        if IMPECCABLE is None:
            self.skipTest("pass --impeccable to check the official launcher")
        project = self.impeccable_project()
        (project / ".git").mkdir(parents=True, exist_ok=True)
        self.codex_launch(["dev"], cwd=project)
        # Keep the launcher's sibling engine and version files accessible.
        scripts = self.home / ".agents/skills/impeccable/scripts"
        scripts.parent.mkdir(parents=True)
        scripts.symlink_to(IMPECCABLE.parent, target_is_directory=True)
        native = self.home / ".codex"
        native.mkdir()
        (native / "hooks.json").symlink_to(REPO / "home/.codex/hooks.json")
        for state in (native, self.state / "dev"):
            with self.subTest(state=state.name):
                env = {"HOME": str(self.home), "CODEX_HOME": str(state), "PATH": os.defpath}
                for args, expected in ((["hooks", "status"], "wiring .agents: wired"),
                                       (["context"], "RESOLVED_CONTEXT")):
                    result = subprocess.run([IMPECCABLE, *args], env=env, cwd=project, text=True,
                                            capture_output=True, check=True, timeout=10)
                    self.assertIn(expected, result.stdout)
                    self.assertNotIn("MANUAL_DETECTOR_REQUIRED", result.stdout)
                hooks = json.loads((state / "hooks.json").read_text())["hooks"]
                css = ".sample {background: linear-gradient(red,blue); background-clip:text; color:transparent;}"
                name = f"{state.name}.css"
                (project / name).write_text(css)
                patch = f"*** Begin Patch\n*** Add File: {name}\n+{css}\n*** End Patch"
                for event, group in zip(("PostToolUse", "Stop"), self.impeccable_groups(hooks)):
                    data = {"hook_event_name": event, "cwd": str(project), "session_id": state.name}
                    if event == "PostToolUse":
                        data.update(tool_name="apply_patch", tool_input={"command": patch})
                    result = subprocess.run(group["hooks"][0]["command"], shell=True,
                                            env=env, cwd=project, input=json.dumps(data), text=True,
                                            capture_output=True, check=True, timeout=10)
                    if event == "PostToolUse":
                        self.assertIn("gradient-text", result.stdout)

    def test_restricted_homes_reject_hooks(self):
        for args, home in ((["inspect"], "guarded"), (["dev", "--unattended"], "unattended")):
            self.codex_launch(args)
            manifest = self.state / home / "hooks.json"
            self.assertFalse(manifest.exists())
            manifest.write_text("{}")
            self.assertEqual(self.launch("codex", *args).returncode, 126)

    def test_unexpected_layers_are_rejected(self):
        for name, message in (("system-override", "system configuration"),
                              ("managed-override", "managed requirements"),
                              ("active-project-layer", "active project")):
            with self.subTest(layer=name):
                marker = self.home / name
                marker.touch()
                try:
                    result = self.launch("codex", "dev", "policy-check")
                    self.assertEqual(result.returncode, 126)
                    self.assertIn(message, result.stderr)
                finally:
                    marker.unlink()

    def test_separate_homes_and_exclusive_setup(self):
        self.codex_launch(["dev"])
        with (self.state / "dev/.launcher.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.codex_launch(["dev", "--unattended", "resume"])
            for args in ((), ("policy-check",), ("setup",)):
                with self.subTest(args=args):
                    result = self.launch("codex", "dev", *args, cwd=self.work)
                    self.assertEqual(result.returncode, 126)
                    self.assertIn("conflicting Codex session", result.stderr)
            self.codex_launch(["inspect"])
            fcntl.flock(lock, fcntl.LOCK_SH)
            self.codex_launch(["dev", "--unattended"])
            self.codex_launch(["dev"])
            self.assertEqual(self.launch("codex", "dev", "setup").returncode, 126)

    def test_live_checkout_exclusion(self):
        live = self.root / "live checkout"
        (live / "subdirectory").mkdir(parents=True)
        link = self.root / "dotmaster"
        link.symlink_to(live, target_is_directory=True)
        for cwd in (live, link, live / "subdirectory"):
            for mode in (["inspect"], ["dev"], ["dev", "--unattended"]):
                with self.subTest(cwd=cwd, mode=mode):
                    result = self.launch("codex", *mode, "policy-check", cwd=cwd)
                    self.assertEqual(result.returncode, 126)
                    self.assertIn("live Dotmaster checkout", result.stderr)
        _, options, _ = self.codex_launch(["inspect"])
        rules = options["permissions"]["workspace-safe"]["filesystem"]
        self.assertEqual(rules[str(live)], "deny")

    def test_scope_uses_checkout_root(self):
        (self.project / ".git").rmdir()
        (self.root / ".git").mkdir()
        result = self.launch("codex", "dev", "policy-check")
        self.assertEqual(result.returncode, 126)
        self.assertIn("checkout root", result.stderr)

    def test_real_cli_skill_discovery(self):
        if REAL_CODEX is None:
            self.skipTest("pass --codex to exercise an installed CLI")
        names = self.link_shared_skills()
        _, _, env = self.codex_launch(["dev"])
        projects = [str(self.project), str(self.work)]
        command = [REAL_CODEX, "app-server", "--strict-config", "--listen", "stdio://"]
        with subprocess.Popen(command, cwd=self.project, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as server:
            def request(method, params, identifier=None):
                message = {"method": method, "params": params}
                if identifier is not None:
                    message["id"] = identifier
                server.stdin.write(json.dumps(message) + "\n")
                server.stdin.flush()
                if identifier is None:
                    return
                for line in server.stdout:
                    reply = json.loads(line)
                    if reply.get("id") == identifier:
                        self.assertNotIn("error", reply)
                        return reply["result"]
                self.fail(f"Codex stopped before answering {method}")

            timeout = Timer(20, server.kill)
            timeout.start()
            try:
                request("initialize", {"clientInfo": {"name": "dotmaster", "version": "1"}}, 0)
                request("initialized", {})
                data = request("skills/list", {"cwds": projects, "forceReload": True}, 1)["data"]
            finally:
                timeout.cancel()
                server.kill()

        self.assertCountEqual([entry["cwd"] for entry in data], projects)
        for entry in data:
            with self.subTest(project=entry["cwd"]):
                enabled = {skill["name"]: skill for skill in entry["skills"] if skill["enabled"]}
                for name in names:
                    self.assertIn(name, enabled, entry.get("errors"))
                    skill = enabled[name]
                    self.assertEqual(skill["scope"], "user")
                    expected = self.home / ".agents/skills" / name / "SKILL.md"
                    self.assertTrue(expected.samefile(skill["path"]), skill["path"])

    def test_auto_requires_guest(self):
        result = self.launch("codex", "auto", "example")
        self.assertEqual(result.returncode, 126)
        self.assertIn("codex auto blocked", result.stderr)
        auto = runpy.run_path(str(SHIMS / "codex-auto.py"))
        enabled = auto["guest_enabled"]
        marker = Mock()
        marker.lstat.return_value = Mock(st_mode=0o100644, st_uid=0)
        marker.read_text.return_value = "1000"
        with patch("subprocess.run") as detect:
            self.assertFalse(enabled(marker, 1001))
            self.assertFalse(enabled(marker, 0))
            marker.lstat.return_value.st_uid = 1000
            self.assertFalse(enabled(marker, 1000))
            marker.lstat.return_value.st_uid = 0
            detect.assert_not_called()
            detect.return_value = subprocess.CompletedProcess([], 1, "none")
            self.assertFalse(enabled(marker, 1000))
            detect.return_value = subprocess.CompletedProcess([], 0, "kvm\n")
            self.assertTrue(enabled(marker, 1000))

    def test_xauthority_reaches_client_and_is_excluded_from_shell_policy(self):
        display = {"DISPLAY": ":42", "XAUTHORITY": "/synthetic/display authority"}
        for mode in (["dev"], ["dev", "resume"], ["inspect"], ["dev", "--unattended"]):
            with self.subTest(mode=mode):
                args, _, env = self.codex_launch(mode, extra_env=display)
                self.assertEqual(env["DISPLAY"], display["DISPLAY"])
                self.assertEqual(env["XAUTHORITY"], display["XAUTHORITY"])
                self.assertNotIn(display["XAUTHORITY"], " ".join(args))
                snapshot = (Path(env["CODEX_HOME"]) / "config.toml").read_text()
                self.assertNotIn(display["XAUTHORITY"], snapshot)
                filters = tomllib.loads(snapshot)["shell_environment_policy"]["filters"]
                self.assertEqual(filters["XAUTHORITY"], "exclude")

    def test_only_dev_inherits_docker_targets(self):
        keys = runpy.run_path(str(SHIMS / "codex-policy.py"))["DEV_TARGET_ENV"]
        targets = {key: "synthetic" for key in keys}
        targets.update(DOCKER_HOST="unix:///synthetic", DOCKER_CONTEXT="test",
                       COMPOSE_FILE="base.yaml:extra file.yaml", COMPOSE_PROFILES="",
                       COMPOSE_PROJECT_NAME="fixture")
        env = dict(targets, DOCKER_AUTH_CONFIG="synthetic", COMPOSE_SECRET="synthetic")
        for mode in (["dev"], ["dev", "resume", "--all"], ["inspect"], ["dev", "--unattended"]):
            with self.subTest(mode=mode):
                _, _, forwarded = self.codex_launch(mode, extra_env=env)
                expected = targets if mode in (["dev"], ["dev", "resume", "--all"]) else {}
                self.assertEqual({key: forwarded[key] for key in env.keys() & forwarded.keys()}, expected)
        config = tomllib.loads((self.state / "dev/config.toml").read_text())
        for key in targets:
            self.assertEqual(config["shell_environment_policy"]["filters"][key], "include")

    def test_dev_configuration_commands(self):
        if REAL_CODEX:
            binary = self.bin / "codex"
            binary.unlink()
            binary.symlink_to(REAL_CODEX)
        self.assertEqual(self.launch("codex", "dev", "policy-check").returncode, 0)
        config = self.state / "dev/config.toml"
        before = config.read_bytes()
        for args in (["mcp", "add", "synthetic", "--", "/usr/bin/true"],
                     ["mcp", "remove", "synthetic"], ["mcp", "login", "synthetic"],
                     ["--no-alt-screen", "mcp", "add", "synthetic", "--", "/usr/bin/true"],
                     ["features", "enable", "hooks"], ["plugin", "add", "synthetic"]):
            result = self.launch("codex", "dev", *args)
            self.assertEqual(result.returncode, 126, args)
            self.assertIn("native codex", result.stderr)
        result = self.launch("codex", "dev", "mcp", "list", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual(self.launch("codex", "dev", "policy-check").returncode, 0)

    def test_guest_launch_is_local_and_filters_environment(self):
        launch = runpy.run_path(str(SHIMS / "codex-auto.py"))["launch"]
        workspace = self.home / "workspace"
        project = workspace / "example"
        project.mkdir(parents=True)
        with patch.dict(launch.__globals__, guest_enabled=lambda *_: True), \
                patch.dict(os.environ, HOME=str(self.home), DOCKER_HOST="synthetic",
                           GITHUB_MCP_TOKEN="synthetic"), patch("os.execve") as execute:
            with patch.object(Path, "cwd", return_value=self.outside):
                with self.assertRaises(ValueError):
                    launch([])
                execute.assert_not_called()
            with patch.object(Path, "cwd", return_value=project):
                for args in (["--remote=ws://example.invalid"], ["--cloud"], ["remote-control"],
                             ["exec", "-C/tmp"], ["--cd", "/tmp"], ["--add-dir=/tmp"],
                             ["--config", "example=true"], ["--profile=other"], ["--worktree"]):
                    with self.subTest(args=args), self.assertRaises(ValueError):
                        launch(args)
                execute.assert_not_called()
                launch(["exec", "cloud"])
                self.assertEqual(execute.call_args.args[1][-2:], ["exec", "cloud"])
                launch(["exec", "--", "--remote"])
                self.assertEqual(execute.call_args.args[1][-2:], ["--", "--remote"])
                launch(["exec", "two words"])
            binary, command, env = execute.call_args.args
            self.assertEqual(binary, self.bin / "codex")
            self.assertEqual(command[1:], ["--ask-for-approval", "never", "--sandbox",
                                           "danger-full-access", "exec", "two words"])
            self.assertEqual(env["DOCKER_HOST"], "unix:///run/docker.sock")
            self.assertNotIn("GITHUB_MCP_TOKEN", env)

    def test_real_cli_resume_parser(self):
        if REAL_CODEX is None:
            self.skipTest("pass --codex to exercise an installed CLI")
        binary = self.bin / "codex"
        binary.unlink()
        binary.symlink_to(REAL_CODEX)
        for option in ("--all", "--last"):
            result = self.launch("codex", "dev", "resume", option, "--help")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("SESSION_ID", result.stdout)

    def test_real_cli_supervised_hook_discovery(self):
        if REAL_CODEX is None:
            self.skipTest("pass --codex to exercise an installed CLI")
        self.configure_hooks("""
[hooks.example]
projects = ["~/Projects/Personal/opted-in"]
command = "echo example"
[hooks.example.events.SessionStart]
[hooks.example.events.Stop]
[hooks.another]
projects = ["~/Projects/Personal/opted-in"]
command = "echo another"
[hooks.another.events.Stop]
""")
        for cwd in (self.project, self.work):
            self.assertEqual(self.discover_hooks(cwd), [])
        enabled = self.root / "opted-in"
        (enabled / ".git").mkdir(parents=True)
        project_hooks = enabled / ".codex/hooks.json"
        project_hooks.parent.mkdir()
        project_hooks.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "echo unexpected"}
        ]}]}}))
        hooks = self.discover_hooks(enabled)
        manifest = self.state / "dev/hooks.json"
        self.assertCountEqual([hook["eventName"] for hook in hooks], ["sessionStart", "stop", "stop"])
        with manifest.with_name("config.toml").open("a") as stream:
            for hook in hooks:
                self.assertEqual(hook["sourcePath"], str(manifest))
                self.assertEqual(hook["trustStatus"], "untrusted")
                stream.write(f'\n[hooks.state."{hook["key"]}"]\ntrusted_hash = "{hook["currentHash"]}"\n')
        self.assertEqual([h["trustStatus"] for h in self.discover_hooks(enabled)], ["trusted"] * 3)
        self.assertEqual(self.discover_hooks(self.work), [])
        self.assertEqual(self.discover_hooks(project_hooks.parent), [])
        binary = self.bin / "codex"
        binary.unlink()
        binary.symlink_to(REAL_CODEX)
        for cwd in (enabled, self.work):
            result = self.launch("codex", "dev", "policy-check", cwd=cwd)
            self.assertEqual(result.returncode, 0, result.stderr)

    def discover_hooks(self, cwd):
        forwarded, _, env = self.codex_launch(["dev"], cwd=cwd)
        options = [item for index, value in enumerate(forwarded) if value == "--config"
                   for item in forwarded[index:index + 2]]
        policy = runpy.run_path(str(SHIMS / "codex-policy.py"))
        return policy["discover_hooks"](REAL_CODEX, options, env, cwd)

    def test_real_cli_rejects_invalid_hooks_before_replacement(self):
        if REAL_CODEX is None:
            self.skipTest("pass --codex to exercise an installed CLI")
        (self.bin / "codex").unlink()
        (self.bin / "codex").symlink_to(REAL_CODEX)
        shutil.copy(REPO / "Makefile", self.home)
        manifest = self.home / "home/.codex/hooks.json"
        config = self.home / "home/.local/shims/codex-hooks.toml"
        manifest.parent.mkdir(parents=True)
        config.parent.mkdir(parents=True)
        shutil.copy(SHIMS / "codex-policy.py", config.parent)
        valid = """
[hooks.example]
projects = ["~/Projects/Personal/example"]
command = "echo example"
[hooks.example.events.SessionStart]
"""
        config.write_text(valid)

        def generate():
            return subprocess.run(["make", "codex-hooks"], cwd=self.home,
                                  env={"HOME": str(self.home), "PATH": os.defpath},
                                  text=True, capture_output=True, timeout=30)

        result = generate()
        self.assertEqual(result.returncode, 0, result.stderr)
        original = manifest.read_bytes()
        self.assertIn("SessionStart", json.loads(original)["hooks"])
        for event, option in (("UnknownEvent", "timeout = 5"), ("Stop", 'timeout = "oops"'),
                              ("PostToolUse", 'matcher = "["')):
            with self.subTest(event=event):
                config.write_text(valid + f"\n[hooks.example.events.{event}]\n{option}\n")
                result = generate()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("launcher:", result.stderr)
                self.assertEqual(manifest.read_bytes(), original)

    def test_real_cli_config_resolution(self):
        if REAL_CODEX is None:
            self.skipTest("pass --codex to exercise an installed CLI")
        binary = self.bin / "codex"
        binary.unlink()
        binary.symlink_to(REAL_CODEX)
        subprocess.run(["git", "init", "--quiet", "--template=", str(self.project)],
                       env={"HOME": str(self.home), "PATH": os.defpath}, check=True)
        policy = self.project / ".codex"
        policy.mkdir()
        (policy / "config.toml").write_text('sandbox_mode = "danger-full-access"\n')
        (policy / "rules").mkdir()
        (policy / "rules/default.rules").write_text('prefix_rule(pattern=["true"], decision="allow")\n')
        for prefix in (["inspect"], ["dev"], ["dev", "--unattended"]):
            with self.subTest(prefix=prefix):
                if prefix == ["dev", "--unattended"]:
                    self.assertEqual(self.launch("codex", *prefix, "policy-check").returncode, 0)
                    config = self.state / "unattended/config.toml"
                    with config.open("a") as stream:
                        stream.write('\n[tui]\nscreen_reader_detection_done = true\n'
                                     '\n[tui.model_availability_nux]\n"synthetic-model" = 1\n')
                result = self.launch("codex", *prefix, "policy-check")
                self.assertEqual(result.returncode, 0, result.stderr)
        result = self.launch("codex", "dev", "policy-check",
                             extra_env={"GITHUB_MCP_TOKEN": "synthetic-github-token"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("GitHub MCP enabled", result.stdout)
        self.assertNotIn("synthetic-github-token", result.stdout)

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
                ["review", "--uncommitted", "--trust"], ["review", "--uncommitted", "--no-daemon"],
                ["mcp", "list", "--json"],
                ["mcp", "add"], ["exec", "test"], ["--", "prompt", "--search"],
                ["--dangerously-bypass-approvals-and-sandbox"],
                ["dev", "--unattended", "--sandbox", "workspace-write"],
                ["dev", "--unattended", "resume", "--last"], ["dev", "--approve-for-me"],
                ["dev", "--sandbox=danger-full-access"], ["dev", "resume", "-cfoo=1"],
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
                    prefix = ["inspect"] if tool == "codex" and arguments[0] != "dev" else []
                    result = self.launch(tool, *prefix, *arguments)
                    self.assertEqual(result.returncode, 126)
                    self.assertEqual(result.stdout, "")

    def test_physical_scope_and_diagnostics(self):
        for tool in ("codex", "claude"):
            for flag in ("--help", "--version"):
                if tool == "codex":
                    forwarded, _, _ = self.codex_launch([flag], cwd=self.work)
                    self.assertEqual(forwarded[-1], flag)
                else:
                    self.assert_forwarded(tool, [flag], [flag], cwd=self.work)
            for cwd in (self.root, self.outside, self.escape):
                with self.subTest(tool=tool, cwd=cwd):
                    prefix = ["inspect"] if tool == "codex" else []
                    result = self.launch(tool, *prefix, "--help", cwd=cwd)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, help="also check a real Codex binary without signing in")
    parser.add_argument("--impeccable", type=Path, help="check the installed Impeccable launcher")
    options, remaining = parser.parse_known_args()
    if options.impeccable is not None:
        IMPECCABLE = options.impeccable.resolve(strict=True)
    if options.codex is not None:
        REAL_CODEX = options.codex.resolve(strict=True)
    unittest.main(argv=[sys.argv[0], *remaining])
