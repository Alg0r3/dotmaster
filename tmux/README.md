# Tmux Configuration

This directory contains the configuration files for [Tmux](https://github.com/tmux/tmux).

## Clipboard

Dotmaster uses **Ctrl+A** as the tmux prefix. With `set-clipboard on`,
tmux forwards OSC 52 writes from applications such as Codex to WezTerm.
**Any pane can overwrite your clipboard**, including output from remote
sessions. Check pasted commands before running them.

To apply this setting to a running server, press **Ctrl+A**, then **:**,
type `set -s set-clipboard on` and press **Enter**. Check the current setting
from a shell inside tmux with `tmux show-options -s set-clipboard`.
To ignore application clipboard requests handled by this option, use
`set -s set-clipboard external` at the tmux prompt. These commands affect
the running server. The tracked configuration applies on server startup.

- **Copy text from Codex.** Drag over the text, then paste into a text editor.
  If the clipboard stays unchanged, hold **Shift** while dragging and use
  **Ctrl+Shift+C** to copy through WezTerm.
- **Paste a screenshot into Codex.** Copy a non-sensitive image and press
  **Ctrl+V** in the prompt. Image paste uses the client's display connection.
  Changing `set-clipboard` alone cannot fix X11 authentication errors.

If image paste reports an unreachable X11 server, run these checks in a
regular tmux pane in the same desktop session if `xprop` is installed.

```sh
xprop -root >/dev/null
env -u XAUTHORITY xprop -root >/dev/null
```

If only the second command fails, this display needs the authority path.
Close the affected Codex sessions, [refresh the managed configuration](../docs/agents.md#codex-setup-and-state)
and relaunch from the pane where the first command succeeded. If both
fail, check the desktop connection from a fresh terminal first. Keep
display authentication enabled and the authority file private.

## Tmux Plugin Manager

This setup uses [Tmux Plugin Manager (TPM)](https://github.com/tmux-plugins/tpm) for plugin management, while the Catppuccin theme is manually cloned and sourced.

Install TPM:

```fish
git clone https://github.com/tmux-plugins/tpm ~/.config/tmux/plugins/tpm
```

Inside tmux, press **Ctrl+A**, then **Shift+I** to install plugins.

## Catppuccin Installation

Install the Catppuccin theme:

```fish
mkdir -p ~/.config/tmux/plugins/catppuccin
git clone -b v2.1.2 https://github.com/catppuccin/tmux.git ~/.config/tmux/plugins/catppuccin/tmux
```
