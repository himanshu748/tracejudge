"""Run with python3 evaluate.py. Measure only local CPU and loopback work."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import re
from pathlib import Path
from random import Random
from statistics import median
from threading import Thread
from time import perf_counter_ns

from cases import examples, case, compact
from judge import VERDICTS, judge, calls, strict, Invalid
from judge_http import Handler, ThreadingHTTPServer


def baseline(req):
    """Latest matching active row, valid tool names/order, exact field names."""
    # Lightweight literal and count heuristic for prose, sort via float.
    t, result = req['task'], req['result']
    if not t.startswith(('{','Return a JSON')):
        if t.startswith('Sort '):
            try:
                ordered = sorted(json.loads(t[t.index('['):t.index(']')+1]),reverse='descending' in t)
                return VERDICTS[2 if strict(result)==ordered else 0]
            except ValueError:
                return VERDICTS[0]
        hits = []
        for clause in t.split('; '):
            if '"' in clause:
                hits.append(clause.split('"')[1].lower() in result.lower())
            else:
                n = int(re.search(r'\d+',clause)[0])
                hits.append(len(result.split())==n)
        return VERDICTS[2 if all(hits) else int(any(hits))]
    try:
        got = strict(req['result'])
        if not req['task'].startswith('{'):
            names = {x.strip().split(':')[0] for x in req['task'].split(':',1)[1].split(',')}
            return VERDICTS[2 if isinstance(got,dict) and set(got)==names else 0]
        task = strict(req['task'])
        if 'calls' in task:
            expected = [c['name'] for c in task['calls']]
            actual = [name for name,_ in calls(got)]
            if actual==expected:
                return VERDICTS[2]
            return VERDICTS[int(bool(actual) and expected[:len(actual)]==actual)]
        args = task['recall']
        terms = set(args['query'].lower().split())
        want = set(t.strip().lower() for t in args.get('entity_refs',[]))
        ids = [r[0] for r in reversed(task['rows']) if r[1]==args['scope']
               and r[2] in ('active','contradicted') and terms.intersection(r[4].lower().split())
               and (not want or (len(r)>5 and want.intersection(r[5])))]
        ids = ids[:args.get('limit',10)]
        if got==ids:
            return VERDICTS[2]
        if isinstance(got,list) and got and len(set(got))==len(got) and set(got)<=set(ids):
            return VERDICTS[1]
    except (Invalid, TypeError):
        pass
    return VERDICTS[0]


def challenge(seed=748, n=60):
    """Independent construction. A trust leader, a weaker hit and a decoy."""
    rng = Random(seed)
    for i in range(n):
        ids = list(map(str,rng.sample(range(100,9999),3)))
        topic = 'widget'+str(rng.randrange(10000))
        scope = 'r'+str(rng.randrange(90))
        # Ties impossible. Distinct scope/status decoys match the exact query.
        foreign = rng.choice([True,False])
        rows = [[ids[0],scope,'active',rng.choice([.8,.9,1]),topic],
                [ids[1],scope,'active',rng.choice([.3,.4,.5]),topic],
                [ids[2],scope+'x' if foreign else scope,'active' if foreign else
                 rng.choice(['forgotten','superseded']),1,topic]]
        rng.shuffle(rows)
        task = dict(recall=dict(scope=scope,query=topic,limit=1),rows=rows)
        for k in range(3):
            yield case(f'constructed/{i}/{k}', task, [ids[k]], 'satisfies' if not k else 'fails',
                       ('Highest trust eligible row','Lower trust','Excluded by scope or status')[k])


@contextmanager
def local():
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def post(port, data, path='/judge', media='application/json'):
    conn = HTTPConnection('127.0.0.1',port,timeout=5)
    try:
        start = perf_counter_ns()
        conn.request('POST',path,data.encode(),{'Content-Type':media})
        response = conn.getresponse()
        value = json.loads(response.read())
        return response.status, value, (perf_counter_ns()-start)/1e6
    finally:
        conn.close()


def evaluate():
    cases = list(examples()) + list(challenge())
    records, requests = [], []
    for c in cases:
        req = {k:c[k] for k in ('task','result')}
        actual = judge(req)
        records.append(dict(**c, actual=actual, baseline=baseline(req)))
        requests.append(compact(req))
    summary = {}
    for group in ['recall','trace','fields','rules','constructed']:
        subset = [r for r in records if r['label'].startswith(group+'/')]
        summary[group] = dict(n=len(subset),
            gold=dict(Counter(r['gold'] for r in subset)),
            exact=sum(r['actual']['verdict']==r['gold'] for r in subset),
            baseline_exact=sum(r['baseline']==r['gold'] for r in subset),
            false_accepts=sum(r['actual']['verdict']=='satisfies' and r['gold']!='satisfies' for r in subset),
            baseline_false_accepts=sum(r['baseline']=='satisfies' and r['gold']!='satisfies' for r in subset))
    with local() as port, ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda x: post(port,x),requests*2))
    times = sorted(x[2] for x in results)
    match = sum(x[0]==200 and x[1]==r['actual'] for x,r in zip(results,records*2))
    summary['loopback'] = dict(calls=len(times),matches=match,workers=4,
                               p50_ms=round(median(times),3),p95_ms=round(times[(95*len(times)-1)//100],3))
    print(json.dumps(summary,indent=2))
    Path('results.json').write_text(json.dumps(summary,indent=2)+'\n')
    Path('evidence.jsonl').write_text(''.join(compact(r)+'\n' for r in records))
    if match!=len(times) or any(r['actual']['verdict']!=r['gold'] for r in records):
        raise SystemExit("Review mismatches in evidence.jsonl")


if __name__=='__main__':
    evaluate()
