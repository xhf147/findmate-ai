# FindMate AI 第二阶段性能测试报告

| 项目 | 内容 |
|---|---|
| 文档编号 | FM-TR-2026-002 |
| 版本 | V1.0 |
| 编制 | 第七组 熊福霖 |
| 测试日期 | 2026-12-17 |
| 测试方案 | 《FindMate AI 第二阶段性能测试方案》FM-TP-2026-002（`docs/performance-test-plan.md`） |
| 被测对象 | `ai.matcher.run_matching()` 与 `app.py` 七个页面 |
| 原始结果 | `benchmarks/results/perf_1000.json`、`benchmarks/results/perf_0_pages.json` |

## 1 测试摘要

| 指标 | 数据规模 | 实测 | 阈值 | 判定 |
|---|---|---|---|---|
| NFR-PERF-001 提交→候选（服务端路径） | 1000 条报告 | 中位 **0.1673 s**，最大 0.1743 s | ≤ 3.0 s | **通过** |
| NFR-PERF-001 全量 `run_matching()`（辅助） | 1000 条报告 | 中位 0.0946 s，最大 0.1383 s | ≤ 3.0 s | 参考，通过 |
| NFR-PERF-002 七页首屏（空库，主判定） | 0 条报告 | 七页中位最大 0.0111 s | ≤ 2.0 s | **通过** |
| NFR-PERF-002 七页首屏（附加观察） | 1000 条报告 | 七页中位最大 0.0836 s | ≤ 2.0 s | 附加观察，全部通过 |

结论：在本文第 2 节环境、第 3 节受控负载数据上，NFR-PERF-001 与 NFR-PERF-002 均通过，且距离阈值有较大余量。
该结论只针对受控向量负载的算法耗时，不用于评价匹配准确率；5,000 条规模、智能搜索与浏览器级 FCP/LCP 已在 2026-12-30 的《FindMate AI 第一版完整测试报告》（FM-TR-2026-003，`docs/test-report.md`）中补充测量。

## 2 测试环境

| 项 | 实测值 |
|---|---|
| 设备 | ASUS TUF Gaming F16 FX607JV |
| 操作系统 | Microsoft Windows 11 家庭版 中文版，版本 10.0.26300 |
| CPU | 13th Gen Intel(R) Core(TM) i7-13650HX，14 核 20 线程 |
| 内存 | 15.6 GB（系统报告 15.63 GB） |
| Python | CPython 3.12.8（`findmate-ai/.venv`） |
| 关键依赖 | streamlit 1.68.0、sentence-transformers 6.3.0、torch 2.15.0、scikit-learn 1.10.0、numpy 2.5.5、pandas 3.1.2、Pillow 13.0.0、pytest 9.2.0 |
| 模型 | sentence-transformers/all-MiniLM-L6-v2（本地缓存；加载耗时 10.9726 s，已排除） |
| 计时 | `time.perf_counter()`；结果 JSON 的 `environment.captured_at` 为 2026-12-17T14:05:07+0800 |

环境仅代表这台机器与这组依赖版本；换机或升级依赖须重测。

## 3 测试数据与口径

按 FM-TP-2026-002 第 5、6 节执行，正式判定使用 `--embedding-mode controlled`（默认）：

- **规模**：1000 条报告（失物 500、拾物 500），种子 `20261217`；8 个类别、16 个地点，全部虚构；
- **受控向量**：每条的 384 维向量是固定种子生成的单位向量；取前 200 对失物/拾物，令它们余弦在 [0.50, 0.90]、
  同类别同地点（种入正例），其余向量近正交。随机向量**不是**模型对文本的编码，只用于制造可控负载，
  **不能用来评价匹配质量**；
