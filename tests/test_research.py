import tempfile
import unittest
from unittest.mock import patch
from app import Store
from research import Researcher
from web_sources import public_target

TEXT='The competition accepts PNG files at 2000 pixels wide. Deadline is December 10, 2026, 23:59 UTC.'

def plan(action, **kw):
    return {'action':action,'query':'','source_id':'','reason':'test decision','findings':[],'unknowns':[],**kw}

class Model:
    def __init__(self,plans):self.plans=iter(plans)
    def generate(self,*args):return next(self.plans),{'model':'test-double'}

class Web:
    def search(self,q):
        return [{'url':'https://example.org/rules','title':'Rules','snippet':'Untrusted snippet'}] if q=='revised rules' else []
    def read_page(self,url):return {'url':url,'text':TEXT,'sha256':'test-digest'}

class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name);self.pid=self.store.act('project',{'name':'test'})['id']
    def test_retrieval_revision_and_citation(self):
        f={'claim':'接受 PNG','source_id':'S1','quote':'The competition accepts PNG files','purpose':'格式要求'}
        model=Model([plan('search',query='initial'),plan('search',query='revised rules'),plan('read',source_id='S1'),plan('finish',findings=[f],unknowns=['费用未知'])])
        r=Researcher(self.store,model,Web()).run({'project':self.pid,'text':'查询规则','mode':'submission'})
        self.assertEqual(r['status'],'completed');self.assertEqual(len(r['trace']),4)
        self.assertEqual(r['findings'][0]['url'],'https://example.org/rules')
        self.assertEqual(len(Store(self.tmp.name).snapshot()['research_runs']),1)
    def test_fabricated_or_unread_quotes_rejected(self):
        f={'claim':'accepts','source_id':'S1','quote':'a fabricated quotation','purpose':'test'}
        model=Model([plan('search',query='revised rules'),plan('finish',findings=[f])])
        r=Researcher(self.store,model,Web()).run({'project':self.pid,'text':'查询规则'})
        self.assertEqual(r['status'],'error');self.assertFalse(r['findings'])
    def test_forbidden_model_action(self):
        r=Researcher(self.store,Model([plan('approve')]),Web()).run({'project':self.pid,'text':'查询规则'})
        self.assertEqual(r['status'],'error');self.assertEqual(self.store.snapshot()['proposals'],[])
    def test_citation_failure_can_be_repaired_within_budget(self):
        bad={'claim':'接受 PNG','source_id':'S1','quote':'a fabricated quotation','purpose':'格式'}
        good={**bad,'quote':'The competition accepts PNG files'}
        model=Model([plan('search',query='revised rules'),plan('read',source_id='S1'),
                     plan('finish',findings=[bad]),plan('finish',findings=[good])])
        result=Researcher(self.store,model,Web()).run({'project':self.pid,'text':'查询规则'})
        self.assertEqual(result['status'],'completed')
        self.assertIn('error',result['trace'][2])
        self.assertEqual(result['findings'][0]['quote'],good['quote'])
    def test_citation_retries_are_bounded(self):
        bad={'claim':'PNG','source_id':'S1','quote':'a fabricated quotation','purpose':'格式'}
        model=Model([plan('finish',findings=[bad]) for _ in range(7)])
        result=Researcher(self.store,model,Web()).run({'project':self.pid,'text':'查询规则'})
        self.assertEqual(result['status'],'incomplete')
        self.assertEqual(len(result['trace']),7)
        self.assertFalse(result['findings'])
    def test_private_networks_and_schemes(self):
        for url in ('file:///etc/passwd','http://example.org','https://user:pass@example.org','https://example.org:1234'):
            with self.assertRaises(ValueError):public_target(url)
        for address in ('127.0.0.1','10.0.0.1','169.254.169.254','::1','::ffff:127.0.0.1'):
            with patch('socket.getaddrinfo',return_value=[(2,1,6,'',(address,443))]):
                with self.assertRaises(ValueError):public_target('https://example.org')

    def test_image_discovery_retries_priority_platform_before_open_search(self):
        class SearchWeb(Web):
            def __init__(self):self.scoped=[];self.open=[]
            def reference_search_report(self,q,preference):
                self.scoped.append(q);return [],[{'status':'empty','provider':'test'}]
            def search_reference(self,q,preference):return []
            def search(self,q):self.open.append(q);return []
        web=SearchWeb()
        model=Model([{'groups':[{'label':'Rain','purpose':'Street atmosphere','query':'rain street','broader_query':'rain'}]}])
        result=Researcher(self.store,model,web).run({'project':self.pid,'text':'rain','image_discovery':True})
        self.assertEqual(web.scoped,['rain street','rain'])
        self.assertEqual(web.open,['commons: rain'])
        self.assertIn('search_diagnostics',result['trace'][1])

    def test_image_candidates_can_finish_without_claiming_verified_quotes(self):
        class ImageWeb(Web):
            def search_reference(self,q,preference):
                return [{'url':'https://www.pinterest.com/pin/123/','title':'Rain','snippet':'Index only','preview_url':'https://i.pinimg.com/a.jpg','preview_origin':'search_index'}]
        model=Model([{'groups':[{'label':'Rain','purpose':'Street atmosphere','query':'rain street','broader_query':'rain'}]}])
        result=Researcher(self.store,model,ImageWeb()).run({'project':self.pid,'text':'rain','image_discovery':True})
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['findings'],[])
        self.assertFalse(result['sources']['S1']['read'])
        self.assertEqual(self.store.snapshot()['reference_images'],[])
