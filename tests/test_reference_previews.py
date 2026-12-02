import unittest
from unittest.mock import patch
import web_sources as web

class PreviewTests(unittest.TestCase):
    def test_preview_is_from_page_metadata(self):
        html='<meta property="og:image" content="https://i.pinimg.com/a.jpg"><meta property="og:title" content="Rain"><p>Original page</p>'
        with patch.object(web,'fetch',return_value=('https://www.pinterest.com/pin/123/',html,'hash')):
            result=web.read_page('https://www.pinterest.com/pin/123/')
        self.assertEqual(result['preview_url'],'https://i.pinimg.com/a.jpg')
        self.assertEqual(result['preview_title'],'Rain')
        self.assertIn('Original page',result['text'])
    def test_arbitrary_image_hosts_are_rejected(self):
        for url in ('http://i.pinimg.com/a','https://pinimg.com.evil.test/a','https://127.0.0.1/a','https://user@i.pinimg.com/a','https://i.pinimg.com:8080/a'):
            self.assertFalse(web.safe_preview(url))
        self.assertTrue(web.safe_preview('https://i.pximg.net/a.jpg'))
    def test_preferred_search_restricts_candidates(self):
        hit={'url':'https://www.pinterest.com/pin/123/','title':'rain','snippet':''}
        with patch.object(web,'account_image_search',return_value=[hit,dict(hit,url='https://evil.test/pin/123/')]) as search:
            result=web.search_reference('rain')
        self.assertEqual(result,[hit])
        self.assertEqual(search.call_count,2)
        self.assertIn('site:pixiv.net',search.call_args.args[0])
    def test_untrusted_metadata_is_not_an_image_url(self):
        with patch.object(web,'fetch',return_value=('https://www.pixiv.net/artworks/123','<meta property="og:image" content="https://localhost/a">','hash')):
            self.assertEqual(web.read_page('https://www.pixiv.net/artworks/123')['preview_url'],'')

    def test_report_distinguishes_unrelated_index_results(self):
        with patch.dict('os.environ', {'ARTFLOW_BRAVE_API_KEY': ''}), patch.object(web,'account_image_search',return_value=[{'url':'https://weather.example/rain','title':'weather','snippet':''}]):
            hits, report=web.reference_search_report('rain street')
        self.assertEqual(hits,[])
        self.assertEqual(len(report),2)
        self.assertEqual(report[0]['status'],'off_domain_or_non_artwork')
        self.assertEqual(report[0]['raw_count'],1)

    def test_official_image_index_normalizes_and_filters_sources(self):
        rows=[{'url':'https://pixiv.net/en/artworks/123?x=y','title':'Rain','preview_url':'https://i.pximg.net/a.jpg','preview_origin':'search_index'},
              {'url':'https://pixiv.net.evil.test/artworks/123','title':'Fake'},
              {'url':'https://www.pixiv.net/tags/rain','title':'Tag'}]
        with patch.dict('os.environ',{'ARTFLOW_BRAVE_API_KEY':'test-secret'}),patch.object(web,'account_image_search',return_value=rows):
            hits, report=web.reference_search_report('雨 街','pixiv')
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]['url'],'https://www.pixiv.net/artworks/123')
        self.assertNotIn('test-secret',str(report))

    def test_mismatched_index_image_host_is_rejected(self):
        row={'url':'https://www.pinterest.com/pin/123/','title':'Rain','snippet':'','preview_url':'https://i.pximg.net/a.jpg'}
        with patch.object(web,'account_image_search',return_value=[row]):
            hits,_=web.reference_search_report('rain','pinterest')
        self.assertNotIn('preview_url',hits[0])

    def test_image_index_preview_is_not_a_verified_citation(self):
        from research import Researcher
        with self.assertRaises(ValueError):
            Researcher.citations([{'claim':'Rain','source_id':'S1','quote':'An invented source quote','purpose':'Reference'}],{'S1':{'read':False,'preview_origin':'search_index','preview_url':'https://i.pinimg.com/a.jpg'}})

    def test_paid_provider_never_selected_even_with_old_key(self):
        with patch.dict('os.environ',{'ARTFLOW_BRAVE_API_KEY':'old-key'}),patch.object(web,'account_image_search',return_value=[]):
            _,report=web.reference_search_report('rain')
        self.assertFalse(hasattr(web,'brave_images'))
        self.assertTrue(all(r['provider'] in ('chatgpt-image-search','chatgpt-artwork-search') for r in report))
