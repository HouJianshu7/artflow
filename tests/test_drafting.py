import json
import tempfile
import unittest
from app import Store,now
from drafting import DraftService
from image_checks import inspect_image

class Model:
    def __init__(self,result):self.result=result
    def generate(self,*args):return self.result,{'model':'test-double'}

class DraftTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Store(self.tmp.name);self.pid=self.s.act('project',{'name':'test'})['id']
        with self.s.db() as db:
            db.execute('INSERT INTO research_runs VALUES(?,?,?,?,?,?)',('source',self.pid,'submission','test',json.dumps({'sources':{'S1':{'read':True,'text':'Submit PNG images at least 2000 pixels wide.'}}}),now()))
    def test_source_bound_draft_does_not_apply_rules(self):
        model=Model({'rules':[{'field':'min_width','value':'2000','source_id':'S1','quote':'at least 2000 pixels wide'}],'checklist':['截止时间未知'],'unknowns':[]})
        r=DraftService(self.s,model).run({'project':self.pid,'source_id':'source'},'spec')
        self.assertEqual(r['requirements'],{'min_width':2000})
        self.assertFalse(self.s.snapshot()['delivery_rules'])
    def test_unquoted_rule_rejected(self):
        model=Model({'rules':[{'field':'width','value':'2000','source_id':'S1','quote':'invented specification'}],'checklist':[],'unknowns':[]})
        self.assertEqual(DraftService(self.s,model).run({'project':self.pid,'source_id':'source'},'spec')['status'],'error')
    def test_description_is_only_a_draft(self):
        r=DraftService(self.s,Model({'draft':'雨夜主题的个人习作。','unknowns':[]})).run({'project':self.pid,'brief':'雨夜主题，个人习作'},'description')
        self.assertEqual(r['status'],'draft');self.assertFalse(self.s.snapshot()['proposals'])
    def test_contradictory_requirements(self):
        with self.assertRaises(ValueError):inspect_image(b'','x.png',{'min_width':2000,'max_width':1000})
