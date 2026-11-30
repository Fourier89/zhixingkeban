# 知行课伴

小学三年级语文教师的备课与教学改进工作台。当前为本地开发首版，提供可验证的演示流程；还没有完成真实模型联调、浏览器实测或课堂试用，不能直接作为参赛成品或生产服务。

产品范围见 [PRD](PRD.md)，开发安排见 [PLAN](PLAN.md)，当前进度见 [开发状态](docs/开发状态.md)。

## 启动

需要 Python 3.11+、uv、Node.js 22.12+ 和 npm。首次安装依赖通常需要网络。

```sh
uv sync --frozen
npm ci --prefix frontend
npm run build --prefix frontend
```

在项目根目录运行：

```sh
.venv/bin/python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 。默认仅绑定本机，默认模式为演示模板，不调用外部模型。

本次开发环境已安装 `.venv` 和前端依赖、构建了前端，可直接尝试上述启动命令。当前工具环境禁止绑定端口，开发者需在自己的终端启动；此限制不影响已完成的进程内 API 测试。

演示账号：

| 账号 | 密码 | 权限 |
| --- | --- | --- |
| teacher1 | teach-demo-2026 | 教师、知识库管理员 |
| teacher2 | teach-demo-2026 | 教师，只读已审核知识库 |

演示账号是公开的本地测试凭据。不要把演示模式暴露到公网，也不要输入真实学生身份信息。

## 体验流程

1. 使用 teacher1 登录，点击“使用演示案例”，保存预填任务。
2. 点击“生成备课方案”，系统从内置自拟短文中检索资料，返回明确标注的演示模板。
3. 查看引用原文，按需要编辑并创建新版本，然后确认审核通过。
4. 导出 Markdown 或使用“打印 / PDF”。只有已审核版本可正式导出，撤回后禁止再次导出。
5. 在已审核备课版本下填写匿名课堂反馈，生成分层改进建议，再次审核。
6. 在知识库添加文字或 Markdown 原文，补齐来源与授权说明，审核后才参与生成。教材版本、册别和单元需与任务完全匹配。
7. 退出并使用 teacher2 登录，确认无法看到 teacher1 的私有教学任务。

“编辑”会创建新版本，保留历史正式版本。课堂反馈绑定具体实施版本。任务删除会同时删除关联方案、反馈和运行记录；数据库备份的保留与清理仍需部署者管理。

## 接入真实模型

复制 `.env.example` 为 `.env` 并编辑。应用不自动读取 `.env`，在终端导出变量后启动：

```sh
set -a
source .env
set +a
.venv/bin/python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

配置 `APP_MODE=live`、`MODEL_BASE_URL`、`MODEL_NAME`、`MODEL_API_KEY`、`ADMIN_USERNAME` 和至少12位的 `ADMIN_PASSWORD`。`MODEL_BASE_URL` 为包含版本前缀的 HTTPS 基础地址，适配器会追加 `/chat/completions`，要求服务支持 messages 和 JSON 输出。示例：`https://your-provider.example/v1`。

live模式必须使用**全新数据库路径**，如 `APP_DB=runtime/live.sqlite3`，防止演示账号进入真实环境。live登录Cookie要求HTTPS，因此还需要在应用前部署HTTPS反向代理并正确传递Host。不要直接用HTTP测试live网页登录。

真实模式初始知识库为空，须由管理员录入并审核资料。模型配置错误或请求失败时会明确失败，不会自动切换成演示模板。供应商数据处理条件、费用预算、生成质量和内容审核策略均需联调确认。当前支持网络错误及服务端错误最多一次重试，并进行结构、引用片段和课时校验；整体耗时预算与自动结构修复仍待完善。

## 知识库与向量检索配置

资料经管理员审核并成功建立索引后才参与检索。当前使用SQLite保存分块向量，由Python计算余弦相似度；没有接入专用向量数据库或数据库侧近邻索引。

有两种运行方式：

- 本地方式：`EMBEDDING_BASE_URL`、`EMBEDDING_MODEL`、`EMBEDDING_API_KEY`全部留空。默认使用384维字符哈希向量，不消耗模型额度；这是词面检索基线。可与真实生成模型同时使用。
- 远程语义嵌入：配置`EMBEDDING_BASE_URL`（HTTPS基础地址，包含版本前缀）和`EMBEDDING_MODEL`，请求会追加`/embeddings`。设置独立的`EMBEDDING_API_KEY`；若与生成服务共用密钥，可留空沿用`MODEL_API_KEY`。

只配置`MODEL_API_KEY`不会开启远程嵌入。填写任一嵌入配置后，必须补齐有效地址、模型与密钥；配置不完整会明确报错。不要将完整的`/embeddings`接口路径填入基础地址。

启动或检索时，系统检查资料内容、嵌入地址、模型名及本地维度；变更后重建相应资料索引。远程嵌入会产生服务调用和费用；同名模型在供应商侧更新时，应备份数据库后清理其索引状态并重建，当前不能自动识别这种变化。部署前先备份`APP_DB`指定的SQLite数据库；首次启动会将旧索引迁移到结构版本2。

索引失败时保留原审核状态和原索引。审核/检索接口返回可读的503提示，不向客户端暴露服务响应或密钥。管理员登录后可通过`GET /api/knowledge/index-status`检查模型、维度和分块数量。真实生成只接收召回片段；引文必须出自该片段，全文快照保留用于教师追溯。

## 开发与验证

后端运行于8000端口时，可另开终端启用前端开发服务器：

```sh
npm run dev --prefix frontend
```

Vite将API请求代理到后端。实际开发地址以终端输出为准。所有写API需要 `X-Requested-With: zhixing-workbench`，并拒绝跨站Origin；浏览器客户端已配置。

```sh
.venv/bin/python -m pytest -q
npm run build --prefix frontend
```

测试采用临时SQLite数据库、演示模板及模拟HTTP响应，不消耗模型额度；真实生成质量由 [评测说明](evals/README.md) 中的教师评议补充。前端构建检查TypeScript类型。

API文档：后端启动后的 `/docs`。运行数据库默认位于 `runtime/app.sqlite3`，已加入忽略清单。模型密钥只在服务端读取。

《富饶的西沙群岛》完整流程回归可执行：

```sh
.venv/bin/python scripts/run_xisha_smoke.py
```

该脚本从项目内的原始教案docx提取教学活动，用隔离临时数据库验证资料审核、向量检索、备课审核、导出及反馈改进，结果保存到`runtime/xisha_smoke_result.json`。使用固定演示模板，不调用真实模型；模拟课堂反馈仅用于流程测试，不是课堂试用证据。
