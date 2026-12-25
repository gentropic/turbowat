#!/bin/sh
# From the checkout root. Use shell builtins so a native kit needs no
# external preprocessor. Preserve the source files' final newlines.
set -eu
cr=$(printf '\r')
append() {
    while IFS= read -r line; do
        printf '%s\n' "$line"
    done < "src/$1.tw"
    printf '%s\n' "$line"
}

case "$*" in
    --linked) printf 'memory 1 1 frames area32 auto\n'; append libwat/stdio-imports ;;
    '') append libwat/stdio ;;
    *) echo "usage: $0 [--linked]" >&2; exit 2 ;;
esac
while IFS= read -r part || [ -n "$part" ]; do
    append "${part%"$cr"}"
done < src/twbox/sources.txt
