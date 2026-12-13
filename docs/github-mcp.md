# GitHub MCP for supervised Codex sessions

[Set up the Codex launcher](agents.md#codex-setup-and-state) first. If you
updated an existing installation, refresh both mode snapshots with
`codex setup` and `codex dev setup`.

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
Without either source, `codex dev` starts with local tools. Guarded and
unattended sessions keep their existing tool policy.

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
