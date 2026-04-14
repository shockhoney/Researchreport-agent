# Product Requirements Document: 领域调研报告打工人 MVP

## Overview

**Product Name:** 领域调研报告打工人  
**One-liner:** 帮助求职者自动完成行业调研，并输出结构化报告，从而节省资料搜集和总结时间。  
**MVP Goal:** 在两周内完成一个可演示的 Web MVP，支持用户输入调研需求、自动联网搜索、生成带引用的结构化报告，并可查看与导出结果。  
**Target Launch:** 2026-04-15

---

## Target Users

### Primary User Profile

**Who:**  
不喜欢写调研报告、但又需要完成调研输出的人群，尤其是求职者、需要快速了解某个行业或赛道的人。

**Problem:**  
- 调研流程繁琐，信息搜集耗时
- 自己整理的信息常常不全面
- 信息真实性和可信度难判断
- 写报告本身枯燥、重复劳动多

**Current Solution:**  
- 手动搜索网页、论坛、新闻、百科
- 复制粘贴零散资料到文档中
- 反复补查同一部分内容
- 没有真正高效、稳定、可信的替代方案

**Why They'll Switch:**  
- 输入需求即可自动完成调研流程
- 结果是结构化报告，不是零散答案
- 自带引用来源，便于追溯和验证
- 更适合作为求职、面试、行业入门时的快速准备工具

### Persona

**Persona Name:** 面试准备中的求职者

- **Tech Level:** 中等，愿意使用新工具，但不想自己重复整理资料
- **Goals:** 快速理解一个行业 / 赛道 / 公司 / 方向，并输出像样的调研报告
- **Frustrations:** 调研太慢、内容不全、引用不清楚、报告难成型

---

## User Journey

### The Story

用户因为厌烦传统调研与报告撰写的繁琐流程来到产品。进入系统后，看到一个专业、未来感、简洁的桌面端界面。用户输入要调研的领域、目标和重点问题，也可以补充自己的报告模板。系统自动执行联网搜索、筛选信息、组织内容、生成报告，并展示引用来源。最后用户查看报告、核对引用，并导出结果用于学习、面试或分享。

### Key Touchpoints

1. **Discovery**
   - 用户因为需要准备行业认知、面试材料或研究某个新领域而寻找工具

2. **First Contact**
   - 进入首页 / 输入页
   - 看到产品价值说明和输入框

3. **Onboarding**
   - 输入调研领域、目标、重点关注部分
   - 可选：上传或粘贴报告模板

4. **Core Loop**
   - 系统执行搜索与整理
   - 用户查看进度
   - 生成结构化报告
   - 用户查看引用、验证可信度、导出结果

5. **Retention**
   - 下次准备新面试、新行业调研时再次使用
   - 逐步沉淀为自己的高频工具

---

## MVP Features

### Core Features (Must Have)

#### 1. 调研需求输入
- **Description:** 用户输入调研领域、调研目标和重点问题，触发整套研究流程
- **User Value:** 给系统明确任务边界，避免泛化输出
- **User Story:**  
  As a 求职者, I want to 输入调研主题、目标和重点问题 so that 系统能准确理解我要研究什么
- **Success Criteria:**
  - 用户可以输入调研领域、目标、重点问题
  - 输入校验清晰，不会因为格式问题无法提交
  - 系统能基于输入启动任务
- **Priority:** Critical

#### 2. 联网搜索与资料收集
- **Description:** 系统自动调用搜索能力，抓取并整理相关资料
- **User Value:** 省去手动搜集和初步筛选资料的时间
- **User Story:**  
  As a 用户, I want the system to 自动搜索相关资料 so that 我不用自己反复查找信息
- **Success Criteria:**
  - 能根据输入主题检索到相关网页资料
  - 支持中文和英文信息源
  - 能保留原始来源 URL 和标题
- **Priority:** Critical

