import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

HEADERS = {'X-Requested-With': 'zhixing-workbench'}
TASK = {'title': '雨后的花园', 'edition': '自拟演示资料', 'volume': '演示', 'unit': '观察与表达',
        'task_type': '阅读理解', 'goal': '找到文本依据并解释理由', 'minutes': 40,
        'learning_context': '部分回答没有文本依据'}


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path/'test.sqlite3', 'demo')


@pytest.fixture
def client(app):
    with TestClient(app, headers=HEADERS) as client:
        assert client.post('/api/auth/login', json={'username': 'teacher1', 'password': 'teach-demo-2026'}).status_code == 200
        yield client


def wait_plan(client, task_id, mode='lesson', feedback_id=None, key=None):
    data = {'mode': mode, 'feedback_id': feedback_id, 'request_key': key or uuid4().hex}
    response = client.post(f'/api/tasks/{task_id}/runs', json=data)
    assert response.status_code == 200, response.text
    rid = response.json()['id']
    for _ in range(100):
        run = client.get(f'/api/runs/{rid}').json()
        if run['status'] in ('succeeded', 'failed'):
            break
        time.sleep(.01)
    assert run['status'] == 'succeeded', run
    plans = client.get(f'/api/tasks/{task_id}/workspace').json()['plans']
    return next(p for p in plans if p['id'] == run['plan_id'])


@pytest.mark.parametrize('task_type', ['阅读理解', '词句理解', '片段表达'])
def test_complete_teaching_cycle(client, task_type):
    tid = client.post('/api/tasks', json={**TASK, 'task_type': task_type}).json()['id']
    plan = wait_plan(client, tid)
    assert not plan['errors']
    assert client.get('/api/plans/'+plan['id']+'/export').status_code == 409
    assert client.post('/api/plans/'+plan['id']+'/approve').status_code == 200
    exported = client.get('/api/plans/'+plan['id']+'/export')
    assert '演示模板（非模型生成）' in exported.text
    feedback = client.post('/api/feedback', json={'plan_id': plan['id'], 'total': 30, 'valid': 29, 'achieved': 15,
        'evidence': '回答中没有指出具体词句', 'observation': '需要引导解释依据与判断的联系'}).json()
    improvement = wait_plan(client, tid, 'improvement', feedback['id'])
    assert improvement['feedback_id'] == feedback['id']
    assert '回答中没有指出具体词句' in improvement['content']['summary']
    assert '基础巩固' in improvement['content']['activities'][0]['title']


def test_cross_account_isolation(app, client):
    tid = client.post('/api/tasks', json=TASK).json()['id']
    plan = wait_plan(client, tid)
    with TestClient(app, headers=HEADERS) as other:
        other.post('/api/auth/login', json={'username': 'teacher2', 'password': 'teach-demo-2026'})
        assert other.get('/api/tasks').json() == []
        assert other.get('/api/tasks/'+tid).status_code == 404
        assert other.post('/api/plans/'+plan['id']+'/approve').status_code == 404
        assert other.get('/api/plans/'+plan['id']+'/export').status_code == 404
        assert other.get('/api/tasks/'+tid+'/workspace').status_code == 404
        assert other.post('/api/knowledge', json={'title': '试图写入'}).status_code == 403


def test_invalid_citation_revision_and_audit(client):
    tid = client.post('/api/tasks', json=TASK).json()['id']
    plan = wait_plan(client, tid)
    client.post('/api/plans/'+plan['id']+'/approve')
    edited = plan['content']
    edited['citations'][0]['quote'] = '原文中不存在的句子'
    revision = client.post('/api/plans/'+plan['id']+'/revisions', json=edited).json()
    assert revision['status'] == 'pending'
    assert revision['parent_id'] == plan['id']
    assert client.post('/api/plans/'+revision['id']+'/approve').status_code == 422
    assert client.get('/api/plans/'+plan['id']+'/export').status_code == 200
    client.post('/api/plans/'+plan['id']+'/withdraw')
    assert client.get('/api/plans/'+plan['id']+'/export').status_code == 409


