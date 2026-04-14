# Technical Design Document: 领域调研报告打工人 MVP

## Overview

本文定义 `领域调研报告打工人` MVP 的 **HOW**。

当前选型的目标是：在两周内，以 **React + TypeScript 前端**、**FastAPI + Python 后端**、**LangChain / LangGraph + DeepAgent 工作流** 的方式，交付一个可演示、可解释、可扩展的 Web 调研 Agent。系统必须支持：调研输入、联网搜索、资料清洗、结构化写作、引用映射、进度展示和 Markdown 导出。

---

## Recommended Approach

### 最适合当前阶段的路径：React Frontend + FastAPI API + Workflow Graph

**主推荐：**
- **Frontend**：React + TypeScript + HTML + Tailwind CSS
- **Backend**：FastAPI + Python
- **Workflow / Agent 编排**：LangChain / LangGraph + DeepAgent
- **Database**：SQLite for MVP，辅以 Redis 与 ChromaDB
- **LLM Provider**：用户后续填写 `RAG_APP_LLM_BASE_URL` 和 `RAG_APP_LLM_API_KEY`
- **Search**：Tavily API + 页面抓取 / 清洗
- **Progress Updates**：SSE 优先，轮询兜底
- **Deployment**：本地优先 + Cloudflare Tunnel 演示；后续可拆分前后端部署

### 为什么这是最优解

1. **前后端职责更清晰**
   React 负责交互与展示，FastAPI 负责 API、状态和业务逻辑，边界更稳定。

2. **更适合扩展 UI**
   后续如果要增加报告视图、引用卡片、历史任务、过滤器和更多交互，React 比模板渲染更合适。

3. **更适合 Agent 工作流**
   LangChain / LangGraph / DeepAgent 负责调研链路，不把复杂度塞到前端。

4. **仍然保持低成本**
   SQLite、Redis、ChromaDB、Tavily 免费额度、本地运行和 Cloudflare Tunnel 仍然能把 MVP 成本压低。

5. **LLM 配置更安全**
   URL 和 API key 直接留占位符，等用户填写后再接入，不把凭据写死在文档或代码里。

---

## Major Decisions with Alternatives

### 1) Frontend 方案

| 方案 | Pros | Cons | 是否推荐 |
|---|---|---|---|
| **React + TypeScript + Tailwind** | 组件化强，前后端边界清楚，适合持续扩展 | 初始脚手架略多 | **推荐** |
| Vue + TypeScript | 上手也快 | 与当前团队/文档方向不一致 | 备选 |
| 服务器模板渲染 | 简单 | 不适合作为新选型的主前端方向 | 不推荐 |

**结论**：  
MVP 前端采用 **React + TypeScript + Tailwind CSS**。

### 2) Workflow / Agent 编排

| 方案 | Pros | Cons | 是否推荐 |
|---|---|---|---|
| **LangChain / LangGraph + DeepAgent** | 适合状态流、阶段化执行、失败恢复、工具编排 | 需要规范状态与节点边界 | **推荐** |
| 纯 Python orchestration | 最轻 | 可视化与可扩展性弱 | 备选 |
| 多 Agent 自由协作 | 听起来高级 | 两周内极易失控 | 不推荐 |

**结论**：  
MVP 使用 **可控 workflow graph**，不要做完全自治的多 Agent。

### 3) 数据库

| 方案 | Pros | Cons | 是否推荐 |
|---|---|---|---|
| **SQLite + Redis + ChromaDB** | MVP 足够、成本低、可缓存与可检索 | 需要明确职责划分 | **推荐 MVP** |
| PostgreSQL + Redis + 向量库 | 更标准 | 额外部署复杂度更高 | 后续升级 |

**结论**：  
MVP 主存储使用 **SQLite**，缓存/轻状态用 **Redis**，向量检索用 **ChromaDB**。

### 4) 搜索方案

| 方案 | Pros | Cons | 是否推荐 |
|---|---|---|---|
| **Tavily API + fetch/clean pipeline** | 面向 research 场景，结构化，易控 | 受配额限制 | **推荐** |
| 浏览器自动化抓搜索页 | 可控 | 维护成本高 | 不推荐 |

**结论**：  
MVP 用 **Tavily 负责搜索发现**，再自行抓取正文并清洗。

### 5) LLM 方案

