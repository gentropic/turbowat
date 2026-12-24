#!/bin/sh
# Run from the source tree with a trusted Linux compiler. No external
# commands besides twc. The final marker is sent only after all compiles.
set -eu
if [ "$#" != 2 ] && ! { [ "$#" = 3 ] && [ "$3" = --twmake ]; }; then
    printf '%s\n' 'Usage: sh tools/rebuild-linux.sh ./twc ./output [--twmake]' >&2
    exit 64
fi
compiler=$1
unit() {
    printf '%s\n' "$1"
    "$compiler" "compiler/$2.tw"
}
{
    unit STREAM frontend/stream
    unit LEX frontend/lexer
    unit SHAPE frontend/shapes
    unit CALL frontend/calls
    unit EXPR frontend/expressions
    unit VALUE frontend/values
    unit STMT frontend/statements
    if [ "$#" = 3 ]; then
        unit FRONT frontend/module
        unit MODULE make/unit
        unit EMIT backend/x86_64
        unit HOST backend/app64
        unit HASH make/hash
        unit LINK make/link
    else
        unit MODULE frontend/module
        unit EMIT backend/x86_64
        unit HOST backend/driver64
        unit LINK backend/link64
    fi
    printf 'END\n'
} | "$compiler" --link -o "$2"
