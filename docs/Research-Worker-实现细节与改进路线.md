# Research Worker 实现细节与改进路线

## 1. 项目总览

Research Worker 是一个“证据驱动的调研报告自动生成系统”。用户输入调研主题、调研目标和重点问题后，系统会自动规划检索式、搜索网页、抓取并清洗内容、筛选可用证据、撰写报告、审核覆盖质量，并在前端展示进度、报告正文和引用映射。

项目当前处于 MVP 阶段，核心目标不是做一个开放式聊天机器人，而是做一个可演示、可追踪、可导出的调研工作流。它重点解决三个问题：

1. 调研过程不可见：传统一次性 LLM 生成很难知道它检索了什么、执行到哪里、为什么失败。项目通过工作流阶段、状态快照、SSE 事件和 agent trace 让过程可观察。
2. 报告缺少证据链：系统先收集、清洗和批准来源，再生成报告，并单独维护 `citation_map`，让正文和证据映射分离。
3. 长任务不稳定：搜索、抓取、LLM 调用都可能失败或超时。项目通过持久化状态、可恢复 workflow、明确错误信息和 deterministic fallback 提高演示可靠性。

当前已经覆盖的能力包括：

- 研究任务创建、历史列表、删除和失败后继续执行。
- Tavily 搜索、网页抓取、文本清洗、来源排序和证据集构建。
- Planner / Researcher / Writer / Reviewer 四角色图工作流。
- 报告预览、引用卡片、Markdown 导出、Word 导出、PPT 导出。
- Word/PPT 模板上传，其中 Word 模板可作为写作和导出格式要求。
- 中文/英文全局语言选择，语言会影响新任务的流程文案、prompt 和 fallback 报告。
- 用户注册、登录、退出，以及基于当前用户的任务归属和历史隔离。
- SSE 优先的实时进度更新，轮询作为前端兜底。

当前刻意不做的能力包括多人协作、私有文档知识库、生产级任务队列和复杂权限控制。

## 2. 技术栈与选型原因

### 前端

前端使用 React、TypeScript 和 Vite。

- React 适合当前这种状态驱动的单页应用：任务列表、任务详情、报告预览、引用卡片、导出面板都可以按组件拆分。
- TypeScript 用于固定后端 API 返回结构，降低字段名变化带来的运行时错误。
- Vite 启动快、配置轻，适合 MVP 阶段快速迭代。
- Tailwind CSS 在依赖中存在，但当前主要视觉由 `frontend/src/index.css` 和组件 class 控制，整体是黑色研究控制台风格，而不是传统后台表格页。

前端不是简单表单页，而是一个小型任务控制台：

- 首页负责提交调研任务、切换语言、展示历史任务。
- 任务页负责连接 SSE、展示 workflow timeline、trace、来源概览、报告和导出入口。
- 报告页将正文预览、引用映射和导出操作拆成 tab，避免把所有信息堆在一个长页面里。

### 后端

后端使用 FastAPI、Pydantic、SQLAlchemy 和 SQLite。

- FastAPI 适合 API-first 架构，路由、依赖注入、响应模型和 SSE 都比较直接。
- Pydantic 用于请求和响应校验，保证前后端 contract 清晰。
- SQLAlchemy 负责 ORM 和数据库连接，当前数据模型较少，用 ORM 能保持开发速度。
- SQLite 是 MVP 的权威数据库，部署门槛低，便于本地演示和调试。

后端分层遵循“路由薄、服务厚”的设计：

- `routes/` 只处理 HTTP、参数、错误码和响应。
- `services/` 负责业务逻辑，例如任务、工作流、报告、搜索、导出、模板、状态缓存。
- `graph/` 负责多角色调研流程编排。
- `providers/` 负责隔离 LLM provider 的差异。
- `models/` 是数据库表结构。
- `schemas/` 是 API 输入输出结构。

### 工作流

工作流使用 LangGraph 的 `StateGraph` 承载阶段编排，并用项目自己的 `PlannerAgent`、`ResearcherAgent`、`WriterAgent`、`ReviewerAgent` 执行每个阶段。

