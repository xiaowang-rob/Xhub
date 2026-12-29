"""Portable Windows releases. Only accept the project's exact, digest-pinned ZIP."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import urllib.request as http
from urllib.parse import urlsplit
import zipfile

REPO = "xiaowang-rob/Xhub"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases"
LIMIT = 180 * 1024 * 1024


def version(text):
    if not isinstance(text, str) or not re.fullmatch(r"v\d{1,5}\.\d{1,5}\.\d{1,5}", text, re.ASCII):
        raise ValueError("无效的发布版本号")
    return tuple(map(int, text[1:].split(".")))


@dataclass(frozen=True)
class Release:
    tag: str
    size: int
    sha: str

    @property
    def name(self):
        return f"Xhub-{self.tag}-win64"

    @property
    def url(self):
        return f"{RELEASES}/download/{self.tag}/{self.name}.zip"


def select_release(meta, current):
    if meta.get("draft", True) or meta.get("prerelease", True):
        raise ValueError("只接受正式发布版本")
    tag = meta["tag_name"]
    if version(tag) <= version(current):
        return None
    matches = [a for a in meta["assets"] if a["name"] == f"Xhub-{tag}-win64.zip"]
    if len(matches) != 1:
        raise ValueError("未找到唯一的 Windows x64 发布包")
    asset = matches[0]
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("GitHub 没有提供有效的 SHA-256")
    release = Release(tag, asset["size"], digest[7:])
    if (type(release.size) is not int or not 0 < release.size <= LIMIT
            or asset.get("state") != "uploaded" or asset.get("browser_download_url") != release.url):
        raise ValueError("发布包来源或大小异常")
    return release


class GitHubRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc not in {
            "github.com", "api.github.com", "release-assets.githubusercontent.com",
            "objects.githubusercontent.com",
        }:
            raise ValueError("拒绝非 GitHub 发布地址")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    req = http.Request(url, headers={"User-Agent": "Xhub-tool", "Accept": "*/*"})
    return http.build_opener(GitHubRedirect()).open(req, timeout=20)


def check(current):
    with fetch(LATEST) as response:
        return select_release(json.loads(response.read(1024 * 1024)), current)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unpack(archive, folder, tag):
    # Read specific files only. No archive path is ever used as a destination.
    with zipfile.ZipFile(archive) as z:
        entries = {}
        size = 0
        for entry in z.infolist():
            name = entry.filename.replace("\\", "/")
            size += entry.file_size
            if name in entries or size > LIMIT or any(x in ("", ".", "..") for x in name.split("/")):
                raise ValueError("压缩包结构或大小异常")
            entries[name] = entry
        manifest = entries["versions.json"]
        if manifest.file_size > 256 * 1024:
            raise ValueError("版本清单过大")
        info = json.loads(z.read(manifest))
        if info["tool"] != tag:
            raise ValueError("发布包与版本清单不一致")
        app = f"Xhub-tool-{tag}.exe"
        required = [app, "versions.json", "wchisp.exe", "SHA256.txt", "快速上手.txt"]
        images = {}
        for board, hw in ((info, "v1.0"), (info["v12"], "v1.2")):
            fw = board["firmware"]
            version(fw)
            if board["hardware"] != hw or not fw.startswith(hw + ".") or board["image"] != f"Xhub-Firmware-{fw}.bin":
                raise ValueError("固件与板号不匹配")
            images["firmware/" + board["image"]] = board["bin_sha256"]
        for name in [*required, *images]:
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entries[name]) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            if not path.stat().st_size or (name in images and digest(path) != images[name]):
                raise ValueError("文件为空或固件校验失败")
        return app


def install(release, root, progress, cancelled, validate=None):
    version(release.tag)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        archive = Path(tmp) / "download.zip"
        sha = hashlib.sha256()
        size = 0
        with fetch(release.url) as response, archive.open("xb") as f:
            while chunk := response.read(256 * 1024):
                if cancelled.is_set():
                    raise InterruptedError("已取消下载")
                size += len(chunk)
                if size > release.size:
                    raise ValueError("下载超过声明长度")
                sha.update(chunk)
                f.write(chunk)
                progress(size * 100 // release.size)
        if size != release.size or sha.hexdigest() != release.sha:
            raise ValueError("下载不完整或 SHA-256 校验失败")
        stage = Path(tmp) / "ready"
        app = unpack(archive, stage, release.tag)
        if validate and not cancelled.is_set():
            validate(stage / app)
        if cancelled.is_set():
            raise InterruptedError("已取消升级")
        target = root / release.name
        if target.exists():
            # Never launch unverified bytes from an existing installation.
            target = root / (release.name + "-" + Path(tmp).name)
        stage.rename(target)
        return target / app
