"""Persistent SQLite vector index with cosine nearest-neighbour search.

When an embeddings endpoint is configured, vectors come from that model. Offline
mode uses transparent hashed character n-grams as a lexical vector baseline;
this is useful for exercising the vector pipeline but is not a semantic model.
"""
import hashlib
import json
import math
import os
import re
import struct
from collections import Counter

import httpx

def local_dimensions() -> int:
    try:
        dimensions = int(os.getenv('VECTOR_DIMENSIONS', '384'))
    except ValueError as exc:
        raise ValueError('VECTOR_DIMENSIONS须为1到8192的整数。') from exc
    if not 1 <= dimensions <= 8192:
        raise ValueError('VECTOR_DIMENSIONS须为1到8192的整数。')
    return dimensions


def embedding_config() -> tuple[str, str, str]:
    base = os.getenv('EMBEDDING_BASE_URL', '').strip().rstrip('/')
    model = os.getenv('EMBEDDING_MODEL', '').strip()
    explicit_key = os.getenv('EMBEDDING_API_KEY', '').strip()
    # A generation key alone must never enable the embeddings service.
    if not any((base, model, explicit_key)):
        return '', '', ''
    key = explicit_key or os.getenv('MODEL_API_KEY', '').strip()
    if not base.startswith('https://') or not key or not model:
        raise ValueError('向量嵌入服务配置不完整：需HTTPS地址、模型名和密钥。')
    return base, key, model


def index_fingerprint(document: dict) -> str:
    base, _, model = embedding_config()
    config = [base, model, local_dimensions() if not base else None,
              'chunk-420-overlap-60-v3', document['content']]
    return hashlib.sha256(json.dumps(config, ensure_ascii=False).encode()).hexdigest()


def local_vector(text: str, dimensions: int | None = None) -> list[float]:
    dimensions = dimensions if dimensions is not None else local_dimensions()
    normalized = re.sub(r'\s+', '', text.lower())
    features = Counter()
    for n in (1, 2, 3):
        for i in range(max(0, len(normalized) - n + 1)):
            gram = normalized[i:i+n]
            digest = hashlib.blake2b(gram.encode(), digest_size=8).digest()
            token = int.from_bytes(digest, 'little')
            index = token % dimensions
            sign = 1.0 if token & (1 << 63) else -1.0
            features[index] += sign
    vec = [0.0] * dimensions
    for index, value in features.items():
        vec[index] = value
    norm = math.sqrt(sum(v*v for v in vec)) or 1.0
    return [v/norm for v in vec]


def embed(texts: list[str]) -> tuple[list[list[float]], str]:
    base, key, model = embedding_config()
    if not base:
        return [local_vector(t) for t in texts], 'local-char-ngram-v1'
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        response = client.post(base + '/embeddings', headers={'Authorization': f'Bearer {key}'},
                               json={'model': model, 'input': texts})
        response.raise_for_status()
    try:
        data = sorted(response.json()['data'], key=lambda item: item['index'])
        if [item['index'] for item in data] != list(range(len(texts))):
            raise ValueError('嵌入服务返回的向量索引不完整或重复。')
        vectors = [item['embedding'] for item in data]
        if not vectors or not vectors[0] or any(len(v) != len(vectors[0]) for v in vectors):
            raise ValueError('嵌入服务返回的向量数量或维度不一致。')
        for vector in vectors:
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                   not math.isfinite(v) or abs(v) > 3.402823466e38 for v in vector):
                raise ValueError('嵌入服务返回了无效的向量数值。')
            if not any(vector):
                raise ValueError('嵌入服务返回了零向量。')
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError('嵌入服务响应格式无效。') from exc
    return vectors, model


def pack(vector: list[float]) -> bytes:
    return struct.pack(f'<{len(vector)}f', *vector)


def unpack(blob: bytes, dimensions: int) -> list[float]:
    return list(struct.unpack(f'<{dimensions}f', blob))


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    denominator = math.sqrt(sum(x*x for x in a) * sum(y*y for y in b))
    return sum(x*y for x, y in zip(a, b)) / denominator if denominator else 0.0


