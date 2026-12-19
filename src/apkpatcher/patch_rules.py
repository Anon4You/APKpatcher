#!/usr/bin/env python3
"""Apply smali/manifest regex presets to a decoded APK tree.

usage:
  patch_rules.py list <rules.json> [query]
  patch_rules.py apply <rules.json> <decoded_dir> <preset> [preset...]
"""
import glob
import json
import os
import re
import sys

import colorama
from termcolor import colored
from tqdm import tqdm

colorama.just_fix_windows_console()


def load_rules(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except OSError as e:
        raise ValueError(f"cannot read rules file: {e}") from e
    except (json.JSONDecodeError, ValueError) as e:
        raise ValueError(f"invalid rules JSON: {e}") from e


def list_entries(rules_path, query=''):
    data = load_rules(rules_path)
    q = query.lower()
    out = []
    for p in data['presets']:
        hay = ' '.join((p['id'], p.get('label', ''), p.get('group', ''), p.get('note', ''))).lower()
        if q and q not in hay:
            continue
        out.append({
            'id': p['id'],
            'group': p.get('group', 'Other'),
            'count': len(p['rules']),
            'label': p.get('label', ''),
            'note': p.get('note', ''),
        })
    return out


def check_names(rules_path, names):
    """Return (missing, available_ids)."""
    data = load_rules(rules_path)
    missing = []
    for name in names:
        if find_preset(data, name) is None:
            missing.append(name)
    return missing, [p['id'] for p in data['presets']]


def unescape(template):
    out = []
    i = 0
    while i < len(template):
        c = template[i]
        if c == '\\' and i + 1 < len(template):
            n = template[i + 1]
            if n == 'n':
                out.append('\n')
            elif n == 't':
                out.append('\t')
            elif n == 'r':
                out.append('\r')
            else:
                out.append(n)
            i += 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def make_repl(template):
    def repl(m):
        out = []
        i = 0
        while i < len(template):
            c = template[i]
            if c == '$':
                j = i + 1
                while j < len(template) and template[j].isdigit():
                    j += 1
                if j > i + 1:
                    g = int(template[i + 1:j])
                    out.append(m.group(g) if g <= m.re.groups and m.group(g) is not None else '')
                    i = j
                    continue
            out.append(c)
            i += 1
        return ''.join(out)
    return repl


def find_preset(data, name):
    key = name.lower()
    for p in data['presets']:
        if p['id'].lower() == key or p.get('label', '').lower() == key:
            return p
    return None


def resolve_selection(entries, raw):
    """Map a number/id selection string to preset ids.

    Returns (preset_ids, unknown_tokens) preserving order and de-duplicating.
    """
    by_id = {e['id'].lower(): e['id'] for e in entries}
    by_num = {str(i + 1): e['id'] for i, e in enumerate(entries)}
    chosen, bad, seen = [], [], set()
    for token in raw.replace(',', ' ').split():
        key = token.lower()
        pid = by_num.get(key) or by_id.get(key)
        if not pid:
            bad.append(token)
            continue
        if pid not in seen:
            seen.add(pid)
            chosen.append(pid)
    return chosen, bad


def collect_files(decoded):
    files = []
    for top in sorted(glob.glob(os.path.join(decoded, 'smali*'))):
        if not os.path.isdir(top):
            continue
        for root, dirs, names in os.walk(top):
            dirs.sort()
            for name in sorted(names):
                if name.endswith('.smali'):
                    files.append(os.path.join(root, name))
    files.sort()
    manifest = os.path.join(decoded, 'AndroidManifest.xml')
    if os.path.isfile(manifest):
        try:
            with open(manifest, 'rb') as f:
                head = f.read(256)
            if b'<manifest' in head or b'<?xml' in head:
                files.append(manifest)
        except OSError:
            pass
    return files


def cmd_list(rules_path, query=''):
    for p in list_entries(rules_path, query):
        print('\t'.join((p['id'], p['group'], str(p['count']), p['label'], p['note'])))
    return 0


def apply_rules(rules_path, decoded, names):
    if not os.path.isdir(decoded):
        print(f"[!] decoded directory not found: {decoded}", file=sys.stderr)
        return 1
    data = load_rules(rules_path)
    chosen = []
    for name in names:
        p = find_preset(data, name)
        if not p:
            print(f"[!] unknown preset: {name}", file=sys.stderr)
            print("available: " + ", ".join(x['id'] for x in data['presets']), file=sys.stderr)
            return 2
        chosen.append(p)

    files = collect_files(decoded)
    if not files:
        print(f"[!] no smali/manifest files under {decoded}", file=sys.stderr)
        return 1

    total_repl = 0
    total_files = 0
    write_failures = 0
    show_bar = sys.stderr.isatty()
    for p in chosen:
        compiled = []
        for rule in p['rules']:
            try:
                compiled.append((re.compile(rule['search']), unescape(rule['replace'])))
            except re.error as e:
                print(f"{colored('[!]', 'red', attrs=['bold'])} {p['id']}: invalid regex: {e}", file=sys.stderr)
                return 2
        p_repl = 0
        p_files = 0
        bar = tqdm(
            files, desc=f"Applying {p['id']}", unit="file", leave=False,
            disable=not show_bar, dynamic_ncols=True, mininterval=0.1,
        )
        try:
            for path in bar:
                try:
                    with open(path, 'rb') as f:
                        raw = f.read()
                    text = orig = raw.decode('utf-8', 'surrogateescape')
                except OSError:
                    continue
                if path == os.path.join(decoded, 'AndroidManifest.xml'):
                    text = text.replace('\r\n', '\n')
                file_repl = 0
                for rx, template in compiled:
                    text, n = rx.subn(make_repl(template), text)
                    file_repl += n
                p_repl += file_repl
                if file_repl and text != orig:
                    tmp = path + '.apkpatcher.tmp'
                    try:
                        with open(tmp, 'wb') as f:
                            f.write(text.encode('utf-8', 'surrogateescape'))
                        os.replace(tmp, path)
                    except OSError as e:
                        write_failures += 1
                        try:
                            os.unlink(tmp)
                        except OSError:
                            pass
                        print(f"{colored('[!]', 'red', attrs=['bold'])} cannot write {path}: {e}", file=sys.stderr)
                        continue
                    p_files += 1
        finally:
            bar.close()
        note = f"  (note: {p['note']})" if p.get('note') else ''
        print(f"{colored('[+]', 'green', attrs=['bold'])} {p['id']}: {p_repl} replacements in {p_files} files{note}")
        if p_repl == 0:
            print(f"{colored('[!]', 'red', attrs=['bold'])} {p['id']}: no matches")
        total_repl += p_repl
        total_files += p_files
    print(f"{colored('[+]', 'green', attrs=['bold'])} total: {total_repl} replacements across {len(files)} files")
    if write_failures:
        print(f"{colored('[!]', 'red', attrs=['bold'])} {write_failures} file(s) could not be written", file=sys.stderr)
        return 1
    return 0


# Backwards-compatible alias used by old callers.
cmd_apply = apply_rules


def main(argv):
    if len(argv) < 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == 'list':
        return cmd_list(argv[2], argv[3] if len(argv) > 3 else '')
    if cmd == 'apply':
        if len(argv) < 5:
            print(__doc__.strip(), file=sys.stderr)
            return 2
        return apply_rules(argv[2], argv[3], argv[4:])
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(130)
    except ValueError as e:
        print(f"[!] {e}", file=sys.stderr)
        sys.exit(1)
