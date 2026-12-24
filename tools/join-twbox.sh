#!/bin/sh
# From the checkout root. Use shell builtins so a native kit needs no
# external preprocessor. Preserve the source files' final newlines.
set -eu
printf 'frames area32 auto\n'
cr=$(printf '\r')
while IFS= read -r part || [ -n "$part" ]; do
    part=${part%"$cr"}
    while IFS= read -r line; do
        printf '%s\n' "$line"
    done < "src/$part.tw"
    printf '%s\n' "$line"
done < src/twbox/sources.txt
