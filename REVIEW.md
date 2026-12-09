# 2422 · 交付复核包（身份 Ninefold）

生成时间：2026-12-09（Asia/Shanghai）。**本单不提交**：正文与仓库由主会话复核通过后再提交。

## 1. 交付正文

| 项 | 值 |
| --- | --- |
| 路径 | `E:/AI接单/Clawhunt-2/delivery/solutions/Ninefold/2422-v1.md` |
| 版本 | v1（本轮在 v1 上迭代，未新建 v2） |
| 实测字符数 | **9158**（< 10000） |
| 计量命令 | `$t = Get-Content -Raw -Encoding UTF8 'E:/AI接单/Clawhunt-2/delivery/solutions/Ninefold/2422-v1.md'; $t.Length` → `9158` |
| 链接扫描 | `http://` 0 命中；`localhost` 0；`0.0.0.0` 0；`(d{1,3}.){3}d{1,3}` 0；唯一 `https://` 为仓库地址 |

正文结构：一、依赖与运行环境（运行时/系统依赖、安装启动、mock 与账号权限说明、**1.4 身份与入参校验**）；二、逐条复现（AC1–AC4 + 交付物清单逐项兑现）；三、真实实测值；四、已知限制。

## 2. AC × 本单范围承诺 × 实际产物 × 证据 对照

| AC | 入口/输入 | 操作 | 预期结果 | 实测值 | 证据文件 |
| --- | --- | --- | --- | --- | --- |
| AC1 类型 | `render_document("contract", 1, ctx)`，ctx 删除 `party_b`、`end_date` | `python scripts/ac_probe.py` / `pytest tests/test_validation.py` | 抛 `TemplateVariableMissing` | exception_type = `TemplateVariableMissing` | `evidence/ac1-missing-vars.log`、`evidence/ac-states.log` |
| AC1 键名 | 同上 | 同上 | 异常中列出这 2 个键名 | `missing_keys = ["party_b","end_date"]`，message = `template contract@1 is missing required variables: party_b, end_date` | `evidence/ac1-missing-vars.log` |
| AC1 无副作用 | 同上 | 同上 | 校验失败不产生 PDF | objects_before 4 → objects_after 4，pdf_written=false | `evidence/ac1-missing-vars.log` |
| AC2 样例数 | `to_chinese_upper(cents)` 样例表 | `pytest tests/test_amount.py` | ≥15 样例 | 24 样例，0 failures（zero_fen=11 / integers=9 / cross_wan=11） | `evidence/ac2-amount-cases.log` |
| AC3 主断言 | `GET /api/sales/quotes/Q-2026-0001/pdf`，头 `X-Operator-Id: sales_01` | 渲染 → pdftotext 提取 → 断言 | 不含「底价」「让利」 | leaked=none（pdftotext，text_chars=686） | `evidence/ac3-pdftotext.log`、`evidence/ac3-quote-pdf.txt` |
| AC3 交叉验证 | 同一份 PDF | PyMuPDF 独立提取 → 同一断言 | 结论一致 | leaked=none（PyMuPDF，text_chars=347） | `evidence/ac3-pdftotext.log`、`evidence/ac3-quote-pdf-pymupdf.txt` |
| AC3 正向字段 | 同上 | 断言对外字段存在 | 含产品/成交月租/租期/免租/合同总额/押金 | present_ok_words=True；内部数值 10,200.00 / 68,800.00 / 8.5% 均不存在 | `evidence/ac3-quote-pdf.txt` |
| AC4 | `render_document("contract", 1, CONTRACT_CONTEXT)` ×20 | `python scripts/ac_probe.py`（内部调 render_bench） | P95 < 5s | p95 = **2.8476s**（min 2.2741 / p50 2.5518 / max 2.8984 / mean 2.5452，samples=20） | `evidence/render-timings.json`、`evidence/render-bench.log` |
| SEC 鉴权 | 缺失/非法头、未知/停用操作员、viewer、跨 owner | `python scripts/ac_probe.py`（security probe） | 401 / 401 / 403 / 403 / 403 / 403 | 全部命中预期值 | `evidence/auth-checks.log` |
| SEC 授权 | `sales_01`（owner）、`sales_lead_01` | 同上 | 200 | 200 / 200 | `evidence/auth-checks.log` |
| SEC 入参 | qid 非法与超长、template_version=0、template_type 越界、context 非对象/键非法 | 同上 | 422 | 422（HTTP）与 `E_INVALID_RENDER_REQUEST`（service 层） | `evidence/auth-checks.log` |
| SEC 文件键 | 目录穿越键、他 org 键 | 同上 | 404 / 403 | 404 / 403 | `evidence/auth-checks.log` |
| SEC 信任开关 | `APP_TRUST_OPERATOR_HEADER=0` | 同上 | 401 | 401 | `evidence/auth-checks.log` |