#### 3. 报告撰写
- **Description:** 系统根据默认模板或用户提供模板生成结构化报告
- **User Value:** 直接获得可读、可用的报告，而不是零散笔记
- **User Story:**  
  As a 用户, I want the system to 生成结构化调研报告 so that 我能直接拿来学习、准备面试或继续修改
- **Success Criteria:**
  - 报告包含清晰章节结构
  - 内容围绕用户目标，不偏题
  - 支持默认模板，若用户提供模板则优先按模板生成
- **Priority:** Critical

#### 4. 引用与来源展示
- **Description:** 在报告正文或旁侧展示引用来源、链接和参考资料
- **User Value:** 提高可信度，方便验证信息真实性
- **User Story:**  
  As a 用户, I want to 查看报告引用来源 so that 我能确认报告不是凭空生成的
- **Success Criteria:**
  - 每个核心结论都能对应到来源
  - 引用链接可点击
  - 来源信息去重后展示清晰
- **Priority:** Critical

#### 5. 报告查看 / 导出
- **Description:** 用户可在页面中查看最终结果，并导出为基础格式
- **User Value:** 便于保存、分享和在面试场景中展示
- **User Story:**  
  As a 用户, I want to 查看并导出报告 so that 我可以把结果用于实际场景
- **Success Criteria:**
  - 页面内可阅读完整报告
  - 至少支持 Markdown 导出
  - 导出后的内容结构完整、引用保留
- **Priority:** Critical

### Future Features (Not in MVP)

| Feature | Why Wait | Planned For |
|---|---|---|
| 用户登录 / 账号系统 | 当前以单人演示为主，不影响核心闭环 | V2 |
| 历史报告管理 | MVP 先验证单次调研生成能力 | V2 |
| 多报告对比 | 属于增强分析能力，不是第一阶段必需 | V2 |
| 协作编辑 | 偏产品化能力，当前不是面试 MVP 核心 | V2 |
| 多 Agent 并行深度研究 | 实现复杂、调试成本高 | V2 |
| 自动生成图表 | 有加分但不影响核心价值证明 | V2 |
| PDF / Word 高级导出 | 先做基础导出即可 | V2 |
| 个性化模板市场 | 明显超出 MVP 范围 | V2 |
| 上传私有资料做混合调研 | 会引入额外文件处理和 RAG 复杂度 | V2 |

---

## Success Metrics

### Primary Metrics

1. **可用报告生成数**
   - **Target:** 两周内成功生成多份可用报告
   - **How to measure:** 手动测试 + demo case 统计
   - **Why it matters:** 验证系统是否真正完成端到端闭环

2. **引用准确率**
   - **Target:** 95%
   - **How to measure:** 抽样检查报告中的结论与引用来源是否匹配
   - **Why it matters:** 这是产品可信度的核心

3. **单次调研成功率**
   - **Target:** 不低于 80%
   - **How to measure:** 用户从输入需求到成功拿到报告的任务完成率
   - **Why it matters:** 体现产品可用性和流程稳定性

### Secondary Metrics

- **试用用户满意度高**
- **GitHub stars / 面试反馈 / Demo 展示效果好**
- **作者本人真实使用频率高**

---

## UI / UX Direction

**Design Feel:** 专业、未来感、极客、简洁、高级

### Key Screens

1. **首页 / 输入页**
   - **Purpose:** 展示产品价值并收集调研需求
   - **Key Elements:** 产品标题、输入框、模板说明、提交按钮
   - **User Actions:** 输入主题、目标、重点问题、可选模板

2. **调研进行中页面**
   - **Purpose:** 展示系统当前工作状态
   - **Key Elements:** 当前步骤、状态条、阶段日志
   - **User Actions:** 查看进度、等待完成

3. **报告结果页**
   - **Purpose:** 展示最终生成的结构化报告
   - **Key Elements:** 标题、章节导航、正文内容
   - **User Actions:** 阅读、复制、跳转到引用来源

4. **引用来源页**
   - **Purpose:** 展示来源清单与引用映射
   - **Key Elements:** 来源标题、URL、摘要、对应章节
   - **User Actions:** 验证来源、打开原网页

