"""Normalize a bounded instruction grammar while leaving quoted text intact."""
import re

NUMS = {n:str(i) for i,n in enumerate('zero one two three four five six seven eight nine ten eleven twelve'.split())}
NUMS['a single']='1'
QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
SPLIT = re.compile(r'(?i) *; *|\. +|,? +and +|\n+')


def normalize(task):
    raw = re.sub(r'(?i)^please +','',task.strip()).removesuffix('.')
    if len(raw)>4096:
        return task
    literals=[]
    def mask(m):
        literals.append(m[0])
        return f'@{len(literals)-1}@'
    if '@' in QUOTED.sub('',raw):
        return task
    masked=QUOTED.sub(mask,raw)
    if '"' in masked:
        return task
    parts=SPLIT.split(masked)
    if len(parts)>12:
        return task
    out=[]
    for part in parts:
        p=part.lower().strip()
        if re.fullmatch(r'(?:output|return) (?:exactly |only )?@[0-9]+@',p):
            out.append("return exactly "+literals[int(p.split('@')[1])])
            continue
        p=re.sub(r'^(?:respond in|write|give me|provide|use|return|output) +(?=(?:at least|at most|exactly|no more than|no fewer than|a single|[0-9]|'+'|'.join(NUMS)+r'))','',p)
        p=re.sub(r'^no more than ', 'at most ',p)
        p=re.sub(r'^no fewer than ', 'at least ',p)
        p=re.sub(r'\b('+'|'.join(NUMS)+r')\b',lambda m:NUMS[m[0]],p)
        p=re.sub(r'^(?=[0-9]+ )','exactly ',p)
        p=re.sub(r'^(?:return|output) only ', 'return exactly ',p)
        p=re.sub(r'^(?:do not include|avoid|omit) ', 'exclude ',p)
        p=re.sub(r'^(?:begin with|must start with) ', 'start with ',p)
        p=re.sub(r'^must end with ', 'end with ',p)
        p=re.sub(r'^must include ', 'include ',p)
        p=re.sub(r'@([0-9]+)@',lambda m:literals[int(m[1])],p)
        out.append(p)
    return '; '.join(out)
