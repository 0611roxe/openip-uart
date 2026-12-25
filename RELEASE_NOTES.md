# OpenIP UART 1.0

[中文发布说明](RELEASE_NOTES.zh-CN.md) · [Get started](README.md) · [Databooks](docs/index.html)

Tag `v1.0` identifies the standalone digital IP. The source tree includes the generator, templates, preserved upstream files, C11 software, independent testbenches, an executable loopback example and bilingual manuals. The release archive also includes 26 ready-to-use kits. Each kit contains the specific register map, software, simulation and synthesis lists, IP-XACT component, interface constraints, PDF, Markdown, HTML and checksums.

The 1.0 manuals include a clock-domain diagram, port tables, sampled APB and serial traces, DMA and sleep handshakes, programming sequences and a functional register index. Optional traces follow the compiled features. Hardware register `VERSION` remains `0x12`.

## Verify a download

Place the archive beside the published `SHA256SUMS`. Verify the archive and its contents before generating new files.

```sh
sha256sum --strict -c SHA256SUMS
unzip -q openip-uart-1.0.zip
cd openip-uart-1.0
sha256sum --quiet --strict -c SHA256SUMS
make -C out/basic check
```

`manifest.json` records the source commit, verification inputs, tool identifiers, observed behavior and per-profile inventory hashes. To reproduce from a clean Git checkout, install the [manual dependencies](README.md), run `make verify` and then `make package` with the same toolchain and schema settings. A different toolchain can change the manifest or generated files. The complete ZIP uses fixed timestamps and a sorted inventory. Generated logs, simulator binaries and intermediate netlists stay local.

## Verification boundary

- The 26 presets exercise every four-bit protocol mask and every four-bit enhancement mask. They sample combinations, memory depths, protection and timeout settings. Custom configurations need their own validation.
- The regression checks the APB and serial pins, SDK, reset recovery, FIFO and memory behavior, generic synthesis structure and interface templates. The complete sweep includes 4,734 reset cases, 2,630 injected fault cases, 239,616 wake points and 44 invalid configuration cases.
- On each preset, all 3,200 ordinary receive samples within ±2% rate offset matched. Across the wider ±10% stress sweep, 6,139 of 13,440 differed, including 504 six-character results with incorrect data and no error flag.
- The ten standard wake presets had 154 mismatches each in 9,216 wake points. All occurred on RX-start wake at +32,500 through +40,000 ppm. Twelve per preset returned incorrect data without a flag. The 16 fast-wake presets had zero mismatches on the same grid. Wake before the first character when it must be preserved.
- The checks compare exact responses including known stress outcomes. These counts describe the sampled stimuli. They provide no guarantee at other clock ratios or electrical conditions.
- The local reference uses Python 3.12.2, ReportLab 4.4.4, GCC 11.4, Icarus Verilog 13.0, Verilator 5.033 development revision g87d856339 and Yosys 0.60 revision 5bafeb77d. CI uses its own pinned tool distribution.
- The release covers standalone digital behavior. Target timing, power, memory macros, analog front ends, protocol certification and silicon qualification remain integration responsibilities.

See [NOTICE](NOTICE) and [LICENSE](LICENSE) for attribution and distribution terms.
