# Sourced by the Codex and Claude shims.
tool="$1"
shift

current_directory="$(pwd -P)"
for root in "$HOME/Projects/Personal" "$HOME/Projects/Work"; do
    root_path="$(realpath -e -- "$root" 2>/dev/null)" || continue
    if [[ -d "$root_path" && "$current_directory" == "$root_path"/* ]]; then
        binary="$HOME/.local/bin/$tool"
        if [[ ! -f "$binary" || ! -x "$binary" ]]; then
            printf '%s launcher: executable missing or inaccessible: %s\n' "$tool" "$binary" >&2
            exit 127
        fi
        if [[ "$binary" -ef "$shim_path" ]]; then
            printf '%s launcher: executable points back to the shim: %s\n' "$tool" "$binary" >&2
            exit 126
        fi
        if [[ "$tool" == codex ]]; then
            exec /usr/bin/python3 -I "${shim_path%/*}/codex-policy.py" "$binary" "$@"
        fi
        exec "$binary" "$@"
    fi
done

printf '%s blocked: start from a subdirectory of %s or %s (current directory: %s)\n' \
    "$tool" "$HOME/Projects/Personal" "$HOME/Projects/Work" "$current_directory" >&2
exit 126
