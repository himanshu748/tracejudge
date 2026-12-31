"""TraceJudge 0.7.0. Offline provider for TASK_EXECUTION_QUALITY_GENERAL."""
import json
import math
import exact_tasks
import objective_tasks
from pathlib import Path
import re

import hydra_core as hm
import structured
import phrasing
import exchange
import transformations
from language import normalize, NUMS
from constraints import parse_rules, matches

TOOLS = json.loads(Path(__file__).with_name("tools.json").read_text())
INTENT = 'TASK_EXECUTION_QUALITY_GENERAL'
MAX_BODY = 65536
VERDICTS = ('fails', 'partially_satisfies', 'satisfies')


class Invalid(ValueError):
    """A request is malformed or outside the supported task grammar."""


def check(valid, why="Invalid task specification"):
    if not valid:
        raise Invalid(why)


def unique(pairs):
    out = {}
    for key, value in pairs:
        check(key not in out, "Duplicate JSON key")
        out[key] = value
    return out


def strict(raw):
    def visit(v, depth=0):
        check(depth <= 16, "Excessive nesting")
        if isinstance(v, str):
            v.encode('utf8')
        if type(v) is float:
            check(math.isfinite(v), "Non-finite number")
        if isinstance(v, (list, dict)):
            for k in v:
                visit(k, depth+1)
                if isinstance(v, dict):
                    visit(v[k], depth+1)
    try:
        value = json.loads(raw, object_pairs_hook=unique)
        visit(value)
        return value
    except (ValueError, RecursionError) as exc:
        raise Invalid("Malformed or ambiguous JSON") from exc


def answer(grade, reason, points=None):
    return dict(verdict=VERDICTS[grade], reason=reason,
                score=round((0, 5, 10)[grade] if points is None else points, 6))


def validate_call(name, args):
    check(isinstance(name, str) and name in TOOLS, "Unknown tool")
    spec = TOOLS[name]['arguments']
    check(isinstance(args, dict) and not args.keys()-spec.keys(), "Unexpected arguments")
    out = {}
    for k, rule in spec.items():
        check(k in args or 'default' in rule, "Required argument absent")
        v = args.get(k, rule.get('default'))
        out[k] = v
        kind = rule['type']
        if v is None and kind.endswith(' | None'):
            continue
        if kind.startswith('str'):
            check(isinstance(v, str) and v.strip(), "Expected nonempty text")
            bound = dict(content=hm.MAX_CONTENT_LENGTH, query=hm.MAX_QUERY_LENGTH,
                         reason=hm.MAX_REASON_LENGTH, idempotency_key=hm.MAX_IDEMPOTENCY_KEY_LENGTH,
                         scope=hm.MAX_SCOPE_LENGTH, entity_ref=hm.MAX_ENTITY_REF_LENGTH).get(k, 32)
            check(len(v) <= bound, "Text too long")
            if k == 'memory_id':
                check(re.fullmatch('[0-9]+', v) and int(v)<2**63, "Invalid memory ID")
        elif kind == 'int':
            check(type(v) is int and 1 <= v <= (3 if k == 'max_hops' else 100),
                  "Invalid integer or range")
        elif kind.startswith('list[str]'):
            check(isinstance(v, list) and len(v)<=64 and
                  all(isinstance(x, str) and x.strip() and len(x)<=256 for x in v),
                  "Invalid reference list")
            if k == 'derived_from':
                check(all(re.fullmatch('[0-9]{1,19}', x) and int(x)<2**63 for x in v),
                      "Invalid source ID")
        else:
            raise Invalid("Unsupported argument type")
    return out


def calls(raw):
    check(isinstance(raw, list) and len(raw)<=32, "Expected an ordered list of calls")
    normalized = []
    retries = {}
    for call in raw:
        check(isinstance(call, dict) and set(call)=={'name','arguments'}, "Invalid call envelope")
        name = call['name']
        args = validate_call(name, call['arguments'])
        if args.get('idempotency_key') is not None:
            key = (args['scope'], args['idempotency_key'])
            check(retries.setdefault(key, args)==args, "Conflicting retry payload")
        normalized.append((name, args))
    return normalized


