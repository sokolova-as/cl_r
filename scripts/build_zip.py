"""Build the QGIS installation package from the repository root."""

import configparser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "clip_reproject"
BUILD_DIR = ROOT / "dist"
REQUIRED = (
    "__init__.py",
    "clip_reproject.py",
    "clip_reproject_dialog.py",
    "clip_reproject_dialog_base.ui",
    "processor.py",
    "error_handling.py",
    "metadata.txt",
    "icon.png",
    "LICENSE",
)
OPTIONAL = ("resources.py", "resources.qrc", "README.md", "README.html", "README.txt")


def read_version():
    """Read the installer version from metadata.txt."""
    config = configparser.ConfigParser()
    config.read(PLUGIN_DIR / "metadata.txt", encoding="utf-8-sig")
    return config["general"]["version"]


def build():
    """Include required runtime files and verify the resulting archive."""
    missing = [name for name in REQUIRED if not (PLUGIN_DIR / name).is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    BUILD_DIR.mkdir(exist_ok=True)
    archive = BUILD_DIR / f"clip_reproject-{read_version()}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for name in (*REQUIRED, *OPTIONAL):
            path = PLUGIN_DIR / name
            if path.is_file():
                output.write(path, f"clip_reproject/{name}")
        for path in sorted((PLUGIN_DIR / "i18n").glob("*.qm")):
            output.write(path, f"clip_reproject/i18n/{path.name}")
    with zipfile.ZipFile(archive) as result:
        if result.testzip() is not None:
            raise RuntimeError("ZIP verification failed")
    print(f"Built: {archive}")
    return archive


if __name__ == "__main__":
    build()
