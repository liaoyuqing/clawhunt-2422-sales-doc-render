# 招商文书模板渲染服务（sales-doc-render）

一个 FastAPI 服务：把 DOCX 模板（docxtpl 占位符）渲染成 PDF，供**对外报价单**、**合同**、**审批记录**三类文书共用。
PDF 一律在**本部署环境内**用 LibreOffice headless 转换（`soffice --headless --convert-to pdf`），
不调用任何外部在线转换服务；结果写入 S3 兼容对象存储（也可用本地目录 stub 跑通全流程）。

所有业务数据均为虚构样例；仓库内不含任何真实企业/个人信息，也不含任何密钥。

## 目录

```
app/
  main.py                 FastAPI 应用、异常处理器、/healthz、可选的 LibreOffice 预热
  config.py               全部配置只从环境变量读取（含 soffice / pdftotext 自动探测）
  db.py                   SQLAlchemy 2 engine / session / session_scope
  models.py               SalesDocTemplate 模型（表 sales_doc_templates）
                          Operator 模型（表 operators：operator_id / role / active）
  security.py             操作员身份解析与授权（角色、组织、报价归属、对象键模式）
  validation.py           JSON Schema 校验 + 缺失键收集（支持嵌套 object / array items）
                          + 渲染入参校验（模板类型白名单、版本范围、context 键名模式）
  errors.py               TemplateVariableMissing 等领域异常
  services/
    render.py             render_document() 主流程 + Jinja 过滤器（money / rmb_upper）
    amount.py             分 -> 千分位金额、分 -> 中文大写金额（只格式化，不做计算）
    convert.py            LibreOffice headless 转换（共享预热 profile + 进程内锁）、页数、PDF 文本提取
    watermark.py          草稿合同「草稿」水印（写进 section header 的 VML 文本框）
    storage.py            ObjectStore 抽象：LocalObjectStore（stub）/ S3ObjectStore（boto3）
    quotes.py             对外报价单上下文的桩数据 + 白名单 quote_to_context()
  api/sales_docs.py       GET /api/sales/quotes/{qid}/pdf
  api/deps.py             get_operator 依赖（身份头 -> operators 表）
  template_specs.py       3 类模板的 variables_schema 与样例模板元数据
  seed.py                 幂等灌入 4 条模板记录 + 5 个虚构操作员
  templates/*.docx        3 个虚构样例模板（合同多一个 draft 版本用于演示水印）
alembic/versions/0001_sales_doc_templates.py  模板表迁移
alembic/versions/0002_operators.py            操作员表迁移
scripts/
  build_sample_templates.py   重新生成样例 docx（可复现）
  ac_probe.py                 端到端 AC 自检 -> evidence/ac-states.log 及各 AC 明细
  security_probe.py           身份/授权/入参校验自检 -> evidence/auth-checks.log
  render_bench.py             AC4 20 次渲染耗时统计 -> evidence/render-timings.json + render-bench.log
  demo_render.py              一次性演示：渲染三份 PDF 并打印 file_key/sha256/page_count
  run_tests.py                跑 pytest 并落 UTF-8 日志
tests/                    94 个用例（金额、校验、渲染、API、身份鉴权、存储、模型、迁移、性能）
evidence/                 全部实测日志（UTF-8，无 BOM）
Dockerfile                LibreOffice + 中文字体 + poppler-utils 的运行时镜像
```

## 依赖与运行环境

### 运行时依赖（`requirements.txt`，已按实测版本固定）

- Python 3.11
- FastAPI 0.165.2 / uvicorn 0.55.0 / SQLAlchemy 2.1.10 / Alembic 1.20.1 / pydantic 2.14.4
- psycopg 3.3.9（PostgreSQL 16）、redis 6.4.0（本单未用 Redis，保留统一技术栈依赖）
- docxtpl 0.19.0 / python-docx 1.2.0 / Jinja2 3.1.5
- boto3 1.43.121（S3 兼容对象存储）
- PyMuPDF 1.26.5 / pdfplumber 0.11.11（页数统计与 PDF 文本提取的兜底路径）
- pytest 8.4.2 / pytest-asyncio 1.5.0 / httpx 0.29.0（测试）

