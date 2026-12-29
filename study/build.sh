#!/bin/sh
# Build a named, isolated experimental worker with the production flags.
set -eu
dir=build/experiment
mkdir -p "$dir"
cp bench/*.blood files.blood "$dir/"
if [ "${3:-}" = profile ]; then
    python3 study/instrument.py "$1" "$dir/flat.blood"
else
    cp "$1" "$dir/flat.blood"
fi
(cd "$dir" && "${BLOOD:-blood}" --db ../expdb build lab.main --release --opt 3 -o "../$2")
