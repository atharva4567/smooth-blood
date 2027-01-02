"""Describes a finished light.exe for the copies that are out there: `python tools/release.py notes.md [light.exe]`.

Writes light.json next to it; both files go into the release, with the notes as its text. Light reads this
file to find new versions, because GitHub answers its API only 60 times an hour for a whole network. It has the
same form as an answer of that API, so Light understands either.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from build import ROOT, version

REPO = "atharva4567/light"


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    exe = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "target" / "light.exe").resolve()
    v = version()
    said = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    if said != f"Light {v}":
        sys.exit(f"{exe} says {said!r}, but this is {v}")
    data = exe.read_bytes()
    about = {
        "tag_name": f"v{v}",
        "html_url": f"https://github.com/{REPO}/releases/tag/v{v}",
        "body": Path(sys.argv[1]).read_text(encoding="utf-8"),
        "assets": [{
            "name": "light.exe",
            "size": len(data),
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
            "browser_download_url": f"https://github.com/{REPO}/releases/download/v{v}/light.exe",
        }],
    }
    out = exe.with_name("light.json")
    out.write_text(json.dumps(about, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(out)


if __name__ == "__main__":
    main()
