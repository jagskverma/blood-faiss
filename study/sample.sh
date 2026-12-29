#!/bin/sh
# Run after make check. Only sample our own CPU search workers.
set -eu
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 BLOOD_THREADS=1
mkdir -p study/profiles
for k in 1 10 100; do
    for method in faiss before; do
        test "$method" = faiss || test -x "build/$method" || continue
        ./build/lab quiet
        cnt=44
        if test "$k" = 100; then cnt=14; fi
        if test "$method" = faiss; then
            .venv/bin/python comparison/adapter.py stock-64-10000 l2 10000 64 10000 "$k" "$cnt" &
        else
            "./build/$method" worker blas stock-64-10000 l2 10000 64 10000 "$k" "$cnt" &
        fi
        pid=$!
        sleep 0.45
        sample "$pid" 2 1 -file "build/sample-$method-$k.txt"
        wait "$pid"
        sh study/excerpt.sh "build/sample-$method-$k.txt" > "study/profiles/$method-$k.txt"
    done
done
