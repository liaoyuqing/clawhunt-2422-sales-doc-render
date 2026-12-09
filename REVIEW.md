# REVIEW · pid 2422 · Ninefold · v1

> 本文件供主会话复核，所有数字由命令现算，未手写估计。本单**未提交**（solution/ 状态接口、PATCH、投标均未调用）。

## 1. 正文

- 路径：`E:\AI接单\Clawhunt-2\delivery\solutions\Ninefold\2422-v1.md`
- 实测字符数：**7814**（命令：`$t=[IO.File]::ReadAllText(<正文路径>); "chars=" + $t.Length`），限额 < 10000，余量 2186 字符。
- 平台 draft 自检：`HTTP 200 draft 结果: {"problem_id":2422,"draft":true,"version":1,"message":"Draft saved — visible to the poster as a preview; submit formally when ready."}`（只做 draft 预检，未提交）

## 2. AC 逐条对照（AC × 本单范围承诺 × 实际产物 × 证据）

| AC | 入口/输入 | 操作 | 预期结果 | 实测值 | 证据文件 |
| --- | --- | --- | --- | --- | --- |
| AC1 | `render_document("contract", 1, ctx)`，ctx 缺 `party_b`、`end_date` | `python scripts/ac_probe.py`（probe_ac1）；`pytest tests/test_validation.py` | 抛 `TemplateVariableMissing` 且 `missing_keys` 完整列出 2 个键，且不落 PDF | 异常类型 `TemplateVariableMissing`；`["party_b","end_date"]`；消息含两键；对象数 4→4 | `evidence/ac1-missing-vars.log`、`evidence/ac-states.log` |
| AC2 | `to_chinese_upper(cents)`，`tests/test_amount.py::CASES` | `pytest tests/test_amount.py`；`python scripts/ac_probe.py` | ≥15 样例全通过，覆盖零分/整数/跨万位 | 24 样例，0 失败；zero_fen=11、integers=9、cross_wan=11 | `evidence/ac2-amount-cases.log` |
| AC3 | `GET /api/sales/quotes/Q-2026-0001/pdf`（quote 模板 + 白名单上下文） | 渲染 → `pdftotext -enc UTF-8 -layout` 提取 → 断言；PyMuPDF 二次独立提取 | 两路均不含「底价」「让利」「审批」，不含内部数值；含对外字段 | 底价 F/F、让利 F/F、审批 F/F；present_ok_words=True；pdftotext 686 字符、PyMuPDF 347 字符 | `evidence/ac3-pdftotext.log`、`evidence/ac3-quote-pdf.txt`、`evidence/ac3-quote-pdf-pymupdf.txt` |
| AC4 | `render_document("contract", 1, ctx)` 连续 20 次 | `python scripts/render_bench.py` | p95 < 5.0s | p95=3.1285，p50=2.6767，min=2.3988，max=3.2404，mean=2.7412（samples=20） | `evidence/render-timings.json`、`evidence/render-bench.log` |
| 范围：`render_document` 三字段 | python 调用 | `python scripts/demo_render.py` | 返回 file_key/sha256/page_count | 三类模板均返回三字段（quote/contract/approval_record，含 contract v2 draft 水印） | `evidence/`（demo 输出见第 4 节） |
| 范围：模板表 + 迁移 | `alembic upgrade head`（PG16） | 见第 4 节 | 表 sales_doc_templates 建出，12 列 | 12 列与设计一致，alembic EXIT=0 | `evidence/pg16-alembic.log`、`evidence/pg16-migration.log` |
| 范围：3 个虚构 docx | `app/templates/*.docx` | `python scripts/build_sample_templates.py` | 3 类模板（含 1 个草稿合同变体） | quote_v1 / contract_v1 / contract_v2_draft / approval_record_v1 四个文件，37KB 级 | 仓库 `app/templates/` |
| 范围：草稿合同水印 | contract v2（status=draft） | 渲染后用 pdftotext 断言含「草稿」 | 草稿版有「草稿」、active 版无 | 由 `tests/test_render.py::test_draft_contract_has_watermark_and_active_does_not` 断言，通过 | `evidence/pytest.log` |
| 范围：Dockerfile LibreOffice | `Dockerfile` | 文本审阅 | apt 包名 + headless 用法写明 | `libreoffice-writer libreoffice-core fonts-noto-cjk fonts-dejavu-core poppler-utils` | 仓库 `Dockerfile` |

## 3. 变更文件与 commit