项目依赖中包含 LangChain、LangGraph 和 DeepAgents；当前实际执行路径是 FastAPI 单体内的 LangGraph 状态图。这样做的原因是：

- 比纯函数流水线更容易表达“审核不通过 -> 重新规划 -> 重新搜索”的回路。
- 比开放式多 agent 聊天更可控，每个阶段都有固定输入输出和进度百分比。
- 适合把 workflow state 持久化到 SQLite，支持失败后从中断阶段恢复。

### 搜索、记忆与生成

搜索使用 Tavily，网页抓取使用 `httpx`，证据记忆使用 ChromaDB。

- Tavily 适合快速获得网页搜索结果，不需要自己维护搜索引擎。
- 页面抓取和清洗让系统不只依赖搜索摘要，而能拿到更长的网页证据。
- ChromaDB 用于按 job 存储 approved evidence chunks，并在 Writer 阶段按章节检索证据包。
- 当前 ChromaDB 检索仍偏轻量，主要是 chunk 持久化和章节级证据召回，不是完整生产级 RAG。

LLM provider 默认走 Alibaba Bailian 的 OpenAI-compatible 接口，也支持显式 `openai_compatible`。如果没有配置 `RAG_APP_LLM_API_KEY` 和 `RAG_APP_LLM_MODEL_NAME`，系统不会直接崩溃，而是生成 deterministic fallback markdown。这个设计保证了本地演示时即使没有 LLM，也能跑通完整流程。

### 状态缓存与实时通信

Redis 是可选组件，当前用于：

- 缓存 job status snapshot。
- 缓冲 SSE runtime events。
- 提供 run lock，避免同一 job 被多个 worker 同时执行。

SQLite 仍然是权威数据源。Redis 不可用时，系统会回退到 SQLite 重建状态。这是 MVP 阶段的保守选择：提升实时体验，但不把正确性依赖放到可选服务上。

## 3. 架构设计思想

### 3.1 API-first 单体架构

项目当前是一个 FastAPI 单体应用，而不是拆成多个微服务。原因是 MVP 更需要快速闭环和低部署复杂度。

```text
Frontend React/Vite
        |
        | HTTP / SSE
        v
FastAPI routes
        |
        v
Services layer
        |
        +--> Graph workflow
        +--> Search / fetch / memory
        +--> Report / export / template
        +--> Provider adapters
        |
        v
SQLite + optional Redis + ChromaDB
```

这个结构的优点是：

- 调试路径短，前后端边界清晰。
- 数据一致性简单，SQLite 可以作为单一事实来源。
- 未来可以把长任务执行器、Redis 队列、Chroma 检索服务拆出去，而不影响 API contract。

### 3.2 状态优先，而不是对话优先

Research Worker 的核心不是聊天，而是 job state。

`Job.workflow_payload` 保存了 workflow 的中间状态，包括：

- 输出语言。
- 当前 plan version 和 review iteration。
- 查询历史和 query clusters。
- candidate / approved source ids。
- 报告 id、drafting mode、review summary。
- agent trace、coverage gaps、pending action。

这使得任务失败后可以重新读取状态，并从当前阶段继续执行，而不是从头开始。

### 3.3 证据优先生成

报告不是直接由 LLM 根据用户输入生成，而是经过：

1. 规划检索式。
2. 搜索候选来源。
3. 抓取网页正文。
4. 清洗和排序来源。
5. 选出 approved evidence。
6. Writer 只基于 approved evidence 撰写。
7. Reviewer 审核覆盖质量。

正文中仍可以保留 `[S1]` 这样的行内标签，但引用源列表不堆在正文末尾。来源细节通过 `citation_map` 和前端“引用”页签单独展示。这样正文更干净，证据链也更结构化。

### 3.4 可降级能力

外部依赖越多，演示越容易失败。因此项目做了多处降级：

- 没有 LLM 配置时，使用 deterministic fallback 报告。
- Redis 不可用时，从 SQLite 读取状态。
- SSE 不可用时，前端轮询 status。
- Provider 请求超时或返回非 JSON 时，错误信息会带具体排查建议。

## 4. 核心流程详解

### 4.1 创建任务

