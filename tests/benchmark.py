"""Small repeatable loopback HTTP benchmark; external APIs stay offline."""
import concurrent.futures
import json
import os
from pathlib import Path
import socket
import statistics
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import urlopen
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import requests
import uvicorn

def percentile(values,fraction):
    ordered=sorted(values)
    return round(ordered[min(len(ordered)-1,int((len(ordered)-1)*fraction))],2)

def main():
    started=time.perf_counter()
    with patch.object(requests,'get',side_effect=requests.ConnectionError('benchmark: offline external services')):
        from main import app
        startup_ms=round((time.perf_counter()-started)*1000,2)
        sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error',access_log=False,proxy_headers=False))
        thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True)
        thread.start()
        deadline=time.monotonic()+10
        while not server.started:
            if time.monotonic()>deadline:raise RuntimeError('benchmark server did not start')
            time.sleep(.01)
        def fetch(path):
            begin=time.perf_counter()
            try:
                with urlopen(f'http://127.0.0.1:{port}{path}',timeout=15) as response:
                    response.read();status=response.status
            except HTTPError as error:
                status=error.code
            return status,(time.perf_counter()-begin)*1000
        cases=[('recommend_en', '/api/recommend?title=Inception&top_n=10&lang=en',1,10),
               ('recommend_en_concurrent8','/api/recommend?title=Inception&top_n=10&lang=en',8,32),
               ('search_en_concurrent8','/api/search?q=matrix&lang=en',8,16),
               ('popular_en_concurrent8','/api/popular?limit=20&lang=en',8,16),
               ('recommend_tr_cached','/api/recommend?title=The%20Godfather&top_n=10&lang=tr',1,5)]
        output={'environment':{'python':sys.version.split()[0],'external_services':'controlled offline fallback','startup_ms':startup_ms},'cases':[]}
        try:
            for name,path,workers,count in cases:
                fetch(path)
                begin=time.perf_counter()
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    values=list(pool.map(fetch,[path]*count))
                elapsed=time.perf_counter()-begin
                times=[v[1] for v in values];statuses={str(code):sum(s==code for s,_ in values) for code in {s for s,_ in values}}
                output['cases'].append({'name':name,'requests':count,'concurrency':workers,'statuses':statuses,
                     'p50_ms':round(statistics.median(times),2),'p95_ms':percentile(times,.95),'max_ms':round(max(times),2),
                     'requests_per_second':round(count/elapsed,2)})
        finally:
            server.should_exit=True;thread.join(timeout=5);sock.close()
        destination=ROOT/'tests'/'performance-results.json'
        destination.write_text(json.dumps(output,indent=2),encoding='utf8')
        print(json.dumps(output,indent=2))
        return 0 if all(set(case['statuses'])=={'200'} for case in output['cases']) else 1
if __name__=='__main__':raise SystemExit(main())