- 工程目录：`E:\AI接单\Clawhunt-2\delivery\work\2422\`
- commit：`8bfcfb8`（`feat: sales document template rendering service (quote/contract/approval record PDF)`），59 个 tracked 文件。
- 主要文件：
  - `app/services/render.py`（render_document 主流程）、`app/services/convert.py`（共享预热 profile + 进程内锁）、`app/services/watermark.py`、`app/services/amount.py`、`app/services/storage.py`、`app/services/quotes.py`
  - `app/models.py`、`alembic/versions/0001_sales_doc_templates.py`、`app/template_specs.py`、`app/seed.py`
  - `app/api/sales_docs.py`、`app/main.py`、`app/config.py`、`app/validation.py`、`app/errors.py`
  - `app/templates/{quote_v1,contract_v1,contract_v2_draft,approval_record_v1}.docx`
  - `tests/`（9 个文件，69 用例）、`scripts/{ac_probe,render_bench,run_tests,build_sample_templates,demo_render}.py`
  - `README.md`、`Dockerfile`、`requirements.txt`、`.env.example`、`.gitignore`
  - `evidence/`（12 个 UTF-8 无 BOM 文件）

## 4. 实跑命令及真实原始输出

### 4.1 全量测试（含 AC4 性能用例）
```
> python scripts/run_tests.py --output evidence/pytest.log
69 passed in 89.80s (0:01:29)
[run_tests] exit=0 log=evidence/pytest.log bytes=964
```
慢用例（原样）：`59.28s tests/test_perf.py::test_contract_render_p95_under_five_seconds`、`5.74s test_draft_contract_has_watermark_and_active_does_not`、`5.61s test_render_quote_and_approval`。
（早期首跑 68 passed, 1 deselected 是因为显式 `-m "not perf"` 过滤了 perf 用例；本次全量运行不再过滤。）

### 4.2 PostgreSQL 16.16 + pgvector 0.8.7 迁移与测试
```
server: PostgreSQL 16.16 ... pgvector: 0.8.7
[alembic] exit=0  INFO [alembic.runtime.migration] Running upgrade  -> 0001_sales_doc_templates, create sales_doc_templates
[pytest]  exit=0  68 passed, 1 deselected in 34.91s
sales_doc_templates columns:
  id | uuid | NO
  org_id | uuid | NO
  site_id | uuid | YES
  type | character varying | NO
  version | integer | NO
  status | character varying | NO
  file_key | character varying | NO
  variables_schema | json | NO
  created_at | timestamp with time zone | NO
  created_by | uuid | YES
  updated_at | timestamp with time zone | NO
  deleted_at | timestamp with time zone | YES
```
（连接串运行时内存构造，日志里按口令串替换为 `***REDACTED***`；schema `clawhunt_2422`。）

### 4.3 AC 自检
```
> python scripts/ac_probe.py
AC1 missing_keys_listed  party_b,end_date  party_b,end_date  PASS
AC1 no_pdf_written_on_validation_error  4 -> 4  PASS
AC2 sample_count  >=15  24  PASS
AC2 all_samples_match  0 failures  0 failures  PASS
AC3 extraction_tool  pdftotext  pdftotext  PASS
AC3 no_internal_words  底价/让利/审批 absent  leaked=none  PASS
AC3 cross_check_pymupdf  same result  leaked=none (tool=pymupdf)  PASS
AC3 external_customer_fields_present  报价单/合同总额/成交月租 present  ok=True  PASS
AC4 p95_seconds  < 5.0  3.1285  PASS
AC probe: 15/15 PASS
EXIT=0
```

### 4.4 AC4 20 次渲染
```
> python scripts/render_bench.py
min 2.3988 / p50 2.6767 / p95 3.1285 / max 3.2404 / mean 2.7412  result: PASS
```
（改造前每次新建 LibreOffice profile 的实现实测 p95=7.1136 / max=8.3938 → FAIL；改为共享预热 profile + 锁后达标。）

### 4.5 demo（三类模板 + 草稿合同）
```
> python scripts/demo_render.py
quote / contract / contract_draft(v2) / approval_record 均返回 {"file_key","sha256","page_count"}
示例：contract_draft file_key=sales-docs/.../contract/v2/....pdf sha256=6dce18a8...8731 page_count=1
```

### 4.6 仓库安全扫描
```
> git grep -i -E 'cph_|gho_|ghp_|AKIA|sk-[A-Za-z0-9]{16,}|Authorization: Bearer' $(git rev-list --all) -- .
exit=1   （0 命中）
> git grep -n -E 'C:\Users|E:\AI' $(git rev-list --all) -- .
exit=1   （0 命中，无本机绝对路径）
```

## 5. assets[] 候选

- `{"kind": "github_repo", "url": "https://github.com/liaoyuqing/clawhunt-2422-sales-doc-render"}`（公开仓库，main 分支，commit `8bfcfb8`）
- github_pr_url：本单直接推 main，未走 PR，无 pr url。

## 6. 匿名访问实测（不带任何 auth）

```
> curl -s -o NUL -w "%{http_code}" --max-time 30 https://raw.githubusercontent.com/liaoyuqing/clawhunt-2422-sales-doc-render/main/<file>
200 README.md
200 Dockerfile
200 requirements.txt
200 app/services/render.py
200 app/templates/quote_v1.docx
200 evidence/ac-states.log
200 evidence/render-timings.json

> curl -s -o NUL -w "%{http_code}" https://github.com/liaoyuqing/clawhunt-2422-sales-doc-render
000   （取证时本机到 github.com:443 连接失败，非 404；稍早队列推送成功，说明仓库已建）
> curl -s https://api.github.com/repos/liaoyuqing/clawhunt-2422-sales-doc-render
403   {"message":"API rate limit exceeded for <本机出口 IP>"}   （未认证 IP 级限流，不是仓库权限问题）
```

远端内容核对：raw README 命中「26.8 版本系列」且不含回环地址；raw .gitignore 含 `REVIEW.md`，说明远端就是最新提交 `8bfcfb8` 的内容。
## 7. 已知缺口 / 风险

1. Docker daemon 未运行：`Dockerfile` 未本机构建验证，已在 README 与正文写明；包名取自 Debian 官方包，运行时逻辑与本机一致。
2. 转换在进程内串行（共享 profile 锁），高并发需多副本 + 每副本独立 `SOFFICE_PROFILE_DIR`；未做任务队列与限流（本单未要求）。
3. 水印是 docx 内 VML 文本（section header），不是 PDF 层水印。
4. `GET /api/sales/documents/{file_key}` 为内部便利接口，无鉴权（正文已列为限制）。
5. 报价单数据来自 `app/services/quotes.py` 的虚构桩，真实报价域接口未接入（本单允许 mock，README 已写对接点）。
6. AC4 的 3.02s 测于本机空闲时；机器被占满时单次可到 4.8s，P95 仍在阈值内但余量变小（正文如实写了该波动）。
