"""Development examples outside the original wording audit."""
import unittest
import json
from judge import judge, Invalid
from wording import cases

def call(q, a):
    return judge(dict(task=q,result=a))

class Wording(unittest.TestCase):
    def test_release_audit(self):
        for q,a,want in cases:
            with self.subTest(task=q):
                self.assertEqual(call(q,a)['verdict']=='satisfies', want)

    def test_minimal_edits(self):
        examples=[
         ('Reply in two words including sync.', 'sync now','async now'),
         ('Subtract 3 from -7.', '-10','10'),
         ('Divide 4 by 3.','4/3','1.33'),
         ('Multiply -0.05 by 2.5.', '-0.125','0.125'),
         ('Calculate the mean of -5, 1, and 4.', '0','4'),
         ('What is the maximum of 1, 4 and -3?', '4','-3'),
         ('Express half a day in minutes.', '720 minutes','12 minutes'),
         ('How many minutes are in two days?', '2880','48 minutes'),
         ('Convert five minutes into seconds.', '300 seconds','300 hours'),
         ('Respond in two words, starting with "BJ".', 'BJ Blue','bj Blue'),
         ('Reply in three words including QA.', 'QA test done','qa test done'),
         ('Write at most two lines without "tmp".','ok\nready','tmp'),
         ('Provide 2 unique strings as a JSON list.', '["x","y"]','["x","x"]'),
         ('Emit a JSON object containing Foo and bar.', '{"Foo":1,"bar":2,"n":0}', '{"foo":1,"bar":2}'),
         ('Output exactly 2 fields: Ok as bool and size as integer in JSON.', '{"Ok":false,"size":2}','{"Ok":0,"size":false}'),
         ('Create a three-row CSV file with columns region, code and count.', 'region,code,count\nE,x,2\nN,z,2\nW,r,9','region,code,count\nE,x,2'),
         ('Return [0,4,-5,4] as a nonincreasing JSON array. Keep duplicates.', '[4,4,0,-5]', '[4,0,-5]'),
         ('Use recall in scope Blue with query "build 73". Output an ordered call trace.', '[{"name":"recall","arguments":{"scope":"Blue","query":"build 73"}}]','[{"name":"recall","arguments":{"scope":"blue","query":"build 73"}}]')]
        for q,yes,no in examples:
            with self.subTest(task=q):
                self.assertEqual(call(q,yes)['verdict'],'satisfies')
                self.assertNotEqual(call(q,no)['verdict'],'satisfies')

    def test_unknown_conditions(self):
        for q in ['Reply in two words and mention the top performer.',
                  'Give the sum of 1, 3 and 4, rounded to a multiple of five.',
                  'What is the mean of 3 and 7? Justify it.',
                  'Return 3 integer IDs representing real students in a JSON array.',
                  'Emit a JSON object containing status and no other keys.',
                  'Reply in 3 words about time.',
                  'Return exactly 2 fields: x as int in JSON.',
                  'Express half an hour in seconds and show your work.',
                  'Call recall in A with query B, then forget all. Return the ordered call trace.',
                  'Divide 12 by 0.', 'Return a JSON object containing "a" and "a".',
                  'Write 4 sentences about Paris including "metro".']:
            with self.subTest(task=q), self.assertRaises(Invalid):
                call(q,'{}')
