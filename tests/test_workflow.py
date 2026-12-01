import base64
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from app import Store, make_server


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        self.pid = self.store.act('project', {'name': '雨夜插画'})['id']

    def act(self, action, **kwargs):
        return self.store.act(action, {'project': self.pid, **kwargs})

    def upload(self, name='完成稿.png', raw=b'opaque original bytes'):
        self.act('upload', name=name, content=base64.b64encode(raw).decode())
        return self.store.snapshot()['files'][-1]['id']

    def preview(self, fid):
        return self.act('preview', files=[fid], description='用户确认的作品说明')['id']

    def test_persistence_and_private_notes_not_exported(self):
        self.act('note', kind='todo', body='签名还没加')
        self.act('note', kind='decision', body='私人创作想法')
        fid = self.upload()
        proposal = self.preview(fid)
        self.store = Store(self.temp.name)  # New instance, same durable database.
        self.assertEqual(len(self.store.snapshot()['notes']), 2)
        self.assertEqual(self.store.snapshot()['proposals'][0]['status'], 'pending')
        self.act('approve', id=proposal, confirmed=True)
        with zipfile.ZipFile(io.BytesIO(self.store.package(proposal))) as z:
            self.assertEqual(z.read('artwork/01_完成稿.png'), b'opaque original bytes')
            manifest = json.loads(z.read('manifest.json'))
            self.assertNotIn('notes', manifest)
            self.assertNotIn('私人创作想法', z.read('manifest.json').decode())
            self.assertEqual(z.read('作品说明.txt').decode(), '用户确认的作品说明')
        self.assertEqual((Path(self.temp.name)/'uploads'/fid).read_bytes(), b'opaque original bytes')

    def test_reject_does_not_package(self):
        proposal = self.preview(self.upload())
        self.act('reject', id=proposal)
        self.assertEqual(list((Path(self.temp.name)/'packages').iterdir()), [])
        with self.assertRaises(ValueError):
            self.store.package(proposal)
        with self.assertRaises(ValueError):
            self.act('approve', id=proposal, confirmed=True)

    def test_confirmation_and_pending_download_blocked(self):
        proposal = self.preview(self.upload())
        with self.assertRaises(ValueError):
            self.act('approve', id=proposal)
        with self.assertRaises(ValueError):
            self.store.package(proposal)

    def test_changes_invalidate_preview(self):
        fid = self.upload()
        proposal = self.preview(fid)
        self.act('note', kind='todo', body='检查授权来源')
        with self.assertRaises(ValueError):
            self.act('approve', id=proposal, confirmed=True)
        second = self.preview(fid)
        third = self.preview(fid)
        with self.assertRaises(ValueError):
            self.act('approve', id=second, confirmed=True)
        self.act('approve', id=third, confirmed=True)
        with self.assertRaises(ValueError):
            self.act('approve', id=third, confirmed=True)

    def test_source_tampering_blocked(self):
        fid = self.upload()
        proposal = self.preview(fid)
        (Path(self.temp.name)/'uploads'/fid).write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.act('approve', id=proposal, confirmed=True)
        self.assertEqual(list((Path(self.temp.name)/'packages').iterdir()), [])

    def test_cross_project_and_path_traversal_blocked(self):
        fid = self.upload()
        other = self.store.act('project', {'name':'另一件作品'})['id']
        with self.assertRaises(ValueError):
            self.store.act('preview', {'project':other, 'files':[fid]})
        with self.assertRaises(ValueError):
            self.upload('../outside.png')

    def test_duplicate_filenames_preserved(self):
        a = self.upload(raw=b'version one')
        b = self.upload(raw=b'version two')
        p = self.act('preview', files=[a,b])['id']
        self.act('approve', id=p, confirmed=True)
        with zipfile.ZipFile(io.BytesIO(self.store.package(p))) as z:
            self.assertEqual(z.read('artwork/01_完成稿.png'), b'version one')
            self.assertEqual(z.read('artwork/02_完成稿.png'), b'version two')

    def test_http_boundary(self):
        server = make_server(self.store, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}'
        with urllib.request.urlopen(base+'/api/state') as r:
            state = json.load(r)
        body = json.dumps({'name':'HTTP project'}).encode()
        req = urllib.request.Request(base+'/api/project', data=body,
                                     headers={'Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req)
        self.assertEqual(err.exception.code, 403)
        self.assertEqual(json.load(err.exception)['code'], 'session_expired')
        self.assertEqual(len(self.store.snapshot()['projects']), 1)
        req.add_header('X-ArtFlow-Token',state['token'])
        with urllib.request.urlopen(req) as r:
            self.assertIn('id', json.load(r))
        req.add_header('Origin','https://untrusted.example')
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req)
        self.assertEqual(err.exception.code, 403)
        self.assertEqual(json.load(err.exception)['code'], 'untrusted_origin')
        self.assertEqual(len(self.store.snapshot()['projects']), 2)
        req = urllib.request.Request(base+'/api/state',headers={'Host':'untrusted.example'})
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(req)

    def test_full_http_delivery(self):
        server = make_server(self.store, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}'
        def state():
            with urllib.request.urlopen(base+'/api/state') as response:
                return json.load(response)
        token = state()['token']
        def post(action, **data):
            req = urllib.request.Request(base+'/api/'+action,
                data=json.dumps({'project':self.pid, **data}).encode(),
                headers={'Content-Type':'application/json','X-ArtFlow-Token':token})
            with urllib.request.urlopen(req) as response:
                return json.load(response)
        post('note', kind='todo', body='确认签名')
        post('upload', name='test.png', content=base64.b64encode(b'original').decode())
        fid = state()['files'][0]['id']
        proposal = post('preview', files=[fid], description='测试交付')['id']
        post('reject', id=proposal)
        proposal = post('preview', files=[fid], description='测试交付')['id']
        post('approve', id=proposal, confirmed=True)
        with urllib.request.urlopen(base+'/download/'+proposal) as response:
            self.assertEqual(response.headers['Content-Type'], 'application/zip')
            with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
                self.assertEqual(archive.read('artwork/01_test.png'), b'original')
        self.assertEqual(state()['proposals'][-1]['status'], 'approved')


if __name__ == '__main__':
    unittest.main()
