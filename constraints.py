"""Small, explicit grammar for verifiable instructions beyond memory tasks."""
from decimal import Decimal, InvalidOperation
import json
import re


def parse_rules(text):
    """All clauses must match. Unknown qualifiers are never silently ignored."""
    from language import QUOTED
    raw = text.strip().removesuffix('.')
    cuts = []
    last = 0
    for quote in QUOTED.finditer(raw):
        cuts.extend(i for i in range(last, quote.start()) if raw[i]==';')
        last = quote.end()
    cuts.extend(i for i in range(last, len(raw)) if raw[i]==';')
    clauses = [raw[a+1:b].strip() for a,b in zip([-1]+cuts,cuts+[len(raw)])]
    if len(clauses)>12:
        return None
    rules = []
    for c in clauses:
        if c.lower() in ('use only uppercase letters','use only lowercase letters'):
            rules.append(('alphabet',c.lower().split()[2]))
            continue
        # Case-insensitive commands. Case-sensitive quoted literals.
        m = re.fullmatch(r'(?i:(?:return |output |write |use )?(exactly|at most|at least) ([0-9]{1,5}) (words?|lines?|characters?|sentences?|bullet points?))', c)
        if m:
            rules.append(('count',m[1].lower(),int(m[2]),m[3].lower().rstrip('s')))
            continue
        m = re.fullmatch(r'(?i:(start with|end with|include word|exclude word|include|exclude|return exactly|output exactly)) ("(?:[^"\\]|\\.)*")',c)
        if m:
            try:
                value=json.loads(m[2])
                value.encode('utf8')
            except ValueError:
                return None
            if not value:
                return None
            rules.append((m[1].lower(),value))
            continue
        m = re.fullmatch(r'(?i:(?:sort|order) (?:the numbers )?\[([0-9., +\-]{1,512})\] (?:in )?(ascending|descending)(?: order)?(?: as (?:a )?json array)?)',c)
        if m and len(clauses)==1:
            nums = [s.strip() for s in m[1].split(',')]
            if not all(re.fullmatch(r'[+-]?[0-9]+(?:\.[0-9]+)?',s) for s in nums):
                return None
            rules.append(('sort',sorted(map(Decimal,nums),reverse=m[2].lower()=='descending')))
            continue
        return None
    # Inconsistent bounds or incompatible exact-output specifications are unsupported.
    for unit in ('word','line','character','sentence','bullet point'):
        limits = [r for r in rules if r[0]=='count' and r[3]==unit]
        if max([r[2] for r in limits if r[1]!='at most']+[0])>min(
                [r[2] for r in limits if r[1]!='at least']+[32768]):
            return None
    if len({r[1] for r in rules if r[0]=='alphabet'})>1:
        return None
    exact = [r[1] for r in rules if r[0] in ('return exactly','output exactly')]
    if exact and not all(matches(r, exact[0]) for r in rules):
        return None
    if any(q[1] in p[1] for p in rules if p[0] in ('start with','end with','include')
           for q in rules if q[0]=='exclude'):
        return None
    if any(not (p[1].startswith(q[1]) or q[1].startswith(p[1])) for p in rules
           for q in rules if p[0]==q[0]=='start with'):
        return None
    if any(not (p[1].endswith(q[1]) or q[1].endswith(p[1])) for p in rules
           for q in rules if p[0]==q[0]=='end with'):
        return None
    return list(dict.fromkeys(rules)) if rules[0][0]!='sort' else rules


def matches(rule, result):
    op, target = rule[:2]
    if op=='alphabet':
        return result.isalpha() and (result.isupper() if target=='uppercase' else result.islower())
    if op=='count':
        _, relation, n, unit = rule
        lines = result.splitlines()
        actual = {'sentence':sum(bool(x.strip()) for x in re.split(r'[.!?]+(?:\s+|$)',result)),
                  'word':len(result.split()),'line':len(lines),'character':len(result),
                  'bullet point':sum(bool(re.match(r'^\s*[-*•]\s+\S',s)) for s in lines)}[unit]
        return {'at least':actual>=n, 'at most':actual<=n,'exactly':actual==n}[relation]
    if op=='sort':
        try:
            a=json.loads(result,parse_float=Decimal,parse_int=Decimal)
            return isinstance(a,list) and all(type(x) is Decimal for x in a) and a==target
        except (ValueError,RecursionError,InvalidOperation):
            return False
    if op=='start with':
        return result.startswith(target)
    if op=='end with':
        return result.endswith(target)
    if op in ('include word','exclude word'):
        present=bool(re.search(r'(?<![\w-])'+re.escape(target)+r'(?![\w-])',result))
        return present if op=='include word' else not present
    if op=='include':
        return target in result
    if op=='exclude':
        return target not in result
    return result==target
