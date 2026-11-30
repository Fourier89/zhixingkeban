import json
import os
from pathlib import Path
import time

import httpx
from .schemas import Content
from .vector_store import search as vector_search

ROOT = Path(__file__).resolve().parents[2]
PROMPT_VERSION = '2026-11-27.v2'


def retrieve(store, task):
    docs = [d for d in store.list('knowledge') if d['status'] == 'approved'
            and all(d[k] == task[k] for k in ('edition', 'volume', 'unit'))]
    query = task['goal'] + task['learning_context'] + task['task_type']
    return vector_search(store, query, docs, limit=4)


def demo_content(task, docs, feedback):
    mode = task['task_type']
    if mode == '阅读理解':
        steps = [('圈画文本依据', '圈画与问题相关的词句，先说文本写了什么。', '哪些词句支持你的判断？', '是否定位到相关词句'),
                 ('说清依据与判断的联系', '同桌交流，使用“我从……读出……，因为……”解释，允许合理多解。', '这处词句为什么能说明你的想法？', '能否说明词句与判断的联系'),
                 ('迁移与检查', '选择资料中另一处语句独立说明，教师核对后记录。', '换一处语句，你还能说明理由吗？', '独立回答是否同时包含依据和解释')]
    elif mode == '词句理解':
        steps = [('回到上下文', '在教师指定的词语前后找线索，不先背词义。', '前后哪些内容能帮助理解这个词？', '能否定位上下文线索'),
                 ('比较与解释', '用动作或换词比较解释词义，由教师核对语境。', '换一个词后意思有什么变化？', '解释是否符合原句语境'),
                 ('新语境运用', '教师提供新的短句，请学生判断并说明理由。', '新句子里适合用这个词吗？为什么？', '能否迁移到新语境')]
    else:
        steps = [('明确观察内容', '保留原意，选择一个想表达的对象，列出看到的细节。', '你最想让读者看到什么？', '内容是否围绕一个对象'),
                 ('自主补充细节', '用颜色、形态或动作追问，引导学生自己修改一两句。', '哪个细节能让这句话更具体？', '是否补充了真实观察的细节'),
                 ('交流与修改', '同伴听读，按内容、细节、顺序和通顺程度给建议。', '读给同伴听，哪一处还可以说清楚？', '学生是否能自行修改，不照抄成文')]
    if feedback:
        steps = [(f'{level}：{step[0]}', step[1], step[2], step[3]) for level, step in zip(['基础巩固', '理解应用', '拓展迁移'], steps)]
    base = task['minutes']//3
    summary = '演示模板：用于验证工作流，不是模型生成结果，也不代表真实教学效果。'
    if feedback:
        summary += f" 本次反馈证据：{feedback['evidence']}；教师观察：{feedback['observation']}。可能原因需教师结合课堂进一步确认。"
    return Content.model_validate({
        'goal': task['goal'], 'summary': summary,
        'activities': [{'title': t, 'instruction': ins, 'question': q, 'check': c,
                        'minutes': base if i < 2 else task['minutes']-2*base}
                       for i, (t, ins, q, c) in enumerate(steps)],
        'citations': [{'document_id': docs[0]['id'], 'quote': docs[0].get('matched_chunk', docs[0]['content'])[:420]}],
        'cautions': ['资料仅支持所引原文；活动为待教师审核的设计建议。', '活动使用固定演示模板；资料来源与适用版本仍需教师核对，不代表真实模型生成或课堂效果。']})


def generate(task, docs, feedback, mode):
    if mode == 'demo':
        return demo_content(task, docs, feedback), 'demo-template'
    base = os.getenv('MODEL_BASE_URL', '').rstrip('/')
    key = os.getenv('MODEL_API_KEY', '')
    name = os.getenv('MODEL_NAME', '')
    if not base.startswith('https://') or not key or not name:
        raise ValueError('真实模型未配置完整：需要HTTPS地址、模型名和密钥。')
    role = (ROOT/'prompts/role.md').read_text()
    workflow = (ROOT/'prompts'/('improvement.md' if feedback else 'lesson_plan.md')).read_text()
    sources = [{**d, 'content': d.get('matched_chunk', d['content'])} for d in docs]
    payload = {'task': task, 'feedback': feedback, 'sources': sources,
               'output_schema': Content.model_json_schema()}
    request = {'model': name, 'messages': [{'role': 'system', 'content': role+'\n'+workflow},
                                           {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}],
               'response_format': {'type': 'json_object'}, 'temperature': 0.3}
    # Retry only transient transport and server errors. Never fall back to demo output.
    last_error = None
    with httpx.Client(timeout=50, follow_redirects=False) as client:
        for attempt in range(2):
            try:
                response = client.post(base+'/chat/completions', headers={'Authorization': f'Bearer {key}'}, json=request)
                if response.status_code >= 500 and attempt == 0:
                    time.sleep(0.4)
                    continue
                response.raise_for_status()
                text = response.json()['choices'][0]['message']['content']
                return Content.model_validate_json(text), name
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(0.4)
                    continue
                raise RuntimeError('模型服务暂时不可用') from last_error
    raise RuntimeError('模型服务暂时不可用') from last_error


def validate_content(content, task, docs):
    errors = []
    allowed = {d['id']: d for d in docs}
    for citation in content.citations:
        doc = allowed.get(citation.document_id)
        if not doc or citation.quote not in doc.get('matched_chunk', doc['content']):
            errors.append('引用不存在或引文与检索片段原文不符')
    if sum(a.minutes for a in content.activities) != task['minutes']:
        errors.append('活动总时长必须等于设定课时')
    text = content.model_dump_json()
    for term in ('差生', '笨学生', '能力低下'):
        if term in text:
            errors.append('包含不适当的学生标签')
    return sorted(set(errors))
