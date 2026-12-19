# core.py — logging, process helpers, APK operations and patch pipelines.
import atexit
import base64
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import colorama
from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text
from termcolor import colored

from . import __version__ as VERSION

colorama.just_fix_windows_console()


def paint(text, color=None, bold=False):
    if not color and not bold:
        return str(text)
    return colored(str(text), color, attrs=["bold"] if bold else None)


LAST_ERROR = ""


DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
RULES_FILE = os.environ.get("APKPATCHER_RULES", os.path.join(DATA_DIR, "rules.json"))


def _data_home():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "apkpatcher")


KEYSTORE = os.environ.get("APKPATCHER_KEYSTORE", os.path.join(_data_home(), "apkpatcher.keystore"))
TMP = tempfile.mkdtemp(prefix="apkpatcher.")
atexit.register(shutil.rmtree, TMP, ignore_errors=True)

KEY_ALIAS = "apkpatcher"
KEY_PASS = "apkpatcher"


# ---------------------------------------------------------------- logging

def step(msg):
    print(f"{paint('[*]', 'yellow', True)} {paint(msg, None, True)}", flush=True)


def ok(msg):
    print(f"{paint('[+]', 'green', True)} {msg}", flush=True)


def warn(msg):
    print(f"{paint('[!]', 'red', True)} {paint(msg, None, True)}", flush=True)


def die(msg):
    warn(msg)
    raise SystemExit(1)


def ask(prompt):
    """Read one line; return None on EOF."""
    try:
        return input(paint(prompt, "cyan", True))
    except EOFError:
        return None


def valid_hex(value):
    return bool(re.fullmatch(r"[0-9A-Fa-f]{6}", value or ""))


# ------------------------------------------------------------ process utils

def require_tools(*names):
    missing = [t for t in names if not shutil.which(t)]
    if missing:
        die("Missing tools: " + " ".join(missing) + " (install from the TermuxVoid repo)")


def guard_output(inp, out):
    if not out:
        die("Output path cannot be empty")
    in_abs = os.path.realpath(inp)
    out_abs = os.path.realpath(out)
    unsafe = {"/", os.path.realpath(os.path.expanduser("~"))}
    prefix = os.environ.get("PREFIX")
    if prefix:
        unsafe.add(os.path.realpath(prefix))
    if out_abs in unsafe:
        die(f"Refusing unsafe output path: {out}")
    if in_abs == out_abs:
        die(f"Output path must differ from input: {out}")


def spinner(proc):
    if not sys.stderr.isatty():
        return
    spin = "|/-\\"
    i = 0
    try:
        while proc.poll() is None:
            sys.stderr.write(f"\r{paint(f'[{spin[i]}]', 'yellow', True)} Processing...")
            sys.stderr.flush()
            i = (i + 1) % 4
            time.sleep(0.1)
        sys.stderr.write("\r" + " " * 30 + "\r")
        sys.stderr.flush()
    except OSError:
        pass


def run_bg(argv):
    """Run quiet with spinner, capture stderr tail into LAST_ERROR."""
    global LAST_ERROR
    fd, err_path = tempfile.mkstemp(prefix="run.", dir=TMP)
    os.close(fd)
    try:
        with open(err_path, "wb") as errf:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=errf)
            try:
                spinner(proc)
                rc = proc.wait()
            except KeyboardInterrupt:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise
        try:
            size = os.path.getsize(err_path)
        except OSError:
            size = 0
        if rc != 0 and size:
            with open(err_path, "rb") as f:
                data = f.read().decode("utf-8", "replace")
            LAST_ERROR = " ".join(data.splitlines()).replace("\n", " ")[:300]
        else:
            LAST_ERROR = ""
        return rc
    except OSError as e:
        LAST_ERROR = str(e)[:300]
        return 127
    finally:
        try:
            os.unlink(err_path)
        except OSError:
            pass


def err_suffix():
    return f": {LAST_ERROR}" if LAST_ERROR else ""


# ---------------------------------------------------------------- metadata

def load_apk_info(apk):
    info = {"package": "", "VersionCode": "", "VersionName": "", "AppName": "", "activity-main": ""}
    try:
        out = subprocess.run(
            ["apkeditor", "info", "-i", apk],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ).stdout.decode("utf-8", "replace")
    except OSError:
        return info
    for line in out.splitlines():
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        if val.startswith('"'):
            val = val[1:]
        if val.endswith('"'):
            val = val[:-1]
        if key in info:
            info[key] = val
    return info


