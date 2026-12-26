# Smooth

A shell for Windows 11, written in [Blood](https://blood-lang.org/): a floating bar of glass islands, and one pill that grows into
whatever you need. It takes the place of the taskbar, the Start menu, Alt+Tab and the quick settings.

It is early, and Blood is itself experimental on Windows. Start with `--try`, which runs next to the normal taskbar and hides nothing.

## Building

You need Windows 11 on x64, Blood 0.0.22, LLVM (Clang 16 or newer and `lld-link`), the Visual Studio C++ build tools with a Windows SDK,
and Python 3. In the *x64 Native Tools Command Prompt*:

```
python tools\build.py          makes target\smooth.exe
blood test                     runs the tests
```

## Running

```
smooth.exe --try               beside the Windows taskbar, no keys taken
smooth.exe                     the real thing
smooth.exe --install           copies it to your programs, with a shortcut
smooth.exe --quit              ends it
smooth.exe --restore           brings the Windows taskbar back, if it is ever missing
smooth.exe --uninstall         removes it
```

## Licence

[GNU GPL, version 3](LICENSE). `blood/motion`, `blood/shapes` and `blood/compose` can also be used under MIT or Apache 2.0.
Based on [Smooth](https://github.com/fursonek/smooth) by fursonek, rewritten in Blood in December 2026.
Weather data by [Open-Meteo](https://open-meteo.com), CC BY 4.0.
