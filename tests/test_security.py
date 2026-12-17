import asyncio
import unittest
from fastapi import FastAPI
from tests.asgi_client import asgi_request
from tests.fixture_assets import fixture_application

class SecurityTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets=fixture_application()
        cls.main=cls.assets.__enter__()
        cls.addClassCleanup(cls.assets.__exit__,None,None,None)
    async def test_client_rate_limit_has_retry_after_and_health_stays_available(self):
        main=self.main
        codes=[]
        for _ in range(121):
            status,_,headers=await asgi_request(main.app,'/api/search',{'q':'x'},client='127.0.0.88')
            codes.append(status)
        self.assertEqual(codes[-1],429)
        self.assertGreaterEqual(int(headers['retry-after']),1)
        status,_,_=await asgi_request(main.app,'/api/health',client='127.0.0.88')
        self.assertEqual(status,200)
    async def test_untrusted_origin_does_not_receive_cors_permission(self):
        main=self.main
        _,_,headers=await asgi_request(main.app,'/api/health',headers={'origin':'https://attacker.invalid'})
        self.assertNotIn('access-control-allow-origin',headers)
    async def test_concurrent_admission_rejects_and_recovers_without_blocking_health(self):
        from security import SecurityMiddleware
        started=asyncio.Event();release=asyncio.Event()
        async def endpoint(scope,receive,send):
            if scope['path']!='/api/health':
                started.set();await release.wait()
            await send({'type':'http.response.start','status':200,'headers':[]})
            await send({'type':'http.response.body','body':b'{}'})
        app=SecurityMiddleware(endpoint,max_inflight=1)
        first=asyncio.create_task(asgi_request(app,'/api/work'))
        await started.wait()
        status,_,headers=await asgi_request(app,'/api/work')
        self.assertEqual(status,503);self.assertEqual(headers['retry-after'],'1')
        status,_,_=await asgi_request(app,'/api/health');self.assertEqual(status,200)
        release.set();self.assertEqual((await first)[0],200)
        self.assertEqual((await asgi_request(app,'/api/work'))[0],200)
    async def test_exception_releases_admission_slot(self):
        from security import SecurityMiddleware
        async def endpoint(scope,receive,send):
            if scope['path']=='/api/fail':raise RuntimeError('controlled failure')
            await send({'type':'http.response.start','status':200,'headers':[]})
            await send({'type':'http.response.body','body':b'{}'})
        app=SecurityMiddleware(endpoint,max_inflight=1)
        with self.assertRaises(RuntimeError):await asgi_request(app,'/api/fail')
        self.assertEqual((await asgi_request(app,'/api/recovered'))[0],200)
    async def test_rate_window_expires_and_long_uri_is_bounded(self):
        from security import SecurityMiddleware
        now=[0.0]
        async def endpoint(scope,receive,send):
            await send({'type':'http.response.start','status':200,'headers':[]})
            await send({'type':'http.response.body','body':b'{}'})
        app=SecurityMiddleware(endpoint,rate_limit=2,window=10,clock=lambda:now[0])
        self.assertEqual((await asgi_request(app,'/api/test'))[0],200)
        self.assertEqual((await asgi_request(app,'/api/test'))[0],200)
        self.assertEqual((await asgi_request(app,'/api/test'))[0],429)
        now[0]=11
        self.assertEqual((await asgi_request(app,'/api/test'))[0],200)
        self.assertEqual((await asgi_request(app,'/api/test',{'q':'x'*5000}))[0],414)
if __name__=='__main__':unittest.main()

