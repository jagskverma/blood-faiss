#!/bin/sh
# Profile the same case in adjacent workers with the order reversed each round.
set -eu
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 BLOOD_THREADS=1
echo "round,method,nq,d,k,setup_ns,gemm_ns,scan_ns" >study/paired.csv
for r in 0 1 2 3; do
    for nq in 100 10000; do
        for k in 1 10 100; do
            ./build/lab quiet
            order="before after"
            if [ $((r % 2)) = 1 ]; then order="after before"; fi
            for mode in $order; do
                "./build/stages-$mode" worker blas "stock-64-$nq" l2 10000 64 "$nq" "$k" 2 2>build/stage.log
                test "$(wc -l < build/stage.log | tr -d ' ')" = 4
                tail -2 build/stage.log | sed "s/^/$r,$mode,/" >> study/paired.csv
                cut -d, -f11-12 build/stats > "build/$mode.digest"
            done
            cmp build/before.digest build/after.digest
        done
    done
done
