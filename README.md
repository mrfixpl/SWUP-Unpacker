# SWUP-Unpacker
SWUP Unpacker extracts files from MIB SoftWare UpDate packages for local inspection. The first target is the MMX2 part of MHI2 firmware.

## Downloads

[Download SWUP Unpacker from GitHub Releases](https://github.com/mrfixpl/SWUP-Unpacker/releases/latest). Choose the Windows x64 installer, Linux x86-64 AppImage or the macOS disk image for your processor. Versions 0.3.0 and 0.3.1 are unsigned and use manual updates. The macOS apps have local ad hoc signatures only and are not notarized. Compare your download with the published SHA256SUMS file to check for corruption.

## Run the desktop app

On macOS 14 or newer, use the DMG that matches **Apple menu → About This Mac**. Choose `macos-x86_64.dmg` for Intel or `macos-arm64.dmg` for Apple Silicon. Drag SWUP Unpacker to Applications. Both packages include Tk and the LZO decoder.

For development use Python 3.11 or 3.13 with Tk 8.6. Check with `python3 -m tkinter` before creating a virtual environment. Python.org macOS installers include Tk. Homebrew users may need the matching `python-tk@3.11` formula. On macOS or Linux run

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python desktop.py
```

On Windows use PowerShell

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe desktop.py
```

Drop one local `.ifs` or `.img` file, or click the drop zone to browse. Select a parent folder or use **New Folder** in the macOS picker, then confirm the output path. The app creates a folder named after the image. Existing files are left untouched. If extraction fails, check the reported path for partial output before retrying.

Stage 2 LZOZ images require the native LZO2 library. Use `brew install lzo` on macOS or `sudo apt install liblzo2-2` on Debian/Ubuntu. Packaged builds include the decoder. Windows and Linux packaging still need native validation.

The **•••** menu includes **About...**, **Check for Updates...** and the automatic check preference. On launch the app checks GitHub at most once per 24 hours by default. It can open a newer release in your browser. Preview builds without a trusted update key open the GitHub release page. Builds with a bundled key can verify and hand off compatible packages. Extraction works offline and no firmware data is uploaded.

## Command line

The CLI uses Python's standard library plus native LZO2 for LZOZ. It also accepts ZIP archives, extracted update folders and MMX2 directories.

```sh
python swup.py /path/to/update --list
python swup.py update.zip --variant 70 --component app -o hmi
python swup.py mifs-stage2.img --keep-ifs -o unpacked
```

Readers support raw ImageFS, ADOD/zlib and LZOZ wrappers, QNX6 and factory F3S layouts observed in Audi A3 P5089. Quickboot binaries are copied intact. Use trusted inputs. Each image produces a `manifest.json` with file hashes and original modes. Symbolic links are recorded as metadata only. The output is for inspection.

## Development

Run `python -m unittest -v` in the desktop environment. Tests use synthetic images, Tcl and mocked dialogs. Run `python desktop.py --smoke-test` in a graphical session to also check TkDND, the window and LZO. See [AGENTS.md](AGENTS.md) for the implementation plan and format references. Keep firmware, extracted data and credentials out of Git.

## Build a desktop preview

The GitHub workflow runs only the test job on ordinary pushes, pull requests and manual runs. Pushing a version tag such as `v1.2.3` runs the tests inside each packaging job, then publishes after all four packages pass. Intel builds use `macos-15-intel` and Apple Silicon builds use `macos-26`.

The app, installer and desktop launchers use the PNG sizes in `AppIcons/Assets.xcassets/AppIcon.appiconset/`. Keep the 16, 32, 64, 128, 256, 512 and 1024 pixel files in the repository. The build assembles Windows ICO and macOS ICNS containers from these files.

Native builds require Python 3.13, a C compiler and the platform tools listed in [the workflow](.github/workflows/tests.yml).

```sh
python -m pip install --only-binary=:all: -r requirements-build.txt
python bundle.py
python package_app.py
```

The build downloads the pinned LZO 2.10 source archive and compiles the safe LZO1Z decoder. The packaged smoke test opens a temporary Tk window and extracts a synthetic compressed image using the bundled library. Each macOS job builds for its native processor. Packaging verifies the architecture of each Mach-O file and the local ad hoc signature. The preview targets macOS 14 or newer. It is not notarized. Windows uses Inno Setup and Linux uses appimagetool. If the upstream continuous AppImage tool changes, review its checksum before updating the workflow.

## Release preparation

1. Set the version in `releases.py`. Supply the trusted 32-byte raw Ed25519 public key as `update-key.pub` before building. Keep the private key outside this repository. Tagged builds require a matching `vMAJOR.MINOR.PATCH`. Versions v0.3.0 and v0.3.1 are exceptions that ship without a public key.
2. For signed updates after v0.3.1, configure the protected GitHub environment `release` with the matching Ed25519 PEM private key as `SWUP_SIGNING_KEY`. Restrict access to trusted release tags. The publish job passes this secret to `sign_manifest.py` via standard input. The private key must never be committed.
3. Build and verify each target locally before pushing a new version tag. Complete platform signing, macOS notarization and license review for public distribution. For v0.3.1 the workflow publishes four packages and unsigned SHA256SUMS. For later versions the workflow signs the checksum manifest only. It attaches all four packages, `SHA256SUMS` and `SHA256SUMS.sig` to a draft before publishing.
4. Test an upgrade from a previous build containing the same public key. The updater verifies the signed manifest and exact package hash before opening a macOS disk image, launching a Windows installer or staging a Linux AppImage replacement. The Linux helper retains the prior binary as `.previous`. If replacement fails, check the installed version on the next launch and restore the backup as needed.

The first key-enabled build requires manual installation. A preview without a key cannot authenticate an update downloaded from the repository.
