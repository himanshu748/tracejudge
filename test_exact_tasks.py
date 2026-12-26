from unittest import TestCase
from judge import judge, Invalid

class ExactTasks(TestCase):
    def test_pairs(self):
        for task,yes,no in [
            ('Return exactly the JSON value {"active":false,"items":[1,2]}','{"items":[1,2],"active":false}','{"active":0,"items":[1,2]}'),
            ('Return the following text verbatim: "Ready, set, go!"','Ready, set, go!','Ready, set, go! '),
            ('Extract the field "city" from {"city":"Pune","region":"MH"} as JSON.', '"Pune"', 'Pune'),
            ('Return a JSON array of exactly 3 distinct strings.', '["A","B","C"]','["A","B","A"]'),
            ('Return the number of words in "one two three".','3','2'),
            ('Count the lines in "a\\nb\\n".','2','3'),
            ('Please output the exact string "A; B".','A; B','a; B'),
            ('Give the exact JSON value: null.', 'null','false'),
            ('Extract key "id" from {"id":0,"ID":9} as JSON.', '0','9'),
            ('Give exactly the JSON value 1.0000000000000001','1.0000000000000001','1'),
            ('Produce a JSON array of exactly 2 integers.', '[1,0]', '[true,0]'),
            ('Provide a JSON array of exactly 2 unique booleans.', '[false,true]', '[true,true]'),
            ('Write a JSON array of exactly 2 objects.', '[{},{}]', '[{}]'),
            ('Return the exact JSON value {"k":3}', '{"k":3.0}', '{"k":1,"k":3}'),
            ('Count the characters in "α🐝".','2','6'),
            ('Emit the exact JSON value [1,2].','[1,2]','[2,1]')]:
            for result,want in [(yes,'satisfies'),(no,'fails')]:
                with self.subTest(task=task,result=result):
                    self.assertEqual(judge(dict(task=task,result=result))['verdict'],want)

    def test_unknowns(self):
        for task in [
            'Return the exact JSON value {"v":1,"v":2}',
            'Return a JSON array of exactly 3 distinct booleans.',
            'Write a JSON array of exactly 2 unique objects.',
            'Count the words in "ready" and explain.',
            'Return the exact string "ok" if approved.',
            'Extract field "x" from {} as JSON.',
            'Summarize the release note in one sentence. Note: Import supports TSV now.']:
            with self.subTest(task=task), self.assertRaises(Invalid):
                judge(dict(task=task,result='ok'))
