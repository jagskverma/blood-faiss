BLOOD ?= blood
FLAGS = --release --opt 3
export VECLIB_MAXIMUM_THREADS = 1
export OMP_NUM_THREADS = 1
export OPENBLAS_NUM_THREADS = 1
export BLOOD_THREADS = 1
export PYTHONDONTWRITEBYTECODE = 1

.PHONY: all test check bench stock report
all: build/flat
build/flat: package.blood flat.blood files.blood cli.blood
	mkdir -p build
	$(BLOOD) --db build/db build cli.main $(FLAGS) -o $@
test: build/flat
	$(BLOOD) --db build/db test --release
	./build/flat

build/lab: flat.blood files.blood $(wildcard bench/*.blood)
	mkdir -p build/runner results
	cp $^ build/runner/
	cd build/runner && $(BLOOD) --db ../labdb build lab.main $(FLAGS) -o ../lab
check: build/lab
	./build/lab check
bench: build/lab
	./build/lab bench
stock: build/lab
	./build/lab quiet
	test "$$(git -C build/upstream rev-parse HEAD)" = 44f29b1cbd60a48af764a37d2eacf3fbe3bd004f
	.venv/bin/python -u build/upstream/benchs/bench_index_flat.py > results/stock.txt 2> results/stock.stderr

build/report: report/*.blood
	mkdir -p build
	cd report && $(BLOOD) --db ../build/reportdb build report.main $(FLAGS) -o ../build/report
report: build/report
	./build/report

.PHONY: dispatch
dispatch: build/lab build/report
	mkdir -p results/dispatch
	./build/lab dispatch
	./build/report dispatch

.PHONY: compare
compare: build/report
	./build/report compare

FAISS_LIB = $(abspath .venv/lib/python3.12/site-packages/faiss)
build/native: comparison/native.cpp build/upstream/faiss/IndexFlat.h $(FAISS_LIB)/libfaiss.dylib
	test "$$(git -C build/upstream rev-parse HEAD)" = 44f29b1cbd60a48af764a37d2eacf3fbe3bd004f
	clang++ -std=c++20 -O3 -DNDEBUG -Ibuild/upstream $< -L$(FAISS_LIB) -lfaiss \
	    -Wl,-rpath,@loader_path/../.venv/lib/python3.12/site-packages/faiss -o $@

.PHONY: native-check native native-long
native-check native native-long: build/lab build/native
	mkdir -p results/native/long
	./build/lab $@

.PHONY: native-report
native-report: build/report
	./build/report native
	./build/report native-long
	.venv/bin/python comparison/audit.py native