前端提交字段：

- `topic`
- `goal`
- `focus_points`
- `output_language`
- 可选模板文件名和 base64 内容

后端 `POST /api/jobs` 调用 `JobService.create_job()`：

1. 保存可选模板到 `data/uploads/`。
2. 创建 `Job` 记录，初始状态为 queued/running。
3. 调用 `WorkflowService.bootstrap_research_workflow()` 初始化 payload。
4. 通过后台线程或 inline 模式启动 workflow。
5. 返回 job id、status URL、API URL 和 frontend path。

### 4.2 Workflow 阶段

工作流阶段定义在 `app/graph/state.py`，实际图编排在 `app/graph/builder.py`。

阶段顺序如下：

1. `intake_normalize`：Planner 清洗 topic、goal、focus points，生成结构化上下文。
2. `plan_research`：Planner 生成检索计划和 query clusters。
3. `run_research`：Researcher 调用 Tavily，创建或更新 candidate sources。
4. `build_evidence_set`：Researcher 抓取网页、清洗文本、排序来源、批准证据，并写入 ChromaDB。
5. `draft_sections`：Writer 基于 approved sources、章节证据包和模板要求撰写报告。
6. `review_and_audit`：Reviewer 检查来源数量、域名多样性和 citation coverage。
7. `replan_if_needed`：如果 Reviewer 发现 coverage gaps，Planner 生成补充检索式。
8. `finalize_report`：Reviewer 定稿，任务进入 succeeded 或 completed_with_warnings。

`review_and_audit` 后有条件分支：

```text
review approved        -> finalize_report
review needs evidence  -> replan_if_needed -> run_research
```

重规划次数由 `MAX_REVIEW_REPLANS` 限制，避免无限循环。

### 4.3 搜索与证据处理

搜索由 `TavilySearchService` 负责。它将每个 query 转成若干 `TavilySearchHit`，再落库为 `Source`。

每个 Source 记录包含：

- query、title、url、domain、snippet。
- cleaned_text、http_status、error_message。
- status、rank、relevance_score。

页面抓取由 `PageFetchService` 负责，主要目标是获取可读文本。如果抓取失败，source 会进入 failed 状态；如果成功，会进入 cleaned/ranked 状态。

证据排序逻辑当前比较务实：

- Tavily relevance score 越高越靠前。
- cleaned text 字数越多越靠前。
- rank 越小越靠前。

最终选出前若干 approved sources，用于报告生成和 citation map。

### 4.4 报告生成

报告生成由 `ReportService` 负责。

它做三类事情：

1. 生成 outline 和 planning markdown。
2. 调用 provider 或 fallback 生成正式 markdown。
3. 构建 `citation_map`，把章节映射到 evidence items。

如果 LLM provider 已配置：

- 使用 OpenAI-compatible chat completions。
- system prompt 固定咨询级市场研究报告质量要求。
- user prompt 包含 topic、goal、focus points、outline、queries、source pack、section evidence packets 和模板要求。

如果 provider 未配置：

- 使用 deterministic fallback。
- 生成稳定的市场研究框架内容。
- 仍然保留 citation map 和来源标签。

报告正文目前不会在末尾追加来源列表。来源显示由 `citation_map` 和前端引用卡片承担。

### 4.5 模板与格式要求

模板处理由 `TemplateService` 和导出服务协作完成。

支持的 Word 报告模板类型：

- `.docx`
- `.md`
- `.txt`

模板有两种使用时机：

1. 创建任务时上传：模板被解析为格式要求，Writer 在撰写阶段参考其章节结构和写作约束。
2. 最终 Word 导出时上传：后端先按模板要求重组导出用 markdown，再生成 docx。

`.docx` 模板支持两种模式：

- 有占位符：填充 `{{research_report}}`、`{{report_title}}`、`{{report_summary}}`、`{{sources}}` 等。
- 无占位符：作为样式/格式来源，保留样式和节设置，用生成报告替换模板正文。

模板要求本身不会作为正文内容输出，也不会作为 Word 附录输出。

### 4.6 导出

当前有三类导出：

