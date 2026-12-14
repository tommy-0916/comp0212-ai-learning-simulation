"""Thirty supplementary empty-memory Q3 calls, one fresh call per identical prompt family."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json, getpass, sys, os
from followup_common import client, ask, exam_prompt, lock, read, digest, SETTINGS
from run_button_transfer import validate_record
D=Path(__file__).resolve().parent/'formal180'
E=D/'empty'

def make():
    spec=read(D/'protocol.json')
    pairs={}
    for book,b in spec['books'].items():
        p=exam_prompt(spec['student'],None,b['exams']['Q3'])
        assert p==pairs.setdefault(b['family'],p)
    assert len(pairs)==30 and len({json.dumps(x) for x in pairs.values()})==30
    lock(E/'protocol.json',dict(parent=digest(D/'protocol.json'),settings=SETTINGS,prompts=pairs,
        goal='Supplementary paired replay only. Fresh independent empty Q3 for each of the 30 distinct prompts. No changes to the 180 primary trajectories. A refusal without valid numerical conditions scores zero.'))
    return pairs

def audit():
    pairs=make()
    known={read(p)['response_id'] for folder in ['data','truncated'] for p in (D/folder).rglob('*.json') if p.stem!='run'}
    tokens=0
    nulls=0
    for f,p in pairs.items():
        x=read(E/'data'/(f+'.json'))
        validate_record(x,dict(**SETTINGS,messages=p,response_format={'type':'json_object'}))
        assert x['response_id'] not in known
        known.add(x['response_id'])
        tokens+=x['usage']['total_tokens']
        a=json.loads(x['answer'])
        nulls+=int(a['answer'] is None)
        print(f, a['answer'],a['explanation'][:50])
    lock(E/'audit.json',dict(n=len(pairs),tokens=tokens,null_choices=nulls))
    print(len(pairs),tokens,nulls)
if __name__=='__main__':
    p=make()
    if '--run' in sys.argv:
        if not os.environ.get("DEEPSEEK_API_KEY"):
            os.environ["DEEPSEEK_API_KEY"]=getpass.getpass("API key: ").strip()
        with client() as c,ThreadPoolExecutor(max_workers=10) as pool:
            jobs=[pool.submit(ask,c,E/'data',f,m) for f,m in p.items()]
            for j in jobs:j.result()
    audit()

