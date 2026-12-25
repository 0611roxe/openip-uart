<img src="../assets/ecos_logo_color.svg" alt="eCOS" width="44">

# OpenIP UART Databook

`basic   /   1.0   /   a166d5bc36ae8165`

[PDF](Databook.pdf) · [HTML](Databook.html) · [简体中文](Databook.zh-CN.md) · [Trace data](timing.json)

## Contents

<details><summary>01   Architecture</summary>

- [1.1   Instance summary](#page3)
- [1.2   Port and bus contract](#page4)

<details><summary>Pin reference</summary>

- [1.3.1   Bus, clocks and reset pins](#page5)
- [1.3.2   Serial and modem pins](#page6)
- [1.3.3   DMA and power control pins](#page7)

</details>

- [1.4   APB read and error response](#page8)

</details>

<details><summary>02   Operation</summary>

- [2.1   UART initialization sequence](#page9)
- [2.2   First transfer and reconfiguration](#page10)
- [2.3   Serial frame and baud calculation](#page11)
- [2.4   Interrupts, flow and DMA](#page12)
- [2.5   Interrupt service and error recovery](#page13)
- [2.6   Receive DMA handshake](#page14)
- [2.7   Sleep entry and explicit wake](#page15)

</details>

<details><summary>03   Integration</summary>

- [3.1   Driver and fault handling](#page16)
- [3.2   Clocks, resets and storage](#page17)
- [3.3   Operating limits](#page18)

</details>

<details><summary>04   Registers</summary>

- [4.1   Register overview](#page19)
- [4.2   Address decoding and access rules](#page20)

<details><summary>Data path and control</summary>

- [4.3.1   Data path and control index](#page21)
- [4.3.2   Data window and divisor latches](#page22)
- [4.3.3   Interrupt identification and FIFO control](#page23)
- [4.3.4   Line format and modem control](#page24)
- [4.3.5   Line and modem status](#page25)
- [4.3.6   Receive snapshot](#page26)
- [4.3.7   FIFO status and occupancy](#page27)
- [4.3.8   Baud, flow and software reset](#page28)

</details>


<details><summary>Identification and test</summary>

- [4.4.1   Identification and test index](#page29)
- [4.4.2   Device identity and capabilities](#page30)
- [4.4.3   Capacity and upper bits](#page31)
- [4.4.4   Bus and peripheral capabilities](#page32)
- [4.4.5   FIFO and break controls](#page33)
- [4.4.6   Busy status and register banks](#page34)
- [4.4.7   FIFO diagnostic access](#page35)

</details>


<details><summary>Options and addressing</summary>

- [4.5.1   Options and addressing index](#page36)
- [4.5.2   Transmit control and protocol capabilities](#page37)

</details>


<details><summary>Protocol and capabilities</summary>

- [4.6.1   Protocol and capabilities index](#page38)
- [4.6.2   Interface and option discovery](#page39)

</details>

- [4.7   Inactive register slots](#page40)

</details>

## 01   Architecture

<a name="page3"></a>

### 1.1   Instance summary

**Compiled hardware**

basic uses a 32-bit APB4 interface with independent PCLK and SCLK domains. Each direction has a 128-character FIFO. Reset selects the single-character path. Enable FIFO mode in FCR before using the queues.

**Identity**

Top module uart_platform. XCAP 0x00. PCAP 0x28. Option mask 0x00. VERSION = 0x12 identifies the register interface. The package version is 1.0.

**Protocol and option switches**

None. All extensions start inactive. The wake sampling path is fixed during generation.

**Design files**

Use files.f for synthesis and sim.f for simulation from the kit directory. The component and its APB4 definitions are in out/ipxact. The C11 driver uses sw/include and sw/src. The register schema is spec/registers.json.

**Integration boundary**

Digital IP only. Supply a transceiver, pad logic, clock gate implementation, reset distribution and timing constraints for the target technology. Verify the selected configuration before use.

![Figure 1-1    Data paths and clock domains. Control and data arrows show logical direction.](../assets/architecture-128.svg)

Figure 1-1    Data paths and clock domains. Control and data arrows show logical direction.

<a name="page4"></a>

### 1.2   Port and bus contract

**APB4 target**

Drive psel with address and controls in setup, then assert penable. Hold paddr[7:0], pwrite, pwdata[31:0], pstrb[3:0] and pprot[2:0] stable through the edge that accepts pready. Sample prdata[31:0] or pslverr at completion. The bridge permits one outstanding access.

**Data lanes**

Registers occupy the low byte of aligned words. Read with PSTRB zero. For writes use 0x1. Upper lanes alone have no effect. Misalignment, invalid protection, strobed reads and locked writes return errors. An error response suppresses the register read or write.

**Protection and waits**

Protection 2. Policy 0 accepts all attributes, 1 allows privileged data (1 or 3), and 2 allows privileged secure data (1). Resource timeout is 8 SCLK cycles. Zero disables waits. Bridge synchronization adds latency independently.

**Serial and modem**

uart_rx is asynchronous. uart_tx idles high. The modem inputs cts_n, dsr_n, ri_n and dcd_n are active low. Tie unused inputs high. Outputs are rts_n, dtr_n, out1_n and out2_n. irq is active high in PCLK. baud_tick, tx_idle and rx_idle originate on the serial side.

**Direction**

rs485_de is active high and rs485_re_n is active low. Without RS-485 both outputs are tied low. The pins drive an external transceiver.

<a name="page5"></a>

### 1.3.1   Bus, clocks and reset pins

| Port | I/O | Domain | Function |
| --- | --- | --- | --- |
| pclk | IN | PCLK | Rising edge samples APB signals. |
| sclk | IN | SCLK | Serial reference. Keep running during sleep. |
| presetn | IN | Async | Low aborts both sides. Release synchronously in each domain. |
| sresetn | IN | Async | Low aborts both sides. Release synchronously in each domain. |
| psel | IN | PCLK | Select the target in setup and access. |
| penable | IN | PCLK | Low in setup, high during access and waits. |
| pwrite | IN | PCLK | High for a write, low for a read. |
| paddr[7:0] | IN | PCLK | Byte offset from the aligned peripheral base. |
| pstrb[3:0] | IN | PCLK | Byte enables. Select lane zero for writes. |
| pprot[2:0] | IN | PCLK | Access attributes. Value 1 works for every policy. |
| pwdata[31:0] | IN | PCLK | Write payload in bits 7 to 0. |
| prdata[31:0] | OUT | PCLK | Zero outside a successful completion. |
| pready | OUT | PCLK | High on the terminal access beat. |
| pslverr | OUT | PCLK | Sample with PREADY. Discard failed reads. |
| irq | OUT | PCLK | Active high, synchronized interrupt level. |

<a name="page6"></a>

### 1.3.2   Serial and modem pins

| Port | I/O | Domain | Function |
| --- | --- | --- | --- |
| uart_rx | IN | Async | Idle high. Connect a line receiver or tie high. |
| uart_tx | OUT | SCLK | Ordinary UART idles high. |
| baud_tick | OUT | SCLK | Sample enable. Do not treat it as a clock. |
| tx_idle | OUT | SCLK | Quiet indicators for power management. |
| rx_idle | OUT | SCLK | Quiet indicators for power management. |
| cts_n | IN | Async | Clear to send. Automatic CTS checks active low. |
| dsr_n | IN | Async | Data set ready. Tie high if unused. |
| ri_n | IN | Async | Ring indicator. Tie high if unused. |
| dcd_n | IN | Async | Carrier detect. Tie high if unused. |
| rts_n | OUT | SCLK | Request to send or automatic receive flow. |
| dtr_n | OUT | SCLK | Data terminal ready, active low. |
| out1_n | OUT | SCLK | Auxiliary outputs, active low. |
| out2_n | OUT | SCLK | Auxiliary outputs, active low. |
| rs485_de | OUT | SCLK | External driver enable. Tied low when absent. |
| rs485_re_n | OUT | SCLK | Receiver enable, active low. Tied low when absent. |

<a name="page7"></a>

### 1.3.3   DMA and power control pins

| Port | I/O | Domain | Function |
| --- | --- | --- | --- |
| dma_tx_req_n | OUT | SCLK | TX occupancy reached the low watermark. |
| dma_tx_single_n | OUT | SCLK | Space for a transmit character. |
| dma_rx_req_n | OUT | SCLK | RX occupancy reached the receive trigger. |
| dma_rx_single_n | OUT | SCLK | At least one character is ready. |
| dma_tx_ack_n | IN | SCLK | Drive low after servicing. Tie high if unused. |
| dma_rx_ack_n | IN | SCLK | Drive low after servicing. Tie high if unused. |
| sleep_req | IN | SCLK | Request internal clock gating. Tie low if unused. |
| sleep_ack | OUT | SCLK | The controller has accepted the sleep request. |
| wake_req | IN | SCLK | Assert high to wake early. Tie low if unused. |
| wake_pending | OUT | SCLK | A wake occurred. Clear by dropping sleep_req. |
| test_en | IN | SCLK | Force the gate open. Hold low for normal use. |

<a name="page8"></a>

### 1.4   APB read and error response

**Reading the traces**

The bench drives PCLK and SCLK at 100 MHz with aligned edges. Each column records the value immediately before a rising edge. Index 1 is setup. Wait in access from 2 through 10. At 11, sample PREADY, PSLVERR and the read data together. Other clock ratios change the wait count.

![Figure 1-2    Aligned read. ID at 0x44 returns 0x55 with PPROT = 1 and PSTRB = 0.](../assets/read.svg)

Figure 1-2    Aligned read. ID at 0x44 returns 0x55 with PPROT = 1 and PSTRB = 0.

![Figure 1-3    Misaligned read at 0x45 with the same attributes. PSLVERR is high at completion. Discard the read data.](../assets/fault.svg)

Figure 1-3    Misaligned read at 0x45 with the same attributes. PSLVERR is high at completion. Discard the read data.

## 02   Operation

<a name="page9"></a>

### 2.1   UART initialization sequence

**Initial conditions**

Release both resets with both clocks running. Use SCLK = 100 MHz, 115200 baud and 8N1. Keep the line idle and DMA inactive. Only the configuration routine may access the UART.

**APB4 transfer requirements**

Use PPROT = 1. Set PSTRB to 0 for reads and 1 for writes. Sample PSLVERR with PSEL, PENABLE and PREADY high. Stop on a bus error, polling timeout or readback mismatch.

**Table 2-1    Initialization accesses for 115200 baud, 8N1**

| Step | Operation | Register | Byte offset | Value or test | Function |
| --- | --- | --- | --- | --- | --- |
| 1 | Read | [ID](#reg-ID) | 0x44 | 0x55 | Verify the device identifier. |
| 2 | Poll | [FLAGS](#reg-FLAGS) | 0x28 | BUSY = 0 | Wait for idle with a finite timeout. |
| 3 | Write | [IER](#reg-IER) | 0x04 | 0x00 | Mask interrupt sources with DLAB clear. |
| 4 | Write | [LCR](#reg-LCR) | 0x0C | 0x83 | Select 8N1 and open the divisor bank. |
| 5 | Read | [LCR](#reg-LCR) | 0x0C | 0x83 | Confirm DLAB before divisor writes. |
| 6 | Write | [DLM](#reg-DLM) | 0x04 | 0x00 | Load the high byte of the divisor. |
| 7 | Write | [DLL](#reg-DLL) | 0x00 | 0x36 | Load the low byte. The divisor is 54. |
| 8 | Write | [FRAC](#reg-FRAC) | 0x34 | 0x41 | Set the fraction to 65/256. |
| 9 | Read | [DLM](#reg-DLM) | 0x04 | 0x00 | Verify the upper byte. |
| 10 | Read | [DLL](#reg-DLL) | 0x00 | 0x36 | Verify the lower byte. |
| 11 | Read | [FRAC](#reg-FRAC) | 0x34 | 0x41 | Verify the fraction. |
| 12 | Write | [FCR](#reg-FCR) | 0x08 | 0x07 | Enable and flush both FIFOs. |
| 13 | Read | [SFCR](#reg-SFCR) | 0x6C | 0x01 | Verify FIFO enable and trigger code. |
| 14 | Write | [LCR](#reg-LCR) | 0x0C | 0x03 | Clear DLAB to restore data access. |
| 15 | Read | [LCR](#reg-LCR) | 0x0C | 0x03 | Verify the data window and format. |

**Completion criteria**

Confirm LCR = 0x03 and SFCR = 0x01. A busy write can leave DLAB unchanged. Read SFCR to check FIFO settings because offset 0x08 reads IIR.

<a name="page10"></a>

### 2.2   First transfer and reconfiguration

**Instance identification**

Before enabling data transfer, compare CAP, PCAP, XCAP, FIFO depth and option bits with the generated header. An absent OPTSTAT at 0xFC reads zero. CAP.PEEK indicates that FLAGS.BUSY is available without acknowledging interrupts.

**External loopback test**

In the testbench, connect uart_tx to uart_rx before transmission. Use the initialized 8N1 configuration and bounded polls. The receiver must return one character with no line errors.

**Table 2-2    Transmit and receive checks in external loopback**

| Step | Operation | Register | Byte offset | Value or test | Function |
| --- | --- | --- | --- | --- | --- |
| 1 | Poll | [FLAGS](#reg-FLAGS) | 0x28 | ROOM = 1 | Wait for transmit capacity. |
| 2 | Write | [THR](#reg-THR) | 0x00 | 0x55 | Enqueue one character. |
| 3 | Poll | [FLAGS](#reg-FLAGS) | 0x28 | RX = 1 | Wait for received data. |
| 4 | Read | [RXTAKE](#reg-RXTAKE) | 0x20 | [4:0] = 0x01 | Capture the head and verify its status. |
| 5 | Read | [RXDATA](#reg-RXDATA) | 0x24 | 0x55 | Compare the captured byte. |
| 6 | Poll | [FLAGS](#reg-FLAGS) | 0x28 | IDLE = 1 | Wait for the transmitter to finish. |

**Data integrity**

THR completion indicates that the bus transaction finished. Check FLAGS.TXLOST for dropped writes. RXTAKE consumes a character when DR is set. Prevent other readers from replacing the snapshot before reading RXDATA.

**Reconfiguration conditions**

Stop DMA and competing writers, drain both queues, clear break and exit FIFO test. Confirm that TX and RX are idle. Changing FIFO mode flushes both queues. RESET = 0xA5 discards state and is reserved for recovery.

<a name="page11"></a>

### 2.3   Serial frame and baud calculation

![Figure 2-1    TX of 0xA6 in 8N1. With divisor 2 and FRAC = 0, each bit spans 32 SCLK cycles (320 ns at 100 MHz).](../assets/serial.svg)

Figure 2-1    TX of 0xA6 in 8N1. With divisor 2 and FRAC = 0, each bit spans 32 SCLK cycles (320 ns at 100 MHz).

**Wire order**

A low start bit follows idle high. Read D0 first. Here the data is 0, 1, 1, 0, 0, 1, 0, 1. A high stop bit ends the frame. Adjacent equal bits have no transition. The ordinary receiver uses a majority vote across three samples.

**Selecting the nearest rate**

Baud = SCLK / (16 x (D + FRAC / 256)). D = 0 stops the generator. Round 16 x SCLK_Hz / target_baud to obtain Q. Use D = Q >> 8 and FRAC = Q & 255. D must be 1 through 65535. Each fractional carry adds one SCLK cycle to a sample interval. An 8N1 frame occupies ten bit times.

| Target | D | FRAC | Actual baud | Error (ppm) |
| --- | --- | --- | --- | --- |
| 9600 | 651 | 11 | 9599.98 | -2.00 |
| 115200 | 54 | 65 | 115199.08 | -8.00 |
| 1000000 | 6 | 64 | 1000000.00 | +0.00 |
| 3125000 | 2 | 0 | 3125000.00 | +0.00 |

**Example conditions**

All rows assume a 100 MHz serial reference. Check the combined errors of the local divider, reference clock and remote transmitter.

<a name="page12"></a>

### 2.4   Interrupts, flow and DMA

**Interrupt order**

Read IIR bits 3:0. In descending priority the causes are line status (6), RX trigger (4), RX timeout (12), TX low (2), modem (0), busy write (7) and none (1). Recheck after servicing each source. The PCLK synchronization adds delay.

**Acknowledgement**

Reading IIR for cause 2 acknowledges TX. Read LSR for line errors and MSR for modem changes. Drain RX or clear its queue for receive service. Read USR to acknowledge a busy write. FLAGS reads have no such side effect.

**Queue policy**

RX trigger codes 0 to 3 select 1, 32, 64 and 126 characters. TX requests use occupancy at or below TXMARK. Write an upper threshold first if present. Read the low count before the high count. Exclude competing readers during the snapshot.

**DMA and flow**

Use dma_tx_req_n, dma_rx_req_n, dma_tx_single_n and dma_rx_single_n with active-low acknowledgements dma_tx_ack_n and dma_rx_ack_n synchronous to SCLK. Tie unused acknowledgements high. Complete data movement before acknowledgement. DMASA acknowledges both directions. FLOW selects automatic CTS and RTS.

**Full and empty access**

With resource waits enabled an empty RBR or full THR can time out. With waits disabled a completed write can still lose data. Check TXLOST. A newly available slot wins on the deadline.

<a name="page13"></a>

### 2.5   Interrupt service and error recovery

| IIR[3:0] | Enable | Cause | Service action in priority order |
| --- | --- | --- | --- |
| 0x6 | IER[2] | Line status | Inspect LSR. Preserve per-byte tags using RXTAKE. |
| 0x4 | IER[0] | RX trigger | Drain below the selected trigger. |
| 0xC | IER[0] | RX timeout | Read pending characters even below the trigger. |
| 0x2 | IER[1] | TX low | The IIR read acknowledges it. Refill or mask. |
| 0x0 | IER[3] | Modem event | Read MSR and retain the change bits. |
| 0x7 | - | Busy write | Read USR. Retry configuration after idle. |
| 0x1 | - | No interrupt | Exit the service loop. |

**Status belongs to a character**

RXTAKE consumes the head when DR is set and copies its byte into RXDATA. Interpret BI, FE and PE on that item. OE indicates lost input. Reject or flag damaged data before passing it upstream. A second RXTAKE replaces the snapshot.

**Busy writes and destructive reads**

A busy LCR write preserves format and DLAB but can still change the break bit. The busy interrupt is separate from PSLVERR. Use FLAGS.BUSY for polling. Read USR only when acknowledging the event. Bound the service loop if traffic continues.

<a name="page14"></a>

### 2.6   Receive DMA handshake

![Figure 2-2    One pending RX byte. The RBR read completes at sample 11. The DMA master acknowledges at 13.](../assets/dma.svg)

Figure 2-2    One pending RX byte. The RBR read completes at sample 11. The DMA master acknowledges at 13.

**What the lines mean**

The default held mode asserts active-low RX request at the FIFO trigger and RX single when data is available. Here the trigger is one and IER.RX is enabled. IRQ follows the synchronized source. Both DMA lines remain asserted after the data read until the explicit acknowledgement.

**Size each transfer**

Service one byte per APB transfer. A held request can outlive its original condition. Check the available count before a burst and assign one consumer per queue. Acknowledge only after successful data movement. DMASA bit 0 clears both directions.

**Transmit path**

TX request indicates the low watermark. TX single indicates a free slot. Both can assert soon after reset. Mask an unused DMA channel and hold its acknowledgement high.

<a name="page15"></a>

### 2.7   Sleep entry and explicit wake

![Figure 2-3    SCLK samples. A one-cycle wake_req pulse at sample 4 wakes the gated domain.](../assets/wake.svg)

Figure 2-3    SCLK samples. A one-cycle wake_req pulse at sample 4 wakes the gated domain.

**Before requesting sleep**

Start the divider, close DLAB, stop DMA traffic and clear pending service. The example waits for quiet before raising sleep_req. With no activity, the two idle counters each require 192 sample enables. FLAGS.IDLE alone only describes the transmit path.

**At wake**

Keep SCLK running. A local APB selection, test enable, DMA acknowledgement, synchronized RX low or modem change can restore the core clock. The example drives wake_req before any start bit. Observe sleep_ack low and wake_pending high, then drop sleep_req to clear pending.

**Reset during an access**

Either reset cancels the bridge. Drop PSEL and PENABLE, restore both clocks and reinitialize. Check the peer before replaying any byte that may already have left the pin.

## 03   Integration

<a name="page16"></a>

### 3.1   Driver and fault handling

**Driver contract**

Use the matched uart_safe.h and the three sw/src C files. Provide a byte transfer callback with terminal error reporting, a nonblocking lock and an unlock callback. Share one zero-initialized uart_device. Serialize the interrupt handler, DMA and external producers.

**Start and recover**

uart_safe_init checks the hardware at idle before writing. A capability mismatch returns UART_UNSUPPORTED or a verification error. UART_AGAIN means retry when ready. UART_BUSY signals a conflicting access or state. On a failed write check recovery. Use uart_safe_reset and reinitialize before further traffic.

**Ownership**

The lock covers a single API call. Keep multi-call sequences exclusive. The legacy uart_port API cannot propagate bus errors. Stop other producers before changing configuration. Use uart_safe_normal to leave extension mode and release the driver.

**Access boundaries**

Unimplemented enhancement slots between 0x94 and 0xA0 read zero and ignore valid writes. Missing protocol controls between 0xE4 and 0xF4 reject low-byte writes. Do not probe capabilities by writing reserved locations.

**Troubleshooting**

Check both clocks, reset release and access policy first. If TX is silent, check divisor, DLAB, FIFO halt, break and CTS. For missing RX verify line polarity, format, overrun and optional filters.

<a name="page17"></a>

### 3.2   Clocks, resets and storage

**Clock crossings**

PCLK and SCLK may be asynchronous. Requests, acknowledgements and interrupt levels use 2 stages. Constrain the 24-bit command and 9-bit response bundles with finite flight times. Resolve every collection in platform.sdc on the target netlist. Never cut all paths between the clocks.

**Reset domains**

Either presetn or sresetn low aborts both sides. The requester must withdraw its transfer. Each domain releases after two local rising edges. Verify minimum pulse width, recovery, removal, skew, reset reconvergence and synchronizer reliability in the target implementation.

**Sleep and test**

Keep SCLK running. Drive sleep_req, wake_req and test_en synchronous to SCLK. Keep them low during ordinary use. Wait for sleep_ack before relying on clock stop. After wake_pending, clear sleep_req. For first-frame-sensitive traffic wake early. Use a characterized low-latch gate and time both sides.

**Storage**

The queues use registers. Unreset data is qualified by queue state. Never infer valid data from an empty entry.

**Power intent**

constraints/uart.upf describes one powered domain. The integration supplies VDD and VSS. Verify clock gating, IO delays, resets, test mode and power intent for the selected cell library. No physical signoff is implied.

<a name="page18"></a>

### 3.3   Operating limits

**Baud error**

All 3,200 normal receive points per release preset within +/-2% matched the expected data. Extending the sweep to +/-10% produced incorrect data, including errors without status flags. Budget clock error and jitter independently.

**First frame**

The wake sweep has 9,216 points per preset. The standard path showed 154 mismatches on RX-start wake at positive offsets from 32,500 to 40,000 ppm. With fast_wake the same grid showed none. Wake early and validate when the first frame matters.

**Scope**

These observations cover the published presets and stimuli. Recheck custom configurations, electrical conditions, clocks and external transceivers.

**Waveform reproducibility**

The manual generator runs manual_trace.sv against the selected sim.f with Icarus Verilog. timing.json records sampled pins, the bench digest and clock periods. Sample columns are discrete observations before rising edges. They do not measure propagation delays.

## 04   Registers

<a name="page19"></a>

### 4.1   Register overview

**Map for this instance**

The APB target decodes a 256-byte window. This profile implements 42 register names at 38 active offsets. The 4 additional names share addresses selected by the access direction or LCR.DLAB. Each access transfers one byte.

| Group | Byte offsets | Slots | Purpose |
| --- | --- | --- | --- |
| [Data path and control](#page21) | 0x00 - 0x40 | 17 | Data, format, interrupts, FIFOs |
| [Identification and test](#page29) | 0x44 - 0x90 | 20 | Device ID, capacity, shadow controls |
| [Options and addressing](#page36) | 0xA4 - 0xC0 | 8 | Flow, DMA, protocol and address |
| [Protocol and capabilities](#page38) | 0xC4 - 0xF8 | 9 | LIN, direction, filters and options |

**Reading the map**

Select a row to open the corresponding index. Slot counts include inactive addresses listed for this profile. Gaps inside a range are reserved. The index shows reset values, access direction and selection conditions. Select an active register to see its fields.

**Before the first access**

Check ID, VERSION and the capability registers against the generated header. With DLAB clear, writing 0x00 queues data in THR and reading 0x00 consumes RBR. With DLAB set, both operations access DLL instead.

**Polling and side effects**

Poll FLAGS for room, data and busy status. Reading USR acknowledges busy writes. A read of RXTAKE can consume a character. Serialize accesses that change the divisor bank or update a snapshot.

<a name="page20"></a>

### 4.2   Address decoding and access rules

**Byte offsets**

Add the listed offset to the base address exactly once. At base 0x4000_0000 the LCR address is 0x4000_000C. The peripheral takes paddr[7:0]. Decode higher address bits externally. The stride is four bytes, with payload in bits 7 to 0.

| Offset | DLAB | Read | Write |
| --- | --- | --- | --- |
| 0x00 | 0 | RBR | THR |
| 0x00 | 1 | DLL | DLL |
| 0x04 | 0 | IER | IER |
| 0x04 | 1 | DLM | DLM |
| 0x08 | 0 / 1 | IIR | FCR |
| 0x34 | 0 | FRAC | Ignored |
| 0x34 | 1 | FRAC | FRAC |

**Access notation**

R means read, W means write and RW allows both. A register with mixed fields can include read-only bits. Write only the intended mask to fields cleared by writing a one. RSVD marks reserved bits. Write zero to these bits and ignore them on read.

**Reset and availability**

Reset is shown as a byte and as individual bits. A dash indicates no defined reset data. Write-only values represent control state. An inactive slot reads zero and ignores writes. Missing slots are outside the instance map. Use capability bits before accessing optional controls.

<a name="page21"></a>

### 4.3.1   Data path and control index

**Byte offsets  0x00 - 0x40**

| Offset | Register | Function | I/O | Reset | Condition |
| --- | --- | --- | --- | --- | --- |
| 0x00 | [RBR](#reg-RBR) | Receiver buffer | R | n/a | DLAB=0 |
| 0x00 | [THR](#reg-THR) | Transmit holding register | W | n/a | DLAB=0 |
| 0x00 | [DLL](#reg-DLL) | Divisor low byte | RW | 0x00 | DLAB=1 |
| 0x04 | [DLM](#reg-DLM) | Divisor high byte | RW | 0x00 | DLAB=1 |
| 0x04 | [IER](#reg-IER) | Interrupt enables | RW | 0x00 | DLAB=0 |
| 0x08 | [IIR](#reg-IIR) | Interrupt identification | R | 0x01 | always |
| 0x08 | [FCR](#reg-FCR) | FIFO control | W | 0x00 | always |
| 0x0C | [LCR](#reg-LCR) | Line control | RW | 0x00 | always |
| 0x10 | [MCR](#reg-MCR) | Modem control | RW | 0x00 | always |
| 0x14 | [LSR](#reg-LSR) | Line status | R | 0x60 | always |
| 0x18 | [MSR](#reg-MSR) | Modem status | R | 0x00 | always |
| 0x1C | [SCR](#reg-SCR) | Scratch byte | RW | 0x00 | always |
| 0x20 | [RXTAKE](#reg-RXTAKE) | Receive status and pop | R | 0x60 | DLAB=0 |
| 0x24 | [RXDATA](#reg-RXDATA) | Captured receive byte | R | 0x00 | always |
| 0x28 | [FLAGS](#reg-FLAGS) | Polling status and transmit loss | RW | 0x07 | always |
| 0x2C | [TXCOUNT](#reg-TXCOUNT) | Transmit count | R | 0x00 | always |
| 0x30 | [RXCOUNT](#reg-RXCOUNT) | Receive count | R | 0x00 | always |
| 0x34 | [FRAC](#reg-FRAC) | Fractional divisor | RW | 0x00 | write DLAB=1 |
| 0x38 | [FLOW](#reg-FLOW) | Automatic flow control | RW | 0x00 | always |
| 0x3C | [TXMARK](#reg-TXMARK) | Transmit threshold | RW | 0x00 | always |
| 0x40 | [RESET](#reg-RESET) | Software reset key | W | n/a | always |

<a name="page22"></a>

### 4.3.2   Data window and divisor latches

**Byte offsets  0x00 - 0x04**

<a name="reg-RBR"></a>

**RBR   /   0x00   /   R   /   Receiver buffer**

Reset  n/a   /   Access condition  DLAB=0

| Bit | 7:0 |
| :---: | :---: |
| Field | DATA |
| Reset | -------- |

Read and consume the oldest received character.

<a name="reg-THR"></a>

**THR   /   0x00   /   W   /   Transmit holding register**

Reset state  n/a   /   Access condition  DLAB=0

| Bit | 7:0 |
| :---: | :---: |
| Field | DATA |
| Reset | -------- |

Enqueue a character if space is available. Check FLAGS first.

<a name="reg-DLL"></a>

**DLL   /   0x00   /   RW   /   Divisor low byte**

Reset  0x00   /   Access condition  DLAB=1

| Bit | 7:0 |
| :---: | :---: |
| Field | DIV_LO |
| Reset | 00000000 |

Low divisor byte. A write reloads the counter.

<a name="reg-DLM"></a>

**DLM   /   0x04   /   RW   /   Divisor high byte**

Reset  0x00   /   Access condition  DLAB=1

| Bit | 7:0 |
| :---: | :---: |
| Field | DIV_HI |
| Reset | 00000000 |

High divisor byte. Program before DLL.

<a name="reg-IER"></a>

**IER   /   0x04   /   RW   /   Interrupt enables**

Reset  0x00   /   Access condition  DLAB=0

| Bit | 7:4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| Field | RSVD | MS | LINE | TX | RX |
| Reset | 0000 | 0 | 0 | 0 | 0 |

- `RSVD [7:4]`  Reserved.
- `MS [3]`  Enable modem change interrupts.
- `LINE [2]`  Enable receive line error interrupts.
- `TX [1]`  Enable transmit low watermark interrupts.
- `RX [0]`  Enable receive trigger and timeout interrupts.

Enable modem, line, transmit and receive interrupts.

<a name="page23"></a>

### 4.3.3   Interrupt identification and FIFO control

**Byte offsets  0x08**

<a name="reg-IIR"></a>

**IIR   /   0x08   /   R   /   Interrupt identification**

Reset  0x01   /   Access condition  always

| Bit | 7:6 | 5:4 | 3:0 |
| :---: | :---: | :---: | :---: |
| Field | FIFO | RSVD | ID |
| Reset | 00 | 00 | 0001 |

- `FIFO [7:6]`  00 selects the single-character path. 11 indicates FIFO mode.
- `RSVD [5:4]`  Reserved.
- `ID [3:0]`  Highest pending cause. A read returning ID = 0x2 acknowledges TX.

For example, 0xC2 indicates FIFO mode and a TX interrupt. The read acknowledges TX. Recheck IIR after service. The ID codes below are in descending priority order.

| 0x6 | 0x4 | 0xC | 0x2 | 0x0 | 0x7 | 0x1 |
| --- | --- | --- | --- | --- | --- | --- |
| Line error | RX trigger | RX timeout | TX low | Modem | Busy write | None |

<a name="reg-FCR"></a>

**FCR   /   0x08   /   W   /   FIFO control**

Reset state  0x00   /   Access condition  always

| Bit | 7:6 | 5:3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| Field | TRIG | RSVD | TXRST | RXRST | EN |
| Reset | 00 | 000 | 0 | 0 | 0 |

- `TRIG [7:6]`  Codes 00, 01, 10 and 11 select 1, 32, 64, 126 received characters, respectively.
- `RSVD [5:3]`  Reserved.
- `TXRST [2]`  Write 1 to issue a transmit FIFO flush pulse.
- `RXRST [1]`  Write 1 to issue a receive FIFO flush pulse.
- `EN [0]`  1 enables both FIFOs. A change of mode flushes both queues.

Write 0x07 to enable and clear both queues. To select half capacity without clearing active FIFOs, write 0x81. Read SFCR to verify the setting.

<a name="page24"></a>

### 4.3.4   Line format and modem control

**Byte offsets  0x0C - 0x10**

<a name="reg-LCR"></a>

**LCR   /   0x0C   /   RW   /   Line control**

Reset  0x00   /   Access condition  always

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1:0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | DLAB | BC | SP | EPS | PEN | STOP | DLS |
| Reset | 0 | 0 | 0 | 0 | 0 | 0 | 00 |

- `DLAB [7]`  1 selects the divisor bank. 0 restores the data window.
- `BC [6]`  1 requests continuous low after the current frame. Clear to release.
- `SP [5]`  With PEN set, 1 selects fixed parity and 0 selects normal parity.
- `EPS [4]`  0 selects odd parity or a fixed 1. 1 selects even parity or a fixed 0.
- `PEN [3]`  1 enables parity generation and checking. 0 disables parity.
- `STOP [2]`  0 selects one stop bit. 1 selects 1.5 bits for five data bits or two otherwise.
- `DLS [1:0]`  00, 01, 10 and 11 select 5, 6, 7 and 8 data bits. Use LCR = 0x03 for 8N1.

In normal UART mode a busy write can change BC only. Retry at idle and verify the value. Clear DLAB before accessing data.

<a name="reg-MCR"></a>

**MCR   /   0x10   /   RW   /   Modem control**

Reset  0x00   /   Access condition  always

| Bit | 7:5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | RSVD | LOOP | OUT2 | OUT1 | RTS | DTR |
| Reset | 000 | 0 | 0 | 0 | 0 | 0 |

- `RSVD [7:5]`  Reserved.
- `LOOP [4]`  1 routes TX to RX internally and holds uart_tx high in normal UART mode.
- `OUT2 [3]`  1 drives out2_n low. In loopback this bit supplies DCD.
- `OUT1 [2]`  1 drives out1_n low. In loopback this bit supplies RI.
- `RTS [1]`  1 asserts manual RTS. Automatic RTS overrides this bit. Loopback feeds CTS.
- `DTR [0]`  1 drives dtr_n low. In loopback this bit supplies DSR.

In loopback all four modem outputs stay high. The internal status inputs follow the control bits.

<a name="page25"></a>

### 4.3.5   Line and modem status

**Byte offsets  0x14 - 0x1C**

<a name="reg-LSR"></a>

**LSR   /   0x14   /   R   /   Line status**

Reset  0x60   /   Access condition  always

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | RFE | TEMT | THRE | BI | FE | PE | OE | DR |
| Reset | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |

- `RFE [7]`  In FIFO mode at least one queued character has a line error.
- `TEMT [6]`  The transmit queue and serial pipeline are idle.
- `THRE [5]`  The transmit queue is empty. A frame may still be on the wire.
- `BI [4]`  Break detected for the head character.
- `FE [3]`  Stop bit error on the head character.
- `PE [2]`  Parity error on the head character.
- `OE [1]`  Receive overrun. Incoming data was lost.
- `DR [0]`  A received character is available.

Read line status and clear reported errors.

<a name="reg-MSR"></a>

**MSR   /   0x18   /   R   /   Modem status**

Reset  0x00   /   Access condition  always

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | DCD | RI | DSR | CTS | DDCD | DRI | DDSR | DCTS |
| Reset | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- `DCD [7]`  Active carrier detect.
- `RI [6]`  Active ring indicator.
- `DSR [5]`  Active data set ready.
- `CTS [4]`  Clear to send is asserted.
- `DDCD [3]`  Carrier detect changed.
- `DRI [2]`  Ring indication changed from asserted to inactive.
- `DDSR [1]`  Data set ready changed.
- `DCTS [0]`  Clear to send changed.

Current modem inputs and read-to-clear change flags.

<a name="reg-SCR"></a>

**SCR   /   0x1C   /   RW   /   Scratch byte**

Reset  0x00   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | DATA |
| Reset | 00000000 |

Software scratch byte.

<a name="page26"></a>

### 4.3.6   Receive snapshot

**Byte offsets  0x20 - 0x24**

<a name="reg-RXTAKE"></a>

**RXTAKE   /   0x20   /   R   /   Receive status and pop**

Reset  0x60   /   Access condition  DLAB=0

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | RFE | TEMT | THRE | BI | FE | PE | OE | DR |
| Reset | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |

- `RFE [7]`  In FIFO mode at least one queued character has a line error.
- `TEMT [6]`  The transmit queue and serial pipeline are idle.
- `THRE [5]`  The transmit queue is empty. A frame may still be on the wire.
- `BI [4]`  Break detected for the head character.
- `FE [3]`  Stop bit error on the head character.
- `PE [2]`  Parity error on the head character.
- `OE [1]`  Receive overrun. Incoming data was lost.
- `DR [0]`  A received character is available.

Atomically latch the head byte in RXDATA and return status. Acknowledge overrun and timeout.

<a name="reg-RXDATA"></a>

**RXDATA   /   0x24   /   R   /   Captured receive byte**

Reset  0x00   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | DATA |
| Reset | 00000000 |

Last byte captured by RXTAKE. Reset or RX flush clears the snapshot.

<a name="page27"></a>

### 4.3.7   FIFO status and occupancy

**Byte offsets  0x28 - 0x30**

<a name="reg-FLAGS"></a>

**FLAGS   /   0x28   /   RW   /   Polling status and transmit loss**

Reset  0x07   /   Access condition  always

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | BUSY | FIFO | FULLRX | TXLOST | RX | IDLE | EMPTY | ROOM |
| Reset | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 |

- `BUSY [7]`  A configuration write to LCR can be blocked. Poll before changing format.
- `FIFO [6]`  FIFO mode is enabled.
- `FULLRX [5]`  The receive path cannot accept another character.
- `TXLOST [4]`  A transmit write was lost. Write 1 to clear. A new loss takes priority.
- `RX [3]`  At least one received character is available.
- `IDLE [2]`  The transmit queue and serializer are idle.
- `EMPTY [1]`  The transmit queue is empty.
- `ROOM [0]`  The transmit queue can accept a character.

Read without acknowledgement. Write one to TXLOST to clear it. New loss wins. BUSY mirrors USR.

<a name="reg-TXCOUNT"></a>

**TXCOUNT   /   0x2C   /   R   /   Transmit count**

Reset  0x00   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | USED |
| Reset | 00000000 |

Queued TX bytes excluding the shifter. Reading snapshots the high count.

<a name="reg-RXCOUNT"></a>

**RXCOUNT   /   0x30   /   R   /   Receive count**

Reset  0x00   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | USED |
| Reset | 00000000 |

RX occupancy. Reading snapshots the high count.

<a name="page28"></a>

### 4.3.8   Baud, flow and software reset

**Byte offsets  0x34 - 0x40**

<a name="reg-FRAC"></a>

**FRAC   /   0x34   /   RW   /   Fractional divisor**

Reset  0x00   /   Access condition  write DLAB=1

| Bit | 7:0 |
| :---: | :---: |
| Field | PART |
| Reset | 00000000 |

Fraction in units of 1/256. Writing reloads the counter and clears residue.

<a name="reg-FLOW"></a>

**FLOW   /   0x38   /   RW   /   Automatic flow control**

Reset  0x00   /   Access condition  always

| Bit | 7:2 | 1 | 0 |
| :---: | :---: | :---: | :---: |
| Field | RSVD | ARTS | ACTS |
| Reset | 000000 | 0 | 0 |

- `RSVD [7:2]`  Reserved.
- `ARTS [1]`  1 controls RTS automatically using the receive threshold.
- `ACTS [0]`  1 requires active CTS to start transmission.

Automatic RTS and CTS control. Bypassed during loopback.

<a name="reg-TXMARK"></a>

**TXMARK   /   0x3C   /   RW   /   Transmit threshold**

Reset  0x00   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | LOW |
| Reset | 00000000 |

TX low watermark, up to depth minus one. A write commits both bytes.

<a name="reg-RESET"></a>

**RESET   /   0x40   /   W   /   Software reset key**

Reset state  n/a   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | KEY |
| Reset | -------- |

Write 0xA5 to abort activity and restore configuration.

<a name="page29"></a>

### 4.4.1   Identification and test index

**Byte offsets  0x44 - 0x90**

| Offset | Register | Function | I/O | Reset | Condition |
| --- | --- | --- | --- | --- | --- |
| 0x44 | [ID](#reg-ID) | Device identifier | R | 0x55 | always |
| 0x48 | [VERSION](#reg-VERSION) | Register interface version | R | 0x12 | always |
| 0x4C | [CAP](#reg-CAP) | Base capabilities | R | 0xFF | always |
| 0x50 | [DEPTH](#reg-DEPTH) | FIFO depth low byte | R | 0x80 | constant |
| 0x54 | [DEPTH_H](#reg-DEPTH_H) | FIFO depth upper bits | R | 0x00 | constant |
| 0x58 | TXCOUNT_H | Transmit count snapshot | R | 0x00 | disabled |
| 0x5C | RXCOUNT_H | Receive count snapshot | R | 0x00 | disabled |
| 0x60 | TXMARK_H | Transmit threshold upper bits | R | 0x00 | disabled |
| 0x64 | [CAP2](#reg-CAP2) | Additional capabilities | R | 0x9F | constant |
| 0x68 | [BUSCFG](#reg-BUSCFG) | Bus width and synchronizers | R | 0x24 | constant |
| 0x6C | [SFCR](#reg-SFCR) | FIFO control readback | R | 0x00 | SHADOW |
| 0x70 | [SFEN](#reg-SFEN) | FIFO enable | RW | 0x00 | SHADOW |
| 0x74 | [STRIG](#reg-STRIG) | Receive trigger | RW | 0x00 | SHADOW |
| 0x78 | [SBREAK](#reg-SBREAK) | Transmit break | RW | 0x00 | SHADOW |
| 0x7C | [USR](#reg-USR) | Busy status and acknowledgement | R | 0x00 | always |
| 0x80 | [SBANK](#reg-SBANK) | Divisor window selection | RW | 0x00 | SHADOW |
| 0x84 | [SLOOP](#reg-SLOOP) | Internal loopback | RW | 0x00 | SHADOW |
| 0x88 | [FTEST](#reg-FTEST) | FIFO test mode | RW | 0x00 | FIFO_TEST |
| 0x8C | [RXIN](#reg-RXIN) | Receive test injection | W | n/a | FIFO_TEST |
| 0x90 | [TXOUT](#reg-TXOUT) | Transmit test readback | R | 0x00 | FIFO_TEST |

<a name="page30"></a>

### 4.4.2   Device identity and capabilities

**Byte offsets  0x44 - 0x4C**

<a name="reg-ID"></a>

**ID   /   0x44   /   R   /   Device identifier**

Reset  0x55   /   Access condition  always

| Bit | 7:0 |
| :---: | :---: |
| Field | CODE |
| Reset | 01010101 |

Device identifier.

<a name="reg-VERSION"></a>

**VERSION   /   0x48   /   R   /   Register interface version**

Reset  0x12   /   Access condition  always

| Bit | 7:4 | 3:0 |
| :---: | :---: | :---: |
| Field | MAJOR | MINOR |
| Reset | 0001 | 0010 |

- `MAJOR [7:4]`  Major revision of the register interface.
- `MINOR [3:0]`  Minor revision of the register interface.

Hardware register interface identifier, distinct from the package version.

<a name="reg-CAP"></a>

**CAP   /   0x4C   /   R   /   Base capabilities**

Reset  0xFF   /   Access condition  always

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | PEEK | VOTE | DMA | SNAP | RESET | MARK | AUTO | FRAC |
| Reset | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |

- `PEEK [7]`  FLAGS.BUSY supports polling without acknowledgement.
- `VOTE [6]`  Three-sample receive voting.
- `DMA [5]`  DMA handshake signals.
- `SNAP [4]`  RXTAKE and RXDATA support atomic receive snapshots.
- `RESET [3]`  Software reset using RESET.
- `MARK [2]`  Programmable transmit watermark.
- `AUTO [1]`  Automatic modem flow control.
- `FRAC [0]`  Fractional baud rate divider.

Base feature flags. PEEK advertises FLAGS.BUSY.

<a name="page31"></a>

### 4.4.3   Capacity and upper bits

**Byte offsets  0x50 - 0x54**

<a name="reg-DEPTH"></a>

**DEPTH   /   0x50   /   R   /   FIFO depth low byte**

Reset  0x80   /   Access condition  constant

| Bit | 7:0 |
| :---: | :---: |
| Field | SIZE |
| Reset | 10000000 |

FIFO capacity per direction, low byte.

<a name="reg-DEPTH_H"></a>

**DEPTH_H   /   0x54   /   R   /   FIFO depth upper bits**

Reset  0x00   /   Access condition  constant

| Bit | 7:4 | 3:0 |
| :---: | :---: | :---: |
| Field | RSVD | SIZE |
| Reset | 0000 | 0000 |

FIFO capacity per direction, high nibble.

<a name="page32"></a>

### 4.4.4   Bus and peripheral capabilities

**Byte offsets  0x64 - 0x68**

<a name="reg-CAP2"></a>

**CAP2   /   0x64   /   R   /   Additional capabilities**

Reset  0x9F   /   Access condition  constant

| Bit | 7 | 6:5 | 4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | FIFO | DMA_RESET | DMA_LOW | GATE | SHADOW | TEST | MODEM |
| Reset | 1 | 00 | 1 | 1 | 1 | 1 | 1 |

- `FIFO [7]`  Transmit and receive FIFOs are present.
- `DMA_RESET [6:5]`  Reset policy for DMA requests. Code 0 is the default policy.
- `DMA_LOW [4]`  1 indicates active-low DMA requests.
- `GATE [3]`  The serial clock supports gating.
- `SHADOW [2]`  Independent access to selected control fields.
- `TEST [1]`  FIFO diagnostic mode is available.
- `MODEM [0]`  Modem control and status are implemented.

Additional features and DMA polarity.

<a name="reg-BUSCFG"></a>

**BUSCFG   /   0x68   /   R   /   Bus width and synchronizers**

Reset  0x24   /   Access condition  constant

| Bit | 7 | 6:4 | 3:0 |
| :---: | :---: | :---: | :---: |
| Field | RSVD | STAGES | BYTES |
| Reset | 0 | 010 | 0100 |

- `RSVD [7]`  Reserved.
- `STAGES [6:4]`  Number of synchronizer stages.
- `BYTES [3:0]`  Bus width in bytes. The register payload is one byte.

Synchronizer depth and APB width in bytes.

<a name="page33"></a>

### 4.4.5   FIFO and break controls

**Byte offsets  0x6C - 0x78**

<a name="reg-SFCR"></a>

**SFCR   /   0x6C   /   R   /   FIFO control readback**

Reset  0x00   /   Access condition  SHADOW

| Bit | 7:6 | 5:1 | 0 |
| :---: | :---: | :---: | :---: |
| Field | TRIG | RSVD | EN |
| Reset | 00 | 00000 | 0 |

- `TRIG [7:6]`  Active RX trigger code. Encoding matches FCR.TRIG.
- `RSVD [5:1]`  Reserved.
- `EN [0]`  Current FIFO enable state.

Read FIFO enable and RX trigger. Pulse bits read zero.

<a name="reg-SFEN"></a>

**SFEN   /   0x70   /   RW   /   FIFO enable**

Reset  0x00   /   Access condition  SHADOW

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | EN |
| Reset | 0000000 | 0 |

Change FIFO enable. A transition clears both queues.

<a name="reg-STRIG"></a>

**STRIG   /   0x74   /   RW   /   Receive trigger**

Reset  0x00   /   Access condition  SHADOW

| Bit | 7:2 | 1:0 |
| :---: | :---: | :---: |
| Field | RSVD | TRIG |
| Reset | 000000 | 00 |

Change only the RX trigger.

<a name="reg-SBREAK"></a>

**SBREAK   /   0x78   /   RW   /   Transmit break**

Reset  0x00   /   Access condition  SHADOW

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | BC |
| Reset | 0000000 | 0 |

Set break independently. During TX the change takes effect at frame end.

<a name="page34"></a>

### 4.4.6   Busy status and register banks

**Byte offsets  0x7C - 0x84**

<a name="reg-USR"></a>

**USR   /   0x7C   /   R   /   Busy status and acknowledgement**

Reset  0x00   /   Access condition  always

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | BUSY |
| Reset | 0000000 | 0 |

Reading acknowledges the busy-write interrupt. Poll FLAGS for status.

<a name="reg-SBANK"></a>

**SBANK   /   0x80   /   RW   /   Divisor window selection**

Reset  0x00   /   Access condition  SHADOW

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | DLAB |
| Reset | 0000000 | 0 |

Access DLAB independently. A blocked write raises the busy interrupt.

<a name="reg-SLOOP"></a>

**SLOOP   /   0x84   /   RW   /   Internal loopback**

Reset  0x00   /   Access condition  SHADOW

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | LOOP |
| Reset | 0000000 | 0 |

Change only the loopback bit.

<a name="page35"></a>

### 4.4.7   FIFO diagnostic access

**Byte offsets  0x88 - 0x90**

<a name="reg-FTEST"></a>

**FTEST   /   0x88   /   RW   /   FIFO test mode**

Reset  0x00   /   Access condition  FIFO_TEST

| Bit | 7:0 |
| :---: | :---: |
| Field | KEY |
| Reset | 00000000 |

With divider off, FIFO enabled and empty, write 0xC3 to enter test. Write zero to exit and flush.

<a name="reg-RXIN"></a>

**RXIN   /   0x8C   /   W   /   Receive test injection**

Reset state  n/a   /   Access condition  FIFO_TEST

| Bit | 7:0 |
| :---: | :---: |
| Field | DATA |
| Reset | -------- |

Inject a clean RX byte during FIFO test.

<a name="reg-TXOUT"></a>

**TXOUT   /   0x90   /   R   /   Transmit test readback**

Reset  0x00   /   Access condition  FIFO_TEST

| Bit | 7:0 |
| :---: | :---: |
| Field | DATA |
| Reset | 00000000 |

Consume a TX byte during FIFO test. An empty queue reads zero.

<a name="page36"></a>

### 4.5.1   Options and addressing index

**Byte offsets  0xA4 - 0xC0**

| Offset | Register | Function | I/O | Reset | Condition |
| --- | --- | --- | --- | --- | --- |
| 0xA4 | [HTX](#reg-HTX) | Pause transmission | RW | 0x00 | always |
| 0xA8 | [DMASA](#reg-DMASA) | Software DMA acknowledgement | W | 0x00 | always |
| 0xAC | [XCAP](#reg-XCAP) | Protocol capabilities | R | 0x00 | constant |
| 0xB0 | XMODE | Serial mode selection | R | 0x00 | disabled |
| 0xB4 | XSTAT | Mode and event status | R | 0x00 | disabled |
| 0xB8 | XADDR | Primary address | R | 0x00 | disabled |
| 0xBC | TX9 | Marked transmit byte | R | 0x00 | disabled |
| 0xC0 | RX9 | Receive address marks | R | 0x00 | disabled |

<a name="page37"></a>

### 4.5.2   Transmit control and protocol capabilities

**Byte offsets  0xA4 - 0xAC**

<a name="reg-HTX"></a>

**HTX   /   0xA4   /   RW   /   Pause transmission**

Reset  0x00   /   Access condition  always

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | HALT |
| Reset | 0000000 | 0 |

Pause loading the next character in FIFO mode.

<a name="reg-DMASA"></a>

**DMASA   /   0xA8   /   W   /   Software DMA acknowledgement**

Reset state  0x00   /   Access condition  always

| Bit | 7:1 | 0 |
| :---: | :---: | :---: |
| Field | RSVD | ACK |
| Reset | 0000000 | 0 |

Write one to acknowledge both DMA directions.

<a name="reg-XCAP"></a>

**XCAP   /   0xAC   /   R   /   Protocol capabilities**

Reset  0x00   /   Access condition  constant

| Bit | 7:4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| Field | RSVD | LIN | SIR | NINE | RS485 |
| Reset | 0000 | 0 | 0 | 0 | 0 |

- `RSVD [7:4]`  Reserved.
- `LIN [3]`  LIN monitoring is available.
- `SIR [2]`  Infrared pulses are available.
- `NINE [1]`  Nine-bit addressing is available.
- `RS485 [0]`  RS-485 direction control is available.

Compiled serial protocol bitmap.

<a name="page38"></a>

### 4.6.1   Protocol and capabilities index

**Byte offsets  0xC4 - 0xF8**

| Offset | Register | Function | I/O | Reset | Condition |
| --- | --- | --- | --- | --- | --- |
| 0xC4 | LINDL | Measured divisor low byte | R | 0x00 | disabled |
| 0xC8 | LINDH | Measured divisor high byte | R | 0x00 | disabled |
| 0xCC | LINFR | Measured fractional divisor | R | 0x00 | disabled |
| 0xD0 | RSLEAD | Driver lead interval | R | 0x00 | disabled |
| 0xD4 | RSTAIL | Driver hold interval | R | 0x00 | disabled |
| 0xD8 | LINCFG | Frame length and checksum | R | 0x00 | disabled |
| 0xDC | LINSTAT | LIN frame events | R | 0x00 | disabled |
| 0xE0 | LINPID | Protected identifier | R | 0x00 | disabled |
| 0xF8 | [PCAP](#reg-PCAP) | Interface capabilities | R | 0x28 | always |

<a name="page39"></a>

### 4.6.2   Interface and option discovery

**Byte offsets  0xF8**

<a name="reg-PCAP"></a>

**PCAP   /   0xF8   /   R   /   Interface capabilities**

Reset  0x28   /   Access condition  always

| Bit | 7:6 | 5:4 | 3 | 2 | 1 | 0 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Field | RSVD | PROTECT | WAIT | FILTER | IR | DIR |
| Reset | 00 | 10 | 1 | 0 | 0 | 0 |

- `RSVD [7:6]`  Reserved.
- `PROTECT [5:4]`  0 accepts all, 1 requires privileged data, 2 requires secure privileged data.
- `WAIT [3]`  Resource waits are enabled.
- `FILTER [2]`  Nine-bit address filtering is available.
- `IR [1]`  The infrared interface is present.
- `DIR [0]`  RS-485 direction pins are supported.

Compiled protection, wait and interface capabilities.

<a name="page40"></a>

### 4.7   Inactive register slots

**Fixed readback**

This profile retains the following addresses with no active fields. Each returns zero and ignores writes. Other, absent controls may reject a write. Check XCAP and PCAP before configuration.

| Register   /   offset   /   access   /   function | Reset |
| --- | --- |
| TXCOUNT_H   /   0x58   /   R   /   Transmit count snapshot | 0x00 |
| RXCOUNT_H   /   0x5C   /   R   /   Receive count snapshot | 0x00 |
| TXMARK_H   /   0x60   /   R   /   Transmit threshold upper bits | 0x00 |
| XMODE   /   0xB0   /   R   /   Serial mode selection | 0x00 |
| XSTAT   /   0xB4   /   R   /   Mode and event status | 0x00 |
| XADDR   /   0xB8   /   R   /   Primary address | 0x00 |
| TX9   /   0xBC   /   R   /   Marked transmit byte | 0x00 |
| RX9   /   0xC0   /   R   /   Receive address marks | 0x00 |
| LINDL   /   0xC4   /   R   /   Measured divisor low byte | 0x00 |
| LINDH   /   0xC8   /   R   /   Measured divisor high byte | 0x00 |
| LINFR   /   0xCC   /   R   /   Measured fractional divisor | 0x00 |
| RSLEAD   /   0xD0   /   R   /   Driver lead interval | 0x00 |
| RSTAIL   /   0xD4   /   R   /   Driver hold interval | 0x00 |
| LINCFG   /   0xD8   /   R   /   Frame length and checksum | 0x00 |
| LINSTAT   /   0xDC   /   R   /   LIN frame events | 0x00 |
| LINPID   /   0xE0   /   R   /   Protected identifier | 0x00 |
