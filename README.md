# 知行课伴

**以文为据，以学定教。** 面向一线小学语文教师的“有据备课—教师审核—课堂反馈—分层改进”闭环教学智能体工作台。

- 详细操作指南与评委演示剧本：[操作说明书（参赛版）](docs/操作说明书.md)
- 产品范围与设计：[PRD](PRD.md) · 开发安排：[PLAN](PLAN.md) · 当前进度：[开发状态](docs/开发状态.md)
- 小学 1–6 年级语文课标与教材知识库：[knowledge/kebiao/README.md](knowledge/kebiao/README.md)

---

## 界面展示

| 教师工作台主页（指标看板 · 色带任务卡 · 五步闭环） | 真实 AI 备课方案与自动联网课文配图（含原文依据） |
| :---: | :---: |
| ![我的教学任务主页](docs/assets/02-tasks.png) | ![备课方案与课文实景配图](docs/assets/03-lesson-plan.png) |

| 智能联网搜索并一键切换课文情境配图 | 教学活动时间轴与展开完整教材原文溯源 |
| :---: | :---: |
| ![联网搜索与切换课文配图](docs/assets/07-lesson-image-search.png) | ![教学活动与原文溯源](docs/assets/06-evidence-detail.png) |

| 小学 1–6 年级教学知识库（年级胶囊筛选 · 96 单元） | 新建教学任务（内置《富饶的西沙群岛》示例） |
| :---: | :---: |
| ![教学知识库管理](docs/assets/04-knowledge.png) | ![新建教学任务](docs/assets/05-create-task.png) |

| 教师工作台登录页 |
| :---: |
| ![登录页面](docs/assets/01-login.png) |

---

## 核心特性

- **受控教学工作流**：构建“设目标 → 查依据 → 师审核 → 录反馈 → 促改进”五步完整闭环，明确智能体为教学助教，教师保留最终教学决策权。
- **有据可查、抑制幻觉**：内置统编版小学 1–6 年级语文 12 册、96 个单元结构化知识库（支持启动时通过 `AUTO_SEED_KNOWLEDGE=1` 自动导入并建索引）；所有备课建议均关联已审核资料片段，支持同屏展开核对完整原文与页码。
- **严格版本审核与规范导出**：支持“编辑新版本”保留历史记录；仅已审核版本允许导出 Markdown 或打印/PDF，撤回后立即禁止再次导出。
- **教育伦理与隐私保护**：内置匿名学情与隐私校验，禁止学生标签化评价；支持多账号权限隔离。
- **双模式运行**：支持离线本地演示模式（`demo`）与接入真实大模型模式（`live`）。

---

## 快速启动

需要 Python 3.11+、uv、Node.js 22.12+ 和 npm：

```sh
uv sync --frozen
npm ci --prefix frontend
npm run build --prefix frontend
```

### 1. 本地演示模式（默认，无需 API 密钥）

```sh
.venv/bin/python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000`：

| 账号 | 密码 | 权限 |
| --- | --- | --- |
| `teacher1` | `teach-demo-2026` | 教师、知识库管理员 |
| `teacher2` | `teach-demo-2026` | 教师，只读已审核知识库 |

### 2. 接入真实大模型（Live 模式）

复制 `.env.example` 为 `.env`（`.env` 已在 `.gitignore` 中忽略，请勿提交密钥），配置 `APP_MODE=live`、`APP_DB=runtime/live.sqlite3`、`MODEL_BASE_URL`、`MODEL_NAME`、`MODEL_API_KEY`、`ADMIN_USERNAME`、`ADMIN_PASSWORD`（至少 12 位）以及 `AUTO_SEED_KNOWLEDGE=1`（启动时自动导入全部小学 1–6 年级语文知识库），然后加载环境变量启动：

```sh
set -a && source .env && set +a
.venv/bin/python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

---

## 开发与测试

```sh
.venv/bin/python -m pytest -q
npm run build --prefix frontend
```

完整流程回归脚本：

```sh
.venv/bin/python scripts/run_xisha_smoke.py
```
