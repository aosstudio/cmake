PYTHON ?= python3
HOST ?= x86_64-linux-gnu
INPUTS ?= out/inputs
DIST ?= out/dist
BUILD_COMMON_PYTHON := $(abspath build-common/python)
export PYTHONPATH := $(BUILD_COMMON_PYTHON)$(if $(PYTHONPATH),:$(PYTHONPATH))
export PYTHONDONTWRITEBYTECODE := 1
PACKAGE = $(PYTHON) scripts/package.py --host "$(HOST)" --inputs "$(INPUTS)" --dist "$(DIST)"

.PHONY: build fetch package verify check

build: fetch
	$(PACKAGE) package

fetch:
	$(PACKAGE) fetch

package:
	$(PACKAGE) package

verify:
	$(PACKAGE) verify

check: check-scripts

check-scripts: export MYPYPATH := $(BUILD_COMMON_PYTHON)$(if $(MYPYPATH),:$(MYPYPATH))

include build-common/mk/check.mk