AC 汇总：`evidence/ac-states.log` 共 39 行（表头 6 行 + 33 行数据），**33/33 PASS，0 FAIL**；命令行汇总 `AC probe: 33/33 PASS (AC1-AC4 + SEC)`，EXIT=0。

## 3. 变更文件清单与 commit

本地仓库：`E:/AI接单/Clawhunt-2/delivery/work/2422`，`git ls-files` = **65** 个文件，工作树干净。

本次新增（6）：
- `app/security.py`：操作员身份解析、角色与归属校验、文件键白名单正则。
- `app/api/deps.py`：`get_operator` 依赖（按 `OPERATOR_HEADER_NAME` 读头）。
- `alembic/versions/0002_operators.py`：`operators` 表（down_revision = 0001_sales_doc_templates）。
- `scripts/security_probe.py`：18 条安全用例，写 `evidence/auth-checks.log`。
- `tests/test_operator_auth.py`：23 个鉴权/授权/入参用例。
- `evidence/auth-checks.log`：上述用例的原始输出。

本次修改（24）：`.env.example`、`Dockerfile`、`README.md`、`app/api/sales_docs.py`、`app/config.py`、`app/errors.py`、`app/main.py`、`app/models.py`、`app/seed.py`、`app/services/quotes.py`、`app/services/render.py`、`app/validation.py`、`scripts/ac_probe.py`、`tests/test_migration.py`、`tests/test_quote_api.py`、`tests/test_render.py`、`evidence/ac-states.log`、`evidence/ac3-pdftotext.log`、`evidence/pg16-alembic.log`、`evidence/pg16-migration.log`、`evidence/pytest-pg16.log`、`evidence/pytest.log`、`evidence/render-bench.log`、`evidence/render-timings.json`；另有 `evidence/ac3-quote-pdf-pymupdf.txt` 属上一轮新增。

commit：
- 本地：`5cf854c feat(security): operator authentication, role checks and input validation`（parent `8bfcfb8`）。
- 远端：`__REMOTE_COMMIT__`（队列 job `rq-mxflkleq-g4yxb3`，push_method=rest；远端由队列脚本重写提交，SHA 与本地不同属预期）。

## 4. 实跑命令与真实原始输出

### 4.1 用例收集（不落盘、不改证据）
```
$ python -m pytest --collect-only -q
94 tests collected in 0.21s
EXIT=0
```
按文件：test_amount.py=38、test_migration.py=1、test_models.py=5、test_operator_auth.py=23、test_perf.py=1、test_quote_api.py=4、test_render.py=9、test_storage.py=6、test_validation.py=7（合计 94）。

`1 deselected`（PG 那轮）说明：`pytest -m "not perf"` 显式过滤掉 `tests/test_perf.py` 的 AC4 20 次渲染用例（marker=perf），是过滤不是失败；本地全量跑包含该用例。

### 4.2 本地全量（原始输出 `evidence/pytest.log`）
```
首行: [pytest] exit=0
末行: 94 passed in 77.42s
最慢: 47.85s call     tests/test_perf.py::test_contract_render_p95_under_five_seconds
```

