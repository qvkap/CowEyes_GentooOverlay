import contextlib
import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.github/scripts'))
import check_overlay
import update_ebuilds as updater


class Response(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = headers or {'Content-Length': str(len(body))}


def entry(filename, body=b'fixture'):
    return (f'DIST {filename} {len(body)} BLAKE2B {hashlib.blake2b(body).hexdigest()} '
            f'SHA512 {hashlib.sha512(body).hexdigest()}')


class ApiTests(unittest.TestCase):
    def test_thorium_rejects_api_error_object(self):
        # The old jq step crashed on this response; its replacement then hid it.
        with patch.object(updater, 'github_json', return_value={'message': 'API rate limit exceeded'}):
            with self.assertRaisesRegex(updater.UpdateError, 'Expected a releases array'):
                updater.latest_release('thorium-browser')

    def test_latest_rejects_missing_tag(self):
        with patch.object(updater, 'github_json', return_value={'message': 'Not Found'}):
            with self.assertRaisesRegex(updater.UpdateError, 'Expected a release object'):
                updater.latest_release('opencode')

    def test_thorium_uses_published_avx2_asset(self):
        release = {'tag_name': 'M138.0.7204.303', 'assets': [{
            'name': 'thorium-browser_138.0.7204.303_AVX2.deb',
            'browser_download_url': 'https://github.com/example/asset.deb',
        }]}
        payload = [dict(release, prerelease=True), {'tag_name': 'M139.0', 'assets': []}, release]
        with patch.object(updater, 'github_json', return_value=payload):
            self.assertIs(updater.latest_release('thorium-browser'), release)

    def test_missing_avx2_asset_is_failure(self):
        with patch.object(updater, 'github_json', return_value=[]):
            with self.assertRaisesRegex(updater.UpdateError, 'No stable Thorium'):
                updater.latest_release('thorium-browser')

    def test_invalid_json_is_failure(self):
        with patch.object(updater, 'urlopen', return_value=Response(b'<html>failure</html>')):
            with self.assertRaisesRegex(updater.UpdateError, 'Invalid JSON'):
                updater.github_json('repos/example/repo/releases/latest')

    def test_api_request_is_authenticated(self):
        with patch.dict(os.environ, {'GITHUB_TOKEN': 'test-token'}):
            with patch.object(updater, 'urlopen', return_value=Response(b'{}')) as opened:
                updater.github_json('repos/example/repo/releases/latest')
        self.assertEqual(opened.call_args.args[0].get_header('Authorization'), 'Bearer test-token')

    def test_http_404_is_not_success_or_retried(self):
        error = HTTPError('https://api.github.com/not-found', 404, 'Not Found', {}, io.BytesIO(b'Not Found'))
        with patch.object(updater, 'urlopen', side_effect=error) as opened:
            with self.assertRaisesRegex(updater.UpdateError, 'HTTP 404'):
                updater.github_json('not-found')
        self.assertEqual(opened.call_count, 1)

    def test_transient_http_error_is_retried(self):
        error = HTTPError('https://api.github.com/test', 503, 'Unavailable', {}, io.BytesIO(b'Unavailable'))
        with patch.object(updater, 'urlopen', side_effect=[error, Response(b'{}')]) as opened:
            with patch.object(updater.time, 'sleep'):
                self.assertEqual(updater.github_json('test'), {})
        self.assertEqual(opened.call_count, 2)

    def test_rate_limit_retries_are_bounded(self):
        def limited(*args, **kwargs):
            raise HTTPError('https://api.github.com/test', 403, 'Forbidden',
                            {'X-RateLimit-Remaining': '0'}, io.BytesIO(b'API rate limit exceeded'))
        with patch.object(updater, 'urlopen', side_effect=limited) as opened:
            with patch.object(updater.time, 'sleep'):
                with self.assertRaisesRegex(updater.UpdateError, 'rate limit exceeded'):
                    updater.github_json('test')
        self.assertEqual(opened.call_count, 4)

    def test_download_checks_type_and_does_not_send_api_token(self):
        body = b'\x1f\x8barchive fixture'
        with patch.dict(os.environ, {'GITHUB_TOKEN': 'test-token'}):
            with patch.object(updater, 'urlopen', return_value=Response(body)) as opened:
                actual = updater.manifest_entry('https://github.com/example/archive', 'test.tar.gz')
        self.assertEqual(actual, entry('test.tar.gz', body))
        self.assertIsNone(opened.call_args.args[0].get_header('Authorization'))

    def test_html_error_page_is_never_manifested(self):
        with patch.object(updater, 'urlopen', return_value=Response(b'<html>not an archive</html>')):
            with self.assertRaisesRegex(updater.UpdateError, 'Invalid archive'):
                updater.manifest_entry('https://github.com/example/archive', 'test.tar.gz')

    def test_truncated_archive_is_rejected(self):
        body = b'\x1f\x8btruncated'
        with patch.object(updater, 'urlopen', return_value=Response(body, {'Content-Length': '100'})):
            with self.assertRaisesRegex(updater.UpdateError, 'Incomplete download'):
                updater.manifest_entry('https://github.com/example/archive', 'test.tar.gz')

    def test_unsafe_or_unsupported_version_is_rejected(self):
        for version in ('../1', '1.0\nBAD', 'v1.0', '1.0;true', '1.0-beta', ''):
            with self.subTest(version=version), self.assertRaises(updater.UpdateError):
                updater.version_key(version)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / 'profiles').mkdir()
        self.directory = self.root / 'dev-util/opencode'
        self.directory.mkdir(parents=True)
        (self.directory / 'opencode-1.9.0.ebuild').write_text('EAPI=8\n# old\n')
        (self.directory / 'opencode-1.10.0.ebuild').write_text('EAPI=8\n# newest\n')
        (self.directory / 'opencode-9999.ebuild').write_text('EAPI=8\n# live\n')
        self.manifest = self.directory / 'Manifest'
        self.original = entry('opencode-1.9.0.tar.gz') + '\n' + entry('opencode-1.10.0.tar.gz') + '\n'
        self.manifest.write_text(self.original)

    def test_bump_preserves_old_hashes_and_uses_latest_versioned_template(self):
        with patch.object(updater, 'latest_release', return_value={'tag_name': 'v1.11.0'}):
            with patch.object(updater, 'manifest_entry', return_value=entry('opencode-1.11.0.tar.gz')):
                updater.update_package(self.root, 'opencode', apply=True)
        self.assertEqual((self.directory / 'opencode-1.11.0.ebuild').read_text(), 'EAPI=8\n# newest\n')
        for line in self.original.splitlines():
            self.assertIn(line, self.manifest.read_text().splitlines())
        self.assertIn(entry('opencode-1.11.0.tar.gz'), self.manifest.read_text())
        self.assertEqual(check_overlay.check_overlay(self.root), [])

    def test_failed_download_leaves_recipe_and_manifest_untouched(self):
        with patch.object(updater, 'latest_release', return_value={'tag_name': 'v1.11.0'}):
            with patch.object(updater, 'manifest_entry', side_effect=updater.UpdateError('HTTP 404')):
                with self.assertRaises(updater.UpdateError):
                    updater.update_package(self.root, 'opencode', apply=True)
        self.assertFalse((self.directory / 'opencode-1.11.0.ebuild').exists())
        self.assertEqual(self.manifest.read_text(), self.original)

    def test_dry_run_writes_nothing(self):
        with patch.object(updater, 'latest_release', return_value={'tag_name': 'v1.11.0'}):
            with patch.object(updater, 'manifest_entry') as download:
                self.assertIn('would add', updater.update_package(self.root, 'opencode'))
        download.assert_not_called()
        self.assertFalse((self.directory / 'opencode-1.11.0.ebuild').exists())
        self.assertEqual(self.manifest.read_text(), self.original)

    def test_existing_revision_does_not_get_replaced_by_upstream_base(self):
        revision = self.directory / 'opencode-1.11.0-r1.ebuild'
        revision.write_text('EAPI=8\n# patched\n')
        with patch.object(updater, 'latest_release', return_value={'tag_name': 'v1.11.0'}):
            with patch.object(updater, 'manifest_entry') as download:
                updater.update_package(self.root, 'opencode', apply=True)
        download.assert_not_called()
        self.assertFalse((self.directory / 'opencode-1.11.0.ebuild').exists())
        self.assertEqual(revision.read_text(), 'EAPI=8\n# patched\n')

    def test_upstream_rollback_does_not_create_older_recipe(self):
        with patch.object(updater, 'latest_release', return_value={'tag_name': 'v1.8.0'}):
            updater.update_package(self.root, 'opencode', apply=True)
        self.assertFalse((self.directory / 'opencode-1.8.0.ebuild').exists())

    def test_new_ayugram_candidate_is_masked(self):
        directory = self.root / 'net-im/ayugram-desktop'
        directory.mkdir(parents=True)
        (directory / 'ayugram-desktop-7.2.9.ebuild').write_text('EAPI=8\n')
        mask = self.root / 'profiles/package.mask'
        mask.write_text('# Existing policy\n=net-im/other-1.0\n')
        release = {'tag_name': 'v7.6.0', 'assets': [{
            'name': 'AyuGramDesktop-7.6.0-full.tar.gz',
            'browser_download_url': 'https://github.com/example/full.tar.gz',
        }]}
        with patch.object(updater, 'latest_release', return_value=release):
            with patch.object(updater, 'manifest_entry', return_value=entry('AyuGramDesktop-7.6.0-full.tar.gz')) as download:
                updater.update_package(self.root, 'ayugram-desktop', apply=True)
        download.assert_called_once_with('https://github.com/example/full.tar.gz', 'AyuGramDesktop-7.6.0-full.tar.gz')
        self.assertTrue((directory / 'ayugram-desktop-7.6.0.ebuild').exists())
        self.assertIn('=net-im/other-1.0', mask.read_text().splitlines())
        self.assertIn('=net-im/ayugram-desktop-7.6.0', mask.read_text().splitlines())
        self.assertIn(entry('AyuGramDesktop-7.6.0-full.tar.gz'), (directory / 'Manifest').read_text())
        self.assertEqual(check_overlay.check_overlay(self.root), [])

    def test_ayugram_without_full_source_archive_is_not_published(self):
        directory = self.root / 'net-im/ayugram-desktop'
        directory.mkdir(parents=True)
        (directory / 'ayugram-desktop-7.6.0.ebuild').write_text('EAPI=8\n')
        release = {'tag_name': 'v7.7.0', 'assets': []}
        with patch.object(updater, 'latest_release', return_value=release):
            with self.assertRaisesRegex(updater.UpdateError, 'Release asset not found'):
                updater.update_package(self.root, 'ayugram-desktop', apply=True)
        self.assertFalse((directory / 'ayugram-desktop-7.7.0.ebuild').exists())
        self.assertFalse((directory / 'Manifest').exists())

    def test_ayugram_distfiles_match_archive_and_legacy_git_recipes(self):
        self.assertIsNone(updater.distfile('ayugram-desktop', '7.2.9'))
        self.assertEqual(updater.distfile('ayugram-desktop', '7.6.0'), 'AyuGramDesktop-7.6.0-full.tar.gz')

    def test_overlay_check_covers_packages_without_automatic_updates(self):
        directory = self.root / 'media-libs/tinyasr'
        directory.mkdir(parents=True)
        recipe = directory / 'tinyasr-0_p20261211.ebuild'
        recipe.write_text('EAPI=8\nsrc_compile() {\n')
        (directory / 'Manifest').write_text('DIST tinyasr.tar.gz 10 BLAKE2B invalid SHA512 invalid\n')
        errors = check_overlay.check_overlay(self.root)
        self.assertTrue(any('tinyasr-0_p20261211.ebuild:' in error for error in errors))
        self.assertTrue(any('tinyasr/Manifest: malformed DIST entry' in error for error in errors))

    def test_one_upstream_failure_does_not_skip_remaining_packages(self):
        def update(root, name, apply):
            if name == 'ayugram-desktop':
                raise updater.UpdateError('HTTP 503')
            return f'{name}: checked'
        with patch.object(updater, 'update_package', side_effect=update) as checked:
            with patch.dict(os.environ, {}, clear=True):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    status = updater.main(['--root', str(self.root)])
        self.assertEqual(status, 1)
        self.assertEqual(checked.call_count, len(updater.PACKAGES))

    def test_overlay_check_detects_lost_manifest_entry(self):
        self.manifest.write_text(entry('opencode-1.10.0.tar.gz') + '\n')
        self.assertTrue(any('missing DIST opencode-1.9.0' in error
                            for error in check_overlay.check_overlay(self.root)))


if __name__ == '__main__':
    unittest.main()
