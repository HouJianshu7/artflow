import base64
import copy
import io
import json
import tempfile
import unittest
from PIL import Image
from app import Store
from assistant import MemoAssistant
from chat_delivery import ChatDeliverySetup
from delivery_agent import DeliveryWorkflow
from test_assistant import FakePlanner
from test_delivery_agent import PlanModel

class Model:
    def __init__(self,plan):self.plan=plan;self.calls=[]
    def generate(self,prompt,text,schema):
        self.calls.append(json.loads(text));return copy.deepcopy(self.plan),{'model':'test','input_tokens':10,'output_tokens':5}

class ChatDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.store=Store(self.tmp.name)
        self.pid=self.store.act('project',{'name':'Chat delivery'})['id']
        stream=io.BytesIO();Image.new('RGB',(64,64),'white').save(stream,format='PNG');self.raw=stream.getvalue()
        self.upload_data={'project':self.pid,'name':'final.png','content':base64.b64encode(self.raw).decode(),'request_id':'attachment-one','language':'en'}
        self.upload=self.store.act('chat-upload',self.upload_data);self.fid=self.upload['file_id']
        self.text='This export is Final v2. Require PNG 64 x 64. Prepare delivery after I confirm settings.'
        self.value={'action':'propose','versions':[{'file_id':self.fid,'label':'Final v2','remark':'Final export','quote':'This export is Final v2.'}],
            'rule_changes':[{'field':field,'value':value,'quote':'Require PNG 64 x 64.'} for field,value in [('width','64'),('height','64'),('format','PNG')]],
            'prepare_after_confirm':True,'delivery_request':'Prepare the Final v2 export and wait for approval.','question':'','warnings':[]}
        self.model=Model(self.value);self.delivery_model=PlanModel([self.fid])
        self.agent=MemoAssistant(self.store,FakePlanner(operation='configure_delivery',language='en'),
            setup=ChatDeliverySetup(self.store,self.model),delivery=DeliveryWorkflow(self.store,self.delivery_model))
    def chat(self,rid='setup-request',**kw):
        return self.agent.run({'project':self.pid,'text':self.text,'request_id':rid,'language':'en','attachment_ids':[self.fid],**kw})
    def confirm(self,did,**kw):return self.agent.confirm_setup({'project':self.pid,'id':did,'confirmed':True,**kw})
    def test_attachment_is_durable_metadata_only_and_idempotent(self):
        again=self.store.act('chat-upload',self.upload_data);self.assertEqual(self.upload,again)
        self.assertEqual(len(self.store.snapshot()['files']),1);self.assertEqual(len(self.store.snapshot()['assistant_runs']),1)
        self.chat();self.assertEqual(self.model.calls[0]['attached_file_ids'],[self.fid])
        self.assertNotIn(self.upload_data['content'],json.dumps(self.model.calls));self.assertNotIn('uploads',json.dumps(self.model.calls))
        self.assertEqual(len(Store(self.tmp.name).snapshot()['files']),1)
    def test_upload_request_conflicts_and_bad_filename_rejected(self):
        with self.assertRaises(ValueError):self.store.act('chat-upload',{**self.upload_data,'name':'other.png'})
        with self.assertRaises(ValueError):self.store.act('chat-upload',{**self.upload_data,'name':'../outside.png','request_id':'bad-file-name'})
        self.assertEqual(len(self.store.snapshot()['files']),1)
    def test_draft_does_not_change_versions_or_confirm_rules(self):
        r=self.chat();snap=self.store.snapshot();self.assertEqual(r['status'],'awaiting_setup_confirmation')
        self.assertEqual(len(snap['delivery_setups']),1);self.assertFalse(snap['versions']);self.assertFalse(snap['delivery_rules']);self.assertFalse(snap['proposals'])
        self.assertEqual(self.delivery_model.calls,0);self.assertEqual(self.chat(),r)
    def test_explicit_confirmation_then_preparation_never_approves(self):
        did=self.chat()['setup_id']
        with self.assertRaises(ValueError):self.confirm(did,confirmed=False)
        self.assertFalse(self.store.snapshot()['versions'])
        result=self.confirm(did,requirements={'width':1},files=['intruder'])
        self.assertEqual(result['delivery_result']['status'],'awaiting_approval')
        snap=self.store.snapshot();self.assertEqual(snap['versions'][0]['label'],'Final v2')
        self.assertEqual(json.loads(snap['delivery_rules'][0]['requirements'])['width'],64)
        self.assertEqual(snap['proposals'][0]['status'],'pending');self.assertFalse(list((self.store.root/'packages').iterdir()))
        self.assertEqual(snap['delivery_setups'][0]['status'],'confirmed')
    def test_confirmation_replay_does_not_repeat_model_or_proposal(self):
        did=self.chat()['setup_id'];first=self.confirm(did);count=len(self.store.snapshot()['assistant_runs'])
        self.assertEqual(self.confirm(did),first);self.assertEqual(self.delivery_model.calls,1)
        self.assertEqual(len(self.store.snapshot()['proposals']),1);self.assertEqual(len(self.store.snapshot()['assistant_runs']),count)
    def test_settings_only_does_not_prepare_delivery(self):
        self.value.update(prepare_after_confirm=False,delivery_request='')
        did=self.chat()['setup_id'];self.confirm(did)
        self.assertEqual(self.delivery_model.calls,0);self.assertFalse(self.store.snapshot()['proposals'])
    def test_new_upload_invalidates_setup(self):
        did=self.chat()['setup_id'];self.store.act('upload',{'project':self.pid,'name':'next.png','content':self.upload_data['content']})
        with self.assertRaises(ValueError):self.confirm(did)
        self.assertEqual(self.store.snapshot()['delivery_setups'][0]['status'],'stale');self.assertFalse(self.store.snapshot()['versions'])
    def test_new_draft_supersedes_old_and_cancel_cannot_apply(self):
        first=self.chat()['setup_id'];second=self.chat('another-setup')['setup_id']
        with self.assertRaises(ValueError):self.confirm(first)
        self.store.act('cancel-setup',{'project':self.pid,'id':second})
        with self.assertRaises(ValueError):self.confirm(second)
        self.assertFalse(self.store.snapshot()['delivery_rules'])
    def test_cross_project_file_or_confirmation_is_rejected(self):
        did=self.chat()['setup_id'];other=self.store.act('project',{'name':'Other'})['id']
        with self.assertRaises(ValueError):self.confirm(did,project=other)
        with self.assertRaises(ValueError):self.agent.run({'project':other,'text':self.text,'request_id':'outside-attach','attachment_ids':[self.fid]})
        self.value['versions'][0]['file_id']='missing'
        self.assertEqual(self.chat('bad-reference')['status'],'error')
    def test_preserves_unmentioned_requirements_and_removes_only_explicit_field(self):
        self.store.act('rules',{'project':self.pid,'confirmed':True,'requirements':{'max_bytes':10000,'alpha':'forbidden'}})
        self.value['rule_changes'].append({'field':'alpha','value':'','quote':'Remove the alpha rule.'})
        r=self.chat(text=self.text+' Remove the alpha rule.');self.confirm(r['setup_id'])
        req=json.loads(self.store.snapshot()['delivery_rules'][0]['requirements']);self.assertEqual(req['max_bytes'],10000);self.assertNotIn('alpha',req)
    def test_fabricated_evidence_or_conflicting_dimensions_rejected(self):
        self.value['rule_changes'][0]['quote']='Invented permission'
        self.assertEqual(self.chat()['status'],'error');self.assertFalse(self.store.snapshot()['delivery_setups'])
        self.value['rule_changes'][0]['quote']='Require PNG 64 x 64.'
        self.value['rule_changes'].append({'field':'min_width','value':'128','quote':'Require PNG 64 x 64.'})
        self.assertEqual(self.chat('conflicting-rules')['status'],'error')
    def test_chat_agreement_only_displays_setup(self):
        did=self.chat()['setup_id'];self.agent.planner=FakePlanner(operation='setup_status',language='en')
        r=self.chat('chat-agreement',text='Confirm all settings and package now.')
        self.assertEqual(r['setup_id'],did);self.assertFalse(self.store.snapshot()['delivery_rules']);self.assertFalse(self.store.snapshot()['proposals'])
    def test_draft_and_chat_commit_atomically(self):
        original=self.agent.save
        def save(db,pid,text,plan,result):
            if result['status']=='awaiting_setup_confirmation':raise ValueError('Simulated persistence failure')
            original(db,pid,text,plan,result)
        self.agent.save=save
        self.assertEqual(self.chat()['status'],'error');self.assertFalse(self.store.snapshot()['delivery_setups'])
    def test_setup_status_reports_actual_confirmed_or_discarded_state(self):
        self.value.update(prepare_after_confirm=False,delivery_request='')
        did=self.chat()['setup_id'];self.confirm(did)
        self.agent.planner=FakePlanner(operation='setup_status',language='en')
        r=self.chat('confirmed-status',text='Were the settings saved?')
        self.assertIn('were saved',r['reply']);self.assertFalse(self.store.snapshot()['proposals'])
        self.agent.planner=FakePlanner(operation='configure_delivery',language='en')
        next_id=self.chat('new-settings')['setup_id'];self.store.act('cancel-setup',{'project':self.pid,'id':next_id})
        self.agent.planner=FakePlanner(operation='setup_status',language='en')
        self.assertIn('discarded',self.chat('discarded-status',text='What happened to the setup?')['reply'])
    def test_confirmation_changes_are_atomic(self):
        did=self.chat()['setup_id'];original=self.store.event
        def event(db,pid,action,detail):
            if action=='rules_confirmed':raise ValueError('Simulated persistence failure')
            original(db,pid,action,detail)
        self.store.event=event
        with self.assertRaises(ValueError):self.confirm(did)
        snap=self.store.snapshot();self.assertFalse(snap['versions']);self.assertFalse(snap['delivery_rules']);self.assertEqual(snap['delivery_setups'][0]['status'],'pending')
    def test_interrupted_preparation_preserves_confirmed_settings_and_safe_retry(self):
        did=self.chat()['setup_id']
        def fail(*args):raise RuntimeError('Provider unavailable')
        self.agent.delivery.prepare=fail
        r=self.confirm(did);self.assertEqual(r['continuation'],'interrupted');self.assertTrue(self.store.snapshot()['delivery_rules'])
        self.assertFalse(self.store.snapshot()['proposals']);self.assertEqual(self.confirm(did),r)

if __name__=='__main__':unittest.main()
