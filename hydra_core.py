"""HydraMind excerpts, MIT, copyright 2026 HydraMind contributors. See HYDRAMIND-LICENSE.txt."""

from __future__ import annotations

import hashlib

import re

from typing import TypedDict

class RecallResult(TypedDict):
    """A memory returned by recall after trust-weighted relevance ranking."""

    id: str
    content: str
    trust_score: float
    status: str
    created_at: str

_ID_PAYLOAD_BITS = 61

_ID_PAYLOAD_MASK = (1 << _ID_PAYLOAD_BITS) - 1

_ENTITY_ID_BASE = 2 << _ID_PAYLOAD_BITS

MAX_CONTENT_LENGTH = 32_768

MAX_QUERY_LENGTH = 4_096

MAX_SCOPE_LENGTH = 256

MAX_REASON_LENGTH = 2_048

MAX_ENTITY_REF_LENGTH = 256

MAX_IDEMPOTENCY_KEY_LENGTH = 256

MAX_ENTITY_REFS = 64

MAX_MEMORY_REFS = 64

MIN_RECALL_RELEVANCE = 0.8

_TOKEN_PATTERN = re.compile(r"[a-z0-9_]+")

_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "should",
    "that",
    "the",
    "this",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "whom",
    "whose",
    "with",
    "why",
}

_TERM_ALIASES = {
    "routed": "route",
    "routes": "route",
    "routing": "route",
}

class RecallEngine:
    def __init__(self, db):
        self._db = db

    def recall(
        self,
        query: str,
        scope: str,
        entity_refs: list[str] | None = None,
        limit: int = 10,
    ) -> list[RecallResult]:
        """Retrieve scoped memories ranked by trust times keyword relevance."""

        clean_query = _require_text(query, "query", maximum=MAX_QUERY_LENGTH)
        clean_scope = _require_text(scope, "scope", maximum=MAX_SCOPE_LENGTH)
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        entities = _normalize_entity_refs(entity_refs or [])
        parameters: dict[str, object] = {
            "scope": clean_scope,
            "forgotten": "forgotten",
            "superseded": "superseded",
        }
        if not _keywords(clean_query):
            return []

        if entities:
            entity_predicate = _entity_id_predicate(clean_scope, entities, parameters)
            cypher = f"""
MATCH (memory:Memory)-[:ABOUT]->(entity:Entity)
WHERE memory.scope = $scope
  AND memory.status <> $forgotten
  AND memory.status <> $superseded
  AND ({entity_predicate})
RETURN DISTINCT memory.id AS id,
    memory.content AS content,
    memory.trust_score AS trust_score,
    memory.status AS status,
    memory.created_at AS created_at
ORDER BY created_at DESC
"""
        else:
            cypher = """
MATCH (memory:Memory)
WHERE memory.scope = $scope
  AND memory.status <> $forgotten
  AND memory.status <> $superseded
RETURN memory.id AS id,
    memory.content AS content,
    memory.trust_score AS trust_score,
    memory.status AS status,
    memory.created_at AS created_at
ORDER BY created_at DESC
"""

        ranked: list[tuple[float, float, str, RecallResult]] = []
        for record in self._db.query(cypher, parameters):
            relevance = keyword_overlap_score(clean_query, str(record["content"]))
            if relevance < MIN_RECALL_RELEVANCE:
                continue
            trust = float(record["trust_score"])
            memory: RecallResult = {
                "id": str(record["id"]),
                "content": str(record["content"]),
                "trust_score": trust,
                "status": str(record["status"]),
                "created_at": str(record["created_at"]),
            }
            ranked.append((trust * relevance, trust, memory["created_at"], memory))
        ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        return [item[3] for item in ranked[:limit]]

def keyword_overlap_score(query: str, content: str) -> float:
    """Score content by the fraction of meaningful query keywords it contains."""

    query_terms = _keywords(query)
    if not query_terms:
        return 0.0
    content_terms = _keywords(content)
    return len(query_terms & content_terms) / len(query_terms)

def _keywords(value: str) -> set[str]:
    return {
        _stem(token)
        for token in _TOKEN_PATTERN.findall(value.casefold())
        if token not in _STOPWORDS
    }

def _stem(token: str) -> str:
    aliased = _TERM_ALIASES.get(token)
    if aliased is not None:
        return aliased
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s"):
        return token[:-1]
    return token

def _normalize_entity_refs(entity_refs: list[str]) -> list[str]:
    if len(entity_refs) > MAX_ENTITY_REFS:
        raise ValueError(f"entity_refs must contain at most {MAX_ENTITY_REFS} items")
    normalized: list[str] = []
    seen: set[str] = set()
    for reference in entity_refs:
        entity = " ".join(
            _require_text(
                reference,
                "entity reference",
                maximum=MAX_ENTITY_REF_LENGTH,
            ).split()
        ).casefold()
        if entity not in seen:
            seen.add(entity)
            normalized.append(entity)
    return normalized

def _normalize_memory_refs(memory_refs: list[str]) -> list[int]:
    if len(memory_refs) > MAX_MEMORY_REFS:
        raise ValueError(f"derived_from must contain at most {MAX_MEMORY_REFS} items")
    normalized: list[int] = []
    seen: set[int] = set()
    for reference in memory_refs:
        memory_id = _parse_memory_id(reference)
        if memory_id not in seen:
            seen.add(memory_id)
            normalized.append(memory_id)
    return normalized

def _entity_id_predicate(
    scope: str,
    entities: list[str],
    parameters: dict[str, object],
) -> str:
    predicates: list[str] = []
    for index, entity in enumerate(entities):
        parameter = f"entity_id_{index}"
        parameters[parameter] = _entity_id(scope, entity)
        predicates.append(f"entity.id = ${parameter}")
    return " OR ".join(predicates)

def _entity_id(scope: str, entity: str) -> int:
    return _stable_id(_ENTITY_ID_BASE, f"entity:{scope}:{entity}")

def _stable_id(base: int, value: str) -> int:
    digest = hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest()
    payload = int.from_bytes(digest, "big") & _ID_PAYLOAD_MASK
    return base | (payload or 1)

def _parse_memory_id(memory_id: str) -> int:
    try:
        parsed = int(memory_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("memory_id must be a non-negative integer string") from exc
    if parsed < 0 or parsed >= 1 << 63:
        raise ValueError("memory_id must be a non-negative 63-bit integer string")
    return parsed

def _require_text(value: str, name: str, *, maximum: int | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")
    cleaned = value.strip()
    if maximum is not None and len(cleaned) > maximum:
        raise ValueError(f"{name} must be at most {maximum} characters")
    return cleaned
