#!/bin/sh
# Local clean build. Only the installed tool and shell builtins are needed.
set -eu
if [ "$#" -lt 3 ]; then
    printf '%s\n' 'Usage: sh tools/twmake.sh ./twmake output NAME=source.tw ...' >&2
    exit 64
fi
tool=$1
out=$2
shift 2
if [ "$tool" -ef "$out" ]; then
    printf '%s\n' 'Output would replace TWMAKE' >&2
    exit 64
fi
{
    for spec do
        name=${spec%%=*}
        case "$name" in *'
'*) exit 64 ;; esac
        src=${spec#*=}
        if [ -z "$name" ] || [ -z "$src" ] || [ "$name" = "$spec" ] ||
           [ "$src" = --link ] || [ "$src" -ef "$out" ] || [ "$src" = "$out" ]; then
            printf '%s\n' "Invalid unit or output path: $spec" >&2
            exit 64
        fi
        printf '%s\n' "$name"
        "$tool" "$src" || exit "$?"
    done
    # A failed producer must never authorize publication.
    printf '\n'
} | "$tool" --link -o "$out"
