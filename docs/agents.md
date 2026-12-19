# Agent launchers

| Invocation | Behaviour |
| --- | --- |
| `codex` | Native CLI with its normal home, environment, options and working directory |
| `codex inspect` | Explore a checkout with read-only project access and no escalation |
| `codex dev` | Supervised workspace editing with human approval for escalation and optional GitHub MCP |
| `codex auto` | Experimental autonomous work inside a [dedicated KVM guest](codex-vm.md) |
| `codex dev --unattended` | Legacy restricted host editing without Docker or escalation |
| `codex inspect review --uncommitted` | Review staged, unstaged and untracked changes in the restricted profile |

Only the leading words `inspect`, `dev` and `auto` select a managed mode.
Use `codex -- "dev"` for a literal prompt. Plain `codex` executes
`~/.local/bin/codex` directly, even outside project directories. It inherits
the caller's environment, including exported credentials and `CODEX_HOME`.
The tracked native configuration defaults to workspace writes and on-request
approvals. Native settings, trust decisions and saved rules apply independently.
**Use `codex inspect` for unfamiliar repositories.** Plain `codex review`
also runs natively.

Managed host modes and Claude require a physical subdirectory of
`~/Projects/Personal` or `~/Projects/Work`. Managed Codex checks the checkout
root and rejects launches in the live Dotmaster checkout, including symlinks.

```bash
codex dev resume --all
codex dev resume --last
codex dev resume SESSION_ID
codex dev --model MODEL "Investigate the failing tests"
codex inspect "Explain the build without making changes"
```

`--all` opens the picker across the selected home's history. The launcher
passes the current working directory on resume. Check the directory before
editing, especially when selecting a conversation from another project.
Development forwards CLI arguments including model, image and resume options.
Use native Codex for configuration, permissions, remote endpoints and directory
overrides. Use `codex dev mcp list` or `codex dev mcp get NAME` to inspect
managed servers. Run configuration changes such as `codex mcp add` in the
native home. These changes do not update the managed templates.
For interactive approvals use the TUI. Non-interactive commands
such as `exec` have their own approval behaviour.
Restricted modes accept one quoted prompt, `-- "prompt"`, `resume`,
`setup`, `policy-check`, `--help` or `--version`. Inspection also supports
`mcp list` and `review --uncommitted`.

## Codex setup and state

The managed launcher requires Python 3.11 or later. Run the
[Fedora checks](verification.md) after upgrading Codex. The configuration
checks target CLI 0.177.3. On upgrade, close existing sessions and refresh
the selected snapshots after reviewing the tracked templates and instructions.

```bash
codex inspect setup
codex dev setup
codex dev --unattended setup
codex inspect policy-check
codex dev policy-check
codex dev --unattended policy-check
```

Managed homes are under `~/.local/state/dotmaster/codex`. Inspection reuses
`guarded`, development keeps `dev`, and legacy unattended sessions now use
`unattended`. Existing shared history stays in `dev`. Sign in separately
where needed, for example with
`CODEX_HOME="$HOME/.local/state/dotmaster/codex/unattended" "$HOME/.local/bin/codex" login`.
Keep these homes private. Setup refreshes the configuration, global instructions and, for supervised
development, the hook manifest. It takes an exclusive lock in that home. Other launches can
run concurrently. Avoid overlapping edits and never save approval rules.
The launcher accepts the TUI's screen-reader detection marker and tooltip
counters. Supervised development also accepts per-hook trust and enablement
for entries in the reviewed manifest. Other configuration drift blocks
startup until reviewed.

### Project hooks

