"""The extension as the Chrome Web Store takes it (DECISIONS.md D198, D321).

    python extension/pack.py [folder]

Writes repetita-focus-<version>.zip in the folder (this one if none is given): the extension's own files,
without the notes beside them, and running on repetita.eu alone: the demo and this computer, where it is
tried unpacked, are left out of the published one.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "https://repetita.eu/"
NOTES = {"README.md", "STORE.md", Path(__file__).name}


def pack(folder: Path) -> Path:
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    for script in manifest["content_scripts"]:
        script["matches"] = [m for m in script["matches"] if m.startswith(HOST)]
    out = folder / f"repetita-focus-{manifest['version']}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        for path in sorted(p for p in HERE.rglob("*") if p.is_file()):
            name = path.relative_to(HERE).as_posix()
            if name == "manifest.json" or name in NOTES or name.startswith("store/") or path.suffix == ".zip":
                continue
            if "__pycache__" not in name:
                packed.write(path, name)
    return out


if __name__ == "__main__":
    print(pack(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE))
