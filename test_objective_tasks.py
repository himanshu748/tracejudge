import json
import unittest
from random import Random

from judge import Invalid, judge
from evaluate import local, post

ROWS = '[{"id":"A","qty":3,"ready":true},{"id":"B","qty":1,"ready":false},{"id":"C","qty":3,"ready":1}]'
CASES = [
    ('Extract the JSON pointer "/x/1/name" from {"x":[{}, {"name":"Pune"}]} as JSON.',
     '"Pune"', '"Lucknow"'),
    ('Extract JSON pointer "/a~1b/~0c" from {"a/b":{"~c":false}} as JSON.',
     'false', '0'),
    ('Extract JSON pointer "" from [1,true] as JSON.',
     '[1,true]', '[true,1]'),
    (f'Extract field "id" from each record in {ROWS} as a JSON array.',
     '["A","B","C"]', '["A","C","B"]'),
    (f'Filter records {ROWS} where "ready" equals true as a JSON array.',
     '[{"id":"A","qty":3,"ready":true}]', '[{"id":"C","qty":3,"ready":1}]'),
    (f'Count records in {ROWS} where "qty" equals 3.',
     '2', '1'),
    (f'Count records in {ROWS} where "ready" equals false.',
     '1', '0'),
    (f'Sort records {ROWS} by "qty" in ascending order as a JSON array.',
     '[{"id":"B","qty":1,"ready":false},{"id":"A","qty":3,"ready":true},{"id":"C","qty":3,"ready":1}]',
     '[{"id":"B","qty":1,"ready":false},{"id":"C","qty":3,"ready":1},{"id":"A","qty":3,"ready":true}]'),
    (f'Sort records {ROWS} by "qty" in descending order as a JSON array.',
     '[{"id":"A","qty":3,"ready":true},{"id":"C","qty":3,"ready":1},{"id":"B","qty":1,"ready":false}]',
     '[{"id":"B","qty":1,"ready":false},{"id":"A","qty":3,"ready":true},{"id":"C","qty":3,"ready":1}]'),
    ('Return the sum of the field "cost" in records [{"cost":0.1},{"cost":0.2}].',
     '0.3', '0.30000000000000004'),
    ('Return the mean of the field "qty" in records [{"qty":1},{"qty":2},{"qty":2}].',
     '5/3', '1.6667'),
    ('Return the maximum of the field "qty" in records [{"qty":-1},{"qty":-2}].',
     '-1', '0'),
    ('Return the uppercase version of "Grüße".',
     'GRÜSSE', 'GRÜßE'),
    ('Return the lowercase version of "MIXED Case".',
     'mixed case', 'Mixed Case'),
    ('Replace every occurrence of "cat" with "dog" in "cat catalog CAT".',
     'dog dogalog CAT', 'dog catalog DOG'),
    ('Split the string "a,,b," on "," as a JSON array.',
     '["a","","b",""]', '["a","b"]'),
    ('Join the JSON strings ["red","","blue"] with separator "|".',
     'red||blue', 'red|blue'),
    ('Filter records [{"key":"x"},{"key":"y"}] where "key" equals "z" as a JSON array.',
     '[]', '[{"key":"x"}]'),
    ('Count records in [{"n":1.05},{"n":1.15}] where "n" equals 1.05.',
     '1', '2'),
]

ABSTAINS = [
    'Extract JSON pointer "/a/2" from {"a":[1]} as JSON.',
    'Extract JSON pointer "/a/01" from {"a":[1,2]} as JSON.',
    'Extract JSON pointer "/a~2b" from {"a~2b":1} as JSON.',
    'Extract JSON pointer "/x" from {"x":1,"x":2} as JSON.',
    'Extract field "id" from each record in [{"name":"A"}] as a JSON array.',
    'Filter records [{"flag":true},{}] where "flag" equals true as a JSON array.',
    'Sort records [{"n":1},{"n":false}] by "n" in ascending order as a JSON array.',
    'Return the sum of the field "cost" in records [{"cost":true}].',
    'Return the mean of the field "cost" in records [].',
    'Return the uppercase version of "some text" and explain why.',
    'Replace every occurrence of "" with "x" in "a".',
    'Split the string "ab" on "" as a JSON array.',
    'Join the JSON strings ["a",2] with separator "|".',
    'Assess whether this trip is an enjoyable experience.',
    'Validate that the user actually paid the bill.',
]

