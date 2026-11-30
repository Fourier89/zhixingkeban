"""Regression coverage for embeddings configuration and knowledge indexing."""
import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import agent, vector_store
from backend.app.main import create_app
from backend.app.store import Store


@pytest.fixture(autouse=True)
def isolated_embedding_environment(monkeypatch):
    for name in ('EMBEDDING_BASE_URL', 'EMBEDDING_API_KEY', 'EMBEDDING_MODEL',
                 'MODEL_API_KEY', 'VECTOR_DIMENSIONS'):
        monkeypatch.delenv(name, raising=False)


def document(store, content='西沙群岛风景优美，物产丰富。海鸟在树林中栖息。', status='approved'):
    return store.create('knowledge', 'teacher', {
        'title': '富饶的西沙群岛', 'content': content, 'status': status,
        'edition': '测试版本', 'volume': '三上', 'unit': '第六单元',
        'source': '测试资料', 'authorization': '测试用', 'version': 1})


def service(monkeypatch, handler, model='embedding-test'):
    monkeypatch.setenv('EMBEDDING_BASE_URL', 'https://embeddings.example/v1')
    monkeypatch.setenv('EMBEDDING_MODEL', model)
    monkeypatch.setenv('MODEL_API_KEY', 'test-generation-key')
    original_client = httpx.Client
    monkeypatch.setattr(vector_store.httpx, 'Client', lambda **kw: original_client(
        transport=httpx.MockTransport(handler), **kw))


def test_generation_key_alone_keeps_offline_retrieval(monkeypatch, tmp_path):
    monkeypatch.setenv('MODEL_API_KEY', 'generation-only')
    store = Store(tmp_path/'db.sqlite3')
    doc = document(store)
    result = vector_store.search(store, '海鸟树林', [doc])
    assert result[0]['id'] == doc['id']
    assert result[0]['embedding_model'] == 'local-char-ngram-v1'
    assert result[0]['matched_chunk'] in doc['content']


def test_partial_embedding_config_fails_instead_of_silent_fallback(monkeypatch):
    monkeypatch.setenv('EMBEDDING_MODEL', 'configured-but-missing-endpoint')
    with pytest.raises(ValueError, match='配置不完整'):
        vector_store.embed(['关键句'])


def test_remote_embeddings_sorted_and_key_fallback(monkeypatch):
    def handler(request):
        assert request.url.path == '/v1/embeddings'
        assert request.headers['Authorization'] == 'Bearer test-generation-key'
        assert json.loads(request.content)['input'] == ['海鸟', '珊瑚']
        return httpx.Response(200, json={'data': [
            {'index': 1, 'embedding': [0, 1]}, {'index': 0, 'embedding': [1, 0]}]})
    service(monkeypatch, handler)
    vectors, model = vector_store.embed(['海鸟', '珊瑚'])
    assert vectors == [[1, 0], [0, 1]]
    assert model == 'embedding-test'


@pytest.mark.parametrize('data', [
    [{'index': 0, 'embedding': [1, 0]}, {'index': 0, 'embedding': [0, 1]}],
    [{'index': 0, 'embedding': []}, {'index': 1, 'embedding': []}],
    [{'index': 0, 'embedding': [0, 0]}, {'index': 1, 'embedding': [1, 0]}],
    [{'index': 0, 'embedding': [True, 0]}, {'index': 1, 'embedding': [1, 0]}],
    [{'index': 0, 'embedding': [1e100, 0]}, {'index': 1, 'embedding': [1, 0]}],
    [{'index': 0, 'embedding': [1, 0]}],
])
def test_invalid_remote_vectors_rejected(monkeypatch, data):
    service(monkeypatch, lambda request: httpx.Response(200, json={'data': data}))
    with pytest.raises(ValueError):
        vector_store.embed(['海鸟', '珊瑚'])


def test_reindex_on_content_dimensions_and_service_change(tmp_path, monkeypatch):
    store = Store(tmp_path/'db.sqlite3')
    doc = document(store)
    vector_store.index_document(store, doc)
    monkeypatch.setenv('VECTOR_DIMENSIONS', '64')
    vector_store.search(store, '海鸟', [doc])
    with store.connect() as db:
        assert db.execute('SELECT dimensions FROM knowledge_vectors').fetchone()[0] == 64
    doc = store.update(doc['id'], {k: v for k, v in doc.items()
                                  if k not in ('id', 'kind', 'owner', 'created')} | {
                                      'content': '珊瑚形状多样，海水色彩丰富。'})
    vector_store.search(store, '珊瑚', [doc])
    with store.connect() as db:
        assert db.execute('SELECT text FROM knowledge_vectors').fetchone()[0] == doc['content']
    calls = []
    def handler(request):
        calls.append(str(request.url))
        texts = json.loads(request.content)['input']
        return httpx.Response(200, json={'data': [
            {'index': i, 'embedding': [1, 0]} for i in range(len(texts))]})
    service(monkeypatch, handler)
    assert vector_store.search(store, '珊瑚', [doc])[0]['embedding_model'] == 'embedding-test'
    monkeypatch.setenv('EMBEDDING_BASE_URL', 'https://another.example/v1')
    vector_store.search(store, '珊瑚', [doc])
    assert len(calls) == 4  # Rebuild + query on both service changes.
    assert calls[-2].startswith('https://another.example/')


