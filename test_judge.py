import json
import unittest
from pathlib import Path

from cases import case, examples, compact, call
from evaluate import challenge, local, post
from judge import INTENT, TOOLS, Invalid, judge, strict, VERDICTS


class Contract(unittest.TestCase):
    def test_examples_and_new_seed(self):
        for c in [*examples(),*challenge(12983,100)]:
            r = judge({k:c[k] for k in ['task','result']})
            self.assertEqual(r['verdict'],c['gold'],c)
            self.assertTrue(0<=r['score']<=10 and r['reason'])
            self.assertEqual(set(r),{'verdict','score','reason'})

    def test_all_hydra_contracts_exercised(self):
        names = {x['name'] for c in examples() if c['label'].startswith('trace/')
                 for x in strict(c['task'])['calls']}
        self.assertEqual(set(TOOLS),names)
        self.assertEqual(len(names),8)

    def test_no_content_echo(self):
        token = "sensitive-word"
        task = compact(dict(calls=[call('recall',query=token)]))
        got = judge(dict(task=task,result=compact([call('recall',query='bad')])))
        self.assertNotIn(token,str(got))
        self.assertEqual(got['verdict'],'fails')

    def test_contract_errors(self):
        for bad in ['bad','{"calls":[{}]}','{"calls":0}','{"calls":[],"foo":1}',
                    'Return a JSON object with exactly these fields: key:date',
                    'Exactly 2 words; exactly 7 words','Include "safe"; exclude "safe"',
                    'Summarize this article','Return exactly "OK"; verify accuracy',
                    'Write at most 10 words about agriculture',
                    '{"recall":{"query":"q","scope":"s"},"rows":[["2","s","active",true,"q"]]}']:
            with self.assertRaises(Invalid,msg=bad):
                judge(dict(task=bad,result='[]'))

    def test_untrusted_result(self):
        for result in ['[{}]','{"calls":[]}','null','NaN','[true]','['*2000,'[1e999]','[{"scope":"x","scope":"x"}]']:
            self.assertEqual(judge(dict(task='{"calls":[]}',result=result))['verdict'],'fails')

    def test_scope_stays_isolated(self):
        req = dict(recall=dict(query='deploy',scope='a'),rows=[['4','a','active',.3,'deploy']])
        before = judge(dict(task=compact(req),result='["4"]'))
        req['rows'].append(['5','b','active',1,'deploy'])
        self.assertEqual(before,judge(dict(task=compact(req),result='["4"]')))
        self.assertEqual(before['verdict'],'satisfies')

    def test_snapshot_identity(self):
        req = dict(recall=dict(query='abc',scope='prod'),rows=[['1','prod','active',1,'abc']]*2)
        with self.assertRaises(Invalid):
            judge(dict(task=compact(req),result='["1"]'))

    def test_http(self):
        with local() as port:
            for raw,code in [('[]',422),('{"task":"foo","task":"bar"}',400),
                             ('x'*65537,413),('{}',422),('{"task":2,"result":"[]"}',422),
                             ('{"task":"What time is it?","result":"now"}',422),
                             ('{"task":"Exactly 2 words","result":"two words"}',200)]:
                self.assertEqual(post(port,raw)[0],code)
            self.assertEqual(post(port,'{}',media='text/plain')[0],415)
            self.assertEqual(post(port,'{}',path='/else')[0],404)
            for f in Path('.').glob('*-*.json'):
                data=f.read_text()
                status,result,_=post(port,data)
                self.assertEqual(status,200)
                self.assertEqual(result,judge(strict(data)))

    def test_mapping(self):
        try:
            import yaml
        except ImportError:
            self.skipTest('Optional PyYAML 6.0.3 needed for manifest parsing')
        y = yaml.safe_load(Path('miner.yaml').read_text())
        self.assertEqual(y['semantics']['supported_intents'],[INTENT])
        ep, = y['endpoints']
        self.assertEqual(ep['intents'],[INTENT])
        self.assertEqual(ep['method'],'POST')
        self.assertEqual(ep['external_path'],'/judge')
        mapping = y['intent_mapping'][INTENT]
        self.assertEqual(mapping['endpoint'],ep['path'])
        self.assertEqual({k['name'] for k in ep['params']['body']['required']},{'task','result'})
        self.assertEqual({k:v['from'] for k,v in mapping['input'].items()},
                         {'task':'task','result':'result'})
        self.assertEqual({k:v['path'] for k,v in mapping['output'].items()},
                         {k:k for k in ['verdict','reason','score']})
        self.assertTrue(y['base_url'].startswith('https://tracejudge-'))


if __name__=='__main__':
    unittest.main()
