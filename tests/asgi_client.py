"""Minimal ASGI HTTP client: exercises the real app without optional httpx packages."""
import asyncio
import json
from urllib.parse import urlencode

async def asgi_request(app, path, params=None, *, method='GET', headers=None, client='127.0.0.1'):
    messages = []
    complete = asyncio.Event()
    supplied = False
    scope = {'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},
             'http_version':'1.1','method':method,'scheme':'http','path':path,
             'raw_path':path.encode(),'query_string':urlencode(params or {}).encode(),
             'root_path':'','headers':[(b'host',(headers or {}).get('host','testserver').encode())]+[(k.lower().encode(),v.encode()) for k,v in (headers or {}).items() if k.lower()!='host'],
             'server':('testserver',80),'client':(client,1234)}
    async def receive():
        nonlocal supplied
        if not supplied:
            supplied=True
            return {'type':'http.request','body':b'','more_body':False}
        await complete.wait()
        return {'type':'http.disconnect'}
    async def send(message):
        messages.append(message)
        if message['type']=='http.response.body' and not message.get('more_body',False):
            complete.set()
    await asyncio.wait_for(app(scope,receive,send),timeout=15)
    start=next(m for m in messages if m['type']=='http.response.start')
    raw=b''.join(m.get('body',b'') for m in messages if m['type']=='http.response.body')
    try: body=json.loads(raw)
    except (ValueError,UnicodeDecodeError): body=raw.decode('utf8',errors='replace')
    return start['status'], body, {k.decode():v.decode() for k,v in start.get('headers',[])}

