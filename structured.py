"""Offline, bounded JSON Schema and tabular output checks."""
import csv
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
from io import StringIO
import json
import re

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from referencing import Registry

LIMITS = {'type','const','enum','required','dependentRequired','uniqueItems',
          'minItems','maxItems','minLength','maxLength','minimum','maximum',
          'exclusiveMinimum','exclusiveMaximum','minProperties','maxProperties',
          'minContains','maxContains','title','description','$comment','multipleOf','pattern'}
SINGLE = {'items','additionalProperties','contains','if','then','else','not','propertyNames','unevaluatedProperties'}
MANY = {'prefixItems','allOf','anyOf','oneOf'}
MAP = {'properties','dependentSchemas','patternProperties'}
DIALECT = 'https://json-schema.org/draft/2020-12/schema'


def _pattern(s):
    # Literal characters, dot and edge anchors only. No untrusted quantifiers.
    if not isinstance(s,str) or not re.fullmatch(r'\^?[\w. -]{1,64}\$?',s):
        raise ValueError('Unsupported pattern')


def _prepare(schema):
    """Expand only bounded local definitions, never fetch documents or execute callbacks."""
    definitions=schema.get('$defs',{}) if isinstance(schema,dict) else {}
    if not isinstance(definitions,dict) or len(definitions)>32:
        raise ValueError('Invalid definitions')
    budget=[96]
    def visit(s,depth=0,stack=()):
        budget[0]-=1
        if budget[0]<0 or depth>10:
            raise ValueError('Schema exceeds the local complexity limit')
        if type(s) is bool:
            return s
        if not isinstance(s,dict) or s.get('$schema',DIALECT)!=DIALECT:
            raise ValueError('Unsupported schema shape or dialect')
        if '$ref' in s:
            name=s['$ref']
            if set(s)!={'$ref'} or not isinstance(name,str) or not re.fullmatch(r'#/[\$]defs/[\w-]+',name):
                raise ValueError('Unsupported reference')
            key=name.split('/')[-1]
            if key in stack or key not in definitions:
                raise ValueError('Cyclic or unresolved reference')
            return visit(definitions[key],depth+1,stack+(key,))
        result={}
        for k,v in s.items():
            if k=='$schema' or (k=='$defs' and depth==0):
                continue
            if k in SINGLE:
                result[k]=visit(v,depth+1,stack)
            elif k in MANY:
                if not isinstance(v,list):
                    raise ValueError('Expected subschemas')
                result[k]=[visit(x,depth+1,stack) for x in v]
            elif k in MAP:
                if not isinstance(v,dict):
                    raise ValueError('Expected named subschemas')
                if k=='patternProperties':
                    for name in v:
                        _pattern(name)
                result[k]={key:visit(x,depth+1,stack) for key,x in v.items()}
            elif k in LIMITS:
                if k=='pattern':
                    _pattern(v)
                result[k]=v
            else:
                raise ValueError('Unsupported schema keyword')
        return result
    root=visit(schema)
    for key,v in definitions.items():
        Draft202012Validator.check_schema(visit(v,1,(key,)))
    return root


def _number(token):
    val = Decimal(token)
    if not val.is_finite() or abs(val.as_tuple().exponent)>512 or len(val.as_tuple().digits)>512:
        raise ValueError('Number outside supported precision')
    return int(val) if val == val.to_integral_value() else val


def read_json(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj)!=len(pairs):
            raise ValueError('Duplicate key')
        return obj
    def bound(x, depth=0):
        if depth>16 or (isinstance(x,(list,dict)) and len(x)>256):
            raise ValueError('Structure too large')
        if isinstance(x,str):
            x.encode('utf-8')
        if isinstance(x,(list,dict)):
            for k in x:
                bound(k,depth+1)
                if isinstance(x,dict):
                    bound(x[k],depth+1)
    try:
        obj = json.loads(raw,object_pairs_hook=unique,parse_float=_number,
                         parse_int=_number,parse_constant=_number)
        bound(obj)
        return obj
    except (InvalidOperation,RecursionError) as exc:
        raise ValueError('Invalid JSON') from exc


def validator(schema):
    try:
        schema = _prepare(schema)
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ValueError('Invalid schema') from exc
    return Draft202012Validator(schema,registry=Registry())


