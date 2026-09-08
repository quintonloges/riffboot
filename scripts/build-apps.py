#!/usr/bin/env python3
"""Standalone SDK validation; release applications are built by AOSP/Soong."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
ANDROID = "{http://schemas.android.com/apk/res/android}"


def run(*args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def tool(name, directory=None):
    path = Path(directory) / name if directory else shutil.which(name)
    if not path or not Path(path).is_file():
        raise RuntimeError(f"Missing {name}; see docs/BUILD.md (local app checks).")
    return Path(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check local SDK/JDK availability")
    parser.add_argument("--unsigned", action="store_true", help="skip development signing")
    args = parser.parse_args()
    java_home = os.environ.get("JAVA_HOME")
    if not java_home and (ROOT / ".tools/jdk/bin/javac").exists():
        java_home = str(ROOT / ".tools/jdk")
    java_bin = Path(java_home) / "bin" if java_home else None
    if java_bin:
        os.environ["JAVA_HOME"] = str(java_bin.parent)
        os.environ["PATH"] = str(java_bin) + os.pathsep + os.environ["PATH"]
    javac = tool("javac", java_bin)
    jar = tool("jar", java_bin)
    android_jar = Path(os.environ.get("ANDROID_JAR", ROOT / ".tools/sdk/android-17/android.jar"))
    build_tools = Path(os.environ.get("ANDROID_BUILD_TOOLS", ROOT / ".tools/sdk/android-37.0"))
    if not android_jar.is_file():
        raise RuntimeError("Set ANDROID_JAR to the AOSP/SDK android.jar; see docs/BUILD.md.")
    aapt2, d8, zipalign, apksigner = [tool(n, build_tools) for n in ("aapt2", "d8", "zipalign", "apksigner")]
    run(javac, "-version")
    run(aapt2, "version")
    if args.check:
        print(f"Ready: {android_jar}")
        return
    out = ROOT / "out/apps"
    out.mkdir(parents=True, exist_ok=True)
    keystore = ROOT / ".tools/development.jks"
    if not args.unsigned and not keystore.exists():
        keystore.parent.mkdir(parents=True, exist_ok=True)
        run(tool("keytool", java_bin), "-genkeypair", "-keystore", keystore,
            "-storepass", "android", "-keypass", "android", "-alias", "riffboot-development",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "3650",
            "-dname", "CN=RiffBoot local development", "-noprompt")
        keystore.chmod(0o600)
    for app in [ROOT / "apps/launcher", ROOT / "apps/song-manager", ROOT / "apps/controller-check"]:
        blueprint = (app / "Android.bp").read_text()
        module = re.search(r'name:\s*"([A-Za-z0-9_]+)"', blueprint).group(1)
        minimum = re.search(r'min_sdk_version:\s*"(\d+)"', blueprint).group(1)
        manifest = ET.parse(app / "AndroidManifest.xml").getroot()
        if not manifest.get("package"):
            raise RuntimeError(f"{app.name} manifest has no package")
        with tempfile.TemporaryDirectory(prefix="riffboot-app-", dir=out) as scratch:
            tmp = Path(scratch)
            resources = tmp / "resources.zip"
            generated, classes, dex = [tmp / name for name in ("generated", "classes", "dex")]
            for directory in (generated, classes, dex):
                directory.mkdir()
            run(aapt2, "compile", "--dir", app / "res", "-o", resources)
            unsigned = tmp / "unsigned.apk"
            link_args = [aapt2, "link", "-o", unsigned, "--manifest", app / "AndroidManifest.xml",
                         "-I", android_jar, "--java", generated,
                         "--min-sdk-version", minimum, "--target-sdk-version", "37",
                         "--version-code", "1", "--version-name", "0.1.0-dev", resources]
            if (app / "assets").is_dir():
                link_args.extend(["-A", app / "assets"])
            run(*link_args)
            sources = sorted((app / "src").rglob("*.java")) + sorted(generated.rglob("*.java"))
            run(javac, "--release", "11", "-Xlint:all,-serial", "-classpath", android_jar,
                "-d", classes, *sources)
            class_jar = tmp / "classes.jar"
            run(jar, "--create", "--file", class_jar, "-C", classes, ".")
            run(d8, "--lib", android_jar, "--min-api", minimum, "--output", dex, class_jar)
            with zipfile.ZipFile(unsigned, "a", compression=zipfile.ZIP_DEFLATED) as apk:
                for file in sorted(dex.glob("*.dex")):
                    apk.write(file, file.name)
            aligned = tmp / "aligned.apk"
            run(zipalign, "-p", "-f", "4", unsigned, aligned)
            artifact = out / f"{module}-{'unsigned' if args.unsigned else 'dev'}.apk"
            if args.unsigned:
                shutil.copyfile(aligned, artifact)
            else:
                run(apksigner, "sign", "--ks", keystore, "--ks-key-alias", "riffboot-development",
                    "--ks-pass", "pass:android", "--key-pass", "pass:android", "--out", artifact, aligned)
                run(apksigner, "verify", "--verbose", artifact)
            run(zipalign, "-c", "4", artifact)
            checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()
            artifact.with_suffix(".apk.sha256").write_text(f"{checksum}  {artifact.name}\n")
            print(f"Built {artifact.relative_to(ROOT)} ({checksum})", flush=True)
    print("Development APKs compiled with Android 17 APIs; platform privileges and Pi behavior still require the OS image.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as error:
        print(f"App build failed: {error}", file=sys.stderr)
        sys.exit(1)
