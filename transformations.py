"""Check self-contained numeric and list transformations with exact arithmetic."""
import ast
from fractions import Fraction
from statistics import median
import re
from structured import read_json

NUMBER = r'[+-]?[0-9]{1,48}(?:\.[0-9]{1,24})?'
TIME = {'second':1,'minute':60,'hour':3600,'day':86400,
        'millisecond':Fraction(1,1000)}


def calculation(source):
    if len(source)>192 or not re.fullmatch(r'[0-9 ()+*/.\-]+',source):
        raise ValueError('Unsupported expression')
    def visit(node):
        if isinstance(node,ast.Constant):
            return Fraction(ast.get_source_segment(source,node))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            return (-1 if isinstance(node.op,ast.USub) else 1)*visit(node.operand)
        if isinstance(node,ast.BinOp):
            x, y = visit(node.left),visit(node.right)
            if isinstance(node.op,ast.Add):
                return x+y
            if isinstance(node.op,ast.Sub):
                return x-y
            if isinstance(node.op,ast.Mult):
                return x*y
            if isinstance(node.op,ast.Div) and y:
                return x/y
        raise ValueError('Unsupported operation')
    try:
        return visit(ast.parse(source,mode='eval').body)
    except (SyntaxError,RecursionError) as exc:
        raise ValueError('Invalid arithmetic') from exc


def scalar(x):
    if type(x) in (bool,str,type(None)):
        return type(x).__name__,x
    if isinstance(x,(dict,list)):
        raise ValueError('Only flat arrays supported')
    return 'number',Fraction(x)


def spec_for(text):
    text = text.removesuffix('?').removesuffix('.')
    s = re.sub(r'(?i)^(?:return|compute|calculate|find|what is|give me|output) (?:the )?', '',text)
    m = re.fullmatch(r'(?i)(sum|average|mean|median|minimum|maximum|min|max|count|number of items) (?:of|in) (\[.*\])',s)
    if m:
        data = read_json(m[2])
        op = m[1].lower()
        if op in ('count','number of items'):
            return 'number',(Fraction(len(data)),None)
        if not data or any(scalar(v)[0]!='number' for v in data):
            raise ValueError('Expected nonempty numeric array')
        values = [Fraction(x) for x in data]
        funcs = {'sum':sum,'mean':lambda x:sum(x)/len(x),'average':lambda x:sum(x)/len(x),
                 'minimum':min,'min':min,'maximum':max,'max':max,'median':median}
        return 'number',(funcs[op](values),None)
    m = re.fullmatch(rf'(?i)({NUMBER})% of ({NUMBER})',s)
    if m:
        return 'number',(Fraction(m[1])*Fraction(m[2])/100,None)
    m = re.fullmatch(rf'(?i)convert ({NUMBER}) ([a-z]+) (?:to|into) ([a-z]+)',s)
    if m:
        a,b = (v.lower().removesuffix('s') for v in (m[2],m[3]))
        if a not in TIME or b not in TIME:
            raise ValueError('Unsupported time units')
        return 'number',(Fraction(m[1])*TIME[a]/TIME[b],b)
    if s!=text and re.fullmatch(r'[0-9 ()+*/.\-]+',s) and re.search('[0-9]',s):
        return 'number',(calculation(s),None)
    m = re.fullmatch(r'(?i)(?:deduplicate|remove duplicates from|distinct values in) (\[.*\])(?:,? preserving (?:the )?(?:original )?order| in first-seen order)',s)
    if m:
        return 'sequence',list(dict.fromkeys(map(scalar,read_json(m[1]))))
    m = re.fullmatch(r'(?i)(?:sort|order) (?:these |the )?numbers (?:from )?(largest to smallest|smallest to largest|ascending|descending): *([0-9., +\-]+)',s)
    if m:
        nums = [x.strip() for x in m[2].split(',')]
        if not all(re.fullmatch(NUMBER,x) for x in nums):
            raise ValueError('Invalid numbers')
        return 'sequence',[('number',v) for v in sorted(map(Fraction,nums),
                          reverse=m[1].lower() in ('largest to smallest','descending'))]
    return None


def grade(kind, spec, raw):
    if kind=='sequence':
        try:
            seq = read_json(raw)
            if isinstance(seq,list) and list(map(scalar,seq))==spec:
                return True,'Array order, types and multiplicities match'
        except ValueError:
            pass
        return False,'Expected a matching ordered JSON array'
    value,unit = spec
    m = re.fullmatch(rf'({NUMBER}|[+-]?[0-9]{{1,48}}/[1-9][0-9]{{0,47}})(?: +([A-Za-z]+))?',raw.strip())
    symbol = m[2] if m else None
    aliases={'s':'second','sec':'second','min':'minute','h':'hour','hr':'hour','ms':'millisecond'}
    if symbol:
        symbol=aliases.get(symbol,symbol.lower().removesuffix('s'))
    if not m or (m[2] and symbol!=unit):
        return False,'Unrecognized numeric output or unexpected unit'
    if Fraction(m[1])!=value:
        return False,'Computed value differs from the result'
    return True,'Exact numeric result matches'
