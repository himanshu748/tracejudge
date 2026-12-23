import json, unittest
from copy import deepcopy
from judge import judge, Invalid
from replay import variants, request, CAPTURE, PLAN

class ExchangeTest(unittest.TestCase):
    def test_observed_and_modified(self):
        for name,plan,events,want in variants():
            with self.subTest(name=name):
                self.assertEqual(judge(request(plan,events))['verdict'],want)

    def test_schema(self):
        for plan in [[],[{}],PLAN*11,[dict(PLAN[0],text=3)],[dict(PLAN[0],name='unknown')]]:
            with self.assertRaises(Invalid):
                judge(request(plan,[]))

    def test_other_envelopes(self):
        for bad in [False,None,[], {'id':2},{'id':2,'jsonrpc':'2.0','result':False}]:
            self.assertEqual(judge(request(PLAN[:1],[CAPTURE[0],bad]))['verdict'],'fails')

    def test_long_reference_is_invalid(self):
        raw=[dict(name='remember',arguments=dict(scope='a',content='b',entity_refs=[],derived_from=['9'*5000]))]
        with self.assertRaises(Invalid):
            judge(dict(task=json.dumps({'calls':raw}),result='[]'))

    def test_defaults(self):
        events=deepcopy(CAPTURE[:2])
        events[0]['params']['arguments']['limit']=10
        self.assertEqual(judge(request(PLAN[:1],events))['score'],10)
        events[0]['params']['arguments']['limit']=True
        self.assertEqual(judge(request(PLAN[:1],events))['score'],0)

    def test_new_wording(self):
        for q,yes,no in [
            ('Find the sum of 4, 5 AND 6.', '15','14'),
            ('Return a JSON object with key id.', '{"id":2}','{"Id":2}'),
            ('Return a JSON object containing the field id.', '{"id":2}','[]'),
            ('Convert 1 hour to minutes.', '60 min','60 ms'),
            ('Convert 2 seconds to milliseconds.', '2000 ms','2000 s'),
            ('Convert 1 day to hours.', '24 h','24 min'),
            ('Convert 1 minute to seconds.', '60 s','60 h')]:
            with self.subTest(q=q):
                self.assertEqual(judge(dict(task=q,result=yes))['score'],10)
                self.assertEqual(judge(dict(task=q,result=no))['score'],0)