| 方案 | Pros | Cons | 是否推荐 |
|---|---|---|---|
| **用户提供 URL / API key + provider adapter** | 安全、灵活、可切换 | 需要先填配置 | **推荐** |
| 固定写死某一家 API | 上手快 | 风险高，不利于切换 | 不推荐 |

**结论**：  
以 `RAG_APP_LLM_BASE_URL` 与 `RAG_APP_LLM_API_KEY` 作为占位配置，通过 provider adapter 接入。

### 6) 实时更新

| 方案 | Pros | Cons | 是否推荐 |
|---|---|---|---|
| **SSE** | 简单，适合单向进度 | 双向能力弱 | **推荐** |
| 轮询 | 最简单 | 体验稍弱 | 兜底 |

**结论**：  
调研进行中页面使用 **SSE**，失败时退化到轮询。

---

## Recommended Tech Stack

### Frontend
- React
- TypeScript
- HTML
- Tailwind CSS

### Backend
- FastAPI
- Python
- Pydantic / Pydantic Settings
- SQLAlchemy 或 SQLModel
- Uvicorn

### Workflow / Agent
- LangChain
- LangGraph
- DeepAgent
- 自定义工具层：search / fetch / clean / outline / section_generate / citation_map / export

### Database
- SQLite（MVP）
- Redis
- ChromaDB

### Search & Retrieval
- Tavily Search
- `httpx` 抓取页面
- `trafilatura` 或 `readability-lxml` 做正文清洗
- 站点白名单 / 黑名单策略

### LLM
- 通过 `RAG_APP_LLM_BASE_URL` 和 `RAG_APP_LLM_API_KEY` 接入
- provider adapter 统一封装

### Export
- Markdown 必做
- PDF 高级排版留到后续

### Deployment
- **推荐 MVP**：本地运行 + Cloudflare Tunnel 演示
- **可选**：前端单独部署，后端继续本地或云迁移

### Logging / Observability
- 标准 logging
- 本地 job event log
- 必要时再接更完整的观测工具

### Testing
- `pytest`
- `httpx` test client
- 后续可加入少量 Playwright 手测脚本

---

## Simplified Architecture

```text
React Frontend
  -> Call FastAPI API
  -> Render intake / status / report pages
FastAPI Backend
  -> Create Research Job
  -> Persist Job + User Input
  -> Start LangChain / LangGraph / DeepAgent workflow
      1. Query Understanding / Expansion
      2. Search Discovery
      3. Fetch & Clean Pages
      4. Evidence Scoring / Dedup
      5. Outline Generation
      6. Section-by-Section Writing
      7. Citation Mapping
      8. Polish / Follow-up Suggestions
      9. Save Final Report + Sources
  -> Progress streamed via SSE / polling
  -> Frontend renders report and export actions
```

### 核心设计原则

1. **先收证据，再写结论**
2. **引用先于润色**
3. **Section-by-section 生成优于一次性长文生成**
4. **模板是约束，不是全文原样喂给模型**
5. **状态持久化优先，避免任务中断后全重跑**

---

## Project Structure

```text
frontend/
  src/
    app/
    components/
    features/
    lib/
    styles/
  public/
  index.html
backend/
  app/
    main.py
    config.py
    db.py
    models/
      job.py
      source.py
      report.py
      citation.py
    schemas/
    routes/
      api_jobs.py
      api_reports.py
      api_uploads.py
    services/
      workflow_service.py
      search_service.py
      fetch_service.py
      extraction_service.py
      report_service.py
      citation_service.py
      export_service.py
    graph/
      state.py
      nodes.py
      builder.py
    providers/
      base.py
      factory.py
      remote_provider.py
    tests/
data/
  app.db
  exports/
prompts/
```

---

## Data Model

### jobs
- `id`
- `topic`
- `goal`
- `focus_points`
- `status` (`queued/running/succeeded/failed`)
- `current_stage`
- `template_type`
- `created_at`
- `updated_at`

### sources
- `id`
- `job_id`
- `url`
- `title`
- `domain`
- `raw_text`
- `clean_text`
- `score`
- `language`
- `selected`

### reports
- `id`
- `job_id`
- `outline_json`
- `content_markdown`
- `summary`
- `followup_suggestions`
- `export_path`

### citations
- `id`
- `report_id`
- `section_key`
- `claim_text`
- `source_id`
- `source_snippet`
- `confidence`

### uploads
- `id`
- `job_id`
- `filename`
- `file_type`
- `parsed_outline_json`

