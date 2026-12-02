import io
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
import web_sources as web
from app import Store
from element_search import ElementSearch, valid_preview
from reference_images import ReferenceService, fetch_thumbnail, normalize_cards
from providers import AccountSearch

WORK='https://www.pixiv.net/artworks/123'
PREVIEW='https://embed.pixiv.net/artwork.php?illust_id=123&mdate=456'


class PixivTests(unittest.TestCase):
    def test_embed_is_bound_to_specific_work_and_endpoint(self):
        self.assertTrue(web.pixiv_embed(PREVIEW,WORK))
        for url in (PREVIEW.replace('illust_id=123','illust_id=999'),PREVIEW+'&url=https://localhost/',PREVIEW+'&illust_id=123',PREVIEW.replace('embed.pixiv.net','embed.pixiv.net.evil.test'),PREVIEW.replace('https:','http:'),PREVIEW.replace('artwork.php','other.php'),PREVIEW+'#x',PREVIEW.replace('mdate=456','mdate=')):
            self.assertFalse(web.pixiv_embed(url,WORK),url)
        self.assertFalse(web.pixiv_embed(PREVIEW,'https://example.com/artworks/123'))

    def test_read_page_keeps_official_metadata_but_rejects_wrong_work(self):
        for preview,expected in ((PREVIEW,PREVIEW),(PREVIEW.replace('123','999'),'')):
            with patch.object(web,'fetch',return_value=(WORK,f'<meta property="og:image" content="{preview}"><meta property="og:title" content="Snow">','hash')):
                self.assertEqual(web.read_page(WORK)['preview_url'],expected)

    def test_original_metadata_is_read_before_candidate_display(self):
        class Web:
            def read_page(self,url):
                return {'url':url,'preview_url':PREVIEW,'preview_title':'Original title','text':'Public source text'}
        trace=[]
        candidates=ElementSearch(None,None,Web()).previews([{'url':WORK,'preview_url':'https://repost.example/image.jpg'}],'pixiv',trace)
        self.assertEqual(candidates[0]['preview_url'],PREVIEW)
        self.assertEqual(candidates[0]['preview_origin'],'public_page_metadata')
        self.assertTrue(valid_preview(candidates[0],'pixiv'))
        self.assertFalse(valid_preview(candidates[0],'pinterest'))
        self.assertEqual(trace[0]['action'],'read')

    def test_redirect_and_failed_read_never_publish_unverified_preview(self):
        class Web:
            def read_page(self,url):return {'url':'https://www.pixiv.net/artworks/999','preview_url':PREVIEW}
        self.assertEqual(ElementSearch(None,None,Web()).previews([{'url':WORK,'preview_url':PREVIEW,'preview_origin':'search_index'}],'pixiv',[]),[])

    def test_fetch_rejects_cross_work_and_redirect_host_before_network(self):
        with patch('reference_images.public_target') as dns:
            with self.assertRaises(ValueError):fetch_thumbnail(PREVIEW,'pixiv',WORK.replace('123','999'))
            dns.assert_not_called()
        response=unittest.mock.Mock(status=302)
        response.getheader.return_value='https://evil.test/image.jpg'
        conn=unittest.mock.Mock();conn.getresponse.return_value=response
        with patch('reference_images.public_target',return_value=(web.urlsplit(PREVIEW),'8.8.8.8')) as dns,patch('reference_images.PinnedHTTPS',return_value=conn):
            with self.assertRaises(ValueError):fetch_thumbnail(PREVIEW,'pixiv',WORK)
            self.assertEqual(dns.call_count,1)

    def test_import_caches_and_deduplicates_official_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store(directory);pid=store.act('project',{'name':'Test'})['id']
            raw=io.BytesIO();Image.new('RGB',(20,30)).save(raw,format='JPEG')
            service=ReferenceService(store,thumbnail_fetcher=lambda *args:raw.getvalue())
            try:
                with patch('reference_images.read_page',return_value={'preview_url':PREVIEW,'preview_title':'Snow'}):
                    for _ in range(2):self.assertEqual(service.run({'project':pid,'url':WORK},'reference-import')['count'],1)
                rows=Store(directory).snapshot()['reference_images'];self.assertEqual(len(rows),1)
                self.assertEqual(service.image(rows[0]['thumbnail']),(raw.getvalue(),'image/jpeg'))
            finally:service.browser.shutdown()

    def test_search_uses_existing_account_and_discards_model_image_urls(self):
        row={'url':WORK,'title':'Snow','snippet':'Snow scenery','preview_url':'https://repost.example/x','discovery_url':'https://public.example/article'}
        with patch('providers.CodexPlanner.generate',return_value=({'results':[row],'limitations':''},{'web_search_events':1})) as generate:
            result=AccountSearch().search_pixiv('snow site:pixiv.net')
        self.assertEqual(result[0]['preview_url'],'')
        self.assertTrue(generate.call_args.kwargs['public_search'])
        self.assertIn('search_query',generate.call_args.args[0])

    def test_capture_normalization_rejects_other_artwork_embed(self):
        self.assertEqual(len(normalize_cards([{'url':WORK,'preview_url':PREVIEW}],'pixiv')),1)
        self.assertEqual(normalize_cards([{'url':WORK,'preview_url':PREVIEW.replace('123','999')}],'pixiv'),[])
