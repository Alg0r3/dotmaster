# Agent launchers

The shims require a physical working directory beneath `~/Projects/Personal`
or `~/Projects/Work` and run the corresponding executable in `~/.local/bin`.
Codex also checks the checkout root and rejects the live Dotmaster checkout,
including its canonical target when accessed through a symlink.

| Invocation | Workflow |
| --- | --- |
| `codex` | Guarded workspace editing with no escalation |
| `codex dev` | Supervised development and GitHub MCP when a token is available |
| `codex dev --unattended` | The same development sandbox with escalation immediately denied |
| `codex resume`, `codex dev resume`, `codex dev --unattended resume` | Current-directory history in the selected home, with the selected policy applied at launch |
| `codex review --uncommitted`, `codex mcp list` | Guarded diagnostics and review |
| `codex policy-check`, `codex dev policy-check`, `codex dev --unattended policy-check` | Check the effective configuration without a model turn |
| `codex setup`, `codex dev setup` | Refresh reviewed configuration and instructions in the selected home |
| `codex --help`, `codex --version` | CLI diagnostics |
| `claude`, `claude -- "prompt"`, `claude --help`, `claude --version` | Claude Code with the existing launcher settings |

Supply prompts as one quoted argument. Use `-- "prompt"` for a prompt beginning
with a flag or a reserved word such as `dev`. Review includes staged, unstaged
and untracked files. Use it in a checkout whose pending contents are suitable
for review.

## Codex setup and state

