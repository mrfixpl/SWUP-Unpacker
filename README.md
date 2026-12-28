# SWUP-Unpacker
SWUP Unpacker extracts files from MIB SoftWare UpDate packages for local inspection. The first target is the MMX2 part of MHI2 firmware.

## Downloads

[Download SWUP Unpacker from GitHub Releases](https://github.com/mrfixpl/SWUP-Unpacker/releases/latest). Choose the Windows x64 installer, Linux x86-64 AppImage or the macOS disk image for your processor. Version 0.3.0 is unsigned and uses manual updates. The macOS apps have local ad hoc signatures only and are not notarized. Compare your download with the published SHA256SUMS file to check for corruption.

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

Drop one local `.ifs` or `.img` file, or click the drop zone to browse. Choose a parent folder and confirm the new output path. The app creates a folder named after the image. Existing files are left untouched. If extraction fails, check the reported path for partial output before retrying.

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

Run the **Build and release SWUP Unpacker** workflow manually to request Windows x64, Linux x86-64 and separate macOS Intel and Apple Silicon artifacts. Manual runs and pushes to main test and package the app. Only the release job has write access. For the v0.3.0 tag it publishes a single release after validating all four artifacts and their checksums. Native builds require Python 3.13, a C compiler and the platform tools listed in [the workflow](.github/workflows/tests.yml).

```sh
python -m pip install --only-binary=:all: -r requirements-build.txt
python bundle.py
python package_app.py
```

The build downloads the pinned LZO 2.10 source archive and compiles the safe LZO1Z decoder. The packaged smoke test opens a temporary Tk window and extracts a synthetic compressed image using the bundled library. Each macOS job builds for its native processor. Packaging verifies the architecture of each Mach-O file and the local ad hoc signature. The preview targets macOS 14 or newer. It is not notarized. Windows uses Inno Setup and Linux uses appimagetool. If the upstream continuous AppImage tool changes, review its checksum before updating the workflow.

## Release preparation

1. Set the version in `releases.py`. Supply the trusted 32-byte raw Ed25519 public key as `update-key.pub` before building. Keep the private key outside this repository. Tagged builds require a matching `vMAJOR.MINOR.PATCH`. Only v0.3.0 can build without a public key.
2. Build all four targets. Complete license review, platform signing, macOS notarization and native installation tests before distribution. The unsigned v0.3.0 workflow is deliberately limited to that tag. Configure signing before enabling automatic publication for subsequent tags.
3. Put the four final assets in `dist/`. In a protected environment, pipe the matching Ed25519 private key in unencrypted PEM format to `python sign_manifest.py` via standard input. Publish `SHA256SUMS` and `SHA256SUMS.sig` alongside the exact packages. Never modify packages after signing the manifest.
4. Test an upgrade from a previous build containing the same public key. The updater verifies the signed manifest and exact package hash before opening a macOS disk image, launching a Windows installer or staging a Linux AppImage replacement. The Linux helper retains the prior binary as `.previous`. If replacement fails, check the installed version on the next launch and restore the backup as needed.

The first key-enabled build requires manual installation. A preview without a key cannot authenticate an update downloaded from the repository.
