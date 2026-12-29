# Smooth

A shell for Windows 11: a floating bar of glass islands, and one pill that grows into whatever you need. It takes the place of the
taskbar, the Start menu, Alt+Tab and the quick settings. Written in [Blood](https://blood-lang.org/).

## Install

1. **[Download smooth.exe](https://github.com/atharva4567/smooth-blood/releases/latest/download/smooth.exe)**
2. Double-click it. That's it: the bar is there, and the Windows taskbar is hidden for as long as it runs.

To keep it, open a terminal in the folder with the file and run `.\smooth.exe --install`. That copies it to your programs, with a shortcut.

You need Windows 11, 64-bit.

- **Windows warns about an unknown publisher?** The file is not signed. If you would rather not run it, [build it yourself](#build-it-yourself).
- **It says VCRUNTIME140.dll is missing?** Install the [Visual C++ runtime](https://aka.ms/vs/17/release/vc_redist.x64.exe) from Microsoft.

## Use

| Command | What it does |
|---|---|
| `.\smooth.exe --try` | Just a look: beside the Windows taskbar, no keys taken |
| `.\smooth.exe --quit` | Ends it, and the taskbar comes back |
| `.\smooth.exe --restore` | Brings the taskbar back, if it is ever missing |
| `.\smooth.exe --uninstall` | Removes it |

It is early, so expect rough edges. For a much smaller one, see [Smooth in assembly](https://github.com/atharva4567/smooth-asm).

## Build it yourself

You need Blood 0.0.22, LLVM (Clang 16 or newer and `lld-link`), the Visual Studio C++ build tools with a Windows SDK, and Python 3.
In the *x64 Native Tools Command Prompt*:

```
python tools\build.py          makes target\smooth.exe
blood test                     runs the tests
```

## Licence

[GNU GPL, version 3](LICENSE). `blood/motion`, `blood/shapes` and `blood/compose` can also be used under MIT or Apache 2.0.
Based on [Smooth](https://github.com/fursonek/smooth) by fursonek, rewritten in Blood in December 2026.
Weather data by [Open-Meteo](https://open-meteo.com), CC BY 4.0.