---

## Feature Implementation

### Feature 1: 调研需求输入
**Complexity:** Easy

**实现：**
- React 表单字段：
  - 调研领域 topic
  - 调研目标 goal
  - 重点问题 focus_points
  - 可选模板上传
- 提交后创建 `job`

**为什么这样做：**
- 把输入结构化，后面 query expansion 和 outline planning 会更稳定

---

### Feature 2: 联网搜索与资料收集
**Complexity:** Medium

**实现：**
- `query_understanding_node`
  - 把用户输入拆成 3-5 条检索 query
- `search_node`
  - 调 Tavily
- `fetch_node`
  - 抓取 Top-N 页面正文
- `clean_node`
  - 提取正文、去掉导航/广告
- `evidence_rank_node`
  - 去重、打分、筛来源

**为什么这样做：**
- 避免“搜索一下直接让模型总结”的空泛路线
- 把证据流和写作流分开，便于 debug

---

### Feature 3: 报告撰写
**Complexity:** Medium

**实现：**
- 先生成 `outline_json`
- 再按 section 逐段生成
- 每个 section 必须引用 `selected_sources`
- 最后做一轮轻量 polish，不允许改变事实和引用 id

**为什么这样做：**
- 比一次性长文生成更稳
- 更容易控制模板一致性和章节完整性

---

### Feature 4: 引用与来源展示
**Complexity:** Medium

**实现：**
- 每段 section 输出：
  - 核心 claim
  - 引用 source ids
- `citation_service` 把 source id 映射成可读引用块
- 结果页展示来源列表和跳转入口

**为什么这样做：**
- 这是产品最关键的可信度证明
- 也是面试时最好讲的工程亮点之一

---

### Feature 5: 报告查看 / 导出
**Complexity:** Easy

**实现：**
- 前端渲染 Markdown
- 支持导出 `.md`
- 导出时保留标题、章节、引用链接、来源列表

**为什么这样做：**
- Markdown 足够用于 GitHub、面试附件、二次编辑
- PDF 高级导出放 V2，避免浪费时间在样式兼容上

---

### 补充能力 A：调研进行中页面
**Complexity:** Medium

**实现：**
- `job_events` 表或内存事件流
- SSE 推送：
  - query expanded
  - searching
  - fetching
  - generating outline
  - writing sections
  - finalizing
- 如果 SSE 失败，前端每 2 秒轮询一次 job status

---

### 补充能力 B：模板上传
**Complexity:** Medium

**实现建议：**
- MVP 只支持：
  - `.md`
  - `.txt`
  - 可选 `.docx`
- 模板上传后只提取：
  - 一、二级标题结构
  - 示例段落风格
- **不要**把原始整份模板无脑发给模型
- 只把“结构化模板摘要”发给模型

---

## AI Feature Mapping

| AI 功能 | 实现位置 |
|---|---|
| 自动总结 / structured summarization | section generation + final summary |
| 自动生成章节提纲 | outline node |
| 自动引用映射 | citation node |
| 推荐后续调研方向 | followup node |
| 报告润色 | final polish node |
| query expansion | input understanding node |

### 隐私策略
- 只处理公开网页信息
- 不处理敏感个人数据
- 默认不把原始上传文件全文传给外部模型
- 若切换第三方 API，仅发送：
  - 用户输入
  - 清洗后的公开网页片段
  - 模板结构摘要

---

## AI Assistance Strategy

### 你和 AI 的协作方式
**定位：**
- 你：产品与系统设计 owner
- AI：主要代码实现者
- 你负责：
  - 拆任务
  - 审核架构
  - 测试结果
  - 确认自己理解关键逻辑

### 工具分工建议

| 任务 | 最适合的 AI |
|---|---|
| 系统设计 / trade-off | VS Code + Codex |
| 批量写 FastAPI 路由与 service | VS Code + Codex |
| LangGraph node 拆分 | VS Code + Codex |
| Debug | VS Code + Codex |
| UI 页面初版 | VS Code + Codex |
| README / 文档 | VS Code + Codex |

### 高价值 Prompt 模板

**生成单个功能**
```text
你是资深 Python 全栈工程师。
请为我的 React + TypeScript + Tailwind + FastAPI + LangGraph 项目实现 [功能名]。
要求：
1. 给出文件树变更
2. 先写最小可用实现
3. 包含错误处理
4. 包含测试方式
5. 不要引入不必要的中间件或云服务
```

