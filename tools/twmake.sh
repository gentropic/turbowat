#!/bin/sh
# Compatibility entry for the original argument order.
set -eu
if [ "${1-}" = --cache ]; then
    cache=$2
    tool=$3
    shift 3
    exec "$tool" --make --cache "$cache" "$@"
fi
tool=$1
shift
exec "$tool" --make "$@"
