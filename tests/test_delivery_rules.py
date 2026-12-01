import base64
import io
import tempfile
import unittest
from PIL import Image
from app import Store

class RulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Store(self.tmp.name);self.pid=self.s.act('project',{'name':'rules test'})['id']
        b=io.BytesIO();Image.new('RGB',(32,16)).save(b,format='PNG')
        self.act('upload',name='art.png',content=base64.b64encode(b.getvalue()).decode())
        self.fid=self.s.snapshot()['files'][0]['id']
    def act(self,a,**kw):return self.s.act(a,{'project':self.pid,**kw})
    def test_confirmation_and_enforcement(self):
        with self.assertRaises(ValueError):self.act('rules',requirements={'width':100})
        self.act('rules',requirements={'width':100},confirmed=True)
        with self.assertRaises(ValueError):self.act('preview',files=[self.fid])
        self.act('rules',requirements={'width':32},confirmed=True)
        p=self.act('preview',files=[self.fid])['id']
        self.act('approve',id=p,confirmed=True)
        self.assertTrue(self.s.package(p))
    def test_rule_change_invalidates_approval(self):
        p=self.act('preview',files=[self.fid])['id']
        self.act('rules',requirements={'format':'PNG'},confirmed=True)
        with self.assertRaises(ValueError):self.act('approve',id=p,confirmed=True)