class ObjectiveTasks(unittest.TestCase):
    def test_independent_positive_negative_pairs(self):
        for task, yes, no in CASES:
            for result, wanted in ((yes, 'satisfies'), (no, 'fails')):
                with self.subTest(task=task, result=result):
                    r = judge({'task': task, 'result': result})
                    self.assertEqual(r['verdict'], wanted)
                    self.assertEqual(set(r), {'verdict', 'reason', 'score'})

    def test_generic_reported_workflow(self):
        t = '{"workflow":[{"id":"extract","expected":[1,2]},{"id":"sum","expected":3}]}'
        first = {'id':'extract','status':'complete','output':[1,2]}
        second = {'id':'sum','status':'complete','output':3}
        for data, expected in (([first,second], 'satisfies'), ([first], 'partially_satisfies'),
                               ([], 'fails'), ([second,first], 'fails'),
                               ([first,{**second,'output':True}], 'fails'),
                               ([first,{**second,'status':'failed'}], 'fails'), ([first,second,second], 'fails')):
            self.assertEqual(judge({'task': t, 'result':json.dumps(data)})['verdict'],expected)
        for task in ('{"workflow":[]}', '{"workflow":[{"id":"one","expected":1},{"id":"one","expected":1}]}',
                     '{"workflow":[{"id":"one","expected":1}],"other":true}'):
            with self.assertRaises(Invalid):
                judge({'task': task, 'result':'[]'})

    def test_abstentions(self):
        for task in ABSTAINS:
            with self.subTest(task=task), self.assertRaises(Invalid):
                judge({'task': task, 'result': 'ok'})

    def test_ambiguous_candidate_result_fails(self):
        t = 'Extract JSON pointer "/x" from {"x":{"a":1}} as JSON.'
        for result in ('{"a":1,"a":1}', '{"a":NaN}', 'not JSON'):
            self.assertEqual(judge({'task': t, 'result': result})['verdict'], 'fails')

    def test_seeded_records(self):
        # Gold values are generated from the source construction, not from the grade routine.
        rng = Random(20261231)
        for _ in range(40):
            rows, accepted = [], []
            for i in range(rng.randrange(4,14)):
                accepted_item = rng.choice((True, False))
                row = {'id': i, 'accepted': accepted_item, 'tag': f'x{i}'}
                rows.append(row)
                if accepted_item:
                    accepted.append(i)
            raw = json.dumps(rows, separators=(',', ':'))
            t = f'Count records in {raw} where "accepted" equals true.'
            for value, expected in ((len(accepted),'satisfies'),(len(accepted)+1,'fails')):
                self.assertEqual(judge({'task':t,'result':str(value)})['verdict'], expected)
            t = f'Extract field "id" from each record in {raw} as a JSON array.'
            ids = list(range(len(rows)))
            self.assertEqual(judge({'task':t,'result':json.dumps(ids)})['verdict'], 'satisfies')
            self.assertEqual(judge({'task':t,'result':json.dumps(ids[::-1])})['verdict'], 'fails')

    def test_http_contract(self):
        with local() as port:
            for task, yes, no in CASES:
                for result in (yes,no):
                    req = {'task':task,'result':result}
                    status, data, _ = post(port, json.dumps(req, ensure_ascii=False))
                    self.assertEqual(status, 200)
                    self.assertEqual(data, judge(req))
            for task in ABSTAINS:
                status, _, _ = post(port, json.dumps({'task':task,'result':'ok'}))
                self.assertEqual(status, 422)

if __name__=='__main__':
    unittest.main()
