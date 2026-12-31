"""Independent, bounded checks for ordinary data transformations.

Reference operands are supplied by the caller. This module never executes a
proposed result, invokes tools, accesses a network, or assumes a real action ran.
"""
import json
import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from exact_tasks import equal

QUOTED = r'"(?:[^"\\]|\\.)*"'
ARRAY = r'\[.*\]'


def grade(task, result, strict, invalid, answer):
    s = re.sub(r'(?i)^please +', '', task.strip())

    def match(pattern):
        return re.fullmatch(pattern, s, re.I | re.ASCII | re.S)

    def read(value):
        strict(value)
        try:
            parsed = json.loads(value, parse_float=Decimal)
        except (ValueError, InvalidOperation) as exc:
            raise invalid('Malformed reference or result JSON') from exc

        def check_shape(x):
            if isinstance(x, (dict, list)):
                if len(x) > 256:
                    raise invalid('Collection exceeds the declared size limit')
                for item in (x.values() if isinstance(x, dict) else x):
                    check_shape(item)
            elif type(x) in (Decimal, int):
                n = Decimal(x)
                if len(n.as_tuple().digits) > 128 or abs(n.adjusted()) > 256:
                    raise invalid('Number exceeds the declared precision limit')

        check_shape(parsed)
        return parsed

    def field(data, key):
        if any(not isinstance(row, dict) or key not in row for row in data):
            raise invalid('Every source record must contain the requested field')
        return [row[key] for row in data]

    def records(raw):
        rows = read(raw)
        if not isinstance(rows, list) or len(rows) > 128 or not all(
            isinstance(row, dict) for row in rows
        ):
            raise invalid('Expected a JSON array of up to 128 source records')
        return rows

    def verdict(ok, label):
        return answer(2 if ok else 0, label + (' matched' if ok else ' differed'))

    def compare_json(expected, label):
        try:
            actual = read(result)
        except invalid:
            return answer(0, 'The result is not unambiguous supported JSON')
        return verdict(equal(expected, actual), label)

    # Caller-supplied generic workflow: objective output per ordered step. Unlike
    # HydraMind-specific plans this profile can describe any benign reported work.
    if re.match(r'^\{\s*"workflow"\s*:', s):
        rubric = read(s)
        if set(rubric) != {'workflow'}:
            raise invalid('Expected a workflow-only reference object')
        steps = rubric['workflow']
        if not isinstance(steps, list) or not 1 <= len(steps) <= 32:
            raise invalid('Expected 1 to 32 planned workflow steps')
        ids = set()
        for step in steps:
            if (not isinstance(step, dict) or set(step) != {'id', 'expected'} or
                not isinstance(step['id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',step['id']) or
                step['id'] in ids):
                raise invalid('Every planned step needs a distinct bounded ID and expected output')
            ids.add(step['id'])
        try:
            actual = read(result)
        except invalid:
            return answer(0, 'The result is not unambiguous supported JSON')
        if not isinstance(actual,list) or len(actual)>len(steps):
            return answer(0, 'Unexpected reported workflow shape or step count')
        for i, (observed, planned) in enumerate(zip(actual, steps), 1):
            if (not isinstance(observed, dict) or set(observed) != {'id','status','output'} or
                observed['id'] != planned['id']):
                return answer(0, f'Step {i} does not match the specified ordered evidence contract')
            if observed['status'] != 'complete' or not equal(observed['output'], planned['expected']):
                return answer(0, f'Step {i} has incomplete status or a different declared output')
        if len(actual)==len(steps):
            return answer(2, 'All reported step outputs match the supplied workflow; execution not attested')
        return answer(int(bool(actual)), f'Only {len(actual)}/{len(steps)} ordered step outputs match',
                      10*len(actual)/len(steps))

    m = match(rf'Extract (?:the )?JSON pointer ({QUOTED}) from (.+) as JSON[.]?')
    if m:
        pointer, obj = read(m[1]), read(m[2])
        if pointer and not pointer.startswith('/'):
            raise invalid('Expected a JSON pointer or the empty root pointer')
        segments = pointer.split('/')[1:] if pointer else []
        if len(segments) > 16:
            raise invalid('JSON pointer depth exceeds the supported limit')
        for segment in segments:
            if re.search(r'~(?![01])', segment):
                raise invalid('Invalid JSON pointer escape')
            segment = segment.replace('~1', '/').replace('~0', '~')
            if isinstance(obj, dict) and segment in obj:
                obj = obj[segment]
            elif isinstance(obj, list) and re.fullmatch(r'0|[1-9][0-9]{0,2}', segment):
                idx = int(segment)
                if idx >= len(obj):
                    raise invalid('JSON pointer does not resolve')
                obj = obj[idx]
            else:
                raise invalid('JSON pointer does not resolve')
        return compare_json(obj, 'Extracted JSON value')

    m = match(rf'Extract (?:the )?field ({QUOTED}) from each record in ({ARRAY}) as a JSON array[.]?')
    if m:
        return compare_json(field(records(m[2]), read(m[1])), 'Ordered field projection')

    m = match(rf'Filter (?:the )?records ({ARRAY}) where ({QUOTED}) equals (.+) as a JSON array[.]?')
    if m:
        rows, key, value = records(m[1]), read(m[2]), read(m[3])
        want = [row for row, observed in zip(rows, field(rows, key)) if equal(observed, value)]
        return compare_json(want, 'Filtered records')

    m = match(rf'Count (?:the )?records in ({ARRAY}) where ({QUOTED}) equals (.+?)[.]?')
    if m:
        rows, key, value = records(m[1]), read(m[2]), read(m[3])
        want = sum(equal(observed, value) for observed in field(rows, key))
        return compare_json(want, 'Record count')

    m = match(rf'Sort (?:the )?records ({ARRAY}) by ({QUOTED}) in (ascending|descending) order as a JSON array[.]?')
    if m:
        rows, key = records(m[1]), read(m[2])
        values = field(rows, key)
        if not (all(type(v) is str for v in values) or
                all(type(v) in (Decimal, int) for v in values)):
            raise invalid('Sort field must be consistently numeric or text')
        # Python stable sorting defines ties: original record order is preserved.
        ordered = sorted(zip(values, rows), key=lambda p: p[0], reverse=m[3].lower() == 'descending')
        return compare_json([row for _, row in ordered], 'Stable record ordering')

    m = match(rf'Return the (sum|mean|average|minimum|maximum) of the field ({QUOTED}) in records ({ARRAY})[.]?')
    if m:
        values = field(records(m[3]), read(m[2]))
        if not values or not all(type(x) in (Decimal, int) for x in values):
            raise invalid('Expected nonempty numeric source field')
        data = [Fraction(x) for x in values]
        op = m[1].lower()
        expected = {
            'sum': lambda: sum(data), 'mean': lambda: sum(data) / len(data),
            'average': lambda: sum(data) / len(data), 'minimum': lambda: min(data),
            'maximum': lambda: max(data),
        }[op]()
        # A rational with a finite or repeating exact value can be supplied.
        # This accepts only decimal and explicit integer-ratio forms.
        raw = result.strip()
        if not re.fullmatch(r'[+-]?[0-9]{1,128}(?:\.[0-9]{1,128}|/[1-9][0-9]{0,127})?', raw):
            return answer(0, 'Expected an exact numeric or rational result')
        try:
            got = Fraction(raw)
        except (ValueError, ZeroDivisionError, OverflowError):
            return answer(0, 'Invalid numeric result')
        return verdict(expected == got, 'Exact field aggregate')

    m = match(rf'Return the (uppercase|lowercase) version of ({QUOTED})[.]?')
    if m:
        source = read(m[2])
        expected = source.upper() if m[1].lower() == 'uppercase' else source.lower()
        return verdict(expected == result, 'Case transformation')

    m = match(rf'Replace every occurrence of ({QUOTED}) with ({QUOTED}) in ({QUOTED})[.]?')
    if m:
        old, new, source = map(read, m.groups())
        if not old:
            raise invalid('An explicit nonempty search string is required')
        return verdict(source.replace(old, new) == result, 'Literal replacement')

    m = match(rf'Split the string ({QUOTED}) on ({QUOTED}) as a JSON array[.]?')
    if m:
        source, sep = map(read, m.groups())
        if not sep:
            raise invalid('An explicit nonempty delimiter is required')
        expected = source.split(sep)
        if len(expected) > 256:
            raise invalid('Split output exceeds the declared collection limit')
        return compare_json(expected, 'Literal split')

    m = match(rf'Join the JSON strings ({ARRAY}) with separator ({QUOTED})[.]?')
    if m:
        items, sep = read(m[1]), read(m[2])
        if not isinstance(items, list) or not all(type(x) is str for x in items):
            raise invalid('Expected a JSON array of strings')
        return verdict(sep.join(items) == result, 'Literal join')
    return None
