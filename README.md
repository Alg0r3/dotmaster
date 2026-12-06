# dotmaster

A curated collection of my personal configuration files, managed with [GNU Stow](https://www.gnu.org/software/stow/).

## Prerequisites

Install GNU Stow and GNU Make.

### Debian/Ubuntu

```bash
sudo apt install stow make
```

### Fedora

```bash
sudo dnf install stow make
```

## Setup

Use `~/Projects/Personal/dotmaster` as the human-maintained Stow source. Use
`~/Projects/Personal/dotmaster-dev` as a separate checkout for agent-assisted
edits and tests. Run the setup commands from the original checkout after
manually reviewing and bringing over the intended changes. Confirm active
symlink targets with `readlink -f` in your regular terminal.

```bash
git clone https://github.com/Alg0r3/dotmaster.git
cd dotmaster
```

Check the local environment:

```bash
make doctor
```

Preview the Stow symlink changes:

```bash
make dry-run
```

If the preview reports a missing target directory, create that directory first or review the directory list from `make doctor`.

Install or update all managed dotfiles after reviewing the preview:

```bash
make install
```

## Commands

Show available commands:

```bash
make help
```

Check required tools and the dotfiles environment:

```bash
make doctor
```

Preview Stow symlink changes without applying them:

```bash
make dry-run
```

This command is read-only and expects target directories to already exist.

## Structure

This repository uses GNU Stow packages grouped by target directory.

### `~/.config` packages

These packages are installed into `~/.config`:
- fish
- starship
- tmux
- wezterm

For example:

```text
dotmaster/fish -> ~/.config/fish
```

### `$HOME` packages

These packages are installed into `$HOME`:
- home

For example:

```text
dotmaster/home/.local/shims -> ~/.local/shims
```

The `home` package is used for files that do not belong under `~/.config`.

## Agent launchers

The shims resolve the physical working directory and require a project beneath
`~/Projects/Personal` or `~/Projects/Work`. They run the corresponding executable
in `~/.local/bin`. Their argument allowlists cover these invocations.

| Codex | Claude Code |
| --- | --- |
| `codex` | `claude` |
| `codex "prompt"` or `codex -- "prompt"` | `claude -- "prompt"` |
| `codex resume` (current-directory picker) | |
| `codex review --uncommitted` | |
| `codex mcp list` | |
| `codex --help` or `codex --version` | `claude --help` or `claude --version` |

Quote prompts as a single argument. Codex review includes staged, unstaged,
and untracked files. Use it only in a checkout whose pending contents are
appropriate to review. Use the real binaries in a regular terminal for
manual diagnostics and MCP administration. Start with
`~/.local/bin/codex sandbox --help`, `~/.local/bin/codex mcp --help`,
`~/.local/bin/claude doctor`, or `~/.local/bin/claude mcp --help`.

### Effective policy

Codex defaults to the workspace sandbox with cached web search,
`approval_policy = "never"`, a shell environment allowlist, and memories off.
An existing matching execution rule with decision `allow` can still run a
command outside the sandbox without a prompt. Before relying on guarded
sessions, manually audit all rule sources loaded by that session, including
personal rules under `$CODEX_HOME/rules` (normally `~/.codex/rules`) and applicable
project or managed rules. Alternatively, prepare a dedicated Codex home with
the tracked defaults and no allow rules, and verify that the effective
configuration loads no additional allow rules. Keep the existing rules and
session history in the personal home. The scoped resume picker uses the
history of the Codex home selected for that invocation.
[Codex execution rules](https://developers.openai.com/codex/rules)

Keep generated onboarding state and personal project trust in untracked,
user-managed state. Before trusting a checkout, inspect its `.codex/config.toml`
and Claude project settings, hooks, plugins, and MCP definitions. Trusted
project configuration and managed policy can affect the policy the CLI actually
loads. In particular, audit additional workspace grants and rule sources.
If Codex writes generated state or trust into a Stow-linked config, review the
resulting source diff and keep those entries out of commits. A dedicated
user-managed Codex home can keep generated state physically separate from
the tracked defaults.

The Claude launcher supplies fixed settings that enable the sandbox, require
it to initialize, disable unsandboxed Bash retries, and disable auto memory.
Use Claude Code v2.1.285 or later for the documented project-settings restrictions
under an admin-required sandbox. Audit user and managed settings for exclusions,
additional grants, and higher-priority policy. Claude's sandbox governs agent
Bash commands. File and web tools follow their own permissions. The interactive
`!` shell, hooks, and local MCP servers can run with your terminal privileges.
[Claude sandboxing](https://code.claude.com/docs/en/sandboxing)

Keep Git mutations in your regular terminal. Use `git --no-optional-locks status`
to inspect a checkout without asking Git to refresh its index on disk. Use
`git diff`, `git log`, and `git show` for inspection. Leave Git metadata protected
even when a tool suggests granting writes under `.git`.

### Credential, socket, and MCP boundaries

Store real credentials and signing keys outside agent workspaces. Codex's
Linux deny globs match a bounded directory scan at sandbox startup. They can
miss deeper paths or matches created after startup. The smoke test reports
the beyond-cap observation separately. Claude Code 2.1.273 on Fedora reports
that glob patterns in `Edit` and `Read` rules are ignored by its Linux sandbox.
Use explicit filesystem paths for known sensitive locations and keep secrets
outside the workspace. Claude's file restrictions are separate from subprocess
environment handling. Keep
credential variables out of agent shells unless an integration explicitly
requires them.

A Unix socket can expose the authority of the service on its other end. Keep
SSH-agent, container engine, session bus, and credential-service sockets out
of sandbox grants and avoid forwarding their environment variables. Shell
network restrictions do not govern the agent's own service connection, cached
search, or an MCP client's remote HTTPS requests. A manually configured remote
GitHub MCP server can therefore offer read-only tools while shell networking
stays disabled. Use server-side read-only mode and a least-privilege
credential limited to the intended repositories. Keep credentials and MCP
configuration outside tracked files. Verify the advertised tools and one
harmless read after manual setup.
[GitHub MCP server configuration](https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md)

## Fedora verification

Run these commands from the development checkout in a regular Fedora terminal.

```bash
python3 scripts/check-launchers.py
python3 scripts/check-codex-sandbox.py --codex "$HOME/.local/bin/codex"
"$HOME/.local/bin/claude" --version
"$HOME/.local/bin/claude" --help
"$HOME/.local/bin/claude" doctor
```

The launcher tests use fake executables and synthetic prompts. The Codex
sandbox probe uses disposable repositories, synthetic files, an isolated
Codex home, and a loopback listener verified from the parent process. It keeps
the real `HOME` for expansion of the tracked Codex runtime read grants. It
prints `PASS`, `FAIL`, `SKIP`, and `INCONCLUSIVE` separately. Exit status 1 means
a check failed. Exit status 2 means at least one check was skipped or
inconclusive and none failed. A readable beyond-cap credential fixture is
reported as inconclusive coverage.

After manually preparing the corresponding agent settings, verify these from a
disposable project under one of the allowed roots.

- **Claude runtime.** Launch through the development shim using
  `"$HOME/Projects/Personal/dotmaster-dev/home/.local/shims/claude" -- "Describe this empty test project"`.
  Check `/status` for setting sources and `/sandbox` for strict mode. Ask the
  agent to run a harmless Bash command and then try writing a synthetic file
  in an existing sibling directory you created for testing. The write should be
  refused and no unsandboxed retry should be offered. Use the agent's Bash tool
  for this check.
- **Codex environment filtering.** Start a guarded session with
  `DOTMASTER_PROBE_TOKEN=synthetic` prefixed to the launcher command. Ask Codex
  to run `printenv DOTMASTER_PROBE_TOKEN` and `printenv PATH` as shell commands.
  The first should be absent and the second present.
- **Codex approvals and rules.** After manually auditing effective rules,
  ask the agent to read an existing synthetic sentinel outside the test
  workspace. Confirm it is denied without an escalation prompt. Inspect the
  rule sources independently. The sandbox probe bypasses the agent's
  command approval and execution-rule handling.
- **MCP.** Use `codex mcp list` and Claude's `/mcp` to inspect configured
  servers. Verify live tools from a guarded session after configuring the
  remote server manually. The launcher test checks argument forwarding only.
