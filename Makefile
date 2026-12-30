PYTHON ?= python3
CC ?= cc
CFLAGS ?= -O3 -std=c11
Q = vendor/q65
SOURCES = $(Q)/q65.c $(Q)/qracodes.c $(Q)/qra15_65_64_irr_e23.c $(Q)/npfwht.c $(Q)/pdmath.c
SHARED = $(if $(filter Darwin,$(shell uname -s)),-dynamiclib,-shared)
export PYTHONPATH := $(CURDIR)/src
export OPENBLAS_NUM_THREADS := 1
export OMP_NUM_THREADS := 1
export VECLIB_MAXIMUM_THREADS := 1
export MPLCONFIGDIR := $(CURDIR)/work/mpl

.PHONY: all test
all: build/libq65.so
build/libq65.so: src/bridge.c src/osd.c $(wildcard $(Q)/*)
	mkdir -p build
	$(CC) $(CFLAGS) -include string.h -fPIC $(SHARED) -I$(Q) src/bridge.c src/osd.c $(SOURCES) -lm -o $@
test: all
	$(PYTHON) -m pytest -q tests
