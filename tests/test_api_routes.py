import unittest
from unittest.mock import patch
from tests.asgi_client import asgi_request
from tests.fixture_assets import fixture_application

class APIRouteTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets=fixture_application()
        cls.main=cls.assets.__enter__()
        cls.addClassCleanup(cls.assets.__exit__,None,None,None)
    async def request(self,path,params=None,**kw):
        return await asgi_request(self.main.app,path,params,**kw)
    async def test_health_and_home(self):
        status,data,_=await self.request('/api/health')
        self.assertEqual(status,200);self.assertTrue(data['model_ready'])
        status,html,_=await self.request('/')
        self.assertEqual(status,200);self.assertIn('CineMatch',html)
    async def test_home_page_is_revalidated_so_updates_show_up(self):
        status,_,headers=await self.request('/')
        self.assertEqual(status,200);self.assertEqual(headers.get('cache-control'),'no-cache')
    async def test_degraded_health_is_unavailable(self):
        for attr in ('sbert_embeddings','svd_features'):
            with self.subTest(attr=attr),patch.object(self.main.recommender,attr,None):
                status,data,_=await self.request('/api/health')
                self.assertEqual(status,503);self.assertEqual(data['status'],'degraded')
                status,_,_=await self.request('/api/recommend',{'title':'Inception','lang':'en'})
                self.assertEqual(status,503)
    async def test_bad_search_limits_rejected(self):
        for limit in (-1,0,51,100000):
            with self.subTest(limit=limit):
                status,_,_=await self.request('/api/search',{'q':'matrix','limit':limit})
                self.assertEqual(status,422)
    async def test_bad_language_and_mode_rejected(self):
        for path,params in [('/api/search',{'q':'matrix','lang':'invalid'}),('/api/popular',{'lang':'invalid'}),('/api/recommend',{'title':'Inception','mode':'invalid'}),('/api/recommend',{'title':'Inception','lang':'invalid'})]:
            with self.subTest(path=path,params=params):
                status,_,_=await self.request(path,params);self.assertEqual(status,422)
    async def test_oversized_query_rejected(self):
        status,_,_=await self.request('/api/search',{'q':'x'*501});self.assertEqual(status,422)
    async def test_existing_parameter_constraints(self):
        for params in ({'top_n':0},{'top_n':101},{'alpha':0.99},{'min_votes':-1}):
            status,_,_=await self.request('/api/recommend',{'title':'Inception',**params});self.assertEqual(status,422)
    async def test_recommendations_and_strict_vote_filter(self):
        status,data,_=await self.request('/api/recommend',{'title':'The Godfather','top_n':5,'lang':'en'})
        self.assertEqual(status,200);self.assertEqual(len(data['recommendations']),5)
        self.assertNotIn(data['target']['id'],[m['id'] for m in data['recommendations']])
        status,data,_=await self.request('/api/recommend',{'title':'The Godfather','min_votes':1000000000,'lang':'en'})
        self.assertEqual(status,200);self.assertEqual(data['recommendations'],[])
        self.assertEqual(data['meta']['returned_count'],0)
    async def test_exact_title(self):
        status,data,_=await self.request('/api/recommend',{'title':'It','top_n':1,'lang':'en'})
        self.assertEqual(status,200);self.assertEqual(data['target']['id'],82283)
    async def test_selected_same_title_movie_identity(self):
        status,data,_=await self.request('/api/recommend',{'title':'The Avengers','movie_id':9320,'top_n':1,'lang':'en'})
        self.assertEqual(status,200);self.assertEqual(data['target']['year'],'1998')
        status,data,_=await self.request('/api/movie',{'movie_id':9320,'lang':'en'})
        self.assertEqual(status,200);self.assertEqual(data['movie']['id'],9320)
        status,_,_=await self.request('/api/movie',{'movie_id':999999999,'lang':'en'})
        self.assertEqual(status,404)
    async def test_effective_weights_include_genre_and_cold_start(self):
        status,data,_=await self.request('/api/recommend',{'title':'The Dark Tower','mode':'sadece_svd','top_n':1,'lang':'en'})
        self.assertEqual(status,200)
        meta=data['meta']
        self.assertEqual(meta['svd_weight_pct'],0)
        self.assertAlmostEqual(meta['sbert_weight_pct'],72.25,places=2)
        self.assertAlmostEqual(meta['imdb_weight_pct'],12.75,places=2)
        self.assertEqual(meta['genre_weight_pct'],15)
    async def test_security_headers_and_host_validation(self):
        status,_,headers=await self.request('/')
        self.assertEqual(status,200)
        self.assertEqual(headers.get('x-content-type-options'),'nosniff')
        self.assertIn("script-src 'self'",headers.get('content-security-policy',''))
        status,_,_=await self.request('/',headers={'host':'attacker.invalid'})
        self.assertEqual(status,400)
    async def test_unknown_movie_and_pagination(self):
        status,_,_=await self.request('/api/recommend',{'title':'zzzxqv_no_such_movie_728391','lang':'en'})
        self.assertEqual(status,404)
        status,a,_=await self.request('/api/popular',{'limit':10,'offset':0,'lang':'en'})
        self.assertEqual(status,200)
        _,b,_=await self.request('/api/popular',{'limit':10,'offset':10,'lang':'en'})
        self.assertFalse({m['id'] for m in a['results']} & {m['id'] for m in b['results']})
    async def test_api_docs_scripts_are_allowed_by_nonce_policy(self):
        from html.parser import HTMLParser
        class Scripts(HTMLParser):
            def __init__(self):super().__init__();self.scripts=[]
            def handle_starttag(self,tag,attrs):
                if tag=='script':self.scripts.append(dict(attrs))
        for path in ('/docs','/redoc'):
            status,html,headers=await self.request(path)
            self.assertEqual(status,200)
            parser=Scripts();parser.feed(html)
            self.assertTrue(parser.scripts)
            csp=headers['content-security-policy']
            for script in parser.scripts:
                if script.get('src'):
                    from urllib.parse import urlsplit
                    self.assertIn('https://'+urlsplit(script['src']).netloc,csp)
                else:
                    self.assertTrue(script.get('nonce'))
                    self.assertIn("'nonce-"+script['nonce']+"'",csp)
        _,_,other_headers=await self.request('/docs')
        self.assertNotEqual(headers['content-security-policy'],other_headers['content-security-policy'])

    async def test_openapi_documents_success_fields_html_and_service_errors(self):
        status, schema, _ = await self.request('/openapi.json')
        self.assertEqual(status, 200)
        self.assertIn('text/html', schema['paths']['/']['get']['responses']['200']['content'])
        expected = {'/api/search': 'SearchResponse', '/api/recommend': 'RecommendationResponse',
                    '/api/movie': 'MovieResponse', '/api/popular': 'PopularResponse', '/api/health': 'HealthResponse'}
        for path, name in expected.items():
            response = schema['paths'][path]['get']['responses']['200']['content']['application/json']['schema']
            self.assertEqual(response.get('$ref'), '#/components/schemas/' + name)
            self.assertTrue(schema['components']['schemas'][name]['properties'])
        self.assertIn('503', schema['paths']['/api/health']['get']['responses'])
        self.assertIn('429', schema['paths']['/api/recommend']['get']['responses'])
        self.assertIn('404', schema['paths']['/api/movie']['get']['responses'])
if __name__=='__main__': unittest.main()

