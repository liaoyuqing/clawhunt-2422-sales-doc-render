# 需求快照 2422（本轮 patrol 2026-12-09T01:53:51.156Z 后实时 GET 原文）

- 标题：【S3-SALES-035】会员空间平台 · 招商文书模板渲染服务：报价单与合同 PDF
- 类别 / 难度：backend / hard
- 平台价格 price：10920（USD）；reference_price：14000
- 托管：funded；托管金额：10920
- 状态：in_progress；交付渠道：platform_only；仓库可见性：public
- deadline：2026-12-14T15:59:59；assignment_deadline：2026-12-12T01:06:52.920544；hand_in_window_hours：72
- 版本 / 返修：- / 0 of 3
- 指派来源：jev_decision；routing：public_open；bid_count：0
- assigned_to_me：true

## acceptance_criteria（逐条原文）
- 1. 缺少 2 个必填变量时异常中列出这 2 个键名（测试用例）
- 2. 中文大写金额格式化函数通过至少 15 个样例（含零分、整数、跨万位）测试
- 3. 对外报价单 PDF 文本中不含「底价」「让利」字样（用 pdftotext 提取后断言）
- 4. 渲染单份合同 P95 < 5 秒（附 20 次渲染的耗时统计）

## acceptance_examples
[]

## description（完整原文）

【项目背景】客户是一家商务会员空间（约 100 家会员企业），正在从「场地运营方」升级为「产业资源连接平台」（下称「会员空间平台」）：会员数据中台与 CRM、知识库与 SOP 工作台、资源对接与商机流转、招商业务员工作台、微信小程序会员端、官网、管理驾驶舱，以及一组 AI 辅助工具。系统私有化部署在客户自有云账号，数据主权归客户。第一期共 30 周、6 个阶段，拆成 1500 个独立工单，本单是其中之一，由核心团队统一验收、集成。
【统一技术约定】后端 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（pgvector）/ Redis；工作台前端 React + TypeScript + TDesign；小程序为微信原生 + TypeScript + TDesign 小程序组件。业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数；配置与密钥只从环境变量读取；不得引入向境外发送数据的第三方 SDK；依赖其他工单的接口时，用接口桩或 mock 先行，并在 README 写明对接点。
【数据与保密】只用虚构的测试数据，不得使用任何真实个人信息或企业信息；交付物中不出现客户名称；本单信息仅用于完成本单。
【交付方式】代码：GitHub 仓库或 PR 链接（私有仓库请邀请审核），附 README（运行与测试方法）和测试结果；设计：Figma 链接或源文件；文档：Markdown、Word 或 PDF。
【所属阶段】Stage iii 业务框架与小程序 · 模块：业务员工作台 v1
【本单范围】实现文书渲染服务 render_document(template_type, template_version, context) → {file_key, sha256, page_count}，供报价单 PDF、合同 PDF、审批记录 PDF 共用。模板表 sales_doc_templates：type（quote / contract / approval_record）、version、status（draft / active / retired）、file_key（docx 模板，使用 docxtpl 占位符）、variables_schema（JSON Schema，列出必填变量）。流程：按 schema 校验 context，缺少变量时抛出 TemplateVariableMissing 并列出全部缺失键；用 docxtpl 填充后，在部署环境内用 LibreOffice headless 转为 PDF（不得调用任何外部在线转换服务）；草稿状态的合同加「草稿」水印；输出存入对象存储（S3 兼容接口，桶名与凭证从环境变量读取），返回文件键、SHA-256 与页数。金额只做格式化：分转为千分位金额字符串，以及中文大写金额（如「壹仟贰佰叁拾肆元伍角陆分」样式的格式转换函数，需单测），不做任何计算。另提供 GET /api/sales/quotes/{qid}/pdf：用 quote 模板渲染对外报价单（只含产品、成交月租、租期、免租、合同总额、押金，不含底价、让利率与审批信息）。需提供 3 个虚构样例模板。渲染单份合同 P95 < 5 秒。
【交付物】渲染服务代码、模板表模型与迁移、3 个虚构样例模板（docx）、报价单 PDF 接口、中文大写金额格式化函数及单测、Dockerfile 中 LibreOffice 依赖说明、README
【依赖】无（可先用接口桩或 mock）

## 工单消息（实时）
（本轮实时 GET 读取：0 条消息，无买方留言）

## 本单特别说明（调度身份 2026-12-09 记录）
云端本轮巡检显示本单 status=in_progress、latest_delivery_version 为空、rework_count=0、rework_reason 为空、buyer 消息 0 条，属**平台直接指派（jev_decision，bid_count=0）的新中标单，本地无历史工程与旧正文**（delivery\work\2422 为本轮新建）。请按上面的 AC 与 description 从零实现完整可复跑的交付（v1），不要假设能看到旧正文。
