# Local desktop builds — ATMOSPHERE X

## Non-negotiable build policy

- Build locally on the target operating system. PyInstaller is not a cross-compiler.
- No GitHub Actions, hosted CI, cloud build service, telemetry, upload or remote build cache.
- Build scripts never install packages or download data/tools.
- Do not run `pip install` unless you have independently checked the exact package source, version, dependency tree and licenses.
- Do not distribute an artifact until the bundled runtime components and their license notices have been audited.

## Build-tool license review

The pinned build tool is PyInstaller 6.22.3. Its official documentation describes a GPL-2.0 license with an exception permitting use to bundle and distribute applications under their own license, subject to the licenses of bundled dependencies; a small subset of PyInstaller files is Apache-2.0. See the official license page:

https://www.pyinstaller.org/en/stable/license.html

PyInstaller's documentation also states that it is not a cross-compiler: build each platform's artifact on that platform:

https://pyinstaller.org/en/stable/

The Python runtime is under the Python Software Foundation License Version 2, but Python distributions can include other separately licensed components. Tkinter depends on Tcl/Tk; inspect the exact Tcl/Tk version and license notices present in the Python distribution used for each build. Official Python license information:

https://docs.python.org/3/license.html

## Prepare the build environment

Use a Python 3 installation with Tkinter available. Verify it locally:

```bash
python3 -c "import tkinter; print(tkinter.TkVersion)"
```

On Windows use:

```powershell
python -c "import tkinter; print(tkinter.TkVersion)"
```

Install PyInstaller 6.22.3 only after reviewing its license and dependency licenses. The repository deliberately does not install it for you. The pinned version is recorded in `requirements-build.txt`.

Verify:

```bash
python3 -m PyInstaller --version
```

It must print `6.22.3`. If you choose a different reviewed version, update the pin and all three build scripts deliberately.

## Build on each operating system

### Windows

Open PowerShell in the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1
```

Output: `dist/ATMOSPHERE-X.exe` (portable executable; not an installer).

### macOS

Run on the target Mac:

```bash
sh packaging/build_macos.sh
```

Output: `dist/ATMOSPHERE-X.app` (unsigned app bundle; not signed or notarized).

### Linux

Run on the target Linux distribution:

```bash
sh packaging/build_linux.sh
```

Output: `dist/ATMOSPHERE-X/` (portable directory; not a DEB/RPM/AppImage installer).

Linux binaries are not universally portable across distributions. Build and test on each intended target baseline.

## Before redistributing builds

1. Preserve the Python, Tcl/Tk, PyInstaller and other bundled component notices required by their exact licenses.
2. Record the Python distribution/version, OS version, architecture, PyInstaller version and build date.
3. Scan the build output and verify it contains no unexpected data files, secrets or network-enabled components.
4. Test on a clean machine or VM with network access disabled.
5. Confirm that importing a sample dataset, calculating statistics and exporting a report work offline.
6. Do not claim that the output is signed, notarized or a conventional installer. These scripts currently create portable app artifacts only.

No installer signing identity, notarization credentials, package-manager metadata or external runtime dependencies are configured in this repository.
