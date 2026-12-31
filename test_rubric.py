import json
import unittest
from judge import judge, Invalid
from evaluate import local, post


def criterion(cid,task,weight=1):
    return dict(id=cid,task=task,weight=weight)


def request(criteria, result):
    return dict(task=json.dumps({'rubric':criteria}),result=result)


class RubricTests(unittest.TestCase):
    def test_composed_exact_and_structure(self):
        rules=[criterion('fields','Return a JSON object with exactly these fields: id:string, count:integer'),criterion('exact','Return the exact JSON value {"id":"demo","count":2}',3)]
        full=judge(request(rules,'{"id":"demo","count":2}'))
        self.assertEqual((full['verdict'],full['score']),('satisfies',10))
        partial=judge(request(rules,'{"id":"demo","count":3}'))
        self.assertEqual((partial['verdict'],partial['score']),('partially_satisfies',2.5))
        self.assertIn('exact', partial['reason'])
        fail=judge(request(rules,'not JSON'))
        self.assertEqual((fail['verdict'],fail['score']),('fails',0))

    def test_both_criteria_must_match(self):
        rules=[criterion('word_count','Write exactly 3 words',2),criterion('includes','Include "green"',3)]
        for text,want,score in [('green blue red','satisfies',10),('blue red gold','partially_satisfies',4),('green blue','partially_satisfies',6),('red','fails',0)]:
            with self.subTest(text=text):
                r=judge(request(rules,text)); self.assertEqual((r['verdict'],r['score']),(want,score))

    def test_partial_subcriterion_retains_fraction(self):
        rules=[criterion('fields','Return a JSON object with exactly these fields: id:string, count:integer',2),criterion('exact','Return the exact JSON value {"id":"demo","count":2}',1)]
        r=judge(request(rules,'{"id":"demo"}'))
        self.assertEqual(r['verdict'],'partially_satisfies');self.assertAlmostEqual(r['score'],10/3,places=5)

    def test_invalid_or_unsupported_criteria_abstain(self):
        valid=criterion('known','Return the exact JSON value 1')
        bad=[[],[valid,valid],[criterion('a bad id','Return the exact JSON value 1')],[criterion('x','',1)],[criterion('x','Return the exact JSON value 1',True)],[criterion('x','Return the exact JSON value 1',0)],[criterion('x','Return the exact JSON value 1',101)],[valid,criterion('subjective','Assess how enjoyable the story is')],[criterion('nested',json.dumps({'rubric':[valid]}))],[{**valid,'other':True}],[criterion(str(i),'Return the exact JSON value 1') for i in range(13)]]
        for rules in bad:
            with self.subTest(rules=rules),self.assertRaises(Invalid): judge(request(rules,'1'))

    def test_response_contract_over_local_http(self):
        payload=request([criterion('fields','Return a JSON object with exactly these fields: item:string'),criterion('exact','Return the exact JSON value {"item":"mango"}')],'{"item":"mango"}')
        with local() as port:
            status,data,_=post(port,json.dumps(payload));self.assertEqual(status,200);self.assertEqual(data,judge(payload));self.assertEqual(set(data),{'verdict','reason','score'})
            invalid=request([criterion('subjective','Judge whether the report is inspiring')],'text')
            status,_,_=post(port,json.dumps(invalid));self.assertEqual(status,422)
