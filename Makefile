# Run from the repository root. Each generated directory also has a Makefile.
PYTHON ?= python3
PROFILE ?= basic
VERILATOR ?= verilator
KIT = out/$(PROFILE)
EXAMPLE = $(CURDIR)/build/example/$(PROFILE)
DRIVERS = uart uart_flow_checked uart_safe

.PHONY: all list generate check smoke verify example docs site package lint
all: check
list:
	$(PYTHON) configure.py --list
generate:
	$(PYTHON) configure.py --preset "$(PROFILE)"
check: generate
	$(MAKE) -C $(KIT) check
lint: generate
	$(MAKE) -C $(KIT) lint sdk verify
smoke:
	$(PYTHON) verification/check.py
verify:
	$(PYTHON) verification/check.py --full
example: generate
	mkdir -p $(EXAMPLE)
	set -e; for s in $(DRIVERS); do \
	    $(CC) -std=c11 -Wall -Wextra -Werror -I$(KIT)/sw/include -c $(KIT)/sw/src/$$s.c -o $(EXAMPLE)/$$s.o; \
	done
	$(CC) -std=c11 -Wall -Wextra -Werror -I$(KIT)/sw/include -c examples/send.c -o $(EXAMPLE)/send.o
	cd $(KIT) && $(VERILATOR) --cc --exe --build --assert -j 2 --top-module uart_platform \
	    -Mdir $(EXAMPLE)/obj -f sim.f -CFLAGS "-I$(CURDIR)/$(KIT)/sw/include -std=c++17" \
	    $(CURDIR)/examples/loopback.cpp $(addprefix $(EXAMPLE)/,$(addsuffix .o,$(DRIVERS))) $(EXAMPLE)/send.o
	$(EXAMPLE)/obj/Vuart_platform
docs:
	$(PYTHON) configure.py --preset "$(PROFILE)" --docs
site:
	$(PYTHON) verification/site_docs.py
package:
	$(PYTHON) verification/package.py

.PHONY: engines
IVERILOG ?= iverilog
VVP ?= vvp
engines:
	mkdir -p build
	$(IVERILOG) -g2012 -s engines -o build/engines rtl/uart_emit.sv rtl/uart_sample.sv verification/engines.sv
	$(VVP) build/engines
verify: engines
