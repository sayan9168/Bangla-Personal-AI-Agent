"""Per-user long-term memory: rows in SQLite, searched through FAISS."""
import threading
from typing import Any, Dict, List, Optional, Sequence

import faiss
import numpy as np

from agent import db
from agent.embeddings import get_embedder

_lock = threading.RLock()
_indexes: Dict[tuple, faiss.Index] = {}  # (user_id, embedder name) -> index


def add_many(
    user_id: str, texts: Sequence[str], kind: str = "fact", session_id: Optional[int] = None
) -> List[int]:
    if not texts:
        return []
    embedder = get_embedder()
    vectors = embedder.embed(list(texts))
    with _lock, db.transaction():
        ids = [
            db.execute(
                "INSERT INTO memories (user_id, session_id, kind, content, embedder, vector, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                user_id, session_id, kind, text, embedder.name, vector.tobytes(), db.now(),
            ).lastrowid
            for text, vector in zip(texts, vectors)
        ]
        _invalidate(user_id)
    return ids


def add(user_id: str, text: str) -> int:
    """Store a fact; an identical fact is not stored twice."""
    existing = db.query_one(
        "SELECT id FROM memories WHERE user_id = ? AND kind = 'fact' AND content = ?", user_id, text
    )
    return existing["id"] if existing else add_many(user_id, [text])[0]


def search(user_id: str, query: str, limit: int = 5) -> List[Dict[str, Any]]:
    if not db.query_one("SELECT 1 FROM memories WHERE user_id = ?", user_id):
        return []
    embedder = get_embedder()
    vector = embedder.embed([query])
    index = _index(user_id, embedder)
    scores, ids = index.search(vector, min(limit, index.ntotal))

    results = []
    for score, memory_id in zip(scores[0], ids[0]):
        if memory_id < 0 or score < embedder.min_score:
            continue
        row = db.query_one(
            "SELECT id, kind, content, session_id, created_at FROM memories WHERE id = ?",
            int(memory_id),
        )
        if row:
            results.append({**dict(row), "score": round(float(score), 3)})
    return results


def list_facts(user_id: str) -> List[Dict[str, Any]]:
    return [
        dict(row)
        for row in db.query(
            "SELECT id, content, created_at FROM memories"
            " WHERE user_id = ? AND kind = 'fact' ORDER BY id DESC",
            user_id,
        )
    ]


def delete(user_id: str, memory_id: int) -> bool:
    return _delete("user_id = ? AND id = ?", user_id, memory_id) > 0


def delete_all(user_id: str) -> int:
    """Forget facts and archived conversation."""
    return _delete("user_id = ?", user_id)


def delete_session(user_id: str, session_id: int) -> int:
    return _delete("user_id = ? AND session_id = ?", user_id, session_id)


def _delete(where: str, user_id: str, *params: Any) -> int:
    with _lock:
        count = db.execute(f"DELETE FROM memories WHERE {where}", user_id, *params).rowcount
        _invalidate(user_id)
    return count


def forget_index(*user_ids: str) -> None:
    """Call after rows changed hands outside this module."""
    with _lock:
        for user_id in user_ids:
            _invalidate(user_id)


def _invalidate(user_id: str) -> None:
    for key in [k for k in _indexes if k[0] == user_id]:
        del _indexes[key]


def _index(user_id: str, embedder) -> faiss.Index:
    with _lock:
        key = (user_id, embedder.name)
        if key in _indexes:
            return _indexes[key]
        _reembed(user_id, embedder)
        rows = db.query("SELECT id, vector FROM memories WHERE user_id = ?", user_id)
        vectors = np.stack([np.frombuffer(r["vector"], dtype="float32") for r in rows])
        index = faiss.IndexIDMap(faiss.IndexFlatIP(vectors.shape[1]))
        index.add_with_ids(vectors, np.array([r["id"] for r in rows], dtype="int64"))
        _indexes[key] = index
        return index


def _reembed(user_id: str, embedder) -> None:
    """Bring memories written with another embedding model up to date."""
    rows = db.query(
        "SELECT id, content FROM memories WHERE user_id = ? AND embedder != ?",
        user_id, embedder.name,
    )
    for start in range(0, len(rows), 100):
        batch = rows[start : start + 100]
        vectors = embedder.embed([r["content"] for r in batch])
        with db.transaction():
            for row, vector in zip(batch, vectors):
                db.execute(
                    "UPDATE memories SET embedder = ?, vector = ? WHERE id = ?",
                    embedder.name, vector.tobytes(), row["id"],
                )
