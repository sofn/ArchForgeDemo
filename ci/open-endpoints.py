#!/usr/bin/env python3
"""Fails when the admin backend has a write endpoint that needs a login but no permission, unless it is listed in
the reviewed file.

The public accounts of the demo are shared by everyone. A role limits what they can do, but only where an endpoint
asks for a permission. An endpoint that asks for nothing more than a login is open to every visitor, so a person
decides, once, whether that is acceptable (or blocks it in caddy/Caddyfile) and lists it.

usage: open-endpoints.py <ArchForge checkout> <reviewed list>

shortcut: reads annotations with regular expressions, not a Java parser. It relies on the blank line the code
style puts between class members, and it misses an endpoint mapped with @RequestMapping(method = ...). Replace it
with a parser if the product starts to use either differently.
"""
import pathlib
import re
import sys

MAPPING = re.compile(r'@(Post|Put|Delete|Patch)Mapping(?:\(\s*(?:value\s*=\s*)?"([^"]*)")?')
GUARD = re.compile(r'@SaCheck(Permission|Role)\b')


def open_writes(root):
    found = set()
    for path in pathlib.Path(root).rglob('*.java'):
        parts = set(path.parts)
        if 'main' not in parts or parts & {'build', 'archforge-codegen-golden'}:
            continue
        source = path.read_text(encoding='utf-8')
        if '@RestController' not in source:
            continue
        head = source.split(' class ', 1)[0]
        base = re.search(r'@RequestMapping\(\s*(?:value\s*=\s*)?"([^"]*)"', head)
        base = base.group(1) if base else ''
        if not base.startswith('/admin') or GUARD.search(head):
            continue
        # one class member per chunk: its comment, its annotations (which may span lines) and its first lines
        for member in re.split(r'\n[ \t]*\n', source):
            mapping = MAPPING.search(member)
            if mapping and not GUARD.search(member):
                found.add(f'{mapping.group(1).upper()} {base}{mapping.group(2) or ""}')
    return found


def main():
    root, reviewed_file = sys.argv[1], sys.argv[2]
    reviewed = {line.split('#', 1)[0].strip() for line in open(reviewed_file, encoding='utf-8')} - {''}
    found = open_writes(root)
    # self-check: signing in can never ask for a permission, so a scan that works always finds it
    assert 'POST /admin/auth/login' in found, 'the scan no longer finds the login endpoint'
    for endpoint in sorted(found - reviewed):
        print(f'NOT REVIEWED: {endpoint}')
    for endpoint in sorted(reviewed - found):
        print(f'no longer in the product (remove it from {reviewed_file}): {endpoint}')
    print(f'{len(found)} write endpoints need a login but no permission; {len(found - reviewed)} not reviewed')
    return 1 if found - reviewed else 0


if __name__ == '__main__':
    sys.exit(main())
