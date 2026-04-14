# Product Requirements

## Overview
- **Product Name:** 领域调研报告打工人
- **One-liner:** 帮助求职者自动完成行业调研，并输出结构化报告，从而节省资料搜集和总结时间。
- **MVP Goal:** 在两周内完成一个可演示的 Web MVP，支持用户输入调研需求、自动联网搜索、生成带引用的结构化报告，并可查看与导出结果。
- **Target Launch:** 2026-04-15

## Primary User
- **Who:** 不喜欢写调研报告、但又需要完成调研输出的人群，尤其是求职者、需要快速了解某个行业或赛道的人。
- **Persona:** 面试准备中的求职者
- **Persona tech level:** 中等，愿意使用新工具，但不想自己重复整理资料
- **Goals:** 快速理解一个行业 / 赛道 / 公司 / 方向，并输出像样的调研报告
- **Frustrations:** 调研太慢、内容不全、引用不清楚、报告难成型

## Primary User Story
以下主用户故事按 PRD 第一条 Critical Feature 记录：

> As a 求职者, I want to 输入调研主题、目标和重点问题 so that 系统能准确理解我要研究什么

## User Journey
用户来到产品，是因为厌烦传统调研与报告撰写的繁琐流程。进入系统后，应该看到专业、未来感、简洁的桌面端界面。用户输入调研领域、目标和重点问题，也可以补充报告模板。系统自动执行联网搜索、筛选信息、组织内容、生成报告，并展示引用来源。最后，用户查看报告、核对引用并导出结果，用于学习、面试或分享。

## Must-Have Features

### 1. 调研需求输入
- **Description:** 用户输入调研领域、调研目标和重点问题，触发整套研究流程
- **User Value:** 给系统明确任务边界，避免泛化输出
- **User Story:** As a 求职者, I want to 输入调研主题、目标和重点问题 so that 系统能准确理解我要研究什么
- **Success Criteria:**
  - 用户可以输入调研领域、目标、重点问题
  - 输入校验清晰，不会因为格式问题无法提交
  - 系统能基于输入启动任务
- **Priority:** Critical

### 2. 联网搜索与资料收集
- **Description:** 系统自动调用搜索能力，抓取并整理相关资料
- **User Value:** 省去手动搜集和初步筛选资料的时间
- **User Story:** As a 用户, I want the system to 自动搜索相关资料 so that 我不用自己反复查找信息
- **Success Criteria:**
  - 能根据输入主题检索到相关网页资料
  - 支持中文和英文信息源
  - 能保留原始来源 URL 和标题
- **Priority:** Critical

### 3. 报告撰写
- **Description:** 系统根据默认模板或用户提供模板生成结构化报告
- **User Value:** 直接获得可读、可用的报告，而不是零散笔记
- **User Story:** As a 用户, I want the system to 生成结构化调研报告 so that 我能直接拿来学习、准备面试或继续修改
- **Success Criteria:**
  - 报告包含清晰章节结构
  - 内容围绕用户目标，不偏题
  - 支持默认模板，若用户提供模板则优先按模板生成
- **Priority:** Critical

### 4. 引用与来源展示
- **Description:** 在报告正文或旁侧展示引用来源、链接和参考资料
- **User Value:** 提高可信度，方便验证信息真实性
- **User Story:** As a 用户, I want to 查看报告引用来源 so that 我能确认报告不是凭空生成的
- **Success Criteria:**
  - 每个核心结论都能对应到来源
  - 引用链接可点击
  - 来源信息去重后展示清晰
- **Priority:** Critical

### 5. 报告查看 / 导出
- **Description:** 用户可在页面中查看最终结果，并导出为基础格式
- **User Value:** 便于保存、分享和在面试场景中展示
- **User Story:** As a 用户, I want to 查看并导出报告 so that 我可以把结果用于实际场景
- **Success Criteria:**
  - 页面内可阅读完整报告
  - 至少支持 Markdown 导出
  - 导出后的内容结构完整、引用保留
- **Priority:** Critical

## Nice-to-Have / Future Features
- 用户登录 / 账号系统
- 历史报告管理
- 多报告对比
- 协作编辑
- 多 Agent 并行深度研究
- 自动生成图表
- PDF / Word 高级导出
- 个性化模板市场
- 上传私有资料做混合调研

## Not In MVP
本阶段明确不做以下内容：
- 用户登录 / 账号系统
- 历史报告管理
- 多报告对比
- 协作编辑
- 多 Agent 并行深度研究
- 自动生成图表
- PDF / Word 高级导出
- 个性化模板市场
- 上传私有资料做混合调研

## Success Metrics

### Primary Metrics
1. **可用报告生成数**
   - Target: 两周内成功生成多份可用报告
   - How to measure: 手动测试 + demo case 统计
   - Why it matters: 验证系统是否真正完成端到端闭环

2. **引用准确率**
   - Target: 95%
   - How to measure: 抽样检查报告中的结论与引用来源是否匹配
   - Why it matters: 这是产品可信度的核心

3. **单次调研成功率**
   - Target: 不低于 80%
   - How to measure: 用户从输入需求到成功拿到报告的任务完成率
   - Why it matters: 体现产品可用性和流程稳定性

### Secondary Metrics
- 试用用户满意度高
- GitHub stars / 面试反馈 / Demo 展示效果好
- 作者本人真实使用频率高

## UI / UX Requirements
- **Design feel:** 专业、未来感、极客、简洁、高级
- **Platform:** Web
- **Responsive:** 当前阶段不做，先做桌面端
- **Browser target:** Chrome 为主，兼容主流 Chromium 浏览器

### Required Screens
1. 首页 / 输入页
2. 调研进行中页面
3. 报告结果页
4. 引用来源页
5. 导出页 / 导出操作区

### Design Principles
- 信息层级清楚，像专业工具而不是玩具 demo
- 让用户看见“搜索 -> 筛选 -> 生成”的过程
- 报告必须可追溯，引用展示要明显

## Constraints
- **Budget:** 10 RMB / 月左右，免费优先
- **Timeline:** 两周内完成
- **Technical preference:** Python 技术栈优先
- **Non-functional requirements:** 稳定、响应快、流程可追踪、输出结果清晰可读
- **Security / Privacy:** MVP 不处理高敏感个人信息，不做复杂权限系统
- **Scalability:** 目标是个人项目和少量试用用户，不以高并发为首要目标

## Risk Register
- 搜索结果质量不稳定
- 报告内容空泛
- 引用与内容不对应
- 两周内范围失控
- 前端耗时过多
- 多 Agent 设计过重

## MVP Completion Checklist
- [ ] 调研需求输入完成
- [ ] 联网搜索与资料收集完成
- [ ] 报告撰写完成
- [ ] 引用与来源展示完成
- [ ] 报告查看 / 导出完成
- [ ] 核心链路端到端跑通
- [ ] 至少有 3 个高质量 demo task
- [ ] 可用于现场演示
- [ ] 生成结果结构清晰
- [ ] 引用准确率接近 95%
- [ ] 单次调研成功率达到 80%
