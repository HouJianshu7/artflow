import base64
import copy
import io
import json
import tempfile
import unittest
from PIL import Image
from app import Store
from assistant import MemoAssistant
from delivery_agent import DeliveryWorkflow
from test_assistant import FakePlanner

def selected(fid):return {'action':'propose','file_ids':[fid],'description':'A winter study.',
    'reasons':[{'file_id':fid,'reason':'Select this export based on the latest check.'}],'question':'','warnings':[]}
class Model:
    def __init__(self,*plans):self.plans=plans;self.calls=[]
    def generate(self,prompt,text,schema):
        self.calls.append(json.loads(text));return copy.deepcopy(self.plans[min(len(self.calls)-1,len(self.plans)-1)]),{'model':'test'}
class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.store=Store(self.tmp.name)
        self.pid=self.store.act('project',{'name':'Repair'})['id'];self.files=[]
        for name,width,label in [('preview.png',32,'Final v2'),('delivery.png',64,'Final v2'),('old.png',64,'Draft v1')]:
            b=io.BytesIO();Image.new('RGB',(width,64)).save(b,format='PNG')
            self.store.act('upload',{'project':self.pid,'name':name,'content':base64.b64encode(b.getvalue()).decode()})
            fid=self.store.snapshot()['files'][-1]['id'];self.files.append(fid)
            self.store.act('version',{'project':self.pid,'id':fid,'label':label,'remark':'Synthetic export'})
        self.store.act('rules',{'project':self.pid,'confirmed':True,'requirements':{'width':64}})
    def run_plan(self,*plans,text='Prepare the final v2 delivery; choose a compliant export.'):
        self.model=Model(*plans);self.flow=DeliveryWorkflow(self.store,self.model)
        return MemoAssistant(self.store,FakePlanner(operation='prepare_delivery',language='en'),delivery=self.flow).run(
            {'project':self.pid,'request_id':'repair-request','text':text,'language':'en'})
    def test_measured_failure_drives_same_version_repair_then_waits(self):
        r=self.run_plan(selected(self.files[0]),selected(self.files[1]))
        self.assertEqual(r['status'],'awaiting_approval');self.assertEqual(len(r['delivery']['attempts']),2)
        self.assertEqual(self.model.calls[1]['failed_attempts'][0]['checks'][0]['facts']['width'],32)
        self.assertFalse(list((self.store.root/'packages').iterdir()))
        manifest=json.loads(self.store.snapshot()['proposals'][0]['manifest']);self.assertEqual(len(manifest['agent']['attempts']),2)
    def test_explicit_filename_cannot_be_substituted(self):
        r=self.run_plan(selected(self.files[0]),selected(self.files[1]),text='Use only preview.png')
        self.assertEqual(r['status'],'blocked');self.assertEqual(len(self.model.calls),1)
    def test_initial_model_cannot_ignore_explicit_only_file(self):
        r=self.run_plan(selected(self.files[1]),text='Use only preview.png')
        self.assertEqual(r['status'],'blocked');self.assertFalse(self.store.snapshot()['proposals'])
    def test_other_version_rejected(self):
        r=self.run_plan(selected(self.files[0]),selected(self.files[2]))
        self.assertEqual(r['status'],'blocked');self.assertFalse(self.store.snapshot()['proposals'])
    def test_repeated_selection_stops_without_rechecking(self):
        r=self.run_plan(selected(self.files[0]),selected(self.files[0]))
        self.assertEqual(r['status'],'blocked');self.assertEqual(len(r['delivery']['attempts']),1)
    def test_only_two_revisions_are_allowed(self):
        self.store.act('version',{'project':self.pid,'id':self.files[2],'label':'Final v2','remark':'Same version'})
        self.store.act('rules',{'project':self.pid,'confirmed':True,'requirements':{'width':128}})
        r=self.run_plan(*(selected(fid) for fid in self.files))
        self.assertEqual(r['status'],'blocked');self.assertEqual(len(r['delivery']['attempts']),3);self.assertEqual(len(self.model.calls),3)
    def test_no_valid_export_model_requests_reexport(self):
        clarify={'action':'clarify','file_ids':[],'description':'','reasons':[],'question':'Upload a compliant final export.','warnings':[]}
        r=self.run_plan(selected(self.files[0]),clarify)
        self.assertEqual(r['status'],'clarify');self.assertFalse(self.store.snapshot()['proposals'])
    def test_repair_cannot_drop_files_or_weaken_rules(self):
        invalid=selected(self.files[1]);invalid['file_ids']=[];invalid['reasons']=[]
        r=self.run_plan(selected(self.files[0]),invalid)
        self.assertEqual(r['status'],'blocked');self.assertEqual(json.loads(self.store.snapshot()['delivery_rules'][0]['requirements']),{'width':64})
    def test_project_change_during_repair_blocks_proposal(self):
        model=Model(selected(self.files[0]),selected(self.files[1]));original=model.generate
        def generate(*args):
            if model.calls:self.store.act('note',{'project':self.pid,'kind':'todo','body':'Late requirement'})
            return original(*args)
        model.generate=generate
        result=MemoAssistant(self.store,FakePlanner(operation='prepare_delivery'),delivery=DeliveryWorkflow(self.store,model)).run(
            {'project':self.pid,'request_id':'concurrent-change','text':'Prepare final v2'})
        self.assertEqual(result['status'],'blocked');self.assertFalse(self.store.snapshot()['proposals'])

if __name__=='__main__':unittest.main()
