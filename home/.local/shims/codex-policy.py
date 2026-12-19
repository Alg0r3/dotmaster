"""Prepare and check Dotmaster's managed Codex homes before launching."""

from contextlib import contextmanager
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import tomllib


SOURCE = Path(__file__).resolve().parents[2] / ".codex"
SYSTEM_CONFIG = Path("/etc/codex")
PROFILES = {"inspect": "workspace-read-only", "supervised": ":workspace", "unattended": "workspace-safe"}
SUPERVISED = {"granular": {
    "sandbox_approval": True, "rules": False, "mcp_elicitations": False,
    "request_permissions": False, "skill_approval": False,
}}
GITHUB_TOKEN = "GITHUB_MCP_TOKEN"
GITHUB_MCP = (
    'mcp_servers = { github = { url = "https://api.githubcopilot.com/mcp/", '
    'environment_id = "local", enabled = true, '
    'bearer_token_env_var = "GITHUB_MCP_TOKEN", default_tools_approval_mode = "prompt", '
    'enabled_tools = ["issue_read", "list_issues", "search_issues", '
    '"pull_request_read", "list_pull_requests", "search_pull_requests", '
    '"issue_write", "add_issue_comment", "create_pull_request", "update_pull_request"], '
    'tools = { issue_read = { approval_mode = "approve" }, '
    'list_issues = { approval_mode = "approve" }, search_issues = { approval_mode = "approve" }, '
    'pull_request_read = { approval_mode = "approve" }, '
    'list_pull_requests = { approval_mode = "approve" }, '
    'search_pull_requests = { approval_mode = "approve" } } } }'
)
# Keep target selection consistent with the invoking terminal. Never forward
# arbitrary Docker or Compose variables, which may contain credentials.
DEV_TARGET_ENV = {
    "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG",
    "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH",
    "COMPOSE_FILE", "COMPOSE_PATH_SEPARATOR", "COMPOSE_PROJECT_NAME",
    "COMPOSE_PROFILES", "COMPOSE_ENV_FILES", "COMPOSE_DISABLE_ENV_FILE",
    "COMPOSE_CONVERT_WINDOWS_PATHS",
}
CLIENT_ENV = {
    "PATH", "USER", "LOGNAME", "SHELL", "TERM", "COLORTERM", "LANG", "LANGUAGE",
    "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR",
    "DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS",
}


class PolicyError(Exception):
    pass


