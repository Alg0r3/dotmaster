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

Keep credentials and generated state outside the Stow packages. Files ignored
by Git can still be installed by Stow. See [public repository hygiene](docs/verification.md#public-repository-hygiene)
for instructions on scanning Git history.

## Agent launchers

For everyday work in a trusted checkout, start with `codex dev`. Use
`codex inspect` to explore unfamiliar code. Plain `codex` passes arguments
and the calling environment directly to the native CLI.

Run managed host modes and Claude from a project under `~/Projects/Personal` or
`~/Projects/Work`. Use the separate development checkout for Dotmaster.

| Command | Purpose |
| --- | --- |
| `codex` | Native CLI with native arguments and state |
| `codex inspect` | Explore a project with read-only workspace access |
| `codex dev` | Work interactively with supervised approvals |
| `codex dev --unattended` | Legacy restricted editing without escalation |
| `codex auto` | Experimental autonomy inside a [dedicated KVM guest](docs/codex-vm.md) |
| `claude` | Start Claude Code |

Supervised development allows broad host reads. Review elevated commands
carefully, especially those that can access the host Docker daemon.
After updating the dotfiles, close active sessions and
[refresh the managed homes you use](docs/agents.md#codex-setup-and-state).

- [Codex terminal input](docs/agents.md#terminal-input-and-screenshots) covers copying text and pasting screenshots.
- [Agent launchers](docs/agents.md) covers setup, sign-in, permissions and examples.
- [Project hooks](docs/agents.md#project-hooks) explains how to enable, add and disable hooks per project.
- [GitHub MCP](docs/github-mcp.md) covers Fedora keyring setup and the shared `$github-issue` and `$pull-request` skills.
- [Fedora verification](docs/verification.md) covers launcher tests, sandbox checks, deployment and rollback.