def spec_for(text):
    m = re.fullmatch(r'(?is)(?:(?:return|produce|output) (?:a |an )?(?:valid )?json(?: (object|array))? (?:matching|satisfying|conforming to) (?:this |the )?(?:json )?schema|json schema):\s*(.+)',text)
    if m:
        s = read_json(m[2])
        if m[1]:
            s = {'allOf':[{'type':m[1].lower()},s]}
        return 'schema', validator(s)
    if text.startswith('{'):
        value = read_json(text)
        if isinstance(value,dict) and set(value)=={'schema'}:
            return 'schema',validator(value['schema'])
        return None
    text = text.removesuffix('.')
    m = re.fullmatch(r'(?i)(?:return|output|produce|provide) (?:only )?(?:a |an )?(?:valid )?json(?: (array|object))?(?: only)?',text)
    if m:
        return 'schema',validator({'type':m[1].lower()} if m[1] else True)
    m = re.fullmatch(r'(?i)(?:return|output|produce|provide) (?:a |an )?(?:valid )?json array (?:of|with) (?:(?:exactly )?(\d{1,3}) )?(unique )?(items?|strings?|integers?|numbers?|booleans?|objects?)',text)
    if m:
        s = {'type':'array','uniqueItems':bool(m[2])}
        kind = m[3].lower().rstrip('s')
        if kind!='item':
            s['items'] = {'type':kind}
        if m[1]:
            if int(m[1])>256:
                raise ValueError('Array too long')
            s['minItems'] = s['maxItems'] = int(m[1])
        return 'schema',validator(s)
    m = re.fullmatch(r'(?i)(?:return|output|produce) (?:a |an )?(?:valid )?json(?: object)? with (exactly|the following|required|at least)(?: the| these)? (?:keys|fields):? (.+)',text)
    if m and ':' not in m[2]:
        tokens = re.split(r', *(?:and )?| and ',m[2])
        if not all(re.fullmatch(r'(?:"[\w-]+"|[\w-]+)',x) for x in tokens):
            raise ValueError('Unsupported key name')
        keys = [x.strip('"') for x in tokens]
        if len(set(keys))!=len(keys):
            raise ValueError('Repeated key')
        return 'schema',validator({'type':'object','properties':{x:True for x in keys},
                                  'required':keys,'additionalProperties':m[1].lower()!='exactly'})
    m = re.fullmatch(r'(?i)(?:return|output|produce) (?:a )?csv(?: file)? with (?:header|columns) ([\w-]+(?:, *[\w-]+)*)(?: and exactly (\d{1,4}) (?:data )?rows?)?',text)
    if m:
        header = [s.strip() for s in m[1].split(',')]
        if len(header)!=len(set(header)):
            raise ValueError('Ambiguous header')
        return 'csv',(header,int(m[2]) if m[2] else None)
    if re.fullmatch(r'(?i)(?:return|output) (?:a |an )?(?:valid )?(?:iso )?date in yyyy-mm-dd format',text):
        return 'date',None
    return None


def grade(kind, spec, raw):
    if kind=='schema':
        try:
            data = read_json(raw)
        except ValueError:
            return False,'Invalid, duplicate-key or oversized JSON'
        with localcontext() as ctx:
            # Exact multipleOf comparisons within the bounded decimal input limits.
            ctx.prec=2200
            err = next(spec.iter_errors(data),None)
        if err is not None:
            return False, 'JSON constraint failed: ' + str(err.validator or 'false schema')
        return True,'JSON satisfies the requested structure'
    if kind=='csv':
        try:
            rows = list(csv.reader(StringIO(raw,newline=''), strict=True))
        except csv.Error:
            return False,'CSV parsing failed'
        header, n = spec
        if not rows or rows[0]!=header:
            return False,'CSV header mismatch'
        if any(len(row)!=len(header) for row in rows[1:]):
            return False,'Inconsistent CSV column count'
        if n is not None and n!=len(rows)-1:
            return False,'CSV data row count mismatch'
        return True,'CSV header, width and requested row count match'
    try:
        if date.fromisoformat(raw).isoformat()==raw:
            return True,'Valid calendar date in requested format'
    except ValueError:
        pass
    return False,'Invalid date or date format'