def test_idempotent_runs_and_no_knowledge(client):
    tid = client.post('/api/tasks', json=TASK).json()['id']
    key = uuid4().hex
    data = {'request_key': key, 'mode': 'lesson'}
    first = client.post(f'/api/tasks/{tid}/runs', json=data).json()
    second = client.post(f'/api/tasks/{tid}/runs', json=data).json()
    assert first['id'] == second['id']
    mismatch = client.post('/api/tasks', json={**TASK, 'edition': '未收录的教材'}).json()['id']
    assert client.post(f'/api/tasks/{mismatch}/runs', json={'request_key': uuid4().hex}).status_code == 422


def test_draft_sources_never_retrieved(client):
    knowledge = {'title': '新单元', 'edition': '测试版', 'volume': '上册', 'unit': '新单元',
        'source': '教师自编', 'authorization': '教师授权', 'content': '这是一段用于测试知识库审核流程的自拟文字。'}
    kid = client.post('/api/knowledge', json=knowledge).json()['id']
    tid = client.post('/api/tasks', json={**TASK, 'edition': '测试版', 'volume': '上册', 'unit': '新单元'}).json()['id']
    assert client.post(f'/api/tasks/{tid}/runs', json={'request_key': uuid4().hex}).status_code == 422
    client.post('/api/knowledge/'+kid+'/approve')
    assert wait_plan(client, tid)['sources'][0]['id'] == kid


def test_input_privacy_counts_and_csrf(client):
    assert client.post('/api/tasks', json={**TASK, 'learning_context': '联系电话13812345678'}).status_code == 422
    assert client.post('/api/feedback', json={'plan_id': 'none', 'total': 10, 'valid': 8, 'achieved': 9,
        'evidence': '匿名回答', 'observation': '课堂观察'}).status_code == 422
    assert client.post('/api/tasks', json=TASK, headers={'Origin': 'https://evil.example'}).status_code == 403
    assert client.post('/api/tasks', json=TASK, headers={'X-Requested-With': ''}).status_code == 403


def test_restart_preserves_tasks_and_marks_interrupted(app, client):
    task = client.post('/api/tasks', json=TASK).json()
    app.state.store.create('run', 'teacher1', {'status': 'running', 'task_id': task['id']})
    restarted = create_app(app.state.store.path, 'demo')
    assert restarted.state.store.get(task['id'])['title'] == TASK['title']
    assert restarted.state.store.list('run')[0]['status'] == 'failed'


def test_model_failure_does_not_publish_plan(app, client, monkeypatch):
    import backend.app.main as main
    def fail(*args):
        raise RuntimeError('secret-provider-body')
    monkeypatch.setattr(main, 'generate', fail)
    tid = client.post('/api/tasks', json=TASK).json()['id']
    rid = client.post(f'/api/tasks/{tid}/runs', json={'request_key': uuid4().hex}).json()['id']
    for _ in range(100):
        run = client.get('/api/runs/'+rid).json()
        if run['status'] == 'failed': break
        time.sleep(.01)
    assert run['status'] == 'failed'
    assert 'secret' not in str(run)
    assert not client.get(f'/api/tasks/{tid}/workspace').json()['plans']


def test_delete_cascades_owned_task_data(client, app):
    tid = client.post('/api/tasks', json=TASK).json()['id']
    plan = wait_plan(client, tid)
    assert client.delete('/api/tasks/'+tid).status_code == 200
    assert client.get('/api/tasks/'+tid).status_code == 404
    assert app.state.store.get(plan['id']) is None
    assert not app.state.store.list('run')
    assert app.state.store.list('knowledge')


def test_live_adapter_validation_and_no_demo_fallback(monkeypatch):
    from backend.app.agent import generate
    monkeypatch.delenv('MODEL_API_KEY', raising=False)
    with pytest.raises(ValueError, match='真实模型未配置完整'):
        generate(TASK, [], None, 'live')


def test_login_rate_limit_and_logout(app):
    with TestClient(app, headers=HEADERS) as c:
        for _ in range(10):
            assert c.post('/api/auth/login', json={'username': 'wrong', 'password': 'wrong'}).status_code == 401
        assert c.post('/api/auth/login', json={'username': 'wrong', 'password': 'wrong'}).status_code == 429
        c.post('/api/auth/login', json={'username': 'teacher1', 'password': 'teach-demo-2026'})
        assert c.post('/api/auth/logout').status_code == 200
        assert c.get('/api/tasks').status_code == 401