### 系统依赖（非 pip，必须在部署镜像里）

| 依赖 | 用途 | 说明 |
| --- | --- | --- |
| LibreOffice（Writer 组件） | DOCX -> PDF | 本机实测为 26.8 版本系列（构建号 1）。Windows 用 `soffice.com`（控制台版）；**`soffice.exe` 会提前脱离，导致 subprocess 挂起**，代码里优先 `soffice.com`。Linux 为 `/usr/bin/soffice`。 |
| 中文字体（fonts-noto-cjk 等） | 中文排版 | 缺字体时 PDF 中文会变成方框，Dockerfile 已安装。 |
| poppler-utils（pdftotext） | AC3 断言 / 文本提取 | 未安装时 `pdf_extract_text` 自动回退 PyMuPDF，但 AC3 证据用的是真 pdftotext。 |

可执行文件位置无需手写：`settings.soffice_binary` 依次尝试 `SOFFICE_BINARY`、PATH、Windows 默认安装目录、
macOS/常见 Linux 路径；`pdftotext` 同理（PATH、Windows winget 包目录、/usr/bin）。都可用环境变量覆盖。

### 安装与启动

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env        # 按需修改；也可以直接在 shell 里 export 同名变量
export DATABASE_URL="postgresql+psycopg://<数据库用户>:<口令>@<数据库主机>:<端口>/sales_docs"
export STORAGE_BACKEND=local
export STORAGE_LOCAL_ROOT=./var/storage

alembic upgrade head                 # 建表 sales_doc_templates
python -m app.seed                   # 灌入 4 条模板记录 + 把 docx 放进对象存储
python -m uvicorn app.main:app --port 8000
```

预期输出（seed）：

```
           quote@v1 active templates/quote/v1/quote_v1.docx
                        required: quote_no, quote_date, customer_name, project_name, items, lease_months, free_months, contract_total_cents, deposit_cents
        contract@v1 active templates/contract/v1/contract_v1.docx
                        required: contract_no, party_a, party_b, sign_date, start_date, end_date, monthly_rent_cents, deposit_cents, free_months, contract_total_cents, payment_terms
        contract@v2 draft  templates/contract/v2/contract_v2_draft.docx
                        required: （同上）
 approval_record@v1 active templates/approval_record/v1/approval_record_v1.docx
                        required: approval_no, apply_date, applicant, subject, amount_cents, approvals, conclusion
operators: sales_01(sales,active), sales_02(sales,active), sales_09(sales,disabled), sales_lead_01(sales_lead,active), auditor_01(viewer,active)
```

健康检查：`GET /healthz` -> `{"status":"ok"}`。

### 环境变量

见 `.env.example`。关键项：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | sqlite `./var/app.db` | 生产用 PostgreSQL 16 |
| `STORAGE_BACKEND` | local | `local` 或 `s3` |
| `STORAGE_BUCKET` | sales-documents | 桶名（仅 env） |
| `STORAGE_S3_ENDPOINT_URL` / `_REGION` / `_ACCESS_KEY_ID` / `_SECRET_ACCESS_KEY` / `_PREFIX` | 空 | S3 兼容凭证（仅 env，缺失即报错，不落默认值） |
| `STORAGE_LOCAL_ROOT` | ./var/storage | local 后端的落盘根目录 |
| `SOFFICE_BINARY` | 自动探测 | soffice 可执行文件 |
| `SOFFICE_PROFILE_DIR` | ./var/lo-profile | **复用的** LibreOffice 用户 profile 目录 |
| `SOFFICE_TIMEOUT_SECONDS` | 120 | 单次转换超时 |
| `SOFFICE_PREWARM` | 0（Docker 里 1） | 启动时后台预热 profile |
| `PDFTOTEXT_BINARY` | 自动探测 | pdftotext 可执行文件 |
| `DEFAULT_ORG_ID` | 1111...1111 | 无显式 org 时的存储命名空间 |
| `APP_OPERATOR_HMAC_SECRET` | **无**（缺失则启动失败） | 校验身份签名用的共享密钥；仅从 env 读取，无内置值、无随机回退 |

## 渲染接口

### Python API

```python
from app.services.render import render_document