The Codex launcher requires Python 3.11 or later and the CLI configuration and
resume interfaces verified with Codex CLI 0.177.3. Re-run the Fedora checks
when upgrading. It runs the TUI in the foreground without the shared daemon.
Native review in 0.177.3 and 0.177.4 creates its own in-process app server and
rejects the interactive `--no-daemon` flag. The shim passes the same guarded
configuration to that process.
[Codex CLI dispatch](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/cli/src/main.rs#L1182-L1203) · [Local exec session](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/exec/src/lib.rs#L1097-L1104)

On first use the launcher copies the reviewed `config.toml` and `AGENTS.md`
from the same Stow source as the shim. The copies live under
`~/.local/state/dotmaster/codex/guarded` and
`~/.local/state/dotmaster/codex/dev`, in separate private directories. The two
development approval settings use the same development home. Only one supervised session can
run at a time across all repositories. While it runs, other development
commands, including `codex dev policy-check`, are blocked. Multiple unattended
sessions can run together. They block supervised launches so a supervised
session cannot save a grant while an unattended session is using it.
Guarded sessions use their own home and can run alongside either mode.

Review changes to the tracked files before running `codex setup` and
`codex dev setup` again. The launcher accepts the TUI's
`screen_reader_detection_done = true` marker and its
`model_availability_nux` startup tooltip counters. Other configuration
differences still block launch. Setup refreshes only the two files. For manual
sign-in, initialise the selected home and run the native login command from
your terminal.

```bash
codex setup
codex dev setup
CODEX_HOME="$HOME/.local/state/dotmaster/codex/guarded" "$HOME/.local/bin/codex" login
CODEX_HOME="$HOME/.local/state/dotmaster/codex/dev" "$HOME/.local/bin/codex" login
```

Each login uses the CLI's file-backed credential store inside its private home.
Keep those directories out of workspaces and backups intended for sharing.
Existing login, rules and history under `~/.codex` stay there. Skills can also
be discovered from the checkout, `~/.agents/skills` and system locations.
Treat skill instructions as project input and review executable skill scripts
before using them. Project `AGENTS.md` discovery still applies.
[Authentication](https://learn.chatgpt.com/docs/auth) · [Skill discovery](https://learn.chatgpt.com/docs/build-skills)

## Enforcement and approvals

Ordinary commands use the same workspace profile in all three invocations.
It protects the Git metadata, policy directories, live checkout and known secret
paths, filters shell environment variables and disables shell networking. The
client still needs its own connection to OpenAI. Cached search and GitHub MCP
calls use separate paths. `/tmp` remains available for temporary work.
Keep real credentials outside workspaces, temporary shared storage and Git
history. Linux deny globs are bounded and evaluated at sandbox startup.
[Codex permission profiles](https://learn.chatgpt.com/docs/permissions)

The launcher marks the checkout untrusted for configuration loading and checks
the resolved configuration before launch. It rejects active project overrides,
unexpected system or managed settings, hooks and execution-rule files. The
supported setup is the personal CLI with the reviewed Dotmaster configuration.
If a signed-in workspace supplies managed requirements, the launcher stops for
review. It does not override them. This is a startup check. The supported
boundary also depends on the Codex version and host sandbox. The user can change
permissions deliberately in the TUI. A direct binary invocation can bypass the
launcher. Ordinary sandboxed commands remain subject to the OS sandbox even if
they invoke another program. Use the supported shims for agent sessions.
[Codex configuration precedence](https://learn.chatgpt.com/docs/config-file/config-basic)

A supervised escalation requires a human response. With explicit filesystem
denials, Codex CLI 0.177.3 retains the OS sandbox for approved commands. It
tries to broaden filesystem access while keeping the denials. Dotmaster's
explicit `:root = "deny"` makes Codex keep the original filesystem policy,
so a command can still fail after approval. Recheck this behaviour after CLI
updates. With profiles that allow sandbox bypass, an approved command and its
subprocesses can run with the host account's normal privileges.
[Codex 0.177.3 approved-command policy](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/protocol/src/permissions/target.rs#L41-L90)

Review the resolved operation, working directory and executable inputs. Use
**approve once**. The stock CLI may offer to persist an execution rule, which
can authorise host execution without a prompt under policies that permit
bypass, even under `never`. Dotmaster starts with no such rules and refuses
launches that find them. A user saving a rule in a running supervised session
can affect that session. Exit and review the rule before starting another
session. Automatic approval review is disabled.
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

## Preparing an unattended frontend task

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
   check, unit tests, linter, formatter check and production build. For Trame,
   use its documented Vue commands. Validate browser tests separately when the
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

Use `git --no-optional-locks status`, `git diff`, `git log` and `git show`
inside the sandbox. On CLI 0.177.3 the retained root denial can also keep Git
metadata read-only after a one-time supervised approval. If Git remains
blocked, have the user perform the authorised local mutation in their regular
terminal. Review the current index and preserve pre-existing staged work.
Review applicable hooks, filters, signing and linked metadata before any host
execution. An explicit commit request authorises that operation
conversationally, subject to the CLI's technical policy.

The experimental Git write probe runs only on a disposable standalone
repository. No Git write profile is enabled by the launcher. A profile that
writes Git metadata also grants ordinary sandbox processes the ability to
modify the permitted metadata. Linked worktrees and borrowed Git object stores
increase the scope of a write grant.
[Git repository layout](https://git-scm.com/docs/gitrepository-layout.html) · [Git hooks](https://git-scm.com/docs/githooks)

For supervised GitHub access, follow the [GitHub MCP setup guide](github-mcp.md).

## Docker-heavy projects

The development sandbox grants no Docker socket access. A rootful daemon can
confer root-level host authority. A rootless daemon running as your login user
can still mount files that the user can access. A Compose project name scopes
resource names. It does not restrict a client with access to the daemon.
[Docker daemon security](https://docs.docker.com/engine/security/) · [Compose trust model](https://docs.docker.com/compose/trust-model/)

Running Codex **on the host** against prestarted services still requires daemon
access for commands such as `docker compose exec`. For unattended work,
prepare a reviewed development environment while supervised and run **Codex
inside it**, with project files, prepared toolchains and disposable data. Run
application commands directly there. Keep the host daemon socket, personal
home, signing agents and production credentials out of the environment. Arrange
Codex sign-in and client connectivity independently of shell egress. Confirm the
Linux sandbox can initialise inside the environment, that allowed service access
works, and that tests can write their outputs. If the nested sandbox prevents
application commands from reaching the test database, provide the service
inside an independently enforced boundary and verify the resulting access before
using it unattended. Keep dependencies and images prepared before the run.

Container lifecycle while unattended requires an independently restricted
Docker environment, such as a separate non-privileged development account or a
VM. Pin the intended daemon endpoint and fail on an unavailable endpoint.
Rootless installation and migration are separate from Dotmaster setup.
[Rootless Docker](https://docs.docker.com/engine/security/rootless/) · [Docker contexts](https://docs.docker.com/engine/manage-resources/contexts/)

See [Fedora verification](verification.md) for testing, deployment and rollback.
