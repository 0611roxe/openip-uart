# OpenIP UART 2.0 验证范围

[English](RELEASE_NOTES.md) · [生成与配置](README.zh-CN.md) · [收发接口](CORE.md)

独立软核包含 APB4 UART、生成器、驱动、测试源文件和双语手册。归档提供 26 组已生成实例，各自带寄存器表、仿真和综合清单、校验和、IP-XACT 元数据和集成模板。

## 校验发布包

从 [GitHub Release v2.0](https://github.com/0611roxe/openip-uart/releases/tag/v2.0) 的 Assets 区域下载 `openip-uart-2.0.zip` 和 `SHA256SUMS.zip`，放入同一个空目录。GitHub 自动生成的源码归档不含已生成的套件。请先安装 [README](README.zh-CN.md) 列出的依赖。

先解压校验清单，验证发布包后再解压发布包。进入解压目录后，使用包内清单核对每个文件。

```sh
unzip -q SHA256SUMS.zip
sha256sum --strict -c SHA256SUMS
unzip -q openip-uart-2.0.zip
cd openip-uart-2.0
sha256sum --strict --quiet -c SHA256SUMS
make -C out/basic check
```

在干净的 Git 检出目录依次执行 `make verify` 和 `make package`，即可本地构建发布包。清单记录源码提交、工具标识和套件摘要。本地构建直接生成 `out/SHA256SUMS`。

本轮工具包括 Python 3.12.2、ReportLab 4.4.4、GCC 11.4、Icarus Verilog 13.0、Verilator 5.033 g87d856339、Yosys 0.60 5bafeb77d，并启用离线 IP-XACT 模式校验。更换工具可能改变生成结果及摘要。

## 覆盖与限制

- 收发器单测覆盖 20,992 帧，包括 40 种格式的全部字节值和九位通信。预设回归覆盖软件、APB、串行收发、队列及跨时钟结构，共 4,734 个复位用例、2,630 个故障注入用例、239,616 个唤醒点及 44 个非法配置。
- 各预设使用同一个引脚测试平台运行 RTL 和 Yosys 通用网表，核对总线数据和等待周期，覆盖线缆回环、奇偶校验错误、假起始位、Break、复位及已启用的 March C-。SRAM 使用随包行为模型，网表为零延迟仿真。额外的引脚用例验证单字节发送和写入同拍、九位地址停止位错误及连续 LIN 报头。
- 各预设在 ±2% 内的 3,200 个普通接收点和 3,840 个唤醒点全部匹配。扩大到 ±10% 后，每组 13,440 个普通接收点中有 6,139 个不匹配，其中 504 组六字符序列有错且未报错。
- 10 组标准唤醒预设各有 154/9,216 个不匹配，其中 12 组未报错，均发生在 +32,500 至 +40,000 ppm 的起始位唤醒场景。16 组快速唤醒预设在相同采样点全部匹配。首帧不可丢失时应提前唤醒。
- 回归会复现上述压力边界。采样结果不能作为电气容差保证。用于芯片前还需在目标工艺下验证定制配置、时钟比例、跨域和复位约束、宏及门控模型、提取后时序、版图规则和功耗。
