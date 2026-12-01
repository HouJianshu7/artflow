import json
import tempfile
import unittest
from unittest.mock import patch
from app import Store
from assistant import MemoAssistant
from test_assistant import FakePlanner


class BatchNoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name);self.pid=self.store.act('project',{'name':'Batch test'})['id']

    def run_batch(self,items,text='记下：雨夜城市，黄色雨衣',request='batch-request-001',**kwargs):
        return MemoAssistant(self.store,FakePlanner(operation='remember',notes=items,**kwargs)).run(
            {'project':self.pid,'text':text,'request_id':request})

    def test_batch_saved_once_and_survives_reopen(self):
        items=[{'kind':'idea','body':'雨夜城市'},{'kind':'idea','body':'黄色雨衣'},{'kind':'idea','body':'雨夜城市'}]
        first=self.run_batch(items)
        self.assertEqual(first['saved_count'],2)
        self.assertIn('1. 雨夜城市\n2. 黄色雨衣',first['reply'])
        self.store=Store(self.tmp.name)
        self.assertEqual(first,self.run_batch(items))
        self.assertEqual(len(self.store.snapshot()['notes']),2)

    def test_invalid_member_rejects_entire_batch(self):
        result=self.run_batch([{'kind':'idea','body':'雨夜城市'},{'kind':'idea','body':'杜撰的红色汽车'}])
        self.assertEqual(result['status'],'error')
        self.assertFalse(self.store.snapshot()['notes'])

    def test_batch_can_split_prior_user_statement_after_restart(self):
        MemoAssistant(self.store,FakePlanner(operation='clarify',reply='Save or search?')).run(
            {'project':self.pid,'text':'雨夜城市，黄色雨衣','request_id':'previous-request'})
        self.store=Store(self.tmp.name)
        result=self.run_batch([{'kind':'idea','body':'雨夜城市'},{'kind':'idea','body':'黄色雨衣'}],text='把刚才的描述拆成几条备忘')
        self.assertEqual(result['saved_count'],2)

    def test_existing_note_can_be_split_without_deleting_original(self):
        self.store.act('note',{'project':self.pid,'kind':'idea','body':'雨夜城市，黄色雨衣'})
        result=self.run_batch([{'kind':'idea','body':'雨夜城市'},{'kind':'idea','body':'黄色雨衣'}],text='将项目想法拆成两条')
        self.assertEqual(result['saved_count'],2)
        self.assertEqual(len(self.store.snapshot()['notes']),3)

    def test_batch_cannot_copy_foreign_project_text(self):
        other=self.store.act('project',{'name':'Other'})['id']
        self.store.act('note',{'project':other,'kind':'idea','body':'FOREIGN_SENTINEL'})
        result=self.run_batch([{'kind':'idea','body':'FOREIGN_SENTINEL'}],text='拆成备忘')
        self.assertEqual(result['status'],'error')
        self.assertFalse([n for n in self.store.snapshot()['notes'] if n['project']==self.pid])

    def test_oversized_or_conflicting_batch_rejected(self):
        for i,(items,extra) in enumerate([
            ([{'kind':'idea','body':'雨夜城市'}]*21,{}),
            ([{'kind':'idea','body':'雨夜城市'}],{'body':'黄色雨衣'}),
            ([{'kind':'admin','body':'雨夜城市'}],{})]):
            self.assertEqual(self.run_batch(items,request=f'batch-invalid-{i}',**extra)['status'],'error')
        self.assertFalse(self.store.snapshot()['notes'])

    def test_record_failure_rolls_back_all_notes(self):
        agent=MemoAssistant(self.store,FakePlanner(operation='remember',notes=[{'kind':'idea','body':'雨夜城市'},{'kind':'idea','body':'黄色雨衣'}]))
        save=agent.save;attempts=[]
        def fail_once(*args):
            attempts.append(True)
            if len(attempts)==1:raise RuntimeError('Simulated audit record failure')
            return save(*args)
        with patch.object(agent,'save',side_effect=fail_once):
            result=agent.run({'project':self.pid,'text':'雨夜城市，黄色雨衣','request_id':'batch-atomic-test'})
        self.assertEqual(result['status'],'error')
        self.assertFalse(self.store.snapshot()['notes'])
