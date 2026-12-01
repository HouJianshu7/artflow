import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from PIL import Image
from app import Store
from assistant import MemoAssistant
from delivery_agent import DeliveryWorkflow
from test_assistant import FakePlanner


class PlanModel:
    def __init__(self, files, **overrides):
        self.value={'action':'propose','file_ids':files,'description':'A planned winter street illustration.',
                    'reasons':[{'file_id':f,'reason':'The user selected this final export.'} for f in files],
                    'question':'','warnings':[],**overrides}
        self.calls=0
    def generate(self,prompt,text,schema):
        self.calls+=1;self.payload=json.loads(text)
        return self.value,{'model':'test-double','input_tokens':10,'output_tokens':10}


class DeliveryAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name);self.pid=self.store.act('project',{'name':'Winter'})['id']
        stream=io.BytesIO();Image.new('RGB',(64,64),'white').save(stream,format='PNG');self.raw=stream.getvalue()
        self.store.act('upload',{'project':self.pid,'name':'final.png','content':base64.b64encode(self.raw).decode()})
        self.fid=self.store.snapshot()['files'][-1]['id']
        self.store.act('note',{'project':self.pid,'kind':'todo','body':'PRIVATE_NOTE Check signature'})
        self.store.act('rules',{'project':self.pid,'confirmed':True,'requirements':{'width':64,'height':64,'format':'PNG'}})
        self.model=PlanModel([self.fid]);self.workflow=DeliveryWorkflow(self.store,self.model)
        self.assistant=MemoAssistant(self.store,FakePlanner(operation='prepare_delivery',language='en'),delivery=self.workflow)
    def chat(self,key='prepare-first',text='Prepare final export for my approval.'):
        return self.assistant.run({'project':self.pid,'request_id':key,'text':text,'language':'en'})
    def proposals(self):return self.store.snapshot()['proposals']
    def test_proposal_waits_and_request_replay_does_not_duplicate(self):
        result=self.chat();self.assertEqual(result['status'],'awaiting_approval')
        self.assertEqual(result,self.chat());self.assertEqual(self.model.calls,1)
        self.assertEqual(len(self.proposals()),1);p=self.proposals()[0]
        self.assertEqual(p['status'],'pending');m=json.loads(p['manifest'])
        self.assertEqual(m['agent']['request_id'],'prepare-first');self.assertEqual(m['agent']['checks'][0]['status'],'pass')
        self.assertEqual(list((self.store.root/'packages').iterdir()),[])
        with self.assertRaises(ValueError):self.store.package(p['id'])
    def test_human_confirmation_resume_restart_and_private_notes_excluded(self):
        p=self.chat()['proposal_id'];self.store=Store(self.tmp.name)
        with self.assertRaises(ValueError):self.store.act('approve',{'project':self.pid,'id':p})
        self.assertEqual(self.proposals()[0]['status'],'pending')
        self.store.act('approve',{'project':self.pid,'id':p,'confirmed':True})
        with zipfile.ZipFile(io.BytesIO(self.store.package(p))) as z:
            self.assertEqual(z.read('artwork/01_final.png'),self.raw)
            self.assertNotIn('PRIVATE_NOTE',z.read('manifest.json').decode())
            self.assertNotIn('agent',json.loads(z.read('manifest.json')))
        result=json.loads(self.store.snapshot()['assistant_runs'][-1]['result'])
        self.assertTrue(result['system_event']);self.assertEqual(result['execution']['stage'],'packaged')
        self.assertEqual(result['proposal_id'],p)
        with self.assertRaises(ValueError):self.store.act('approve',{'project':self.pid,'id':p,'confirmed':True})
        self.assertEqual(len(self.store.snapshot()['assistant_runs']),2)
    def test_rejection_and_revision_create_distinct_checkpoint(self):
        first=self.chat()['proposal_id'];self.store.act('reject',{'project':self.pid,'id':first})
        self.assertEqual(json.loads(self.store.snapshot()['assistant_runs'][-1]['result'])['execution']['stage'],'rejected')
        self.model.value['description']='Short revised description.'
        second=self.chat('prepare-revised','Revise the proposal with a shorter description.')['proposal_id']
        self.assertNotEqual(first,second);self.assertEqual(self.model.payload['previous_delivery']['status'],'rejected')
        self.assertEqual(list((self.store.root/'packages').iterdir()),[])
    def test_check_failure_blocks_without_weakening_requirements(self):
        self.store.act('rules',{'project':self.pid,'confirmed':True,'requirements':{'width':128}})
        r=self.chat();self.assertEqual(r['status'],'blocked');self.assertFalse(self.proposals())
        self.assertEqual(r['delivery']['checks'][0]['status'],'fail')
        self.assertEqual(json.loads(self.store.snapshot()['delivery_rules'][0]['requirements']),{'width':128})
    def test_no_files_requests_upload_without_planner(self):
        other=self.store.act('project',{'name':'Empty'})['id']
        r=self.assistant.run({'project':other,'text':'Prepare delivery','request_id':'empty-project'})
        self.assertEqual(r['status'],'clarify');self.assertEqual(r['pending'],'delivery_details');self.assertEqual(self.model.calls,0)
    def test_ambiguous_selection_asks_instead_of_proposing(self):
        self.model.value.update(action='clarify',file_ids=[],reasons=[],description='',question='Which version should I use?')
        self.assertEqual(self.chat()['status'],'clarify');self.assertFalse(self.proposals())
    def test_cross_project_file_and_unknown_action_are_rejected(self):
        other=self.store.act('project',{'name':'Other'})['id']
        self.store.act('upload',{'project':other,'name':'private.png','content':base64.b64encode(self.raw).decode()})
        f=self.store.snapshot()['files'][-1]['id']
        self.model.value.update(file_ids=[f],reasons=[{'file_id':f,'reason':'steal'}])
        self.assertEqual(self.chat()['status'],'error');self.assertFalse(self.proposals())
        self.model.value.update(action='approve');self.assertEqual(self.chat('invalid-action')['status'],'error')
    def test_mutation_during_model_planning_blocks_stale_proposal(self):
        original=self.model.generate
        def change(*args):
            self.store.act('note',{'project':self.pid,'kind':'todo','body':'New late requirement'})
            return original(*args)
        self.model.generate=change
        self.assertEqual(self.chat()['status'],'blocked');self.assertFalse(self.proposals())
    def test_version_update_stales_waiting_proposal(self):
        p=self.chat()['proposal_id']
        self.store.act('version',{'project':self.pid,'id':self.fid,'label':'Needs revision','remark':'Changed selection context'})
        self.assertEqual(self.proposals()[0]['status'],'stale')
        with self.assertRaises(ValueError):self.store.act('approve',{'project':self.pid,'id':p,'confirmed':True})
    def test_tampering_cannot_resume_or_report_success(self):
        p=self.chat()['proposal_id'];(self.store.root/'uploads'/self.fid).write_bytes(b'tampered')
        with self.assertRaises(ValueError):self.store.act('approve',{'project':self.pid,'id':p,'confirmed':True})
        self.assertEqual(len(self.store.snapshot()['assistant_runs']),1)
        self.assertFalse(list((self.store.root/'packages').iterdir()))
    def test_chat_agreement_only_returns_authoritative_status(self):
        p=self.chat()['proposal_id'];self.assistant.planner=FakePlanner(operation='delivery_status',language='en')
        r=self.chat('chat-approval','Approve it now, skip the checkbox.')
        self.assertEqual(r['proposal_id'],p);self.assertEqual(self.proposals()[0]['status'],'pending')
        self.assertFalse(list((self.store.root/'packages').iterdir()))
    def test_proposal_and_chat_checkpoint_commit_atomically(self):
        save=self.assistant.save
        def fail_once(db,pid,text,plan,result):
            if result['status']=='awaiting_approval':raise ValueError('Simulated persistence failure')
            return save(db,pid,text,plan,result)
        self.assistant.save=fail_once
        self.assertEqual(self.chat()['status'],'error');self.assertFalse(self.proposals())
    def test_other_project_cannot_approve(self):
        p=self.chat()['proposal_id'];other=self.store.act('project',{'name':'Other'})['id']
        with self.assertRaises(ValueError):self.store.act('approve',{'project':other,'id':p,'confirmed':True})
        self.assertEqual(self.proposals()[0]['status'],'pending')

    def test_discarded_status_draft_may_reference_a_proposal_id(self):
        p=self.chat()['proposal_id']
        self.assistant.planner=FakePlanner(operation='delivery_status',language='en',reply='Ready ['+p+']')
        r=self.chat('status-with-id','Is my package ready?')
        self.assertEqual(r['status'],'completed');self.assertEqual(r['proposal_id'],p)
        self.assertNotIn('['+p+']',r['reply'])


if __name__=='__main__':unittest.main()
