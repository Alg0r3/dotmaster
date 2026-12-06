# Sourced by the Codex and Claude shims.
tool="$1"
shift

binary="$HOME/.local/bin/$tool"
if [[ ! -x "$binary" ]]; then
    printf '%s launcher: executable missing or inaccessible: %s\n' "$tool" "$binary" >&2
    exit 127
fi

if [[ "$binary" -ef "$shim_path" ]]; then
    printf '%s launcher: executable points back to the shim: %s\n' "$tool" "$binary" >&2
    exit 126
fi

current_directory="$(pwd -P)"
for root in "$HOME/Projects/Personal" "$HOME/Projects/Work"; do
    [[ -d "$root" ]] || continue
    root_path="$(realpath -- "$root")"
    if [[ "$current_directory" == "$root_path"/* ]]; then
        exec "$binary" "$@"
    fi
done

printf '%s blocked: start from a subdirectory of %s or %s (current directory: %s)\n' \
    "$tool" "$HOME/Projects/Personal" "$HOME/Projects/Work" "$current_directory" >&2
exit 126
