#!/bin/sh
# From the checkout root. Refuse to reuse any previous build directory.
set -eu
source_only=no
if [ "${1-}" = --source ]; then source_only=yes; shift; fi
if [ "$#" != 1 ] || [ -z "$1" ]; then
    printf '%s\n' 'Usage: sh tools/recover-linux.sh [--source] NEW_DIRECTORY' >&2
    exit 64
fi
case "$1" in
    /*) out=$1 ;;
    *) out=./$1 ;;
esac
umask 077
mkdir "$out"
cc=${CC:-cc}
seed=bootstrap/module.wasm
if [ "$source_only" = yes ]; then
    seed=$out/module.wasm
    "$cc" -std=c99 -O2 seed/front.c -o "$out/front"
    PATH=/nonexistent "$out/front" "$seed" < bootstrap/module.tw
fi
"$cc" -std=c99 -O2 seed/recover.c -o "$out/recover"
PATH=/nonexistent "$out/recover" "$seed" > "$out/twc"
chmod 700 "$out/twc"

# No more C or Wasm host. Build the first TWMAKE, then use the recovered
# pair to rebuild both tools in fresh directories and compare each parent.
PATH=/nonexistent /bin/sh tools/rebuild-linux.sh "$out/twc" "$out/twmake" --twmake
parent=$out
for generation in second third; do
    child=$out/$generation
    mkdir "$child"
    for tool in twc twmake; do
        PATH=/nonexistent "$parent/twmake" --make --kit "$parent/twc" \
            "$child/$tool" "tools/$tool.units"
        cmp "$parent/$tool" "$child/$tool"
    done
    parent=$child
done
printf 'Verified three identical generations of twc and twmake in %s\n' "$out"
