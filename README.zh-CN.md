# OpenIP UART 2.0

[English](README.md) · [发布说明](RELEASE_NOTES.zh-CN.md) · [配置预设](config/profiles.json) · [C 语言示例](examples/send.c)

OpenIP UART 是独立的双时钟串口 IP，使用 32 位 APB4 从接口。每个配置都能生成配套 RTL、寄存器定义、C11 驱动、仿真文件和 IP-XACT 描述。默认 `basic` 配置提供收发各 128 字符的寄存器 FIFO、小数分频、中断、调制解调器接口、硬件流控、DMA 握手和休眠控制。扩展协议默认关闭。

## 选择实例手册

| 实例 | 主要配置 | 简体中文 | English |
| --- | --- | --- | --- |
| `basic` | 基础串口，双向各 128 项 | [PDF](docs/basic/Databook.zh-CN.pdf) · [MD](docs/basic/Databook.zh-CN.md) · [HTML](docs/basic/Databook.zh-CN.html) | [PDF](docs/basic/Databook.pdf) · [MD](docs/basic/Databook.md) · [HTML](docs/basic/Databook.html) |
| `full` | 开启全部可选协议与功能，寄存器 FIFO | [PDF](docs/full/Databook.zh-CN.pdf) · [MD](docs/full/Databook.zh-CN.md) · [HTML](docs/full/Databook.zh-CN.html) | [PDF](docs/full/Databook.pdf) · [MD](docs/full/Databook.md) · [HTML](docs/full/Databook.html) |
| `full_march2048` | 双向各 2048 项，SRAM 接口及 MBIST | [PDF](docs/full_march2048/Databook.zh-CN.pdf) · [MD](docs/full_march2048/Databook.zh-CN.md) · [HTML](docs/full_march2048/Databook.zh-CN.html) | [PDF](docs/full_march2048/Databook.pdf) · [MD](docs/full_march2048/Databook.md) · [HTML](docs/full_march2048/Databook.html) |

软件包版本为 `2.0`，硬件接口标识为 `VERSION = 0x12`。端口、串行模式、寄存器偏移、复位值及读写副作用均以实例手册为准。其他配置可直接生成自己的手册。[离线目录](docs/index.html) 也可由 GitHub Pages 托管。

## 首次运行

使用路径中没有空格的 Linux 工作目录。准备 Python 3.11 或更高版本、GNU Make、coreutils、Tcl、C11 和 C++17 编译器、Icarus Verilog 与 VVP、Verilator 和 Yosys。将工具放入 `PATH`，也可分别指定 `IVERILOG`、`VVP`、`VERILATOR` 和 `YOSYS`。参见[验收环境](RELEASE_NOTES.zh-CN.md)及[工作流](.github/workflows/uart.yml)。

```sh
make check
make example
```

`make check` 会重新生成 `out/basic/`，运行仿真、通用综合、静态检查、驱动测试和接口核对。`make example` 使用 [C 发送程序](examples/send.c) 和[仿真主机](examples/loopback.cpp)，在顶层引脚把 TX 接回 RX。成功时输出 `LOOPBACK_PASS 115200 8N1 RX=0x55`。

## 配置和接入

```sh
make list
make generate PROFILE=full
make check PROFILE=full_march2048
python3 configure.py field --config examples/field.json
make -C out/field check
```

[自定义配置示例](examples/field.json) 启用九位寻址、自动地址前缀和快速唤醒。未填写的键继承 `basic`。开关使用 JSON 布尔值。每次重新生成都会替换同名实例目录，包含其中已有的手册和构建结果。请把自定义配置保存在输出目录之外。

