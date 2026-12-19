# menu.py — interactive menu over the same pipelines as the CLI.
import os
import sys
import time

from . import core, patch_rules, smali2regex
from .core import (
    BLUE, BOLD, CYAN, NC, PURPLE, RED, YELLOW,
    ask, bypass_apk, default_out, dialog_pipeline, list_presets, merge_apk,
    ok, patch_pipeline, require_tools, sign_apk, toast_pipeline, tool_compile,
    tool_decode, tool_dex2c, tool_dpt_shell, tool_hbc, tool_protect, valid_hex, warn,
)

TOAST_COLORS = [
    ("FFFFFF", "White"), ("FF0000", "Red"), ("0000FF", "Blue"),
    ("FFFF00", "Yellow"), ("008000", "Green"), ("000000", "Black"),
    ("FF69B4", "Pink"), ("FFA500", "Orange"), ("32CD32", "Lime"),
    ("008080", "Teal"), ("8A2BE2", "Violet"), ("FFD700", "Gold"),
    ("C0C0C0", "Silver"),
]

BANNER = r"""   ___,  , __  ,     , __                _               
  /   | /|/  \/|   //|/  \              | |              
 |    |  |___/ |__/  |___/ __, _|_  __  | |     _   ,_   
 |    |  |     | \   |    /  |  |  /    |/ \   |/  /  |  
  \__/\_/|     |  \_/|    \_/|_/|_/\___/|   |_/|__/   |_/"""


def clear_screen():
    if sys.stdout.isatty():
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()


def banner():
    print(f"{PURPLE}{BANNER}{NC}")
    print(f"{YELLOW}{BOLD}Author: alienkrishn{NC}")
    print(f"{BLUE}APK signing, merging, patching and UI injection{NC}  {CYAN}v{core.VERSION}{NC}")
    print(f"{CYAN}{'═' * 38}{NC}\n")


def press_enter(prompt="Press Enter to return..."):
    try:
        input(prompt)
        return True
    except EOFError:
        return False


def pick_color():
    for i, (hex_color, name) in enumerate(TOAST_COLORS, 1):
        print(f"{i:2d}) {name} (#{hex_color})")
    choice = ask(f"Select color [1-{len(TOAST_COLORS)} or RRGGBB]: ")
    if choice is None:
        return None
    if choice.isdigit():
        idx = int(choice)
        if not (1 <= idx <= len(TOAST_COLORS)):
            idx = 1
        return TOAST_COLORS[idx - 1][0]
    value = choice[1:] if choice.startswith("#") else choice
    return value if valid_hex(value) else "FFFFFF"


def menu_sign():
    in_apk = ask("APK path: ")
    if in_apk is None:
        return False
    if not os.path.isfile(in_apk):
        warn(f"File not found: {in_apk}")
        return False
    default = default_out(in_apk, "signed")
    out_apk = ask(f"Output APK [{default}]: ")
    if out_apk is None:
        return False
    out_apk = out_apk or default
    require_tools("apksigner", "keytool")
    return sign_apk(in_apk, out_apk)


def menu_merge():
    in_apk = ask("APKs/APKM path: ")
    if in_apk is None:
        return False
    if not os.path.isfile(in_apk):
        warn(f"File not found: {in_apk}")
        return False
    default = default_out(in_apk, "merged")
    out_apk = ask(f"Output APK [{default}]: ")
    if out_apk is None:
        return False
    out_apk = out_apk or default
    require_tools("apkeditor", "apksigner", "keytool")
    if not merge_apk(in_apk, out_apk):
        return False
    return sign_apk(out_apk)


def menu_bypass():
    in_apk = ask("Target APK path: ")
    if in_apk is None:
        return False
    if not os.path.isfile(in_apk):
        warn(f"File not found: {in_apk}")
        return False
    default = default_out(in_apk, "patched")
    out_apk = ask(f"Output APK [{default}]: ")
    if out_apk is None:
        return False
    out_apk = out_apk or default
    require_tools("qrylz", "apksigner", "keytool")
    if not bypass_apk(in_apk, out_apk):
        return False
    return sign_apk(out_apk)


def menu_toast():
    msg = ask("1. Toast message: ")
    if msg is None:
        return False
    if not msg:
        warn("Toast message cannot be empty")
        return False
    in_apk = ask("2. Target APK path: ")
    if in_apk is None:
        return False
    if not os.path.isfile(in_apk):
        warn(f"File not found: {in_apk}")
        return False
    default = default_out(in_apk, "patched")
    out_apk = ask(f"3. Output APK [{default}]: ")
    if out_apk is None:
        return False
    out_apk = out_apk or default
    print("1) Standard  2) Colored  3) Base64")
    choice = ask("Toast type [1-3]: ")
    if choice is None:
        return False
    kind, color = "std", ""
    if choice == "2":
        color = pick_color()
        if color is None:
            return False
        kind = "color"
    elif choice == "3":
        kind = "b64"
    require_tools("apkeditor")
    if not toast_pipeline(in_apk, out_apk, msg, kind, color):
        return False
    require_tools("apksigner", "keytool")
    return sign_apk(out_apk)


