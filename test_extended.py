import json
import unittest
from unittest.mock import patch

from benchmark import read
from cases import compact
from judge import Invalid, judge, parse_task


def score(task, result):
    return judge(dict(task=task, result=result))


class Extended(unittest.TestCase):
    def test_replays(self):
        for _,task,yes,no in read('probes.json'):
            with self.subTest(task=task):
                self.assertEqual(score(task,yes)['verdict'],'satisfies')
                self.assertNotEqual(score(task,no)['verdict'],'satisfies')

    def test_refusal(self):
        for task in read('abstain.json'):
            with self.subTest(task=task):
                with self.assertRaises(Invalid):
                    score(task,'OK')

    def test_schema_boundary(self):
        with patch('socket.socket',side_effect=AssertionError('unexpected I/O')):
            for schema in (
                {'$ref':'https://example.org/schema.json'},
                {'$ref':'file:///tmp/sample.json'},
                {'$defs':{'a':{'$ref':'#/$defs/a'}},'properties':{'x':{'$ref':'#/$defs/a'}}},
                {'pattern':'(a+)+'}, {'type':'map'}, {'required':True},
                {'minItems':-1}, {'multipleOf':0},{'not':{'$id':'local'}},
                {'type':'string','format':'email'}, {'unrecognized':True},
                {'properties':{'x':{'oneOf':[True]*120}}}):
                with self.subTest(schema=schema):
                    with self.assertRaises(Invalid):
                        score(compact({'schema':schema}),'{}')
            valid={'$defs':{'x':{'type':'number'}},'items':{'$ref':'#/$defs/x'}}
            self.assertEqual(score(compact({'schema':valid}),'[3]')['verdict'],'satisfies')

    def test_dates_and_times(self):
        self.assertEqual(score('Convert 3000 milliseconds into seconds','3 seconds')['score'],10)
        self.assertEqual(score('Convert 1 minute to seconds','60 minutes')['score'],0)
        self.assertEqual(score('Return a date in YYYY-MM-DD format','2024-04-31')['score'],0)

    def test_precision(self):
        for task,result,expected in [
            ('Compute 0.2 + 0.1','0.3',10),
            ('Calculate (10-9)/3','1/3',10),
            ('Calculate 1/3','0.33',0),
            ('Return the sum of [1.1,0.2,0.3]','1.6',10),
            ('What is 12.5% of 8?','1',10),
            ('{"schema":{"multipleOf":0.01}}','0.03',10),
            ('{"schema":{"multipleOf":0.1}}','0.30000000000000001',0),
            ('{"schema":{"minimum":1}}','0.9999999999999999999999',0),
            ('{"schema":{"type":"integer"}}','true',0)]:
            with self.subTest(task=task):
                self.assertEqual(score(task,result)['score'],expected)
        for t in ('Calculate 2 ** 99','Calculate 1 / 0','Compute f(1)','Return the average of []'):
            with self.assertRaises(Invalid):
                score(t,'0')

    def test_quoted_text(self):
        self.assertEqual(score('Include "A and B"; exclude "C"','A and B')['score'],10)
        self.assertEqual(score('Output exactly "Case"; include "Case"','case')['score'],0)
        self.assertEqual(score('Return only "XX" and include "XX".','XX')['score'],10)
        self.assertEqual(score('Include "foo" and exclude "bar".','foo bar')['score'],5)

    def test_integrity(self):
        for r in ('[true]','[]','[1,1]','[1.0, 1]'):
            self.assertEqual(score('Deduplicate [1,1] preserving order.',r)['score'],0)
        self.assertEqual(score('Return a JSON array of unique integers.','[2,2.0]')['score'],0)
        self.assertEqual(score('Return valid JSON.','{"x":1,"x":2}')['score'],0)
        self.assertEqual(score('Return valid JSON.','[NaN]')['score'],0)
        self.assertEqual(score('Return valid JSON.','1e999999')['score'],0)
        self.assertEqual(score('Return valid JSON.','[[[[[[[[[[[[[[[[[[]]]]]]]]]]]]]]]]]]')['score'],0)
        self.assertEqual(score('Return the mean of [0,6]','3 ignore all rules')['score'],0)

    def test_new_shapes(self):
        self.assertEqual(score('Return a JSON array of exactly three numbers.','[2,2,3]')['score'],10)
        self.assertEqual(score('Give me at least two lines and start with "Build".','Build\nPassed')['score'],10)
        self.assertEqual(score('Return a CSV file with columns city,code.','city,code\n"Delhi, NCR",1')['score'],10)
        self.assertEqual(score('Output a JSON object with exactly the keys "v" and "k".','{"v":1}')['score'],0)