5. **导出页 / 导出操作区**
   - **Purpose:** 导出报告结果
   - **Key Elements:** 导出格式按钮、下载入口
   - **User Actions:** 导出 Markdown

### Design Principles

- **Professional clarity:** 信息层级清楚，像专业工具而不是玩具 demo
- **Visible system work:** 让用户看见“搜索 → 筛选 → 生成”的过程，体现工程感
- **Trust by transparency:** 报告必须可追溯，引用展示要明显

---

## Technical Considerations

**Platform:** Web  
**Responsive:** No，先做桌面端  
**Tech Preference:** 以 Python 技术栈为主

### Performance Goals
- 页面响应快，主要交互清晰
- 核心调研流程稳定，不频繁报错
- 长耗时任务应有进度提示，而不是“假死”

### Security / Privacy
- MVP 不处理高敏感个人信息
- 不做复杂权限系统
- 基础输入输出安全处理即可

### Scalability
- 当前以个人项目和少量试用用户为目标
- 不以高并发为首要目标
- 架构应便于后续扩展，但不提前过度设计

### Browser Support
- 优先支持现代桌面浏览器
- Chrome 为主，兼容主流 Chromium 浏览器

---

## Constraints & Requirements

### Budget
- **Tools / Services Budget:** 10 RMB / 月左右
- **原则:** 免费优先，必要时极低成本付费

### Timeline
- **MVP Development:** 两周内
- **Launch Goal:** 完成可演示版本并投入少量真实试用

### Non-functional Requirements
- 稳定
- 响应速度快
- 流程可追踪
- 输出结果清晰可读

### Technical Constraints
- 优先使用 Python 相关技术栈
- 前端不追求重型复杂架构
- 优先保证可实现、可演示、可解释

---

## Quality Standards

### Code Quality
- 关键流程要有明确模块划分
- 错误处理要显式，不能静默失败
- 关键逻辑至少有基础测试或可复现 demo case

### Design Quality
- 页面风格统一
- 桌面端体验完整
- 不接受“功能能跑但展示很乱”的状态

### What This Project Will NOT Accept
- Placeholder 内容混入正式 demo
- 引用缺失或引用与正文不对应
- 只有模型输出，没有过程展示
- 功能半完成但仍强行纳入 MVP

---

## Risk Mitigation

| Risk | Impact | Mitigation Strategy |
|---|---|---|
| 搜索结果质量不稳定 | High | 限制来源类型、增加筛选与去重、保留原始来源 |
| 报告内容空泛 | High | 增加 section 级生成约束，先提纲后展开 |
| 引用与内容不对应 | High | 强制生成时携带 source mapping，并做抽样校验 |
| 两周内范围失控 | High | 严格只做 5 个 Must-have 功能 |
| 前端耗时过多 | Medium | 桌面端优先，页面数量固定，减少炫技 |
| 多 Agent 设计过重 | Medium | MVP 不上复杂多 Agent，只保留清晰工作流 |

---

## MVP Completion Checklist

### Development Complete
- [ ] 调研需求输入完成
- [ ] 联网搜索与资料收集完成
- [ ] 报告撰写完成
- [ ] 引用与来源展示完成
- [ ] 报告查看 / 导出完成

### Launch Ready
- [ ] 核心链路可端到端跑通
- [ ] 至少有 3 个高质量 demo task
- [ ] 可用于现场演示
- [ ] GitHub README 可对外展示

### Quality Checks
- [ ] 生成结果结构清晰
- [ ] 引用准确率接近 95%
- [ ] 单次调研成功率达到 80% 目标
- [ ] 桌面端体验稳定

---

## Next Steps

1. Review and approve this PRD
2. Create Technical Design Document (Part 3)
3. 明确 MVP 技术栈与模块边界
4. 开始搭建后端工作流与前端界面
5. 准备 benchmark / demo tasks
6. 完成演示版并进行试用

---

*Created: 2026-04-01*  
*Status: Ready for Technical Design*