result = render_document("contract", 1, context, org_id="<uuid>")
# {"file_key": "sales-docs/<org>/contract/v1/<hex>.pdf", "sha256": "…64 hex…", "page_count": 3}
```

- `template_type`：`quote` / `contract` / `approval_record`；`template_version=None` 表示取该类型最新 `active` 版本。
- 返回三字段与交付要求一致：`file_key`、`sha256`（PDF 字节的 SHA-256）、`page_count`（PyMuPDF 统计，pdfplumber 兜底）。

### 流水线

1. 从 `sales_doc_templates` 取模板行（按 type + version，删除标记为软删除 `deleted_at`）；
2. 用该行 `variables_schema`（JSON Schema）校验 context：**先收集全部缺失键**，一次性抛
   `TemplateVariableMissing`（`.missing_keys` 为完整列表，`.code == "template_variables_missing"`，`.to_dict()` 供 API 返回 422）；
   嵌套 object 与 array items 用 dot 路径（如 `items[0].product_name`）报告；
3. docxtpl 填充（上下文做 XML 转义，金额用 `{{ x | money }}` / `{{ x | rmb_upper }}` 过滤器）；
4. **草稿状态的合同**加「草稿」水印（VML 文本框写入所有 section header，正文之后仍有水印，pdftotext 可提取到「草稿」）；
5. LibreOffice headless 转 PDF（见下节性能设计）；
6. 计算 SHA-256 与页数，写入对象存储，返回三字段。

### 模板表 `sales_doc_templates`

| 列 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid PK | |
| org_id / site_id | uuid | 统一字段 |
| type | varchar(32) | `quote` / `contract` / `approval_record`（CHECK 约束） |
| version | integer | 与 type 组成唯一键 `uq_sales_doc_templates_type_version` |
| status | varchar(16) | `draft` / `active` / `retired`（CHECK 约束） |
| file_key | varchar(512) | docx 模板在对象存储中的键（docxtpl 占位符） |
| variables_schema | json | JSON Schema，`required` 即必填变量 |
| created_at / created_by / updated_at / deleted_at | timestamptz / uuid | 统一审计字段，`deleted_at` 软删除 |

迁移：`alembic upgrade head`（`0001_sales_doc_templates.py` 建模板表，`0002_operators.py` 建操作员表，见 `evidence/pg16-alembic.log`）。
已在 PostgreSQL 16.16 + pgvector 0.8.7 上实测：模板表 12 列、`operators` 表 11 列、`alembic_version=0002_operators`（`evidence/pg16-migration.log`）。

### HTTP

`GET /api/sales/quotes/{qid}/pdf?template_version=1`

**必须带签名身份三头**：`X-Operator-Id` + `X-Operator-Timestamp`（unix 秒，±300 秒）+ `X-Operator-Signature`（hex HMAC-SHA256）。服务端先验签，再查 `operators` 表做角色/归属校验（见下节）。

- 用 quote 模板渲染**对外**报价单，上下文由 `quote_to_context()` **白名单**构造：产品、成交月租、租期、免租、合同总额、押金；
  底价（`floor_price_cents`）、让利率（`discount_rate_bps`）、审批信息（`approval_note`）、内部毛利一律不进上下文，因此不可能出现在 PDF 里；
- 200：`application/pdf`，响应头 `X-Document-File-Key` / `X-Document-Sha256` / `X-Document-Page-Count`；
- 401：三头缺失/空白、签名格式非法、时间戳超出 ±300 秒、签名不匹配或 5 分钟内重放（响应头 `WWW-Authenticate: Operator`）；
- 403：签名有效但操作员不在表中、已停用、角色无权限，或 `sales` 越权读他人/跨组织报价；
- 404：报价单或模板不存在；422：qid 格式不合法、context 缺变量或类型不合法（错误体含 `missing_keys`）。

`GET /api/sales/documents/{file_key:path}`：按对象键回读已生成的 PDF（内部工作台用）；同样要求身份头，
且只接受服务端生成的键格式 `sales-docs/<org uuid>/<type>/v<n>/<32 hex>.pdf`，键内 org 必须与操作员同组织（否则 403）。

### 鉴权与入参校验（安全评审缺陷修复）

平台安全评审提出两点：身份只靠一个自定义头、没有任何鉴权与授权检查；路径参数未校验。修复如下。

**身份与授权**

- `operators` 表（迁移 `alembic/versions/0002_operators.py`；统一审计字段 + `operator_id` 唯一 + `role` CHECK）：
  `sales` 只读自己的报价，`sales_lead` 读本组织全部报价，`viewer` / `auditor` 可认证但无单据权限。
- 身份不接受任何未签名的声明：`X-Operator-Id` 必须与 `X-Operator-Timestamp`、`X-Operator-Signature` 同时出现，
  签名 = HMAC-SHA256(`APP_OPERATOR_HMAC_SECRET`, `operator_id` 换行 `timestamp` 换行 `method` 换行 `path` 换行 `sha256(body)`)，
  用 `hmac.compare_digest` 比较；时间戳窗口 ±300 秒，签名 5 分钟内不可重复使用（进程内重放缓存）。
- 缺任一头、格式非法、时间戳过期或超前、签名不匹配、重放 → **401**；表中不存在或 `active=false` → **403**；
  角色不是 `sales`/`sales_lead` → **403**；`sales` 读他人报价、或操作员与报价 `org_id` 不同 → **403**。
- **没有可跳过签名的开关**：`APP_TRUST_OPERATOR_HEADER` 等旧开关已删除，`APP_OPERATOR_HMAC_SECRET` 缺失时
  应用启动即抛 `RuntimeError` 退出。签名实现见 `app/security.py`，调用方示例见 `tests/conftest.py::signed_headers`。

**入参校验**

- `qid` 必须匹配 `^[A-Za-z0-9_-]{1,64}$`，否则 **422**（FastAPI Path pattern，在渲染前拦截）。
- `render_document()` 中 `template_type` 走白名单枚举，`template_version` 限定 1–999 整数，非法 → `InvalidRenderRequest`（HTTP 422）。
- `context` 必须是 JSON 对象，所有键（含嵌套对象/数组元素）匹配 `^[a-z][a-z0-9_]{0,63}$`，否则 422（防模板语法注入）。
- 对象存储键始终由服务端用 uuid 生成；`documents` 回读再用键模式与组织归属双重校验，不接受外部路径。

错误体统一形如 `{"code": "...", "message": "...", "missing_keys": ["party_b", "end_date"]}`。

## 性能设计（AC4）

每次转换**复用同一个 LibreOffice user profile**（`SOFFICE_PROFILE_DIR`），不再为每次调用新建 profile：
在 Windows 上新建 profile 每次约 5 秒，是唯一致命的开销；复用后稳态单份合同约 2.5–3.0 秒。
同一 profile 同时只能被一个 soffice 进程持有，因此转换用**进程内 `threading.Lock` 串行化**
（多进程/多副本部署时按副本各自指定 `SOFFICE_PROFILE_DIR`，或每容器一个 worker）。
`SOFFICE_PREWARM=1` 时应用启动会用后台线程跑一次预热转换，使第一次真实请求也是稳态耗时。

## 对象存储

- `STORAGE_BACKEND=local`（默认，stub）：写 `STORAGE_LOCAL_ROOT`，原子替换（先写临时文件再 rename），并拒绝越界键；
- `STORAGE_BACKEND=s3`：boto3 连任意 S3 兼容端点，桶名与凭证**只从环境变量读**，缺失直接报错，不提供默认凭据。

**生产替换点**：`app/services/storage.py` 的 `S3ObjectStore`（换 MinIO/OSS/COS 只需改 endpoint 与签名版本），
`build_store()` 是唯一的构造入口；local stub 仅用于本机与 CI。

## 测试与实测结果

全部命令在仓库根目录执行；日志为 UTF-8 无 BOM。

### 1) 全量测试（含 AC4 性能用例）

```bash
python -m pytest -v > evidence/pytest.log 2>&1   # 或 python scripts/run_tests.py
```

实测（`evidence/pytest.log`，`exit=0`）：

```
105 passed in 117.34s (0:01:57)
```

证据日志已做脱敏：本机绝对路径替换为 `%USERPROFILE%` / `%PROJECT_ROOT%`，`JAVA_HOME` 与环境细节置为 `<redacted>`，`render-timings.json` 的 `soffice_binary` 记为 `soffice.com (auto-detected)`，不影响任何计时值。

其中 `test_operator_auth.py` 34 项覆盖签名缺失/格式/过期/重放/越权与 401/403/422 全部分支；
`test_perf.py` 为 AC4 的 20 次渲染用例（单条最慢，约 60 秒）。

### 2) PostgreSQL 16（pgvector）+ Alembic 迁移

在 PostgreSQL 16.16 / pgvector 0.8.7 的隔离 schema 上执行 `alembic upgrade head` 后跑测试（连接串运行时内存构造，不入仓库/日志）：

```bash
DATABASE_URL="postgresql+psycopg://.../dazi_test16?options=-csearch_path%3Dclawhunt_2422" \
  alembic upgrade head
