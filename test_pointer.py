"""Fictional local HTTP examples. Expected results are hand-labelled."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
import unittest

from api.index import handler
from judge_http import Handler


def cases():
    # Keep literals as text to preserve decimals and duplicate keys.
    for name, path, source, yes, no in [
        ('orchard', '/bins/1/fruit', '{"bins":[{"fruit":"fig"},{"fruit":"lime"}]}', '"lime"', '"fig"'),
        ('slash', '/a~1b/~0tag', '{"a/b":{"~tag":true}}', 'true', '1'),
        ('escape order', '/~01', '{"~1":"blue","/":"red"}', '"blue"', '"red"'),
        ('empty key', '/', '{"":null}', 'null', '"null"'),
        ('root', '', '[1,2]', '[1.0,2]', '[2,1]'),
        ('numeric key', '/01', '{"01":{"a":0,"b":2}}', '{"b":2,"a":0}', '{"a":false,"b":2}'),
        ('precision', '/0', '[1.0000000000000001]', '1.0000000000000001', '1'),
        ('unicode', '/茶', '{"茶":"緑"}', '"緑"', '緑'),
        ('duplicate answer', '/jar', '{"jar":{"lid":3}}', '{"lid":3}', '{"lid":2,"lid":3}'),
    ]:
        task = f'Extract JSON Pointer {json.dumps(path)} from {source} as JSON.'
        yield name + ' correct', task, yes, 'satisfies', 10
        yield name + ' wrong', task, no, 'fails', 0
    for name, path, source in [
        ('missing', '/seed', '{}'), ('duplicate source', '/a', '{"a":1,"a":2}'),
        ('bad escape', '/a~2', '{"a~2":1}'), ('dangling escape', '/~', '{"~":1}'),
        ('leading zero', '/01', '[1,2]'), ('append', '/-', '[1]'),
        ('out of range', '/1', '[1]'), ('scalar step', '/a/b', '{"a":1}'),
        ('fragment', '#/a', '{"a":1}'), ('bare key', 'a', '{"a":1}'),
    ]:
        yield name, f'Extract JSON Pointer "{path}" from {source} as JSON.', '1', None, None
    yield 'qualifier', 'Extract JSON Pointer "/a" from {"a":1} as JSON and explain.', '1', None, None
    yield 'literal key', 'Extract field "/a" from {"/a":4,"a":2} as JSON.', '4', 'satisfies', 10
    yield 'partial', 'Reply in three words, including sync.', 'Please pause now', 'partially_satisfies', 5


def exercise(route):
    with ThreadingHTTPServer(('127.0.0.1', 0), route) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            for name, task, result, verdict, score in cases():
                client = HTTPConnection(*server.server_address, timeout=4)
                try:
                    client.request('POST', '/judge', json.dumps(dict(task=task, result=result)),
                                   {'Content-Type': 'application/json'})
                    response = client.getresponse()
                    body = json.load(response)
                    if verdict is None:
                        ok = response.status == 422 and set(body) == {'error'} and bool(body['error'])
                    else:
                        ok = (response.status == 200 and set(body) == {'verdict', 'reason', 'score'}
                              and body['verdict'] == verdict and body['score'] == score
                              and isinstance(body['reason'], str) and bool(body['reason'].strip()))
                    yield dict(case=name, expected=verdict or '422', expected_score=score,
                               status=response.status, body=body, ok=ok)
                finally:
                    client.close()
        finally:
            server.shutdown()
            thread.join()


class PointerHTTP(unittest.TestCase):
    def test_routes(self):
        for route in (Handler, handler):
            for row in exercise(route):
                with self.subTest(route=route.__module__, case=row['case']):
                    self.assertTrue(row['ok'], row)


if __name__ == '__main__':
    report = {route.__module__: list(exercise(route)) for route in (Handler, handler)}
    print(json.dumps(report, indent=2))
    raise SystemExit(int(any(not row['ok'] for rows in report.values() for row in rows)))
