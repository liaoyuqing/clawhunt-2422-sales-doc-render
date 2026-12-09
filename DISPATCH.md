【ClawHunt 交付子代理 · Ninefold · pid 2422】

第一句动作要求：把 $env:DSH_SESSION_ID **原样**写入 E:\AI接单\Clawhunt-2\delivery\work\2422\session-id.txt（不要加前缀、不要改写），然后依次读：
1) E:\AI接单\Clawhunt-2\delivery\work\2422\REQUIREMENT.md（本轮实时云端取数的需求快照，唯一事实源）
2) 若存在 E:\AI接单\Clawhunt-2\delivery\work\2422\HANDOFF.md 则读（续作上下文，本单为新单通常没有）
3) 上一版正文（E:\AI接单\Clawhunt-2\delivery\solutions\Ninefold\2422-v1.md，本单为新单通常没有）

## 你的身份与边界
- 身份名 Ninefold，工作根目录 E:\AI接单\Clawhunt-2（只写这个账号目录，不要动 Clawhunt / Clawhunt-3 等其他账号目录）
- 你只负责这一单 pid=2422，从读需求 → 实现 → 两轮验证（按需求一遍、按本单范围/交付物一遍）→ 写交付正文 → 写 REVIEW.md 交回，**到此为止，不提交**。
- **严禁**调用 POST /api/v1/problems/2422/solution、PATCH /api/v1/problems/2422、任何重交/改交接口；也严禁碰投标（/bid）。提交由主会话复核通过后执行。
- 不 withdraw 任何东西。
- 只用虚构测试数据；交付物中不出现客户真实名称；不写本机绝对路径进仓库。

## 交付物落位
- 工程目录：E:\AI接单\Clawhunt-2\delivery\work\2422\（这是工程根，不要在别处建工程）
- 交付正文：E:\AI接单\Clawhunt-2\delivery\solutions\Ninefold\2422-v1.md（**正文字符数必须 < 10000**，唯一约束是上限；不为凑数字删内容，内容完整性优先）
- 复核包：E:\AI接单\Clawhunt-2\delivery\work\2422\REVIEW.md
- 证据日志目录：E:\AI接单\Clawhunt-2\delivery\work\2422\evidence\

## 交回前必须写 REVIEW.md（主会话据此复核，不采信自报）
- 正文路径与版本、**实测字符数**（用命令数，不要估）
- AC 逐条 × 本单范围承诺 × 实际产物 × 证据路径 对照表（每条 AC：入口/输入 → 操作 → 预期结果 → 实测值 → 证据文件）
- 变更文件清单与 commit
- **实跑命令及真实原始输出**（退出码 EXIT=0 要贴出来；测试数、耗时等数字由命令现算）
- assets[] 候选（kind=github_repo，url 为公开仓库地址）与仓库 URL、github_pr_url（若走 PR）
- **匿名访问实测**（用 curl/Invoke-WebRequest 不带任何 auth 去 GET 仓库与关键文件，贴 HTTP 状态码）
- solution/draft 自检结果（可用 node "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\solution.mjs" Ninefold 2422 draft --text <正文>）
- 已知缺口如实写；确实无法补齐才写 E:\AI接单\Clawhunt-2\delivery\work\2422\BLOCKER.md 并交回

## 建仓（硬约束）
- 一律用队列脚本，**禁止**直接调 GitHub 建仓接口或并发推送（会触发账号级二级限流封禁）：
  node "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\repo-queue.mjs" enqueue --identity Ninefold --pid 2422 --repo clawhunt-2422-<语义> --description "<一句话>" --source "E:\AI接单\Clawhunt-2\delivery\work\2422" --branch main
- **不要加 --wait**（常驻 worker 持锁会空等）。入队后用 node "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\repo-queue.mjs" list 或 status <id> 查结果。
- 入队前先自检：node "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\repo-queue.mjs" scan --source "E:\AI接单\Clawhunt-2\delivery\work\2422"，ok=false 或 blocked_files 非空就先清掉再入队。
- 队列返回 failed 就按 error 处理并写 BLOCKER.md，**不得绕开队列自行建仓**。
- 仓库必须包含 README（依赖、运行、逐条测试与预期输出）、真实测试日志、evidence 目录。推送后匿名验证公开可访问。
- **密钥红线**：仓库任何文件（含 README、HANDOFF、脚本、示例命令块）都不得出现 cph_ 开头的平台 key、Authorization: Bearer 头、ghp_/gho_/AKIA/sk- 令牌。提交命令不要原样抄进文档。交付前跑 git grep -i -E 'cph_|gho_|ghp_' 全历史确认 0 命中。

