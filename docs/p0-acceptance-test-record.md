# FindMate AI P0 验收用例执行记录

> **仓库补充回归（`c4eee6a`）**。课程验收以附件 10《软件测试计划 V1.0》附录 B 为准：2026-12-28 按 `7e00347` 执行 16 项。
> 本文记录 12 月 30 日同一组 AC 编号的自动化复核，不另计 16 项验收，也不是独立的课程附件。见[版本与用例对照](software-test-plan.md)。

| 项目 | 内容 |
|---|---|
| 文档编号 | FM-AR-2026-001 |
| 版本 | V1.0 |
| 编制 | 第七组 熊福霖 |
| 执行日期 | 2026-12-30 |
| 依据 | 《软件需求规格说明书 V1.0》9.2 表 21（AC-P0-01～AC-P0-16）、9.4 非功能验收、8.3 测试交付 |
| 被测对象 | FindMate AI 第一版：app.py 七个页面、ai/matcher.py、ai/embedder.py、utils/validation.py、utils/files.py、utils/auth.py、database/db.py |
| 自动化用例 | tests/test_acceptance_p0.py（16 条，函数名与 AC 编号一一对应） |
| 执行环境 | Microsoft Windows 11 10.0.26300；i7-13650HX（14 核 20 线程）；内存 15.6 GB；CPython 3.12.8；streamlit 1.68.0；sentence-transformers 6.3.0；torch 2.15.0；scikit-learn 1.10.0；numpy 2.5.5；pandas 3.1.2；Pillow 13.0.0；pytest 9.2.0；模型 sentence-transformers/all-MiniLM-L6-v2（本地缓存，加载耗时不计入业务断言） |
| 执行命令 | .venv/Scripts/python.exe -m pytest tests/test_acceptance_p0.py -q（全量：python -m pytest -q） |
| 执行结果 | 16 passed / 0 failed；全量 62 passed in 41.46 s（JUnit：tests=62, failures=0, errors=0, skipped=0） |
| 原始记录 | 测试工作区留存：pytest_results_final_20261230.xml、pytest_full_final_20261230.log；仓库复核见 [CI 记录](https://github.com/xhf147/findmate-ai/actions/runs/52743974928) |

## 1 执行结论

按 SRS 9.5 的验收判定规则，**P0 功能验收用例 AC-P0-01 至 AC-P0-16 共 16 条全部通过**；
自动化回归 62 条全部通过，编译检查 python -m compileall 退出码 0。P0 用例覆盖表单校验（01～06）、
合法提交与候选返回（07）、语义配对与置信度一致（08）、低语义丢弃（09）、阈值实时筛选（10）、
语义搜索（11）、编辑后重算（12）、后台锁定（13）、结案与重开（14）、联系方式隐私（15）和模型降级提示（16）。

测试全部在隔离的临时 SQLite 与临时上传目录中执行，不读写 data/findmate.db、uploads/ 与真实联系方式；
演示与测试数据均为虚构（@example.com、0300000xxxx）。用例既驱动真实 app.py（Streamlit AppTest，
执行页面脚本与控件交互），也直接校验 ai.matcher / database.db 的落库结果；语义相关的 07、08、11、12 使用
真实 all-MiniLM-L6-v2 模型，09、10、14 使用受控向量以获得确定的分数边界。首次全量 58 passed（42 条既有 + 16 条 P0）
后补充 4 条非功能用例，最终 62 passed in 41.46 s。

## 2 逐条执行记录

| 编号 | 验收场景 | 预期结果（SRS） | 自动化用例（tests/test_acceptance_p0.py） | 实测结果（2026-12-30） | 判定 |
|---|---|---|---|---|---|
| AC-P0-01 | 物品名只填 2 个字符 | 拒绝提交，字段下方提示最少字数，已填内容保留 | test_ac_p0_01_item_name_with_two_chars_is_rejected_and_input_kept | 其余字段合法、物品名填 "ab" 提交：错误框提示 "Item name must be at least 3 characters."；数据库 0 条；输入保留（名称仍为 "ab"，联系人仍为 "Sara Khan"）。 | 通过 |
| AC-P0-02 | 描述只填 5 个字符 | 拒绝提交并提示，不写入数据库 | test_ac_p0_02_description_with_five_chars_is_rejected_and_not_written | 描述填 "abcde" 提交：提示 "Description must be at least 10 characters (colour, brand, marks) - detailed text gives better matches."；数据库 0 条；描述输入保留。 | 通过 |
| AC-P0-03 | 邮箱填 "abc123" | 提示须同时包含 "@" 与 ".com" | test_ac_p0_03_email_without_at_and_com_is_rejected_with_format_hint | 邮箱填 "abc123" 提交：提示 "Email must contain '@' and '.com' (e.g. name@example.com)."；数据库 0 条。 | 通过 |
| AC-P0-04 | 手机号填 10 位数字 | 提示位数不符，不提交 | test_ac_p0_04_ten_digit_phone_is_rejected_with_11_digit_hint | 手机号填 "0300123456"（10 位）提交：提示 "Contact number must be exactly 11 digits (numbers only, no spaces, + or dashes)."；数据库 0 条。 | 通过 |
| AC-P0-05 | 日期选择明天 | 提示不能选择未来日期 | test_ac_p0_05_tomorrow_date_is_rejected_as_future | 日期控件上限为今天（max=2026-12-30）；在 AppTest 中强制写入明天会被夹回今天（2026-12-30），未来日期无法提交；与表单相同的校验函数对明天返回 "The date cannot be in the future."；数据库 0 条。 | 通过 |
| AC-P0-06 | 上传 8 MB 的 PNG | 拒绝上传并提示上限 5 MB | test_ac_p0_06_oversized_png_is_rejected_with_5mb_hint | 对 8 MB 级 PNG 调用表单同款 utils.files.save_image：返回 (None, "Image is larger than 5 MB.")；未在临时上传目录写入任何文件。 | 通过 |
| AC-P0-07 | 合法填写失物表单并提交 | 写入报告、生成向量、返回候选并清空表单 | test_ac_p0_07_valid_report_is_saved_embedded_shows_candidate_and_clears_form | 用 AppTest 先在拾物页提交 "Dark billfold"，再在失物页提交 "Black leather wallet"：两条均写入数据库（含 384 维 float 向量）；失物提交后页面显示 "potential match(es) found" 与候选 "Dark billfold"；提示 "Report #2 submitted successfully. The form is cleared for your next report."；新表单键 lost_1_name/desc/email/phone 全部为空。 | 通过 |
| AC-P0-08 | 提交两条语义相近的失物与拾物 | 出现在对方候选列表，分数与置信度一致 | test_ac_p0_08_similar_pair_appears_in_both_candidate_views_with_consistent_score | 真实模型：钱包对语义分 semantic=0.7089、同类别、地点相似度 0.4449，综合分 score=0.7089+0.05+0.04×0.4449=0.7767；独立复算与入库分数一致（误差<1e-6）；置信度 High（阈值 0.75/0.60 边界另测：0.75→High、0.7499→Medium、0.60→Medium、0.5999→Low）；失物提交后返回候选，Match Results 卡片显示双方名称、"HIGH CONFIDENCE"、78% 环与 "Semantic similarity 71%"。 | 通过 |
| AC-P0-09 | 语义分明显不足的两条报告 | 配对被丢弃，任何类别／地点加权都不使其出现在列表 | test_ac_p0_09_low_semantic_pair_is_dropped_even_with_max_metadata_bonus | 受控向量余弦 0.25（<0.30）、同类别且强制地点相似度 1.0（最大加权）：combined_score(0.29, True, 1.0) 仍为 0.29；run_matching() 写入 0 对；pending 列表在阈值 0.0 与 0.30 下均为空。 | 通过 |
| AC-P0-10 | 拖动阈值滑块由 0.60 至 0.75 | 列表实时缩短，剩余项分数均≥0.75 | test_ac_p0_10_threshold_slider_from_060_to_075_narrows_list_to_scores_above_075 | 预置 4 个候选（0.82/0.70/0.62/0.55）：默认阈值 0.60 显示 "3 potential match(es)" 与 ≥60% 提示（0.82/0.70/0.62）；滑块设为 0.75 重跑后显示 "1 potential match(es)" 与 ≥75% 提示，仅 0.82 一项可见（82% 环），0.70/0.62/0.55 均不显示；剩余分数 [0.82] 全部≥0.75。 | 通过 |
| AC-P0-11 | 智能搜索输入整句描述 | 返回排序结果，无需命中关键词 | test_ac_p0_11_smart_search_ranks_by_meaning_without_keyword_overlap | 真实模型 + 3 条拾物报告；查询 "I lost my wallet, it is dark leather and holds my credit cards and student ID."，数据集中不含 "wallet" 与 "student id"；结果按语义相似度降序：Dark billfold 0.6487、Glass water bottle 0.1880、Red umbrella 0.1641；页面过滤 <0.2 后显示 1 条结果，卡片顺序与 semantic_search 排序一致，首条为 Dark billfold（65% 环）。 | 通过 |
| AC-P0-12 | 编辑本人报告后刷新候选 | 向量与配对同步更新，其他报告不受影响 | test_ac_p0_12_edit_own_report_updates_its_vector_and_matches_leaving_others_untouched | 用 AppTest 在 Manage Reports 以 sara@example.com 找到 1 条失物，将 "Black leather wallet" 改为 "Red canvas tote bag"（新描述与地点）：保存成功提示；数据库中该条 name/description/embedding 已更新，新向量与对新文本重新编码的余弦≈1.0（误差<1e-4）；其余 3 条报告的全部字段与向量逐字节不变；钱包—钱包候选的语义分相对原值下降超过 0.05（重算后不再是高分候选）；另一对 iPhone 13—Apple smartphone 的 semantic/score/status 完全不变。 | 通过 |
| AC-P0-13 | 未配置口令时输入任意口令 | 后台保持锁定并显示配置步骤 | test_ac_p0_13_admin_stays_locked_when_no_password_configured_and_shows_setup_steps | 不提供 secrets 与环境变量，并预置 is_admin=True 的会话：进入 Admin Dashboard 后 is_admin 被置 False；显示 "No admin password is configured." 与配置步骤（.streamlit/secrets.toml 的 ADMIN_PASSWORD、环境变量 FINDMATE_ADMIN_PASSWORD、Then restart the app）；页面不提供口令输入框、不显示 "Sign out of admin" 或 "Mark as resolved"，任意口令都无法解锁。 | 通过 |
| AC-P0-14 | 管理员结案一条报告 | 该报告退出候选与匹配范围；重新打开后恢复 | test_ac_p0_14_resolve_closes_case_and_reopening_both_reports_restores_matches | 预置 1 对 pending 候选（受控向量 cos=1、地点加权 0.5、score=1.0）并用管理员口令登录；点击 "Mark as resolved" → 确认对话框 "Yes, resolve"：匹配状态 resolved，失物与拾物两条报告均 resolved，pending 候选为空；Match Results 显示 "No potential matches"，不再出现 "Lost wallet"。在后台重新打开失物（Re-open report ID）：失物 open、拾物仍 resolved、候选仍为空；再重新打开拾物：两条均 open，run_matching 自动重算并恢复同一对候选（score 与原值一致），Match Results 重新显示 "Lost wallet"。 | 通过 |
| AC-P0-15 | 普通用户浏览任意页面 | 界面任何位置都不出现他人邮箱与手机号 | test_ac_p0_15_public_pages_never_expose_other_peoples_email_or_phone | 预置 4 条报告（4 个个人邮箱、4 个 11 位手机号、2 对候选），逐页打开 Dashboard、Report Lost/Found、Match Results、Smart Search、Manage Reports：所有可见文本（markdown/提示/错误/说明文字/表格）均不含任何邮箱与手机号；Manage Reports 用 sara 自己的邮箱查询只显示其 1 条报告，不出现其他 3 人邮箱，全部手机号均不出现；未配置口令的 Admin Dashboard 也不出现任何联系方式。 | 通过 |
| AC-P0-16 | 删除模型缓存后启动应用 | 提示下载失败原因与恢复步骤，上报与检索仍可用 | test_ac_p0_16_missing_model_cache_shows_reason_and_recovery_steps_and_resumes | ① 独立子进程使用空缓存 + 离线模式启动：get_model 抛出 ModelLoadError，消息含失败原因、Recovery steps、"pip install -r requirements.txt" 等恢复步骤；② 进程内通过 AppTest 模拟同一不可用状态：提交合法失物报告时提示 "Report not saved: the AI model could not be loaded." + 原因 + 4 步恢复指引，表单内容保留，数据库未留下缺向量的半成品记录（仍只有预置的 1 条）；Smart Search 提示 "The AI model could not be loaded." + 原因 + 恢复步骤；其余页面（0/2/3/5）无异常；③ 模型恢复后无需重启：同一查询再次点击 Search 返回按语义排序的结果（含 Dark billfold），保留下来的表单再次提交成功并写入 384 维 float 向量（长度 384），数据库共 2 条。 | 通过 |

## 3 执行说明与边界

1. **日期控件口径（AC-P0-05）**：表单日期控件的 max 为今天，正常浏览器操作无法选择明天；即使绕过控件强制写入，AppTest/浏览器值也会被夹回今天。服务端同一校验函数对未来日期返回明确提示，因此从"不可选 + 校验拒绝 + 不落库"三层满足该用例。
2. **结案与重开口径（AC-P0-14）**：结案会同时关闭配对双方的报告；后台"All reports"按报告 ID 重新打开。只重开一方时仍不会形成新的 open×open 配对；把双方都重新打开后 run_matching 自动恢复候选。这是当前实现的既定行为，已在记录中如实说明。
3. **模型降级口径（AC-P0-16）**：模型不可用期间不写入缺少向量的报告，与 NFR-REL-001"报告写入与向量入库在同一事务内完成，失败不得留下缺向量的记录"保持一致；页面不崩溃、已填内容保留、原因与恢复步骤完整展示，模型恢复后无需重启即可继续上报与检索。
4. **阈值滑块（AC-P0-10）**：AppTest 通过 set_value(0.75) 触发与拖动滑块相同的重跑逻辑；服务端列表过滤与页面显示结果均已断言。浏览器基准测量首屏与切页，不作为真实拖动的证据。
5. **模型与数据**：07、08、11、12 使用真实 all-MiniLM-L6-v2；09、10、14 使用受控向量复现分数边界；所有邮箱、手机号、姓名均为虚构测试数据；不读写真实数据库与上传目录。
6. **与 SRS 追踪**：16 条编号对应 SRS 表 21；非功能项 SEC-001/002/003、PRI-001/002/003、REL-001/002、PERF-001/002/003/004 的执行证据见《FindMate AI 完整测试报告》（docs/test-report.md）。
7. **联系方式（AC-P0-15）**：上表为当时文本扫描结果，扫描范围不含控件值。复核时发现旧版编辑框会预填已存手机号。现已将编辑框纳入断言，改用留空保留、填新号替换的方式，不再回填原号。邮箱查询仍不验证身份（KI-04）。
