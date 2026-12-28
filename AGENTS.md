# SWUP Unpacker

SWUP Unpacker extracts files from MIB SoftWare UpDate packages for local inspection. The first target is the MMX2 part of MHI2 firmware.

**Current status** — [The Python CLI](swup.py) works with the formats listed below. The desktop app, updater and GitHub release workflow are planned. This README defines what to build next.

## Desktop app specification

Build a small Python desktop app with Tkinter, ttk and tkinterdnd2. Keep the existing CLI working and share its extraction code with the GUI. A packaged download should run without the user installing Python, Tk, LZO or the QNX SDK.

1. Open a small window with a single drop zone labelled **Drop an .ifs or .img file here**. Clicking it opens a file picker. Support keyboard activation too.
2. Accept one local file at a time. Inspect its contents before extracting. Explain unsupported formats and multiple-file drops in plain language.
3. Prompt for a destination folder. Show the proposed output path, such as `Downloads/mifs-stage2.img/`. If it exists, offer a new name or another location. Cancelling leaves the disk unchanged.
4. Extract on a worker thread. Keep the window responsive, show progress and prevent overlapping runs. Use an indeterminate indicator when the total is unknown.
5. On success, show the file count and **Open folder**. On failure, identify the problem and any partial output. Let the user try again without restarting.

Keep extraction local and usable offline. Never modify the source image, execute its contents or send firmware, paths or filenames to GitHub. Preserve the CLI's path checks, per-image manifests and handling of symbolic links. Keep ZIP and directory support in the CLI for the first desktop release.

## About and updates

Configure the future repository once as `OWNER/REPO`. Derive the browser URL, release API endpoint and release links from that value. Until configured, disable these actions in development builds. A release build must have a real repository and version.

| Menu action | Expected behavior |
| --- | --- |
| **About...** | Open `https://github.com/OWNER/REPO` directly in the default browser. |
| **Check for Updates...** | Check the latest stable GitHub release immediately and report the result. |

Display the installed version in the window. Use one version source for the app, packaged metadata and release tag.

### Check the latest release

- Check in the background on launch at most once per 24 hours. Let users disable automatic checks. Manual checks always remain available.
- Request `GET https://api.github.com/repos/OWNER/REPO/releases/latest` using the [GitHub Releases API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release). Use a short timeout and no embedded credentials.
- Parse stable tags of the form `vMAJOR.MINOR.PATCH`. Compare numeric versions so `v1.10.0` is newer than `v1.9.0`. Ignore drafts, prereleases, malformed tags and downgrades.
- If a newer version exists, show the installed and available versions, a link to release notes, **Download and Update** and **Later**. Never install silently.
- Keep automatic failures unobtrusive. For manual checks, distinguish “Up to date” from unavailable releases, network errors and rate limits.

### Download and install

1. Select the exact release asset for the running OS and architecture from the table below. If unavailable, offer **View release** and leave the installation alone.
2. Download over HTTPS to a temporary location. Show progress and allow cancellation. Verify the package against a signed SHA-256 manifest using a public key bundled with the app. Reject missing or invalid signatures and mismatched hashes.
3. Wait for extraction to finish before closing the app. On Windows, hand off to the verified installer. On macOS, open the verified disk image and guide the user through replacing the app in Applications. On Linux, replace a writable AppImage using a separate helper after exit, retaining the previous copy for rollback.
4. If the installation is read-only or managed externally, offer to save the verified download and show manual instructions. If installation fails, preserve the working version and explain recovery. Confirm the new version on the next launch.

These updates apply only to SWUP Unpacker. Firmware flashing, patching and repacking are outside the project scope.

## Automated builds and releases

