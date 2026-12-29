"""Fully matched task specifications with literal operands. Never execute a task."""
import json
import re
from decimal import Decimal, InvalidOperation

VERB = r'(?:return|output|provide|give|emit|produce|write)'
QUOTED = r'"(?:[^"\\]|\\.)*"'
TYPES = {'string':str, 'integer':int, 'boolean':bool, 'object':dict, 'array':list}


def equal(a, b):
    # JSON treats booleans separately from numbers. Object key order is irrelevant.
    if type(a) in (Decimal, int) and type(b) in (Decimal, int):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return a == b


def resolve_pointer(path, value, invalid):
    """Resolve an RFC 6901 string pointer. Never guess missing values."""
    if not path:
        return value
    if not path.startswith('/') or re.search(r'~(?![01])', path):
        raise invalid('Invalid JSON Pointer')
    for raw in path[1:].split('/'):
        token = raw.replace('~1', '/').replace('~0', '~')
        if isinstance(value, dict) and token in value:
            value = value[token]
        elif (isinstance(value, list) and len(token) <= len(str(len(value)))
              and re.fullmatch(r'0|[1-9][0-9]*', token) and int(token) < len(value)):
            value = value[int(token)]
        else:
            raise invalid('JSON Pointer does not resolve in the supplied document')
    return value


def grade(task, result, strict, invalid, answer):
    """Return None only when the original grammar should be tried."""
    s = re.sub(r'(?i)^please +', '', task.strip())
    def match(pattern):
        return re.fullmatch(pattern, s, re.I | re.ASCII | re.S)

    def read(text):
        strict(text)  # Preserve all depth, duplicate-key and finite-number checks.
        try:
            return json.loads(text, parse_float=Decimal)
        except (ValueError, InvalidOperation) as exc:
            raise invalid('Invalid decimal') from exc

    def verdict(ok, reason):
        return answer(2 if ok else 0, reason + (' matched' if ok else ' differed'))

    m = match(rf'{VERB} (?:the following text verbatim:|exactly the text|the exact string|only the string) +({QUOTED})[.]?')
    if m:
        return verdict(read(m[1]) == result, 'Verbatim text')

    m = match(rf'(?:{VERB} the number of|count the) (words|characters|lines) in ({QUOTED})[.?]?')
    if m:
        value = read(m[2])
        count = {'words':len(value.split()), 'characters':len(value),
                 'lines':len(value.splitlines())}[m[1].lower()]
        return verdict(str(count) == result.strip(), m[1].capitalize() + ' count')

    literal = match(rf'{VERB} (?:exactly the|the exact) JSON value:? +(.+)')
    field = match(rf'extract (?:the )?(?:field|key) ({QUOTED}) from (\{{.*\}}) as JSON[.]?')
    array = match(rf'{VERB} a JSON array of exactly ([1-9][0-9]{{0,2}}) (?:(distinct|unique) )?(string|integer|boolean|object|array)s[.]?')
    if match(r'extract JSON Pointer\b.*'):
        pointer = match(rf'extract JSON Pointer ({QUOTED}) from (.+) as JSON[.]?')
        if not pointer:
            raise invalid('Expected a quoted JSON Pointer and a JSON document followed by as JSON')
        expected = resolve_pointer(read(pointer[1]), read(pointer[2]), invalid)
    elif literal:
        raw = literal[1].rstrip()
        expected = read(raw.removesuffix('.'))
    elif field:
        key, obj = read(field[1]), read(field[2])
        if key not in obj:
            raise invalid('Missing reference field and no missing-key policy')
        expected = obj[key]
    elif array:
        n, distinct, dtype = int(array[1]), bool(array[2]), TYPES[array[3].lower()]
        if distinct and ((dtype == bool and n > 2) or dtype in (dict, list)):
            raise invalid('Impossible or unsupported uniqueness rule')
    else:
        return None
    try:
        actual = read(result)
    except invalid:
        return answer(0, 'The result is not unambiguous supported JSON')
    if array:
        if not isinstance(actual,list) or len(actual) != n:
            return answer(0, 'Expected a JSON array of length ' + str(n))
        if not all(type(v) is dtype for v in actual):
            return answer(0, 'Array item has the wrong JSON type')
        if distinct and len(set(actual)) != n:
            return answer(0, 'Array violates the uniqueness requirement')
        return answer(2, 'Array length, item types and applicable uniqueness rules match')
    return verdict(equal(expected, actual), 'JSON value')
