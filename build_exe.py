"""Makes dist/Dayloom.exe. Build the page first (npm run build in frontend)."""

from pathlib import Path

import PyInstaller.__main__

from dayloom.api import WEB_FOLDER
from dayloom.icon import save_icon

ROOT = Path(__file__).parent
BUILD = ROOT / "build"

if not (WEB_FOLDER / "index.html").exists():
    raise SystemExit('Run "npm run build" in frontend first.')

BUILD.mkdir(exist_ok=True)
save_icon(BUILD / "dayloom.ico")
PyInstaller.__main__.run([
    str(ROOT / "src/dayloom/__main__.py"),
    "--name=Dayloom",
    "--onefile",  # one file to download; it unpacks itself each time it starts
    "--windowed",  # no console window
    f"--icon={BUILD / 'dayloom.ico'}",
    f"--add-data={WEB_FOLDER}:dayloom/web",
    "--collect-data=onnx_asr",  # small files it needs to prepare sound for the speech model
    "--copy-metadata=onnx-asr",  # it looks up its own version when it starts
    "--copy-metadata=dayloom",  # to compare with the newest version
    "--collect-data=earshot",  # the wake word model
    "--collect-binaries=sherpa_onnx",
    f"--specpath={BUILD}",
    f"--workpath={BUILD}",
    f"--distpath={ROOT / 'dist'}",
    "--noconfirm",
    "--log-level=WARN",
])  # fmt: skip