class Snapshot:
    """Replay the read-only Cypher filters for an ordered caller-supplied fixture."""
    def __init__(self, rows):
        check(isinstance(rows,list) and len(rows)<=128)
        self.rows = []
        self.visible = set()
        self.excluded = {}
        seen = set()
        for i, row in enumerate(rows):
            check(isinstance(row,list) and len(row) in (5,6))
            mid, scope, status, trust, content = row[:5]
            validate_call('explain_trust', dict(scope=scope,memory_id=mid))
            check(mid == str(int(mid)) and mid not in seen and scope==scope.strip())
            seen.add(mid)
            check(status in ('active','contradicted','superseded','forgotten'))
            check(type(trust) in (int,float) and 0 <= trust <= 1)
            refs = row[5] if len(row)==6 else []
            validate_call('remember', dict(scope=scope, content=content, entity_refs=refs))
            entities = {hm._entity_id(scope,x) for x in hm._normalize_entity_refs(refs)}
            item = dict(id=mid, status=status, trust_score=trust, content=content,
                        created_at=f"{i:04d}")
            self.rows.append((scope, entities, item))

    def query(self, _cypher, params):
        wanted = {v for k,v in params.items() if k.startswith("entity_id_")}
        matches = [row for scope, refs, row in reversed(self.rows)
                   if scope == params['scope'] and row['status'] not in
                   (params['forgotten'],params['superseded']) and (not wanted or refs & wanted)]
        self.visible = {row['id'] for row in matches}
        for scope, _, row in self.rows:
            if scope != params['scope']:
                self.excluded[row['id']] = "Memory outside the requested scope"
            elif row['status'] in ('superseded','forgotten'):
                self.excluded[row['id']] = "Excluded memory status: " + row['status']
            elif row['id'] not in self.visible:
                self.excluded[row['id']] = "Memory outside requested entities"
        return matches


def parse_task(task):
    task = re.sub(r'(?i)^please +','',task.strip())
    try:
        task = phrasing.canonical(task)
    except (ValueError, ArithmeticError) as exc:
        raise Invalid("Ambiguous or inconsistent task") from exc
    # A tightly bounded prose form for small typed-output jobs.
    match = re.fullmatch(r'(?i:return (?:a )?json object with exactly (?:these )?(?:keys|fields):)\s*(.+?)\.?',task.strip())
    if match and '"' not in match[1] and ' and ' not in match[1]:
        fields = {}
        for pair in match[1].split(','):
            m = re.fullmatch(r'([A-Za-z_][A-Za-z_0-9-]*)(?:\s*:\s*(string|number|integer|boolean|array|object))?', pair.strip())
            check(m and m[1] not in fields)
            fields[m[1]] = m[2] or 'any'
        return 'fields', fields
    if not task.startswith('{') or re.match(r'^\{\s*"schema"\s*:',task):
        try:
            # Normalize a spelled-out array size without altering quoted values.
            text = re.sub(r'(?i)^(.*?json array (?:of |with )(?:exactly )?)('+
                          '|'.join(NUMS)+r') ',lambda m:m[1]+NUMS[m[2].lower()]+' ',
                          task) if '"' not in task else task
            extra = structured.spec_for(text) or transformations.spec_for(task)
            if extra:
                return extra
        except (ValueError, ArithmeticError, RecursionError) as exc:
            raise Invalid('Unsupported or invalid reference specification') from exc
    if not task.lstrip().startswith('{'):
        checks = parse_rules(task) or parse_rules(normalize(task))
        check(checks, "Unsupported or inconsistent task clauses")
        return 'rules', checks
    spec = strict(task)
    check(isinstance(spec,dict))
    if set(spec)=={'mcp'}:
        return 'mcp', exchange.plan(spec['mcp'],calls,check)
    if set(spec)=={'calls'}:
        return 'calls', calls(spec['calls'])
    if set(spec)=={'recall','rows'}:
        args = validate_call('recall', spec['recall'])
        db = Snapshot(spec['rows'])
        ranked = hm.RecallEngine(db).recall(**args)
        return 'recall', ([x['id'] for x in ranked], db)
    raise Invalid("Unsupported task. Supply calls, recall with rows, or an exact JSON field request")