| 配置项 | 取值与依赖 |
| --- | --- |
| `rs485`、`nine`、`sir`、`lin` | 分别生成 RS-485 方向控制、九位寻址、红外脉冲和 LIN 监听逻辑。运行时由软件选择允许的模式组合。 |
| `independent_rts`、`dma_modes`、`auto_address`、`fast_wake` | 分别控制独立 RTS 门限、DMA 策略、自动地址前缀和唤醒采样通路。`auto_address` 要求启用 `nine`。 |
| `depth`、`mbist` | 深度 128 使用寄存器。1024 和 2048 采用同步 SRAM 接口，可选破坏性 March C- 自测。 |
| `protection`、`timeout` | APB 访问策略取 0、1 或 2。资源等待上限为 0 至 65535 个串行时钟周期，零表示关闭等待。默认分别为 2 和 8。 |

1. 在生成的实例目录使用 `uart_platform` 顶层。综合用 `files.f`，仿真用 `sim.f`。仓库中的 RTL 包含生成模板，编译时只选一套生成后的文件清单。
2. 按实例手册连接两路时钟、复位及闲置握手信号。默认保护策略要求 `PPROT=1`。寄存器位于字对齐地址的低字节。写入时使用 `PSTRB=1`，读取时设为零。
3. 使用配套的 `sw/include` 编译 `sw/src` 中的三个文件。实现带错误反馈的总线访问和锁回调，启动时检查能力位，并协调软件和 DMA 的访问。
4. 检查 `profile.json`、`spec/registers.json` 和 `out/ipxact/`。可将 `IPXACT_XSD` 指向本地 1685-2014 模式入口，通过 `xmllint` 离线校验。
5. 根据目标系统适配 `platform.sdc` 和 `constraints/uart.upf`。集成方提供门控时钟实现、选用的 SRAM 和外部收发电路。模板仅说明接口假设，使用 IP 无需绑定工艺或实现流程。

## 生成手册与验证

只有生成完整手册或执行完整发布回归时才需要文档环境。Ubuntu 下先安装 `python3-venv`、`fontconfig` 和 `fonts-droid-fallback`。

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
make docs PROFILE=full
python3 configure.py field --config examples/field.json --docs
```

在 `out/<实例名>/out/databook/` 中查看双语手册。[时序测试平台](tools/manual_trace.sv) 对所选 RTL 进行仿真，顶层引脚采样保存在 `timing.json`。复制 Markdown 或 HTML 时请保留配套的 SVG 图片。若 fontconfig 找不到字体，可将 `UART_CJK_FONT` 指向 `DroidSansFallbackFull.ttf`。运行 `make check`、`make example` 和 `make smoke` 无需安装文档环境。

| 命令 | 覆盖范围 |
| --- | --- |
| `make lint` | 检查选定实例、配置一致性和 C 驱动。 |
| `make engines` | 根据[收发接口约定](CORE.md)检查串行位流、接收采样、停止位、取消和 Break 恢复。 |
| `make smoke` | 生成三种代表性实例，核对复位、总线和驱动行为。 |
| `make verify` | 重新生成全部 26 种预设及双语手册，逐项比对 RTL 和通用网表的引脚测试结果，运行完整回归，生成 `build/matrix.json`。并发数 `UART_JOBS` 默认为 2。 |
| `make site` | 更新 `docs/` 中的双语目录和三套参考手册。 |
| `make package` | 在干净的 Git 工作区完整运行 `make verify` 后紧接着执行，核对验收清单并在 `out/` 生成 ZIP 和 SHA-256 文件。 |

**关注唤醒首帧。** 默认接收起始位唤醒路径在 9216 个压力测试点中有 154 个不匹配，集中在较大的正向速率偏差。首帧不可丢失时请提前唤醒。集成前请阅读[工作边界和验收范围](RELEASE_NOTES.zh-CN.md)。

## 许可与贡献

OpenIP 设计、配置工具、测试、驱动及手册采用 [Apache License 2.0](LICENSE)。再分发时请保留[来源声明](NOTICE)，含 PDF 的分发包还需保留[字体许可](docs/FONT-LICENSE.txt)。提交变更前请阅读[贡献指南](CONTRIBUTING.md)。
