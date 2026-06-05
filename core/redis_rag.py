import json
import os
import re
from typing import Any, Dict, List

import numpy as np

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None


class RedisRAG:
    def __init__(self):
        self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        self.index_name = os.getenv("REDIS_RAG_INDEX", "idx:rag_docs")
        self.key_prefix = os.getenv("REDIS_RAG_PREFIX", "ragdoc:")
        self.embed_model = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
        self.embed_dim = int(os.getenv("OPENAI_EMBED_DIM", "1536"))
        self._client = None
        self._supports_redisearch = None

    def is_available(self) -> bool:
        return (
            redis is not None
            and OpenAI is not None
            and bool(os.getenv("OPENAI_API_KEY", "").strip())
        )

    def _get_client(self):
        if not self.is_available():
            raise RuntimeError("missing dependency: redis/openai")
        if self._client is None:
            self._client = redis.from_url(
                self.redis_url,
                decode_responses=False,
                socket_connect_timeout=1,
                socket_timeout=2,
            )
            self._client.ping()
        return self._client

    def _detect_redisearch(self) -> bool:
        if self._supports_redisearch is not None:
            return self._supports_redisearch
        client = self._get_client()
        try:
            client.execute_command("FT._LIST")
            self._supports_redisearch = True
        except Exception:
            self._supports_redisearch = False
        return self._supports_redisearch

    def _embed(self, text: str) -> bytes:
        api_key = os.getenv("OPENAI_API_KEY", "")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        client = OpenAI(
            api_key=api_key,
            base_url=os.getenv("OPENAI_BASE_URL") or None,
        )
        out = client.embeddings.create(model=self.embed_model, input=text)
        vec = np.array(out.data[0].embedding, dtype=np.float32)
        if vec.shape[0] != self.embed_dim:
            raise RuntimeError(f"embedding dim mismatch: got {vec.shape[0]}, expect {self.embed_dim}")
        return vec.tobytes()

    def _tokenize(self, text: str) -> List[str]:
        lowered = text.lower()
        ascii_tokens = [token for token in re.split(r"[\W_]+", lowered) if token]
        cjk_groups = re.findall(r"[\u4e00-\u9fff]+", text)
        cjk_tokens: List[str] = []
        for group in cjk_groups:
            if len(group) <= 4:
                cjk_tokens.append(group)
            for size in (2, 3, 4):
                if len(group) < size:
                    continue
                for idx in range(0, len(group) - size + 1):
                    cjk_tokens.append(group[idx : idx + size])
        return ascii_tokens + cjk_tokens

    def _keyword_score(self, query: str, text: str, metadata: Dict[str, Any] | None = None) -> float:
        query_tokens = set(self._tokenize(query))
        doc_tokens = set(self._tokenize(text))
        if metadata:
            for value in metadata.values():
                doc_tokens.update(self._tokenize(str(value)))
        if not query_tokens or not doc_tokens:
            return 0.0
        overlap = len(query_tokens & doc_tokens)
        return overlap / max(len(query_tokens), 1)

    def ensure_index(self) -> Dict[str, Any]:
        r = self._get_client()
        if not self._detect_redisearch():
            return {"index": self.index_name, "created": False, "mode": "plain_redis"}
        existed = False
        try:
            idx_list = r.execute_command("FT._LIST")
            names = [n.decode("utf-8", errors="ignore") if isinstance(n, bytes) else str(n) for n in idx_list]
            existed = self.index_name in names
        except Exception:
            existed = False

        if not existed:
            r.execute_command(
                "FT.CREATE",
                self.index_name,
                "ON",
                "HASH",
                "PREFIX",
                "1",
                self.key_prefix,
                "SCHEMA",
                "doc_id",
                "TEXT",
                "text",
                "TEXT",
                "metadata",
                "TEXT",
                "embedding",
                "VECTOR",
                "HNSW",
                "6",
                "TYPE",
                "FLOAT32",
                "DIM",
                str(self.embed_dim),
                "DISTANCE_METRIC",
                "COSINE",
            )
        return {"index": self.index_name, "created": not existed, "mode": "redisearch"}

    def upsert_documents(self, docs: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not docs:
            return {"inserted": 0}
        index_info = self.ensure_index()
        r = self._get_client()
        inserted = 0
        for d in docs:
            doc_id = str(d.get("id") or d.get("doc_id") or "")
            text = str(d.get("text") or "").strip()
            if not doc_id or not text:
                continue
            metadata_obj = d.get("metadata") or {}
            if not isinstance(metadata_obj, dict):
                metadata_obj = {"value": str(metadata_obj)}
            key = f"{self.key_prefix}{doc_id}"
            field_values: List[tuple[bytes, bytes]] = [
                (b"doc_id", doc_id.encode("utf-8")),
                (b"text", text.encode("utf-8")),
                (b"metadata", json.dumps(metadata_obj, ensure_ascii=False).encode("utf-8")),
            ]
            try:
                field_values.append((b"embedding", self._embed(text)))
            except Exception:
                pass
            for field_name, field_value in field_values:
                r.execute_command("HSET", key, field_name, field_value)
            inserted += 1
        return {"inserted": inserted, "mode": index_info.get("mode", "unknown")}

    def _search_plain_redis(self, query: str, top_k: int = 5) -> Dict[str, Any]:
        r = self._get_client()
        query_vec = None
        try:
            query_vec = np.frombuffer(self._embed(query), dtype=np.float32)
        except Exception:
            query_vec = None
        keys = []
        cursor = 0
        pattern = f"{self.key_prefix}*"
        while True:
            cursor, batch = r.scan(cursor=cursor, match=pattern, count=200)
            keys.extend(batch)
            if cursor == 0:
                break

        scored_rows: List[Dict[str, Any]] = []
        for key in keys:
            fields = r.hgetall(key)
            if not fields:
                continue
            emb_bytes = fields.get(b"embedding")
            item: Dict[str, Any] = {
                "key": key.decode("utf-8", errors="ignore") if isinstance(key, bytes) else str(key),
            }
            metadata_obj: Dict[str, Any] | None = None
            for fk, fv in fields.items():
                field_name = fk.decode("utf-8", errors="ignore") if isinstance(fk, bytes) else str(fk)
                if field_name == "embedding":
                    continue
                field_val = fv.decode("utf-8", errors="ignore") if isinstance(fv, bytes) else str(fv)
                if field_name == "metadata":
                    try:
                        field_val = json.loads(field_val)
                        metadata_obj = field_val if isinstance(field_val, dict) else None
                    except Exception:
                        pass
                item[field_name] = field_val
            similarity = 0.0
            if query_vec is not None and emb_bytes:
                try:
                    doc_vec = np.frombuffer(emb_bytes, dtype=np.float32)
                    if doc_vec.shape[0] == self.embed_dim:
                        denom = float(np.linalg.norm(query_vec) * np.linalg.norm(doc_vec))
                        similarity = float(np.dot(query_vec, doc_vec) / denom) if denom else 0.0
                except Exception:
                    similarity = 0.0
            if similarity <= 0.0:
                similarity = self._keyword_score(query, str(item.get("text") or ""), metadata_obj)
            item["score"] = f"{1.0 - similarity:.6f}"
            if similarity <= 0.0:
                continue
            item["_similarity"] = similarity
            scored_rows.append(item)

        scored_rows.sort(key=lambda row: row.get("_similarity", 0.0), reverse=True)
        trimmed = scored_rows[: int(top_k)]
        for row in trimmed:
            row.pop("_similarity", None)
        return {"total": len(trimmed), "items": trimmed, "mode": "plain_redis"}

    def search(self, query: str, top_k: int = 5) -> Dict[str, Any]:
        index_info = self.ensure_index()
        if index_info.get("mode") == "plain_redis":
            return self._search_plain_redis(query, top_k=top_k)
        r = self._get_client()
        vec = self._embed(query)
        raw = r.execute_command(
            "FT.SEARCH",
            self.index_name,
            f"*=>[KNN {int(top_k)} @embedding $vec AS score]",
            "PARAMS",
            "2",
            "vec",
            vec,
            "RETURN",
            "4",
            "doc_id",
            "text",
            "metadata",
            "score",
            "SORTBY",
            "score",
            "DIALECT",
            "2",
        )
        total = int(raw[0]) if raw else 0
        rows: List[Dict[str, Any]] = []
        i = 1
        while i < len(raw):
            key = raw[i]
            fields = raw[i + 1]
            i += 2
            item = {
                "key": key.decode("utf-8", errors="ignore") if isinstance(key, bytes) else str(key),
            }
            if isinstance(fields, list):
                for j in range(0, len(fields), 2):
                    fk = fields[j]
                    fv = fields[j + 1] if j + 1 < len(fields) else b""
                    field_name = fk.decode("utf-8", errors="ignore") if isinstance(fk, bytes) else str(fk)
                    if isinstance(fv, bytes):
                        field_val = fv.decode("utf-8", errors="ignore")
                    else:
                        field_val = str(fv)
                    if field_name == "metadata":
                        try:
                            field_val = json.loads(field_val)
                        except Exception:
                            pass
                    item[field_name] = field_val
            rows.append(item)
        return {"total": total, "items": rows, "mode": "redisearch"}


redis_rag = RedisRAG()
