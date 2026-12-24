"""Makes dist/DayloomSetup.exe. Run build_exe.py first."""

import os
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent
COMPILER = Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 7/ISCC.exe"


def build(*options: str) -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    subprocess.run(
        [COMPILER, "/Qp", f"/DAppVersion={version}", *options, ROOT / "installer.iss"], check=True
    )


if __name__ == "__main__":
    if not COMPILER.exists():
        raise SystemExit("Install Inno Setup first: winget install JRSoftware.InnoSetup.7 --scope user")
    build()
