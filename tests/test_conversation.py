import json
import tempfile
import unittest
from unittest.mock import patch
from app import Store
from assistant import MemoAssistant
from drafting import DraftService
from test_assistant import FakePlanner


class CapturePlanner(FakePlanner):
    def plan(self, text):
        self.context=json.loads(text)
        return super().plan(text)


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name)
        self.pid=self.store.act('project',{'name':'Current'})['id']

    def run_chat(self, planner, text, key='request-first', **services):
        return MemoAssistant(self.store,planner,**services).run({'project':self.pid,'text':text,'request_id':key,'language':'en'})

    def test_pending_question_and_history_survive_reopen_and_are_project_scoped(self):
        self.run_chat(FakePlanner(operation='clarify',pending='note_content',reply='What would you like to remember?'),'Remember something')
        other=self.store.act('project',{'name':'Other'})['id']
        self.store.act('note',{'project':other,'kind':'idea','body':'OTHER_PROJECT_SENTINEL'})
        self.store=Store(self.tmp.name)
        planner=CapturePlanner(operation='remember',body='A rainy street',kind='idea',language='en')
        result=self.run_chat(planner,'A rainy street','request-next')
        self.assertEqual(planner.context['pending'],'note_content')
        self.assertEqual(planner.context['history'][-1]['user_text'],'Remember something')
        self.assertNotIn('OTHER_PROJECT_SENTINEL',json.dumps(planner.context))
        self.assertEqual(result['sources'][0]['body'],'A rainy street')

    def test_semantic_note_selection_returns_original_evidence(self):
        self.store.act('note',{'project':self.pid,'kind':'todo','body':'Add umbrella highlights'})
        note=self.store.snapshot()['notes'][0]
        result=self.run_chat(FakePlanner(note_ids=[note['id']],query='reflections',reply='Umbrella highlights remain unfinished.',language='en'),'Any notes about reflections?')
        self.assertEqual(result['sources'][0]['body'],note['body'])
        self.assertIn('unfinished',result['reply'])

    def test_foreign_note_selection_and_false_citation_are_rejected(self):
        other=self.store.act('project',{'name':'Other'})['id']
        self.store.act('note',{'project':other,'kind':'idea','body':'OTHER_PROJECT_SENTINEL'})
        nid=self.store.snapshot()['notes'][0]['id']
        for i,planner in enumerate([FakePlanner(note_ids=[nid]),FakePlanner(reply='Found ['+nid+']')]):
            result=self.run_chat(planner,'Recall',f'request-{i:04}')
            self.assertEqual(result['status'],'error')
            self.assertNotIn('OTHER_PROJECT_SENTINEL',result['reply'])

    def test_search_dispatch_propagates_scope_language_and_is_idempotent(self):
        class Search:
            calls=[]
            def run(inner,data):
                inner.calls.append(data)
                return {'id':'research-1','status':'incomplete','sources':{}}
        search=Search();planner=FakePlanner(operation='search_images',query='rainy city',preference='pixiv',language='en')
        a=self.run_chat(planner,'Find Pixiv references',researcher=search)
        b=self.run_chat(planner,'Find Pixiv references',researcher=search)
        self.assertEqual(a,b);self.assertEqual(len(search.calls),1)
        self.assertEqual(search.calls[0]['preference'],'pixiv')
        self.assertEqual(search.calls[0]['language'],'en')
        self.assertEqual(a['research_id'],'research-1')
        self.assertEqual(self.store.snapshot()['reference_images'],[])

    def test_description_gets_original_selected_notes_and_cannot_approve(self):
        self.store.act('note',{'project':self.pid,'kind':'idea','body':'Rainy city practice'})
        nid=self.store.snapshot()['notes'][0]['id']
        class Model:
            def generate(inner,prompt,text,schema):
                inner.prompt=prompt;inner.input=json.loads(text)
                return {'draft':'A planned rainy city study.','unknowns':[]},{}
        model=Model()
        result=self.run_chat(FakePlanner(operation='describe',note_ids=[nid],language='en'),'Draft from my notes',drafter=DraftService(self.store,model))
        self.assertEqual(model.input['project_notes'][0]['body'],'Rainy city practice')
        self.assertIn('English',model.prompt)
        self.assertEqual(result['draft'],'A planned rainy city study.')
        self.assertEqual(self.store.snapshot()['proposals'],[])
        self.assertEqual(self.store.snapshot()['delivery_rules'],[])

    def test_direct_description_rejects_other_project_notes(self):
        other=self.store.act('project',{'name':'Other'})['id']
        self.store.act('note',{'project':other,'kind':'idea','body':'secret'})
        nid=self.store.snapshot()['notes'][0]['id']
        with self.assertRaises(ValueError):
            DraftService(self.store).run({'project':self.pid,'brief':'Draft','note_ids':[nid]},'description')

    def test_context_budget_exposes_limit_without_overflow(self):
        for i in range(8):
            self.store.act('note',{'project':self.pid,'kind':'idea','body':str(i)+'x'*3999})
        planner=CapturePlanner()
        result=self.run_chat(planner,'Recall')
        self.assertTrue(result['context_limited'])
        self.assertLessEqual(sum(len(n['body']) for n in planner.context['notes']),24000)

    def test_invalid_language_never_calls_model(self):
        planner=FakePlanner()
        with self.assertRaises(ValueError):
            MemoAssistant(self.store,planner).run({'project':self.pid,'text':'Hello','language':'invalid','request_id':'request-test'})
        self.assertEqual(planner.calls,0)

    def test_note_and_execution_record_are_atomic(self):
        agent=MemoAssistant(self.store,FakePlanner(operation='remember',body='Rain'))
        original=agent.save
        attempts=[]
        def fail_once(*args):
            attempts.append(True)
            if len(attempts)==1:raise RuntimeError('Simulated record failure')
            return original(*args)
        with patch.object(agent,'save',side_effect=fail_once):
            result=agent.run({'project':self.pid,'text':'Remember Rain','request_id':'request-atomic'})
        self.assertEqual(result['status'],'error')
        self.assertFalse(self.store.snapshot()['notes'])
