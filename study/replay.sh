#!/bin/sh
# Run from faiss/ after make check. Use an idle host and run serially.
set -eu
python3 study/trials.py
sh study/build.sh baseline/flat.blood.txt before
for src in mask unit db512 db2048 db4096 t4096x64 t4096x128 t4096x512 t8192x128 t16384x64 packed p2048x128 p4096x128 p4096x256; do
    sh study/build.sh "build/$src.blood.txt" "$src"
done
sh study/trial.sh before mask unit db512 db2048 db4096 >study/tiles.csv
sh study/trial.sh unit t4096x64 t4096x128 t4096x512 t8192x128 t16384x64 packed >study/selection.csv
sh study/trial.sh t4096x128 p2048x128 p4096x128 p4096x256 >study/finalists.csv
sh study/build.sh baseline/flat.blood.txt stages-before profile
sh study/build.sh flat.blood stages-after profile
sh study/stages.sh stages-before
sh study/stages.sh stages-after
sh study/paired.sh
