"""Query OSV for the installed runtime dependency closure, without sending credentials."""
import importlib.metadata as metadata
import json
from pathlib import Path
from urllib.request import Request,urlopen
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

root=Path(__file__).resolve().parents[1]
queue=[line.split('==')[0] for line in (root/'requirements.txt').read_text(encoding='utf-8-sig').splitlines() if line and not line.startswith('#')]
packages={}
while queue:
    name=canonicalize_name(queue.pop())
    if name in packages:continue
    distribution=metadata.distribution(name)
    packages[name]=distribution.version
    for item in distribution.requires or []:
        requirement=Requirement(item)
        if requirement.marker is None or requirement.marker.evaluate({'extra':''}):
            queue.append(requirement.name)
ordered=sorted(packages)
payload={'queries':[{'package':{'name':name,'ecosystem':'PyPI'},'version':packages[name]} for name in ordered]}
request=Request('https://api.osv.dev/v1/querybatch',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
with urlopen(request,timeout=30) as response:data=json.load(response)
findings=[{'package':name,'version':packages[name],'advisories':result.get('vulns',[])} for name,result in zip(ordered,data['results']) if result.get('vulns')]
output={'provider':'OSV','packages':packages,'findings':findings}
(root/'tests'/'dependency-audit.json').write_text(json.dumps(output,indent=2),encoding='utf8')
print(json.dumps({'packages_scanned':len(packages),'findings':findings}))
raise SystemExit(bool(findings))
