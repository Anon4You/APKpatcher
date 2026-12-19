# cli.py — non-interactive subcommands.
import os
import signal
import sys

from . import core, patch_rules, smali2regex
from .core import (
    ask, bypass_apk, default_out, die, dialog_pipeline,
    guard_output, list_presets, load_apk_info, merge_apk, ok, patch_pipeline,
    require_tools, sign_apk, step, toast_pipeline, tool_compile, tool_decode,
    tool_dex2c, tool_dpt_shell, tool_hbc, tool_protect, valid_hex, verify_apk, warn,
)

USAGE = f"""APKpatcher {core.VERSION} — APK signing, merging, patching and UI injection

usage:
  apkpatcher                       interactive menu
  apkpatcher sign <apk> [-o out]   sign an APK
  apkpatcher merge <apks> [-o out] [-e manifest|none|true|false]
                                   merge a split APK set
  apkpatcher bypass <apk> [-o out] [--no-sign]
                                   bypass runtime signature checks
  apkpatcher toast <apk> <msg> [-t std|color|b64] [-c RRGGBB] [-o out] [--no-sign]
  apkpatcher dialog <apk> --title T --message M --button B [-o out] [--no-sign]
  apkpatcher info <apk>            package, version, launcher
  apkpatcher verify <apk>          print signing certificate
  apkpatcher patch <apk> <preset...> [-o out] [--no-sign]
                                   apply regex patch presets (list: apkpatcher patches)
  apkpatcher patches [query]       list built-in patch presets (optional filter)
  apkpatcher smali2regex [file] [--mode both|v|p]
                                   convert smali text to a regex (stdin if no file)
  apkpatcher decode <apk> [-o dir] decompile APK resources + smali
  apkpatcher compile <dir> [-o out.apk]
                                   compile a decoded APK tree
  apkpatcher protect <apk> [-o out.apk] [--dex-level N] [--confuse-zip] [--skip-manifest] [--keep-type T]...
                                   obfuscate/protect APK resources
  apkpatcher dex2c <apk> -f <filter> [-o out.apk] [--no-sign] [dex2c options]
                                   compile selected DEX methods to native C++ JNI
  apkpatcher dpt-shell <apk> [-o out.apk] [--no-sign] [dpt-shell options]
                                   protect DEX methods with dpt-shell (alias: dpt)
  apkpatcher hbc disasm <hbc> <dir> | asm <dir> <hbc>
                                   Hermes bytecode disassembler/assembler

unsigned output lands at <out>; the signed build is <out minus .apk>_signed.apk.
"""


def usage():
    print(USAGE, end="")


def _next(args, i):
    return args[i + 1] if i + 1 < len(args) else ""


def cli_sign(args):
    if not args:
        die("usage: apkpatcher sign <apk> [-o out.apk]")
    in_apk, out_apk = args[0], ""
    i = 1
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        else:
            die(f"unknown option: {a}")
    if not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(in_apk, out_apk or None) else 1


def cli_merge(args):
    if not args:
        die("usage: apkpatcher merge <apks> [-o out.apk] [-e manifest|none|true|false]")
    in_apk, out_apk, native = args[0], "", ""
    i = 1
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a in ("-e", "--extract-native-libs"):
            native = _next(args, i)
            if native not in ("manifest", "none", "true", "false"):
                die(f"invalid extract-native-libs: {native} (manifest|none|true|false)")
            i += 2
        else:
            die(f"unknown option: {a}")
    if not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not out_apk:
        out_apk = os.path.splitext(in_apk)[0] + "_merged.apk"
    require_tools("apkeditor", "apksigner", "keytool")
    if not merge_apk(in_apk, out_apk, native):
        return 1
    return 0 if sign_apk(out_apk) else 1


def cli_bypass(args):
    if not args:
        die("usage: apkpatcher bypass <apk> [-o out.apk] [--no-sign]")
    in_apk, out_apk, no_sign = args[0], "", False
    i = 1
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--no-sign":
            no_sign = True
            i += 1
        else:
            die(f"unknown option: {a}")
    if not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not out_apk:
        out_apk = os.path.splitext(in_apk)[0] + "_patched.apk"
    require_tools("qrylz")
    if not bypass_apk(in_apk, out_apk):
        return 1
    if no_sign:
        return 0
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(out_apk) else 1


