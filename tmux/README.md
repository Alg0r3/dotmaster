# Tmux Configuration

This directory contains the configuration files for [Tmux](https://github.com/tmux/tmux).

## Clipboard

Clipboard forwarding is enabled through OSC 52. Any application in a pane
can overwrite the system clipboard, including remote applications.
To restrict these requests on the running server, press **Ctrl+A**, then **:**,
enter `set -s set-clipboard external` and press **Enter**.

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
