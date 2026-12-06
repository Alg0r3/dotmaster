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

Clone this repository:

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

### Claude Code smoke test

On the next Claude Code launch from a personal project, confirm that the shim
starts Claude, the sandbox initializes, and Claude can run `pwd`. Use a harmless
file outside the project to check that reads outside the working directories are
blocked. Live verification is pending.

### Codex sandbox smoke test

Run `python3 scripts/check-codex-sandbox.py` from a regular Fedora terminal.
It uses the repo config in a temporary Codex home and calls the sandbox CLI
without a model request. It checks project and sibling access and reports the
result beyond the secret-glob depth cap. Linux snapshots matching paths at
command startup. Keep real credentials and signing keys outside the workspace.

The CLI shim accepts an interactive launch and optional prompt. It rejects
configuration and workspace overrides. The desktop app and direct CLI
invocations have their own launch paths. The smoke test does not exercise
agent-tool approval prompts or the shell-tool environment filter.