- **文本字段**：由 12 个物品族模板生成，仅用于页面展示；
- **提交路径的新报告**：走真实的 `embedding_for(...)` 单条推理（all-MiniLM-L6-v2），写完即删，基线保持 1000 条；
- **隔离**：全程使用临时目录 SQLite，从不打开 `data/findmate.db`，不读写 `uploads/`；
- **通过线**（来自 SRS 4.1）：NFR-PERF-001 的“提交到返回候选”≤3.0 s（不含首次模型下载/加载）；
  NFR-PERF-002 的七页首屏 ≤2.0 s。重复取中位数，任一未捕获异常记失败。

### 3.1 为什么正式基线采用受控向量负载

预试验（`--embedding-mode text`，12 族模板 1000 条）显示：250,000 对中有 **105,284 对**语义分 ≥0.30（42.1%），
综合分 ≥0.60 的有 **917 条**，最高语义分 0.6677；单次 `run_matching()` 超过 30 秒（已中止）。
这是模板句式高度同质造成的压力上限，不代表真实报告分布，也不是性能合格的判定数据。
因此按方案：正式判定用可控向量负载（本文数字），把真实文本的阈值/密度问题记录为下一阶段待办；**3 s / 2 s 通过线保持不变**。

## 4 测试结果

### 4.1 NFR-PERF-001：1000 条报告的提交→候选延迟

| 测量项 | 次数 | 最小值 | 中位数 | P95 | 最大值 | 阈值 | 判定 |
|---|---|---|---|---|---|---|---|
| 全量 `run_matching()`（次次全量重算） | 5 | 0.0920 s | 0.0946 s | 0.1383 s | 0.1383 s | ≤3.0 s | 通过 |
| 提交→候选（服务端路径） | 5 | 0.1529 s | **0.1673 s** | 0.1743 s | 0.1743 s | ≤3.0 s | **通过** |

**原始样本（秒）**

- 全量 `run_matching()`：0.1383、0.0920、0.0928、0.0955、0.0946（首次冷缓存另记 0.2776，不计入上述 5 次）
- 提交→候选：0.1743、0.1707、0.1607、0.1673、0.1529

**提交→候选的分段（5 次中位数）**

| 阶段 | 中位耗时 |
|---|---|
| `embedding_for` 新报告文本编码 | 0.0109 s |
| `db.add_item` + `run_matching()`（含写候选） | 0.1498 s |
| `db.list_matches("pending", 0.60)` 取候选 | 0.0047 s |

每一轮 `run_matching()` 存下的待核验候选均为 **200** 对，与种入对数一致（`pairs_stored_per_run=[200,200,200,200,200]`）。
中位 0.1673 s 约为阈值 3.0 s 的 5.6%，余量约 2.83 s。

### 4.2 NFR-PERF-002：七个页面首屏

**主判定：空库（0 条报告），每页 3 次 AppTest.run()，取中位**

| 页面 | 3 次中位（秒） | 最大值（秒） | 判定 |
|---|---|---|---|
| 仪表盘 Dashboard | 0.0091 | 0.0093 | 通过 |
| 报告丢失物品 Report Lost Item | 0.0082 | 0.0222 | 通过 |
| 报告已找到的项目 Report Found Item | 0.0111 | 0.0327 | 通过 |
| 比赛结果 Match Results | 0.0091 | 0.0092 | 通过 |
| 智能搜索 Smart Search | 0.0080 | 0.0083 | 通过 |
| 管理报告 Manage Reports | 0.0070 | 0.0073 | 通过 |
| 管理仪表板 Admin Dashboard | 0.0092 | 0.0277 | 通过 |

七页全部通过；首次 `at.run()`（cold_first_run）为 0.5133 s（参考值，不计入逐页中位）。

**附加观察：1000 条报告（200 个候选），每页 3 次 AppTest.run()**

