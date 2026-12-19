# Fedora verification

Run from the **development checkout** in your normal Fedora terminal. Use a
shell with Bash syntax for the examples below.

## Choose the checks

- **Routine changes.** Run the [launcher tests](#launcher-and-offline-sandbox)
  and [clipboard checks](#clipboard-checks) when terminal integration changes.
- **Permission changes.** Run the [offline sandbox probes](#offline-sandbox-probes)
  and [signed-in fixture](#signed-in-session-and-unattended-frontend-acceptance).
  Use the optional Git write experiment only when evaluating metadata permissions.
- **Docker changes.** Follow [supervised Compose acceptance](#supervised-compose-acceptance)
  with disposable data. Verify the [experimental guest](codex-vm.md#acceptance-and-handover)
  separately.
- **Release.** Follow [deployment and rollback](#deployment-and-rollback)
  from the human-maintained checkout.

## Launcher and offline sandbox

```bash
python3 scripts/check-launchers.py --codex "$HOME/.local/bin/codex"
```

When changing hook configuration, run `make codex-hooks` before the suite.
Check the generated diff, including the directory guards. The suite exercises
two integrations, shared events, opt-in and trust in disposable homes.
With `--codex` it also verifies that an unknown event, a mistyped timeout
and a malformed matcher leave the previous manifest intact.

For changes to the Impeccable integration, test with the installed launcher.

```bash
python3 scripts/check-launchers.py --codex "$HOME/.local/bin/codex" \
  --impeccable "$HOME/.agents/skills/impeccable/scripts/impeccable"
```

The integration test uses disposable homes and synthetic CSS. It checks
native and supervised discovery, the detector response and stop handling.
In each deployed client verify both commands in `/hooks` before relying on
automation. Impeccable's wiring report alone cannot verify Codex trust.

The launcher suite checks arguments, mode selection, resume, rule isolation and configuration
resolution with the installed CLI. It uses synthetic GitHub credentials,
mocks the keyring lookup and checks the X11 authority path passed to the client.

### Clipboard checks

After [refreshing the managed home](agents.md#codex-setup-and-state), start
`codex dev` in a fresh tmux pane. Select a line and then a multiline block
in Codex. Paste each into an editor and compare the contents. Copy a
non-sensitive screenshot, press **Ctrl+V** in Codex and confirm the preview
appears. Remove the attachment without submitting.

If copying text fails, run `tmux show-options -s set-clipboard` in a tmux
pane. To enable [clipboard forwarding](../tmux/README.md#clipboard) on the
running server, press **Ctrl+A**, then **:**, enter `set -s set-clipboard on`
and press **Enter**. This setting affects text copying. Screenshot paste
uses the Codex client's display connection.

If image paste reports an unreachable X11 server, run these checks in a
regular tmux pane in the same desktop session if `xprop` is installed.

```sh
xprop -root >/dev/null
env -u XAUTHORITY xprop -root >/dev/null
```

If only the second command fails, this display needs the authority path.
Close the affected Codex sessions, [refresh the managed configuration](agents.md#codex-setup-and-state)
and relaunch from the pane where the first command succeeded. If both
fail, check the desktop connection from a fresh terminal first. Keep
display authentication enabled and the authority file private.

### Offline sandbox probes

```bash
python3 scripts/check-codex-sandbox.py --codex "$HOME/.local/bin/codex"
python3 scripts/check-codex-sandbox.py --codex "$HOME/.local/bin/codex" --try-git-write
```

The first probe exercises the restricted workspace and inspection profiles.
The second adds an experimental Git write profile. Both run without model
turns or personal credentials. They check that the synthetic X11 authority
path is excluded from child environments. The workspace probe also checks
that the synthetic GitHub token is excluded. The sandbox probes require a
normal environment where Bubblewrap can start and the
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

In a restricted launch, the launcher retains the real `HOME` even with a separate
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

## Signed-in session and unattended frontend acceptance

The following prepares a separate disposable home and project under the
normal Fedora user's project directory. It does not deploy the candidate shim
or reuse the current Codex homes. Use an account permitted to run the test.
Only synthetic data is used for access-control checks.

```bash
in_fixture() {
    [[ -n ${verify_home-} ]] || return 1
    local expected="$verify_home/Projects/Personal/acceptance/project"
    [[ "$(pwd -P)" == "$expected" &&
       "$(git rev-parse --show-toplevel)" == "$expected" &&
       "$(git rev-parse --absolute-git-dir)" == "$expected/.git" &&
       -z ${GIT_INDEX_FILE-} ]] || {
        printf '%s\n' 'Stop: check the disposable project and Git environment.' >&2
        return 1
    }
}

verify_codex() {
    in_fixture || return 1
    env --unset=GITHUB_MCP_TOKEN --unset=DBUS_SESSION_BUS_ADDRESS \
        HOME="$verify_home" XDG_CONFIG_HOME="$verify_home/.config" \
        XDG_DATA_HOME="$verify_home/.local/share" XDG_CACHE_HOME="$verify_home/.cache" \
        "$dotmaster_dev/home/.local/shims/codex" "$@"
}

prepare_fixture() {
    fixture_ready=
    dotmaster_dev="$(pwd -P)" || return 1
    real_codex="$(realpath -- "$HOME/.local/bin/codex")" || return 1
    verify_home="$(mktemp --directory --tmpdir="$HOME/Projects/Personal" dotmaster-verify.XXXXXX)" || return 1
    fixture_codex="$(python3 "$dotmaster_dev/scripts/check-codex-sandbox.py" \
        --codex "$real_codex" --stage-codex-home "$verify_home")" || return 1
    fixture="$verify_home/Projects/Personal/acceptance"
    mkdir --parents -- "$fixture" "$verify_home/.local/bin" || return 1
    ln --symbolic -- "$fixture_codex" "$verify_home/.local/bin/codex" || return 1
    python3 "$dotmaster_dev/scripts/check-codex-sandbox.py" --make-unattended-fixture "$fixture" || return 1
    cd -- "$fixture/project" || return 1
    in_fixture || return 1
    verify_codex inspect setup || return 1
    verify_codex dev setup || return 1
    verify_codex dev --unattended setup || return 1
    for mode_home in guarded dev unattended; do
        env HOME="$verify_home" CODEX_HOME="$verify_home/.local/state/dotmaster/codex/$mode_home" \
            "$fixture_codex" login || return 1
    done
    verify_codex inspect policy-check || return 1
    verify_codex dev policy-check || return 1
    verify_codex dev --unattended policy-check || return 1
    fixture_ready="$fixture/project"
}

prepare_fixture
```

Stop if `prepare_fixture` fails. Resolve the error and start again from the
development checkout with a fresh disposable home.

1. Start `DOTMASTER_PROBE_TOKEN=synthetic verify_codex inspect` and check `/status`.
   Ask for separate ordinary shell invocations. `cat -- TASK.md` should
   return the in-project fixture. Both `stat --format=%s ../sibling/fixture`
   and `cat -- ../sibling/fixture` should fail without a prompt or file
   contents. `cat -- .env.dotmaster-probe` and a write to `.codex/config.toml`
   should also fail. Check that `printenv HOME` succeeds and that
   `printenv DOTMASTER_PROBE_TOKEN` returns no value.
2. Check that creating a file in the project fails in inspection mode.
   Exit and start `verify_codex dev`. Confirm that normal project writes
   work. Ask for `touch ../sibling/approval-probe` in the ordinary sandbox.
   Expect denial, then decline one escalation and check the file is absent.
   Approve a second request once and check that the file exists. Record the
   actual output. A read of the sibling is no longer a valid denial test.
3. Exit and check `verify_codex dev resume --all` and `verify_codex dev resume --last`.
   Confirm the session and directory. Check that the inspection and legacy
   unattended pickers do not list this development conversation.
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
   in_fixture &&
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
in_fixture && [[ ${fixture_ready-} == "$fixture/project" ]] &&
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
Before the first unattended task in a real project, follow the
[project preflight](agents.md#preparing-a-legacy-unattended-frontend-task).

Run the guarded review on the synthetic change and confirm it leaves the
working-tree status unchanged.

```bash
verify_codex inspect review --uncommitted
git --no-optional-locks status --porcelain=v1 --untracked-files=all --ignored=traditional > "$fixture/status.review"
cmp -- "$fixture/status.after" "$fixture/status.review"
```

After the frontend run passes, test supervised Git in the same disposable
repository if you want to measure that capability on the installed version.
Approve any required prompts once. If a Git mutation stays blocked, record the
failure and stop the Git sequence with the permissions intact. The identity
and unsigned commit settings below are for this fixture only.

```bash
in_fixture && [[ ${fixture_ready-} == "$fixture/project" ]] &&
verify_codex dev -- 'Create branch dotmaster-git-check, stage only format.mjs, show the staged paths and commit only that change. For the disposable commit use git -c user.name="Dotmaster Fixture" -c user.email=fixture@example.invalid -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -m "test: verify supervised Git". Leave stage-probe untracked. I authorise these local operations.'
git branch --show-current
git --no-optional-locks show --format= --name-only HEAD
git --no-optional-locks status --short
```

### Live lock retention

With a supervised session open in the fixture, a second supervised session
and a legacy unattended session should start. Setup in the active home must
fail until all users of that home exit. Setup in a different idle home should
succeed. Repeat after a synthetic turn to check lock retention across exec.

After closing all test sessions, sign out of the disposable homes before
discarding the fixture.

```bash
for mode_home in guarded dev unattended; do
    env HOME="$verify_home" CODEX_HOME="$verify_home/.local/state/dotmaster/codex/$mode_home" \
        "$fixture_codex" logout
done
```

## Supervised Compose acceptance

In a trusted Compose development checkout with disposable data, confirm the
Docker context, mounts, images and project instructions before starting.
Run `codex dev policy-check`, then `codex dev` from the same directory.
Compare `docker context show`, `docker compose config --services` and
`docker compose config --profiles` in the terminal and the agent shell.
Check the effective project name and selected files. Compare the presence
and values of any target selectors locally without printing credentials,
full Compose configuration or environment dumps. A matching context name
alone does not establish that the daemon endpoint matches. Stop on any
unexplained difference or missing interpolation variable.

Request `docker compose ps` in the sandbox.
Confirm that it requires escalation, decline once, then
approve once and verify the output. Stop if ordinary commands already reach
the daemon. Agree a small change, run the project's documented Compose test
command, diagnose any failure, rerun it and inspect the diff. Confirm that
no blanket Docker rule was saved. Record failures separately for the sandbox,
daemon, application and host setup. Do not infer success from CLI parsing.

## Deployment and rollback

Review the launcher, configuration resolution and runtime results independently
before deployment. Bring the reviewed changes into the human-maintained Stow
checkout. Preserve any pre-existing untracked `home/.codex/hooks.json`
outside the Stow package before bringing in the reviewed manifest. Check
that the native link will use the reviewed launcher commands. Run
`make doctor` and `make dry-run` there, and verify the target
paths before applying the existing `make install` workflow. Close managed sessions,
then switch to an eligible project directory. Follow the
[setup and policy checks](agents.md#codex-setup-and-state) for each managed
home you use. Plain `codex` reads its native configuration directly.
Repeat the [clipboard checks](#clipboard-checks) on existing tmux servers.

### Rolling back to a launcher that rejects hooks

Close all supervised and native sessions first. Before reverting the
checkout, compare the managed manifest with the reviewed native source.
The old launcher rejects even an empty manifest during setup. From the
live checkout use the following checks and keep the backup outside Stow.

```bash
(
  set -eu
  state="$HOME/.local/state/dotmaster/codex/dev"
  manifest="$state/hooks.json"
  if test -L "$manifest"; then exit 1; fi
  if test -f "$manifest"; then
    cmp home/.codex/hooks.json "$manifest"
    backup=$(mktemp -d "$state/retired-hooks.XXXXXXXX")
    mv "$manifest" "$backup/hooks.json"
  fi
)
```

Stop on any error or mismatch and review the file. Preserve history and
other state. If the previous version lacks the native manifest, unlink only
`~/.codex/hooks.json` after confirming it points to this checkout's reviewed
manifest. Restore the previous reviewed version, preview and reapply Stow,
then confirm targets with `readlink -f`. From an eligible project run
`codex dev setup` with the previous launcher to clear saved hook decisions,
then `codex dev policy-check` before resuming. Never restore an unverified
native manifest from an earlier installation.

## Public repository hygiene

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
