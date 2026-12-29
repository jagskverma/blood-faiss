#!/bin/sh
set -eu
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 BLOOD_THREADS=1
echo "nq,d,k,setup_ns,gemm_ns,scan_ns" > "study/$1.csv"
for nq in 100 10000; do
    for k in 1 10 100; do
        ./build/lab quiet
        "./build/$1" worker blas "stock-64-$nq" l2 10000 64 "$nq" "$k" 5 2>> "study/$1.csv"
    done
done
