"""Translate complete, unambiguous instructions. Never inspect a proposed answer."""
import json
import re
from language import NUMS
from transformations import NUMBER

COUNT = r'(?:[0-9]{1,3}|' + '|'.join(NUMS) + ')'
IDENT = r'[A-Za-z_][A-Za-z_0-9-]{0,63}'
PLURAL = r'(?:seconds?|minutes?|hours?|days?|milliseconds?)'
TYPES = {'text':'string','int':'integer','bool':'boolean','decimal':'number',
         **{x:x for x in ['string','integer','number','boolean','array','object']}}
VERB = r'(?:give(?: me)?|provide|emit|produce|return|output|write|generate)'
NUM_LIST = rf'{NUMBER}(?:, +{NUMBER})*(?:,? and |, +){NUMBER}'
QUANTITY = rf'(?:{NUMBER}|{COUNT}|half|a quarter|one quarter|three quarters)'

def count(s):
    return int(NUMS.get(s.lower(),s))

def names(s):
    raw = re.split(r', *(?:and +)?| +and +',s,flags=re.I)
    if not all(re.fullmatch(rf'(?:{IDENT}|"{IDENT}")',x) for x in raw):
        raise ValueError("Unsupported names")
    parts = [x.strip('"') for x in raw]
    if len(parts)!=len(set(parts)) or not all(re.fullmatch(IDENT,p) for p in parts):
        raise ValueError("Ambiguous field list")
    return parts

def canonical(task):
    if len(task)>2048 or task.startswith('{'):
        return task
    s = task.removesuffix('.').removesuffix('?')
    def match(pattern):
        return re.fullmatch(pattern, s, flags=re.I|re.ASCII)
    m=match(rf'(?:what is|calculate|find|compute|{VERB}) (?:the )?(sum|mean|median|average|maximum|minimum|count) (?:of|for|in) (?:the numbers )?({NUM_LIST})')
    if m:
        items=re.split(r',? and |, +',m[2],flags=re.I)
        return f"Return the {m[1].lower()} of ["+', '.join(str(int(x)) if '.' not in x else x.lstrip('+') for x in items)+']'
    m=match(rf'(add|multiply|divide|subtract) ({NUMBER}) (to|and|by|from) ({NUMBER})(?: and (?:return|output) (?:the )?(?:answer|result))?')
    if m:
        op={('add','to'):'+',('add','and'):'+',('multiply','by'):'*',('multiply','and'):'*',
            ('divide','by'):'/',('subtract','from'):'-'}.get((m[1].lower(),m[3].lower()))
        if op:
            x,y=(m[4],m[2]) if op=='-' else (m[2],m[4])
            return f'Calculate ({x}) {op} ({y})'
    m=match(rf'(?:express|convert|give) ({QUANTITY}) (?:of (?:an? |one )?|an? )?({PLURAL}) (?:as|in|into|to) ({PLURAL})')
    if m:
        q=m[1].lower()
        if q in ('half','a quarter','one quarter','three quarters'):
            q={'half':'0.5','a quarter':'0.25','one quarter':'0.25','three quarters':'0.75'}[q]
        elif re.search(r'\b(?:of|a|an)\b',s,re.I) and q!='a single':
            return task
        return f'Convert {NUMS.get(q,q)} {m[2]} to {m[3]}'
    m=match(rf'how many ({PLURAL}) (?:are (?:there )?in|in) ({NUMBER}|{COUNT}) ({PLURAL})')
    if m:
        return f'Convert {NUMS.get(m[2].lower(),m[2])} {m[3]} to {m[1]}'
    m=match(rf'(?:reply|respond|answer|write)(?: in| using| with)? ((?:(?:exactly|at most|at least) )?{COUNT} (?:words?|lines?|characters?|sentences?))(?:,? (?:and )?(including|excluding|containing|without|include|exclude|starting with|ending with) ("[^"\n]+"|{IDENT}))?')
    if m:
        rule=m[1]
        if m[2]:
            op={'without':'exclude','excluding':'exclude','exclude':'exclude','starting with':'start with','ending with':'end with'}.get(m[2].lower(),'include')
            literal=m[3] if m[3].startswith('"') else json.dumps(m[3])
            if op in ('include','exclude') and not m[3].startswith('"'):
                op+=' word'
            rule+=f'; {op} {literal}'
        if not re.match(r'(?i)(?:exactly|at most|at least) ',rule):
            rule='exactly '+rule
        return rule
    m=match(rf'{VERB} (?:exactly )?({COUNT}) (unique )?(integer|string|boolean|number|object)s?(?: IDs?)? (?:as JSON,? in an array|in a JSON array|as a JSON (?:list|array))')
    if m:
        return f'Return a JSON array of exactly {count(m[1])} {m[2] or ""}{m[3]}s'
    m=match(rf'(?:the (?:answer|result|output) (?:must|should) be|{VERB}) a JSON object (?:containing|including|with)(?: the)?(?: keys?| fields?)? (.+)')
    if m and ':' not in m[1] and not re.match(r'(?i)exactly |at least |required |the following ',m[1]):
        fields=names(m[1])
        return json.dumps({'schema':{'type':'object','required':fields}})
    m=match(rf'(?:respond with|{VERB}) (?:only|exactly) ({COUNT}) fields?[:,] (.+?)(?:,? in JSON| as JSON)')
    if m:
        fields={}
        for part in re.split(r', *(?:and )?| and ',m[2],flags=re.I):
            p=re.fullmatch(rf'({IDENT}) as (?:an? )?([a-z]+)',part,re.I|re.ASCII)
            if not p or p[1] in fields or p[2].lower() not in TYPES:
                raise ValueError('Invalid typed property')
            fields[p[1]]=TYPES[p[2].lower()]
        if len(fields)!=count(m[1]):
            raise ValueError('Inconsistent number of fields')
        return 'Return a JSON object with exactly these fields: '+', '.join(k+':'+v for k,v in fields.items())
    m=match(rf'(?:make|create|{VERB}) (?:a |an )?({COUNT})[- ](?:data[- ])?rows? CSV(?: inventory| file| table)? with (?:columns|headers?) (.+)')
    if m:
        return 'Return CSV with header '+','.join(names(m[2]))+f' and exactly {count(m[1])} data rows'
    m=match(rf'{VERB} (\[[0-9., +\-]{{1,512}}\]) (?:as (?:a |an )?|in )(nondecreasing|nonincreasing|ascending|descending)(?: order)?(?: JSON (?:list|array)| as (?:a )?JSON (?:list|array))(?:[.,] (?:preserve|keep) (?:duplicates|repeats))?')
    if m:
        direction='ascending' if m[2].lower() in ('nondecreasing','ascending') else 'descending'
        return f'Sort {m[1]} in {direction} order as a JSON array'
    m=match(rf'(?:call|use) recall in (?:scope )?({IDENT}) with query ("[^"\n]+"|{IDENT})[.,] (?:return|output) (?:the |an )?(?:ordered )?call trace')
    if m:
        return json.dumps({'calls':[{'name':'recall','arguments':{'scope':m[1],'query':m[2].strip('"')}}]})
    return task
