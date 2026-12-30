"""Independent, board-specific ISP images from the latest public XHub release."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import tempfile

from gui.services import updates
from xhub_version import BOARDS, V, check_named_image, image_board


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int
    sha: str

    def read(self):
        with updates.fetch(self.url) as response:
            data = response.read(self.size + 1)
        if len(data) != self.size or hashlib.sha256(data).hexdigest() != self.sha:
            raise ValueError("文件长度或 SHA-256 不符，已停止")
        return data


@dataclass(frozen=True)
class Firmware:
    hardware: str
    version: str
    revision: str
    asset: Asset


def asset(meta, name):
    matches = [a for a in meta["assets"] if a["name"] == name]
    if len(matches) != 1:
        raise ValueError("正式版缺少唯一的 " + name)
    item = matches[0]
    url = f"{updates.RELEASES}/download/{meta['tag_name']}/{name}"
    size = item.get("size")
    digest = item.get("digest") or ""
    if (item.get("browser_download_url") != url or item.get("state") != "uploaded"
            or type(size) is not int or not 0 < size <= 262144
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest)):
        raise ValueError("固件来源、长度或摘要异常")
    return Asset(name, url, size, digest[7:])


def check():
    with updates.fetch(updates.LATEST) as response:
        meta = json.loads(response.read(1024 * 1024))
    if meta.get("draft", True) or meta.get("prerelease", True):
        raise ValueError("只接受正式发布版本")
    updates.version(meta["tag_name"])
    info = json.loads(asset(meta, "versions.json").read())
    if info["tool"] != meta["tag_name"] or info["mcu"] != V["mcu"] or info["protocol"] != V["protocol"]:
        raise ValueError("发布清单或协议不兼容，请先更新上位机")
    result = {}
    for local, board in ((V, info), (V["v12"], info["v12"])):
        hw = local["hardware"]
        fw = board["firmware"]
        rev = board["usb_bcdDevice"]
        if (board["hardware"] != hw or not fw.startswith(hw + ".") or
                updates.version(fw) < updates.version(local["firmware"]) or
                board["image"] != f"Xhub-Firmware-{fw}.bin" or not re.fullmatch("[0-9a-f]{4}", rev)):
            raise ValueError("固件板号、版本或文件名异常，请检查发布清单")
        binary = asset(meta, board["image"])
        check_named_image(Path(binary.name), binary.sha)
        if binary.sha != board["bin_sha256"] or image_board(binary.sha) not in (None, hw):
            raise ValueError("固件与发布清单不符")
        if any(b["usb_bcdDevice"] == rev and b["firmware"] != fw for b in BOARDS):
            raise ValueError("固件 USB 版本冲突")
        result[hw] = Firmware(hw, fw, rev, binary)
    if len({f.revision for f in result.values()}) != 2 or len({f.asset.sha for f in result.values()}) != 2:
        raise ValueError("两版固件标识冲突")
    return result


def running(revision, protocol, catalog):
    if protocol != V["protocol"]:
        return None
    for b in BOARDS:
        if b["usb_bcdDevice"] == revision:
            return b["hardware"], b["firmware"]
    for fw in catalog.values():
        if fw.revision == revision:
            return fw.hardware, fw.version
    return None


def cache(fw, root):
    data = fw.asset.read()
    folder = root / fw.hardware / fw.asset.sha
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / fw.asset.name
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / "image.bin"
        staged.write_bytes(data)
        if updates.digest(staged) != fw.asset.sha:
            raise ValueError("缓存校验失败")
        staged.replace(path)
    return path
