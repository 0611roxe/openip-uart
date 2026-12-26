# OpenIP UART 2.0 validation scope

[中文](RELEASE_NOTES.zh-CN.md) · [Build and configuration](README.md) · [Serial interfaces](CORE.md)

The standalone package contains the APB4 UART, generator, drivers, verification sources and bilingual manuals. The archive includes 26 generated kits. Each kit provides its own register map, simulation and synthesis lists, checksums, IP-XACT metadata and integration templates.

## Verify the release archive

Download `openip-uart-2.0.zip` and `SHA256SUMS.zip` from the Assets section of [GitHub Release v2.0](https://github.com/0611roxe/openip-uart/releases/tag/v2.0) into the same empty directory. GitHub’s automatic source archives omit the generated kits. Install the dependencies listed in the [README](README.md).

Unpack the checksum file first. Verify the archive before extracting it, then use the inventory inside the archive to check each file.

```sh
unzip -q SHA256SUMS.zip
sha256sum --strict -c SHA256SUMS
unzip -q openip-uart-2.0.zip
cd openip-uart-2.0
sha256sum --strict --quiet -c SHA256SUMS
make -C out/basic check
```

To build locally, run `make verify` followed by `make package` in a clean checkout. The manifest records the source commit, tool identities and kit hashes. The build writes `out/SHA256SUMS` directly.

The validation toolchain used Python 3.12.2, ReportLab 4.4.4, GCC 11.4, Icarus Verilog 13.0, Verilator 5.033 g87d856339, Yosys 0.60 5bafeb77d and offline IP-XACT schema checks. Tool changes can affect generated files and hashes.

## Coverage and limits

- The serial unit tests cover 20,992 frames including all payload values in 40 formats and marked traffic. The preset regression checks software, APB, serial traffic, FIFO behavior and clock domain crossings. It includes 4,734 reset cases, 2,630 fault injections, 239,616 wake points and 44 rejected configurations.
- The same pin test runs on RTL and a generic Yosys netlist for each preset. It compares bus data and wait cycles, external loopback, parity errors, false starts, break, reset and March C- when enabled. The SRAM tests use the supplied behavioral model. Netlist simulation uses zero delay. Extra pin tests cover a simultaneous holding-register write and capture, a damaged address stop bit and consecutive LIN headers.
- All 3,200 ordinary and 3,840 wake samples per preset at offsets within ±2% matched. The wider ordinary sweep through ±10% produced 6,139 mismatches in 13,440 samples per preset, including 504 wrong six-character sequences without an error flag.
- Each of the ten standard wake presets had 154 mismatches in 9,216 points, including 12 unflagged sequences. They occurred at +32,500 to +40,000 ppm on RX-start wake. All 16 fast-wake presets matched on this grid. Wake ahead of the first character if losing it would be unsafe.
- Replaying the frozen observations includes these known stress outcomes. The grid provides no electrical tolerance guarantee. Validate custom configurations, clock ratios, CDC and reset constraints, macro and gate models, extracted timing, physical rules and power for the target implementation before silicon use.
