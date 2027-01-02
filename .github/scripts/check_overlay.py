#!/usr/bin/env python3
"""Check ebuild syntax, metadata XML and coverage of versioned distfiles."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

from update_ebuilds import ROOT, PACKAGES, distfile


def check_overlay(root):
    errors = []
    for metadata in sorted(root.glob('*/*/metadata.xml')):
        try:
            tree = ET.parse(metadata)
            for email in tree.findall('./maintainer/email'):
                if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email.text or ''):
                    errors.append(f'{metadata.relative_to(root)}: invalid maintainer email')
        except ET.ParseError as exc:
            errors.append(f'{metadata.relative_to(root)}: {exc}')
    for directory in sorted({path.parent for path in root.glob('*/*/*.ebuild')}):
        name = directory.name
        entries = {}
        manifest = directory / 'Manifest'
        if manifest.exists():
            for line in manifest.read_text().splitlines():
                fields = line.split()
                if not fields or fields[0] != 'DIST':
                    continue
                if (len(fields) != 7 or not fields[2].isdigit()
                        or int(fields[2]) <= 0 or fields[3] != 'BLAKE2B'
                        or fields[5] != 'SHA512'
                        or not re.fullmatch(r'[0-9a-f]{128}', fields[4])
                        or not re.fullmatch(r'[0-9a-f]{128}', fields[6])):
                    errors.append(f'{manifest.relative_to(root)}: malformed DIST entry: {line}')
                    continue
                if fields[1] in entries:
                    errors.append(f'{manifest.relative_to(root)}: duplicate DIST entry: {fields[1]}')
                entries[fields[1]] = line
        for ebuild in sorted(directory.glob(f'{name}-*.ebuild')):
            result = subprocess.run(['bash', '-n', str(ebuild)], capture_output=True, text=True)
            if result.returncode:
                errors.append(f'{ebuild.relative_to(root)}: {result.stderr.strip()}')
            version = ebuild.name[len(name) + 1:-len('.ebuild')]
            version = re.sub(r'-r[0-9]+$', '', version)
            if version == '9999':
                continue
            filename = distfile(name, version) if name in PACKAGES else None
            if filename and filename not in entries:
                errors.append(f'{ebuild.relative_to(root)}: missing DIST {filename} in Manifest')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    errors = check_overlay(args.root)
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print('Ebuild syntax, metadata XML and versioned Manifest coverage: OK')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(main())
