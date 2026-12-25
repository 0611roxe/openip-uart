# OpenIP UART 2.0

[简体中文](README.zh-CN.md) · [Release notes](RELEASE_NOTES.md) · [Presets](config/profiles.json) · [Driver example](examples/send.c)

OpenIP UART is a configurable, standalone UART with a 32-bit APB4 target and independent peripheral and serial clocks. Generate a matching set of RTL, register definitions, C11 drivers, simulation files and IP-XACT metadata from one profile. The default `basic` profile has two 128-character register FIFOs, fractional baud generation, interrupts, modem and hardware flow control, DMA handshakes and sleep control. Protocol extensions are opt-in.

## Choose a Databook

| Profile | Hardware selection | English | 简体中文 |
| --- | --- | --- | --- |
| `basic` | Standard UART, 128 entries per direction | [PDF](docs/basic/Databook.pdf) · [MD](docs/basic/Databook.md) · [HTML](docs/basic/Databook.html) | [PDF](docs/basic/Databook.zh-CN.pdf) · [MD](docs/basic/Databook.zh-CN.md) · [HTML](docs/basic/Databook.zh-CN.html) |
| `full` | All protocol and feature switches, register FIFOs | [PDF](docs/full/Databook.pdf) · [MD](docs/full/Databook.md) · [HTML](docs/full/Databook.html) | [PDF](docs/full/Databook.zh-CN.pdf) · [MD](docs/full/Databook.zh-CN.md) · [HTML](docs/full/Databook.zh-CN.html) |
| `full_march2048` | 2048 entries per direction, SRAM interface and MBIST | [PDF](docs/full_march2048/Databook.pdf) · [MD](docs/full_march2048/Databook.md) · [HTML](docs/full_march2048/Databook.html) | [PDF](docs/full_march2048/Databook.zh-CN.pdf) · [MD](docs/full_march2048/Databook.zh-CN.md) · [HTML](docs/full_march2048/Databook.zh-CN.html) |

The register interface reports `VERSION = 0x12`. The package version is `2.0`. Use the Databook generated for the selected profile. Each one lists the selected ports, modes, offsets, reset values and access side effects. Open [the offline catalog](docs/index.html) locally or serve `docs/` on GitHub Pages.

## First run

Use a Linux checkout in a path without spaces. The examples assume Python 3.11 or newer, GNU Make and coreutils, Tcl, a C11 and C++17 toolchain, Icarus Verilog with VVP, Verilator and Yosys. Put the tools on `PATH` or set `IVERILOG`, `VVP`, `VERILATOR` and `YOSYS` individually. See [tested versions](RELEASE_NOTES.md) and the [CI setup](.github/workflows/uart.yml).

```sh
make check
make example
```

`make check` regenerates `out/basic/` and runs simulation, generic synthesis, lint, SDK and contract checks. `make example` builds [a C sender](examples/send.c) and [a pin-level host](examples/loopback.cpp). The host connects TX to RX in simulation. A successful run prints `LOOPBACK_PASS 115200 8N1 RX=0x55`.

## Configure and connect

```sh
make list
make generate PROFILE=full
make check PROFILE=full_march2048
python3 configure.py field --config examples/field.json
make -C out/field check
```

The [custom example](examples/field.json) enables nine-bit addressing, automatic prefixes and fast wake. Unspecified keys inherit `basic`. Use JSON booleans for switches. Regeneration replaces the named output directory, including previous build results and generated manuals. Keep your configuration outside it.

| Key | Selection |
| --- | --- |
| `rs485`, `nine`, `sir`, `lin` | Compile RS-485 direction control, nine-bit addressing, infrared pulses or LIN monitoring. Firmware selects a legal runtime combination. |
| `independent_rts`, `dma_modes`, `auto_address`, `fast_wake` | Independent RTS threshold, selectable DMA behavior, address prefix and alternate wake sampling. `auto_address` requires `nine`. |
| `depth`, `mbist` | 128 uses registers. 1024 and 2048 use synchronous SRAM interfaces and support optional destructive March C- tests. |
| `protection`, `timeout` | APB policy 0, 1 or 2 and a resource wait limit of 0 through 65535 serial clock cycles. Defaults are 2 and 8. Zero disables resource waits. |

1. Run tools from the generated kit. Use `uart_platform` with `files.f` for synthesis or `sim.f` for simulation. The repository RTL contains generator templates. Compile a single generated file list.
2. Drive both clocks, reset inputs and unused handshakes as described in the matching manual. Default protected accesses require `PPROT=1`. Registers occupy the low byte of word-aligned addresses. Use `PSTRB=1` on writes and zero on reads.
3. Build the three `sw/src` files with the matching `sw/include`. Implement the checked bus and lock callbacks. Verify capabilities at startup and serialize access across firmware and DMA.
4. Inspect `profile.json`, `spec/registers.json` and `out/ipxact/`. Set `IPXACT_XSD` to an installed 1685-2014 schema entry point to enable optional offline validation with `xmllint`.
5. Adapt `platform.sdc` and `constraints/uart.upf` to your target. Supply the clock gate, SRAM implementation when selected, and external line circuitry. The templates describe interface assumptions. This IP has no process, platform or implementation-flow dependency.

## Manuals and verification

For PDF generation and the full release sweep, install the documentation dependencies. On Ubuntu, install `python3-venv`, `fontconfig` and `fonts-droid-fallback` first.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
make docs PROFILE=full
python3 configure.py field --config examples/field.json --docs
```

The manuals appear in `out/<profile>/out/databook/`. The [timing bench](tools/manual_trace.sv) runs against the selected RTL and records top-level samples in `timing.json`. Keep the adjacent SVG files with the Markdown and HTML manuals. The PDF renderer uses Droid Sans Fallback. Set `UART_CJK_FONT` to `DroidSansFallbackFull.ttf` if fontconfig cannot locate it. The documentation toolchain is optional for `make check`, `make example` and `make smoke`.

| Command | Scope |
| --- | --- |
| `make lint` | Lint and check the selected kit and C SDK. |
| `make engines` | Check serialization, sampling, stop timing, cancellation and break recovery against the [serial contract](CORE.md). |
| `make smoke` | Generate three representative profiles and check reset, bus and SDK behavior against frozen expectations. |
| `make verify` | Rebuild all 26 presets, including manuals. Compare the RTL and generic gate traces, check the complete regression matrix and write `build/matrix.json`. `UART_JOBS` defaults to 2. |
| `make site` | Refresh the bilingual catalog and three reference sets in `docs/`. |
| `make package` | In a clean Git checkout immediately after `make verify`, check the verified inventory and create the release ZIP and SHA-256 file in `out/`. |

**First-frame reception matters.** The default RX-start wake path showed 154 mismatches in 9,216 stress points at large positive rate offsets. Wake early if the first frame is critical. Read the [operating limits and validation scope](RELEASE_NOTES.md) before integration.

## License and contributions

The OpenIP design, configuration tools, tests, software and manuals use the [Apache License 2.0](LICENSE). Retain the [notices](NOTICE) and the [font license](docs/FONT-LICENSE.txt) for PDF redistribution. See the [contribution guide](CONTRIBUTING.md).