def manifest_launcher(xml_path):
    """Launcher activity from decoded AndroidManifest.xml, alias-resolved."""
    try:
        with open(xml_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""

    state = {"inblock": False, "header": False, "name": "", "target": "", "main": False, "launcher": False}

    def flush():
        if state["inblock"] and state["main"] and state["launcher"]:
            picked = state["target"] or state["name"]
            if picked:
                return picked
        state["inblock"] = False
        return None

    activity_rx = re.compile(r"activity([ -]|>)")
    name_rx = re.compile(r'android:name="([^"]*)"')
    target_rx = re.compile(r'android:targetActivity="([^"]*)"')

    for line in lines:
        if activity_rx.search(line):
            got = flush()
            if got:
                return got
            state.update(inblock=True, header=True, name="", target="", main=False, launcher=False)
        if state["inblock"]:
            if state["header"]:
                m = name_rx.search(line)
                if m:
                    state["name"] = m.group(1)
                m = target_rx.search(line)
                if m:
                    state["target"] = m.group(1)
                if ">" in line:
                    state["header"] = False
            if "android.intent.action.MAIN" in line:
                state["main"] = True
            if "android.intent.category.LAUNCHER" in line:
                state["launcher"] = True
            if "</activity" in line:
                got = flush()
                if got:
                    return got

    if not state["inblock"]:
        return ""
    return flush() or ""


# ------------------------------------------------------------ signing

def ensure_keystore():
    if os.path.isfile(KEYSTORE):
        return True
    step("Generating keystore")
    os.makedirs(os.path.dirname(KEYSTORE), exist_ok=True)
    run_bg([
        "keytool", "-genkey", "-v", "-keystore", KEYSTORE, "-alias", KEY_ALIAS,
        "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
        "-storepass", KEY_PASS, "-keypass", KEY_PASS,
        "-dname", "CN=apkpatcher, OU=apkpatcher, O=apkpatcher, L=Unknown, ST=Unknown, C=IN",
    ])
    if not os.path.isfile(KEYSTORE):
        warn(f"Failed to generate keystore{err_suffix()}")
        return False
    ok(f"Keystore created: {KEYSTORE}")
    return True


def sign_apk(in_apk, out_apk=None):
    if out_apk is None:
        base, _ = os.path.splitext(in_apk)
        out_apk = base + "_signed.apk"
    if not ensure_keystore():
        return False
    step(f"Signing {os.path.basename(out_apk)}")
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    run_bg([
        "apksigner", "sign", "--ks", KEYSTORE, "--ks-pass", f"pass:{KEY_PASS}",
        "--ks-key-alias", KEY_ALIAS, "--key-pass", f"pass:{KEY_PASS}",
        "--out", out_apk, in_apk,
    ])
    if not os.path.isfile(out_apk):
        warn(f"Failed to sign APK{err_suffix()}")
        return False
    ok(f"Signed: {out_apk}")
    return True


def verify_apk(apk):
    step(f"Verifying {os.path.basename(apk)}")
    try:
        return subprocess.run(["apksigner", "verify", "--print-certs", apk]).returncode
    except OSError as e:
        warn(f"Verification failed: {e}")
        return 1


# --------------------------------------------------------------- operations

def decode_apk(in_apk, out_dir):
    shutil.rmtree(out_dir, ignore_errors=True)
    run_bg(["apkeditor", "d", "-i", in_apk, "-o", out_dir])
    return os.path.isdir(out_dir)


def rebuild_apk(decoded_dir, out_apk):
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    run_bg(["apkeditor", "b", "-i", decoded_dir, "-o", out_apk])
    return os.path.isfile(out_apk)


def merge_apk(in_path, out_apk, native=""):
    guard_output(in_path, out_apk)
    args = ["apkeditor", "m", "-i", in_path, "-o", out_apk]
    if native:
        args += ["-extractNativeLibs", native]
    step(f"Merging {os.path.basename(in_path)}")
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    run_bg(args)
    if not os.path.isfile(out_apk):
        warn(f"Failed to merge APK{err_suffix()}")
        return False
    ok(f"Merged (unsigned): {out_apk}")
    return True


def bypass_apk(in_apk, out_apk):
    guard_output(in_apk, out_apk)
    step("Bypassing signature checks with qrylz")
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    run_bg(["qrylz", "-i", in_apk, "-o", out_apk])
    if not os.path.isfile(out_apk):
        warn(f"qrylz failed{err_suffix()}")
        return False
    ok(f"Patched (unsigned): {out_apk}")
    return True


def tool_decode(in_apk, out_dir):
    guard_output(in_apk, out_dir)
    if not decode_apk(in_apk, out_dir):
        warn(f"Decode failed{err_suffix()}")
        return False
    ok(f"Decoded: {out_dir}")
    return True


def tool_compile(in_dir, out_apk):
    guard_output(in_dir, out_apk)
    if not rebuild_apk(in_dir, out_apk):
        warn(f"Compile failed{err_suffix()}")
        return False
    ok(f"Compiled (unsigned): {out_apk}")
    return True


def tool_protect(in_apk, out_apk, extra=()):
    guard_output(in_apk, out_apk)
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    run_bg(["apkeditor", "p", "-i", in_apk, "-o", out_apk, *extra])
    if not os.path.isfile(out_apk):
        warn(f"Protect failed{err_suffix()}")
        return False
    ok(f"Protected (unsigned): {out_apk}")
    return True


def tool_dex2c(in_apk, out_apk, extra=()):
    guard_output(in_apk, out_apk)
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    step("Compiling methods to native with dex2c")
    run_bg(["dex2c", "-a", in_apk, "-o", out_apk, *extra])
    if not os.path.isfile(out_apk):
        warn(f"dex2c failed{err_suffix()}")
        return False
    ok(f"dex2c compiled (unsigned): {out_apk}")
    return True


def tool_dpt_shell(in_apk, out_apk, extra=(), own_key=False):
    guard_output(in_apk, out_apk)
    work = os.path.join(TMP, "dpt")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    extra = list(extra)
    if own_key and any(opt in extra for opt in ("-vs", "--verify-sign")) and not any(opt in extra for opt in ("-c", "--protect-config")):
        if not ensure_keystore():
            return False
        cfg = os.path.join(work, "dpt-config.json")
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({
                "shellPkgName": "<random>",
                "signature": {
                    "keystore": KEYSTORE,
                    "alias": KEY_ALIAS,
                    "storepass": KEY_PASS,
                    "keypass": KEY_PASS,
                },
            }, f)
        extra += ["-c", cfg]
    step("Protecting DEX with dpt-shell")
    run_bg(["dpt-shell", "-f", in_apk, "-o", work, "-x", *extra])
    candidates = sorted(glob.glob(os.path.join(work, "*_unsign.apk"))) or sorted(glob.glob(os.path.join(work, "*.apk")))
    if not candidates:
        warn(f"dpt-shell failed{err_suffix()}")
        return False
    try:
        os.unlink(out_apk)
    except OSError:
        pass
    try:
        shutil.move(candidates[0], out_apk)
    except OSError as e:
        warn(f"Failed to write dpt-shell output: {e}")
        return False
    ok(f"dpt-shell protected (unsigned): {out_apk}")
    return True


def tool_hbc(op, inp, out):
    guard_output(inp, out)
    if op == "disasm":
        if not os.path.isfile(inp):
            warn(f"File not found: {inp}")
            return False
        run_bg(["hbctool", "disasm", inp, out])
    elif op == "asm":
        if not os.path.isdir(inp):
            warn(f"Directory not found: {inp}")
            return False
        run_bg(["hbctool", "asm", inp, out])
    else:
        warn(f"Unknown hbc operation: {op}")
        return False
    if not os.path.exists(out):
        warn(f"hbctool {op} failed{err_suffix()}")
        return False
    ok(f"hbctool {op} done: {out}")
    return True


# ------------------------------------------------------------- smali splicing

def smali_escape(text):
    s = text.replace("\\", "\\\\")
    s = s.replace('"', '\\"')
    s = s.replace("\n", "\\n")
    s = s.replace("\r", "")
    return s


def find_smali(decoded, activity):
    rel = activity.replace(".", "/") + ".smali"
    for top in sorted(glob.glob(os.path.join(decoded, "smali*"))):
        if not os.path.isdir(top):
            continue
        for root, dirs, files in os.walk(top):
            dirs.sort()
            if os.path.basename(rel) in files and os.path.join(root, os.path.basename(rel)).endswith(rel):
                return os.path.join(root, os.path.basename(rel))
    return ""


_PAYLOAD_STD = '''    const/4 v0, 0x1

    const-string v1, "@MSG@"

    invoke-static {p0, v1, v0}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;

    move-result-object v0

    invoke-virtual {v0}, Landroid/widget/Toast;->show()V
'''

_PAYLOAD_COLOR = '''    const-string v0, "<b><font color='#@HEX@'>@MSG@</font></b>"

    invoke-static {v0}, Landroid/text/Html;->fromHtml(Ljava/lang/String;)Landroid/text/Spanned;

    move-result-object v0

    const/4 v1, 0x1

    invoke-static {p0, v0, v1}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;

    move-result-object v2

    invoke-virtual {v2}, Landroid/widget/Toast;->show()V
'''

_PAYLOAD_B64 = '''    const-string v1, "@B64@"

    const/4 v0, 0x0

    invoke-static {v1, v0}, Landroid/util/Base64;->decode(Ljava/lang/String;I)[B

    move-result-object v0

    new-instance v1, Ljava/lang/String;

    invoke-direct {v1, v0}, Ljava/lang/String;-><init>([B)V

    const/4 v0, 0x1

    invoke-static {p0, v1, v0}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;

    move-result-object v0

    invoke-virtual {v0}, Landroid/widget/Toast;->show()V
'''

_PAYLOAD_DIALOG = '''    new-instance v0, Landroid/app/AlertDialog$Builder;

    invoke-direct {v0, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V

    const-string v1, "@TITLE@"

    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;

    move-result-object v0

    const-string v1, "@MSG@"

    invoke-virtual {v0, v1}, Landroid/app/AlertDialog$Builder;->setMessage(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;

    move-result-object v0

    const-string v1, "@BTN@"

    const/4 v2, 0x0

    invoke-virtual {v0, v1, v2}, Landroid/app/AlertDialog$Builder;->setPositiveButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;

    move-result-object v0

    invoke-virtual {v0}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;
'''


def payload_standard_toast(msg):
    return _PAYLOAD_STD.replace("@MSG@", smali_escape(msg))


def payload_colored_toast(msg, hex_color):
    return _PAYLOAD_COLOR.replace("@HEX@", hex_color).replace("@MSG@", smali_escape(msg))


def payload_base64_toast(msg):
    b64 = base64.b64encode(msg.encode("utf-8")).decode("ascii")
    return _PAYLOAD_B64.replace("@B64@", b64)


def payload_dialog(title, msg, button):
    return (_PAYLOAD_DIALOG.replace("@TITLE@", smali_escape(title))
            .replace("@MSG@", smali_escape(msg))
            .replace("@BTN@", smali_escape(button)))


def _emit_method(block, payload_lines, need):
    if any("apkpatcher:begin" in line for line in block):
        return list(block)
    loc_idx = reg_idx = sup_idx = None
    for idx, line in enumerate(block):
        if re.match(r"^[ \t]*\.locals[ \t]+[0-9]+", line):
            loc_idx = idx
        if re.match(r"^[ \t]*\.registers[ \t]+[0-9]+", line):
            reg_idx = idx
        if sup_idx is None and "invoke-super" in line and re.search(r"onCreate\(Landroid/os/Bundle;\)V", line):
            sup_idx = idx
    block = list(block)
    if loc_idx is not None:
        val = int(re.search(r"\.locals[ \t]+([0-9]+)", block[loc_idx]).group(1))
        if val < need:
            block[loc_idx] = f"    .locals {need}"
    if reg_idx is not None:
        val = int(re.search(r"\.registers[ \t]+([0-9]+)", block[reg_idx]).group(1))
        if val < need + 2:
            block[reg_idx] = f"    .registers {need + 2}"
    anchor = sup_idx if sup_idx is not None else (loc_idx if loc_idx is not None else reg_idx)
    if anchor is None:
        return None
    return (block[:anchor + 1]
            + ["    # apkpatcher:begin"]
            + list(payload_lines)
            + ["    # apkpatcher:end"]
            + block[anchor + 1:])


def splice_smali(text, payload_text, need):
    """Insert payload into onCreate; return new text or None when no anchor."""
    lines = text.splitlines()
    payload_lines = payload_text.splitlines()
    out = []
    i = 0
    handled = False
    while i < len(lines):
        line = lines[i]
        if line.startswith(".method") and "onCreate(Landroid/os/Bundle;)V" in line:
            block = [line]
            i += 1
            while i < len(lines) and not lines[i].startswith(".end method"):
                block.append(lines[i])
                i += 1
            if i < len(lines):
                block.append(lines[i])
                i += 1
            rendered = _emit_method(block, payload_lines, need)
            if rendered is None:
                out.extend(block)
            else:
                out.extend(rendered)
                handled = True
        else:
            out.append(line)
            i += 1
    if not handled:
        return None
    return "\n".join(out) + "\n"


def inject_into_apk(in_apk, out_apk, payload_text, need):
    guard_output(in_apk, out_apk)
    work = os.path.join(TMP, "decode")
    shutil.rmtree(work, ignore_errors=True)
    step(f"Decompiling {os.path.basename(in_apk)}")
    if not decode_apk(in_apk, work):
        shutil.rmtree(work, ignore_errors=True)
        warn(f"Failed to decompile APK{err_suffix()}")
        return False
    try:
        info = load_apk_info(in_apk)
        activity = info.get("activity-main", "")
        smali = find_smali(work, activity) if activity else ""
        if not smali:
            activity = manifest_launcher(os.path.join(work, "AndroidManifest.xml"))
            smali = find_smali(work, activity) if activity else ""
        if not activity or not smali:
            warn("Could not locate launcher activity smali")
            return False
        ok(f"Launcher activity: {activity}")
        ok(f"Smali file: {os.path.relpath(smali, work)}")
        try:
            with open(smali, "r", encoding="utf-8", errors="surrogateescape") as f:
                text = f.read()
        except OSError as e:
            warn(f"Failed to read launcher smali: {e}")
            return False
        new_text = splice_smali(text, payload_text, need)
        if new_text is None:
            warn("Failed to inject payload (onCreate not found in launcher activity)")
            return False
        tmp = smali + ".apkpatcher.tmp"
        try:
            with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write(new_text)
            os.replace(tmp, smali)
        except OSError as e:
            warn(f"Failed to write launcher smali: {e}")
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False
        ok("Payload injected")
        if not rebuild_apk(work, out_apk):
            warn(f"Failed to rebuild APK{err_suffix()}")
            return False
        ok(f"Rebuilt (unsigned): {out_apk}")
        return True
    finally:
        shutil.rmtree(work, ignore_errors=True)


def toast_pipeline(in_apk, out_apk, msg, kind, hex_color="FFFFFF"):
    if kind == "color":
        payload, need = payload_colored_toast(msg, hex_color), 3
    elif kind == "b64":
        payload, need = payload_base64_toast(msg), 2
    else:
        payload, need = payload_standard_toast(msg), 2
    return inject_into_apk(in_apk, out_apk, payload, need)


def dialog_pipeline(in_apk, out_apk, title, msg, button):
    return inject_into_apk(in_apk, out_apk, payload_dialog(title, msg, button), 3)


# ------------------------------------------------------------- patch pipeline

def list_presets(query="", numbered=False):
    from . import patch_rules
    entries = patch_rules.list_entries(RULES_FILE, query)
    console = Console()
    groups = []
    for entry in entries:
        if not groups or groups[-1][0] != entry["group"]:
            groups.append((entry["group"], []))
        groups[-1][1].append(entry)
    idx = 1
    for group, group_entries in groups:
        table = Table(box=box.SIMPLE, show_header=True, header_style="bold cyan",
                      pad_edge=False, expand=False)
        if numbered:
            table.add_column("#", justify="right", style="bold yellow", no_wrap=True)
        table.add_column("Preset", style="green", no_wrap=True)
        table.add_column("Rules", justify="right", style="grey50", no_wrap=True)
        table.add_column("Description")
        for entry in group_entries:
            row = []
            if numbered:
                row.append(str(idx))
            desc = Text(entry["label"])
            if entry["note"]:
                desc.append("\n" + entry["note"], style="yellow")
            row += [entry["id"], str(entry["count"]), desc]
            table.add_row(*row)
            idx += 1
        console.print(Text(group, style="bold cyan"))
        console.print(table)
        console.print()
    return entries


def patch_pipeline(in_apk, out_apk, preset_names):
    guard_output(in_apk, out_apk)
    from . import patch_rules
    work = os.path.join(TMP, "patch")
    shutil.rmtree(work, ignore_errors=True)
    step(f"Decompiling {os.path.basename(in_apk)}")
    if not decode_apk(in_apk, work):
        shutil.rmtree(work, ignore_errors=True)
        warn(f"Failed to decompile APK{err_suffix()}")
        return False
    try:
        step("Applying presets: " + " ".join(preset_names))
        rc = patch_rules.apply_rules(RULES_FILE, work, preset_names)
        if rc != 0:
            warn("Preset application failed")
            return False
        if not rebuild_apk(work, out_apk):
            warn(f"Failed to rebuild APK{err_suffix()}")
            return False
        ok(f"Rebuilt (unsigned): {out_apk}")
        return True
    finally:
        shutil.rmtree(work, ignore_errors=True)


def default_out(in_apk, suffix):
    base, _ = os.path.splitext(os.path.basename(in_apk))
    return os.path.join(os.path.dirname(in_apk), f"{base}_{suffix}.apk")