Edit [codex-hooks.toml](../home/.local/shims/codex-hooks.toml) in the development
checkout. Each integration pairs a command with a list of project roots and
the Codex events that trigger it. After any change, follow
[Apply and verify the changes](#apply-and-verify-the-changes).

Use exact checkout roots under `~/Projects/Personal` or `~/Projects/Work`.
Names can contain letters, digits, spaces, dots, underscores and hyphens.
Launching from a subdirectory does not match the root. List each worktree
separately. Hooks can run outside the workspace sandbox. Keep credentials
out of commands.

#### Enable an existing integration for another project

To use Impeccable in both Trame and a second checkout called `example`,
replace only the `projects` line under `[hooks.impeccable]`. Keep the existing
commands and event tables.

```toml
projects = ["~/Projects/Personal/trame", "~/Projects/Personal/example"]
```

Both projects now share the same patch and end-of-turn checks.

#### Add a new integration

Append a uniquely named table and at least one event table. This example
prints a reminder when a new session starts in `example`. It leaves Trame
unchanged.

```toml
[hooks.reminder]
projects = ["~/Projects/Personal/example"]
command = 'echo "Check the release notes"'

[hooks.reminder.events.SessionStart]
matcher = "startup"
timeout = 5
```

#### Disable an integration for one project

To stop Impeccable in `example` while keeping the reminder, remove that
path from `[hooks.impeccable]` only. Keep Trame in the list.

```toml
projects = ["~/Projects/Personal/trame"]
```

If you remove the last project, delete the integration and its event tables.
An empty `projects` list is invalid. To disable all integrations, leave
only `[hooks]` in the file.

#### Apply and verify the changes

From the development checkout, regenerate the manifest and run the
[launcher checks](verification.md#launcher-and-offline-sandbox).

```bash
make codex-hooks
python3 scripts/check-launchers.py --codex "$HOME/.local/bin/codex"
```

The generator asks the installed Codex CLI at `~/.local/bin/codex` to discover
the proposed hooks in a disposable home. Discovery warnings, errors and
missing or unexpected entries stop generation and preserve the previous
manifest. This check does not execute the configured commands.

Review the generated [hooks.json](../home/.codex/hooks.json)
alongside the TOML. Each event gets a separate command group for each integration.
Codex handles event matching and trust. Use [Codex hook events](https://developers.openai.com/codex/hooks/)
for event names and matchers. The launcher rejects stale manifests in supervised mode.

Stow links the shared manifest into the native home. Supervised sessions
use a checked copy, enabling hooks only when launched at an opted-in checkout
root. Both clients can list commands for other projects. Each command checks
its own working directory before invoking its tool. Inspection and unattended
homes reject manifests.

After [deployment](verification.md#deployment-and-rollback), close supervised sessions.
From an opted-in project run
`codex dev setup`, `codex dev policy-check`, then `codex dev`. Setup resets
saved hook decisions. Review the commands in `/hooks` before trusting them.
Repeat the review separately in native Codex if you use it.

### Impeccable

Impeccable can report `wired` wherever it sees the shared manifest, including
projects outside its allowlist. Check the project list in `codex-hooks.toml`,
the working directory and the client's `/hooks` trust status before relying
on automatic checks. A wiring report alone cannot establish that a check ran.

Trame opts into `PostToolUse` for patches and `Stop` for the end of a turn.
Shell edits do not produce patch events. Review rendered screens even when
the detector is silent. On Linux the command passes only HOME and a system
PATH to the official launcher. Impeccable manages its engine and may download
a replacement. Review skill updates separately because an update can change
the executable without changing the command trusted in Codex.

## Enforcement and approvals

Inspection and legacy unattended mode use `codex-restricted.toml`. Inspection
inherits its secret denials and changes the workspace root to read-only.
Temporary storage remains available. The restricted profile sets
`glob_scan_max_depth = 12`. Linux evaluates deny globs at sandbox startup.
Files deeper than the scan limit can remain readable, including in inspection
mode. Keep credentials outside workspaces. Shell networking and
web search are disabled. The client still needs its own OpenAI connection.

Supervised development uses `codex-dev.toml` and the built-in `:workspace`
profile. This removes the explicit root and Docker socket denials that
prevented approved commands from running. **Assume broad host read access**,
including personal files and credentials. Project instructions guide behaviour
but cannot enforce confidentiality. The live checkout launch check does
not prevent a supervised command accessing it from elsewhere.

Development preserves the terminal's Docker context, host, configuration
directory and TLS settings, plus Compose file selection, project name,
profiles, environment file selection and path handling. The explicit list is
in `codex-dev.toml`. Do not put credentials in these values. Other exported
variables used for Compose interpolation may still be absent. Check the
[effective target inside the session](verification.md#supervised-compose-acceptance)
before approving changes. Restart Codex after changing terminal settings.

Use **approve once**. Check the command, working directory, scripts, Compose
files, mounts and target daemon before approval. An approved command can use
your login privileges. Rootful Docker can grant host root access. A Compose
project name does not isolate a daemon. Test on disposable data and keep
production access separate. If the CLI offers a persistent rule, decline it.
[Docker daemon security](https://docs.docker.com/engine/security/) · [Compose trust model](https://docs.docker.com/compose/trust-model/)

The launcher marks the checkout untrusted for configuration loading and checks
the resolved configuration before launch. It rejects active project overrides,
unexpected system or managed settings, unrecognised hook definitions and execution-rule files. The
supported setup is the personal CLI with the reviewed Dotmaster configuration.
If a signed-in workspace supplies managed requirements, the launcher stops for
review. It does not override them. This is a startup check. The supported
boundary also depends on the Codex version and host sandbox. The user can change
permissions deliberately in the TUI. A direct binary invocation can bypass the
launcher. Ordinary sandboxed commands remain subject to the OS sandbox even if
they invoke another program. Use the supported shims for agent sessions.
[Codex configuration precedence](https://learn.chatgpt.com/docs/config-file/config-basic)

[Approvals and sandboxing](https://learn.chatgpt.com/docs/agent-approvals-security) · [Execution rules](https://learn.chatgpt.com/docs/agent-configuration/rules)

The Claude launcher enables the sandbox, requires it to initialise, disables
unsandboxed Bash retries and disables auto memory. Use Claude Code v2.1.285 or
later for the documented project-settings restrictions under an admin-required
sandbox. Audit user and managed settings for exclusions, additional grants and
higher-priority policy. The sandbox governs agent Bash commands. File and web
tools follow their own permissions. The interactive `!` shell, hooks and local
MCP servers can run with terminal privileges. Claude Code v2.1.273 on Fedora
reported that its Linux sandbox ignored `Edit` and `Read` globs. Keep real
credentials outside agent workspaces and verify any path protections separately.
[Claude sandboxing](https://code.claude.com/docs/en/sandboxing)

## Terminal input and screenshots

In the Codex prompt, use **Ctrl+J** for a newline and **Enter** to submit.
Use **Ctrl+V** to attach an image from the clipboard. Review the attachment
before sending it.

To copy text from Codex, drag over it. If the clipboard stays unchanged,
hold **Shift** while dragging and press **Ctrl+Shift+C** to copy through
WezTerm.

For X11 and XWayland, the managed host launcher forwards `XAUTHORITY` when
set so the client can authenticate to the display. Both managed templates
exclude that variable from agent shells. This filters the environment only.
It does not guarantee that the authority file is inaccessible. See the
[clipboard checks](verification.md#clipboard-checks) for troubleshooting.

## Preparing a legacy unattended frontend task

1. Agree the implementation scope and verification commands. Use the project's
   documentation and `AGENTS.md` for its package manager, script names and
   required checks. Keep the computer awake and the terminal session running.
2. Prepare the required Node version, dependencies, native build tools and
   browser binaries while supervised. A system runtime or a project-local
   runtime is easiest to test. A version manager or browser cache under the
   home directory may be outside the sandbox. Place needed build caches in a
   reviewed workspace location when the tool supports it. For an npm workflow
   that needs a writable cache, prefix the documented script command with
   `env npm_config_cache="$PWD/.cache/npm"`. Use synthetic values or explicitly
   designated non-sensitive configuration for tests.
3. Run `codex dev --unattended policy-check` from the checkout, then start or
   resume in unattended mode and run the project checks once **from the agent's
   shell** before leaving. Start with `node --version`, the package manager's
   version, and `git --no-optional-locks status --short`. Run the actual type
   check, unit tests, linter, formatter check and production build.
   Validate browser tests separately when the
   runner and required services work within the sandbox. A server that needs
   loopback, an unavailable browser binary or an Android SDK outside the
   allowed paths can block those checks. Record any such requirement before
   leaving. A command working in your terminal only proves host readiness.
4. Ask Codex to run and rerun checks autonomously, and to preserve the failing
   output if a blocker cannot be resolved in scope. Dependency downloads,
   unavailable services and out-of-sandbox checks can leave essential
   verification incomplete. Continue independent work and review the blocker
   when you return.

In Codex CLI 0.177.3 on Linux, the network-off profile also blocks shell loopback
connections. Browser tests that require a local HTTP server therefore need an
independently isolated environment with that service access.
[Linux network filter in Codex CLI 0.177.3](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/linux-sandbox/src/seccomp.rs)

## Git and GitHub workflows

Inspect the working tree and index before edits. Review applicable hooks,
filters and signing before approving Git mutations. Obtain explicit authority
for commits, pushes and merges. The optional Git metadata probe only runs in
a disposable repository.

Managed host sessions omit `SSH_AUTH_SOCK` from the client environment.
A local commit can succeed while an SSH push fails with
`Permission denied (publickey)`. Approving the command does not restore the
terminal's SSH agent connection. If the remote relies on that agent, review
the branch and upstream with `git status --short --branch` and run the
authorised push from your regular terminal. GitHub MCP authenticates
separately and cannot publish a local branch.

For supervised GitHub access, follow the [GitHub MCP setup guide](github-mcp.md).
