# 构建与验证

- 从仓库根目录按 [构建说明](../CONTRIBUTING.md) 运行 baseline.py 和 isp.py check。烧录操作另需配套的 wchisp 和 BOOT 设备。
- 首次接入使用 [只读 SDK 示例](../software/sdk/first_connection.py)。仅查询 USB 配置，不发送总线帧。
- [监测实测](check_monitor_live.py) 要求空闲设备、GUI 依赖和 [异步后端](../software/sdk/requirements-async.txt)。运行前断开其他程序。支持 v1.0.1、v1.0.2、v1.2.2 和 v1.2.3。
- [CAN 固件仿真](check_can_elf.py) 直接运行两版 ELF，见[测试说明](../docs/can-classic.md)。
- [v1.2 诊断](check_v12.py) 用于 v1.2 系列固件。

## Windows 发布包

先构建两版 verified 固件，再运行 `software/package.ps1` 和 `python scripts/package_windows.py`。脚本检查配套工具、镜像哈希和 EXE 自检，生成 `.local/releases/Xhub-vX.Y.Z-win64.zip`，不会覆盖同名文件。发布时一并上传 `.local/releases/firmware-vX.Y.Z/` 下的 versions.json 和两个 BIN。四个附件上传并核对 SHA-256 后再公开正式版，以便工具和固件分别检查更新。

## 历史台架

[阶段记录](stages/) 保留脚本、补丁与测试结论，例如 [S20 硬件周期](stages/s20/README.md)。阶段号对应当时的源码与固件，部分脚本使用旧路径、设备标识检查和 Windows 依赖。复算旧报告时，可在独立目录检出 [包含原始日志与采集数据的固定版本](https://github.com/xiaowang-rob/Xhub/tree/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages)。部分阶段只保留汇总结果。

硬件脚本可能配置总线、发送数据或中断通信。仅在隔离台架上使用，断开电机与其他执行器。先核对接线、对端和停止方式。设备标识放在本地 scripts/bench.local.ps1，不要提交。