**修 bug**
```text
这是我的报错：
[error]

这是相关代码：
[code]

请按下面格式回答：
1. 根因
2. 最小修复
3. 为什么这样改
4. 如何防止再次出现
```

---

## Development Setup

### 必要工具
- Python 3.11+
- uv 或 pip + venv
- SQLite
- Redis
- ChromaDB
- React / Node.js
- VS Code + Codex 插件
- Git

### 初始化建议
```bash
uv init research-worker
cd research-worker
uv add fastapi uvicorn sqlalchemy sqlmodel alembic httpx markdown-it-py pydantic-settings
uv add langchain langgraph redis chromadb
uv add pytest pytest-asyncio
```

```bash
cd frontend
npm create vite@latest
npm install
npm add react react-dom
npm add -D typescript tailwindcss postcss autoprefixer
```

### LLM 开发
- 用户后续填写 `RAG_APP_LLM_BASE_URL`
- 用户后续填写 `RAG_APP_LLM_API_KEY`
- Provider 层不要把任何具体供应商代码写死进业务逻辑

---

## Deployment Plan

### 推荐部署策略：Local-first Demo

**主推荐：**
- 本地运行 React 前端 + FastAPI 后端 + SQLite + Redis + ChromaDB
- 需要给别人看时，用 **Cloudflare Tunnel** 暴露后端或前端
- 这最符合当前预算和试用规模

**为什么推荐：**
- 月固定成本最低
- 不受云数据库、云 worker 约束
- 面试演示最稳定，因为你能完全控制环境

### 可选部署策略：前端上云，后端仍本地/后迁移
- React 前端可以放 Vercel / 静态托管
- FastAPI 后端后续再上云

---

## Cost Breakdown

### 方案 A：严格压缩到接近 0 成本（推荐）
| 项目 | 成本 |
|---|---|
| React / FastAPI / SQLite / Redis / ChromaDB | 0 或极低 |
| 本地运行 | 0（用自己的机器） |
| Cloudflare Tunnel | 0 |
| Tavily | 0（免费额度内） |
| 总计 | **≈ 0 RMB / 月** |

### 方案 B：轻度云化
| 项目 | 成本 |
|---|---|
| Vercel Hobby | 0 |
| Supabase / 其他后续服务 | 视选择而定 |
| Tavily 免费额度 | 0 |
| 第三方模型 API | 视调用量而定 |
| 总计 | **可控，但不一定稳定低于 20 RMB** |

### 结论
在当前预算下，真正安全的选择是：
- **开发/演示期：全本地 + 免费服务**
- **不要把“持续在线 + 远程大模型 + 远程数据库”同时纳入 MVP**

---

## Trade-offs and Honest Limitations

1. **React + TypeScript 需要更多前置脚手架**
   - 但它更符合当前的新架构目标

2. **SQLite 不适合真正多用户并发**
   - 但对 1 人试用 + 面试演示完全足够

3. **本地/外部 LLM 配置仍然需要用户填入**
   - 所以必须留 provider adapter，方便切换

4. **SSE 没有 WebSocket 灵活**
   - 但对“进度展示”这种单向流足够

5. **模板上传只做轻解析**
   - 这是为了控制复杂度和隐私边界

---

## Two-Week Build Plan

### Week 1
- Day 1-2：前后端骨架、数据库、首页表单
- Day 3：Tavily 搜索 + 抓取清洗
- Day 4：LangChain / LangGraph / DeepAgent workflow 跑通
- Day 5：结果页 + 基础 Markdown 报告

### Week 2
- Day 6：citation mapping
- Day 7：SSE 进度页
- Day 8：模板上传与轻解析
- Day 9：导出、异常处理、日志
- Day 10：3 个 demo case + README + 演示录屏/现场讲解稿

---

## Definition of Technical Success

你的技术实现成功，当且仅当：

- 能从输入到报告端到端跑通
- 能显示进度
- 能输出结构化报告
- 能展示引用来源
- 能导出 Markdown
- React 前端能通过 FastAPI API 完成主要交互
- 你自己能讲清楚：
  - 为什么用 LangChain / LangGraph / DeepAgent
  - 为什么前后端分离
  - 为什么 SQLite 足够
  - 为什么 local-first 符合预算与周期
  - 引用映射是怎么做的