def test_failed_embedding_preserves_prior_index_and_review(tmp_path, monkeypatch):
    store = Store(tmp_path/'db.sqlite3')
    doc = document(store, status='draft')
    vector_store.index_document(store, doc)
    with store.connect() as db:
        old_vector = bytes(db.execute('SELECT vector FROM knowledge_vectors').fetchone()[0])
    def fail(texts):
        raise ValueError('invalid provider response')
    monkeypatch.setattr(vector_store, 'embed', fail)
    with pytest.raises(ValueError):
        vector_store.index_document(store, doc, approve=True)
    assert store.get(doc['id'])['status'] == 'draft'
    with store.connect() as db:
        assert bytes(db.execute('SELECT vector FROM knowledge_vectors').fetchone()[0]) == old_vector


def test_database_failure_rolls_back_approval_and_index(tmp_path):
    store = Store(tmp_path/'db.sqlite3')
    doc = document(store, status='draft')
    with store.connect() as db:
        db.execute("""CREATE TRIGGER reject_review BEFORE UPDATE ON objects
                      BEGIN SELECT RAISE(ABORT, 'test rejection'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        vector_store.index_document(store, doc, approve=True)
    assert store.get(doc['id'])['status'] == 'draft'
    with store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM knowledge_vectors').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM knowledge_indexes').fetchone()[0] == 0


def test_api_reports_index_failure_without_publishing(tmp_path, monkeypatch):
    app = create_app(tmp_path/'db.sqlite3', 'demo')
    headers = {'X-Requested-With': 'zhixing-workbench'}
    with TestClient(app, headers=headers) as client:
        client.post('/api/auth/login', json={'username': 'teacher1', 'password': 'teach-demo-2026'})
        doc = document(app.state.store, status='draft')
        def fail(texts):
            raise ValueError('private-provider-error-do-not-expose')
        monkeypatch.setattr(vector_store, 'embed', fail)
        response = client.post('/api/knowledge/'+doc['id']+'/approve')
        assert response.status_code == 503
        assert 'private-provider-error' not in response.text
        assert app.state.store.get(doc['id'])['status'] == 'draft'
        task = client.post('/api/tasks', json={
            'title': '课文阅读', 'edition': '自拟演示资料', 'volume': '演示', 'unit': '观察与表达',
            'task_type': '阅读理解', 'goal': '找关键句', 'minutes': 40, 'learning_context': '需要阅读支架'}).json()
        response = client.post('/api/tasks/'+task['id']+'/runs', json={'request_key': 'test-retrieval-error'})
        assert response.status_code == 503
        assert 'private-provider-error' not in response.text
        assert not app.state.store.list('run')


def test_old_index_migrated_on_startup(tmp_path):
    path = tmp_path/'db.sqlite3'
    app = create_app(path, 'demo')
    with app.state.store.connect() as db:
        db.execute('DROP TABLE knowledge_indexes')
        db.execute('PRAGMA user_version=1')
    app = create_app(path, 'demo')
    with app.state.store.connect() as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == 2
        assert db.execute('SELECT COUNT(*) FROM knowledge_indexes').fetchone()[0] == 1


def test_live_prompt_and_citations_use_retrieved_chunk(monkeypatch):
    doc = {'id': 'xisha', 'content': '未召回的海水描述。西沙群岛也是鸟的天下。',
           'matched_chunk': '西沙群岛也是鸟的天下。'}
    task = {'task_type': '阅读理解', 'goal': '理解关键句', 'minutes': 40}
    output = agent.demo_content(task, [doc], None)
    assert output.citations[0].quote == doc['matched_chunk']
    assert not agent.validate_content(output, task, [doc])
    output.citations[0].quote = '未召回的海水描述。'
    assert agent.validate_content(output, task, [doc])
    output.citations[0].quote = doc['matched_chunk']
    monkeypatch.setenv('MODEL_BASE_URL', 'https://generation.example/v1')
    monkeypatch.setenv('MODEL_API_KEY', 'test-key')
    monkeypatch.setenv('MODEL_NAME', 'test-model')
    def handler(request):
        payload = json.loads(json.loads(request.content)['messages'][1]['content'])
        assert payload['sources'][0]['content'] == doc['matched_chunk']
        assert '未召回的海水描述' not in json.dumps(payload, ensure_ascii=False)
        return httpx.Response(200, json={'choices': [{'message': {'content': output.model_dump_json()}}]})
    original_client = httpx.Client
    monkeypatch.setattr(agent.httpx, 'Client', lambda **kw: original_client(
        transport=httpx.MockTransport(handler), **kw))
    generated, name = agent.generate(task, [doc], None, 'live')
    assert name == 'test-model'
    assert generated.citations[0].quote == doc['matched_chunk']


def test_chunks_preserve_original_paragraph_whitespace():
    text = ('海水五光十色。\n\n  珊瑚形状多样。\n鸟的天下。\n' * 40).strip()
    chunks = vector_store.chunk_text(text)
    assert len(chunks) > 1
    assert all(chunk in text and len(chunk) <= 420 for chunk in chunks)
    assert chunks[0].startswith('海水五光十色。')
    assert chunks[-1].endswith('鸟的天下。')
