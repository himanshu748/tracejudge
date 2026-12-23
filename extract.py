"""Optional rebuild from a local checkout of HydraMind 9ff03a1. Never imports it."""
import ast
import hashlib
import json
from pathlib import Path
import sys
from textwrap import indent

ROOT = Path(__file__).resolve().parent
BLOBS = {"tools.py": "a38d41a161d6ce89dea8f2138def7dd25c99f6f7",
         "server.py": "938a8a44ca3e99d77b30e5c25898a95a1bc56c4c"}


def read(folder, name):
    raw = (folder / name).read_bytes()
    digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if digest != BLOBS[name]:
        raise SystemExit("Source differs from pinned blob: " + name)
    return raw.decode()


def build(folder):
    tools = read(folder, "tools.py")
    server = read(folder, "server.py")
    selected = set("""RecallResult _ID_PAYLOAD_BITS _ID_PAYLOAD_MASK _ENTITY_ID_BASE
        MAX_CONTENT_LENGTH MAX_QUERY_LENGTH MAX_SCOPE_LENGTH MAX_REASON_LENGTH
        MAX_ENTITY_REF_LENGTH MAX_IDEMPOTENCY_KEY_LENGTH MAX_ENTITY_REFS MAX_MEMORY_REFS
        MIN_RECALL_RELEVANCE _TOKEN_PATTERN _STOPWORDS _TERM_ALIASES keyword_overlap_score
        _keywords _stem _require_text _normalize_entity_refs _normalize_memory_refs
        _entity_id_predicate _entity_id _stable_id _parse_memory_id""".split())
    code = ['"""HydraMind excerpts, MIT, copyright 2026 HydraMind contributors. See HYDRAMIND-LICENSE.txt."""',
            'from __future__ import annotations', 'import hashlib', 'import re', 'from typing import TypedDict']
    for node in ast.parse(tools).body:
        name = node.targets[0].id if isinstance(node, ast.Assign) else getattr(node, 'name', '')
        if name in selected:
            code.append(ast.get_source_segment(tools, node))
            selected.remove(name)
        if name == 'MemoryService':
            method = next(m for m in node.body if getattr(m, 'name', '') == 'recall')
            code.append('class RecallEngine:\n    def __init__(self, db):\n        self._db = db\n\n' +
                        indent(ast.get_source_segment(tools, method, padded=True).rstrip(), ''))
    if selected:
        raise ValueError(selected)
    specs = {}
    for f in ast.parse(server).body:
        if isinstance(f, ast.FunctionDef) and any(ast.unparse(d) == 'mcp.tool()' for d in f.decorator_list):
            fields = {}
            defaults = [None] * (len(f.args.args) - len(f.args.defaults)) + f.args.defaults
            for arg, default in zip(f.args.args, defaults):
                if arg.arg != 'ctx':
                    fields[arg.arg] = {'type': ast.unparse(arg.annotation)}
                    if default is not None:
                        fields[arg.arg]['default'] = ast.literal_eval(default)
            specs[f.name] = {'arguments': fields, 'returns': ast.unparse(f.returns)}
    if len(specs) != 8:
        raise ValueError("Unexpected MCP contract")
    (ROOT / 'hydra_core.py').write_text('\n\n'.join(code)+'\n')
    (ROOT / 'tools.json').write_text(json.dumps(specs,indent=2)+'\n')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
