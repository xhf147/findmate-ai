# FindMate AI GitHub 贡献核查说明（含推送后补记）

- 初始核查时间：2026-12-17（Asia/Shanghai，推送前）
- 推送后补记：2026-12-17 14:16（Asia/Shanghai）
- 核查对象：https://github.com/alpha5-rdx/findmate-ai 及其公开 fork
- 数据来源：GitHub REST API（仓库、提交、贡献者、分支、fork、Issue、PR、Release、tag、milestone、Actions workflow、用户公开事件）及本地 git push 结果
- 用途：第七组第 2 次进展报告的个人工作依据核对

## 0 最新状态（2026-12-17 推送后，以本节为准）

- **已同步**：2026-12-17 06:15 UTC，向 `xhf147/findmate-ai` 的 `main` 推送 4 个阶段提交，远端 main 从 `efe28bd` 前进到 **`66b37b8`**；随后为把本说明的推送后补记纳入仓库，又追加 1 个 docs 同步提交，**当前 HEAD 以 GitHub 仓库页为准**。
- 提交（旧→新）：

| SHA | 提交信息 | 文件数 |
|---|---|---:|
| 06ce6ca | test(perf): add stage-2 performance test plan, benchmark and results | 6 |
| 676555a | ci: add GitHub Actions and issue/PR templates | 4 |
| f72895e | fix(ui): add Chinese ownership disclaimer to sidebar | 2 |
| 66b37b8 | docs: add GitHub contribution audit for stage 2 | 1 |

- **作者**：4 个阶段提交 author 名均为“熊福霖”，邮箱 `339416553+revive67@users.noreply.github.com`；GitHub 的 commit.author.login 为 **revive67**。Contributors 接口在首批提交后为 `alpha5-rdx` 8 次、`revive67` 4 次，追加 docs 同步提交后 revive67 再加 1。
- **范围**：仅熊福霖第二阶段改动（11 个新增文件 + 2 个修改文件，`change_manifest.md`），未改 `ai/`、`database/`、`utils/` 等其他成员模块。
- **未动上游**：`alpha5-rdx/findmate-ai` main 仍为 `efe28bd`；`Luoweb568/findmate-ai` main 仍为 `efe28bd`。
- **CI**：push 触发 `.github/workflows/ci.yml`：首批 4 个提交对应 run id `49990551540`（2026-12-17T06:16:30Z，head `66b37b8`），随后 docs 同步提交也触发新的 run；实时结果以 GitHub Actions 页面为准。
- **通道**：HTTPS fine-grained PAT 只有读权限（`git push` 返回 403），改用 SSH（revive67）成功；未修改仓库权限或分支保护。

> 第 1—7 节是推送前（13:40 左右）的初始审计快照，当时确实没有组员提交；它能说明“原来的贡献状态”，**不再代表当前状态**。

## 1 初始核查结论摘要（推送前快照）

1. 仓库创建于 **2026-11-08 12:04:02 UTC**（北京时间 20:04:02），创建当天完成 8 次提交，最后一次是 **2026-11-08 15:05:35 UTC** 的 `efe28bd`。
2. 这 8 次提交的 author 与 committer 均为 **Shah Murad Ali <shahmuradali555@gmail.com>**，对应 GitHub 账号 **alpha5-rdx**；贡献者接口也只返回 alpha5-rdx（8 次）。**没有任何一次提交来自组员账号。**
3. 截至核查时，仓库仍只有 `main` 一个分支（HEAD = `efe28bd`）；没有 Issue、PR、Release、tag、milestone，Actions workflow 数为 0。
4. 2026-11-18 出现两个 fork：**xhf147/findmate-ai**（11:58:46 UTC）与 **Luoweb568/findmate-ai**（14:06:41 UTC）。两个 fork 都停在 `efe28bd`，分支仍只有 `main`、提交仍为 8 次，**没有任何属于 fork 的新提交**。
5. 公开事件显示：xhf147 只有 1 条 ForkEvent；Luoweb568 有 ForkEvent，且在 14:09:10 UTC 被加入 `xhf147/findmate-ai` 成为 collaborator（MemberEvent）。这只能说明 fork 与协作者关系，不能证明代码贡献。
6. 初始结论（推送前）：**从项目建立到 2026-12-17 13:40 的 GitHub 上看不到任何组员的代码/文档提交或 Issue/PR。** 组员账号能确认的活动仅是 11-18 的两次 fork 及一次 collaborator 邀请。文档里记录的分工只能当作文档证据，需本人确认。这个初始结论已被第 0 节的推送后状态更新。

## 2 仓库与提交时间线

仓库元数据（2026-12-17 查询）：`created_at=2026-11-08T12:04:02Z`，`pushed_at=2026-11-08T15:05:53Z`，`fork=false`，`default_branch=main`，forks=2，stars=0，watchers=0。

