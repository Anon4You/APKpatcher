#!/usr/bin/env python3
"""Convert smali text into a regex, turning register tokens into capture groups.

usage: smali2regex.py [--mode both|v|p] [file]   (reads stdin without a file)
"""
import re
import sys

MODES = {'v': r'(v\d{1,3})', 'p': r'(p\d{1,3})', 'both': r'([pv]\d{1,3})'}
REG = re.compile(r'(?<!\w)[vp]\d{1,3}(?!\w)')
META = set(r'\.^$*+?{}[]|()')


def convert(text, mode='both'):
    token = MODES[mode]
    out = ['(']
    pos = 0
    for m in REG.finditer(text):
        for ch in text[pos:m.start()]:
            out.append('\\' + ch if ch in META else ch)
        out.append(token)
        pos = m.end()
    for ch in text[pos:]:
        out.append('\\' + ch if ch in META else ch)
    out.append(')')
    return ''.join(out)


def main(argv):
    mode = 'both'
    path = None
    i = 1
    while i < len(argv):
        if argv[i] == '--mode':
            if i + 1 >= len(argv) or argv[i + 1] not in MODES:
                print('usage: smali2regex.py [--mode both|v|p] [file]', file=sys.stderr)
                return 2
            mode = argv[i + 1]
            i += 2
        elif argv[i] in ('-h', '--help'):
            print(__doc__.strip())
            return 0
        elif argv[i].startswith('-') and argv[i] != '-':
            print(f"[!] unknown option: {argv[i]}", file=sys.stderr)
            return 2
        else:
            path = argv[i]
            i += 1
    try:
        if path and path != '-':
            with open(path, encoding='utf-8') as f:
                text = f.read()
        else:
            text = sys.stdin.read()
    except OSError as e:
        print(f"[!] {e}", file=sys.stderr)
        return 1
    text = text.rstrip('\r\n')
    print(convert(text, mode))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(130)
