#!/usr/bin/env python3
"""Gera pacotes executáveis para macOS, Windows e Linux em modo zipado."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DIST = PROJECT_ROOT / "dist"


def run(cmd: list[str]) -> None:
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=PROJECT_ROOT)


def clean() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True, exist_ok=True)


def build_for_current_platform() -> None:
    os_name = platform.system().lower()
    if os_name == "darwin":
        target = "macos"
    elif os_name == "windows":
        target = "windows"
    elif os_name == "linux":
        target = "linux"
    else:
        target = "unknown"

    output_dir = DIST / f"laudon-import-{target}"
    output_zip = DIST / f"laudon-import-{target}.zip"

    run([
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        f"laudon-import-{target}",
        "src/laudon_import/__main__.py",
    ])

    exe = PROJECT_ROOT / "dist" / f"laudon-import-{target}"
    if os_name == "windows":
        exe = exe.with_suffix(".exe")

    if not exe.exists():
        raise FileNotFoundError(f"Executável não encontrado: {exe}")

    shutil.move(str(exe), str(output_dir))
    shutil.make_archive(str(output_zip.with_suffix("")), "zip", DIST, f"laudon-import-{target}")
    print(f"Artefato criado: {output_zip}")


def main() -> None:
    clean()
    build_for_current_platform()


if __name__ == "__main__":
    main()