def cli_toast(args):
    if len(args) < 2:
        die("usage: apkpatcher toast <apk> <msg> [-t std|color|b64] [-c RRGGBB] [-o out.apk] [--no-sign]")
    in_apk, msg = args[0], args[1]
    out_apk, kind, hex_color, no_sign = "", "std", "FFFFFF", False
    i = 2
    while i < len(args):
        a = args[i]
        if a in ("-t", "--type"):
            kind = _next(args, i)
            i += 2
        elif a in ("-c", "--color"):
            val = _next(args, i)
            hex_color = val[1:] if val.startswith("#") else val
            i += 2
        elif a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--no-sign":
            no_sign = True
            i += 1
        else:
            die(f"unknown option: {a}")
    if kind not in ("std", "color", "b64"):
        die(f"invalid toast type: {kind} (std|color|b64)")
    if not valid_hex(hex_color):
        die(f"invalid color: {hex_color} (expected RRGGBB)")
    if not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not out_apk:
        out_apk = os.path.splitext(in_apk)[0] + "_patched.apk"
    require_tools("apkeditor")
    if not toast_pipeline(in_apk, out_apk, msg, kind, hex_color):
        return 1
    if no_sign:
        return 0
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(out_apk) else 1


def cli_dialog(args):
    if not args:
        die("usage: apkpatcher dialog <apk> --title T --message M --button B [-o out.apk] [--no-sign]")
    in_apk = args[0]
    out_apk = title = msg = btn = ""
    no_sign = False
    i = 1
    while i < len(args):
        a = args[i]
        if a == "--title":
            title = _next(args, i)
            i += 2
        elif a == "--message":
            msg = _next(args, i)
            i += 2
        elif a == "--button":
            btn = _next(args, i)
            i += 2
        elif a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--no-sign":
            no_sign = True
            i += 1
        else:
            die(f"unknown option: {a}")
    if not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not title or not msg:
        die("dialog needs --title and --message")
    if not btn:
        btn = "OK"
    if not out_apk:
        out_apk = os.path.splitext(in_apk)[0] + "_patched.apk"
    require_tools("apkeditor")
    if not dialog_pipeline(in_apk, out_apk, title, msg, btn):
        return 1
    if no_sign:
        return 0
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(out_apk) else 1


def cli_info(args):
    if not args:
        die("usage: apkpatcher info <apk>")
    if not os.path.isfile(args[0]):
        die(f"File not found: {args[0]}")
    require_tools("apkeditor")
    info = load_apk_info(args[0])
    if not info["package"]:
        die(f"Could not read APK metadata: {args[0]}")
    print("package : %s" % (info["package"] or "?"))
    print("version : %s (%s)" % (info["VersionName"] or "?", info["VersionCode"] or "?"))
    print("app     : %s" % (info["AppName"] or "?"))
    print("launcher: %s" % (info["activity-main"] or "?"))
    return 0


def cli_verify(args):
    if not args:
        die("usage: apkpatcher verify <apk>")
    if not os.path.isfile(args[0]):
        die(f"File not found: {args[0]}")
    require_tools("apksigner")
    return verify_apk(args[0])


def _validate_presets(presets):
    try:
        missing, available = patch_rules.check_names(core.RULES_FILE, presets)
    except ValueError as e:
        die(str(e))
        return False
    if missing:
        warn(f"unknown preset: {missing[0]}")
        print("available: " + ", ".join(available))
        return False
    return True


def cli_patch(args):
    if not args:
        die("usage: apkpatcher patch <apk> <preset...> [-o out.apk] [--no-sign]")
    in_apk, out_apk, no_sign = "", "", False
    presets = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-l", "--list"):
            return cli_patches([])
        elif a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--no-sign":
            no_sign = True
            i += 1
        elif a.startswith("-"):
            die(f"unknown option: {a}")
        else:
            if not in_apk:
                in_apk = a
            else:
                presets.append(a)
            i += 1
    if not in_apk or not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not presets:
        die("no presets given (see: apkpatcher patches)")
    if not out_apk:
        out_apk = os.path.splitext(in_apk)[0] + "_patched.apk"
    if not _validate_presets(presets):
        return 1
    require_tools("apkeditor")
    if not patch_pipeline(in_apk, out_apk, presets):
        return 1
    if no_sign:
        return 0
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(out_apk) else 1


