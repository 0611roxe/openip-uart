IVERILOG ?= iverilog
VVP ?= vvp
YOSYS ?= yosys
VERILATOR ?= verilator
.PHONY: test synth lint check
check: test synth lint
build:
	mkdir -p build
test: | build
	sha256sum -c --quiet SHA256SUMS
	$(IVERILOG) -g2012 -Isim -s apb_tb -o build/test -f sim.f sim/test.sv
	$(VVP) build/test +half=3
	$(VVP) build/test +half=7 +store
	$(VVP) build/test +half=13
	@if test -f sim/model.sv; then \
	    $(IVERILOG) -g2012 -s march -o build/march sim/model.sv sim/march.sv && $(VVP) build/march || exit 1; \
	    if $(VVP) build/march +fault >build/march.log; then exit 1; fi; \
	    grep -q MARCH_DETECT build/march.log || exit 1; \
	    if $(VVP) build/test +half=7 +store +fault > build/inject.log; then exit 1; fi; \
	    grep -qE 'FATAL: .* (RX|TX)_STORAGE' build/inject.log && echo INJECTION_PASS; fi
synth: | build
	$(YOSYS) -l build/synth.log -q -s synth.ys
lint: | build
	$(VERILATOR) --lint-only --top-module uart_platform -f files.f

PYTHON ?= python3
TCLSH ?= tclsh
.PHONY: verify policy sdk contracts
check: policy sdk contracts
verify:
	sha256sum --strict --quiet -c SHA256SUMS
	$(PYTHON) sim/contract.py
policy: verify | build
	$(IVERILOG) -g2012 -Isim -s policy -o build/policy -f sim.f sim/policy.sv
	$(VVP) build/policy
sdk: verify | build
	$(CC) -std=c11 -Wall -Wextra -Werror -Isw/include sim/driver.c -o build/driver
	./build/driver
	$(CC) -std=c11 -Wall -Wextra -Werror -Isw/include sw/src/uart.c sw/src/uart_safe.c sw/src/uart_flow_checked.c sim/sdk.c -o build/sdk
	./build/sdk
contracts: verify synth
	$(PYTHON) sim/contract.py --synth
	$(TCLSH) sim/check_power.tcl constraints/uart.upf
	$(TCLSH) sim/constraints.tcl
