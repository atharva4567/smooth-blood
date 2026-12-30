"""Builds light.exe: `python tools/build.py [--dev] [out.exe]`.

Blood 0.0.22 cannot give a program an icon, a manifest and what Explorer says about it, nor make one
without a console, so that is done to the finished file here.
"""
import ctypes
import re
import struct
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "blood" / "shell" / "res"
ICON, GROUP, VERSION, MANIFEST = 3, 14, 16, 24
ENGLISH = 0x409


def version():
    text = (ROOT / "blood" / "shell" / "package.blood").read_text(encoding="utf-8")
    return re.search(r'version: "([\d.]+)"', text).group(1)


def block(key, value=b"", kids=(), text=False):
    """A node of the version tree: three sizes, a name, a value, and the nodes in it."""
    def even(b):
        return b + b"\0" * (-len(b) % 4)
    size = len(value) // 2 if text else len(value)
    body = even(b"\0" * 6 + key.encode("utf-16le") + b"\0\0") + value
    for k in kids:
        body = even(body) + k
    return struct.pack("<HHH", len(body), size, int(text)) + body[6:]


def details(v):
    a, b, c = (int(n) for n in v.split("."))
    number = (a << 16 | b, c << 16)
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, *number, *number, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    words = {
        "FileDescription": "Light", "FileVersion": v, "LegalCopyright": "Smooth and Light contributors, GPL-3.0",
        "ProductName": "Light", "ProductVersion": v,
    }
    texts = [block(k, (t + "\0").encode("utf-16le"), text=True) for k, t in words.items()]
    names = block("StringFileInfo", kids=[block("040904b0", kids=texts, text=True)], text=True)
    lang = block("VarFileInfo", kids=[block("Translation", struct.pack("<HH", ENGLISH, 1200))], text=True)
    return block("VS_VERSION_INFO", fixed, [names, lang])


def resources():
    ico = (RES / "light.ico").read_bytes()
    count = struct.unpack_from("<3H", ico)[2]
    group = ico[:6]
    for i in range(count):
        entry = ico[6 + 16 * i:22 + 16 * i]
        size, at = struct.unpack_from("<II", entry, 8)
        yield ICON, i + 1, ico[at:at + size]
        group += entry[:12] + struct.pack("<H", i + 1)
    yield GROUP, 1, group
    yield MANIFEST, 1, (RES / "light.manifest").read_bytes()
    yield VERSION, 1, details(version())


def dress(exe):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.BeginUpdateResourceW.argtypes, k.BeginUpdateResourceW.restype = [wintypes.LPCWSTR, wintypes.BOOL], wintypes.HANDLE
    k.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_char_p, wintypes.DWORD]
    k.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    h = k.BeginUpdateResourceW(str(exe), True)
    ok = bool(h)
    for kind, name, data in resources():
        ok = ok and k.UpdateResourceW(h, kind, name, ENGLISH, data, len(data))
    if not (ok and k.EndUpdateResourceW(h, False)):
        raise ctypes.WinError(ctypes.get_last_error())


def without_console(exe):
    """Windows opens a console for programs of subsystem 3, and none for those of subsystem 2."""
    with open(exe, "r+b") as f:
        f.seek(0x3C)
        at = struct.unpack("<I", f.read(4))[0]
        f.seek(at)
        if f.read(4) != b"PE\0\0":
            raise ValueError("not a program")
        f.seek(at + 24 + 68)
        f.write(struct.pack("<H", 2))


def main():
    args = sys.argv[1:]
    dev = "--dev" in args
    rest = [a for a in args if a != "--dev"]
    out = Path(rest[0] if rest else ROOT / "target" / "light.exe").resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    mode = ["--dev"] if dev else ["--release", "--opt", "s"]
    done = subprocess.run(["blood", "build", "smooth.shell.main.main", *mode, "-o", str(out)], cwd=ROOT)
    if done.returncode:
        sys.exit(done.returncode)
    without_console(out)
    dress(out)
    print(f"{out} {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