- Markdown：`GET /api/jobs/{job_id}/report.md`
- Word：`GET /api/jobs/{job_id}/report.docx` 或 `POST /api/jobs/{job_id}/report.docx`
- PPT：`POST /api/jobs/{job_id}/presentation` 后再 `GET /api/jobs/{job_id}/presentation.pptx`

Word 导出使用 Python 标准库直接构造最小可打开的 docx package。这样避免引入更重的 Word 依赖，但也意味着复杂 Word 布局语义支持有限。

PPT 导出使用 `python-pptx`。如果有 LLM，会尝试生成 JSON slide spec；如果没有或 provider 输出不可用，就走 deterministic deck。PPT 模板有占位符则填充，无占位符则作为基础版式/主题参考。

### 4.7 前端实时更新

前端在任务页主要做三件事：

1. 拉取 job detail。
2. 连接 `GET /api/jobs/{job_id}/events` 监听 SSE。
3. 根据状态决定是否拉取 report 和 trace。

如果 SSE 不可用，前端会继续使用 status polling。任务数据会写入本地缓存，用于历史记录兜底。

## 5. 后端模块说明

### `app/main.py`

FastAPI 应用入口：

- 初始化 Settings。
- lifespan 中调用 `init_db()`。
- 配置 CORS。
- 挂载 `/api` 路由。

### `app/config.py`

集中管理环境变量。所有环境变量使用 `RAG_APP_` 前缀。

关键配置包括：

- database、Redis、data/export/upload/chroma 目录。
- frontend dev URL 和 CORS origins。
- workflow run mode。
- LLM provider、base URL、API key、model name、timeout/retry。
- Tavily API key。
- 允许上传的模板扩展名。
- auth session TTL 和 Cookie 安全开关。

文档只描述配置项，不记录真实 `.env` 值。

### `app/db.py`

负责：

- SQLAlchemy Base。
- 创建存储目录。
- 初始化数据库表。
- 创建 session。

SQLite 默认数据库在 `data/app.db`。

### `app/models/`

核心表有五张：

- `User`：登录账号、显示名称和密码哈希。
- `AuthSession`：登录 session 的 token hash、过期时间和最近访问时间。
- `Job`：任务、进度、状态、模板信息、workflow payload。
- `Source`：搜索和抓取到的网页来源。
- `Report`：报告正文、outline、citation map、source count。

### `app/schemas/`

定义 API contract。例如：

- `CreateJobRequest`
- `JobDetailResponse`
- `JobStatusResponse`
- `ReportRead`
- `PresentationExportRead`

这些 schema 是前端 TypeScript 类型的基础。

### `app/routes/api_jobs.py`

当前所有 job 相关 API 都在这里：

- 创建、列表、删除、继续执行。
- 获取详情、状态、SSE events、trace、报告。
- 下载 Markdown / Word。
- 生成和下载 PPT。

路由层只做 HTTP 语义和错误码转换，业务逻辑委托给 service。

### `app/services/`

重要服务：

- `JobService`：创建任务、历史列表、删除、恢复、构造响应。
- `WorkflowService`：workflow 状态、后台线程、状态快照、错误处理、SSE 缓存。
- `ReportService`：outline、报告生成、citation map、模板要求适配、正文清理。
- `TavilySearchService`：搜索 provider。
- `PageFetchService`：网页抓取和文本清洗。
- `EvidenceMemoryService`：ChromaDB chunk indexing 和 section retrieval。
- `StatusCacheService`：Redis 状态缓存、事件缓冲、run lock。
- `TemplateService`：模板保存、校验、文本抽取。
- `DocumentExportService`：Markdown 到 docx package。
- `PresentationService`：报告到 PPTX。

### `app/graph/`

工作流相关：

- `state.py` 定义 workflow state 和阶段。
- `builder.py` 构建 LangGraph 状态图。
- `runtime.py` 执行完整 workflow 和 resume workflow。
- `roles.py` 实现 Planner、Researcher、Writer、Reviewer。
- `workflow_text.py` 提供中英文流程文案。

### `app/providers/`

LLM provider 适配层：