def menu_dialog():
    in_apk = ask("1. Target APK path: ")
    if in_apk is None:
        return False
    if not os.path.isfile(in_apk):
        warn(f"File not found: {in_apk}")
        return False
    default = default_out(in_apk, "patched")
    out_apk = ask(f"2. Output APK [{default}]: ")
    if out_apk is None:
        return False
    out_apk = out_apk or default
    title = ask("3. Dialog title: ")
    if title is None:
        return False
    msg = ask("4. Dialog message: ")
    if msg is None:
        return False
    btn = ask("5. Positive button text [OK]: ")
    btn = btn or "OK"
    require_tools("apkeditor")
    if not dialog_pipeline(in_apk, out_apk, title, msg, btn):
        return False
    require_tools("apksigner", "keytool")
    return sign_apk(out_apk)


def _check_presets(presets):
    try:
        missing, available = patch_rules.check_names(core.RULES_FILE, presets)
    except ValueError as e:
        warn(str(e))
        return False
    if missing:
        warn(f"unknown preset: {missing[0]}")
        print("available: " + ", ".join(available))
        return False
    return True


def menu_patch():
    in_apk = ask("1. Target APK path: ")
    if in_apk is None:
        return False
    if not os.path.isfile(in_apk):
        warn(f"File not found: {in_apk}")
        return False
    print()
    list_presets()
    print()
    specs = ask("2. Presets (space/comma separated): ")
    if specs is None:
        return False
    presets = specs.replace(",", " ").split()
    if not presets:
        warn("No presets given")
        return False
    default = default_out(in_apk, "patched")
    out_apk = ask(f"3. Output APK [{default}]: ")
    if out_apk is None:
        return False
    out_apk = out_apk or default
    if not _check_presets(presets):
        return False
    require_tools("apkeditor")
    if not patch_pipeline(in_apk, out_apk, presets):
        return False
    require_tools("apksigner", "keytool")
    return sign_apk(out_apk)


def menu_smali2regex():
    path = ask("1. Smali file path [empty = paste text]: ")
    if path is None:
        return False
    if not path:
        print("Paste smali text, then press Ctrl-D:")
        try:
            text = sys.stdin.read()
        except KeyboardInterrupt:
            return False
    else:
        if not os.path.isfile(path):
            warn(f"File not found: {path}")
            return False
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            warn(str(e))
            return False
    print("1) v registers  2) p registers  3) both registers")
    mode = ask("Register mode [1-3, default 3]: ")
    if mode is None:
        return False
    mode = {"1": "v", "2": "p"}.get(mode, "both")
    print()
    print(smali2regex.convert(text.rstrip("\r\n"), mode))
    return True


