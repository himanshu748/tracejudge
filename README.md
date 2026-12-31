# TraceJudge 0.7.0

[Try the live demo](https://tracejudge-hydra.vercel.app) · [Miner manifest](https://tracejudge-hydra.vercel.app/tracejudge-v7.yaml) · [13-step transcript](walkthrough.txt) · [Telegraph MCP evidence](discovery/telegraph_intent.json)

A specialist Miner for [Mission 10, Model Economy](https://github.com/telegraphprotocol/bounties/issues/198). Given a task and an agent's reported result, check whether a typed plan, memory lookup or explicit constraint was met. No model calls, network clients, database, API key or wallet are required. A submitted trace is evidence supplied by the caller. The service cannot attest that an action actually ran.

## New in 0.7.0 — objective workflow and data operations

This release adds a generic caller-supplied ordered workflow evidence profile as well as explicit JSON pointer extraction, field projection, typed record filtering and counting, stable record sorting, exact numeric field aggregation, and literal text transformations. Data operations work entirely on source operands embedded in the task. There is no file access, model invocation, tool execution or network lookup in the judge. Generic workflow evidence is self-reported; matching an explicit output does **not** authenticate a performed action.

Try the **Records** or **Workflow** tabs in the demo. The deterministic workflow rubric `{"workflow":[{"id":"extract","expected":[1,2]},{"id":"sum","expected":3}]}` expects a JSON array of objects, each with exactly `id`, `status` (`complete`) and `output`, in the specified order. Full correct output earns 10, a matching proper prefix earns proportional credit, and a wrong/missing ID, additional step, wrong status or incorrect output is a non-pass. The task must include 1–32 distinct steps.

Example full natural-language requests:

- `Extract the JSON pointer "/x/1/name" from {"x":[{},{"name":"Pune"}]} as JSON.` → `"Pune"` (RFC 6901 slash/tilde escapes, explicit pointer, 16 segments maximum).
- `Filter records [{"id":"A","ready":true},{"id":"B","ready":1}] where "ready" equals true as a JSON array.` → `[{"id":"A","ready":true}]` (JSON booleans are distinct from numbers).
- `Return the mean of the field "qty" in records [{"qty":1},{"qty":2},{"qty":2}].` → `5/3` (exact rational, no silent rounding).
- `Sort records [{"id":"A","qty":2},{"id":"B","qty":1}] by "qty" in ascending order as a JSON array.` → `[{"id":"B","qty":1},{"id":"A","qty":2}]` (ties preserve source order; only consistently numeric or textual fields).
- `Split the string "a,,b," on "," as a JSON array.` → `["a","","b",""]` (literal delimiter, empty fields retained).

Records are bounded to 128 rows and nested collections to 256 entries; numbers are bounded in precision and scale. All required source fields must exist. A malformed reference, contradictory or unknown instruction, unsupported subjective task, or request to attest real-world execution returns 422; it is not silently scored. Invalid candidate outputs for supported tasks fail. The compatibility and accuracy claims are limited to the explicitly supported grammar.

Reproduce with `python -m unittest -v test_objective_tasks` and `python -m unittest -q`. On 19 synthetic task pairs (38 candidate outputs), 0.6.0 abstained on all; 0.7.0 makes 38 correct decisions. The 15 out-of-scope fixtures still abstain. Also exercised: 160 seeded record outcomes, generic workflow pass/partial/fail, and loopback HTTP consistency. These are original development fixtures, not withheld Telegraph validation inputs, and do not imply live qualification or a network ranking. This release is unregistered until independent platform approval. The historical versioned v6 manifest is preserved unchanged.

## New in 0.6.0

TraceJudge now checks exact JSON values, one-field extraction, fixed-length arrays, verbatim strings and counts over quoted input. Try `Return a JSON array of exactly 3 distinct strings.` with `["A","B","A"]`. The duplicate violates uniqueness. A JSON boolean is distinct from a number, so `false` cannot stand in for `0`. Word counts split on whitespace, character counts use Unicode code points and line counts use Python splitlines. Integers in typed arrays must be integer literals.

Run `python -m unittest test_exact_tasks` for 16 positive/negative pairs and seven abstentions. Missing reference fields, conflicting keys and unrecognized qualifiers stay outside the supported grammar. A 422 counts as unanswered in network validation. No claim of network activation or judgment accuracy on general prose is made.

## New in 0.5.0

A tool call can have the right name, scope and arguments and still fail. Try **MCP replies** in the demo. Switch the response flag to true or change the reply ID. The new mode checks results as well as requests. The original calls mode still grades plans and can be used without reply evidence.

For a [text-only MCP exchange](https://modelcontextprotocol.io/specification/2025-11-25/server/tools), put a JSON object with one key, mcp, in the task string. Supply 1–32 planned steps. Each needs name, arguments and the exact expected text. Pass the ordered array of JSON-RPC 2.0 requests and responses in the result string. Requests must appear in plan order. Responses may arrive in any order after their requests. [IDs](https://modelcontextprotocol.io/specification/2025-11-25/basic) must be unique within the transcript. An integer and a string with the same digits differ.

The supported subset requires one plain text block per response. Additional metadata, structured content, other message kinds and multi-block results fall outside this profile and fail the check. Strip unrelated setup messages before grading. A missing reply loses its step credit. A changed scope, protocol or tool error, wrong text, extra request or mismatched ID fails the exchange. Supplied traces cannot authenticate execution or prove that the service performed a side effect.

Run `python3 replay.py` to reproduce the [24 controlled comparisons](validation/exchange.json). Two use unmodified exchanges. The rest exercise changes and edge conditions on the same small capture. Projecting the evidence down to ordered calls and grading only those produced 7 correct verdicts and 17 false full passes. The exchange mode produced 24 correct verdicts with zero false passes. This measures the value of seeing replies on constructed cases. It is not a general accuracy estimate.

To regenerate [the recording](validation/recording.json), install `mcp==1.29.0` in a separate development environment alongside requirements.txt and run `python3 capture.py`. The official Python SDK connects an in-memory client and server. Two calls use HydraMind recall over three fictional rows. A third exercises a deliberate error. This local experiment makes no Telegraph request and incurs no fees. Production needs no MCP SDK.

### Hosted replay

Run `python3 smoke.py --live` with curl installed. The client compares the registered YAML bytes and sends the 18 existing checks plus the 24 transcript checks with three workers. All 42 HTTP responses matched the local engine, including one expected 422 for subjective prose. Client-side median was 3.771 seconds and nearest-rank p95 was 5.243 seconds. These timings include transport and process startup. One short run cannot establish uptime or sustained capacity. No protocol routing or billing was involved.

## New in 0.4.0

The parser now recognizes more ways to ask for arithmetic, time conversions, word constraints, typed JSON, CSV, ordered lists and recall traces. For example, "Reply in three words, including sync." requires a standalone keyword. "Please sync now" passes and "Please pause now" meets only the length condition. Try **Wording** in the demo. A free-form topic or unfamiliar qualifier may still return HTTP 422.

The post-release wording audit is now a regression set. Version 0.3.0 answered 10 of 20 and declined the other ten. Version 0.4.0 classified all 20 correctly as full passes or non-passes. Run `python3 wording.py` to compare with [saved outputs](validation/wording.json). To reproduce the earlier behavior, run the same script inside a checkout of [the original release](https://github.com/himanshu748/tracejudge/tree/6ade9da45005da44c54b91389327086bf2f86da2). The [additional checks](test_phrasing.py) exercise 18 pairs of correct and incorrect results plus 12 unsupported or contradictory tasks. These are development tests. The [live run](live.json) compares 42 direct HTTPS requests against local behavior, including the ten previously declined forms. The registered manifest and service identity are unchanged.

## Checks introduced in 0.3.0

The service now checks mixed plain-language instructions, quoted terms, numeric and list transformations, tabular output, calendar dates and a limited JSON Schema 2020-12 profile. The original eight HydraMind tool checks and snapshot replay remain available. The run below exercises the HTTP route on loopback. Direct HTTPS checks are recorded separately in [live.json](live.json). This is still a specialist checker.

| New evaluation | 0.1.0 | 0.3.0 |
|---|---:|---:|
| Text constraints | 4/24 scored | 24/24 scored |
| Data transformations | 2/24 scored | 24/24 scored |
| Output structure | 2/24 scored | 24/24 scored |
| Cases expected to abstain | 18/18 declined | 18/18 declined |
| Selected public schema tests | 728 declined | 382 valid and 346 invalid classified correctly |

The first three rows measure coverage. Both versions correctly distinguished full passes from non-passes on the cases they answered. The new prompts are development examples seen while building the service. The public schema tests supply independent labels and were also used to fix coverage gaps. Neither set estimates performance on hidden Telegraph tasks. A 422 response counts against actual [Miner validation](https://anjoman.ai/docs/miners/miner-validation).

See [validation notes](validation/README.md) for exact data sources and scoring. The old module under validation/ is included for repeatability.

## Run locally

Use Python 3.12. Tested on CPython 3.12.16. From this directory, install the pinned packages once if needed. Only installation needs package access. All checks run offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 demo.py
python3 -m unittest -v
python3 evaluate.py
python3 benchmark.py
```

The demo starts a temporary server on the loopback interface and exercises thirteen outcomes. See walkthrough.txt for an accessible transcript. The only optional dependency is PyYAML 6.0.3 for the manifest test. Without it that one test skips. The evaluation overwrites results.json and evidence.jsonl. Verdicts should reproduce, timings will vary. For interactive use start `python3 judge_http.py` in one terminal and run in another

```sh
curl -sS -H 'Content-Type: application/json' --data-binary @recall-foreign.json http://127.0.0.1:8765/judge
curl -sS -H 'Content-Type: application/json' --data-binary @recall-current.json http://127.0.0.1:8765/judge
```

Try changing the result from ["3"] to ["1"] or ["2"]. The first is in dev, the second is superseded, the third is current in prod. Nothing is written to HydraMind.

## Contract and scoring

The [public node](https://devnode.telegraphprotocol.com/engine/v1/intents/TASK_EXECUTION_QUALITY_GENERAL) on 23 December 2026 listed the active canonical judgment child TASK_EXECUTION_QUALITY_GENERAL. The parent TASK_EXECUTION_QUALITY is a prefix. The child listed 17 Miners and an active evaluator. Listing metadata alone cannot establish quality or usage. The [Miner manifest](miner.yaml) maps task and result to the live endpoint. Use `python3 smoke.py --live` with curl installed to verify the hosted manifest and eighteen example requests against the local implementation. Direct HTTP uses no API credits. The public deployment uses a free Vercel plan with finite quotas and possible cold starts. Treat this as a test service with no uptime guarantee. Telegraph routing may incur a separate testnet charge. No production earnings are claimed.

POST /judge with application/json. The only keys are task and result, both strings, each at most 32,768 characters. The outer body limit is 65,536 UTF-8 bytes. For a structured rubric, serialize the nested data into each string as the sample files show. The on-chain layout caps EACH input at 256 bytes and processes only verdict. Reason and score are off-chain. Use short fixtures for that path. Longer tests cover direct HTTP only.

| Task | Expected result | Decision |
|---|---|---|
| {"recall":{"scope":"prod","query":"deploy"},"rows":[["2","prod","active",1,"deploy Monday"]]} | ["2"] | Exact order earns 10. A subset or wrong order with only qualified IDs earns 8 × returned fraction. An unsupported, repeated, missing-all or forbidden ID fails. Empty is correct if no evidence qualifies. |
| {"calls":[{"name":"timeline","arguments":{"scope":"prod","entity_ref":"api"}}]} | Array of the required name/arguments envelopes | Explicit defaults equal omitted defaults. Exact match earns 10. A nonempty proper prefix earns 10 × completed fraction. Wrong order, argument, scope or any extra call fails. |
| Return a JSON object with exactly these fields: id:string, count:integer | {"id":"A","count":2} | A subset of correctly typed keys earns proportional credit. Extra keys fail. Types are string, integer, number, boolean, object or array. Untyped keys test presence. |
| Write exactly 3 words; start with "Fix" | Fix test suite | Semicolon-separated counts (words, characters, lines, bullet points), case-sensitive quoted include, exclude, start with, end with or return exactly. Clauses have equal weight. A single numeric sort task checks the full ordered JSON array including duplicates. |

Rows are oldest first, with unique decimal ID strings, scope, status, trust in [0,1], text and optional entity list. Row index substitutes for timestamp. The in-memory reader implements scope, status and entity filters for the pinned query. HydraMind ranks by trust times lexical coverage, requires coverage of at least 0.8 and uses trust and recency for ties. Contradicted rows can still rank. Forgotten and superseded rows cannot. The service accepts complete snapshots as given. Use sanitized examples only.

Tool checks cover all eight signatures in tools.json. The contract requires strict input types, bounded argument sizes and decimal string IDs. It checks retry payload consistency within a plan. It does not run tools, mutate state, validate return values for every tool, infer fact truth, or reconstruct actual graph changes. Numeric and textual comparisons are literal. Words split on whitespace, lines use splitlines, bullets start with -, * or • plus whitespace, and characters count Unicode code points. Common inconsistent bounds are rejected. No general constraint solver is present.

A passing result returns satisfies, a partial result partially_satisfies and failure fails, with reason and numeric score 0–10. Errors in a candidate JSON result count as a failure for a valid structured task. Malformed outer JSON returns 400. Unsupported tasks or invalid reference rubrics return 422. The latter is intentional abstention and counts against network validation. A general request like “Review whether this travel plan meets my needs” is outside scope. This is a narrow deterministic checker.

### Compound objective rubrics (local development candidate)

A caller can supply a JSON rubric as the `task` string when one result must satisfy several independently checkable requirements. Each criterion has a unique `id`, an existing supported single-task `task`, and an integer `weight` (1–100). Up to 12 criteria are evaluated against the same result. For example:

```json
{"rubric":[{"id":"fields","task":"Return a JSON object with exactly these fields: item:string, count:integer","weight":1},{"id":"exact","task":"Return the exact JSON value {\"item\":\"mango\",\"count\":2}","weight":3}]}
```

The result with both exact values is `satisfies` and 10 points. If the field types are correct but the exact value differs, it is `partially_satisfies` and 2.5 points. An unsupported criterion invalidates the whole reference rubric rather than silently removing a difficult criterion. Nested rubrics are not supported. No external model, credentials, tool execution, task retention or hidden validation data is used. This is a private source candidate until deployed; the published v7 manifest remains unchanged and no platform validation is claimed. Run `python -m unittest -v test_rubric`.
 The local HTTP harness lacks production TLS, auth, rate limiting and availability controls.

## Additional checks

| Task string | Example result | Contract |
|---|---|---|
| Return the median of [1,2,7,8]. | 4.5 | Exact arithmetic including even-sized medians. A fraction like 1/3 may be used for repeating values. |
| Convert 2.5 hours to minutes. | 150 minutes | Milliseconds through days. A bare number or a value in the requested unit is accepted. |
| Deduplicate [1,true,1] preserving order. | [1,true] | Stable order and distinct JSON types. Only flat arrays. |
| Return CSV with header id,name and exactly 1 data row. | id,name followed by a newline and 1,Alex | Checks header order, widths and row count with quoted fields supported. |
| Return a JSON array of exactly three integers. | [2,3,4] | A boolean cannot stand in for a number. |
| {"schema":{"type":"object","required":["status"],"properties":{"status":{"enum":["open","closed"]}}}} | {"status":"open"} | All-or-nothing validation. Nested requirements and local definitions are supported within limits. |

The text grammar recognizes counts, quoted requirements and exclusions joined by “and”, semicolons or sentence boundaries. It supports small number words and exact literals. Sentence counting splits on end punctuation and whitespace. Abbreviations and free-form natural language can be ambiguous. For new schema, numeric, date, list and CSV tasks the output either passes or fails. The older field-list and compound text checks can also award partial credit.

The JSON Schema path uses jsonschema 4.26.0 with a bounded keyword allowlist. The only references allowed are simple, acyclic, local definitions. The checker rejects arbitrary remote references, complex regular expressions and unrecognized constraints. Content with over 16 nesting levels, more than 256 elements per JSON collection or extreme numeric precision is outside the supported profile. Oversized or ambiguous structured results can be marked invalid even if another JSON reader accepts them. A schema must stay within the expansion budget of 96 nodes and ten recursive levels. General arithmetic accepts a small grammar of decimal literals, parentheses and the four basic operations. It never runs submitted code.

## Original evaluation and limits

| Local data | TraceJudge exact | Simple baseline exact |
|---|---:|---:|
| Scoped recall | 20/20 | 16/20 |
| Typed calls | 17/17 | 15/17 |
| JSON fields | 8/8 | 5/8 |
| Text and sorting | 12/12 | 8/12 |
| Seeded trust and scope stress cases | 180/180 | 116/180 |

The 57 explicit examples are authored development tests. The stress set uses 60 generated scenarios with three candidate outputs each, seed 748. The strongest eligible hit is fixed by construction. These are correlated synthetic cases, not 180 independent tasks. A separate unit test uses seed 12983. No hidden network pool was queried. There is no claim of independent accuracy, technical score, or improvement over a live provider.

Both methods get identical requests. The comparator uses newest-first active or contradicted lexical matches, typed tool names and order, exact field names, simple literal/count heuristics and numeric sorting. It omits trust ranking and plan argument equality. The comparator is deliberately simple. Inspect each decision and reference rationale in evidence.jsonl. Two HTTP passes with four workers measure local consistency and latency only. The captured results include 474/474 matching responses and 8.334 ms p95 on loopback. No public uptime or serving price was measured.

## Reuse and provenance

The [HydraMind source](https://github.com/himanshu748/hydramind/tree/9ff03a1e5a98d417d7cb7ac9bf552a20e8af1bd6/src/hydramind) is pre-existing MIT work. See HYDRAMIND-LICENSE.txt. The generated hydra_core.py retains selected helpers and MemoryService.recall, with a tiny replacement class constructor. tools.json records the eight MCP Python function signatures minus injected context. No HydraDB binary or driver is redistributed. To regenerate these two files locally from a checkout at the pinned commit run `python3 extract.py /path/to/hydramind/src/hydramind`. The extractor checks both Git blob IDs first.

New for Part 2 are the extractor, snapshot reader, call-plan and output checks, HTTP endpoint, Miner mapping, tests, comparator, demo and evidence. The selected JSON Schema Test Suite files retain their [MIT license](validation/upstream/LICENSE). Rights to the original TraceJudge code are reserved. The installed packages retain their own licenses.

## Telegraph MCP discovery

The question was which judgment interface accepts an agent's task and result, which suppliers cover it, and what it costs to route a test. The [intent call](discovery/telegraph_intent.json) confirmed the two string inputs and three response fields. The [ranking](discovery/telegraph_ranking.json) and [provider search](discovery/telegraph_find_miners.json) recorded 17 Miners and a leading score of 0.8541 at epoch 254. The low listed price of 0.01 test USDC informed the price floor. These free lookups used the official stdio MCP server on the development network. They do not prove delivery of a paid inference or any comparative ranking for TraceJudge.

For a fresh lookup with Node 24 and Python 3.12, install in a separate environment. Running the script overwrites the three discovery snapshots with live data. Rankings and counts can change.

```sh
cd discovery
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install mcp==1.29.0
npm ci --ignore-scripts --no-audit --no-fund
python3 discover.py
```

## Guided demo

1. Open the live link. The production query returns a development memory. The judge rejects it. Replace the result with `["2"]` and choose **Check result** to see the current production memory pass.
2. Choose **Tool sequence**. A missing evidence step earns 6.666667 out of 10. Copy the full array from the task into the result and check again. No tools execute.
3. Choose **JSON types** and change true to 1. The score goes from 5 to 10 because the task specifies an integer. Open **Response JSON** to inspect the wire response.
4. Choose **Abstention** to see HTTP 422. A subjective essay needs a human rubric. Use the transcript for a text-only alternative, including the raw inputs, status codes and verdicts.
