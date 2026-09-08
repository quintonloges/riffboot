#!/usr/bin/env python3
"""Re-run Raspberry Vanilla's FAT boot recipe with an explicitly reused ramdisk.

Called by build.sh after workspace verification. This does not compile Linux or
Android, construct a disk image, or update attached media.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS = {"aosp_rpi5", "riffboot_rpi5", "riffboot_rpi5_sd", "riffboot_rpi5_diagnostics"}


def digest(path):
    with path.open("rb") as stream:
        result = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def payloads(directory):
    return {str(p.relative_to(directory)): digest(p)
            for p in directory.rglob("*") if p.is_file()}


def run_recipe(workspace, staging, ramdisk, product):
    """Fresh staging avoids the upstream directory target's stale-file problem."""
    output = staging / "product-out"
    output.mkdir()
    shutil.copyfile(ramdisk, output / "ramdisk.img")
    board = ("device/brcm/rpi5/BoardConfig.mk" if product == "aosp_rpi5" else
             "vendor/riffboot/product/riffboot_rpi5/BoardConfig.mk")
    makefile = staging / "boot.mk"
    makefile.write_text(
        f"include {board}\n"
        "include device/brcm/rpi5/mkbootimg.mk\n"
        ".PHONY: riffboot-boot\n"
        "riffboot-boot: $(INSTALLED_BOOTIMAGE_TARGET)\n")
    subprocess.run([
        "make", "--no-print-directory", "-f", str(makefile),
        f"PRODUCT_OUT={output}", f"INSTALLED_RAMDISK_TARGET={output}/ramdisk.img",
        f"INSTALLED_BOOTIMAGE_TARGET={output}/boot.img", "riffboot-boot",
    ], cwd=workspace, check=True)
    subprocess.run(["fsck.fat", "-n", str(output / "boot.img")], check=True)
    extracted = staging / "extracted"
    extracted.mkdir()
    subprocess.run(["mcopy", "-s", "-i", str(output / "boot.img"), "::*", str(extracted)],
                   check=True)
    expected = payloads(output / "rpiboot")
    if not expected or payloads(extracted) != expected:
        raise ValueError("FAT boot payloads differ from upstream recipe inputs")
    if digest(extracted / "ramdisk.img") != digest(ramdisk):
        raise ValueError("reused ramdisk changed during boot assembly")
    return output, len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--ramdisk", required=True, type=Path)
    parser.add_argument("--ramdisk-sha256", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--product", required=True, choices=sorted(PRODUCTS))
    parser.add_argument("--source-manifest", required=True, type=Path)
    parser.add_argument("--workspace-dirty", required=True, choices=["true", "false"])
    args = parser.parse_args()
    workspace, ramdisk = args.workspace.resolve(), args.ramdisk.resolve(strict=True)
    # GNU make and the pinned upstream recipe do not quote paths.
    if any(c.isspace() or c in "#$" for c in str(workspace)):
        raise ValueError("upstream boot recipe requires a workspace path without whitespace, # or $")
    destination = args.output_dir.absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"refusing existing output directory: {destination}")
    if not ramdisk.is_file() or ramdisk.stat().st_size == 0:
        raise ValueError("--ramdisk must be a nonempty existing built ramdisk")
    if digest(ramdisk) != args.ramdisk_sha256:
        raise ValueError("reused ramdisk does not match --ramdisk-sha256")
    manifest = args.source_manifest.resolve(strict=True)
    checker = ROOT / "scripts/check-controller-support.py"
    subprocess.run([str(checker), "--workspace", str(workspace)], check=True)
    # /tmp keeps make's paths simple even when the final artifact path has spaces.
    with tempfile.TemporaryDirectory(prefix="riffboot-boot-", dir="/tmp") as temporary:
        output, count = run_recipe(workspace, Path(temporary), ramdisk, args.product)
        check_args = [str(checker), "--workspace", str(workspace), "--boot-image",
                      str(output / "boot.img"), "--json"]
        if args.product != "aosp_rpi5":
            check_args.append("--require-cma")
        verification = json.loads(subprocess.check_output(check_args, text=True))
        verification["boot_verification"]["fat_partition"] = str(destination / "boot.img")
        revision = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                           text=True).strip()
        dirty = bool(subprocess.check_output(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=normal"], text=True))
        marker = (workspace / "vendor/riffboot/.riffboot-managed").read_text()
        source_digest = next((line.split("=", 1)[1] for line in marker.splitlines()
                              if line.startswith("source_digest=")), None)
        if source_digest is None:
            raise ValueError("managed source marker is missing its source digest")
        board = (workspace / "device/brcm/rpi5/BoardConfig.mk" if args.product == "aosp_rpi5"
                 else workspace / "vendor/riffboot/product/riffboot_rpi5/BoardConfig.mk")
        evidence = {
            "artifact_type": "FAT boot partition; not a whole-disk image",
            "operation": "upstream boot recipe with reused ramdisk; kernel not recompiled",
            "product_board": args.product,
            "ramdisk_input": str(ramdisk), "ramdisk_sha256": digest(ramdisk),
            "riffboot_revision": revision, "riffboot_dirty": dirty,
            "upstream_workspace_dirty": args.workspace_dirty == "true",
            "source_input_sha256": source_digest,
            "source_manifest_sha256": digest(manifest),
            "boot_recipe_sha256": digest(workspace / "device/brcm/rpi5/mkbootimg.mk"),
            "boot_board_sha256": digest(board),
            "kernel_contract_sha256": digest(ROOT / "manifest/kernel.json"),
            "boot_builder_sha256": digest(Path(__file__)),
            "verified_boot_payload_count": count,
            "controller_verification": verification,
            "hardware_validation": False,
        }
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".riffboot-publish-", dir=destination.parent) as publish:
            staged = Path(publish) / "artifacts"
            staged.mkdir()
            shutil.copyfile(output / "boot.img", staged / "boot.img")
            shutil.copyfile(output / "rpiboot/Image", staged / "Image")
            shutil.copyfile(manifest, staged / "source-manifest.xml")
            (staged / "boot-info.json").write_text(json.dumps(evidence, indent=2) + "\n")
            names = ["boot.img", "Image", "source-manifest.xml", "boot-info.json"]
            (staged / "SHA256SUMS").write_text("".join(
                f"{digest(staged / name)}  {name}\n" for name in names))
            if destination.exists() or destination.is_symlink():
                raise ValueError(f"output directory appeared during build: {destination}")
            staged.rename(destination)
    print(f"Verified boot partition: {destination / 'boot.img'}")
    print("Reused ramdisk and pinned kernel; no kernel compilation or hardware test is implied.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Boot rebuild failed: {error}", file=sys.stderr)
        sys.exit(1)