def chunk_text(text: str, max_chars: int = 420, overlap: int = 60) -> list[str]:
    if not 0 <= overlap < max_chars:
        raise ValueError('分块重叠长度须小于分块长度。')
    chunks, start = [], 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = text.rfind('\n', start + max_chars // 2, end)
            if boundary >= 0:
                end = boundary + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        next_start = max(start + 1, end - overlap)
        # Prefer a sentence/paragraph boundary so an overlap does not begin mid-word.
        boundary = re.search(r'[。！？；\n]', text[next_start:end])
        if boundary:
            next_start += boundary.end()
        start = next_start
    return chunks


def index_document(store, document: dict, *, approve: bool = False) -> int:
    fingerprint = index_fingerprint(document)
    chunks = chunk_text(document['content'])
    vectors, model = embed(chunks)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM knowledge_vectors WHERE document_id=?', (document['id'],))
        db.executemany('INSERT INTO knowledge_vectors(chunk_id,document_id,chunk_index,text,vector,dimensions,embedding_model) VALUES(?,?,?,?,?,?,?)', [
            (f"{document['id']}:{i}", document['id'], i, chunk, pack(vector), len(vector), model)
            for i, (chunk, vector) in enumerate(zip(chunks, vectors))])
        db.execute('INSERT OR REPLACE INTO knowledge_indexes(document_id,fingerprint) VALUES(?,?)',
                   (document['id'], fingerprint))
        if approve:
            row = db.execute('SELECT payload FROM objects WHERE id=?', (document['id'],)).fetchone()
            payload = json.loads(row['payload'])
            payload['status'] = 'approved'
            db.execute('UPDATE objects SET payload=? WHERE id=?',
                       (json.dumps(payload, ensure_ascii=False), document['id']))
    return len(chunks)


def ensure_indexes(store, documents: list[dict]) -> None:
    with store.connect() as db:
        states = {row['document_id']: row['fingerprint']
                  for row in db.execute('SELECT * FROM knowledge_indexes')}
        indexed = {row['document_id'] for row in db.execute('SELECT DISTINCT document_id FROM knowledge_vectors')}
    for document in documents:
        if document['status'] == 'approved' and (
            document['id'] not in indexed or states.get(document['id']) != index_fingerprint(document)
        ):
            index_document(store, document)


def delete_document_vectors(store, document_id: str) -> None:
    with store.connect() as db:
        db.execute('DELETE FROM knowledge_vectors WHERE document_id=?', (document_id,))
        db.execute('DELETE FROM knowledge_indexes WHERE document_id=?', (document_id,))


def search(store, query: str, documents: list[dict], limit: int = 4) -> list[dict]:
    allowed = {d['id']: d for d in documents if d.get('status') == 'approved'}
    if not allowed:
        return []
    ensure_indexes(store, list(allowed.values()))
    query_vectors, query_model = embed([query])
    query_vector = query_vectors[0]
    placeholders = ','.join('?' for _ in allowed)
    with store.connect() as db:
        rows = db.execute(f'''SELECT * FROM knowledge_vectors WHERE document_id IN ({placeholders})''', tuple(allowed)).fetchall()
    scored = []
    for row in rows:
        if row['embedding_model'] != query_model or row['dimensions'] != len(query_vector):
            continue
        similarity = cosine(query_vector, unpack(row['vector'], row['dimensions']))
        scored.append((similarity, row, allowed[row['document_id']]))
    scored.sort(key=lambda item: item[0], reverse=True)
    seen, results = set(), []
    for similarity, row, document in scored:
        if document['id'] in seen:
            continue
        seen.add(document['id'])
        results.append({**document, 'matched_chunk': row['text'], 'similarity': round(similarity, 4),
                        'embedding_model': query_model})
        if len(results) >= limit:
            break
    return results
