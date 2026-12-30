"""Build the exact Windows Release asset consumed by Xhub-tool. No device access."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "software"), str(ROOT / "software/sdk")]
from gui.services.updates import digest, version
from xhub_isp import DIGEST


def build():
    manifest = ROOT / "versions.json"
    config = json.loads(manifest.read_text(encoding="utf-8"))
    tag = config["tool"]
    version(tag)
    dist = ROOT / "software/build/dist"
    exe = dist / f"Xhub-tool-{tag}.exe"
    isp = dist / "wchisp.exe"
    if digest(isp) != DIGEST or exe.stat().st_mtime < manifest.stat().st_mtime:
        raise RuntimeError("Rebuild the Windows bundle with software/package.ps1 first")
    subprocess.run([str(exe), "--self-test"], check=True, timeout=60)
    files = {exe.name: exe, isp.name: isp, manifest.name: manifest}
    guide = [
        f"XHub  ·  {tag}  ·  Windows x64",
        "https://github.com/xiaowang-rob/Xhub",
        "",
        f"完整解压后运行 {exe.name}，保留同目录的 wchisp.exe。",
        "首次使用先保持外供口空载，使用 USB 数据线正常上电，点击「连接设备」。",
        "CAN 默认 500 kbit/s，RS485 默认 115200 8N1。请在隔离测试总线上验证收发。",
        "CAN 帧型在发送栏选择。扩展帧 ID 最大 1FFFFFFF，远程帧只填请求 DLC（0～8）。",
        "旧版固件只能发送标准数据帧。「检查工具更新」升级上位机，「固件」页可检查和下载固件。均不会自动烧录。",
        "",
        "升级固件时请按 PCB 丝印选择，严禁混刷。BOOT 无法识别板号。",
    ]
    for board, folder in [(config, "build/verified"), (config["v12"], "build/v1.2/verified")]:
        image = ROOT / folder / board["image"]
        if digest(image) != board["bin_sha256"]:
            raise RuntimeError(f"Unexpected firmware digest for {image.name}")
        name = "firmware/" + image.name
        files[name] = image
        guide.append(f"硬件 {board['hardware']}    {name}")
    guide += [
        "退出 SDK、断开上位机连接，保持外供口空载。按住 BOOT 重新上电后松开。",
        "进入「固件」，刷新并选择 BOOT 设备，选择对应镜像，核对板号后烧录并复位。",
        "操作期间保持供电。重新连接确认版本。详见 GitHub 使用说明与测试范围。",
    ]
    quick = ("\r\n".join(guide) + "\r\n").encode("utf-8")
    hashes = [f"{digest(p)}  {name}" for name, p in files.items()]
    hashes.append(f"{hashlib.sha256(quick).hexdigest()}  快速上手.txt")
    out = ROOT / ".local/releases" / f"Xhub-{tag}-win64.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        for name, path in files.items():
            z.write(path, name)
        z.writestr("快速上手.txt", quick)
        z.writestr("SHA256.txt", "\n".join(hashes) + "\n")
    # Standalone release assets let the updater fetch just the selected BIN.
    assets = out.parent / f"firmware-{tag}"
    assets.mkdir(exist_ok=True)
    for name, path in files.items():
        if name == "versions.json" or name.startswith("firmware/"):
            (assets / path.name).write_bytes(path.read_bytes())
    print(out, digest(out))


if __name__ == "__main__":
    build()