DATABASE_URL="..." python -m pytest -q -m "not perf"
```

实测（`evidence/pg16-alembic.log` / `evidence/pytest-pg16.log` / `evidence/pg16-migration.log`）：

```
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_sales_doc_templates, create sales_doc_templates
INFO  [alembic.runtime.migration] Running upgrade 0001_sales_doc_templates -> 0002_operators, create operators
104 passed, 1 deselected in 67.64s (0:01:07)
alembic exit: 0 / pytest exit: 0 / alembic_version=[0002_operators]
```

（`1 deselected` 是被 `-m "not perf"` 显式过滤掉的 20 次渲染性能用例，不是失败。）

### 3) AC 自检（43 项全部 PASS：AC1–AC4 + 身份/入参校验 + 签名强制）

```bash
python scripts/ac_probe.py          # 退出码 0 表示全部 PASS
```

实测输出（完整表格见 `evidence/ac-states.log`，固定字段：AC、状态项、期望值、实测值、证据文件）：

```
AC1  missing_keys_listed         party_b,end_date   party_b,end_date   PASS
AC1  no_pdf_written_on_validation_error  4 -> 4      PASS
AC2  sample_count                >=15               24                 PASS
AC2  all_samples_match           0 failures         0 failures         PASS
AC3  extraction_tool             pdftotext or pymupdf  pdftotext      PASS
AC3  no_internal_words           底价/让利/审批 absent  leaked=none     PASS
AC3  cross_check_independent_tool same result        leaked=none (pymupdf) PASS
AC4  p95_seconds                 < 5.0              2.4092             PASS
SEC  unsigned_identity_401       401                401                PASS
SEC  identity_without_signature_401  401           401                PASS
SEC  wrong_signature_401         401                401                PASS
SEC  expired_timestamp_401       401                401                PASS
SEC  unknown_operator_signed_403 403                403                PASS
SEC  cross_owner_403             403                403                PASS
SEC  owner_200                   200                200                PASS
SEC  invalid_quote_id_422        422                422                PASS
SIG  replayed_signature_401      401                401                PASS
SIG  missing_secret_fail_fast    RuntimeError       RuntimeError       PASS
AC probe: 43/43 PASS (AC1-AC4 + SEC + SIG)   (EXIT=0)
```

## 逐条 AC 复现

### AC1 缺少 2 个必填变量时，异常列出这 2 个键名

- 入口/输入：`render_document("contract", 1, context)`，context 删掉 `party_b` 与 `end_date`；
- 操作：`python scripts/ac_probe.py`（probe_ac1）；
- 预期：抛 `TemplateVariableMissing`，`missing_keys == ["party_b","end_date"]`，消息含两个键名，**不产生 PDF**；
- 实测：```json
  {"exception": "TemplateVariableMissing", "missing_keys": ["party_b", "end_date"],
   "message": "template contract@1 is missing required variables: party_b, end_date",
   "objects_before": 4, "objects_after": 4, "pdf_written": false}
  ```
- 证据：`evidence/ac1-missing-vars.log`、`evidence/ac-states.log`；单测 `tests/test_validation.py`。

### AC2 中文大写金额 24 个样例（含零分、整数、跨万位）

- 入口/输入：`app/services/amount.py::to_chinese_upper(cents: int) -> str`，用例表 `tests/test_amount.py::CASES`；
- 操作：`pytest tests/test_amount.py` 或 `python scripts/ac_probe.py`；
- 预期：24/24 与期望字符串一致；覆盖零分（11 例）、整元（9 例）、跨万位（11 例）；
- 实测：`24` 个样例、`0 failures`，如 `0 -> 零元整`、`1000000 -> 壹万元整`、`123456 -> 壹仟贰佰叁拾肆元伍角陆分`；
- 证据：`evidence/ac2-amount-cases.log`（逐样例 expected/actual/PASS）。

### AC3 对外报价单 PDF 不含「底价」「让利」

- 入口/输入：`GET /api/sales/quotes/Q-2026-0001/pdf`，带签名身份三头（operator `sales_01`，等价 `render_document("quote", 1, quote_to_context(...))`）；
- 操作：渲染后用 **pdftotext** 提取 PDF 文本并断言；再用 **PyMuPDF** 独立提取同一份 PDF 复算一遍；
- 预期：两路提取结果都不含「底价」「让利」「审批」，也不含内部数值 10,200.00 / 68,800.00 / 8.5%，且含「报价单」「合同总额」「12,800.00」「441,600.00」；
- 实测：```
  底价  False  False
  让利  False  False
  审批  False  False
  present_ok_words: True
  ```
  （stderr 为空；pdftotext 文本 686 字符，PyMuPDF 文本 347 字符，两路结论一致）
- 证据：`evidence/ac3-quote-pdf.txt`（pdftotext 原文）、`evidence/ac3-quote-pdf-pymupdf.txt`（PyMuPDF 原文）、`evidence/ac3-pdftotext.log`（命令、退出码、两路结果对照）。

### AC4 单份合同 P95 < 5 秒（20 次）

- 入口/输入：`render_document("contract", 1, CONTRACT_CONTEXT)`，连续 20 次（`python scripts/render_bench.py`）；
- 预期：`p95 < 5.0`；
- 实测：```
  min 1.8520 / p50 2.1408 / p95 2.4092 / max 2.4438 / mean 2.1421   (samples=20, PASS)
  ```
  逐次耗时（秒）：2.2601, 2.1781, 2.1271, 1.9056, 2.1749, 2.0225, 1.8520, 2.1544, 2.0773, 2.0143,
  2.0631, 2.2197, 2.0611, 2.0682, 2.2622, 1.9362, 2.4092, 2.4438, 2.2475, 2.3640；
- 证据：`evidence/render-timings.json`（含全部 20 个值、统计量与 p95_pass）、`evidence/render-bench.log`。

> 该分布测于本机空闲时；早期「每次新建 profile」的实现实测 p95 7.11 s（FAIL），改用复用 + 预热后降到 2.41 s。
> 机器被其它任务占满时单次可能到 4.8 s，P95 仍低于阈值，但余量会变小。

## Docker

`Dockerfile` 基于 `python:3.11-slim`，`apt-get install`：

```dockerfile
libreoffice-writer libreoffice-core fonts-noto-cjk fonts-dejavu-core poppler-utils curl
```

headless 用法：`soffice --headless --convert-to pdf:writer_pdf_Export --outdir <dir> <docx>`，
并带 `-env:UserInstallation=file:///var/lib/salesdocs/lo-profile` 复用 profile；容器内 `SOFFICE_PREWARM=1`。
CMD 顺序：`alembic upgrade head && python -m app.seed && uvicorn app.main:app --port 8000`（容器内监听所有网卡）。