def present(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def check_policy_files(folder, *, supervised=False):
    rules = folder / "rules"
    if present(rules):
        if rules.is_symlink() or not rules.is_dir() or any(
            path.suffix == ".rules" for path in rules.iterdir()
        ):
            raise PolicyError(f"unexpected execution rules in {rules}")
    for name in (("AGENTS.override.md",) if supervised else ("hooks.json", "AGENTS.override.md")):
        if present(folder / name):
            raise PolicyError(f"unexpected override in {folder / name}")


def lock_home(state, exclusive):
    if state.resolve() != state:
        raise PolicyError("Codex state directory must not be symlinked")
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = state.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PolicyError(f"{state} must be owned by you and have mode 0700")
    descriptor = os.open(state / ".launcher.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        raise PolicyError("Codex launcher lock must be a regular file")
    try:
        fcntl.flock(descriptor, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise PolicyError("close the conflicting Codex session in this home before continuing") from error
    # Keep setup from replacing files underneath a running session.
    os.set_inheritable(descriptor, True)


def hook_config():
    """Build the shared Codex manifest and the supervised project allowlist."""
    config = tomllib.loads(Path(__file__).with_name("codex-hooks.toml").read_text())
    projects = set()
    hooks = {}
    if set(config) != {"hooks"} or not isinstance(config["hooks"], dict):
        raise PolicyError("expected a [hooks] table in codex-hooks.toml")
    for name, integration in config["hooks"].items():
        if not isinstance(integration, dict) or integration.keys() - {
            "projects", "command", "commandWindows", "events"
        }:
            raise PolicyError(f"invalid hook definition for {name}")
        events = integration["events"]
        if not isinstance(events, dict) or not events:
            raise PolicyError(f"{name} needs at least one event")
        paths = integration["projects"]
        if not isinstance(paths, list) or not paths:
            raise PolicyError(f"{name} needs an explicit project list")
        # These paths become literal arguments in shell and cmd.exe commands.
        for path in paths:
            if (not re.fullmatch(r"~/Projects/(Personal|Work)/[\w. -]+(?:/[\w. -]+)*", path)
                    or any(part in (".", "..") for part in path.split("/"))):
                raise PolicyError(f"invalid project path for {name}")
            projects.add(path[2:])
        checks = " || ".join(f'[ "$(pwd -P)" = "$HOME/{path[2:]}" ]' for path in paths)
        command = integration["command"]
        if not isinstance(command, str) or not command.strip():
            raise PolicyError(f"invalid command for {name}")
        handler = {"type": "command", "command": f"if {checks}; then\n{command}\nfi"}
        if "commandWindows" in integration:
            roots = " ".join('"%USERPROFILE%\\' + path[2:].replace("/", "\\") + '"' for path in paths)
            handler["commandWindows"] = (
                f'cmd /c for %P in ({roots}) do if /I "%CD%"=="%~P" {integration["commandWindows"]}'
            )
        for event, options in events.items():
            if not isinstance(options, dict):
                raise PolicyError(f"expected a table for {name}.{event}")
            options = options.copy()
            group = {}
            if "matcher" in options:
                group["matcher"] = options.pop("matcher")
            if options.keys() - {"timeout", "statusMessage", "additionalContextLimit", "async"}:
                raise PolicyError(f"unsupported hook options for {name}.{event}")
            group["hooks"] = [handler | options]
            hooks.setdefault(event, []).append(group)
    return projects, (json.dumps({"hooks": hooks}, indent=2) + "\n").encode()


def hook_keys(state, manifest):
    keys = set()
    for event, groups in json.loads(manifest)["hooks"].items():
        event_key = re.sub(r"(?<!^)(?=[A-Z])", "_", event).lower()
        for index in range(len(groups)):
            keys.add(f"{state}/hooks.json:{event_key}:{index}:0")
    return keys


def hook_preferences(hooks, state):
    # Codex stores per-command /hooks decisions alongside inline hook definitions.
    if not isinstance(hooks, dict) or set(hooks) != {"state"}:
        return False
    entries = hooks["state"]
    allowed = hook_keys(state, (SOURCE / "hooks.json").read_bytes())
    if not isinstance(entries, dict) or not entries.keys() <= allowed:
        return False
    for entry in entries.values():
        if not isinstance(entry, dict) or entry.keys() - {"enabled", "trusted_hash"}:
            return False
        if not isinstance(entry.get("enabled", True), bool):
            return False
        if "trusted_hash" in entry and not re.fullmatch("sha256:[0-9a-f]{64}", str(entry["trusted_hash"])):
            return False
    return True


def without_tui_state(config, state):
    if not isinstance(config, dict):
        return config
    if state.name == "dev" and hook_preferences(config.get("hooks"), state):
        config = dict(config)
        del config["hooks"]
    tui = config.get("tui", {})
    if not isinstance(tui, dict):
        return config
    remaining = tui.copy()
    if remaining.get("screen_reader_detection_done") is True:
        del remaining["screen_reader_detection_done"]
    tooltips = remaining.get("model_availability_nux")
    # Codex stores the number of times it showed each model's startup tooltip.
    if isinstance(tooltips, dict) and all(
        type(count) is int and 0 <= count < 2**32 for count in tooltips.values()
    ):
        del remaining["model_availability_nux"]
    if remaining == tui:
        return config
    config = dict(config)
    if remaining:
        config["tui"] = remaining
    else:
        del config["tui"]
    return config


def prepare_home(state, refresh, template):
    supervised = state.name == "dev"
    check_policy_files(state, supervised=supervised)
    files = {"config.toml": template.read_bytes(), "AGENTS.md": (SOURCE / "AGENTS.md").read_bytes()}
    projects = set()
    if supervised:
        projects, manifest = hook_config()
        if manifest != (SOURCE / "hooks.json").read_bytes():
            raise PolicyError("regenerate home/.codex/hooks.json with make codex-hooks")
        files["hooks.json"] = manifest
    for name, source in files.items():
        target = state / name
        exists = present(target)
        if exists and not stat.S_ISREG(target.lstat().st_mode):
            raise PolicyError(f"expected a regular file at {target}")
        if refresh or not exists:
            with tempfile.NamedTemporaryFile(dir=state, delete=False) as copy:
                temporary = Path(copy.name)
                try:
                    copy.write(source)
                    copy.close()
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
        else:
            saved = target.read_bytes()
            if saved == source:
                continue
            if name == "config.toml" and (
                without_tui_state(tomllib.loads(saved.decode()), state)
                == without_tui_state(tomllib.loads(source.decode()), state)
            ):
                continue
            raise PolicyError(f"{target} differs from Dotmaster; review it and run this mode's setup")

    return projects


def github_token(env):
    token = os.environ.get(GITHUB_TOKEN, "").strip()
    if token or not env.get("DBUS_SESSION_BUS_ADDRESS"):
        return token
    try:
        result = subprocess.run(
            ["/usr/bin/secret-tool", "lookup", "application", "dotmaster", "service", "github-mcp"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


@contextmanager
def codex_server(binary, options, env, cwd):
    def timeout(*_args):
        raise TimeoutError("Codex configuration query timed out")

    def request(method, params, identifier=None):
        message = {"method": method, "params": params}
        if identifier is not None:
            message["id"] = identifier
        server.stdin.write(json.dumps(message) + "\n")
        server.stdin.flush()
        if identifier is None:
            return None
        for line in server.stdout:
            reply = json.loads(line)
            if reply.get("id") == identifier:
                if "result" in reply:
                    return reply["result"]
                break
        raise PolicyError(f"Codex could not answer {method}; check the installed CLI and policy")

    command = [binary, "app-server", "--strict-config", *options, "--listen", "stdio://"]
    with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as server:
        previous = signal.signal(signal.SIGALRM, timeout)
        signal.alarm(20)
        try:
            request("initialize", {"clientInfo": {"name": "dotmaster", "version": "1"},
                                   "capabilities": {"experimentalApi": True}}, 0)
            request("initialized", {})
            yield request
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
            server.kill()


def inspect_config(binary, options, env, cwd):
    with codex_server(binary, options, env, cwd) as request:
        resolved = request("config/read", {"cwd": str(cwd), "includeLayers": True}, 1)
        return resolved, request("configRequirements/read", {}, 2)


def discover_hooks(binary, options, env, cwd):
    with codex_server(binary, options, env, cwd) as request:
        result = request("hooks/list", {"cwds": [str(cwd)]}, 1)
    entry, = result["data"]
    problems = entry["errors"] + entry["warnings"]
    if problems:
        raise PolicyError("Codex hook discovery failed: " + "; ".join(map(str, problems)))
    return entry["hooks"]


def validate_manifest(binary, manifest):
    # Ask Codex to parse the candidate without loading personal state or trusting commands.
    with tempfile.TemporaryDirectory() as directory:
        state = Path(directory).resolve()
        (state / "hooks.json").write_bytes(manifest)
        env = {"HOME": str(state), "CODEX_HOME": str(state), "PATH": os.defpath}
        hooks = discover_hooks(binary, [], env, state)
        expected = hook_keys(state, manifest)
        actual = {hook["key"] for hook in hooks}
        if actual != expected or len(hooks) != len(expected):
            raise PolicyError(f"unexpected hook discovery: missing {sorted(expected - actual)}, "
                              f"extra {sorted(actual - expected)}")


def validate_config(resolved, requirements, expected, state, tracked):
    if "requirements" not in requirements or requirements["requirements"] is not None:
        raise PolicyError("managed requirements are active or unrecognised; review them in your terminal")
    active = {}
    for layer in resolved["layers"]:
        if layer.get("disabledReason"):
            continue
        kind = layer["name"]["type"]
        if kind in active:
            raise PolicyError(f"multiple active {kind} configuration layers")
        active[kind] = layer
    if set(active) - {"system", "user", "sessionFlags"}:
        raise PolicyError("unexpected active project, packaged or managed configuration layer")
    user_layer = active.get("user", {})
    if (user_layer.get("name", {}).get("file") != str(state / "config.toml")
            or user_layer.get("name", {}).get("profile") is not None
            or without_tui_state(user_layer.get("config", {}), state)
            != without_tui_state(tracked, state)):
        raise PolicyError("unexpected user configuration layer")
    system_layer = active.get("system")
    if (system_layer is None or system_layer["config"]
            or system_layer["name"].get("file") != str(SYSTEM_CONFIG / "config.toml")):
        raise PolicyError("unexpected system configuration layer")
    effective = resolved["config"]
    for key in ("approval_policy", "approvals_reviewer", "default_permissions", "allow_login_shell",
                "projects", "project_root_markers", "web_search", "cli_auth_credentials_store"):
        if effective.get(key) != expected[key]:
            raise PolicyError(f"effective {key} differs from the requested policy")
    if without_unset(effective.get("permissions") or {}) != expected.get("permissions", {}):
        raise PolicyError("effective permission profile differs from Dotmaster")
    if any(effective["shell_environment_policy"].get(key) != value
           for key, value in expected["shell_environment_policy"].items()):
        raise PolicyError("effective shell environment policy differs from Dotmaster")
    if any(effective["features"].get(key) is not value
           for key, value in expected["features"].items()):
        raise PolicyError("effective feature settings differ from Dotmaster")
    if without_unset(effective.get("mcp_servers") or {}) != expected.get("mcp_servers", {}):
        raise PolicyError("effective MCP servers differ from the requested policy")
    hooks = effective.get("hooks")
    if hooks:
        # config/read includes empty lists for events without inline commands.
        if state.name != "dev" or not hook_preferences(
            {key: value for key, value in hooks.items() if value != []}, state
        ):
            raise PolicyError("unexpected inline hooks or hook preferences")
    if any(effective.get(key) for key in ("sandbox_mode", "sandbox_workspace_write", "plugins")):
        raise PolicyError("legacy sandbox settings or plugins are active")


def without_unset(value):
    # The app server includes optional fields as null in typed permission profiles.
    if isinstance(value, dict):
        return {key: without_unset(item) for key, item in value.items() if item is not None}
    return value


def check_dev_options(arguments):
    # The preflight checks managed settings. Keep overrides on the native path.
    read_only = {"mcp": {"list", "get"}, "features": {"list"}, "plugin": {"list"}}
    # Once the command is selected, session names and prompts are data.
    selected = arguments and arguments[0] in {"resume", "fork", "exec", "e", "review"}
    for index, arg in enumerate(arguments):
        if arg == "--":
            break
        if not selected and arg in read_only:
            if index != 0 or len(arguments) < 2 or arguments[1] not in read_only[arg]:
                raise PolicyError("use native codex to manage CLI configuration")
            selected = True
        if arg.startswith(("-c", "-C", "-s", "-p", "-a", "-P")) or arg.split("=")[0] in {
            "--config", "--cd", "--add-dir", "--sandbox", "--profile", "--permission-profile",
            "--ask-for-approval", "--approve-for-me", "--dangerously-bypass-approvals-and-sandbox",
            "--dangerously-bypass-hook-trust", "--yolo", "--remote", "--remote-auth-token-env",
            "--enable", "--disable", "--cloud", "--worktree", "--unattended", "--ignore-user-config",
        }:
            raise PolicyError("use native codex for permission, configuration or directory overrides")


def launch(binary, mode, arguments):
    if mode == "supervised":
        check_dev_options(arguments)
    home = Path(os.environ["HOME"]).resolve(strict=True)
    cwd = Path.cwd()
    roots = [(home / "Projects" / name).resolve() for name in ("Personal", "Work")]
    live = (home / "Projects/Personal/dotmaster").resolve()
    project = next((path for path in (cwd, *cwd.parents) if present(path / ".git")), cwd)
    if cwd.is_relative_to(live) or project.is_relative_to(live):
        raise PolicyError("launching in the live Dotmaster checkout is blocked")
    if not any(root in project.parents for root in roots):
        raise PolicyError("the checkout root must be beneath an approved projects directory")

    state_root = home / ".local/state/dotmaster/codex"
    state = state_root / {"inspect": "guarded", "supervised": "dev", "unattended": "unattended"}[mode]
    profile = PROFILES[mode]
    template = Path(__file__).with_name("codex-dev.toml" if mode == "supervised" else "codex-restricted.toml")
    original_umask = os.umask(0o077)
    if present(SYSTEM_CONFIG / "requirements.toml"):
        raise PolicyError("system requirements are present; review the managed policy in your terminal")
    check_policy_files(SYSTEM_CONFIG)
    refresh = arguments == ["setup"]
    lock_home(state, exclusive=refresh)
    hook_projects = prepare_home(state, refresh, template)

    env = {key: value for key, value in os.environ.items()
           if key in CLIENT_ENV or key.startswith("LC_")}
    if mode == "supervised":
        env.update({key: os.environ[key] for key in DEV_TARGET_ENV if key in os.environ})
    env.update(HOME=str(home), CODEX_HOME=str(state))
    uses_github = mode == "supervised" and arguments not in (["setup"], ["--help"], ["--version"])
    token = github_token(env) if uses_github else ""

    tracked = tomllib.loads(template.read_text())
    expected = deepcopy(tracked)
    expected["default_permissions"] = profile
    expected["projects"] = {str(path): {"trust_level": "untrusted"} for path in {cwd, project}}
    project_settings = ", ".join(
        f'{json.dumps(path, ensure_ascii=False)} = {{ trust_level = "untrusted" }}'
        for path in sorted(expected["projects"])
    )
    approval = '"never"'
    expected["approval_policy"] = "never"
    if mode == "supervised":
        granular = SUPERVISED["granular"] | {"mcp_elicitations": bool(token)}
        expected["approval_policy"] = {"granular": granular}
        categories = ", ".join(f"{key} = {str(value).lower()}"
                               for key, value in granular.items())
        approval = f"{{ granular = {{ {categories} }} }}"
    options = [
        "--config", f"projects = {{ {project_settings} }}",
        "--config", f"approval_policy = {approval}",
        "--config", 'approvals_reviewer = "user"',
        "--config", f'default_permissions = "{profile}"',
    ]
    if mode == "supervised" and cwd == project and cwd in (home / path for path in hook_projects):
        options.extend(["--config", "features.hooks=true"])
        expected["features"]["hooks"] = True
    if mode != "supervised" and live != home / "Projects/Personal/dotmaster":
        expected["permissions"]["workspace-safe"]["filesystem"][str(live)] = "deny"
        options.extend(["--config", f'permissions.workspace-safe.filesystem = '
                        f'{{ {json.dumps(str(live), ensure_ascii=False)} = "deny" }}'])
    if token:
        options.extend(["--config", GITHUB_MCP])
        expected.update(tomllib.loads(GITHUB_MCP))

    resolved, requirements = inspect_config(binary, options, env, cwd)
    validate_config(resolved, requirements, expected, state, tracked)
    if arguments in (["setup"], ["policy-check"]):
        print(f"Codex {mode}: {profile}, {approval}, user reviewer, state at {state}")
        if token:
            print("GitHub MCP enabled")
        return

    if token:
        env[GITHUB_TOKEN] = token
    if arguments[:1] in (["mcp"], ["exec"], ["e"]):
        command = [binary, *options, *arguments]
    elif arguments[:1] == ["review"]:
        # Native review uses the non-interactive in-process app server. Its
        # dispatcher forwards top-level config overrides to that execution path.
        command = [binary, *options, "review", "--strict-config", *arguments[1:]]
    else:
        # Resume takes its own launch options. Pin the cwd and permission settings
        # so a saved thread cannot supply them through the current-directory picker.
        resume = arguments[:1] == ["resume"]
        command = [binary, *(["resume"] if resume else []), "--strict-config",
                   "--no-daemon", "--cd", str(cwd), *options]
        if mode != "supervised":
            command.extend(["--ask-for-approval", "never"])
        command.extend(arguments[1:] if resume else arguments)
    # The TUI needs the X11 authority path for image paste on XWayland.
    if "XAUTHORITY" in os.environ:
        env["XAUTHORITY"] = os.environ["XAUTHORITY"]
    os.umask(original_umask)
    os.execve(binary, command, env)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--render-hooks"]:
            _, manifest = hook_config()
            validate_manifest(Path.home() / ".local/bin/codex", manifest)
            sys.stdout.buffer.write(manifest)
            sys.exit(0)
        binary_path, selected_mode, *forwarded = sys.argv[1:]
        launch(binary_path, selected_mode, forwarded)
    except (PolicyError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"codex launcher: {error}", file=sys.stderr)
        sys.exit(126)
