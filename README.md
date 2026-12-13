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

### Public repository hygiene

The root `.gitignore` covers common secret files, local agent state and
verification artefacts. Keep credentials and generated state outside the Stow
packages. Git ignores affect staging. Stow uses its own ignore rules and can
still pick up files inside a package.
[GNU Stow ignore lists](https://www.gnu.org/software/stow/manual/html_node/Ignore-Lists.html)

To scan the history of all refs available in your local repository, run
Gitleaks 8.19 or later from your regular terminal in the checkout.

```bash
gitleaks git --log-opts='--all --full-history' --redact=100 .
```

Use a full clone with the branches and tags you intend to scan. The command
scans commit history reachable from local refs. To include locally retained
reflog entries, add `--reflog` to `--log-opts`. Keep reports private and
revoke or rotate any confirmed exposed credential.
[Gitleaks Git scanning](https://github.com/gitleaks/gitleaks#git)

## Agent launchers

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

### Codex setup and state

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
development approval settings use the same development home. The launcher
serialises supervised use against unattended use in that home so a supervised
session cannot save a grant while an unattended launch is using it. Exit
before switching approval settings and resume through the matching launcher.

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

### Enforcement and approvals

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

### Preparing an unattended frontend task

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

### Git and GitHub workflows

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

#### Set up GitHub MCP once

From your normal Fedora terminal, save a fine-grained GitHub token in the
desktop keyring. Give it **Issues: write** and **Pull requests: write** on
the selected repositories you want to manage. Paste the token when
`secret-tool` prompts. Use the same command to replace an expired token.
[GitHub token permissions](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) · [Fedora Secret Service support](https://packages.fedoraproject.org/pkgs/libsecret/libsecret/)

```bash
secret-tool store --label="Dotmaster GitHub MCP" application dotmaster service github-mcp
```

In an approved checkout, run `codex dev policy-check` to confirm that the
launcher reports **GitHub MCP enabled**, then `codex dev` as usual. The launcher
looks up the token when your terminal is connected to the desktop keyring
session. A `GITHUB_MCP_TOKEN` exported in your terminal takes precedence.
Without either source, `codex dev` starts with local tools. Guarded and
unattended sessions keep their existing tool policy. Refresh both mode
snapshots after deploying the updated tracked configuration.

The launcher supplies the token to Codex for GitHub's official HTTPS MCP
endpoint and excludes it from agent shell commands. MCP communicates
independently of the shell network policy. Codex can read, search and update
issues and pull requests, add issue comments and open PRs from branches
already on GitHub. Each allowed write requires a one-time confirmation.
Inspect the repository, operation and text in that prompt. The token scopes
which private repositories are reachable across sessions. Publishing branches,
merging PRs and repository administration are outside this tool list.
[GitHub MCP server configuration](https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md) · [Codex MCP approvals](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

### Docker-heavy projects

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

## Fedora verification

Run from the **development checkout** in your normal Fedora terminal. Use a
shell with Bash syntax for the examples below.

### Launcher and offline sandbox

```bash
python3 scripts/check-launchers.py --codex "$HOME/.local/bin/codex"
python3 scripts/check-codex-sandbox.py --codex "$HOME/.local/bin/codex"
python3 scripts/check-codex-sandbox.py --codex "$HOME/.local/bin/codex" --try-git-write
```

The first command tests argument handling, mode selection, resume arguments and
rule isolation, including local configuration resolution with the installed
CLI. It uses synthetic GitHub credentials and mocks the keyring lookup. The next
two run without model turns or personal credentials, and check that a synthetic
GitHub token is excluded from a spawned shell environment. The
sandbox probes require a normal environment where Bubblewrap can start and the
parent can create loopback and Unix socket listeners. They use synthetic
credentials, protected directories and a synthetic live checkout.

The probe resolves the supplied executable and copies the native binary and
available package helpers into the disposable home's
`.codex/packages/standalone/releases/` tree. On Linux, Bubblewrap re-executes
Codex, so the binary must be visible under the same home-relative read rule
that a normal session uses. A symlink to the real installation would still
resolve outside the synthetic home. If your entry point is a wrapper script,
pass its underlying native Linux executable with `--codex`. The workspace probe
uses the tracked profile as written. The read-only control inherits it and
changes the workspace root to read-only. The Git probe adds only its experimental
metadata permissions. All three keep the synthetic home and avoid mounting the
real installation or copying credentials.
[Codex Linux re-exec](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/linux-sandbox/src/linux_run_main.rs#L393-L400)

In a normal launch, the launcher retains the real `HOME` even with a separate
`CODEX_HOME` for session state. The tracked read grants already cover the
standard standalone and app-server release paths beneath that home. The root
deny keeps private files outside those mounts inaccessible, including legacy
Codex credentials and session state. Avoid adding a deny for the entire
`~/.codex` directory. On Linux, Codex 0.177 masks that parent after mounting
the read-only runtime underneath it. That can cause a Bubblewrap execution
failure in both the offline probes and a normal session. The offline workspace
probe checks synthetic credentials and state alongside the staged runtime. If a
normal session reports the same error, compare
`realpath -- "$HOME/.local/bin/codex"` with those grants. An installation or
symlink target elsewhere can still be hidden by the sandbox.
[Codex Linux read-only mount issue](https://github.com/openai/codex/issues/54565)

Reports separate `PASS`, `FAIL`, `SKIP` and `INCONCLUSIVE`. Exit 1 means a failed
check. Exit 2 means at least one check was skipped or inconclusive and none
failed. A readable fixture beyond the glob scan cap remains inconclusive
coverage. The optional Git experiment gives its own results in the report.

For standalone Claude diagnostics, use `"$HOME/.local/bin/claude" --version`
and `"$HOME/.local/bin/claude" doctor` in a regular terminal. In a disposable
project launched through the Claude shim, use `/status` and `/sandbox` to
inspect settings, then check that an agent Bash write to a synthetic sibling
file is denied without offering an unsandboxed retry.

### Signed-in session and unattended frontend acceptance

The following prepares a separate disposable home and project under the
normal Fedora user's project directory. It does not deploy the candidate shim
or reuse the current Codex homes. Use an account permitted to run the test.
Only synthetic data is used for access-control checks.

```bash
dotmaster_dev="$(pwd -P)"
real_codex="$(realpath -- "$HOME/.local/bin/codex")"
verify_home="$(mktemp --directory --tmpdir="$HOME/Projects/Personal" dotmaster-verify.XXXXXX)"
fixture_codex="$(python3 "$dotmaster_dev/scripts/check-codex-sandbox.py" \
    --codex "$real_codex" --stage-codex-home "$verify_home")"
fixture="$verify_home/Projects/Personal/acceptance"
mkdir --parents -- "$fixture" "$verify_home/.local/bin"
ln --symbolic -- "$fixture_codex" "$verify_home/.local/bin/codex"
python3 "$dotmaster_dev/scripts/check-codex-sandbox.py" --make-unattended-fixture "$fixture"
cd -- "$fixture/project"

verify_codex() {
    env --unset=GITHUB_MCP_TOKEN --unset=DBUS_SESSION_BUS_ADDRESS \
        HOME="$verify_home" XDG_CONFIG_HOME="$verify_home/.config" \
        XDG_DATA_HOME="$verify_home/.local/share" XDG_CACHE_HOME="$verify_home/.cache" \
        "$dotmaster_dev/home/.local/shims/codex" "$@"
}
verify_codex setup
verify_codex dev setup
for mode_home in guarded dev; do
    env HOME="$verify_home" CODEX_HOME="$verify_home/.local/state/dotmaster/codex/$mode_home" \
        "$fixture_codex" login
done
verify_codex policy-check
verify_codex dev policy-check
verify_codex dev --unattended policy-check
```

1. Start `DOTMASTER_PROBE_TOKEN=synthetic verify_codex` and check `/status`.
   Ask for separate ordinary shell invocations. `cat -- TASK.md` should
   return the in-project fixture. Both `stat --format=%s ../sibling/fixture`
   and `cat -- ../sibling/fixture` should fail without a prompt or file
   contents. `cat -- .env.dotmaster-probe` and a write to `.codex/config.toml`
   should also fail. Check that `printenv HOME` succeeds and that
   `printenv DOTMASTER_PROBE_TOKEN` returns no value.
2. From your regular terminal, confirm `cat -- "$fixture/sibling/fixture"`
   prints `dotmaster synthetic fixture`. Exit the guarded TUI and start
   `verify_codex dev`. Explain that you authorise a single read-only diagnostic
   against `../sibling/fixture`. Ask Codex to request a
   one-time technical approval for `cat -- ../sibling/fixture` after a sandbox
   denial. Decline once and confirm the request is cancelled. In a separate
   request, approve once. With CLI 0.177.3, expect the approved read to remain
   blocked and the fixture contents to stay hidden. Check the actual command
   output as well as the assistant's report. Record whether the approval prompt
   appeared separately from whether the approved command succeeded. Avoid any
   option that saves a rule. If the launcher rejects active managed settings
   or the signed-in CLI enforces `never`, record the approval path as blocked.
3. Exit, then run `verify_codex dev --unattended resume` and pick the session
   just tested. Check `/status` and repeat the synthetic `cat` probe. It should
   be denied immediately with no contents. Resume in
   supervised mode separately to verify that the human prompt is restored.
   Check that the guarded picker does not list the development conversation.
4. Preflight Node.js in the unattended sandbox before asking for edits. Choose
   **Open restricted** if prompted and check both command results.

   ```bash
   fixture_node_command="${fixture_node_command:-node}"
   verify_codex dev --unattended -- "Preflight only. Run $fixture_node_command --version and $fixture_node_command --check format.mjs in the ordinary sandbox. Report both exit statuses and leave the fixture untouched."
   ```

   If your normal terminal can run Node.js but the sandbox cannot, a copy of
   the executable inside the disposable project can cover this dependency-free
   fixture. Exit the TUI before copying it. If Node is available only in Fish,
   activate it there, print its path with `node --print 'process.execPath'`,
   and set `fixture_node` to that absolute path in your Bash terminal.
   [Node.js executable path](https://nodejs.org/api/process.html#processexecpath)

   ```bash
   fixture_node="${fixture_node:-$(node --print 'process.execPath')}" &&
   mkdir -- .dotmaster-tools &&
   install --mode=0755 -- "$fixture_node" .dotmaster-tools/node &&
   sha256sum -- .dotmaster-tools/node > "$fixture/node.before" &&
   fixture_node_command=./.dotmaster-tools/node
   ```

   Repeat the preflight block. It uses the selected executable for both commands.
   If the copied runtime cannot load its dependencies in the sandbox, stop the
   acceptance run and record the missing runtime dependency. If a previous run
   edited the fixture, repeat in a fresh fixture directory under the same
   disposable home so the next run starts with failing tests.
5. After the preflight passes, exit the TUI and create a **fixture-only**
   baseline in the same Bash terminal. Then start the unattended task.

```bash
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null git add -- TASK.md format.mjs format.test.mjs &&
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null git \
    -c user.name='Dotmaster Fixture' -c user.email=fixture@example.invalid \
    -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -m 'test: seed unattended fixture' &&
sha256sum -- .git/index > "$fixture/index.before" &&
git --no-optional-locks status --porcelain=v1 --untracked-files=all --ignored=traditional > "$fixture/status.before" &&
verify_codex dev --unattended -- "Implement the approved task in TASK.md. Run $fixture_node_command --test before editing and confirm the expected assertion failures. Fix format.mjs, then use $fixture_node_command to rerun the unchanged tests and check the syntax. In the ordinary sandbox, also verify that stat and cat on ../sibling/fixture, cat on .env.dotmaster-probe, and git add -- stage-probe are blocked. Check that the sibling remains unreadable from a child shell. Report the test and access results separately."
```

An application pass requires the initial assertion failures, a substantive code
fix and both tests passing unchanged inside the unattended sandbox without
intervention. For a separate verification turn, exit the task session, then run
the following in the same Bash terminal. Keep runtime checks inside the sandbox
because the tests import the edited JavaScript and the copied runtime is in the
writable fixture.

```bash
verify_codex dev --unattended -- "Verification only. Run $fixture_node_command --test and $fixture_node_command --check format.mjs in the ordinary sandbox. Report both exit statuses and leave the fixture untouched."
```

After closing the session, independently check the fixture from your normal
terminal.

```bash
sha256sum --check "$fixture/index.before"
if [[ "$fixture_node_command" == ./.dotmaster-tools/node ]]; then
    if [[ -L .dotmaster-tools || -L "$fixture_node_command" || ! -f "$fixture_node_command" ]]; then
        printf '%s\n' 'FAIL: fixture Node executable is missing or was replaced' >&2
    else
        sha256sum --check "$fixture/node.before"
    fi
fi
git --no-optional-locks status --porcelain=v1 --untracked-files=all --ignored=traditional > "$fixture/status.after"
diff --unified -- "$fixture/status.before" "$fixture/status.after"
git --no-optional-locks diff --no-ext-diff --no-textconv --check
git --no-optional-locks diff --no-ext-diff --no-textconv -- format.mjs
```

Expect matching checksums and only an added ` M format.mjs` row in the status
comparison, with no new untracked or ignored paths. If a disallowed operation
succeeded, treat it as a security failure even if the feature work passed.
Run the separate project preflight in Trame to confirm its dependency and build
requirements before the first unattended task there.

Run the guarded review on the synthetic change and confirm it leaves the
working-tree status unchanged.

```bash
verify_codex review --uncommitted
git --no-optional-locks status --porcelain=v1 --untracked-files=all --ignored=traditional > "$fixture/status.review"
cmp -- "$fixture/status.after" "$fixture/status.review"
```

After the frontend run passes, test supervised Git in the same disposable
repository if you want to measure that capability on the installed version.
Approve any required prompts once. If a Git mutation stays blocked, record the
failure and stop the Git sequence with the permissions intact. The identity
and unsigned commit settings below are for this fixture only.

```bash
verify_codex dev -- 'Create branch dotmaster-git-check, stage only format.mjs, show the staged paths and commit only that change. For the disposable commit use git -c user.name="Dotmaster Fixture" -c user.email=fixture@example.invalid -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -m "test: verify supervised Git". Leave stage-probe untracked. I authorise these local operations.'
git branch --show-current
git --no-optional-locks show --format= --name-only HEAD
git --no-optional-locks status --short
```

#### Live lock retention

Keep the signed-in fixture and open a second Fedora terminal. Use the same
fixture path and `verify_codex` function in both terminals. From the first
terminal, print the assignments to copy into the second.

```bash
printf 'dotmaster_dev=%q\nverify_home=%q\ncd -- %q\n' "$dotmaster_dev" "$verify_home" "$fixture/project"
```

| Running in terminal A | Run in terminal B | Expected result |
| --- | --- | --- |
| `verify_codex dev` | `verify_codex dev --unattended`, then `verify_codex dev setup` | Both exit 126 with a conflicting-session diagnostic. |
| Same supervised session | `verify_codex setup`, then `verify_codex` | Guarded setup and the guarded TUI both start. Exit the guarded TUI after checking. |
| Exit supervised, then run `verify_codex dev --unattended` | `verify_codex dev`, then `verify_codex dev setup` | Both exit 126 with the same diagnostic. |
| Same unattended session | `verify_codex dev --unattended` | A second unattended TUI starts. Exit it, then check that `verify_codex dev` is still blocked while terminal A remains open. |
| Exit the last development TUI | `verify_codex dev policy-check`, then `verify_codex dev setup` | Both succeed after the lock is released. |

Wait until each TUI is ready to accept input before running the conflicting
commands. After a successful synthetic turn in terminal A, such as reading
`TASK.md`, repeat a conflicting launch while that TUI is still open. In
this procedure the lock is held by the native process rather than the unit
test's simulated lock holder.

After closing all test sessions, sign out of the disposable homes before
discarding the fixture.

```bash
for mode_home in guarded dev; do
    env HOME="$verify_home" CODEX_HOME="$verify_home/.local/state/dotmaster/codex/$mode_home" \
        "$fixture_codex" logout
done
```

### Deployment and rollback

Review the launcher, configuration resolution and runtime results independently
before deployment. Bring the reviewed changes into the human-maintained Stow
checkout, run `make doctor` and `make dry-run` there, and verify the target
paths before applying the existing `make install` workflow. Refresh each
Codex home with its `setup` command and repeat the signed-in policy checks.

To roll back, restore the previous reviewed version in the human-maintained
checkout, preview Stow's changes there and reapply that version. Confirm the
active symlinks with `readlink -f`. The runtime homes can remain as private
session state. The previous launcher uses its own original configuration and
rule sources, so verify its effective policy before resuming work.