**如实说明**：交付机 Docker daemon 未运行，**本机未构建/未运行过该镜像**（`docker build` 未执行）；
Dockerfile 中的包名与命令来自 Debian 官方包与 LibreOffice 文档，运行时逻辑与已验证的本机实现相同。
请在 CI 或任意有 Docker 的机器上 `docker build -t sales-doc-render .` 复核。

## 对接点与 mock（如实说明）

- **报价单数据**：本单不依赖报价域工单，`app/services/quotes.py` 用 3 条虚构报价（`Q-2026-0001/0002/0003`）作桩，
  内部字段 `floor_price_cents`、`discount_rate_bps`、`approval_note`、`internal_margin_cents` 只存在于桩对象里，
  `quote_to_context()` 白名单对外输出。对接真实报价服务时替换 `get_quote()` 实现即可。
- **模板管理**：模板 docx 由 `scripts/build_sample_templates.py` 生成，`seed.py` 幂等写入表与对象存储；
  生产环境把 `file_key` 指向运营上传的真实 docx，`variables_schema` 由模板发布流程维护。
- **鉴权/多租户**：`org_id` 决定存储命名空间；本单未实现登录鉴权（无用户域依赖），接入时在路由层注入 `org_id` 与 `created_by`。
- **审批记录 PDF**：`approval_record` 模板与 schema 已可用，但未提供专用 HTTP 路由（本单只要求报价单接口）。
- **未使用 Redis / pgvector**：统一技术栈保留依赖与连接串配置，本单无缓存与向量检索需求，不连接。