### 4.3 PostgreSQL 16.16 + pgvector 0.8.7（隔离 schema `clawhunt_2422`）
`evidence/pg16-alembic.log`：
```
PG: PostgreSQL 16.16 / pgvector 0.8.7 / schema clawhunt_2422
[alembic] exit=0
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_sales_doc_templates, create sales_doc_templates
INFO  [alembic.runtime.migration] Running upgrade 0001_sales_doc_templates -> 0002_operators, create operators
```
`evidence/pytest-pg16.log`：
```
[pytest] exit=0 (attempts=1) database=PostgreSQL 16.16 pgvector 0.8.7 schema=clawhunt_2422
93 passed, 1 deselected in 32.91s
```
首次 PG 全量遇到一次 `psycopg.errors.ConnectionTimeout`（远端库网络抖动，仅 1 个用例失败），重试后通过，已如实记录重试次数 attempts=1。

### 4.4 AC 自检（原始输出 `evidence/ac-states.log`，39 行）
```
# measured_at: 2026-12-09T11:43:25+0800
AC1	missing_keys_listed	party_b,end_date	party_b,end_date	PASS
AC2	sample_count	>=15	24	PASS
AC3	no_internal_words	底价/让利/审批 absent	leaked=none	PASS
AC4	p95_seconds	< 5.0	2.8476	PASS
SEC	cross_owner_403	403	403	PASS
SEC	trust_switch_off_401	401	401	PASS
```

### 4.5 AC4 20 次渲染（`evidence/render-bench.log`）
```
libreoffice: C:\Program Files\LibreOffice\program\soffice.com
   1  2.6065 ... 20  2.6204
min   : 2.2741
p50   : 2.5518
p95   : 2.8476
max   : 2.8984
result: PASS
```

### 4.6 仓库卫生
```
$ git grep -i -E 'cph_|gho_|ghp_|AKIA|sk-' $(git rev-list --all)   → 0 命中
$ git grep -i 'Authorization: Bearer' $(git rev-list --all)        → 0 命中
$ git status --porcelain                                          → 空
evidence/ 13 个文件：UTF-8、无 BOM（逐字节检查 bom=False）
```

## 5. assets[] 候选

```json
[{"kind":"github_repo","url":"https://github.com/liaoyuqing/clawhunt-2422-sales-doc-render","branch":"main"}]
```
未走 PR（`github_pr_url` 为空）：仓库由队列脚本直推 main。仓库含 README（依赖/运行/逐条测试与预期输出）、真实测试日志与 `evidence/` 目录。

## 6. 匿名访问实测（不带任何 auth）

__ANON_BLOCK__

## 7. solution/draft 自检

```
$ node "E:/AI接单/.dsh/skills/clawhunt-bidding/scripts/solution.mjs" Ninefold 2422 draft --text <正文全文>
HTTP 200（draft 已保存、未提交）
```
未调用 POST solution / PATCH problem / bid / withdraw。

## 8. 已知缺口（如实）
1. Docker 镜像未在本机构建（daemon 未运行），Dockerfile 仅作交付物，README 已注明。
2. LibreOffice 转换在进程内串行（共享 profile 的锁），高并发需多副本 + 每副本独立 `SOFFICE_PROFILE_DIR`，本单未做队列化限流。
3. 草稿水印是 docx 层 VML 文本框（所有 section header），不是 PDF 层水印。
4. `GET /api/sales/documents/{file_key}` 已加身份与键白名单校验，但仍是内部便利接口。
5. 取证时 `github.com` 网页域名偶发不可达，故匿名可读性以 `raw.githubusercontent.com` 逐文件 HTTP 200 证明（能取到内容即非私有/非 404）。
6. 鉴权为轻量操作员模型（`operators` 表 + 网关注入身份），不含登录/令牌签发；`APP_TRUST_OPERATOR_HEADER=1` 仅本地演示。
