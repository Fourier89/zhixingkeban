import React, {useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {api, initialTask, type TaskInput,type Task,type User,type Workspace,type Plan,type Content,type Doc,type Feedback} from './api';
import './style.css';

const label:Record<string,string>={pending:'待审核',approved:'已审核',withdrawn:'已撤回',draft:'未审核',queued:'排队中',running:'生成中',succeeded:'已完成',failed:'失败'};
const typeKey:Record<string,string>={'阅读理解':'reading','词句理解':'vocab','片段表达':'writing'};
const grades=['全部','1年级','2年级','3年级','4年级','5年级','6年级'];

const IconTasks=()=><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M8 9h8M8 13h6M8 17h4"/></svg>;
const IconBook=()=><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>;
const IconSpark=()=><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z"/></svg>;
const IconCheck=()=><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M20 6L9 17l-5-5"/></svg>;
const IconSearch=()=><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg>;
const IconQuote=()=><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M3 21c3 0 7-1 7-8V5c0-1.25-.756-2.017-2-2H4c-1.25 0-2 .75-2 1.972V11c0 1.25.75 2 2 2 1 0 1 0 1 1v1c0 1-1 2-2 2s-1 .008-1 1.031V20c0 1 0 1 1 1z"/><path d="M15 21c3 0 7-1 7-8V5c0-1.25-.757-2.017-2-2h-4c-1.25 0-2 .75-2 1.972V11c0 1.25.75 2 2 2h.75c0 2.25.25 4-2.75 4v3c0 1 0 1 1 1z"/></svg>;
const IconImage=()=><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>;

function Field({label,children}:{label:string;children:React.ReactNode}){
  return <label className="field"><span>{label}</span>{children}</label>;
}

function App(){
  const [user,setUser]=useState<User|null>(null);
  const [tasks,setTasks]=useState<Task[]>([]);
  const [docs,setDocs]=useState<Doc[]>([]);
  const [workspace,setWorkspace]=useState<Workspace|null>(null);
  const [tab,setTab]=useState('tasks');
  const [form,setForm]=useState<TaskInput>(initialTask);
  const [creating,setCreating]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [busy,setBusy]=useState(false);
  const [current,setCurrent]=useState('');
  const [login,setLogin]=useState({username:'teacher1',password:''});
  const [isDemo,setIsDemo]=useState(false);
  const [edit,setEdit]=useState<Content|null>(null);
  const [imgOffset,setImgOffset]=useState(1);
  const [imgError,setImgError]=useState(false);
  const [query,setQuery]=useState('');
  const [gradeFilter,setGradeFilter]=useState('全部');
  const [feedback,setFeedback]=useState({
    total:35,valid:35,achieved:20,
    evidence:'部分回答只有“很美”，未指出具体词句。',
    observation:'需进一步检查学生能否解释词句与特点的联系。'
  });
  const [doc,setDoc]=useState({title:'',edition:'统编版',volume:'3年级上册',unit:'第一单元',source:'',authorization:'',content:''});

  async function reload(){
    const [t,d]=await Promise.all([api<Task[]>('/tasks'),api<Doc[]>('/knowledge')]);
    setTasks(t);setDocs(d);
  }
  async function open(id:string){
    const w=await api<Workspace>('/tasks/'+id+'/workspace');
    setWorkspace(w);setCurrent(w.plans[0]?.id||'');setEdit(null);setCreating(false);
  }
  async function action(fn:()=>Promise<void>){
    setError('');setNotice('');setBusy(true);
    try{await fn();}catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }

  useEffect(()=>{
    api<{mode:string}>('/health').then(h=>setIsDemo(h.mode==='demo')).catch(()=>setError('无法连接服务，请确认后端已启动。'));
    api<User>('/auth/me').then(u=>{setUser(u);reload().catch(e=>setError(e.message));}).catch(()=>{});
  },[]);

  useEffect(()=>{
    if(!workspace?.runs.some(r=>r.status==='queued'||r.status==='running'))return;
    const id=setInterval(()=>api<Workspace>('/tasks/'+workspace.task.id+'/workspace').then(w=>{
      setWorkspace(w);
      if(w.plans.length>workspace.plans.length){setCurrent(w.plans[0].id);setEdit(null);}
    }).catch(e=>setError(e.message)),1000);
    return()=>clearInterval(id);
  },[workspace]);

  const plan=workspace?.plans.find(p=>p.id===current);
  const running=workspace?.runs.some(r=>r.status==='queued'||r.status==='running');
  const approvedCount=docs.filter(d=>d.status==='approved').length;
  const filteredDocs=docs.filter(d=>{
    if(gradeFilter!=='全部' && !d.volume.includes(gradeFilter) && !d.title.includes(gradeFilter)) return false;
    const q=query.trim().toLowerCase();
    if(!q)return true;
    return [d.title,d.edition,d.volume,d.unit].some(x=>x.toLowerCase().includes(q));
  });

  async function run(mode='lesson',feedbackId?:string){
    if(!workspace)return;
    await api('/tasks/'+workspace.task.id+'/runs','POST',{mode,feedback_id:feedbackId,request_key:crypto.randomUUID()});
    await open(workspace.task.id);
  }
  async function refreshPlan(p:Plan){
    if(!workspace)return;
    await open(workspace.task.id);setCurrent(p.id);setEdit(null);
  }
  function taskField(key:keyof TaskInput,value:string|number){setForm({...form,[key]:value});}

  if(!user) return (
    <main className="login-shell">
      <div className="login-brand">
        <div className="deco-ring r1"/><div className="deco-ring r2"/>
        <div className="brand-row"><div className="brandmark">知</div><span>知行课伴</span></div>
        <h1>以文为据，<br/>以学定教。</h1>
        <div className="pill-row"><span>词句理解</span><span>阅读理解</span><span>片段表达</span></div>
        <div className="login-metrics">
          <div><b>96</b><span>单元课标库</span></div>
          <div><b>5 步</b><span>教学改进闭环</span></div>
          <div><b>100%</b><span>原文引文可溯</span></div>
        </div>
        <div className="quote">有据备课 · 教师审核 · 分层改进</div>
      </div>
      <div className="login-right">
        <form className="login-card" onSubmit={e=>{e.preventDefault();action(async()=>{const u=await api<User>('/auth/login','POST',login);setUser(u);await reload();});}}>
          <div className="login-head">
            <span className="status-dot"/>
            <h2>登录教师工作台</h2>
          </div>
          {isDemo && <div className="callout">演示账号：<code>teacher1</code> / <code>teacher2</code> · 密码：<code>teach-demo-2026</code></div>}
          <Field label="账号"><input required value={login.username} autoComplete="username" onChange={e=>setLogin({...login,username:e.target.value})}/></Field>
          <Field label="密码"><input required type="password" autoComplete="current-password" value={login.password} onChange={e=>setLogin({...login,password:e.target.value})}/></Field>
          {error && <div role="alert" className="error">{error}</div>}
          <button className="primary" disabled={busy}>进入工作台 →</button>
        </form>
      </div>
    </main>
  );

  return (
    <div className="app">
      <aside className="sidebar">
        <a className="brand" href="/"><b className="brandmark">知</b><span>知行课伴</span></a>
        <nav className="nav-group">
          <button className={tab==='tasks'?'nav active':'nav'} onClick={()=>{setTab('tasks');setWorkspace(null);setCreating(false);}}>
            <span className="nav-icon"><IconTasks/></span>教学任务
            <em className="nav-count">{tasks.length}</em>
          </button>
          <button className={tab==='knowledge'?'nav active':'nav'} onClick={()=>{setTab('knowledge');setWorkspace(null);setCreating(false);action(reload);}}>
            <span className="nav-icon"><IconBook/></span>知识库
            <em className="nav-count">{approvedCount}</em>
          </button>
        </nav>

        <div className="profile">
          <span className="avatar">师</span>
          <div className="profile-info">
            <b>{user.username}</b>
            <small>{user.role==='admin'?'管理员':'教师'}</small>
          </div>
          <button className="logout-btn" title="退出登录" onClick={()=>action(async()=>{await api('/auth/logout','POST');setUser(null);setWorkspace(null);setTasks([]);})}>退出</button>
        </div>
      </aside>

      <div className="main">
        <header>
          <div className="breadcrumb">
            <span>工作台</span><i>/</i>
            <b>{tab==='knowledge'?'教学知识库':workspace&&!creating?workspace.task.title:creating?'新建任务':'教学任务'}</b>
          </div>
          <span className={user.mode==='demo'?'badge demo':'badge live'}>
            <i className="dot"/>{user.mode==='demo'?'演示模式':'真实模型'}
          </span>
        </header>

        <div className="content">
          {error && <div role="alert" className="error">{error}</div>}
          {notice && <div role="status" className="callout">{notice}</div>}

          {tab==='tasks' && !workspace && !creating && <>
            <div className="page-heading">
              <h1>我的教学任务</h1>
              <button className="primary" onClick={()=>{setCreating(true);setForm(initialTask);}}>＋ 新建任务</button>
            </div>

            <div className="stats">
              <div className="stat-card accent-green">
                <div className="stat-icon"><IconTasks/></div>
                <div className="stat-body"><span>教学任务</span><strong>{tasks.length.toString().padStart(2,'0')}</strong></div>
              </div>
              <div className="stat-card accent-amber">
                <div className="stat-icon"><IconBook/></div>
                <div className="stat-body"><span>已审核资料</span><strong>{approvedCount.toString().padStart(2,'0')}</strong></div>
              </div>
              <div className="stat-card stat-tags">
                <span>覆盖课型</span>
                <div className="pill-row light">
                  <span className="t-reading">阅读理解</span>
                  <span className="t-vocab">词句理解</span>
                  <span className="t-writing">片段表达</span>
                </div>
              </div>
            </div>

            {!tasks.length ? (
              <div className="empty">
                <div className="empty-icon">文</div>
                <h2>开始第一份备课设计</h2>
                <p>已内置《富饶的西沙群岛》示例课文</p>
                <button className="primary" onClick={()=>{setCreating(true);setForm(initialTask);}}>使用示例课文 →</button>
              </div>
            ) : (
              <div className="task-grid">
                {tasks.map(t=>(
                  <button className={`task-card theme-${typeKey[t.task_type]||'reading'}`} key={t.id} onClick={()=>action(()=>open(t.id))}>
                    <div className="card-top">
                      <span className={`tag t-${typeKey[t.task_type]||'reading'}`}>{t.task_type}</span>
                      <span className="meta-pill">{t.minutes} 分钟</span>
                    </div>
                    <h2>{t.title}</h2>
                    <p className="clamp-2">{t.goal}</p>
                    <div className="card-foot">
                      <span>{t.edition} · {t.volume} · {t.unit}</span>
                      <i className="arrow">→</i>
                    </div>
                  </button>
                ))}
              </div>
            )}

            <div className="journey">
              {['设目标','查依据','师审核','录反馈','促改进'].map((s,i)=>(
                <React.Fragment key={s}>
                  <div className="j-step"><em>{i+1}</em><span>{s}</span></div>
                  {i<4 && <div className="j-line"/>}
                </React.Fragment>
              ))}
            </div>
          </>}

          {tab==='tasks' && creating && <>
            <button className="back" onClick={()=>setCreating(false)}>← 返回列表</button>
            <div className="page-heading"><h1>新建教学任务</h1></div>
            <form className="panel form-panel" onSubmit={e=>{e.preventDefault();action(async()=>{const t=await api<Task>('/tasks','POST',form);await reload();await open(t.id);});}}>
              <div className="form-section-title">基础信息</div>
              <div className="form-grid">
                <Field label="课题名称"><input required maxLength={120} value={form.title} onChange={e=>taskField('title',e.target.value)}/></Field>
                <Field label="任务类型">
                  <select value={form.task_type} onChange={e=>taskField('task_type',e.target.value)}>
                    {['阅读理解','词句理解','片段表达'].map(x=><option key={x}>{x}</option>)}
                  </select>
                </Field>
                <Field label="课时（分钟）"><input required type="number" min={10} max={90} value={form.minutes} onChange={e=>taskField('minutes',Number(e.target.value))}/></Field>
                {(['edition','volume','unit'] as const).map((key,i)=>(
                  <Field label={['教材版本','册别','单元'][i]} key={key}><input required value={form[key]} onChange={e=>taskField(key,e.target.value)}/></Field>
                ))}
              </div>
              <div className="form-section-title">目标与学情</div>
              <Field label="学习目标"><textarea required minLength={2} maxLength={1000} rows={2} value={form.goal} onChange={e=>taskField('goal',e.target.value)}/></Field>
              <Field label="匿名学情与困难（勿含姓名/学号）"><textarea required minLength={2} maxLength={3000} rows={3} value={form.learning_context} onChange={e=>taskField('learning_context',e.target.value)}/></Field>
              <div className="actions"><button className="primary" disabled={busy}>保存并进入工作台 →</button></div>
            </form>
          </>}

          {tab==='tasks' && workspace && !creating && <>
            <div className="top-bar">
              <button className="back" onClick={()=>{setWorkspace(null);setCurrent('');setEdit(null);}}>← 返回列表</button>
              <div className="top-actions">
                <button className="delete-task" disabled={busy||running} onClick={()=>{if(window.confirm('删除此任务及全部方案与反馈？'))action(async()=>{await api('/tasks/'+workspace.task.id,'DELETE');setWorkspace(null);setCurrent('');await reload();});}}>删除任务</button>
                <button className="primary" disabled={busy||running} onClick={()=>action(()=>run())}><IconSpark/>{running?'生成中…':'生成新方案'}</button>
              </div>
            </div>

            <div className="task-banner">
              <div className="banner-title">
                <h1>{workspace.task.title}</h1>
                <div className="meta-chips">
                  <span className={`tag t-${typeKey[workspace.task.task_type]||'reading'}`}>{workspace.task.task_type}</span>
                  <span className="meta-pill">{workspace.task.edition} · {workspace.task.volume} · {workspace.task.unit}</span>
                  <span className="meta-pill">{workspace.task.minutes} 分钟</span>
                </div>
              </div>
              <div className="banner-meta">
                <div><b>目标</b><span>{workspace.task.goal}</span></div>
                <div><b>学情</b><span>{workspace.task.learning_context}</span></div>
              </div>
            </div>

            {workspace.runs[0]?.status==='failed' && <div className="error">{workspace.runs[0].error}</div>}
            {running && <div className="callout" role="status">正在检索资料并生成方案，请稍候…</div>}

            {!workspace.plans.length ? (
              <div className="empty">
                <div className="empty-icon">备</div>
                <h2>尚未生成备课方案</h2>
                <button disabled={busy||running} className="primary" onClick={()=>action(()=>run())}><IconSpark/>生成第一份方案</button>
              </div>
            ) : <>
              {plan && (
                <div className="workspace-grid">
                  <section className="panel lesson">
                    <div className="plan-toolbar">
                      <div className="plan-heading">
                        <h2>{plan.workflow==='lesson'?'教学活动方案':'分层教学改进'}</h2>
                        <span className={`tag status-${plan.status}`}>{label[plan.status]}</span>
                      </div>
                      <select aria-label="选择方案版本" className="version-select" value={current} onChange={e=>{setCurrent(e.target.value);setEdit(null);}}>
                        {workspace.plans.map((p,i)=>(
                          <option value={p.id} key={p.id}>
                            {p.workflow==='lesson'?'备课':'改进'} · {label[p.status]} · {p.id.slice(0,6)}{i===0?' (最新)':''}
                          </option>
                        ))}
                      </select>
                    </div>

                    {plan.errors.map(e=><div className="error" key={e}>{e}</div>)}

                    {edit ? (
                      <div className="edit-area">
                        <Field label="方案说明"><textarea rows={2} value={edit.summary} onChange={e=>setEdit({...edit,summary:e.target.value})}/></Field>
                        {edit.activities.map((a,i)=>(
                          <div className="activity-card edit-card" key={i}>
                            <div className="form-grid-2">
                              <Field label="活动名称"><input value={a.title} onChange={e=>setEdit({...edit,activities:edit.activities.map((x,j)=>j===i?{...x,title:e.target.value}:x)})}/></Field>
                              <Field label="时长（分钟）"><input type="number" min={1} max={90} value={a.minutes} onChange={e=>setEdit({...edit,activities:edit.activities.map((x,j)=>j===i?{...x,minutes:Number(e.target.value)}:x)})}/></Field>
                            </div>
                            {(['instruction','question','check'] as const).map((k,j)=>(
                              <Field key={k} label={['活动说明','教师追问','检测方式'][j]}>
                                <textarea rows={2} value={a[k]} onChange={e=>setEdit({...edit,activities:edit.activities.map((x,n)=>n===i?{...x,[k]:e.target.value}:x)})}/>
                              </Field>
                            ))}
                          </div>
                        ))}
                        <div className="actions">
                          <button className="primary" disabled={busy} onClick={()=>action(async()=>{const p=await api<Plan>('/plans/'+plan.id+'/revisions','POST',edit);await refreshPlan(p);setNotice('已保存为新版本，请重新审核。');})}>保存为新版本</button>
                          <button onClick={()=>setEdit(null)}>取消</button>
                        </div>
                      </div>
                    ) : <>
                      {plan.cover_image && !imgError ? (
                        <figure className="lesson-cover">
                          <img src={plan.cover_image.url} alt={plan.cover_image.caption} referrerPolicy="no-referrer" onError={()=>setImgError(true)}/>
                          <figcaption>
                            <div><b>{plan.cover_image.caption}</b><span>图源：{plan.cover_image.source}</span></div>
                            <button type="button" className="cover-btn" disabled={busy} onClick={()=>action(async()=>{setImgError(false);const next=imgOffset;setImgOffset(next+1);const p=await api<Plan>('/plans/'+plan.id+'/image','POST',{offset:next});await refreshPlan(p);})}><IconImage/>换一张</button>
                          </figcaption>
                        </figure>
                      ) : plan.workflow==='lesson' && (
                        <div className="cover-empty">
                          <button type="button" className="cover-add-btn" disabled={busy} onClick={()=>action(async()=>{setImgError(false);const next=imgOffset;setImgOffset(next+1);const p=await api<Plan>('/plans/'+plan.id+'/image','POST',{offset:next});await refreshPlan(p);})}><IconImage/>联网嵌入课文情境配图</button>
                        </div>
                      )}
                      <p className="summary">{plan.content.summary}</p>
                      <div className="timeline">
                        {plan.content.activities.map((a,i)=>(
                          <article className="activity-card" key={i}>
                            <div className="activity-title">
                              <span className="step">{String(i+1).padStart(2,'0')}</span>
                              <h3>{a.title}</h3>
                              <span className="time-badge">{a.minutes} min</span>
                            </div>
                            <div className="time-bar"><i style={{width:`${Math.min(100,Math.round(a.minutes/(workspace.task.minutes||40)*100))}%`}}/></div>
                            <p className="activity-desc">{a.instruction}</p>
                            <div className="activity-sub">
                              <div className="sub-box q-box"><b>教师追问</b><span>{a.question}</span></div>
                              <div className="sub-box c-box"><b>课堂检测</b><span>{a.check}</span></div>
                            </div>
                          </article>
                        ))}
                      </div>

                      {plan.content.cautions.length>0 && (
                        <details className="cautions-box">
                          <summary>教学注意事项（{plan.content.cautions.length}）</summary>
                          <ul className="cautions">{plan.content.cautions.map((c,i)=><li key={i}>{c}</li>)}</ul>
                        </details>
                      )}

                      <div className="actions">
                        <button onClick={()=>setEdit(structuredClone(plan.content))}>编辑新版本</button>
                        {plan.status==='pending' && (
                          <button className="primary" disabled={busy||plan.errors.length>0} onClick={()=>action(async()=>{const p=await api<Plan>('/plans/'+plan.id+'/approve','POST');await refreshPlan(p);setNotice('已审核通过，可导出使用。');})}><IconCheck/>确认审核通过</button>
                        )}
                        {plan.status==='approved' && <>
                          <a className="button primary" href={'/api/plans/'+plan.id+'/export'}>导出 Markdown</a>
                          <button onClick={()=>window.print()}>打印 / PDF</button>
                          <button disabled={busy} onClick={()=>action(async()=>{const p=await api<Plan>('/plans/'+plan.id+'/withdraw','POST');await refreshPlan(p);})}>撤回</button>
                        </>}
                      </div>
                    </>}
                  </section>

                  <aside className="evidence">
                    <div className="panel evidence-panel sticky-panel">
                      <div className="section-heading">
                        <h2 className="icon-title"><IconQuote/>文本依据</h2>
                        <span className="meta-pill">{plan.content.citations.length} 条</span>
                      </div>
                      {plan.content.citations.map((c,i)=>{
                        const d=plan.sources.find(d=>d.id===c.document_id);
                        return (
                          <div className="citation" key={i}>
                            <b>{d?.title}</b>
                            <blockquote>{c.quote}</blockquote>
                            <details>
                              <summary>展开完整原文</summary>
                              <p>{d?.content}</p>
                            </details>
                          </div>
                        );
                      })}
                      <div className="evidence-foot">{plan.mode==='demo'?'演示模板':'真实模型'} · 版本 #{plan.id.slice(0,6)}</div>
                    </div>
                  </aside>
                </div>
              )}

              {plan?.status==='approved' && plan.workflow==='lesson' && (
                <form className="panel feedback-panel" onSubmit={e=>{e.preventDefault();action(async()=>{const f=await api<Feedback>('/feedback','POST',{...feedback,plan_id:plan.id});await run('improvement',f.id);setNotice('反馈已保存，正在生成改进建议。');});}}>
                  <div className="section-heading"><h2>课堂反馈与改进</h2><span className="meta-pill">绑定当前版本</span></div>
                  <div className="form-grid">
                    {(['total','valid','achieved'] as const).map((k,i)=>(
                      <Field label={['检测人数','有效人数','达成人数'][i]} key={k}>
                        <input required type="number" min={k==='total'?1:0} max={100} value={feedback[k]} onChange={e=>setFeedback({...feedback,[k]:Number(e.target.value)})}/>
                      </Field>
                    ))}
                  </div>
                  <div className="form-grid-2">
                    <Field label="匿名典型回答"><textarea required minLength={2} rows={2} value={feedback.evidence} onChange={e=>setFeedback({...feedback,evidence:e.target.value})}/></Field>
                    <Field label="教师观察"><textarea required minLength={2} rows={2} value={feedback.observation} onChange={e=>setFeedback({...feedback,observation:e.target.value})}/></Field>
                  </div>
                  <button className="primary" disabled={busy||running}><IconSpark/>保存并生成改进建议</button>
                </form>
              )}

              {workspace.feedbacks.length>0 && (
                <div className="panel">
                  <div className="section-heading"><h2>历史课堂反馈</h2><span className="meta-pill">{workspace.feedbacks.length} 条</span></div>
                  {workspace.feedbacks.map(f=>(
                    <div className="feedback-record" key={f.id}>
                      <p>{f.evidence}</p>
                      <small>达成 {f.achieved} / 有效 {f.valid} / 检测 {f.total}</small>
                      <button disabled={busy||running} onClick={()=>action(()=>run('improvement',f.id))}>生成改进</button>
                    </div>
                  ))}
                </div>
              )}
            </>}
          </>}

          {tab==='knowledge' && <>
            <div className="page-heading">
              <h1>教学知识库</h1>
              <div className="search-wrap">
                <div className="search-box">
                  <IconSearch/>
                  <input placeholder="搜索年级、单元或标题…" value={query} onChange={e=>setQuery(e.target.value)}/>
                </div>
                <span className="meta-pill">{filteredDocs.length} / {docs.length}</span>
              </div>
            </div>

            <div className="filter-bar">
              {grades.map(g=>(
                <button key={g} className={gradeFilter===g?'chip active':'chip'} onClick={()=>setGradeFilter(g)}>{g}</button>
              ))}
            </div>

            <div className={user.role==='admin'?'knowledge-grid':'knowledge-grid single'}>
              <section className="doc-list">
                {filteredDocs.map(d=>(
                  <article className="panel doc-card" key={d.id}>
                    <div className="card-top">
                      <h3>{d.title}</h3>
                      <span className={`tag status-${d.status}`}>{label[d.status]}</span>
                    </div>
                    <div className="meta-chips">
                      <span className="meta-pill">{d.edition}</span>
                      <span className="meta-pill">{d.volume}</span>
                      <span className="meta-pill">{d.unit}</span>
                    </div>
                    <p className="doc-preview clamp-2">{d.content}</p>
                    <details className="doc-details">
                      <summary>查看全文与来源</summary>
                      <pre className="doc-full">{d.content}</pre>
                      <small>来源：{d.source} · {d.authorization}</small>
                    </details>
                    {d.status==='draft' && user.role==='admin' && (
                      <div className="actions">
                        <button className="primary" disabled={busy} onClick={()=>action(async()=>{await api('/knowledge/'+d.id+'/approve','POST');await reload();})}>审核通过</button>
                      </div>
                    )}
                  </article>
                ))}
              </section>

              {user.role==='admin' && (
                <form className="panel add-doc-panel sticky-panel" onSubmit={e=>{e.preventDefault();action(async()=>{await api('/knowledge','POST',doc);setDoc({...doc,title:'',content:'',source:'',authorization:''});await reload();setNotice('已保存草稿，请核对后审核。');});}}>
                  <h2>添加资料</h2>
                  <Field label="标题"><input required value={doc.title} onChange={e=>setDoc({...doc,title:e.target.value})}/></Field>
                  <div className="form-grid-3">
                    {(['edition','volume','unit'] as const).map((k,i)=>(
                      <Field key={k} label={['版本','册别','单元'][i]}><input required value={doc[k]} onChange={e=>setDoc({...doc,[k]:e.target.value})}/></Field>
                    ))}
                  </div>
                  <div className="form-grid-2">
                    <Field label="来源"><input required value={doc.source} onChange={e=>setDoc({...doc,source:e.target.value})}/></Field>
                    <Field label="授权说明"><input required value={doc.authorization} onChange={e=>setDoc({...doc,authorization:e.target.value})}/></Field>
                  </div>
                  <Field label="原文内容"><textarea required minLength={10} maxLength={10000} rows={4} value={doc.content} onChange={e=>setDoc({...doc,content:e.target.value})}/></Field>
                  <button className="primary" disabled={busy}>保存草稿</button>
                </form>
              )}
            </div>
          </>}

          <footer>
            <b>知行课伴</b>
            <span>以文为据 · 以学定教</span>
            <small>教师审核后使用</small>
          </footer>
        </div>
      </div>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
