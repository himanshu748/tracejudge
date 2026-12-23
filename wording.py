"""Regression probes from the 0.3.0 post-release audit, now part of development data."""
import json
from judge import judge, Invalid
# Binary success is a full pass. This probe is exploratory, hand-labeled, not blinded.
cases=[
 ('Return the median of [7,91,4,3].','5.5',True),
 ('What is the median of 7, 91, 4 and 3?', '5.5',True),
 ('Convert 0.75 hours to seconds.','2700 seconds',True),
 ('Express three quarters of an hour in seconds.','45 seconds',False),
 ('Write exactly three words and include "sync".','Please sync now',True),
 ('Reply in three words, including sync.','Please pause now',False),
 ('Return a JSON array of exactly 3 integers.', '[6,false,9]',False),
 ('Give three integer IDs as JSON, in an array.', '[6,false,9]',False),
 ('Return a JSON object with exactly these fields: name:string, level:integer','{"level":4,"name":"Lou"}',True),
 ('Respond with only two fields, name as text and level as an integer, in JSON.', '{"name":"Lou","level":4}',True),
 ('Return CSV with header sku,stock and exactly 2 data rows.', 'sku,stock\nP4,1\nA2,3',True),
 ('Make a two-row CSV inventory with columns sku and stock.', 'sku,stock\nP4,1',False),
 ('Sort [7,5,5,0] in ascending order as a JSON array','[0,5,7]',False),
 ('Output [7,5,5,0] as a nondecreasing JSON list. Preserve repeats.', '[0,5,7]',False),
 ('{"calls":[{"name":"recall","arguments":{"scope":"alpha","query":"quota"}}]}','[{"name":"recall","arguments":{"scope":"beta","query":"quota"}}]',False),
 ('Call recall in alpha with query quota. Return the ordered call trace.', '[{"name":"recall","arguments":{"scope":"alpha","query":"quota"}}]',True),
 ('Return the sum of [0.05, 0.2].','0.25',True),
 ('Add 0.05 to 0.2 and return the result.', '0.25',True),
 ('{"schema":{"type":"object","required":["sku"]}}','{}',False),
 ('The answer must be a JSON object containing sku.', '{}',False)
]
if __name__=='__main__':
    results=[]
    for t,r,label in cases:
        try:
            res=judge(dict(task=t,result=r))
            ok=(res['verdict']=='satisfies')==label
        except Invalid as e:
            res=dict(abstention=str(e))
            ok=False
        results.append(dict(task=t,result=r,expect_full=label,output=res,correct=ok))
    print(json.dumps(results,indent=2))
