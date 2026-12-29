# 参与 XHub 开发

先阅读 [上手指南](README.md)。复现问题时请说明板号、固件、工具版本、系统和预期结果。优先提供最短复现步骤及脱敏样本。请勿公开密钥、账号信息或完整业务流量。

## 构建与测试

从仓库根目录执行。固件构建使用 CMake、Ninja 和 WCH RISC-V GCC 12.2.0。将 `WCH_GCC_BIN` 指向编译器所在的 bin 目录。两版板子分别构建并核对 [版本清单](versions.json) 中的哈希。以下命令不会烧录。

```bash
python scripts/baseline.py --hw 1.0
python scripts/isp.py check --hw 1.0
python scripts/baseline.py --hw 1.2
python scripts/isp.py check --hw 1.2
```

完整回归中的两项 ISP 检查会读取上述两版构建产物。请先完成两版构建，再运行 unittest。只想验证上位机时可跳过固件构建和 unittest，安装 Python 依赖后直接运行 --self-test。Windows 开发建议使用 Python 3.12 虚拟环境。激活后执行以下命令。Linux 用户见 [安装与自检](software/linux.md)。

```powershell
python -m pip install -r software/requirements-build.txt
python -m unittest discover -s tests -p "test_*.py"
python software/gui/app.py --self-test
```

修改固件时保留历史镜像哈希和 USB 版本映射。硬件用 vX.Y，固件和工具用 vX.Y.Z。工具额外兼容的系列在版本清单中声明。提交前检查 `git diff --cached`，说明测试平台、实测结果和未覆盖项。硬件测试需要单独确认板号、接线和对端，详见 [台架说明](scripts/README.md)。

## 文件放在哪里

| 位置 | 内容 |
| --- | --- |
| Git 主分支 | 源码、构建脚本、测试与最小夹具、接口文档、必要图片、脱敏后的测试结论、版本映射及许可 |
| GitHub Releases | 按版本发布的可执行文件、配套烧录程序、分板号固件、快速上手说明和校验清单。源码压缩包不含这些构建产物。 |
| 本地 `.local/` 或仓库外 | 编译缓存、工具链、虚拟环境、原始抓包、完整台架日志、个人配置、未整理的设计草稿 |
| 不提交 | 密钥、令牌、真实设备标识、客户数据、无分发许可的资料。需要示例时提供虚构值或经过审查的最小样本。 |

Git 忽略规则不能清除历史提交。若误传凭据，请先撤销或轮换，再联系维护者处理历史。报告敏感问题时不要把原始秘密贴进公开 Issue。

## 第三方组件

项目 [MIT 许可](LICENSE) 覆盖自有代码。固件依赖见 [CherryUSB](firmware/third_party/CherryUSB/LICENSE)、[CherryDAP](firmware/third_party/CherryDAP/LICENSE)、[CherryRB](firmware/third_party/CherryRB/LICENSE) 与 [TinyUSB](firmware/third_party/tinyusb/LICENSE)。保留上游源码和许可，板级适配放在 firmware/BSP。

上位机依赖见 [依赖清单](software/requirements-build.txt)，包括 PySide6、[PySide6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)、pyqtgraph 和 libusb。烧录工具为 [ch32-rs/wchisp](https://github.com/ch32-rs/wchisp)。重新分发前请逐项核对相应版本的许可、声明与源码提供要求。