## 安全与合规

- 配置与密钥**只从环境变量读取**；仓库内无平台 API key、无 GitHub/云厂商访问令牌、无 Bearer 认证头；构建时已用 `git grep` 扫全历史确认 0 命中。
- 不引入任何向境外发送数据的第三方 SDK；转换完全本地（LibreOffice）。
- 每个请求都先认证（operators 表）再授权（角色 / 组织 / 报价归属），鉴权失败不会触发渲染或对象写入；
- 入参白名单：qid 模式、模板类型枚举、版本范围、context 键名模式，全部在渲染前拦截；
- 落库前对模板填充值做 XML 转义；本地存储键做目录穿越校验。
- 全部样例为虚构主体（如「示例客户甲有限公司（虚构）」），不含真实企业/个人信息。

## 已知限制

1. 单进程内转换串行（共享 profile 的锁）；高并发需要多副本 + 每副本独立 `SOFFICE_PROFILE_DIR`，本单未做队列化排队与限流。
2. Windows 上必须用 `soffice.com`；代码已优先选择，Linux 镜像不受影响。
3. Docker 镜像未在本机构建验证（daemon 未运行）。
4. 水印为 VML 文本框而非 PDF 层水印，删除 docx 后再转换即消失；如需不可去除水印应在 PDF 层叠加。
5. `GET /api/sales/documents/{file_key}` 已加身份校验、键模式校验与组织归属校验（见「鉴权与入参校验」），但仍是内部便利接口；生产建议再叠加网关审计与限流。
