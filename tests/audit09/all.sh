#!/bin/sh
# sh tests/audit09/all.sh TWC TWMAKE [SEED], on Linux with Python 3 and Node.
# Under WSL, NODE can name the Windows node.exe.
set -eu
twc=$1; twmake=$2; seed=${3:-1}
here=tests/audit09
mkdir -p build
dir=$(mktemp -d build/audit09.XXXXXX)
trap 'rm -rf "$dir"' EXIT
python3 $here/probes.py "$dir/probes"
python3 $here/expressions.py "$seed" 300 "$dir/expressions"
python3 $here/programs.py "$seed" 400 "$dir/comptime" b
python3 $here/programs.py "$seed" 200 "$dir/traps" t b
python3 $here/programs.py "$seed" 300 "$dir/mutation" m
failed=0
for list in probes expressions comptime traps mutation; do
    echo "== $list"
    python3 $here/run.py "$twc" "$twmake" "$dir/$list" "$dir/result"
    "${NODE:-node}" $here/judge.js "$dir/$list" "$dir/result" || failed=1
done
echo "== cache"
python3 $here/cache.py "$seed" "$twmake" || failed=1
exit $failed
