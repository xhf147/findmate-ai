# FindMate AI 第二阶段性能测试方案

| 项目 | 内容 |
|---|---|
| 文档编号 | FM-TP-2026-002 |
| 版本 | V1.0 |
| 编制 | 第七组 熊福霖 |
| 编制日期 | 2026-12-17 |
| 适用阶段 | 第二阶段（2026-11-19 至 2026-12-17） |
| 测试对象 | `ai.matcher.run_matching()`、`app.py` 的七个页面 |

## 1 目的与依据

本方案落实《软件需求规格说明书 V1.0》4.1 节的性能需求，并完成《需求统一讨论会会议纪要》表 5 行动项 6：
“编制匹配延迟与页面首屏的测试方案，写明数据规模与机器配置”。方案规定测什么、怎样计时、在什么数据规模与环境上测、
以及按什么规则判定通过，作为《第二阶段性能测试报告》的执行依据。

| 需求编号 | SRS 原文口径 | 本方案的数据规模 |
|---|---|---|
| NFR-PERF-001 | 1000 条报告下从提交到返回候选不超过 3 秒，不含首次模型下载与加载 | 基线 1000 条（500 失物 + 500 拾物） |
| NFR-PERF-002 | 本地运行环境冷启动后，七个页面首屏渲染不超过 2 秒 | 空库 0 条作为主判定；另以 1000 条作附加观察 |

## 2 范围

### 2.1 本次测试范围

1. **单次全量匹配延迟（NFR-PERF-001）**：测量一次的“提交到返回候选”的服务端路径，包括新报告文本向量化、
   写入报告、`run_matching()` 全量重算与按默认阈值 0.60 取回候选；不含首次模型下载/加载。
2. **页面首屏（NFR-PERF-002）**：在本地运行环境启动应用后，依次进入七个导航页面，测量每页首屏执行的耗时。
3. **512/5,000 条规模仅作可选探索性观察**：SRS 将 5,000 条列为 NFR-PERF-004 的规模目标；本阶段不把它当必过项，
   若执行则只报告结果，不作为验收判定。2026-12-30 已在 FM-TR-2026-003（`docs/test-report.md`）中完成 5,000 条规模评估。

### 2.2 不在本次范围

- NFR-PERF-003 智能搜索响应（另列）；NFR-PERF-004 的 5,000 条容量结论；中文描述 Top-5 命中率（P1 评测）；
- 浏览器兼容性、真实浏览器的 FCP/LCP 采集、移动端适配；
- 正确性或安全性复测；其回归以既有 pytest 套件为准。

> 2026-12-30 补充：NFR-PERF-003、NFR-PERF-004 的 5,000 条评估与浏览器级 FCP/LCP 已在《FindMate AI 第一版完整测试报告》
> （FM-TR-2026-003，`docs/test-report.md`）中按本方案同一口径执行；本方案的范围表述仍对应第二阶段 FM-TP-2026-002 的正式判定。

## 3 通过标准（操作化）

| 编号 | 测量对象 | 重复次数 | 判定规则 |
|---|---|---|---|
| PERF-001-A | 全量 `run_matching()` 耗时 | 预热 1 次后连续 5 次 | 记录全部样本、最小值、中位数、P95、最大值；中位数 ≤ 3.0 s 记通过 |
| PERF-001-B | 提交→候选（端到端服务端路径） | 5 次，每次换一条新报告 | 同上；中位数 ≤ 3.0 s 为 NFR-PERF-001 的判定依据 |
| PERF-002 | 七个页面各自的首屏 `AppTest.run()` | 每页 3 次 | 每页中位数 ≤ 2.0 s 且无异常方可通过；七页全部通过才算通过 |

任何运行出现未捕获异常都记为失败并保留原始输出。数值同时保留 4 位小数，不以四舍五入改变通过与否。
若中位数达标而个别样本超过 3.0 s，报告需显式给出最大值与原因分析，并在下一轮复测确认。

## 4 测试环境

测试在同一台本地机器、同一进程、同一代码版本上完成；结果只对下列环境成立。

| 项 | 取值 |
|---|---|
| 设备 | ASUS TUF Gaming F16 FX607JV |
| 操作系统 | Microsoft Windows 11 家庭版 中文版，版本 10.0.26300 |
| CPU | 13th Gen Intel(R) Core(TM) i7-13650HX，14 核 20 线程 |
| 内存 | 15.63 GB |
| Python | CPython 3.12.8（`findmate-ai/.venv`） |
| 关键依赖 | 以 `requirements-dev.txt` 安装的版本为准；实测版本见测试报告与结果 JSON |
| 运行方式 | 本地 PowerShell；Streamlit `AppTest`（进程内脚本渲染） |
| 模型 | `sentence-transformers/all-MiniLM-L6-v2`，运行前已缓存到本机；加载时间不计入 |
| 测量钟 | `time.perf_counter()` 单调高精度计时器 |

环境变化（CPU、依赖版本、数据规模）时须重测并在报告中更新环境表。

## 5 测试数据

使用**受控向量负载**（`--embedding-mode controlled`，默认）：固定随机种子 `20261217`，`--size 1000`、`--planted-pairs 200`。

