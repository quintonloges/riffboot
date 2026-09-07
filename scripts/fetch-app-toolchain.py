#!/usr/bin/env python3
"""Fetch the pinned Linux x86_64 app-check toolchain into ignored .tools/."""
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / ".tools"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(record, name, decoded=False):
    path = DEST / "downloads" / name
    if path.is_file() and sha256(path) == record["sha256"]:
        return path
    print(f"Fetching {name} from {record['url']}", flush=True)
    with tempfile.TemporaryDirectory(prefix="download-", dir=DEST) as work:
        partial = Path(work) / "payload"
        subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                        "-fsSL", "--retry", "2", "--connect-timeout", "20", "--max-time", "300",
                        record["url"], "-o", str(partial)], check=True)
        if decoded:
            partial.write_bytes(base64.b64decode(partial.read_bytes(), validate=True))
        if sha256(partial) != record["sha256"]:
            raise RuntimeError(f"Checksum mismatch for {name}; no tool was installed")
        path.parent.mkdir(parents=True, exist_ok=True)
        os.replace(partial, path)
    return path


def unpack_tar(archive, destination):
    # Validate link targets relative to the member's directory. Ubuntu 22.04's
    # backported data filter treats symlink targets as archive-root-relative.
    root = destination.resolve()
    with tarfile.open(archive) as stream:
        for member in stream:
            path = (root / member.name).resolve()
            if not path.is_relative_to(root):
                raise RuntimeError("Archive member escapes its tool directory")
            if member.issym() or member.islnk():
                parent = path.parent if member.issym() else root
                if not (parent / member.linkname).resolve().is_relative_to(root):
                    raise RuntimeError("Archive link escapes its tool directory")
            if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
                raise RuntimeError("Unexpected special file in tool archive")
            if member.isfile() and path.is_file():
                # JDK archives contain read-only files; make a repeated verified
                # installation writable before tar restores archive permissions.
                path.chmod(path.stat().st_mode | 0o200)
        stream.extractall(root, filter="tar")


def main():
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "AMD64"):
        raise RuntimeError("Pinned downloads target Linux x86_64; supply your own SDK/JDK elsewhere")
    pins = json.loads((ROOT / "scripts/app-toolchain.json").read_text())
    DEST.mkdir(exist_ok=True)
    jdk = download(pins["jdk"], "jdk.tar.gz")
    build_tools = download(pins["build_tools"], "build-tools-37.zip")
    android_jar = download(pins["android_jar"], "android-17.jar", decoded=True)
    shellcheck = download(pins["shellcheck"], "shellcheck.tar.xz")
    unpack_tar(jdk, DEST / "jdk-extract")
    link = DEST / "jdk"
    target = Path("jdk-extract") / pins["jdk"]["directory"]
    if link.is_symlink():
        if os.readlink(link) != str(target):
            raise RuntimeError("Existing .tools/jdk link points elsewhere; review before changing it")
    elif link.exists():
        raise RuntimeError("Existing .tools/jdk is not a managed symlink")
    else:
        link.symlink_to(target, target_is_directory=True)
    sdk = DEST / "sdk"
    sdk.mkdir(exist_ok=True)
    with zipfile.ZipFile(build_tools) as stream:
        for entry in stream.infolist():
            if not (sdk / entry.filename).resolve().is_relative_to(sdk.resolve()):
                raise RuntimeError("Tool ZIP path escapes SDK directory")
        stream.extractall(sdk)
        for entry in stream.infolist():
            mode = (entry.external_attr >> 16) & 0o777
            if mode:
                (sdk / entry.filename).chmod(mode)
    (sdk / "android-17").mkdir(exist_ok=True)
    shutil.copyfile(android_jar, sdk / "android-17/android.jar")
    unpack_tar(shellcheck, DEST)
    print("Pinned tools ready. Run ./scripts/test.sh and ./scripts/build-apps.sh.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Tool setup failed: {error}", file=sys.stderr)
        sys.exit(1)