Use [GitHub Actions](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) with separate native jobs and [PyInstaller](https://pyinstaller.org/en/stable/). Run tests on pull requests. For a stable tag such as `v1.2.3`, check that it matches the app version, build the packages and attach them to one draft GitHub Release. Publish only after every required job and verification step passes.

| Target | Proposed release asset | Packaging |
| --- | --- | --- |
| Windows x86-64 | `SWUP-Unpacker-v1.2.3-windows-x64.exe` | Installer containing the bundled app |
| Linux x86-64 | `SWUP-Unpacker-v1.2.3-linux-x86_64.AppImage` | Portable AppImage |
| macOS Intel | `SWUP-Unpacker-v1.2.3-macos-x86_64.dmg` | Intel app in a disk image |
| macOS Apple Silicon | `SWUP-Unpacker-v1.2.3-macos-arm64.dmg` | ARM64 app in a disk image |

Bundle the matching native LZO library explicitly and resolve it from the installed app. Review redistribution licenses and include required notices. Build separate macOS packages. Verify every native binary, including TkDND, matches the target processor. Test on Intel and Apple Silicon.

Keep signing keys in protected release secrets. Sign and notarize the macOS app and sign the Windows installer for public distribution. Generate and sign the checksum manifest **after** final packaging. Publish it alongside the four assets. Keep the updater and build workflow in sync on asset names.

## Implementation order and acceptance tests

- [ ] Separate the reader and output logic from CLI argument parsing. Preserve existing CLI behavior and add progress callbacks.
- [ ] Build the drop zone and destination flow. Test cancellation, invalid files, existing destinations, paths with spaces, permission errors and truncated images.
- [ ] Compare GUI and CLI manifests for the same fixtures, including file hashes and symbolic link targets.
- [ ] Build each package and smoke-test extraction on a clean machine without a system LZO installation. Include an LZOZ fixture.
- [ ] Test **About...** against the configured repository. Mock release responses for newer, equal, older, missing and malformed versions, offline operation and rate limiting.
- [ ] Test a real upgrade between two test builds on each platform. Verify cancellation, wrong assets, failed verification and interrupted downloads leave the working app intact.

Use synthetic or redistributable fixtures in CI. Keep firmware packages, extracted trees, local paths and signing credentials out of the repository and release assets.

## Existing CLI

Read MHI2 MMX2 images offline on macOS or Linux. Tested with the extracted Audi A3 MHI2_ER_AU37x_P5089 MU1326 package. Use Python 3.9+ and install the native liblzo2 library for stage 2 (`brew install lzo` on macOS or `sudo apt install liblzo2-2` on Debian/Ubuntu). No Python packages, QNX SDK, mounts or emulator are required.

### Run

From the directory containing swup.py, set the input path and pick a command.

```sh
P='/path/to/extracted-update'
python3 swup.py "$P" --list
python3 swup.py "$P" --keep-ifs -o full
python3 swup.py "$P" --variant 70 --component app --component mifs-stage2 -o hmi
python3 swup.py "$P/MMX2/eifs/50/default/eifs.img" -o emergency
python3 swup.py update.zip --variant 50 -o variant50
```

Supply a package root, its MMX2 directory, a ZIP containing MMX2, or a single supported .img or raw ImageFS .ifs file. ZIP input stages one selected image at a time in temporary storage. Folder and ZIP discovery expects MMX2/component/variant/subfolder/filename. Repeat filters to include more groups. Single images bypass filtering. The default destination is swup-out. Choose a new directory each time. On failure, completed and partial files remain there. Check the exit status.

### Output and supported formats

For the tested A3 release, look under `app/70/default/app.img/files/eso/hmi/` in the output directory. Image names become directories. Each contains files/ and manifest.json with original modes, link targets and SHA-256 hashes for regular files. Links and special nodes are metadata only. Files use host defaults for permissions. This is an inspection tree, without firmware modification, signature verification or boot preparation.

| Component | Reader |
| --- | --- |
| app | Little-endian QNX6 with primary superblock at 8192, indirect blocks and long names |
| mifs-stage2 | LZOZ block table, sector-aligned LZO1Z chunks, then ImageFS |
| eifs, mifs-stage1 | ADOD header and zlib stream at 2048, then embedded ImageFS |
| efs-sys, efs-pers | Factory F3S with 128 KiB units and 4 or 64 byte addressing |
| qb-primary, qb-recovery | Original Quickboot binary copied intact |

--keep-ifs saves decoded.ifs including any startup prefix. F3S trees are relative to the mount point. The reader assumes clean factory images in the observed layouts. It does not replay flash updates or repair damaged media. Use trusted inputs. Decoded IFS size is limited to 512 MiB. ZIP members are limited to 4 GiB. Unknown formats stop extraction.

### Validation and references

Run `python3 -B -m unittest` for synthetic ZIP, filtering, overwrite, path and truncation tests. The A3 run produced 15,077 regular filesystem files plus two Quickboot copies. All output hashes were checked by reading the files back. Both copies matched the originals and all 158 JARs passed ZIP CRC checks.

The [mlb-evo QEMU project](https://github.com/mlb-evo/qemu) identifies variant 70 for this A3 profile. Its [firmware builder](https://github.com/mlb-evo/qemu/blob/main/tools/mhi2/build_audi.py), [stage 2 extractor](https://github.com/mlb-evo/qemu/blob/main/tools/mhi2/extract_main_ifs.py) and [QNX6 reader](https://github.com/mlb-evo/qemu/blob/main/tools/mhi2/qnx6_read.py) informed the layout and decompression logic. The ADOD and F3S readers were developed against the supplied images.