- **规模**：1000 条报告（500 失物 + 500 拾物），16 个校园地点、8 个类别；
- **文本字段**：由 12 个物品族模板生成虚构物品名/描述（颜色、痕迹、地点按种子抽取），只用于填充满页面展示；
- **向量**：报告入库的 384 维向量由受控负载给定：未种入的向量是随机单位向量，对间余弦近似 0；由 `numpy.random.default_rng(20261217)` 生成。**它们不是模型对文本的编码**，只用于测时，不能用于评价匹配质量。
- **种入正例**：取失物与拾物的前 200 对，使配对余弦在 [0.50, 0.90] 且同类别、同地点，以触发 `semantic>=0.30` 的候选分支、元数据加权与写库；其余向量近正交。
- **提交路径的新报告**：仍走真实的 `embedding_for(...)`（`all-MiniLM-L6-v2`）单条推理，测完 `db.delete_item`，基线保持 1000 条；
- **去标识**：联系人均为 “Benchmark User i”、邮箱 `bench@example.com`、手机号为生成数字串，全部虚构；
- **隔离**：使用临时目录下的 SQLite，测试从不打开 `data/findmate.db`、不读写 `uploads/`，进程结束自动删除。
- **为什么正式基线不用真实文本嵌入**：预试验中 12 族模板 × 颜色的 1000 条文本有 105,284 / 250,000 对语义分 ≥0.30（42%）、≥0.60 共 917 条（含加权）、最高语义分 0.668，`run_matching` 单次超过 30 秒。该分布被公共句式显著拉高、不能代表实际报告，还会把页面候选撑爆。因此正式性能判定采用可控负载，把真实文本语义密度的问题单独记录，不改 3 s / 2 s 通过线。

可用 `--embedding-mode text` 复现真实嵌入模式（留给下一阶段的密度与阈值标定）。

## 6 测试步骤

### 6.1 准备

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

### 6.2 执行

在仓库根目录运行：

```powershell
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 1000 --repeats 5 --page-repeats 3 `
  --embedding-mode controlled --planted-pairs 200 `
  --output benchmarks\results\perf_1000.json
```

另跑空库首屏（主判定）与可选的 5000 条探索：

```powershell
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 0 --page-repeats 3 --skip-submit --output benchmarks\results\perf_0_pages.json
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 5000 --repeats 3 --page-repeats 1 --output benchmarks\results\perf_5000.json
```

### 6.3 计时边界

**PERF-001-A 全量匹配**：只把 `ai.matcher.run_matching()` 包在计时器内。先运行一次并记录
`first_run_cold_cache_sec`（首次会计算地点相似度缓存），随后连续计 5 次。结果中同时给出 `pairs_stored`。

**PERF-001-B 提交→候选**：每次依次计时下面四步，合计为端到端服务端路径耗时：

1. `embedding_for(name, description, category)`：新报告文本编码；
2. `db.add_item(..., embedding=vec)`：写入报告；
3. `run_matching()`：全部未结案配对的一次全量矩阵重算（含超阈值候选的元数据加权与写库）；
4. `db.list_matches("pending", 0.60)`：按界面默认阈值取回候选列表。

不包含照片上传、表单校验的人工操作时间、浏览器传输与页面重绘。模型已加载，不包含首次模型下载/加载。

**PERF-002 页面首屏**：用 `streamlit.testing.v1.AppTest.from_file("app.py")` 驱动真实 `app.py`；
先调用一次 `at.run()` 完成初始化（`cold_first_run_sec`，单独记录），再对侧栏七个导航项分别
`set_value(...)` 后只对 `at.run()` 调用计时，每页 3 次取中位数。若 `at.exception` 非空则记异常失败。

## 7 计量与记录

基准脚本把每次样本、最小值、中位数、P95、最大值、阈值与是否通过写入 JSON（UTF-8）；测试报告只引用 JSON 的原始数字，
并在其后附环境、数据构造、口径说明与后续改进项。建议同时保留运行命令与 Git 提交号；本次为本地离线快照，提交号见报告。

| 结果字段 | 含义 |
|---|---|
| `matching.samples_sec` | 5 次全量匹配原始耗时（秒） |
| `submit_to_candidates.samples_sec` | 5 次“提交→候选”端到端服务端耗时（秒） |
| `submit_to_candidates.embedding_sec` / `run_matching_sec` / `candidate_fetch_sec` | 各分段耗时 |
| `page_first_screen.pages[].samples_sec` / `median_sec` / `pass` | 每页 3 次及判定 |
| `page_first_screen.cold_first_run_sec` | 首次 app 运行（参考，不计入每页中位数） |
| `environment` | 系统、CPU、内存、Python 与依赖版本 |

## 8 风险与限制

| 风险 | 处理 |
|---|---|
| 受控向量负载不代表真实语义分布，不能评价匹配质量 | 报告给出构造与 `pairs_stored`，结论只对 1000 条 / 200 个种入对的负载成立；真实文本问题单列，不作效果结论 |
| AppTest 只测服务端脚本渲染，不等于浏览器 FCP/LCP | 报告明确把它作为“首屏渲染”的代理指标，浏览器绘制在后续阶段补测 |
| 机器温度、其他进程会波动 | 同机同 session 连续测；记录原始样本与最大值，变化时复测 |
| 缓存使后续调用偏快 | 首次冷缓存单列；判定用 5 次中位数并报告最大值 |
| 依赖版本漂移 | 在报告中记录实测版本；环境变化须重测 |
| 真实文本模板预试密度过高（105,284 对 ≥0.30）导致超时 | 仅作为下一阶段的阈值/密度标定线索，不作为通过或失败判定；正式基准不改通过线 |

## 9 交付物与追踪

- 本方案：`docs/performance-test-plan.md`；
- 可重复基准：`benchmarks/benchmark_performance.py`、`benchmarks/README.md`、`benchmarks/results/*.json`；
- 实测报告：`docs/performance-test-report.md`；
- 追踪：SRS NFR-PERF-001、NFR-PERF-002；会议纪要表 5 行动项 6；第 1 次报告 1.3 第 3 条。