def menu_tools():
    while True:
        clear_screen()
        banner()
        print(f"{CYAN}{BOLD}Tools{NC}")
        print(f"{CYAN}{'═' * 16}{NC}")
        print(f" {CYAN}{{1}}{NC} Decode APK")
        print(f" {CYAN}{{2}}{NC} Compile decoded directory")
        print(f" {CYAN}{{3}}{NC} Protect APK (obfuscate resources)")
        print(f" {CYAN}{{4}}{NC} Hermes bytecode disassemble")
        print(f" {CYAN}{{5}}{NC} Hermes bytecode assemble")
        print(f" {CYAN}{{6}}{NC} dex2c (DEX to native C++ JNI)")
        print(f" {CYAN}{{7}}{NC} DPT Shell (DEX protection)")
        print(f" {CYAN}{{0}}{NC} Back\n")
        choice = ask("ENTER YOUR CHOICE : ")
        if choice is None:
            return False
        print()
        if choice == "1":
            in_apk = ask("APK path: ")
            if in_apk is None:
                return False
            if not os.path.isfile(in_apk):
                warn(f"File not found: {in_apk}")
                continue
            default = os.path.splitext(in_apk)[0] + "_decoded"
            out_dir = ask(f"Output dir [{default}]: ")
            if out_dir is None:
                return False
            out_dir = out_dir or default
            require_tools("apkeditor")
            tool_decode(in_apk, out_dir)
        elif choice == "2":
            in_dir = ask("Decoded directory: ")
            if in_dir is None:
                return False
            if not os.path.isdir(in_dir):
                warn(f"Directory not found: {in_dir}")
                continue
            default = in_dir.rstrip("/") + ".apk"
            out_apk = ask(f"Output APK [{default}]: ")
            if out_apk is None:
                return False
            out_apk = out_apk or default
            require_tools("apkeditor")
            tool_compile(in_dir, out_apk)
        elif choice == "3":
            in_apk = ask("APK path: ")
            if in_apk is None:
                return False
            if not os.path.isfile(in_apk):
                warn(f"File not found: {in_apk}")
                continue
            default = default_out(in_apk, "protected")
            out_apk = ask(f"Output APK [{default}]: ")
            if out_apk is None:
                return False
            out_apk = out_apk or default
            dex = ask("Dex protection level [0-5, default 0]: ")
            if dex is None:
                return False
            keep = ask("Keep resource types (comma separated, optional): ")
            if keep is None:
                return False
            extra = []
            if dex:
                extra += ["-dex-level", dex]
            for t in keep.replace(",", " ").split():
                extra += ["-keep-type", t]
            require_tools("apkeditor")
            tool_protect(in_apk, out_apk, extra)
        elif choice == "4":
            in_apk = ask("HBC file: ")
            if in_apk is None:
                return False
            if not os.path.isfile(in_apk):
                warn(f"File not found: {in_apk}")
                continue
            default = in_apk + ".hasm"
            out_dir = ask(f"Output hasm dir [{default}]: ")
            if out_dir is None:
                return False
            out_dir = out_dir or default
            require_tools("hbctool")
            tool_hbc("disasm", in_apk, out_dir)
        elif choice == "5":
            in_dir = ask("HASM dir: ")
            if in_dir is None:
                return False
            if not os.path.isdir(in_dir):
                warn(f"Directory not found: {in_dir}")
                continue
            default = in_dir.rstrip("/") + ".hbc"
            out_apk = ask(f"Output HBC file [{default}]: ")
            if out_apk is None:
                return False
            out_apk = out_apk or default
            require_tools("hbctool")
            tool_hbc("asm", in_dir, out_apk)
        elif choice == "6":
            in_apk = ask("APK path: ")
            if in_apk is None:
                return False
            if not os.path.isfile(in_apk):
                warn(f"File not found: {in_apk}")
                continue
            default = default_out(in_apk, "dex2c")
            out_apk = ask(f"Output APK [{default}]: ")
            if out_apk is None:
                return False
            out_apk = out_apk or default
            filt = ask("Method filter file (dex2c -f): ")
            if filt is None:
                return False
            if not filt or not os.path.isfile(filt):
                warn(f"File not found: {filt}")
                continue
            options = ask("Extra dex2c options [empty]: ")
            if options is None:
                return False
            require_tools("dex2c")
            if tool_dex2c(in_apk, out_apk, ["-f", filt] + options.split()):
                require_tools("apksigner", "keytool")
                sign_apk(out_apk)
        elif choice == "7":
            in_apk = ask("APK path: ")
            if in_apk is None:
                return False
            if not os.path.isfile(in_apk):
                warn(f"File not found: {in_apk}")
                continue
            default = default_out(in_apk, "dpt")
            out_apk = ask(f"Output APK [{default}]: ")
            if out_apk is None:
                return False
            out_apk = out_apk or default
            require_tools("dpt-shell")
            if tool_dpt_shell(in_apk, out_apk, own_key=True):
                require_tools("apksigner", "keytool")
                sign_apk(out_apk)
        elif choice in ("0", "b", "B"):
            return True
        else:
            warn("Invalid choice")
        print()
        if not press_enter():
            return False


def menu_main():
    require_tools("apkeditor", "apksigner", "keytool", "qrylz")
    while True:
        clear_screen()
        banner()
        print(f" {CYAN}{BOLD}Select Operation{NC}")
        print(f" {CYAN}{'═' * 16}{NC}")
        print(f" {CYAN}{{1}}{NC} Sign APK")
        print(f" {CYAN}{{2}}{NC} Merge / Convert split APK (APKS, XAPK, APKM)")
        print(f" {CYAN}{{3}}{NC} Bypass signature checks")
        print(f" {CYAN}{{4}}{NC} Inject toast message")
        print(f" {CYAN}{{5}}{NC} Inject custom dialog")
        print(f" {CYAN}{{6}}{NC} Apply patch presets")
        print(f" {CYAN}{{7}}{NC} Smali → Regex converter")
        print(f" {CYAN}{{8}}{NC} Tools (decode, compile, protect, dex2c, dpt-shell, HBC)")
        print(f" {RED}{{0}}{NC} Exit\n")
        choice = ask("ENTER YOUR CHOICE : ")
        if choice is None:
            return 0
        print()
        if choice == "1":
            menu_sign()
        elif choice == "2":
            menu_merge()
        elif choice == "3":
            menu_bypass()
        elif choice == "4":
            menu_toast()
        elif choice == "5":
            menu_dialog()
        elif choice == "6":
            menu_patch()
        elif choice == "7":
            menu_smali2regex()
        elif choice == "8":
            menu_tools()
        elif choice in ("0", "q", "Q"):
            ok("Thanks for using APKpatcher")
            time.sleep(1)
            return 0
        else:
            warn("Invalid choice")
            time.sleep(1)
            continue
        print()
        if not press_enter():
            return 0