- `base.py` 定义 provider config、接口和异常。
- `factory.py` 根据 Settings 生成 provider config。
- `openai_compatible.py` 实现 chat completions 调用、timeout、retry、错误解析。

当前 Bailian 被映射为 OpenAI-compatible endpoint。

## 6. 前端模块说明

### `frontend/src/App.tsx`

前端总控组件，负责：

- 路由状态：home 和 `/jobs/:id`。
- 表单状态。
- 全局语言状态。
- 近期任务合并：后端历史 + localStorage 缓存。
- 创建、删除、继续任务。
- 连接 SSE、轮询 status、拉取 report、拉取 trace。

### `frontend/src/lib/api.ts`

封装所有后端调用：

- jobs CRUD。
- status / events / trace。
- report preview 和下载 URL。
- Word 模板上传导出。
- PPT 生成和下载。

### `frontend/src/lib/types.ts`

定义前端 API 类型，保证组件之间使用同一套结构。

### `frontend/src/lib/i18n.ts`

管理中文/英文 UI 文案，包括状态、阶段、按钮、表单、报告和导出区域。

### `frontend/src/lib/storage.ts`

管理浏览器本地缓存：

- 输出语言。
- 任务草稿和历史兜底数据。

### 主要组件

- `ResearchForm`：任务创建表单。
- `RecentJobsPanel`：历史任务、分页、删除、继续执行。
- `WorkflowTimeline`：阶段进度和当前状态。
- `ResearchReport`：报告预览、引用卡片、Markdown/Word 导出。
- `PresentationExportPanel`：PPT 生成和模板上传。
- `SignalField`：首页背景动画。

## 7. 当前解决的问题

### 7.1 调研过程可见

任务不再是一个黑盒请求。用户可以看到：

- 当前阶段。
- 当前 agent role。
- progress percent。
- decision summary。
- pending action。
- trace。
- source count、failed source count。

### 7.2 报告有来源依据

项目把来源证据作为一等数据：

- Source 单独落库。
- Report 单独保存 citation map。
- 前端引用 tab 展示 section -> evidence items。
- 正文不再堆来源列表，避免阅读体验变差。

### 7.3 长任务可以恢复

失败或中断后可以调用 `POST /api/jobs/{job_id}/resume`。

恢复逻辑不会从头重跑，而是根据 `current_stage` 和持久化 payload 继续执行后续阶段。

### 7.4 外部依赖失败更可诊断

Tavily、LLM provider、Redis 都可能失败。当前系统会：

- 把 provider 错误转成更明确的用户可见错误。
- 给出 API key、model、base URL、timeout 等排查方向。
- Redis 失败不影响 SQLite 权威状态。

### 7.5 模板不再是伪需求

模板现在不仅是导出外壳，还会作为格式要求影响：

- Writer 的报告结构。
- 最终 Word 导出的内容重组。

同时模板原文不会被输出到报告正文里。

## 8. 为什么这样设计

### 为什么选择 FastAPI 单体

当前目标是 MVP 演示和快速迭代。FastAPI 单体能减少服务拆分、部署、消息队列和跨服务事务的成本。等任务量和并发需求明确后，再把 workflow runtime 拆成独立 worker 更合理。

### 为什么选择 SQLite 做权威库

SQLite 足够支撑本地和小规模演示，部署简单，不需要额外数据库服务。由于 Redis 和 ChromaDB 都是辅助组件，SQLite 作为权威状态可以让系统在依赖缺失时仍能恢复。

### 为什么不是直接让 LLM 一次性生成报告

一次性生成速度快，但很难保证证据来源、过程可见和失败可恢复。当前设计把报告生成拆成搜索、证据、写作、审核，让每个阶段都有状态和数据产物。

### 为什么正文和引用映射分离

调研报告的正文需要可读性，引用源需要可审计性。把完整来源列表放在正文末尾会让文档变重，也会和导出模板冲突。当前做法是正文保留必要标签，来源详情通过引用卡片和 `citation_map` 展示。

### 为什么保留 fallback 报告

LLM provider 配置、网络和配额都不稳定。fallback 能保证端到端流程和前端体验可演示，也方便写稳定的自动化测试。

## 9. 下一步改进建议

