"""Controlled MCP experiments. Use only the shipped synthetic SDK capture."""
from pathlib import Path
import json
from collections import Counter
from judge import judge, Invalid

CAPTURE=json.loads((Path(__file__).parent/'validation'/'recording.json').read_text())
PLAN=[dict(name='recall', arguments=dict(query='dispatch',scope=scope),text=text)
      for scope,text in [('prod','["81"]'),('dev','["82"]'),('unavailable','[]')]]
def request(plan,events):
    return dict(task=json.dumps({'mcp':plan}),result=json.dumps(events))

def variants():
    data=CAPTURE[:4]
    x,y,z,w=data
    yield 'observed success', PLAN[:2], data, 'satisfies'
    yield 'observed error', PLAN[2:], CAPTURE[4:], 'fails'
    yield 'reordered replies', PLAN[:2], [x,z,w,y], 'satisfies'
    yield 'missing response', PLAN[:2], [x,y,z], 'partially_satisfies'
    yield 'no responses', PLAN[:2], [x,z], 'fails'
    yield 'duplicate reply', PLAN[:2], data+[w], 'fails'
    yield 'premature reply', PLAN[:2], [y,x,z,w], 'fails'
    yield 'typed ID mismatch', PLAN[:2], [x,dict(y,id=str(x['id'])),z,w], 'fails'
    yield 'protocol error', PLAN[:2], [x,y,z,dict(jsonrpc='2.0',id=z['id'],error={'code':-32603,'message':'Unavailable'})], 'fails'
    yield 'swapped content', PLAN[:2], [x,dict(y,result=w['result']),z,dict(w,result=y['result'])], 'fails'
    yield 'scope changed', PLAN[:2], [dict(x,params=z['params']),y,z,w], 'fails'
    yield 'order changed', PLAN[:2], [z,w,x,y], 'fails'
    yield 'unexpected request', PLAN[:2], CAPTURE, 'fails'
    for name,value in [('ID reused',2),('Boolean ID',True),('null ID',None),('float ID',1.0),('numeric as text','3')]:
        yield name, PLAN[:2], [x,y,dict(z,id=value),dict(w,id=value)], 'satisfies' if type(value)==str else 'fails'
    for name,change in [('explicit error',{'isError':True}),('integer flag',{'isError':0}),
                        ('missing text',{'content':[]}),('error flag omitted',{}),
                        ('extra block',{'content':y['result']['content']*2}),
                        ('conflicting structured output',{'structuredContent':{'ids':[]}})]:
        reply=dict(y,result={'content':y['result']['content'],**change})
        yield name, PLAN[:2], [x,reply,z,w], 'satisfies' if change=={} else 'fails'

def run():
    totals=Counter(); results=[]
    for name,plan,events,want in variants():
        requests=[msg['params'] for msg in events if msg.get('method')=='tools/call']
        old={'calls':[{'name':p['name'],'arguments':p['arguments']} for p in plan]}
        baseline=judge(dict(task=json.dumps(old),result=json.dumps(requests)))['verdict']
        try:
            actual=judge(request(plan,events))['verdict']
        except Invalid:
            actual='abstain'
        totals['cases']+=1
        for system,pred in [('requests_only',baseline),('exchange',actual)]:
            totals[system+'_correct']+=int(pred==want)
            totals[system+'_false_pass']+=int(pred=='satisfies' and want!='satisfies')
        results.append(dict(case=name,expected=want,requests_only=baseline,exchange=actual))
    return dict(summary=totals,rows=results)

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
