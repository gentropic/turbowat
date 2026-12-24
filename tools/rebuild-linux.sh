#!/bin/sh
# Run from the source tree with a trusted Linux compiler. No external
# commands besides twc. The final marker is sent only after all compiles.
set -eu
if [ "$#" != 2 ] && ! { [ "$#" = 3 ] && [ "$3" = --twmake ]; }; then
    printf '%s\n' 'Usage: sh tools/rebuild-linux.sh ./twc ./output [--twmake]' >&2
    exit 64
fi
compiler=$1
manifest=tools/twc.units
if [ "$#" = 3 ]; then manifest=tools/twmake.units; fi
{
    while IFS='=' read -r name source; do
        printf '%s\n' "$name"
        "$compiler" "$source" || exit "$?"
    done < "$manifest"
    printf 'END\n'
} | "$compiler" --link -o "$2"
