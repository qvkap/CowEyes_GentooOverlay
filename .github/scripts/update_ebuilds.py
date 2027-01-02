#!/usr/bin/env python3
"""Check upstream releases; only --apply writes recipes and manifests."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = {
    'ayugram-desktop': ('net-im', 'AyuGram/AyuGramDesktop', 'v', 'ayugram'),
    'elyprismlauncher': ('games-action', 'ElyPrismLauncher/Launcher', '', 'asset'),
    'opencode': ('dev-util', 'anomalyco/opencode', 'v', 'archive'),
    'vesktop': ('net-im', 'Vencord/Vesktop', 'v', 'archive'),
    'thorium-browser': ('www-client', 'Alex313031/Thorium', 'M', 'deb'),
}


class UpdateError(Exception):
    pass


def version_key(version):
    # These stable tags use dotted numeric versions. Reject incompatible tags
    # instead of silently creating invalid ebuild names or paths.
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', version):
        raise UpdateError(f'Unsupported release version: {version!r}')
    parts = [int(part) for part in version.split('.')]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def request(request_obj, consume):
    for attempt in range(4):
        try:
            with urlopen(request_obj, timeout=60) as response:
                return consume(response)
        except HTTPError as exc:
            with exc:
                message = exc.read(4096).decode('utf-8', errors='replace')
            retryable = exc.code in (429, 500, 502, 503, 504) or (
                exc.code == 403 and exc.headers.get('X-RateLimit-Remaining') == '0'
            )
            if not retryable or attempt == 3:
                raise UpdateError(f'HTTP {exc.code} for {request_obj.full_url}: {message}') from exc
        except (URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            if attempt == 3:
                raise UpdateError(f'Download failed for {request_obj.full_url}: {exc}') from exc
        time.sleep(2 ** attempt)
    raise AssertionError('unreachable')


def github_json(path):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'CowEyes-release-updater'}
    token = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    try:
        return request(Request(f'https://api.github.com/{path}', headers=headers), json.load)
    except (ValueError, UnicodeError) as exc:
        raise UpdateError(f'Invalid JSON from GitHub API: {path}') from exc


def release_version(release, prefix):
    if not isinstance(release, dict) or not isinstance(release.get('tag_name'), str):
        raise UpdateError(f'Expected a release object, got: {release!r}')
    if release.get('draft') or release.get('prerelease'):
        raise UpdateError('Expected a published stable release')
    tag = release['tag_name']
    if not tag.startswith(prefix):
        raise UpdateError(f'Unsupported release tag: {tag!r}')
    version = tag[len(prefix):]
    version_key(version)
    return version


def release_asset(release, filename):
    assets = release.get('assets')
    if not isinstance(assets, list) or any(not isinstance(asset, dict) for asset in assets):
        raise UpdateError('Expected a release assets array')
    for asset in assets:
        if asset.get('name') == filename:
            url = asset.get('browser_download_url')
            if not isinstance(url, str) or not url.startswith('https://github.com/'):
                raise UpdateError(f'Invalid asset URL for {filename}')
            return url
    raise UpdateError(f'Release asset not found: {filename}')


def latest_release(name):
    _, repo, prefix, mode = PACKAGES[name]
    endpoint = f'repos/{repo}/releases'
    payload = github_json(endpoint + ('?per_page=50' if mode == 'deb' else '/latest'))
    if mode != 'deb':
        release_version(payload, prefix)
        return payload
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise UpdateError(f'Expected a releases array from {repo}, got: {payload!r}')
    for release in payload:
        if release.get('draft') or release.get('prerelease'):
            continue
        version = release_version(release, prefix)
        assets = release.get('assets')
        if not isinstance(assets, list) or any(not isinstance(asset, dict) for asset in assets):
            raise UpdateError('Expected a release assets array')
        if any(asset.get('name') == f'thorium-browser_{version}_AVX2.deb' for asset in assets):
            return release
    raise UpdateError('No stable Thorium release with the expected AVX2 deb asset')


def distfile(name, version):
    mode = PACKAGES[name][3]
    if mode == 'ayugram':
        # Earlier recipes fetch git submodules rather than release archives.
        if version_key(version) < version_key('7.6.0'):
            return None
        return f'AyuGramDesktop-{version}-full.tar.gz'
    suffix = '-AVX2.deb' if mode == 'deb' else '.tar.gz'
    return f'{name}-{version}{suffix}'


def manifest_entry(url, filename):
    def consume(response):
        size = 0
        signature = b''
        blake2b, sha512 = hashlib.blake2b(), hashlib.sha512()
        while block := response.read(1024 * 1024):
            signature = (signature + block[:8])[:8]
            size += len(block)
            blake2b.update(block)
            sha512.update(block)
        expected = b'!<arch>\n' if filename.endswith('.deb') else b'\x1f\x8b'
        if not signature.startswith(expected):
            raise UpdateError(f'Invalid archive for {filename}; refusing to hash an error page')
        length = response.headers.get('Content-Length')
        if length is not None and size != int(length):
            raise UpdateError(f'Incomplete download of {filename}: {size}/{length} bytes')
        return f'DIST {filename} {size} BLAKE2B {blake2b.hexdigest()} SHA512 {sha512.hexdigest()}'

    # Do not send API credentials to asset/archive redirect hosts.
    return request(Request(url, headers={'User-Agent': 'CowEyes-release-updater'}), consume)


def merge_manifest(text, entry):
    filename = entry.split()[1]
    lines = [line for line in text.splitlines() if line.split()[:2] != ['DIST', filename]]
    lines.append(entry)
    return '\n'.join(sorted(lines)) + '\n'


def atomic_write(path, text):
    temporary = path.with_name(path.name + '.tmp')
    try:
        temporary.write_text(text)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def update_package(root, name, apply=False):
    category, repo, prefix, mode = PACKAGES[name]
    release = latest_release(name)
    version = release_version(release, prefix)
    directory = root / category / name
    target = directory / f'{name}-{version}.ebuild'
    candidates = []
    for path in directory.glob(f'{name}-*.ebuild'):
        previous = path.name[len(name) + 1:-len('.ebuild')]
        match = re.fullmatch(r'([0-9]+(?:\.[0-9]+)*)(?:-r([0-9]+))?', previous)
        if match and match[1] != '9999':
            candidates.append((version_key(match[1]), int(match[2] or 0), path))
    if not candidates:
        raise UpdateError(f'No versioned recipe to copy for {name}')
    key, _, previous = max(candidates)
    if target.exists() or version_key(version) <= key:
        return f'{name}: upstream {version}, no newer version to add'
    recipe = previous.read_text()
    check = subprocess.run(['bash', '-n'], input=recipe, text=True, capture_output=True)
    if check.returncode:
        raise UpdateError(f'Invalid template {previous.name}: {check.stderr}')
    filename = distfile(name, version)
    url = None
    if mode == 'ayugram':
        url = release_asset(release, filename)
    elif mode == 'asset':
        url = release_asset(release, f'PineconeMC-{version}.tar.gz')
    elif mode == 'deb':
        url = release_asset(release, f'thorium-browser_{version}_AVX2.deb')
    elif mode == 'archive':
        url = f'https://github.com/{repo}/archive/refs/tags/{release["tag_name"]}.tar.gz'
    if not apply:
        return f'{name}: would add {version}' + (' (masked, packaging review required)' if mode == 'ayugram' else '')
    if filename:
        entry = manifest_entry(url, filename)
        manifest = directory / 'Manifest'
        atomic_write(manifest, merge_manifest(manifest.read_text() if manifest.exists() else '', entry))
    if mode == 'ayugram':
        # AyuGram changes its CMake/submodule layout between releases. A copied
        # recipe is a candidate, not a verified build; keep it masked until fixed.
        mask = root / 'profiles/package.mask'
        text = mask.read_text() if mask.exists() else ''
        atom = f'={category}/{name}-{version}'
        if atom not in text.splitlines():
            atomic_write(mask, text.rstrip() + f'\n\n# Automated AyuGram candidate; verify packaging before unmasking.\n{atom}\n')
    # Publish the recipe last, after its manifest or mask is ready.
    atomic_write(target, recipe)
    return f'{name}: added {version}' + (' (masked, packaging review required)' if mode == 'ayugram' else '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Write new recipes and manifest entries')
    parser.add_argument('--package', choices=PACKAGES, help='Check only one package')
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args(argv)
    failures, results = [], []
    for name in ([args.package] if args.package else PACKAGES):
        try:
            message = update_package(args.root, name, args.apply)
            print(message, flush=True)
            results.append(message)
        except (UpdateError, OSError, ValueError) as exc:
            message = f'{name}: FAILED: {exc}'
            print(message, file=sys.stderr, flush=True)
            failures.append(message)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as stream:
            stream.write('## Upstream release checks\n\n')
            for message in results + failures:
                stream.write(f'- {message}\n')
            stream.write('\nThese checks do not compile the applications.\n')
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())
