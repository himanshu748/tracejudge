"""Compare real v0.1.0 and current decisions. Public schema corpus is local and pinned."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from cases import compact
from evaluate import local, post
from judge import judge, Invalid
from validation.old_judge import judge as previous, Invalid as OldInvalid

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'validation'


def read(path):
    return json.loads((DATA / path).read_text())


def applies(case):
    marker = case.get('compatibility','')
    if not marker:
        return True
    # Only the syntaxes found in the pinned files.
    for piece in marker.split(','):
        if not re.fullmatch(r'(?:<=|=)?[0-9]+', piece):
            raise ValueError('Unknown dialect marker')
        if piece.startswith('<=') and 2020 > int(piece[2:]):
            return False
        if piece.startswith('=') and 2020!=int(piece[1:]):
            return False
        if piece.isdigit() and 2020<int(piece):
            return False
    return True


def public_cases():
    manifest=read('upstream.json')
    for filename,sha in sorted(manifest['git_blobs'].items()):
        raw=(DATA/'upstream'/filename).read_bytes()
        if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=sha:
            raise RuntimeError('Pinned source mismatch: '+filename)
        if not filename.endswith('.json'):
            continue
        body=json.loads(raw)
        if not applies(body):
            continue
        for i,group in enumerate(body['tests']):
            if not applies(group):
                continue
            for j,c in enumerate(group['tests']):
                if applies(c):
                    yield f'{filename}/{i}/{j}',compact({'schema':group['schema']}),compact(c['data']),c['valid']


def trial(fn,req):
    try:
        return fn(req)
    except (Invalid,OldInvalid):
        return None


def bucket(response, expected):
    if response is None:
        return 'abstain'
    if response['verdict']=='satisfies':
        return 'true_accept' if expected else 'false_accept'
    return 'false_reject' if expected else 'true_reject'


def benchmark():
    stats={}
    decisions=[]
    with local() as port:
        def run(family,label,task,result,expected):
            req=dict(task=task,result=result)
            old=trial(previous,req)
            new=trial(judge,req)
            status,data,_=post(port,compact(req))
            if (new is None and status!=422) or (new is not None and (status!=200 or data!=new)):
                raise AssertionError(label)
            record=dict(family=family,case=label,expected_full_pass=expected,old=old,current=new,http=status)
            decisions.append(record)
            series=stats.setdefault(family,{'v1':Counter(),'v2':Counter()})
            for ver,resp in [('v1',old),('v2',new)]:
                series[ver][bucket(resp,expected) if expected is not None else
                            ('abstain' if resp is None else 'scored_unsupported')]+=1
        for i,(family,task,y,n) in enumerate(read('probes.json')):
            run(family,f'{i}/yes',task,y,True)
            run(family,f'{i}/no',task,n,False)
        for i,task in enumerate(read('abstain.json')):
            run('out_of_scope',str(i),task,'A sample response',None)
        for label,task,result,expected in public_cases():
            run('schema',label,task,result,expected)
    (DATA/'decisions.jsonl').write_text(''.join(compact(x)+'\n' for x in decisions))
    (DATA/'summary.json').write_text(json.dumps(stats,indent=2)+'\n')
    print(json.dumps(stats,indent=2))
    skipped=Counter(x['case'].split('/')[0] for x in decisions if x['family']=='schema' and not x['current'])
    print('Public cases without decisions by file',skipped)
    if any(sum(s['v2'][k] for k in ('false_accept','false_reject','scored_unsupported')) for s in stats.values()):
        raise SystemExit('Inspect disagreements in validation/decisions.jsonl')


if __name__=='__main__':
    benchmark()
