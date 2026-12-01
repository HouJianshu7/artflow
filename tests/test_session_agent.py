import copy
import json
import tempfile
import unittest
from app import Store
from assistant import MemoAssistant
from session_agent import SessionWorkflow
from test_assistant import FakePlanner

def step(tool='describe',text='Draft a factual winter-study description.',ids=None):
    return {'title':text,'tool':tool,'input':text,'preference':'pinterest','note_ids':ids or []}
def plan(*steps):return {'action':'plan','summary':'Use the available facts.','question':'','steps':list(steps)}
class Model:
    def __init__(self,*values):self.values=list(values);self.calls=[]
    def generate(self,prompt,text,schema):
        self.calls.append(json.loads(text))
        return copy.deepcopy(self.values[min(len(self.calls)-1,len(self.values)-1)]),{'model':'test','input_tokens':1,'output_tokens':1}
class Draft:
    def __init__(self):self.calls=[]
    def run(self,data,kind):self.calls.append(data);return {'id':'draft-test','status':'draft','draft':'A planned winter study.','unknowns':[]}
class Search:
    def __init__(self):self.calls=[]
    def run(self,data):
        self.calls.append(data)
        return {'id':'research-test','status':'completed','sources':{} if len(self.calls)==1 else {'S1':{'preview_url':'https://i.pinimg.com/example.jpg'}},'unknowns':['No preview'] if len(self.calls)==1 else []}

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name);self.pid=self.store.act('project',{'name':'Session'})['id']
        self.store.act('note',{'project':self.pid,'kind':'idea','body':'Winter street illustration.'})
        self.nid=self.store.snapshot()['notes'][0]['id']
        self.model=Model(plan(step('describe',ids=[self.nid]),step('human','Check signature yourself.')))
        self.draft=Draft();self.search=Search()
        self.flow=SessionWorkflow(self.store,self.model,self.search,self.draft)
        self.assistant=MemoAssistant(self.store,FakePlanner(operation='plan_session',language='en'),session=self.flow)
    def create(self):
        return self.assistant.run({'project':self.pid,'request_id':'create-session','text':'Plan description and signature review.','language':'en'})
    def state(self):return json.loads(self.store.snapshot()['session_plans'][-1]['state'])
    def control(self,operation='continue_session',rid='continue-first',**kw):
        s=self.state()
        data={'project':self.pid,'id':s['id'],'step_id':s['steps'][0]['id'] if s['steps'] else '', 'request_id':rid,'operation':operation,'language':'en',**kw}
        if not hasattr(self,'controls'):self.controls={}
        self.controls.setdefault(rid,data)
        return self.assistant.session_action(self.controls[rid])
    def test_plan_creation_is_persistent_and_does_not_execute(self):
        r=self.create();self.assertEqual(r['tool'],'session_plan');self.assertEqual(len(self.state()['steps']),2)
        self.assertEqual(len(self.draft.calls),0)
        self.assertEqual(len(Store(self.tmp.name).snapshot()['session_plans']),1)
        self.assertEqual(r,self.create());self.assertEqual(len(self.model.calls),1)
    def test_continue_executes_one_step_and_preserves_human_boundary(self):
        self.create();self.control();s=self.state();self.assertEqual(len(s['completed']),1);self.assertEqual(s['status'],'ready')
        self.control(rid='next-human');self.assertEqual(self.state()['status'],'waiting_human')
        self.control('complete_session_step','confirm-human',confirmed=True)
        self.assertEqual(self.state()['status'],'completed');self.assertEqual(self.state()['completed'][-1]['confirmed_by'],'human')
        self.assertEqual(self.store.snapshot()['notes'][0]['done'],0);self.assertFalse(self.store.snapshot()['proposals'])
    def test_pause_and_reopen_resume(self):
        self.create();self.control('pause_session','pause-first');self.assertEqual(self.state()['status'],'paused')
        reopened=Store(self.tmp.name);self.assistant=MemoAssistant(reopened,session=SessionWorkflow(reopened,self.model,self.search,self.draft))
        self.control();self.assertEqual(len(self.state()['completed']),1)
    def test_action_replay_does_not_execute_again(self):
        self.create();self.control();self.control();self.assertEqual(len(self.draft.calls),1)
        self.assertEqual(len(self.store.snapshot()['assistant_runs']),2)
    def test_interrupted_command_replay_never_repeats_tool(self):
        self.create()
        def crash(data,kind):raise SystemExit('Simulated process interruption')
        self.draft.run=crash
        with self.assertRaises(SystemExit):self.control()
        self.assertEqual(self.state()['status'],'running')
        result=self.control()
        self.assertIn('not confirmed complete',result['reply']);self.assertFalse(self.state()['completed'])
    def test_failure_drives_actual_revision_and_second_search(self):
        self.model.values=[plan(step('search_images','winter street')),plan(step('search_images','Hokkaido snowy street'))]
        self.create();self.control();s=self.state()
        self.assertEqual(len(self.search.calls),2);self.assertEqual(s['status'],'completed')
        self.assertFalse(self.model.calls[1]['failed_attempts'][0]['outcome']['ok'])
        self.assertEqual(s['trace'][1]['stage'],'repair');self.assertEqual(len(s['attempts']),2)
    def test_repeated_failed_plan_stops(self):
        self.model.values=[plan(step('search_images','winter street'))]
        self.create();self.control();self.assertEqual(self.state()['status'],'blocked');self.assertEqual(len(self.search.calls),1)
    def test_failed_repair_cannot_relax_platform(self):
        revised=step('search_images','other');revised['preference']='open'
        self.model.values=[plan(step('search_images','winter')),plan(revised)]
        self.create();self.control();self.assertEqual(self.state()['status'],'blocked');self.assertEqual(len(self.search.calls),1)
    def test_unknown_tool_and_cross_project_note_rejected(self):
        for invalid in [step('approve'),step('recall',ids=['outside-project'])]:
            with self.assertRaises(ValueError):SessionWorkflow.validate(plan(invalid),[{'id':self.nid}])
    def test_cross_project_control_rejected(self):
        self.create();other=self.store.act('project',{'name':'Other'})['id']
        with self.assertRaises(ValueError):self.assistant.session_action({'project':other,'id':self.state()['id'],'request_id':'wrong-project','operation':'continue_session'})
        self.assertEqual(len(self.draft.calls),0)
    def test_changed_project_replans_before_execution(self):
        self.create();self.store.act('note',{'project':self.pid,'kind':'decision','body':'Only prepare description today.'})
        self.control();self.assertEqual(len(self.model.calls),2);self.assertIn('current project facts',self.model.calls[-1]['current_request'])
    def test_user_changes_goal_preserves_completed_and_replaces_remaining_steps(self):
        self.create();self.control()
        self.model.values.append(plan(step('human','Only inspect the signature in five minutes.')))
        self.assistant.run({'project':self.pid,'request_id':'change-goal','text':'Only five minutes left. Just keep signature review.','language':'en'})
        s=self.state();self.assertEqual(len(s['completed']),1);self.assertEqual(len(s['steps']),1)
        self.assertEqual(s['steps'][0]['tool'],'human');self.assertIn('five minutes',s['goal'])
    def test_removed_note_requires_new_goal_and_is_not_model_context(self):
        self.create();self.store.act('trash-note',{'project':self.pid,'id':self.nid})
        self.control();self.assertEqual(self.state()['status'],'needs_input');self.assertEqual(len(self.draft.calls),0)
        with self.store.db() as db:self.assertNotIn('Winter street',json.dumps(self.flow.model_context(db,self.pid)))
    def test_removed_note_stays_out_of_later_replanning_payloads(self):
        self.model.values=[plan(step('recall',ids=[self.nid]),step('human','Review'))]
        self.create();self.control()
        self.store.act('trash-note',{'project':self.pid,'id':self.nid})
        self.model.values.append(plan(step('human','Check signature')))
        for rid in ['new-clean-goal','revise-clean-goal']:
            self.assistant.run({'project':self.pid,'request_id':rid,'text':'Only plan my manual signature check.','language':'en'})
        self.assertNotIn('Winter street illustration.',json.dumps(self.model.calls[-1]))
        self.assertTrue(self.state()['archived_progress'])
    def test_human_step_is_never_automatically_complete(self):
        self.model.values=[plan(step('human','Check signature'))];self.create();self.control()
        self.control('complete_session_step','no-confirmation')
        self.assertFalse(self.state()['completed']);self.assertEqual(self.state()['status'],'blocked')
    def test_stale_step_control_is_rejected(self):
        self.create();old=self.state()['steps'][0]['id'];self.control()
        with self.assertRaises(ValueError):self.control(rid='stale-control',step_id=old)
    def test_budget_limits_repair_to_two_revisions(self):
        self.model.values=[plan(step('recall',str(i))) for i in range(4)]
        self.create();self.control();self.assertEqual(len(self.model.calls),3);self.assertEqual(len(self.state()['attempts']),3)
        self.assertEqual(self.state()['status'],'blocked')

if __name__=='__main__':unittest.main()
