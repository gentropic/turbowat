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
            u[0-9]*.two|u[0-9]*.key|u[0-9]*.twi|image.key)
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
       [ "$src" = --deps ] || [ "$src" -ef "$out" ] || [ "$src" = "$out" ]; then
        printf '%s\n' "Invalid unit or output path: $spec" >&2
        exit 64
    fi
    i=$((i+1))
done

publish() {
    {
        i=0
        for spec do
            select_unit "$spec"
            printf '%s\n' "$name"
            if [ -n "$cache" ]; then
                "$tool" --copy < "$slot.two" || exit "$?"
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

# A cache is disposable. Validate the tool, source, combined object and
# detached manifest before reading any cached names or feeding the linker.
umask 077
tool_id=$("$tool" --hash < "$tool")
identity() {
    obj=$("$tool" --hash < "$slot.two") || return 1
    meta=$("$tool" --hash < "$slot.twi") || return 1
    printf '%s\n' "$tool_id" "$name" "$source_id" "$obj" "$meta" | "$tool" --hash
}
compile_unit() {
    printf 'compile %s\n' "$name" >&2
    "$tool" "$src" -o "$slot.two"
    if [ "$source_id" != "$("$tool" --hash < "$src")" ]; then
        printf 'Source changed during compilation: %s\n' "$src" >&2
        exit 65
    fi
    "$tool" --deps < "$slot.two" -o "$slot.twi"
}

# Finish every provider first, including forward references and cycles.
i=0
dirty=' '
sources=
for spec do
    select_unit "$spec"
    source_id=$("$tool" --hash < "$src")
    sources="$sources$source_id "
    if [ -f "$slot.key" ] && [ -f "$slot.two" ] && [ -f "$slot.twi" ] &&
       read -r old deps < "$slot.key" && current=$(identity) && [ "$current" = "$old" ]; then
        :
    else
        compile_unit
        dirty="$dirty$i "
    fi
    i=$((i+1))
done

# The provider name and field come from an import. Match only that
# export, so changing an unrelated default need not rebuild this caller.
provider_key() {
    j=0
    for candidate do
        if [ "${candidate%%=*}" = "$provider" ]; then
            while IFS='"' read -r tag symbol value; do
                if [ "$tag" = E ] && [ "$symbol" = "$field" ]; then
                    printf '%s\n' "$value"
                    return 0
                fi
            done < "$cache/u$j.twi"
        fi
        j=$((j+1))
    done
    printf 'Unresolved import: %s -> %s.%s\n' "$name" "$provider" "$field" >&2
    return 1
}
dependencies() {
    while IFS='"' read -r kind provider field; do
        if [ "$kind" = I ]; then
            provider_key "$@" || return 1
        fi
    done < "$slot.twi"
}

i=0
state=
for spec do
    select_unit "$spec"
    source_id=${sources%% *}
    sources=${sources#* }
    keys=$(dependencies "$@")
    dep_id=$(printf '%s\n' "$keys" | "$tool" --hash)
    case "$dirty" in
        *" $i "*) refresh=yes ;;
        *)
            read -r current deps < "$slot.key"
            refresh=no
            if [ "$dep_id" != "$deps" ]; then
                compile_unit
                refresh=yes
            fi ;;
    esac
    if [ "$refresh" = yes ]; then
        current=$(identity)
        printf '%s %s\n' "$current" "$dep_id" | "$tool" --copy -o "$slot.key"
    fi
    state=$state$current$dep_id
    i=$((i+1))
done

plan=$(printf '%s\n' "$state" | "$tool" --hash)
if [ -f "$out" ] && [ -x "$out" ] && [ ! -L "$out" ] && [ -f "$cache/image.key" ] &&
   read -r previous image < "$cache/image.key" && [ "$plan" = "$previous" ] &&
   [ "$image" = "$("$tool" --hash < "$out")" ]; then
    printf 'up to date %s\n' "$out" >&2
    exit 0
fi
printf 'link %s\n' "$out" >&2
publish "$@"
image=$("$tool" --hash < "$out")
printf '%s %s\n' "$plan" "$image" | "$tool" --copy -o "$cache/image.key"