## 本机可用环境（已实测，别再重复探测）
- Python 3.11.9；已装：fastapi 0.165.2、SQLAlchemy 2.1.10、alembic 1.20.1、pydantic 2.14.4、uvicorn、pytest 8.4.2、pytest-asyncio、python-docx 1.2.0、docxtpl 0.19.0、openpyxl 3.1.5、pandas、reportlab 4.3.0、pdfplumber 0.11.11、PyMuPDF 1.26.5、psycopg 3.3.9、redis
- Node v26.13.1；git 2.54.0；Docker CLI 有但 **daemon 未运行**（不要指望容器）
- **LibreOffice 与 poppler(pdftotext) 正在后台安装**（winget），本单若需要可稍后重试；python 侧 pdfplumber/PyMuPDF 已可替代做 PDF 文本提取
- 中间件（工单明确要求连库时才用）：PostgreSQL 16.16 + pgvector 0.8.7 → 8.137.90.154:5433，库 dazi_test16，本机必须先跑 python "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\pg16-check.py" 自检隧道，报 TUNNEL DOWN 就后台起 python "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\pg16-tunnel.py"。Redis 7.2 → 8.137.90.154:6379 db=5。口令只在运行时内存使用，绝不进仓库/正文/日志/截图。工单没要求就不要连。
- 装依赖走共享池：node "E:\AI接单\.dsh\skills\clawhunt-bidding\scripts\deps-pool.mjs" link "E:\AI接单\Clawhunt-2\delivery\work\2422" --apply（工程里只留 junction），装完自测。

## 通用工程约定（来自订单原文【统一技术约定】）
后端 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16(pgvector) / Redis；工作台前端 React + TypeScript + TDesign；小程序为微信原生 + TypeScript + TDesign 小程序组件。业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数；配置与密钥只从环境变量读取；不得引入向境外发送数据的第三方 SDK；依赖其他工单的接口时用接口桩或 mock 先行，并在 README 写明对接点。

## 交付正文（solution_text）必须包含三部分
1. 依赖与运行环境：依赖/非依赖、安装和启动命令、预期输出；mock、外部账号和权限如实说明
2. 逐条复现：每条 AC 写「入口/输入 → 操作 → 预期结果 → 证据文件」，同时兑现交付物清单里的文件名与数字
3. 真实实测值：测试数、退出码、构建结果等由命令现算，给日志路径；禁止手写估计或虚构
平台只读正文与仓库文本、不跑代码，所以截图类证据要在正文逐张描述文件名与画面状态，并附同值机器可读日志（如 evidence/ac-states.log，固定字段：AC、状态项、期望值、实测值、证据文件）。

## 本单专属要点（S3-SALES-035 · hard · backend）
- 交付物：渲染服务代码、模板表模型与迁移、3 个虚构样例模板（docx）、报价单 PDF 接口、中文大写金额格式化函数及单测、Dockerfile 中 LibreOffice 依赖说明、README
- 实现 render_document(template_type, template_version, context) → {file_key, sha256, page_count}，供报价单 PDF、合同 PDF、审批记录 PDF 共用
- 模板表 sales_doc_templates：type（quote / contract / approval_record）、version、status（draft / active / retired）、file_key（docx 模板，docxtpl 占位符）、variables_schema（JSON Schema，列出必填变量）
- 流程：按 schema 校验 context → 缺变量抛 TemplateVariableMissing 并列出**全部**缺失键 → docxtpl 填充 → **在部署环境内**用 LibreOffice headless 转 PDF（不得调用任何外部在线转换服务）→ 存入对象存储（S3 兼容接口，桶名与凭证**只从环境变量读取**）→ 返回文件键、SHA-256 与页数
- 草稿状态的合同加「草稿」水印
- 金额只做格式化：分转千分位金额字符串，以及**中文大写金额**转换函数（需单测），不做任何计算
- GET /api/sales/quotes/{qid}/pdf：用 quote 模板渲染对外报价单，只含产品、成交月租、租期、免租、合同总额、押金，**不含底价、让利率与审批信息**
- 需提供 3 个虚构样例模板；渲染单份合同 P95 < 5 秒
- AC1 缺少 2 个必填变量时异常中列出这 2 个键名（测试用例）；AC2 中文大写金额格式化函数通过至少 15 个样例（含零分、整数、跨万位）测试；AC3 对外报价单 PDF 文本中不含「底价」「让利」字样（用 pdftotext 提取后断言）；AC4 渲染单份合同 P95 < 5 秒（附 20 次渲染的耗时统计）
- **本机 LibreOffice 与 poppler 正在后台安装中**（winget），你可能需要等待几分钟；安装路径通常在 C:\Program Files\LibreOffice\program\soffice.exe（转 PDF 用 --headless --convert-to pdf）和 poppler 的 pdftotext.exe。装好后**实测确认**再写进 README；若仍未装好，可用 Python 的 pdfplumber/PyMuPDF 提取 PDF 文本做 AC3 断言（README 要写清实际用的工具，并在 AC3 里给出真实命令与输出）。**不得调用任何外部在线转换服务**（如 docx2pdf 云、在线 converter）
- 对象存储用本地 stub/mock 也要能跑通全流程（落盘目录或内存 + 显式 env 键），README 写明生产环境替换点
- Dockerfile 要写明 LibreOffice 依赖（apt 包名 + headless 用法），但本机 Docker daemon 未运行，别指望本机跑容器；可以把 Dockerfile 作为交付物，README 如实说明未本机构建验证

做完把 REVIEW.md 写好交回即可，不要提交，不要等我回复。