import base64
import io
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from PIL import Image
from app import Store
from reference_images import ReferenceService, artwork_url, normalize_cards, fetch_thumbnail, validate_capture


class FakeBrowser:
    def call(self, operation, *args):
        return operation(*args)

    def search(self, query, platform):
        if platform == 'pixiv':
            return [], 'Please connect first.'
        return [{'url': 'https://www.pinterest.com/pin/123/', 'platform': platform,
                 'preview_url': 'https://i.pinimg.com/a.jpg', 'title': 'Test reference'}], ''


class ReferenceImagesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        self.pid = self.store.act('project', {'name': 'A'})['id']
        raw = io.BytesIO()
        Image.new('RGB', (32, 48), 'green').save(raw, format='PNG')
        self.raw = raw.getvalue()
        self.service = ReferenceService(self.store, FakeBrowser(), lambda *args: self.raw)

    def test_local_reference_image(self):
        result = self.service.run({'project': self.pid, 'image': base64.b64encode(self.raw).decode(), 'title': 'Pasted reference'}, 'reference-local')
        self.assertEqual(result['count'], 1)
        with self.store.db() as db:
            row = db.execute('SELECT * FROM reference_images WHERE project=?', (self.pid,)).fetchone()
            self.assertEqual(row['platform'], 'local')
            self.assertEqual((self.service.cache / row['thumbnail']).read_bytes(), self.raw)
        with self.assertRaises(ValueError):
            self.service.run({'project': self.pid, 'image': base64.b64encode(b'not an image').decode()}, 'reference-local')

    def test_save_candidate_requires_owned_research_source(self):
        import json
        from app import ident, now
        rid = ident()
        result = {'sources': {'S1': {'read': True, 'url': 'https://www.pinterest.com/pin/123/', 'preview_url': 'https://i.pinimg.com/a.jpg', 'title': 'Rain'}}}
        with self.store.db() as db:
            db.execute('INSERT INTO research_runs VALUES(?,?,?,?,?,?)', (rid, self.pid, 'reference', 'rain', json.dumps(result), now()))
        self.assertEqual(len(self.store.snapshot()['reference_images']), 0)
        data = {'project': self.pid, 'run_id': rid, 'source_id': 'S1'}
        self.assertEqual(self.service.run(data, 'reference-save-candidate')['count'], 1)
        self.service.run(data, 'reference-save-candidate')
        self.assertEqual(len(self.store.snapshot()['reference_images']), 1)
        other = self.store.act('project', {'name': 'Other'})['id']
        with self.assertRaises(ValueError):
            self.service.run({**data, 'project': other}, 'reference-save-candidate')
        with self.assertRaises(ValueError):
            self.service.run({**data, 'source_id': 'fabricated'}, 'reference-save-candidate')

    def capture(self):
        return {'format': 'artflow-reference-capture', 'version': 1, 'query': 'rain', 'items': [
            {'url': 'https://www.pinterest.com/pin/123/', 'preview_url': 'https://i.pinimg.com/a.jpg', 'title': 'Rain'}]}

    def test_browser_import_is_durable_and_deduplicated_without_browser_calls(self):
        payload = self.capture()
        payload['items'].append(dict(payload['items'][0]))
        with patch.object(self.service.browser, 'call', side_effect=AssertionError('Browser must not be controlled')):
            result = self.service.run({'project': self.pid, 'capture': payload}, 'reference-batch')
        self.assertEqual(result['method'], 'browser-import')
        self.assertEqual(result['count'], 1)
        self.assertEqual(len(Store(self.temp.name).snapshot()['reference_images']), 1)

    def test_bad_capture_never_fetches_images_or_changes_state(self):
        bad = []
        for url in ('https://127.0.0.1/a', 'https://i.pinimg.com.evil.test/x', 'https://i.pximg.net/a.jpg'):
            p = self.capture(); p['items'][0]['preview_url'] = url; bad.append(p)
        p = self.capture();p['items'][0]['url'] = 'https://accounts.google.com/pin/123/';bad.append(p)
        p = self.capture();p['cookies'] = 'must not be accepted';bad.append(p)
        p = self.capture();p['items'] *= 49;bad.append(p)
        p = self.capture();p['version'] = True;bad.append(p)
        with patch.object(self.service, 'thumbnail_fetcher', side_effect=AssertionError('No network expected')):
            for payload in bad:
                with self.assertRaises(ValueError):
                    self.service.run({'project': self.pid, 'capture': payload}, 'reference-batch')
        self.assertEqual(self.store.snapshot()['reference_images'], [])
        self.assertEqual(self.store.snapshot()['reference_searches'], [])

    def test_batch_requires_existing_destination_project(self):
        with self.assertRaises(ValueError):
            self.service.run({'project': 'unknown', 'capture': self.capture()}, 'reference-batch')

    def test_capture_schema_supports_pixiv_without_network(self):
        payload=self.capture()
        payload['items']=[{'url':'https://www.pixiv.net/en/artworks/456','preview_url':'https://i.pximg.net/c/250x250_80_a2/img-master/x.jpg','title':'Example'}]
        cards,query=validate_capture(payload)
        self.assertEqual(cards[0]['url'],'https://www.pixiv.net/artworks/456')
        self.assertEqual(cards[0]['platform'],'pixiv')

    def test_project_board_deduplicates_and_survives_restart(self):
        data = {'project': self.pid, 'query': 'rain', 'preference': 'pinterest'}
        self.service.run(data, 'image-search')
        self.service.run(data, 'image-search')
        other = self.store.act('project', {'name': 'B'})['id']
        self.service.run(dict(data, project=other), 'image-search')
        rows = Store(self.temp.name).snapshot()['reference_images']
        self.assertEqual(len(rows), 2)
        self.assertEqual({r['project'] for r in rows}, {self.pid, other})
        raw, mime = self.service.image(rows[0]['thumbnail'])
        self.assertEqual(raw, self.raw)
        self.assertEqual(mime, 'image/png')

    def test_partial_result_preserves_platform_failure(self):
        result = self.service.run({'project': self.pid, 'query': 'rain'}, 'image-search')
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['count'], 1)
        self.assertIn('Pixiv', result['issues'][0])

    def test_failed_thumbnail_keeps_source_with_explicit_warning(self):
        def unavailable(*args):
            raise ValueError('403')
        self.service.thumbnail_fetcher = unavailable
        result = self.service.run({'project': self.pid, 'query': 'rain', 'preference': 'pinterest'}, 'image-search')
        self.assertEqual(result['status'], 'partial')
        self.assertTrue(result['issues'])
        self.assertEqual(self.store.snapshot()['reference_images'][0]['thumbnail'], '')

    def test_untrusted_cards_and_platform_mismatch_are_rejected(self):
        valid = {'url': 'https://www.pinterest.com/pin/123/?x=1', 'preview_url': 'https://i.pinimg.com/a.jpg'}
        rows = [valid, valid, dict(valid, url='https://evil.test/pin/123/'),
                dict(valid, preview_url='https://127.0.0.1/x'),
                dict(valid, preview_url='https://i.pinimg.com.evil.test/x'),
                dict(valid, url='https://www.pixiv.net/artworks/123')]
        self.assertEqual(len(normalize_cards(rows, 'pinterest')), 1)
        self.assertEqual(artwork_url('https://www.pixiv.net/en/artworks/123')[1], 'https://www.pixiv.net/artworks/123')
        for url in ('http://www.pinterest.com/pin/1/', 'https://user@www.pinterest.com/pin/1/', 'https://www.pinterest.com/search/pins/'):
            with self.assertRaises(ValueError):
                artwork_url(url)

    def test_image_cache_cannot_read_arbitrary_paths(self):
        for key in ('../artflow.sqlite3', 'a' * 64):
            with self.assertRaises(ValueError):
                self.service.image(key)

    def test_private_dns_and_non_cdn_rejected_before_fetch(self):
        with patch('reference_images.public_target', side_effect=ValueError('private')):
            with self.assertRaises(ValueError):
                fetch_thumbnail('https://i.pinimg.com/a.jpg', 'pinterest', 'https://www.pinterest.com/pin/1/')
        with self.assertRaises(ValueError):
            fetch_thumbnail('https://evil.test/a.jpg', 'pinterest', 'https://www.pinterest.com/pin/1/')

    def test_search_does_not_invalidate_delivery_or_export_references(self):
        self.store.act('upload', {'project': self.pid, 'name': 'final.txt', 'content': base64.b64encode(b'deliverable').decode()})
        fid = self.store.snapshot()['files'][0]['id']
        proposal = self.store.act('preview', {'project': self.pid, 'files': [fid], 'description': 'approved'})['id']
        self.service.run({'project': self.pid, 'query': 'rain', 'preference': 'pinterest'}, 'image-search')
        self.assertEqual(self.store.snapshot()['proposals'][0]['status'], 'pending')
        self.store.act('approve', {'project': self.pid, 'id': proposal, 'confirmed': True})
        with zipfile.ZipFile(io.BytesIO(self.store.package(proposal))) as z:
            self.assertEqual(set(z.namelist()), {'artwork/01_final.txt', 'manifest.json', '作品说明.txt'})


if __name__ == '__main__':
    unittest.main()