def cli_patches(args):
    query = args[0] if args else ""
    step(f"Built-in patch presets{' (filter: ' + query + ')' if query else ''}")
    list_presets(query)
    return 0


def cli_smali2regex(args):
    return smali2regex.main(["smali2regex"] + list(args))


def cli_decode(args):
    if not args:
        die("usage: apkpatcher decode <apk> [-o dir]")
    in_apk, out_dir = "", ""
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_dir = _next(args, i)
            if not out_dir:
                die("-o needs a path")
            i += 2
        elif a.startswith("-"):
            die(f"unknown option: {a}")
        else:
            if not in_apk:
                in_apk = a
            else:
                die(f"unexpected argument: {a}")
            i += 1
    if not in_apk or not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not out_dir:
        out_dir = os.path.splitext(in_apk)[0] + "_decoded"
    require_tools("apkeditor")
    return 0 if tool_decode(in_apk, out_dir) else 1


def cli_compile(args):
    if not args:
        die("usage: apkpatcher compile <dir> [-o out.apk]")
    in_dir, out_apk = "", ""
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a.startswith("-"):
            die(f"unknown option: {a}")
        else:
            if not in_dir:
                in_dir = a
            else:
                die(f"unexpected argument: {a}")
            i += 1
    if not in_dir or not os.path.isdir(in_dir):
        die(f"Directory not found: {in_dir}")
    if not out_apk:
        out_apk = in_dir.rstrip("/") + ".apk"
    require_tools("apkeditor")
    return 0 if tool_compile(in_dir, out_apk) else 1


def cli_protect(args):
    if not args:
        die("usage: apkpatcher protect <apk> [-o out.apk] [--dex-level N] [--confuse-zip] [--skip-manifest] [--keep-type T]...")
    in_apk, out_apk = "", ""
    extra, keep = [], []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--dex-level":
            dex = _next(args, i)
            if dex not in ("0", "1", "2", "3", "4", "5"):
                die(f"invalid dex level: {dex} (0-5)")
            extra += ["-dex-level", dex]
            i += 2
        elif a == "--confuse-zip":
            extra.append("-confuse-zip")
            i += 1
        elif a == "--skip-manifest":
            extra.append("-skip-manifest")
            i += 1
        elif a == "--keep-type":
            val = _next(args, i)
            if not val:
                die("--keep-type needs a resource type")
            keep += ["-keep-type", val]
            i += 2
        elif a.startswith("-"):
            die(f"unknown option: {a}")
        else:
            if not in_apk:
                in_apk = a
            else:
                die(f"unexpected argument: {a}")
            i += 1
    if not in_apk or not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not out_apk:
        out_apk = os.path.splitext(in_apk)[0] + "_protected.apk"
    require_tools("apkeditor")
    return 0 if tool_protect(in_apk, out_apk, extra + keep) else 1


DEX2C_VALUE_OPTS = (
    "-f", "--filter", "--filter-line", "--abi", "--api", "--cmake",
    "--custom-loader", "--llvm", "--ndk", "--ollvm-seed", "--project-archive",
    "--report-json", "--source-dir",
)
DEX2C_FLAG_OPTS = (
    "-d", "--dynamic-register", "-p", "--obfuscate", "-v", "--verbose",
    "--allow-global", "--ignore-unsupported-abis", "--keep-work", "--no-build",
    "--ollvm", "--pack-native", "--pre-r8", "--skip-synthetic", "--verify",
)
DPT_VALUE_OPTS = ("-c", "--protect-config", "-r", "--rules-file", "-e", "--exclude-abi")
DPT_FLAG_OPTS = (
    "--debug", "--disable-acf", "--disable-anti-debug", "--disable-crc-detect",
    "--disable-frida-detect", "--dump-code", "-K", "--keep-classes",
    "--noisy-log", "-S", "--smaller", "-vs", "--verify-sign",
)


