#!/bin/sh
# Local Linux build. Use a private, single-writer directory for --cache.
set -eu
cache=
if [ "${1-}" = --cache ]; then
    cache=${2-}
    if [ ! -d "$cache" ]; then
        printf '%s\n' 'Expected an existing private cache directory' >&2
        exit 64
    fi
    shift 2
fi
if [ "$#" -lt 3 ]; then
    printf '%s\n' 'Usage: sh tools/twmake.sh [--cache DIR] ./twmake output NAME=source.tw ...' >&2
    exit 64
fi
tool=$1
out=$2
shift 2
if [ "$tool" -ef "$out" ]; then
    printf '%s\n' 'Output would replace TWMAKE' >&2
    exit 64
fi

# Unit slots follow plan order. Logical names never become file paths.
select_unit() {
    name=${1%%=*}
    src=${1#*=}
    slot=$cache/u$i
}
# Protect input and output paths from collisions with managed slots,
# including paths through another spelling of the same directory.
check_path() {
    dir=${1%/*}
    if [ "$dir" = "$1" ]; then dir=.; fi
    if [ "${dir:-/}" -ef "$cache" ]; then
        case ${1##*/} in
            u[0-9]*.two|u[0-9]*.key|u[0-9]*.twi|u[0-9]*.twn|image.key)
                printf 'Cache slot conflicts with path: %s\n' "$1" >&2
                exit 64 ;;
        esac
    fi
}
if [ -n "$cache" ]; then
    check_path "$out"
    check_path "$tool"
fi
i=0
for spec do
    select_unit "$spec"
    if [ -n "$cache" ]; then check_path "$src"; fi
    case "$name" in *'
'*) exit 64 ;; esac
    if [ -z "$name" ] || [ -z "$src" ] || [ "$name" = "$spec" ] ||
       [ "$src" = --link ] || [ "$src" = --hash ] || [ "$src" = --copy ] ||
       [ "$src" = --deps ] || [ "$src" = --plan ] || [ "$src" = --emit ] || [ "$src" -ef "$out" ] || [ "$src" = "$out" ]; then
        printf '%s\n' "Invalid unit or output path: $spec" >&2
        exit 64
    fi
    i=$((i+1))
done

publish() {
    {
        i=0
        if [ -n "$cache" ]; then printf '\001'; fi
        for spec do
            select_unit "$spec"
            printf '%s\n' "$name"
            if [ -n "$cache" ]; then
                printf '%s\0' "$slot.two" "$slot.twn"
            else
                "$tool" "$src" || exit "$?"
            fi
            i=$((i+1))
        done
        # A failed producer must never authorize publication.
        printf '\n'
    } | "$tool" --link -o "$out"
}
if [ -z "$cache" ]; then
    publish "$@"
    exit 0
fi

# Native scheduler. The shell supplies paths, runs the selected jobs and
# passes the planner's receipts back unchanged within this invocation.
umask 077
phase=0
report=
while :; do
    executable=0
    if [ -f "$out" ] && [ -x "$out" ] && [ ! -L "$out" ]; then executable=1; fi
    report=$({
        printf '%s%s%s\0%s\0%s\0' "$phase" "$executable" "$tool" "$out" "$cache/image.key"
        i=0
        if [ "$phase" != 0 ]; then read -r header; fi
        for spec do
            select_unit "$spec"
            receipt=
            if [ "$phase" != 0 ]; then
                read -r action data
                receipt=$action$data
            fi
            printf '%s\0' "$name" "$receipt" "$src" "$slot.two" "$slot.twi" "$slot.twn" "$slot.key"
            i=$((i+1))
        done
        printf '\0'
    } <<PREVIOUS | "$tool" --plan
$report
PREVIOUS
    )
    {
        read -r stage state
        case "$stage" in
            C) phase=1 ;;
            E) phase=2 ;;
            L|U) ;;
            X) printf 'Unresolved import: %s\n' "$state" >&2; exit 72 ;;
            *) exit 72 ;;
        esac
        i=0
        for spec do
            select_unit "$spec"
            read -r action data
            case "$action" in
                C|D|B)
                    printf 'compile %s\n' "$name" >&2
                    "$tool" "$src" -o "$slot.two"
                    "$tool" --deps < "$slot.two" -o "$slot.twi" ;;
                W) printf '%s\n' "$data" | "$tool" --copy -o "$slot.key" ;;
                -|E) ;;
                *) exit 72 ;;
            esac
            case "$action" in
                E|B)
                    printf 'emit %s\n' "$name" >&2
                    "$tool" --emit < "$slot.two" -o "$slot.twn" ;;
            esac
            i=$((i+1))
        done
    } <<PLAN
$report
PLAN
    case "$stage" in
        U) printf 'up to date %s\n' "$out" >&2; exit 0 ;;
        L) break ;;
    esac
done
printf 'link %s\n' "$out" >&2
publish "$@"
image=$("$tool" --hash < "$out")
printf '%s %s\n' "$state" "$image" | "$tool" --copy -o "$cache/image.key"
