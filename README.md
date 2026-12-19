# APKPatcher

**Sign, merge, patch and re-brand Android APKs from Termux — no PC, no ADB.**

[![License](https://img.shields.io/badge/license-BSD--3--Clause-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Termux-black.svg)](https://termux.dev)
[![Version](https://img.shields.io/badge/version-2.1.0-informational.svg)](src/apkpatcher/__init__.py)

APKPatcher wraps `apkeditor`, `apksigner` and `qrylz` behind one entry point: decompile an APK, splice a toast or dialog into its launcher activity, rebuild it, neutralise its own signature check, compile selected methods to native with `dex2c`, protect DEX with `dpt-shell`, and sign the result with a local key. The tool is Python 3 with a rich interactive menu built on `colorama`, `termcolor`, `tqdm`, `rich` and `pyfiglet`.

Two ways in — an interactive menu, or scriptable subcommands:

```bash
apkpatcher                                  # menu
apkpatcher toast app.apk "patched by vanta" # one shot
```

---

## Install

### From TermuxVoid (recommended on Termux)

```bash
curl -fsSL https://v.gd/termuxvoid_apt | bash
pkg install apkpatcher
```

Every runtime tool is available in the TermuxVoid repo; install any missing one with `pkg install <tool>` (use `tvpkg` for the interactive browser). Full list and upstream links under [Requirements](#requirements).

### Manual pip install

```bash
pip install .
# or straight from the repository
pip install git+https://github.com/Anon4You/APKpatcher.git
```

The package is pure Python; its only runtime dependencies are `colorama`, `termcolor`, `tqdm`, `rich` and `pyfiglet` (installed by pip). Install the runtime tools separately from TermuxVoid or from each upstream project — see [Requirements](#requirements).

---

## CLI

| Command | What it does |
|---------|--------------|
| `apkpatcher sign <apk> [-o out]` | Sign with the local keystore |
| `apkpatcher merge <apks> [-o out] [-e manifest\|none\|true\|false]` | Merge a split set (`.apks` / `.xapk` / `.apkm`) |
| `apkpatcher bypass <apk> [-o out] [--no-sign]` | Patch runtime signature checks with `qrylz` |
| `apkpatcher toast <apk> <msg> [-t std\|color\|b64] [-c RRGGBB] [-o out] [--no-sign]` | Inject a toast |
| `apkpatcher dialog <apk> --title T --message M --button B [-o out] [--no-sign]` | Inject an `AlertDialog` |
| `apkpatcher info <apk>` | Package, version, app name, launcher activity |
| `apkpatcher verify <apk>` | Print the signing certificate |
| `apkpatcher patch <apk> <preset...> [-o out] [--no-sign]` | Apply regex patch presets to smali + manifest |
| `apkpatcher patches [query]` | List built-in patch presets (optional filter) |
| `apkpatcher smali2regex [file] [--mode both\|v\|p]` | Convert smali into a regex (stdin if no file) |
| `apkpatcher decode <apk> [-o dir]` | Decode APK resources + smali |
| `apkpatcher compile <dir> [-o out]` | Compile a decoded APK tree |
| `apkpatcher protect <apk> [-o out] [options]` | Protect/obfuscate APK resources |
| `apkpatcher dex2c <apk> -f <filter> [-o out] [options] [--no-sign]` | Compile selected DEX methods to native C++ JNI with `dex2c` |
| `apkpatcher dpt-shell <apk> [-o out] [options] [--no-sign]` | Protect DEX methods with `dpt-shell` (alias `dpt`) |
| `apkpatcher hbc disasm <hbc> <dir>` / `hbc asm <dir> <hbc>` | Hermes bytecode disassemble/assemble |

Unsigned output lands at `-o` (default `<input>_patched.apk`); the signed build is written next to it as `<out minus .apk>_signed.apk`. Pass `--no-sign` when you want to sign elsewhere.

`dex2c` takes its native options directly: `-f/--filter FILE`, `--filter-line REGEX`, `--allow-global`, `--abi ABI[,ABI...]`, `--api LEVEL`, `--dynamic-register`, `--obfuscate`, `--pack-native`, `--ollvm`, `--ollvm-seed N`, `--verify`, `--no-build`, `--source-dir DIR`, `--project-archive ZIP`, `--report-json FILE`, `--skip-synthetic`, `--ignore-unsupported-abis`, `--keep-work`, `--ndk DIR`, `--llvm DIR`, `--cmake FILE`, `--custom-loader CLASS`, `--pre-r8`, `--verbose`. At least one of `-f` or `--filter-line` is required; `--pack-native` requires `--dynamic-register`.

`dpt-shell` takes `-c/--protect-config FILE`, `-r/--rules-file FILE`, `-e/--exclude-abi ABIS`, `-K/--keep-classes`, `-S/--smaller`, `--debug`, `--disable-acf`, `--disable-anti-debug`, `--disable-crc-detect`, `--disable-frida-detect`, `--dump-code`, `--noisy-log`, `-vs/--verify-sign`. With normal (signed) output, `--verify-sign` automatically embeds the APKPatcher signing certificate; if you pass `-c` with a custom keystore and `--verify-sign`, add `--no-sign` and sign the result with that keystore.

### Examples

```bash
# plain toast
apkpatcher toast app.apk "patched by APKPatcher"

# red, HTML-rendered toast
apkpatcher toast app.apk "beta build" -t color -c FF0000

# base64-encoded toast (string is not readable in the dex)
apkpatcher toast app.apk "hidden message" -t b64

# blocking dialog on launch
apkpatcher dialog app.apk --title "Update" --message "This build is patched" --button "OK"

# signature check + own signature, one command
apkpatcher bypass app.apk -o app_patched.apk

# inspect before touching
apkpatcher info app.apk

# apply protection/utility presets and sign
apkpatcher patch app.apk vpn-detection root-detection -o app_patched.apk

# list every preset (or filter by word)
apkpatcher patches
apkpatcher patches vpn

# smali snippet to regex (register capture groups)
printf 'invoke-virtual {v0}, Lfoo;->bar()V' | apkpatcher smali2regex --mode both

# decode / compile / protect / Hermes bytecode tools
apkpatcher decode app.apk -o app_decoded
apkpatcher compile app_decoded -o app_rebuilt.apk
apkpatcher protect app.apk --dex-level 1 --skip-manifest
apkpatcher hbc disasm index.android.bundle index.hasm
apkpatcher hbc asm index.hasm index.android.bundle

# compile selected methods to native C++ JNI (unsigned output; signed unless --no-sign)
apkpatcher dex2c app.apk -f filter.txt --abi arm64-v8a -o app_dex2c.apk

# DEX shell protection (output signed with APKPatcher keystore unless --no-sign)
apkpatcher dpt-shell app.apk --keep-classes -o app_dpt.apk
```

---

## Menu

Run `apkpatcher` with no arguments:

```
1  Sign APK
2  Merge / Convert split APK (APKS, XAPK, APKM)
3  Bypass signature checks
4  Inject toast message
5  Inject custom dialog
6  Apply patch presets
7  Smali → Regex converter
8  Tools (decode, compile, protect, dex2c, dpt-shell, HBC)
0  Exit
```

The Tools submenu holds decode, compile, resource protect, HBC disassemble/assemble, `dex2c` and DPT Shell.

Options are asked before the APK path: patch presets are chosen first, toast/dialog content and type come before the target APK, and the input path is requested last before the default output path. Output naming follows the CLI: `<base>_patched.apk` for patches, `<base>_signed.apk` for signed builds. The menu renders with `rich` panels and `pyfiglet`, uses `rich` spinners for startup/exit and `tqdm` for patch progress.

---

## How a patch works

```
input.apk
   │
   ├─ apkeditor d ──► temp decode tree (smali, resources)
   │                     │
   │                     ├─ launcher activity: apkeditor info, then manifest fallback
   │                     ├─ splice payload into onCreate, grow .locals if needed
   │                     └─ apkeditor b ──► patched.apk
   │
   └─ qrylz (optional) ──► signature check neutralised
                              │
                              └─ apksigner ──► patched_signed.apk
```

- The payload is inserted right after `invoke-super … onCreate`, guarded by `# apkpatcher:begin` / `# apkpatcher:end` markers, so re-injecting the same method is a no-op instead of a duplicate.
- `.locals` is raised automatically when the payload needs more registers than the method declares. `.registers` is raised by the same amount plus the two incoming registers.
- The decoded tree is temporary and removed after the build; the built APK is not.

---

## Patch presets

`apkpatcher patch <apk> <preset...>` decodes the APK, applies one or more regex presets to every `.smali` file and the decoded `AndroidManifest.xml`, rebuilds, and signs. Presets are stored in `src/apkpatcher/data/rules.json` (packaged as `apkpatcher/data/rules.json`) and applied in the order given.

Run `apkpatcher patches` for the live list. Preset groups include:

- `ads-common`, `ads-low`, `ads-mid`, `ads-high` — ad method/URL neutralisers
- Protection removal — `vpn-detection`, `root-detection`, `disable-emulator`, `sniff-detection`, `piracy-checker`, `pairip`
- Utility patches — `no-logs`, `no-google-services`, `analytics`, `billing`, `bypass-license`, `unlimited-trial`, `unlock-v1` / `unlock-v2` / `unlock-v3`
- UI/behaviour — `dialogs`, `toasts`, `lazy-dialog-toast`, `black-screen`, `screenshot-v2` / `screenshot-v3` / `screenshot-v4`, `internet`, `location`, `package-installer-fix`, `play-store-redirect`

`pairip` targets older/basic PairIP signatures only and will not remove the latest PairIP protection.

---

## Layout

```
pyproject.toml          package metadata + console script entry point
setup.py                setuptools shim
requirements.txt        Python UI dependencies (colorama, termcolor, tqdm, rich, pyfiglet)
src/apkpatcher/
  __init__.py           version and author
  __main__.py           `python -m apkpatcher` entry
  cli.py                subcommand parsing, validation, usage, main()
  core.py               logging, spinner/run_bg, metadata, signing, smali splicing,
                        payload builders, all pipelines
  menu.py               interactive menu over the same pipelines
  patch_rules.py        regex preset engine (smali + AndroidManifest.xml)
  smali2regex.py        smali -> regex converter (v / p / both register modes)
  data/rules.json       built-in patch presets (ads, VPN, root, analytics, …)
tests/                  unittest suite (36 tests)
.github/workflows/      CI test matrix
```

One language across the whole tool. Add a command by exposing a `cli_<name>` function and a `COMMANDS` entry in `src/apkpatcher/cli.py`, plus a `menu_<name>` in `src/apkpatcher/menu.py`; both call the same pipeline functions in `src/apkpatcher/core.py`, so behaviour cannot drift between them.

Preset rules ship inside the package. Override with `APKPATCHER_RULES=/path/to/rules.json`.

### Tests

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

---

## Requirements

| Requirement | Used for |
|-------------|----------|
| Python >= 3.9 | The package itself (`pip install .` installs colorama, termcolor, tqdm, rich, pyfiglet) |
| `apkeditor` | Decompile, rebuild, merge, protect resources, metadata |
| `apksigner` | Signing and verification |
| `keytool` | Keystore generation (`openjdk-21` on Termux) |
| `qrylz` | Signature bypass |
| `hbctool` | Hermes bytecode disassemble/assemble |
| `dex2c` | Compile selected DEX methods to native C++ JNI |
| `dpt-shell` | DEX shell protection |

`dex2c` needs the Android NDK and CMake; `--ollvm` also needs `ollvm-termux`. The TermuxVoid `dex2c` package pulls those dependencies automatically.

External tools are checked per command, so `apkpatcher info` does not demand `qrylz`.

### Runtime tools — TermuxVoid or manual

From TermuxVoid:

```bash
curl -fsSL https://v.gd/termuxvoid_apt | bash
pkg install apkeditor apksigner qrylz hbctool dex2c dpt-shell
```

`keytool` ships with `openjdk-21` (pulled by `apkeditor`/`apksigner`), and `dex2c` pulls `android-ndk`, `ollvm-termux` and `cmake`.

Manual install: install the Python package with pip (above), then install each runtime tool from TermuxVoid (`pkg install <name>`) or its upstream project:

| Tool | Upstream |
|------|----------|
| `apkeditor` | https://github.com/REandroid/APKEditor |
| `apksigner` | https://developer.android.com/tools/apksigner |
| `keytool` | https://openjdk.org |
| `qrylz` | https://github.com/Anon4You/Qrylz |
| `hbctool` | https://github.com/Kirlif/HBC-Tool |
| `dex2c` | https://github.com/Anon4You/dex2c |
| `dpt-shell` | https://github.com/luoyesiqiu/dpt-shell |

---

## Keystore

First signing run generates `~/.local/share/apkpatcher/apkpatcher.keystore` (or `$XDG_DATA_HOME/apkpatcher/`, alias `apkpatcher`, password `apkpatcher`, RSA 2048, 10000 days). Override the location with `APKPATCHER_KEYSTORE=/path/to/key.jks`.

> Android refuses to update an installed app signed with a different certificate (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`). Keep one keystore, or uninstall the old build first — that wipes its data. A runtime bypass does not bypass the installer's certificate check.

---

## Troubleshooting

**`Could not locate launcher activity smali`**
The manifest has no activity carrying both `MAIN` and `LAUNCHER`, or a protector packed the dex. Unpack first and patch the smali by hand.

**`Failed to inject payload (onCreate not found …)`**
The launcher activity inherits `onCreate` from a parent class. Patch the parent's smali instead.

**App installs but crashes on launch**
Usually a register clash. APKPatcher grows `.locals`, but a method that declares `.locals 0` *and* reads `v0` further down may still collide — raise `.locals` by hand in that method.

**`Failed to sign APK`**
Missing or unreadable keystore. Delete `~/.local/share/apkpatcher/apkpatcher.keystore` (or your `$APKPATCHER_KEYSTORE`) and rerun to regenerate.

**`qrylz failed`**
Check the input is a real APK or split set, and that `qrylz` is installed (`command -v qrylz`).

---

## Notes

- Works on APKs you own or are authorised to modify.
- Some apps use integrity checks (Play Integrity, native verification) that no smali patch touches.
- Keep a copy of every original APK you patch.

---

## Credits

- [alienkrishn / Anon4You](https://github.com/Anon4You) — APKPatcher
- [qrylz](https://github.com/Anon4You/Qrylz) — signature verification patching
- [dex2c](https://github.com/Anon4You/dex2c) — Dalvik-to-C++ JNI compiler
- [dpt-shell](https://github.com/luoyesiqiu/dpt-shell) — DEX protection shell
- [apkeditor](https://github.com/REandroid/APKEditor) — decode / build / merge backend

## License

BSD 3-Clause. Copyright (c) 2023, alienkrishn. See [LICENSE](LICENSE).

## Support

https://t.me/alienkrishn