def cli_dex2c(args):
    if not args:
        die("usage: apkpatcher dex2c <apk> -f <filter> [-o out.apk] [--no-sign] [options]")
    in_apk, out_apk, no_sign = "", "", False
    extra = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--no-sign":
            no_sign = True
            i += 1
        elif a in DEX2C_VALUE_OPTS:
            val = _next(args, i)
            if not val:
                die(f"{a} needs a value")
            extra += [a, val]
            i += 2
        elif a in DEX2C_FLAG_OPTS:
            extra.append(a)
            i += 1
        elif a.startswith("-"):
            die(f"unknown option: {a}")
        else:
            if not in_apk:
                in_apk = a
            else:
                die(f"unexpected argument: {a}")
            i += 1
    if not in_apk or not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not any(opt in extra for opt in ("-f", "--filter", "--filter-line")):
        die("dex2c needs a method filter: -f FILE or --filter-line REGEX")
    if not out_apk:
        out_apk = default_out(in_apk, "dex2c")
    require_tools("dex2c")
    if not tool_dex2c(in_apk, out_apk, extra):
        return 1
    if no_sign:
        return 0
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(out_apk) else 1


def cli_dpt_shell(args):
    if not args:
        die("usage: apkpatcher dpt-shell <apk> [-o out.apk] [--no-sign] [options]")
    in_apk, out_apk, no_sign = "", "", False
    extra = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            out_apk = _next(args, i)
            if not out_apk:
                die("-o needs a path")
            i += 2
        elif a == "--no-sign":
            no_sign = True
            i += 1
        elif a in DPT_VALUE_OPTS:
            val = _next(args, i)
            if not val:
                die(f"{a} needs a value")
            extra += [a, val]
            i += 2
        elif a in DPT_FLAG_OPTS:
            extra.append(a)
            i += 1
        elif a.startswith("-"):
            die(f"unknown option: {a}")
        else:
            if not in_apk:
                in_apk = a
            else:
                die(f"unexpected argument: {a}")
            i += 1
    if not in_apk or not os.path.isfile(in_apk):
        die(f"File not found: {in_apk}")
    if not out_apk:
        out_apk = default_out(in_apk, "dpt")
    require_tools("dpt-shell")
    if not tool_dpt_shell(in_apk, out_apk, extra, own_key=not no_sign):
        return 1
    if no_sign:
        return 0
    require_tools("apksigner", "keytool")
    return 0 if sign_apk(out_apk) else 1


def cli_hbc(args):
    if len(args) < 3:
        die("usage: apkpatcher hbc <disasm|asm> <in> <out>")
    op, inp, out = args[0], args[1], args[2]
    if op not in ("disasm", "asm"):
        die("hbc operation must be disasm or asm")
    require_tools("hbctool")
    return 0 if tool_hbc(op, inp, out) else 1


COMMANDS = {
    "sign": cli_sign,
    "merge": cli_merge,
    "bypass": cli_bypass,
    "toast": cli_toast,
    "dialog": cli_dialog,
    "info": cli_info,
    "verify": cli_verify,
    "patch": cli_patch,
    "patches": cli_patches,
    "smali2regex": cli_smali2regex,
    "s2r": cli_smali2regex,
    "decode": cli_decode,
    "d": cli_decode,
    "compile": cli_compile,
    "c": cli_compile,
    "protect": cli_protect,
    "p": cli_protect,
    "dex2c": cli_dex2c,
    "dpt-shell": cli_dpt_shell,
    "dpt": cli_dpt_shell,
    "hbc": cli_hbc,
}


def cli_main(argv):
    cmd = argv[1]
    args = argv[2:]
    if cmd in ("help", "-h", "--help"):
        usage()
        return 0
    if cmd in ("version", "-v", "--version"):
        print(f"APKpatcher {core.VERSION}")
        return 0
    fn = COMMANDS.get(cmd)
    if not fn:
        usage()
        return 1
    rc = fn(args)
    return int(rc) if rc is not None else 0


def main(argv=None):
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    args = sys.argv[1:] if argv is None else list(argv)
    try:
        if not args:
            from . import menu
            return menu.menu_main()
        return cli_main(["apkpatcher"] + args)
    except KeyboardInterrupt:
        print()
        warn("Interrupted")
        return 130
    except BrokenPipeError:
        return 141
    except OSError as e:
        print()
        warn(f"Error: {e}")
        return 1
