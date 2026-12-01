import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from app import Store,make_server

class DesktopHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name);self.server=make_server(self.store,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.url=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
    def test_component_routes_and_assets(self):
        for path in ('/?widget=chat','/?widget=notes','/?widget=versions','/?widget=references','/widget-shell.js','/widget-shell.css','/'):
            with urllib.request.urlopen(self.url+path) as response:
                self.assertEqual(response.status,200);self.assertIn("script-src 'self'",response.headers['Content-Security-Policy']);self.assertTrue(response.read())
    def test_health_identifies_correct_data_directory_without_exposing_path(self):
        with urllib.request.urlopen(self.url+'/api/health') as response:data=json.load(response)
        self.assertEqual(data['application'],'ArtFlow');self.assertEqual(data['storage_id'],hashlib.sha256(os.path.normcase(str(self.store.root.resolve())).encode()).hexdigest());self.assertNotIn(self.tmp.name,json.dumps(data))
    def test_unknown_component_not_routed_to_arbitrary_file(self):
        for path in ('/?widget=unknown','/?widget=../../app.py','/desktop.py'):
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(self.url+path)
            self.assertEqual(error.exception.code,404)

if __name__=='__main__':unittest.main()
