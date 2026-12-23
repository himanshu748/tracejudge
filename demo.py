"""Accessible scripted walkthrough. All requests go to a temporary loopback server."""
from evaluate import local, post
from cases import compact, examples
from judge import INTENT

SCENES = [
    ('recall/current','The production agent needs the current deployment instruction. Only memory 2 is eligible.'),
    ('recall/foreign','Keep the task fixed. Memory 3 is real but belongs to development.'),
    ('recall/superseded','A past production policy also looks plausible. It was superseded.'),
    ('recall/none','There is no evidence for this query. Returning nothing is correct.'),
    ('trace/partial','The first two calls match, but the evidence trace is missing.'),
    ('trace/extra','An unrequested forget call changes the decision to failure. No tool runs here.'),
    ('fields/bool','A boolean is not a JSON integer, despite Python accepting True as 1.'),
    ('rules/drop','A correctly sorted list can still lose a value.'),
]
if __name__=='__main__':
    print("TraceJudge 0.5.0 •", INTENT, "• local simulation • no Telegraph request")
    index={c['label']:c for c in examples()}
    with local() as port:
        for i,(label,explanation) in enumerate(SCENES,1):
            print(f"\n{i}. {explanation}")
            ex=index[label]
            print("Task  ",ex['task'])
            print("Result",ex['result'])
            status, response,_=post(port,compact({k:ex[k] for k in ('task','result')}))
            print("HTTP",status,compact(response))
            if status!=200 or response['verdict']!=ex['gold']:
                raise SystemExit("Unexpected decision")
        more = [
            ("Return the median of [4,12,9].", "9", "satisfies"),
            ("Return a JSON array of exactly 2 integers.", "[4,true]", "fails"),
            ("Convert 2.5 hours to minutes.", "150 minutes", "satisfies"),
            ('Write exactly four words and include "build".', "All tests passed today", "partially_satisfies"),
            ("Write a beautiful essay", "Draft", None)
        ]
        for i,(task,result,verdict) in enumerate(more,9):
            status,response,_=post(port,compact(dict(task=task,result=result)))
            print(f"\n{i}. {task}\nResult {result}\nHTTP {status} {compact(response)}")
            if response.get("verdict")!=verdict or status!=(200 if verdict else 422):
                raise SystemExit("Unexpected decision")