### 9.1 运行时硬化

当前后台线程适合本地 MVP，但不适合作为生产任务系统。下一步可以：

- 引入真正的任务队列，例如 Redis Queue、Celery 或 Dramatiq。
- 将 workflow worker 从 FastAPI 请求进程拆出。
- 给任务增加 owner token、heartbeat、retry policy 和 dead-letter 状态。

### 9.2 Redis 从缓存升级为运行时控制层

Redis 现在主要做 snapshot、event buffer 和 run lock。后续可以承担：

- job queue。
- resume queue。
- SSE fan-out。
- worker heartbeat。
- 并发控制。

但 SQLite 仍应保留为权威状态，避免 Redis 数据丢失导致任务不可恢复。

### 9.3 证据检索升级

ChromaDB 当前还不是完整语义检索方案。可以改进：

- 引入 embedding provider。
- 对 source chunks 做 semantic search。
- 对重复来源、重复段落和低质量网页做去重。
- 在 Reviewer 阶段用 evidence strength 判断是否需要补充调研。

### 9.4 引用精度提升

当前 citation map 是章节级。更高质量的报告需要：

- 段落级证据映射。
- 句子级 claim -> source 映射。
- 对每个关键数字、结论、风险和建议绑定来源。
- 在前端支持点击正文标签后定位证据卡片。

### 9.5 导出质量提升

Word/PPT 模板目前能用，但对复杂模板语义理解有限。下一步可以：

- 更稳定地识别 Word 标题样式、表格、页眉页脚和占位符。
- 支持用户配置模板字段映射。
- PPT 按模板 layout 和 placeholder 类型生成更自然的页面。
- 将导出文件持久化到 `data/exports/` 并在历史任务中复用。

### 9.6 产品化能力

目前已经有第一版账号登录和任务归属，但仍是 MVP 级能力。后续可以：

- 用户资料管理、密码重置和会话管理。
- 更严格的私有历史记录迁移策略，处理旧的未归属任务。
- 导出文件权限控制和下载审计。
- 多报告管理和归档。
- 任务标签、搜索和筛选。

### 9.7 可观测性

建议结构化记录：

- 每阶段耗时。
- Tavily 查询数量和结果数量。
- 抓取成功率。
- provider 请求耗时、token、错误类型。
- review coverage gaps。
- 导出成功率。

这些指标可以帮助判断系统瓶颈是在搜索、抓取、LLM 还是导出。

### 9.8 前端体验与测试

前端已经有完整视觉重设计，但仍可以继续加强：

- 移动端长报告阅读体验。
- 错误恢复和重试按钮。
- 空状态和部分成功状态。
- 浏览器端 E2E 测试，例如 Playwright。
- 对 SSE 断线和轮询 fallback 的可视化提示。

## 10. 当前验证方式

后端主要通过 pytest 覆盖 API contract 和业务行为：

```bash
D:\applications\miniconda\envs\agent\python.exe -m pytest app\tests -q
```

前端通过 TypeScript 和 Vite build 验证：

```bash
cd frontend
npm run build
```

本项目当前更重视 contract 测试，因为 FastAPI schema、状态机和导出接口是最容易产生回归的地方。

## 11. 总结

Research Worker 当前是一个以“证据链”和“可观察工作流”为核心的调研报告 MVP。它不是简单包装 LLM，而是把调研拆成一组可持久化、可恢复、可审计的阶段。

当前架构的主要优点是：

- 单体简单，适合 MVP。
- 分层清晰，后续可拆分。
- 任务状态完整，便于恢复和调试。
- 报告生成受证据和模板约束，不是纯自由生成。
- 前端能展示从任务创建到导出的完整闭环。

主要短板也很明确：

- 后台线程不是生产级任务系统。
- ChromaDB 检索还偏轻量。
- citation map 仍是章节级。
- Word/PPT 模板语义理解还不够深。
- 用户系统仍是基础版，缺少密码重置、角色权限和导出审计。
- 长期任务管理仍不完整。

下一阶段建议优先做运行时硬化和证据质量提升。前者决定系统能不能稳定跑长任务，后者决定生成报告能不能真正可信。
