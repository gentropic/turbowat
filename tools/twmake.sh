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

# Batch snapshots in one native process. The plan carries NUL-delimited
# paths, never shell syntax. A blank field commits the stream.
umask 077
scan() {
    selected=$1
    shift
    batch=$({
        i=0
        printf '%s\0' "$tool" "$out"
        for spec do
            case "$selected" in
                all|*" $i "*)
                    select_unit "$spec"
                    printf '%s\0' "$name" "$src" "$slot.two" "$slot.twi" "$slot.twn" ;;
            esac
            i=$((i+1))
        done
        printf '\0'
    } | "$tool" --plan)
    if [ "$selected" = all ]; then
        report=$batch
        return
    fi
    # Refresh only slots written since the last scan. Read their new
    # keys on stdin and retain untouched rows from the old report on fd 3.
    i=0
    {
        read -r image
        read -r previous <&3
        merged=$image
        for spec do
            for column in source frontend native; do
                read -r value <&3
                case "$selected" in *" $i "*) read -r value ;; esac
                merged="$merged
$value"
            done
            i=$((i+1))
        done
    } <<NEW 3<<OLD
$batch
NEW
$report
OLD
    report=$merged
}
row() {
    read -r source_id
    read -r front
    read -r native
    old= deps= machine=
    if [ -f "$slot.key" ]; then
        read -r old deps machine < "$slot.key" || old=
    fi
}
compile_unit() {
    printf 'compile %s\n' "$name" >&2
    "$tool" "$src" -o "$slot.two"
    "$tool" --deps < "$slot.two" -o "$slot.twi"
}
# Finish every provider first, including forward references and cycles.
scan all "$@"
i=0
dirty=' '
sources=
{
    read -r image
    for spec do
        select_unit "$spec"
        row
        sources="$sources$source_id "
        if [ "$front" != "$old" ] || [ ! -s "$slot.two" ] || [ ! -s "$slot.twi" ]; then
            compile_unit
            dirty="$dirty$i "
        fi
        i=$((i+1))
    done
} <<EOF
$report
EOF
if [ "$dirty" != ' ' ]; then scan "$dirty" "$@"; fi

# The provider name and field come from an import. Match only that
# export, so changing an unrelated default need not rebuild this caller.
provider_key() {
    j=0
    for candidate do
        if [ "${candidate%%=*}" = "$provider" ]; then
            while IFS='"' read -r tag symbol value; do
                if [ "$tag" = E ] && [ "$symbol" = "$field" ]; then
                    dep_id=$dep_id$value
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

# A dependency list is a sequence of fixed-width export digests.
# Retain it directly to avoid launching a process per caller.
i=0
refresh=' '
contracts=
observed=
{
    read -r image
    for spec do
        select_unit "$spec"
        row
        observed="$observed$source_id "
        dep_id=D
        dependencies "$@"
        contracts="$contracts$dep_id "
        case "$dirty" in
            *" $i "*) refresh="$refresh$i " ;;
            *)
                if [ "$dep_id" != "$deps" ]; then
                    compile_unit
                    refresh="$refresh$i "
                fi ;;
        esac
        if [ "$native" != "$machine" ] || [ ! -s "$slot.twn" ]; then
            printf 'emit %s\n' "$name" >&2
            "$tool" --emit < "$slot.two" -o "$slot.twn"
            refresh="$refresh$i "
        fi
        i=$((i+1))
    done
} <<EOF
$report
EOF
if [ "$sources" != "$observed" ]; then
    printf '%s\n' 'Source changed during compilation' >&2
    exit 65
fi

if [ "$refresh" != ' ' ]; then scan "$refresh" "$@"; fi
i=0
state=
remaining=$sources
{
    read -r image
    for spec do
        select_unit "$spec"
        row
        if [ "$source_id" != "${remaining%% *}" ]; then
            printf 'Source changed during compilation: %s\n' "$src" >&2
            exit 65
        fi
        remaining=${remaining#* }
        dep_id=${contracts%% *}
        contracts=${contracts#* }
        case "$refresh" in
            *" $i "*)
                printf '%s %s %s\n' "$front" "$dep_id" "$native" | "$tool" --copy -o "$slot.key" ;;
        esac
        state=$state$front$native
        i=$((i+1))
    done
} <<EOF
$report
EOF
if [ -f "$out" ] && [ -x "$out" ] && [ ! -L "$out" ] && [ -f "$cache/image.key" ] &&
   read -r previous expected < "$cache/image.key" &&
   [ "$state" = "$previous" ] && [ "$image" = "$expected" ]; then
    printf 'up to date %s\n' "$out" >&2
    exit 0
fi
printf 'link %s\n' "$out" >&2
publish "$@"
image=$("$tool" --hash < "$out")
printf '%s %s\n' "$state" "$image" | "$tool" --copy -o "$cache/image.key"
