import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .agent import PROMPT_VERSION, generate, retrieve, validate_content
from .image_search import fetch_lesson_image
from .schemas import Content, Feedback, Generate, Knowledge, Login, Task
from .store import Store
import httpx
from .vector_store import embedding_config, ensure_indexes, index_document, delete_document_vectors

ROOT = Path(__file__).resolve().parents[2]
META = {'id', 'kind', 'owner', 'created'}


def payload(obj):
    return {k: v for k, v in obj.items() if k not in META}


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 200_000).hex()


def privacy_check(text):
    if re.search(r'(?<!\d)1[3-9]\d{9}(?!\d)|\b\d{17}[\dXx]\b|姓名\s*[:：]\s*\S+', text):
        raise HTTPException(422, '检测到疑似身份信息，请删除姓名、手机号或证件号后重试。')


def seed_kebiao_knowledge(store: Store, owner: str) -> int:
    # 从 knowledge/kebiao/textbooks/*.json 自动按单元导入小学1-6年级语文知识库
    tb_dir = ROOT / 'knowledge' / 'kebiao' / 'textbooks'
    if not tb_dir.is_dir():
        return 0
    count = 0
    for path in sorted(tb_dir.glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        edition = data.get('edition_name') or '统编版'
        grade_label = data.get('grade_label') or ''
        vol_raw = data.get('volume') or ''
        volume = f'{grade_label}{vol_raw}' if grade_label and vol_raw else (data.get('title') or vol_raw or '全一册')
        toc = data.get('toc') or []
        units = [t for t in toc if t.get('kind') == 'unit']
        lessons_by_unit: dict[str, list[dict]] = {}
        for t in toc:
            if t.get('kind') != 'unit' and t.get('parent_id'):
                lessons_by_unit.setdefault(t['parent_id'], []).append(t)
        spans = data.get('evidence_spans') or []
        aligns = data.get('alignments') or []
        for u in units:
            uid = u.get('entry_id', '')
            utitle = u.get('title') or '未命名单元'
            u_start = u.get('pdf_page') or 0
            u_end = u.get('end_pdf_page') or u_start
            lines = [f'【教材】{edition} {volume} {utitle}']
            u_lessons = lessons_by_unit.get(uid, [])
            if u_lessons:
                lines.append('【单元课目】' + '、'.join(l.get('title', '') for l in u_lessons if l.get('title')))
            u_spans = [s for s in spans if u_start <= (s.get('pdf_page') or -1) <= u_end and s.get('excerpt')]
            if u_spans:
                lines.append('【教材原话与要素】')
                seen = set()
                for s in u_spans[:15]:
                    ex = s['excerpt'].strip()
                    if ex and ex not in seen:
                        seen.add(ex)
                        pg = s.get('printed_page') or s.get('pdf_page')
                        lines.append(f'- (第{pg}页) {ex}')
            u_aligns = [a for a in aligns if u_start <= (a.get('end_pdf_page') or -1) <= u_end and a.get('evidence_excerpt')]
            if u_aligns:
                lines.append('【课标对应要点】')
                seen_a = set()
                for a in u_aligns[:10]:
                    ex = a['evidence_excerpt'].strip()
                    if ex and ex not in seen_a:
                        seen_a.add(ex)
                        lines.append(f'- {ex}')
            content = '\n'.join(lines)[:9500]
            if len(content) < 10:
                continue
            store.create('knowledge', owner, {
                'title': f'{volume} · {utitle}',
                'edition': edition,
                'volume': volume,
                'unit': utitle,
                'source': f'NBrangerF/kebiao（{edition} {volume}）',
                'authorization': 'CC BY-NC 4.0，仅用于教学研究与本地知识库检索，严禁商用',
                'content': content,
                'status': 'approved',
                'version': 1,
            })
            count += 1
    return count


def create_app(db_path=None, app_mode=None):
    mode = app_mode or os.getenv('APP_MODE', 'demo')
    if mode not in ('demo', 'live'):
        raise ValueError('APP_MODE must be demo or live')
    store = Store(db_path or os.getenv('APP_DB', 'runtime/app.sqlite3'))
    store.recover()
    pool = ThreadPoolExecutor(max_workers=2)
    lock = threading.Lock()
    login_attempts = {}
    accounts = [('teacher1', 'teach-demo-2026', 'admin'), ('teacher2', 'teach-demo-2026', 'teacher')] if mode == 'demo' else []
    if mode == 'live':
        username, password = os.getenv('ADMIN_USERNAME'), os.getenv('ADMIN_PASSWORD')
        if not username or not password or len(password) < 12:
            raise ValueError('live模式必须配置ADMIN_USERNAME及至少12位ADMIN_PASSWORD')
        with store.connect() as db:
            if db.execute('SELECT 1 FROM users WHERE username IN (?,?)', ('teacher1', 'teacher2')).fetchone():
                raise ValueError('live模式请使用全新数据库，不可沿用演示账号数据库')
        accounts = [(username, password, 'admin')]
    with store.connect() as db:
        for username, password, role in accounts:
            db.execute('INSERT OR IGNORE INTO users VALUES(?,?,?)', (username, password_hash(password), role))
    if not store.list('knowledge'):
        if os.getenv('AUTO_SEED_KNOWLEDGE') == '1':
            seed_owner = accounts[0][0] if accounts else 'admin'
            seed_kebiao_knowledge(store, seed_owner)
        elif mode == 'demo':
            store.create('knowledge', 'teacher1', {
                'title': '雨后的花园（自拟演示资料）', 'edition': '自拟演示资料', 'volume': '演示', 'unit': '观察与表达',
                'source': '本项目自拟短文，非教材原文', 'authorization': '项目自编，仅用于产品演示',
                'content': '雨停了，叶尖上的水珠慢慢聚拢，滴进花盆里。小草弯着腰，像在轻轻点头。花瓣上闪着亮晶晶的水珠，风一吹，花儿轻轻摇动。',
                'status': 'approved', 'version': 1})
    # Validate explicit service configuration and migrate missing or stale indexes.
    embedding_config()
    ensure_indexes(store, store.list('knowledge'))

    @asynccontextmanager
    async def lifespan(app):
        yield
        pool.shutdown(wait=True)

    app = FastAPI(title='知行课伴 API', lifespan=lifespan)
    app.state.store = store

    @app.middleware('http')
    async def guard(request: Request, call_next):
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH') and request.url.path.startswith('/api/'):
            if request.headers.get('x-requested-with') != 'zhixing-workbench':
                return Response('缺少请求校验头', status_code=403)
            origin = request.headers.get('origin')
            if origin and origin != str(request.base_url).rstrip('/'):
                return Response('不允许跨站写入', status_code=403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    def user(request: Request):
        token = request.cookies.get('session', '')
        with store.connect() as db:
            row = db.execute('SELECT u.username,u.role FROM sessions s JOIN users u ON s.username=u.username WHERE s.token=? AND s.expires>?', (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone()
        if not row:
            raise HTTPException(401, '请先登录')
        return dict(row)

    def admin(u=Depends(user)):
        if u['role'] != 'admin':
            raise HTTPException(403, '仅知识库管理员可执行此操作')
        return u

    def owned(oid, u, kind=None):
        obj = store.get(oid)
        if not obj or obj['owner'] != u['username'] or (kind and obj['kind'] != kind):
            raise HTTPException(404, '记录不存在')
        return obj

    @app.get('/api/health')
    def health():
        return {'status': 'ok', 'mode': mode}

    @app.post('/api/auth/login')
    def login(data: Login, response: Response, request: Request):
        bucket = (request.client.host if request.client else 'local', data.username)
        with lock:
            now = time.monotonic()
            for k in list(login_attempts):
                if now - login_attempts[k][0] > 60:
                    del login_attempts[k]
            since, count = login_attempts.get(bucket, (now, 0))
            if count >= 10 or len(login_attempts) > 1000:
                raise HTTPException(429, '登录尝试过于频繁，请一分钟后重试')
            login_attempts[bucket] = (since, count + 1)
        with store.connect() as db:
            row = db.execute('SELECT * FROM users WHERE username=?', (data.username,)).fetchone()
        encoded = row['password'] if row else password_hash('invalid')
        if not hmac.compare_digest(password_hash(data.password, encoded.split(':')[0]), encoded) or not row:
            raise HTTPException(401, '账号或密码错误')
        token = secrets.token_urlsafe(32)
        with store.connect() as db:
            db.execute('DELETE FROM sessions WHERE expires<?', (time.time(),))
            db.execute('INSERT INTO sessions VALUES(?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), row['username'], time.time()+8*3600))
        response.set_cookie('session', token, httponly=True, samesite='strict', secure=mode == 'live', max_age=8*3600)
        return {'username': row['username'], 'role': row['role'], 'mode': mode}

    @app.get('/api/auth/me')
    def me(u=Depends(user)):
        return {**u, 'mode': mode}

    @app.post('/api/auth/logout')
    def logout(request: Request, response: Response, u=Depends(user)):
        token = request.cookies.get('session', '')
        with store.connect() as db:
            db.execute('DELETE FROM sessions WHERE token=?', (hashlib.sha256(token.encode()).hexdigest(),))
        response.delete_cookie('session')
        return {'ok': True}

    @app.get('/api/tasks')
    def tasks(u=Depends(user)):
        return store.list('task', u['username'])

    @app.post('/api/tasks')
    def create_task(data: Task, u=Depends(user)):
        privacy_check(data.model_dump_json())
        return store.create('task', u['username'], data.model_dump())

    @app.get('/api/tasks/{tid}')
    def task(tid: str, u=Depends(user)):
        return owned(tid, u, 'task')

    @app.get('/api/tasks/{tid}/workspace')
    def workspace(tid: str, u=Depends(user)):
        task = owned(tid, u, 'task')
        return {'task': task, **{kind+'s': [o for o in store.list(kind, u['username']) if o.get('task_id') == tid]
                                for kind in ('plan', 'feedback', 'run')}}

    @app.delete('/api/tasks/{tid}')
    def delete_task(tid: str, u=Depends(user)):
        owned(tid, u, 'task')
        with lock:
            if any(r.get('task_id') == tid and r['status'] in ('queued', 'running')
                   for r in store.list('run', u['username'])):
                raise HTTPException(409, '生成进行中，请等待结束后再删除')
            with store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                rows = db.execute('SELECT id,payload FROM objects WHERE owner=?', (u['username'],)).fetchall()
                ids = [r['id'] for r in rows if r['id'] == tid or json.loads(r['payload']).get('task_id') == tid]
                db.executemany('DELETE FROM objects WHERE id=?', [(oid,) for oid in ids])
        return {'ok': True}

    @app.get('/api/knowledge')
    def knowledge(u=Depends(user)):
        return [d for d in store.list('knowledge') if d['status'] == 'approved' or u['role'] == 'admin']

    @app.post('/api/knowledge')
    def add_knowledge(data: Knowledge, u=Depends(admin)):
        privacy_check(data.model_dump_json())
        doc = store.create('knowledge', u['username'], {**data.model_dump(), 'status': 'draft', 'version': 1})
        return doc

    @app.post('/api/knowledge/{kid}/approve')
    def approve_knowledge(kid: str, u=Depends(admin)):
        doc = store.get(kid)
        if not doc or doc['kind'] != 'knowledge':
            raise HTTPException(404, '资料不存在')
        try:
            index_document(store, doc, approve=True)
        except (ValueError, httpx.HTTPError):
            raise HTTPException(503, '资料索引失败，保留原审核状态；请检查向量服务配置后重试。') from None
        return store.get(kid)

    @app.get('/api/knowledge/index-status')
    def knowledge_index_status(u=Depends(admin)):
        with store.connect() as db:
            rows = db.execute('''SELECT embedding_model,dimensions,COUNT(*) chunks
                                 FROM knowledge_vectors GROUP BY embedding_model,dimensions''').fetchall()
        return {'indexes': [dict(r) for r in rows], 'retrieval': 'sqlite-cosine-vector-search'}

    def execute(run_id, task, docs, feedback, username):
        run = store.get(run_id)
        store.update(run_id, {**payload(run), 'status': 'running'})
        started = time.monotonic()
        try:
            content, model = generate(task, docs, feedback, mode)
            errors = validate_content(content, task, docs)
            privacy_check(content.model_dump_json())
            cover_image = fetch_lesson_image(task['title']) if (mode == 'live' and not feedback) else None
            plan = store.create('plan', username, {
                'task_id': task['id'], 'content': content.model_dump(), 'status': 'pending',
                'mode': mode, 'workflow': 'improvement' if feedback else 'lesson',
                'feedback_id': feedback['id'] if feedback else None,
                'cover_image': cover_image,
                'sources': docs, 'task_snapshot': task, 'errors': errors,
                'model': model, 'prompt_version': PROMPT_VERSION, 'parent_id': None})
            store.update(run_id, {**payload(run), 'status': 'succeeded', 'plan_id': plan['id'],
                                  'seconds': round(time.monotonic()-started, 2)})
        except Exception as exc:
            # Never persist provider response bodies, keys or raw request text in errors.
            reason = '资料或输出校验失败，请核对输入后重试。' if isinstance(exc, (ValueError, HTTPException)) else '模型服务或生成过程失败，请检查服务配置后重试。'
            store.update(run_id, {**payload(run), 'status': 'failed', 'error': reason,
                                  'seconds': round(time.monotonic()-started, 2)})

    @app.post('/api/tasks/{tid}/runs')
    def create_run(tid: str, data: Generate, u=Depends(user)):
        task = owned(tid, u, 'task')
        feedback = None
        if data.mode == 'improvement':
            if not data.feedback_id:
                raise HTTPException(422, '改进任务必须关联课堂反馈')
            feedback = owned(data.feedback_id, u, 'feedback')
            if feedback['task_id'] != tid:
                raise HTTPException(422, '反馈不属于当前教学任务')
        try:
            docs = retrieve(store, task)
        except (ValueError, httpx.HTTPError):
            raise HTTPException(503, '知识库检索暂不可用，请检查向量服务配置或索引后重试。') from None
        if not docs:
            raise HTTPException(422, '没有教材版本、册别和单元均匹配的已审核资料，请先在知识库补充并审核。')
        with lock:
            runs = store.list('run', u['username'])
            for run in runs:
                if run.get('request_key') == data.request_key:
                    if run['task_id'] != tid or run['workflow'] != data.mode or run.get('feedback_id') != data.feedback_id:
                        raise HTTPException(409, '同一请求键不能用于不同任务')
                    return run
            if sum(r['status'] in ('queued', 'running') for r in store.list('run')) >= 4:
                raise HTTPException(429, '当前生成任务较多，请稍后重试')
            run = store.create('run', u['username'], {
                'task_id': tid, 'request_key': data.request_key, 'status': 'queued',
                'workflow': data.mode, 'feedback_id': data.feedback_id, 'mode': mode})
            pool.submit(execute, run['id'], task, docs, feedback, u['username'])
        return run

    @app.get('/api/runs/{rid}')
    def get_run(rid: str, u=Depends(user)):
        return owned(rid, u, 'run')

    @app.post('/api/plans/{pid}/revisions')
    def revise(pid: str, content: Content, u=Depends(user)):
        old = owned(pid, u, 'plan')
        privacy_check(content.model_dump_json())
        return store.create('plan', u['username'], {**payload(old), 'content': content.model_dump(),
                'parent_id': pid, 'status': 'pending', 'errors': validate_content(content, old['task_snapshot'], old['sources'])})

    @app.post('/api/plans/{pid}/approve')
    def approve_plan(pid: str, u=Depends(user)):
        plan = owned(pid, u, 'plan')
        errors = validate_content(Content.model_validate(plan['content']), plan['task_snapshot'], plan['sources'])
        if errors:
            raise HTTPException(422, '；'.join(errors))
        if not store.approve(pid):
            raise HTTPException(409, '该版本已审核或已撤回')
        return store.get(pid)

    @app.post('/api/plans/{pid}/image')
    def refresh_plan_image(pid: str, body: dict | None = None, u=Depends(user)):
        plan = owned(pid, u, 'plan')
        offset = int((body or {}).get('offset', 0))
        img = fetch_lesson_image(plan['task_snapshot']['title'], offset=offset)
        if not img:
            raise HTTPException(404, '暂未找到匹配的课文配图，请稍后重试')
        return store.update(pid, {**payload(plan), 'cover_image': img})

    @app.post('/api/plans/{pid}/withdraw')
    def withdraw(pid: str, u=Depends(user)):
        plan = owned(pid, u, 'plan')
        return store.update(pid, {**payload(plan), 'status': 'withdrawn'})

    @app.post('/api/feedback')
    def feedback(data: Feedback, u=Depends(user)):
        plan = owned(data.plan_id, u, 'plan')
        if plan['status'] != 'approved' or plan['workflow'] != 'lesson':
            raise HTTPException(422, '请选择已审核的备课实施版本')
        privacy_check(data.model_dump_json())
        return store.create('feedback', u['username'], {**data.model_dump(), 'task_id': plan['task_id']})

    @app.get('/api/plans/{pid}/export', response_class=PlainTextResponse)
    def export(pid: str, u=Depends(user)):
        plan = owned(pid, u, 'plan')
        if plan['status'] != 'approved':
            raise HTTPException(409, '仅已审核的正式版本可导出')
        c = plan['content']
        lines = [f"# {plan['task_snapshot']['title']}"]
        if plan.get('cover_image') and plan['cover_image'].get('url'):
            img = plan['cover_image']
            lines.append(f"![{img.get('caption', '课文配图')}]({img['url']})")
        lines += [f"版本ID：{pid}",
                  '生成模式：'+('演示模板（非模型生成）' if plan['mode'] == 'demo' else '真实模型'),
                  '教师已审核；生成建议仍须结合实际教学核对。', '\n## 学习目标', c['goal'], '\n## 方案说明', c['summary']]
        for a in c['activities']:
            lines += [f"\n## {a['title']}（{a['minutes']}分钟）", a['instruction'], '追问：'+a['question'], '检测：'+a['check']]
        lines += ['\n## 资料依据']
        for ref in c['citations']:
            source = next(d for d in plan['sources'] if d['id'] == ref['document_id'])
            lines += [source['title']+' / '+source['source'], '> '+ref['quote'].replace('\n', '\n> ')]
        lines += ['\n## 注意事项', *c['cautions']]
        return PlainTextResponse('\n\n'.join(lines), headers={'Content-Disposition': f'attachment; filename="lesson-{pid}.md"'})

    dist = ROOT/'frontend/dist'
    if dist.exists():
        app.mount('/assets', StaticFiles(directory=dist/'assets'), name='assets')

        @app.get('/')
        def index():
            return FileResponse(dist/'index.html')

    return app
