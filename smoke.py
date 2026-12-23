"""Explicit opt-in to the public TraceJudge HTTP demo. No Telegraph account needed."""
import hashlib, json, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from judge import judge, Invalid

BASE="https://tracejudge-hydra.vercel.app"
def run(req):
    start=time.perf_counter()
    raw=subprocess.check_output(["curl","-sS","--max-time","25","-w","\n%{http_code}","-H","Content-Type: application/json","--data-binary",json.dumps(req),BASE+"/judge"])
    text,status=raw.rsplit(b'\n',1)
    got=json.loads(text)
    try:
        expected=(200,judge(req))
    except Invalid as exc:
        expected=(422,{"error":str(exc)})
    assert (int(status),got)==expected, (req,status,got,expected)
    return dict(request=req,status=int(status),response=got,ms=round((time.perf_counter()-start)*1000))
if __name__=='__main__':
    if sys.argv[1:] != ['--live']:
        raise SystemExit('Use --live to send public fixtures to the hosted endpoint.')
    stamp=datetime.now(timezone.utc).isoformat()
    doc=subprocess.check_output(['curl','-fsS','--max-time','25',BASE+'/tracejudge-v3.yaml'])
    assert doc == Path('miner.yaml').read_bytes()
    requests=[json.loads(Path(f+'.json').read_text()) for f in ['recall-current','recall-foreign','trace-partial','fields-bool']]
    requests.extend([dict(task=t,result=r) for t,r in [('Return the median of [4,12,9].','9'),('Write a beautiful essay','Draft'),('Return a JSON array of exactly 2 integers.', '[4,true]'),('Convert 2.5 hours to minutes.','150 minutes')]])
    from wording import cases
    requests.extend(dict(task=t,result=r) for t,r,_ in cases[1::2])
    from replay import variants, request
    for name, plan, events, expected in variants():
        req=request(plan,events)
        assert judge(req)['verdict']==expected
        requests.append(req)
    with ThreadPoolExecutor(3) as pool:
        rows=list(pool.map(run,requests))
    print(json.dumps(dict(base=BASE,started_utc=stamp,manifest_sha256=hashlib.sha256(doc).hexdigest(),transport='Direct HTTPS. No Telegraph routing or debit.',rows=rows),indent=2))