| 页面 | 3 次中位（秒） | 最大值（秒） | 最后一次 markdown 元素数 | 判定 |
|---|---|---|---|---|
| 仪表盘 Dashboard | 0.0836 | 0.0906 | 1203 | 通过 |
| 报告丢失物品 Report Lost Item | 0.0137 | 0.0347 | 8 | 通过 |
| 报告已找到的项目 Report Found Item | 0.0090 | 0.0100 | 8 | 通过 |
| 比赛结果 Match Results | 0.0265 | 0.0277 | 201 | 通过 |
| 智能搜索 Smart Search | 0.0088 | 0.0090 | 7 | 通过 |
| 管理报告 Manage Reports | 0.0068 | 0.0070 | 7 | 通过 |
| 管理仪表板 Admin Dashboard | 0.0083 | 0.0086 | 6 | 通过 |

首次 `at.run()` 为 0.4073 s（参考值）。1000 条时 Dashboard 的 markdown 元素从空库 7 个增至 1203 个、
Match Results 从 8 个增至 201 个，说明 AppTest 确实加载并渲染了 200 个候选与 1000 条报告，而非空转。

## 5 偏差、异常与限制

1. **受控向量不等于语义数据**：随机单位向量与种入对只用于制造稳定负载；本报告不给出准确率、召回率或阈值合理性的结论。
2. **真实文本预试的超时**：同质模板文本产生的 105,284 个 ≥0.30 候选使 `run_matching` 超过 30 s，
   且 917 个 ≥0.60 候选会拖垮页面。它是下一阶段应做中文阈值标定、限制候选列表、优化候选写入的线索，
   不计入本次通过判定，也不能当成对真实数据的性能承诺。
3. **AppTest 是服务端脚本渲染代理**：不包含浏览器网络、字体、布局绘制与 FCP/LCP，不能单独证明真实浏览器首屏 ≤2 s；
   浏览器级 FCP/LCP 与七页切换测量已于 2026-12-30 在 `docs/test-report.md` 6.4 节补充（Edge 159，`benchmarks/results/browser_pages_empty.json`）。
4. **后续验证范围**：NFR-PERF-003（智能搜索 1 s）与 NFR-PERF-004（5,000 条）已在 `docs/test-report.md` 补充并通过评估；
   移动端兼容性与 Edge 之外的浏览器仍属后续验证范围。
5. **模型加载耗时已排除**：本机已缓存 all-MiniLM-L6-v2，加载 10.9726 s 单独记录，不计入两项性能的判定。
6. **测量为单机单进程**：同机同场次连续测；温度、后台进程与依赖版本变化都可能改变绝对数字，换环境须重测。

## 6 回归验证

运行 `.\.venv\Scripts\python.exe -m pytest -q --durations=10`：**42 passed, 1 warning in 37.98 s**。
覆盖既有校验、口令加载、AppTest 七页烟测、管理员登录与新增的侧栏固定提示用例；测试使用临时数据库。
警告为 Windows 上 Hugging Face 缓存符号链接降级提示，不影响测试结果。
2026-12-30 补充 P0 验收用例（16 条）与非功能用例（4 条）后，全量回归为 **62 passed in 41.46 s**，详见 `docs/test-report.md`。

## 7 复现

```powershell
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 1000 --repeats 5 --page-repeats 3 `
  --embedding-mode controlled --planted-pairs 200 `
  --output benchmarks\results\perf_1000.json
.\.venv\Scripts\python.exe benchmarks\benchmark_performance.py `
  --size 0 --page-repeats 3 --skip-submit --output benchmarks\results\perf_0_pages.json
```

本机因 Hugging Face 直连受限，运行时另设 `HF_ENDPOINT=https://hf-mirror.com`、`NO_PROXY=hf-mirror.com,localhost,127.0.0.1`、
`HF_HUB_DISABLE_XET=1` 以取得模型；这些只影响环境准备，不影响计时。

## 8 追踪

依据 SRS 4.1 表 12（NFR-PERF-001、NFR-PERF-002）与《需求统一讨论会会议纪要》表 5 行动项 6；
方案 FM-TP-2026-002；原始 JSON 为最终事实来源。
