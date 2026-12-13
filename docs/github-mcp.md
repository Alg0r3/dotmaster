# GitHub MCP for supervised Codex sessions

[Set up the Codex launcher](agents.md#codex-setup-and-state) first. If you
updated an existing installation, refresh the supervised snapshot with
`codex dev setup`.

## Store the token on Fedora

Use a normal Fedora desktop terminal with `/usr/bin/secret-tool`, a D-Bus
session and an unlocked desktop keyring that supports Secret Service.

Create a fine-grained GitHub token with **Issues: write** and
**Pull requests: write** for the repositories you want to manage.
[GitHub token permissions](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) · [Fedora Secret Service support](https://packages.fedoraproject.org/pkgs/libsecret/libsecret/)

```bash
secret-tool store --label="Dotmaster GitHub MCP" application dotmaster service github-mcp
```

When `secret-tool` prompts, paste the token and press Enter to save it in
the keyring. Keep the token out of the command line and shell history.
Repeat the command to replace the token.

## Verify token detection

In an approved checkout, run `codex dev policy-check` to confirm that the
launcher reports **GitHub MCP enabled**, then run `codex dev` as usual. The launcher
looks up the token when your terminal is connected to the desktop keyring
session. A `GITHUB_MCP_TOKEN` exported in your terminal takes precedence.
Without either source, `codex dev` starts with local tools. Inspection and legacy
unattended sessions omit this integration. Native Codex inherits exported variables.

## Access and approvals

The launcher supplies the token to Codex for GitHub's official HTTPS MCP
endpoint and excludes it from agent shell commands. MCP communicates
independently of the shell network policy. Codex can read, search and update
issues and pull requests, add issue comments and open PRs from branches
already on GitHub. Each allowed write requires a one-time confirmation.
Inspect the repository, operation and text in that prompt. The token scopes
which private repositories are reachable across sessions. Publishing branches,
merging PRs and repository administration are outside this tool list.
[GitHub MCP server configuration](https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md) · [Codex MCP approvals](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

## Shared issue and pull request skills

The `home` package installs [github-issue](../home/.agents/skills/github-issue/SKILL.md)
and [pull-request](../home/.agents/skills/pull-request/SKILL.md) as
[user skills](https://learn.chatgpt.com/docs/build-skills). Keep
both `~/.agents` and `~/.agents/skills` as real directories so unrelated
skills stay outside the Stow checkout. Run `make doctor` first. Stop if
either path is a symlink and review its target. If either directory is
missing and neither is a symlink, run `mkdir -p ~/.agents/skills` before
the [Stow preview](../README.md#setup). Review any name conflicts before
installation. After deploying updated global instructions, refresh each
[managed home](agents.md#codex-setup-and-state) you use. Inspection,
supervised development and legacy unattended editing have separate snapshots.
Only supervised development supplies the shared GitHub MCP connection.
[Git over SSH](agents.md#git-and-github-workflows) uses separate authentication.

| Request | Expected result |
| --- | --- |
| `$github-issue Draft a ticket for inconsistent error messages. Don't publish it.` | A draft with a concrete outcome |
| `$github-issue Create a follow-up issue for the deferred validation work.` | A duplicate check and, if needed, a new issue |
| `$github-issue Resume #42 and summarise what's left.` | A read-only progress summary |
| `$github-issue Post the verified test results on #42.` | A progress comment |
| `$pull-request Open a PR for this branch. It resolves #42.` | A squash-friendly PR linking the issue after checking the diff |

Token detection does not prove access to a particular repository. To create
issues, include the target repository in the token's repository selection
and grant [Issues write access](https://docs.github.com/en/rest/issues/issues#create-an-issue).
The account also needs access and the repository must have issues enabled.

### Optional GitHub Projects board

The launcher exposes issue and PR tools only. To populate a board without
giving Codex project permissions, configure GitHub's
[auto-add workflow](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/adding-items-automatically)
in the project. Select the repository and filter on `is:issue is:open`.
New or updated matching issues are added automatically. Add existing tickets
separately. Check the board directly for placement and status.

### Verify discovery without publishing

From the development checkout in a normal terminal, run the offline check
before deployment. It asks the installed Codex app server to list enabled
user skills for two disposable projects with links into a simulated live
checkout. It needs no sign-in or model turn.

```bash
python3 scripts/check-launchers.py --codex "$HOME/.local/bin/codex" LauncherTests.test_real_cli_skill_discovery
```

Discovery alone cannot confirm that a session can use the instructions.
After deployment, start `codex dev` in two approved checkouts, in turn.
Check that both names appear in the skill picker. In each session, try the
draft example above and `$pull-request Draft a title and body for the current
branch. Do not publish.` Confirm that Codex can load each skill and that no
writes are requested. On a branch without changes, expect a report that
there is nothing to propose.

If a skill is listed but cannot load, check the symlink targets in a normal
terminal. Inspection and legacy unattended sessions deny shell reads from
the live Dotmaster checkout. Supervised development blocks launching there
but allows broad host reads. Check skill discovery and loading separately
before relying on the skill.
