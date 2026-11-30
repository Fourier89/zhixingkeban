"""Run the supplied Xisha lesson through the demo workflow without model fees."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from backend.app.main import create_app


def run_case():
    lesson = ROOT / '【教案】统编三上第6单元第16课《富饶的西沙群岛》.docx'
    with ZipFile(lesson) as archive:
        tree = ElementTree.fromstring(archive.read('word/document.xml'))
    ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    paragraphs = [''.join(t.text or '' for t in p.findall('.//w:t', ns)).strip()
                  for p in tree.findall('.//w:p', ns)]
    start = next(i for i, p in enumerate(paragraphs) if '（一）抓关键句，理解“鸟的天下”' in p)
    stop = next(i for i in range(start + 1, len(paragraphs)) if '◎活动六' in paragraphs[i])
    content = '\n\n'.join(p for p in paragraphs[start:stop] if p)
    assert '西沙群岛也是鸟的天下' in content
    # This smoke test deliberately uses offline vectors, independently of live settings.
    environment = {name: os.environ.pop(name, None) for name in (
        'EMBEDDING_BASE_URL', 'EMBEDDING_MODEL', 'EMBEDDING_API_KEY', 'VECTOR_DIMENSIONS')}
    try:
        with TemporaryDirectory(prefix='xisha-smoke-') as tmp:
            app = create_app(Path(tmp)/'test.sqlite3', 'demo')
            with TestClient(app, headers={'X-Requested-With': 'zhixing-workbench'}) as client:
                def post(path, data=None):
                    response = client.post('/api'+path, json=data)
                    assert response.status_code == 200, response.text
                    return response.json()

                def generate(task_id, **extra):
                    run = post(f'/tasks/{task_id}/runs', {'request_key': uuid4().hex, **extra})
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        run = client.get('/api/runs/'+run['id']).json()
                        if run['status'] in ('succeeded', 'failed'):
                            break
                        time.sleep(.02)
                    assert run['status'] == 'succeeded', run
                    plans = client.get(f'/api/tasks/{task_id}/workspace').json()['plans']
                    plan = next(p for p in plans if p['id'] == run['plan_id'])
                    assert plan['errors'] == [], plan['errors']
                    return plan

                post('/auth/login', {'username': 'teacher1', 'password': 'teach-demo-2026'})
                doc = post('/knowledge', {
                    'title': '富饶的西沙群岛·用户教案关键句活动',
                    'edition': '用户提供教案（教材版本待教师确认）', 'volume': '三年级上册', 'unit': '第六单元',
                    'source': lesson.name, 'authorization': '用户提供，仅作本地流程测试；正式使用待教师确认',
                    'content': content})
                assert doc['status'] == 'draft'
                assert post('/knowledge/'+doc['id']+'/approve')['status'] == 'approved'
                task = post('/tasks', {
                    'title': '富饶的西沙群岛·借助关键句理解段意',
                    'edition': doc['edition'], 'volume': doc['volume'], 'unit': doc['unit'],
                    'task_type': '阅读理解', 'goal': '借助“鸟的天下”的关键句与具体细节理解一段话的意思',
                    'minutes': 40, 'learning_context': '模拟学情：能找到关键句，但解释细节如何支持段意仍需支架。'})
                plan = generate(task['id'])
                assert len(plan['sources']) == 1
                source = plan['sources'][0]
                quote = plan['content']['citations'][0]['quote']
                assert source['id'] == doc['id']
                assert quote in source['matched_chunk'] and source['matched_chunk'] in content
                assert client.get('/api/plans/'+plan['id']+'/export').status_code == 409
                post('/plans/'+plan['id']+'/approve')
                exported = client.get('/api/plans/'+plan['id']+'/export')
                assert exported.status_code == 200 and ('> '+quote.replace('\n', '\n> ')) in exported.text
                feedback = post('/feedback', {
                    'plan_id': plan['id'], 'total': 35, 'valid': 32, 'achieved': 21,
                    'evidence': '模拟反馈：部分回答列举鸟蛋、鸟粪，但未解释与关键句的关系。',
                    'observation': '模拟观察：需要练习把段落细节和概括句联系起来。'})
                improvement = generate(task['id'], mode='improvement', feedback_id=feedback['id'])
                post('/plans/'+improvement['id']+'/approve')
                assert client.get('/api/plans/'+improvement['id']+'/export').status_code == 200
                return {
                    'result': 'passed', 'mode': 'demo-template', 'real_model_called': False,
                    'classroom_feedback': 'synthetic', 'source_file': lesson.name,
                    'knowledge_chars': len(content), 'matched_chunk_chars': len(source['matched_chunk']),
                    'embedding_model': source['embedding_model'], 'citation': quote,
                    'checks': ['原始教案提取', '资料审核及索引', '教材元数据筛选', '片段召回与引文校验',
                               '审核前禁止导出', '备课审核及导出', '匿名模拟反馈', '改进方案审核及导出'],
                    'limitations': ['使用固定演示模板，未验证真实模型质量', '模拟反馈不代表课堂成效',
                                    '教材版本与正式资料授权待教师确认']}
    finally:
        for name, value in environment.items():
            if value is not None:
                os.environ[name] = value


if __name__ == '__main__':
    result = run_case()
    destination = ROOT/'runtime/xisha_smoke_result.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
