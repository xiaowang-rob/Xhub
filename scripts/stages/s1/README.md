# S1 · USB IN 堵塞复现

RC2 接收 4 个 256 B PING 时，PC 暂停读取 10 ms 后只收到 2 个回包，三轮一致。57 B × 10 只收到 9 个。协议开销 7 B，TX FIFO 512 B 加一次在途 64 B，符合现象。前一次偶发超时没有完整追踪，不能确定与这次同源。

dev1 只改 USBFS。将 FIFO 调至 2048 B，每次从 OUT 读取 64 B 前给潜在回包留足空间。不足时留在 TinyUSB，由主循环恢复读取。USB bcdDevice 为 0103，协议仍为 1。上位机 S0 未收录 0103 时显示未匹配。候选 SHA256 为 dc5fffd1982cafe3404eb36d577c2d52fa6d406812f79592abb190549a4250af。

独立构建，在仓库根目录执行以下 PowerShell 命令，使用已完成 S0 初始化的编译器。首次使用空目录。
~~~powershell
New-Item -ItemType Directory build/s1-dev1
Copy-Item Xhub build/s1-dev1 -Recurse
git apply --no-index --directory=build/s1-dev1 scripts/s1/s1-usb.patch
cmake -S build/s1-dev1/Xhub -B build/s1-dev1/out -G Ninja -DCMAKE_BUILD_TYPE=Release "-DTOOLCHAIN_DIR=$PWD/build/toolchains/gcc12/bin"
cmake --build build/s1-dev1/out -j 6
python scripts/s1/test_pressure.py Xhub build/s1-dev1/Xhub
~~~

关闭 GUI 连接，实板运行 python scripts/s1/pause.py。只发 PING 和 GET_STATS，RC2 预期失败，dev1 应全部通过。再跑 Xhub-tool/sdk/soak.py。候选镜像在 Xhub-tool/XHub-V1.0-S1-dev1.bin。scripts/isp.py 只允许 S0，不用于开发镜像。实板已烧录 dev1，Verify OK，复位后读得 0103。60 秒 197279 次 USB 回显、35830 次 DAP_Info 无错误。resume.py 的 32 帧突发在 10/50/100 ms 停读下均在 7 帧后暂停，恢复后逐字节一致。DAP 单次最大延迟 34.467 ms，尚需排查。


## S1-dev2 · USB 0104

复用上面的独立构建流程，在 s1-usb.patch 后、执行 cmake 前运行以下命令。

    git apply --no-index --directory=build/s1-dev1 scripts/s1/s1-crc.patch

CRC16 改为查表，Flash 增加 500 B，RAM 不变。实板已校验并复位。用 dev2_soak.py 在本台架跑 60 秒，默认 SDK、窗口 2、256 B 回显达到 233971 B/s。54838 帧无缺失、错序或内容错误。并行 DAP_Info 有 6 次超过 10 ms。此测试未接 CAN 或 RS485 对端。resume.py 兼容两版。