def compare(kind, ref, got):
    if kind=='mcp':
        return exchange.compare(ref,got,calls,check,answer)
    if kind=='fields':
        types = {'string':(str,), 'number':(int,float), 'boolean':(bool,),
                 'integer':(int,), 'array':(list,), 'object':(dict,)}
        if not isinstance(got,dict) or got.keys()-ref.keys():
            return answer(0, "Expected an object with no extra keys")
        hits = sum(k in got and (t=='any' or type(got[k]) in types[t]) for k,t in ref.items())
        if hits==len(ref):
            return answer(2, "Exact field set and declared JSON types match")
        return answer(int(hits>0), f"{hits}/{len(ref)} fields present and correctly typed", 10*hits/len(ref))
    if kind=='calls':
        actual = calls(got)
        for i, (a,b) in enumerate(zip(actual,ref),1):
            if a[0] != b[0]:
                return answer(0, f"Step {i} uses an unexpected tool or order")
            if a[1]['scope'] != b[1]['scope']:
                return answer(0, f"Step {i} uses the wrong scope")
            if a[1] != b[1]:
                return answer(0, f"Step {i} changes required arguments")
        if len(actual)>len(ref):
            return answer(0, "Additional unrequested call")
        if len(actual)<len(ref):
            return answer(int(bool(actual)), f"Only {len(actual)}/{len(ref)} ordered steps completed",
                          10*len(actual)/len(ref))
        return answer(2, "All typed calls match the required sequence and arguments")
    expected, db = ref
    check(isinstance(got,list) and all(isinstance(x,str) for x in got), "Expected a list of IDs")
    if got==expected:
        return answer(2, "Correct abstention" if not got else "Scoped recall and rank match")
    if len(set(got))!=len(got):
        return answer(0, "Duplicate memory ID")
    for mid in got:
        if mid not in db.visible:
            return answer(0, db.excluded.get(mid, "Unknown ID or no searchable query terms"))
    if not got or not set(got).issubset(expected):
        return answer(0, "Missing required evidence or returned an unqualified memory")
    return answer(1, "Relevant IDs, but incomplete or misordered", 8*len(got)/len(expected))


def judge(request):
    check(isinstance(request,dict) and set(request)=={'task','result'} and
          all(isinstance(s,str) and len(s)<=32768 for s in request.values()),
          "Expected task and result strings")
    task = request['task'].strip()
    if re.match(r'^\{\s*"rubric"\s*:', task):
        return grade_rubric(strict(task), request['result'])
    return judge_single(request)


def grade_rubric(spec, result):
    """Grade a caller-supplied bounded list of independently checkable criteria.

    An unsupported or ambiguous criterion invalidates the whole rubric, rather
    than quietly dropping its weight or inferring a subjective judgment.
    """
    check(isinstance(spec, dict) and set(spec) == {'rubric'}, "Expected a rubric-only reference object")
    criteria = spec['rubric']
    check(isinstance(criteria, list) and 1 <= len(criteria) <= 12, "Expected 1 to 12 rubric criteria")
    ids = set()
    for criterion in criteria:
        check(isinstance(criterion, dict) and set(criterion) == {'id','task','weight'},
              "Each criterion needs id, task and weight")
        cid, task, weight = criterion['id'], criterion['task'], criterion['weight']
        check(isinstance(cid, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', cid) and cid not in ids,
              "Criterion IDs must be distinct and bounded")
        check(isinstance(task, str) and task.strip() and len(task) <= 8192,
              "Criterion task must be nonempty and at most 8192 characters")
        check(type(weight) is int and 1 <= weight <= 100, "Criterion weight must be an integer from 1 to 100")
        ids.add(cid)
    weighted_score = 0.0
    weight_sum = 0
    unmatched = []
    all_failed = True
    for criterion in criteria:
        # Deliberately call only the original single-task engine. Nested rubrics
        # are unsupported and therefore cannot multiply work or evade bounds.
        try:
            outcome = judge_single({'task':criterion['task'], 'result':result})
        except Invalid as exc:
            raise Invalid("Unsupported criterion: " + criterion['id']) from exc
        weight = criterion['weight']
        weighted_score += weight * outcome['score']
        weight_sum += weight
        if outcome['verdict'] != 'fails':
            all_failed = False
        if outcome['verdict'] != 'satisfies':
            unmatched.append(criterion['id'])
    if not unmatched:
        return answer(2, "All supplied rubric criteria match")
    if all_failed:
        return answer(0, "No supplied rubric criterion was satisfied", 0)
    return answer(1, "Incomplete criteria: " + ", ".join(unmatched), weighted_score / weight_sum)


def judge_single(request):
    """Evaluate one criterion without recursively interpreting rubric envelopes."""
    objective = objective_tasks.grade(request["task"], request["result"], strict, Invalid, answer)
    if objective is not None:
        return objective
    literal = exact_tasks.grade(request["task"], request["result"], strict, Invalid, answer)
    if literal is not None:
        return literal
    kind, ref = parse_task(request['task'])
    if kind in ('number','sequence','date','schema','csv'):
        engine = transformations if kind in ('number','sequence') else structured
        correct, reason = engine.grade(kind,ref,request['result'])
        return answer(2 if correct else 0,reason)
    if kind=='rules':
        failed = [str(i) for i,r in enumerate(ref,1) if not matches(r,request['result'])]
        if not failed:
            return answer(2, "All explicit constraints match")
        passed = len(ref)-len(failed)
        if not request['result'].strip():
            return answer(0, "No output and a required constraint failed")
        return answer(int(passed>0), "Failed clauses " + ", ".join(failed), 10*passed/len(ref))
    try:
        return compare(kind,ref,strict(request['result']))
    except Invalid as exc:
        return answer(0, str(exc))