| # | SHA | author / committer | 时间（UTC） | 提交信息 | 改动摘要 |
|---|---|---|---|---|---|
| 1 | 90a5c6f | Shah Murad Ali | 2026-11-08 12:00:21 | Initial commit: FindMate AI | 初始代码，仓库树 45 个条目 |
| 2 | 106f174 | 同上 | 2026-11-08 12:16:23 | Add usage instructions for FindMate AI | README +41 行 |
| 3 | e5227d4 | 同上 | 2026-11-08 12:18:02 | Fix link formatting for FindMate AI application | README +1/-1 |
| 4 | f6d8764 | 同上 | 2026-11-08 12:18:47 | Fix link formatting in README.md | README +1/-1 |
| 5 | 9224da3 | 同上 | 2026-11-08 12:44:38 | Remove admin password details from README | README -1 |
| 6 | 18843a2 | 同上 | 2026-11-08 13:13:11 | Update repository URL in installation instructions | README +1/-1 |
| 7 | 283c962 | 同上 | 2026-11-08 14:34:49 | Improve security, authentication and documentation | 约 20 个文件：新增 utils/auth.py、tests/（pytest 与 AppTest）、PRIVACY.md、.streamlit/secrets 示例，改 README/.gitignore/pages/config 等 |
| 8 | efe28bd | 同上 | 2026-11-08 15:05:35 | Merge GitHub README updates with security improvements | README +19 |

说明：第 7 次提交的 author 和 committer 仍为 Shah Murad Ali；它加入了测试与安全相关代码，但**不能据此把测试/安全工作归给组员**。

## 3 分支、协作与自动化状态

| 检查项 | 结果 |
|---|---|
| 分支（源仓库） | 仅 `main`，指 `efe28bd` |
| 贡献者 | 仅 alpha5-rdx，8 次 |
| Issues（all） | 0 |
| Pull requests（all） | 0 |
| Releases / tags / milestones | 均为 0 |
| Actions workflows | `total_count=0` |
| 源仓库 fork 数 | 2 |
| xhf147/findmate-ai | fork 于 2026-11-18T11:58:46Z；`main=efe28bd`；8 次提交、仅 main；无新提交 |
| Luoweb568/findmate-ai | fork 于 2026-11-18T14:06:41Z；`main=efe28bd`；8 次提交、仅 main；无新提交 |
| 其他公开事件 | xhf147: ForkEvent；Luoweb568: ForkEvent、MemberEvent（被加入 xhf147/findmate-ai） |

## 4 账号与本人对应关系（仅推断）

- 两个 fork 账号的登录名分别是 `xhf147`、`Luoweb568`，从拼音/缩写看可能对应熊福霖、罗明涛，但 GitHub 公开资料没有真实姓名，**这属于推断，需要本人确认**。
- `alpha5-rdx` 的公开资料：显示名 Shah Murad Ali，个人简介为 AI/ML 等，地点 Islamabad, Pakistan；账号创建于 2025-02-16。**不是房源浩的已证实账号**。
- 若小组确实使用 `alpha5-rdx/findmate-ai` 作为项目仓库，建议全组核实：是自行开发的仓库，还是引用了他人开源项目；若为后者，应改写贡献表述与提交作者，不要把上游作者的工作计为组员贡献。

## 5 文档记录的分工（非 GitHub 证据，需本人确认）

| 成员 | 文档署名/分工 | 文档依据 |
|---|---|---|
| 房源浩（组长） | 会议主持人；SRS V1.0 修订人；第 1 次报告列项目统筹、仓库管理、语义匹配、README/PRIVACY 等 | 会议纪要表 1/表 5；SRS 文档变更历史；第 1 次报告表 2 |
| 罗明涛 | 会议记录人；SRS V0.9 修订人；第 1 次报告列数据库、上报查询、字段校验、示例数据等 | 同上 |
| 熊福霖 | 会议纪要行动项 3（侧栏提示）、行动项 6（性能测试方案）负责人；第 1 次报告列前端界面、口令、测试、部署 | 同上 |

这些记录说明“文档上说谁负责什么”，但 GitHub 的 8 次提交都无法对应到组员账号。
撰写第 2 次报告时，其他成员的本阶段任务只能按原分工和现有仓库状态代拟，**应标注待本人确认**，不宜写成“已完成”的既成事实。

## 6 未验证或无法确认的事项

- GitHub 公开事件只反映公开可见活动，不含本地未推送的改动、线下文档编辑或私密仓库；
- 无法确认 `alpha5-rdx` 与任何组员的关系，也无法确认组员是否在本地有过未提交的工作；
- README 的 Streamlit Community Cloud 链接在核查时发生重定向循环，未能确认线上应用当前可用；
- 未登录，无法查看协作权限/分支保护等设置；只能确认公开 API 能读到的内容。

## 7 建议的补救动作（给全组）

1. 由房源浩确认仓库归属与作者身份；如为小组自建仓库，应使用组员账号提交并保留可核查历史；
2. 各成员把本阶段实际完成的内容通过自己的账号提交（或在对应 fork 开分支提 PR），让 `Contributors` 与提交作者可对应；
3. 房源浩按会议纪要行动项 5 建立 P0/P1 Issues，并补上因逾期未落地的行动项；
4. 各成员本人补录并确认第 2 次报告个人任务表；确认后再定稿提交。
