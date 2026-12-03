import re
import time
from typing import Dict, List, Set, Tuple

from ..core.config import settings
from ..core.database import db

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "our", "that", "the",
    "their", "them", "they", "to", "us", "was", "we", "what", "when", "where", "which",
    "who", "why", "with", "you", "your"
}

REFERRAL_DOCS = [
    {
        "kind": "policy",
        "title": "Referral Program Core Rule",
        "text": (
            "Only the referrer earns referral credits. The referred customer does not earn referral "
            "credits on their own purchases."
        ),
    },
    {
        "kind": "policy",
        "title": "Referral Reward Amount",
        "text": (
            "Referral reward is 5% of eligible order value from a referred customer, credited to the "
            "referrer after successful payment and delivery."
        ),
    },
    {
        "kind": "policy",
        "title": "Credit Usage and Encashment",
        "text": (
            "Credits can be used for purchasing products. Encashment can be requested once the wallet "
            "reaches at least 1000 credits."
        ),
    },
]

_cache: Dict[str, object] = {
    "ts": 0.0,
    "docs": [],
}


def _tokenize(text: str) -> Set[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {tok for tok in tokens if tok not in STOPWORDS and len(tok) > 1}


def _doc_line(doc: Dict[str, str]) -> str:
    if doc["kind"] == "product":
        return (
            f"[Product] {doc['name']} | slug={doc['slug']} | price=₹{doc['price']:.2f} | "
            f"{doc['description']}"
        )
    return f"[Policy] {doc['title']} | {doc['text']}"


async def _load_docs(force: bool = False) -> List[Dict[str, object]]:
    now = time.time()
    ttl = max(30, settings.RAG_CACHE_TTL_SECONDS)
    if not force and _cache["docs"] and (now - float(_cache["ts"])) < ttl:
        return _cache["docs"]  # type: ignore[return-value]

    product_projection = {
        "_id": 0,
        "name": 1,
        "slug": 1,
        "price": 1,
        "description": 1,
        "tags": 1,
        "colors": 1,
    }
    limit = max(50, settings.RAG_PRODUCT_LIMIT)
    products = await db.products.find({}, product_projection).to_list(limit)

    docs: List[Dict[str, object]] = []
    for p in products:
        text_parts = [
            str(p.get("name", "")),
            str(p.get("description", "")),
            " ".join([str(x) for x in p.get("tags", []) if x]),
            " ".join([str(x) for x in p.get("colors", []) if x]),
            str(p.get("slug", "")),
            str(p.get("price", "")),
        ]
        text = " ".join(part for part in text_parts if part).strip()
        docs.append(
            {
                "kind": "product",
                "name": p.get("name", "Unknown Product"),
                "slug": p.get("slug", ""),
                "price": float(p.get("price", 0) or 0),
                "description": str(p.get("description", ""))[:260],
                "text": text,
                "tokens": _tokenize(text),
            }
        )

    for policy in REFERRAL_DOCS:
        docs.append(
            {
                **policy,
                "tokens": _tokenize(policy["title"] + " " + policy["text"]),
            }
        )

    _cache["docs"] = docs
    _cache["ts"] = now
    return docs


def _score_doc(query_tokens: Set[str], doc_tokens: Set[str], doc_kind: str) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    overlap = query_tokens.intersection(doc_tokens)
    if not overlap:
        return 0.0
    # Bias policy docs slightly to improve referral answers.
    kind_bonus = 0.12 if doc_kind == "policy" else 0.0
    precision = len(overlap) / len(query_tokens)
    recall = len(overlap) / len(doc_tokens)
    return precision * 0.75 + recall * 0.25 + kind_bonus


async def build_retrieved_context(query: str, top_k: int | None = None) -> Tuple[str, Dict[str, object]]:
    docs = await _load_docs()
    query_tokens = _tokenize(query)
    limit = max(3, top_k or settings.RAG_TOP_K)

    scored: List[Tuple[float, Dict[str, object]]] = []
    for doc in docs:
        doc_tokens = doc.get("tokens", set())
        if not isinstance(doc_tokens, set):
            continue
        score = _score_doc(query_tokens, doc_tokens, str(doc.get("kind", "")))
        if score > 0:
            scored.append((score, doc))

    # Fallback for broad questions when nothing matched.
    if not scored:
        policy_docs = [d for d in docs if d.get("kind") == "policy"][:2]
        product_docs = [d for d in docs if d.get("kind") == "product"][:3]
        selected = policy_docs + product_docs
    else:
        scored.sort(key=lambda item: item[0], reverse=True)
        selected = [doc for _, doc in scored[:limit]]

    context_lines = [_doc_line(doc) for doc in selected]
    metadata = {
        "query_tokens": len(query_tokens),
        "matched_docs": len(selected),
        "total_docs": len(docs),
    }
    return "\n".join(context_lines), metadata


async def known_product_slugs() -> Set[str]:
    """Slugs of real products, used to drop [[links]] the model made up."""
    docs = await _load_docs()
    return {str(d["slug"]) for d in docs if d.get("kind") == "product" and d.get("slug")}
