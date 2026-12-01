import base64
import json
import tempfile
import unittest
from app import Store
from assistant import MemoAssistant
from test_assistant import FakePlanner
from test_conversation import CapturePlanner


class TrashTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Store(self.tmp.name);self.pid=self.s.act('project',{'name':'Artwork'})['id']
        self.s.act('note',{'project':self.pid,'kind':'todo','body':'PRIVATE_NOTE_TO_DELETE'})
        self.nid=self.s.snapshot()['notes'][0]['id']
        self.s.act('upload',{'project':self.pid,'name':'art.txt','content':base64.b64encode(b'original bytes').decode()})
        self.fid=self.s.snapshot()['files'][0]['id']

    def act(self,action,**kwargs):return self.s.act(action,{'project':self.pid,**kwargs})

    def test_project_delete_restore_preserves_data_and_files_across_restart(self):
        self.act('trash-project');self.act('trash-project')
        self.assertFalse(self.s.snapshot()['projects']);self.assertFalse(self.s.snapshot()['notes']);self.assertFalse(self.s.snapshot()['files'])
        self.assertEqual(len(self.s.snapshot()['trash']),1)
        self.s=Store(self.tmp.name)
        self.act('restore-project');self.act('restore-project')
        self.assertEqual(self.s.snapshot()['notes'][0]['id'],self.nid)
        self.assertEqual((self.s.root/'uploads'/self.fid).read_bytes(),b'original bytes')
        self.assertFalse(self.s.snapshot()['trash'])

    def test_deleted_project_blocks_actions_and_package_downloads(self):
        proposal=self.act('preview',files=[self.fid])['id']
        self.act('approve',id=proposal,confirmed=True)
        self.act('trash-project')
        with self.assertRaises(ValueError):self.act('note',kind='idea',body='new')
        with self.assertRaises(ValueError):self.s.package(proposal)
        with self.assertRaises(ValueError):MemoAssistant(self.s,FakePlanner()).run({'project':self.pid,'text':'Recall','request_id':'blocked-request'})
        self.act('restore-project')
        self.assertTrue(self.s.package(proposal))

    def test_note_deletion_excludes_memory_history_and_new_preview(self):
        MemoAssistant(self.s,FakePlanner(operation='remember',body='PRIVATE_NOTE_TO_DELETE')).run({'project':self.pid,'text':'PRIVATE_NOTE_TO_DELETE','request_id':'history-test'})
        # Delete both copies so no active record contains the test content.
        for n in self.s.snapshot()['notes']:self.act('trash-note',id=n['id'])
        planner=CapturePlanner()
        MemoAssistant(self.s,planner).run({'project':self.pid,'text':'Recall','request_id':'recall-test'})
        self.assertNotIn('PRIVATE_NOTE_TO_DELETE',json.dumps(planner.context))
        self.assertEqual(planner.context['history'],[])
        proposal=self.act('preview',files=[self.fid])['id']
        manifest=json.loads(next(p for p in self.s.snapshot()['proposals'] if p['id']==proposal)['manifest'])
        self.assertEqual(manifest['open_todos'],[])

    def test_note_restore_keeps_pending_proposals_stale(self):
        proposal=self.act('preview',files=[self.fid])['id']
        self.act('trash-note',id=self.nid);self.act('trash-note',id=self.nid)
        with self.assertRaises(ValueError):self.act('complete',id=self.nid)
        self.act('restore-note',id=self.nid)
        self.assertEqual(len(self.s.snapshot()['notes']),1)
        with self.assertRaises(ValueError):self.act('approve',id=proposal,confirmed=True)

    def test_foreign_note_and_child_restore_under_deleted_project_rejected(self):
        other=self.s.act('project',{'name':'Other'})['id']
        with self.assertRaises(ValueError):self.s.act('trash-note',{'project':other,'id':self.nid})
        self.act('trash-note',id=self.nid);self.act('trash-project')
        self.assertEqual([r['kind'] for r in self.s.snapshot()['trash']],['project'])
        with self.assertRaises(ValueError):self.act('restore-note',id=self.nid)
        self.act('restore-project')
        self.assertEqual([r['kind'] for r in self.s.snapshot()['trash']],['note'])
        self.assertFalse(self.s.snapshot()['notes'])

    def test_deletion_during_model_planning_prevents_stale_write(self):
        parent=self
        class RacingPlanner(FakePlanner):
            def plan(self,text):
                parent.act('trash-note',id=parent.nid)
                return super().plan(text)
        result=MemoAssistant(self.s,RacingPlanner(operation='remember',body='PRIVATE_NOTE_TO_DELETE')).run(
            {'project':self.pid,'text':'Save that again','request_id':'race-request'})
        self.assertEqual(result['status'],'error')
        self.assertFalse(self.s.snapshot()['notes'])

    def test_existing_database_migrates_without_changing_notes(self):
        with self.s.db() as db:db.execute('DROP TABLE trash')
        self.s=Store(self.tmp.name)
        self.assertEqual(self.s.snapshot()['notes'][0]['id'],self.nid)
        self.assertEqual(self.s.snapshot()['trash'],[])
