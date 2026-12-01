import tempfile
import unittest
from app import Store
from research import Researcher
from element_search import ElementSearch

GROUPS=[{'label':'北海道冬季','purpose':'场景','query':'Hokkaido winter scenery','broader_query':'Hokkaido snow'},
        {'label':'JK制服','purpose':'服装','query':'Japanese school uniform','broader_query':'sailor uniform'},
        {'label':'围巾','purpose':'配饰','query':'scarf folds','broader_query':'scarf'}]
def hit(number):return {'url':f'https://www.pinterest.com/pin/{number}/','title':'Reference','snippet':'Index metadata',
                       'preview_url':f'https://i.pinimg.com/{number}.jpg','preview_origin':'search_index'}
class Model:
    def __init__(self,groups=GROUPS):self.groups=groups
    def generate(self,*args):return {'groups':self.groups},{'model':'test-double'}

class ElementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Store(self.tmp.name);self.pid=self.s.act('project',{'name':'Test'})['id']
    def run_search(self,web,preference='pinterest',model=None):
        return Researcher(self.s,model or Model(),web).run({'project':self.pid,'text':'北海道冬季 JK制服 围巾',
            'mode':'reference','image_discovery':True,'preference':preference})

    def test_every_element_searched_without_joint_condition(self):
        class Web:
            calls=[]
            def reference_search_report(inner,q,p):
                inner.calls.append((q,p));index=[g['query'] for g in GROUPS].index(q)
                return [hit(index+1)],[]
        web=Web();r=self.run_search(web)
        self.assertEqual({q for q,p in web.calls},{g['query'] for g in GROUPS})
        self.assertEqual(r['status'],'completed')
        self.assertEqual([len(g['source_ids']) for g in r['groups']],[1,1,1])
        self.assertFalse(self.s.snapshot()['reference_images'])

    def test_empty_group_does_not_discard_other_groups_or_change_platform(self):
        class Web:
            calls=[]
            def reference_search_report(inner,q,p):
                inner.calls.append((q,p))
                return ([] if 'Hokkaido' in q else [hit(2 if 'uniform' in q else 3)]),[]
            def search(inner,q):raise AssertionError('Single-platform requests cannot fall back')
        web=Web();r=self.run_search(web)
        self.assertEqual(r['status'],'partial')
        self.assertEqual(r['groups'][0]['status'],'empty')
        self.assertEqual(len(r['sources']),2)
        self.assertIn(('Hokkaido snow','pinterest'),web.calls)

    def test_failed_group_does_not_abort_others(self):
        class Web:
            def reference_search_report(inner,q,p):
                if 'Hokkaido' in q:raise TypeError('Unexpected adapter failure')
                return [hit(2)],[]
        r=self.run_search(Web())
        self.assertEqual(r['status'],'partial')
        self.assertEqual(r['groups'][0]['status'],'error')

    def test_shared_image_retains_group_membership_and_single_source(self):
        class Web:
            def reference_search_report(inner,q,p):return [hit(10)],[]
        r=self.run_search(Web())
        self.assertEqual(len(r['sources']),1)
        self.assertEqual(r['sources']['S1']['group_ids'],['G1','G2','G3'])
        self.assertTrue(all(g['source_ids']==['S1'] for g in r['groups']))

    def test_invalid_platform_and_untrusted_preview_excluded(self):
        class Web:
            def reference_search_report(inner,q,p):return [hit(1),{**hit(2),'preview_url':'https://example.org/a.jpg'}],[]
        r=self.run_search(Web(),preference='pixiv')
        self.assertEqual(r['status'],'incomplete');self.assertFalse(r['sources'])

    def test_group_budget_and_language_prompt(self):
        with self.assertRaises(ValueError):ElementSearch.validate({'groups':GROUPS*3})
        class CapturingModel(Model):
            def generate(inner,prompt,text,schema):
                self.assertIn('English',prompt)
                return super().generate(prompt,text,schema)
        class Web:
            def reference_search_report(inner,q,p):return [hit(1)],[]
        r=self.run_search(Web(),model=CapturingModel())
        self.assertEqual(len(r['groups']),3)
