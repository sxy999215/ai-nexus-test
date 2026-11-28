# G2 安全审计

审计日期：2026-11-28。审计对象：提交 `d0224cd`。范围为 arbiter、wake、store、protocol、adapters、github_port、runner、workflow、G2 准备稿和 AGENTS.md。基线：`git log --oneline -1`；复现：在该提交上运行 `python -m pytest -q tests/test_g2_concurrency.py tests/test_g2_safety.py`，测试使用假端口和临时数据库。严格 xfail 是已知缺陷的复现，不是通过的安全保证。

## 发现和证据

### Blocker

- **B1 群桥接与安全边界缺失**：`src/ai_nexus/adapters.py:12`、`src/ai_nexus/wake.py:25`。静态推断：接口面向 Issue，基线无群桥接实现，属 G2 待合入项，验收前必须核对 g:1 固定、g:2/私聊拒绝、消息去重、禁止执行和敏感信息不转发。建议合入实际桥接后用真实入口的假端口做对抗测试。
- **B2 双唤醒可重复发布**：`src/ai_nexus/wake.py:115`、`src/ai_nexus/wake.py:124`。复现：`test_two_interleaved_wakes_require_atomic_publish` 在第一次 POST 前重入第二个实例，两者均查不到原评论，产生两条；严格 xfail。建议采用跨实例持久互斥及发布幂等机制，并测试响应丢失与租约过期。
- **B3 状态板仍无独立恢复锚点**：`src/ai_nexus/arbiter.py:401`、`src/ai_nexus/arbiter.py:408`。静态推断：仅在缺板且受管标签仍存在时停机；若板和受管标签同时消失，会以空板从可见评论重建；部分已计入评论消失时仍可能依赖剩余评论与单板。G1.2 B2 未完全关闭。建议独立、受保护的持久检查点，证据不足停机。

### Major

- **M1 不可信上下文和输出缺少强制边界**：`src/ai_nexus/wake.py:83`、`src/ai_nexus/wake.py:93`。复现：`test_untrusted_input_exposes_wake_context_boundary` 证明原始 Issue 直接交 generator，无结构化数据包装；本例固定回复未泄漏假值，不能证明任意 generator 不回显凭证或不调用 shell。旧路径 `src/ai_nexus/runner.py:58` 有 data 包装，但不能保证模型服从。建议隔离数据、限制工具和输出、专门测试凭证回显。
- **M2 额度与节点故障不满足继续要求**：`src/ai_nexus/wake.py:93`、`src/ai_nexus/wake.py:94`。静态推断：None 仅返回 abstained，异常向调用者传播，无不可用节点记录或自动跳过；`src/ai_nexus/arbiter.py:253` 超时保留 turn。独立任务可继续，但同一任务不会自动越过缺席节点。建议明确授权的跳过/人工决策与可持久化的不可用状态。
- **M3 计划不约束轮次及每轮唯一参与者**：`src/ai_nexus/arbiter.py:104`、`src/ai_nexus/arbiter.py:112`。静态推断：只限制总槽位 1..12，并以去重 agent 数推导轮次，不验证每轮各人只发一次或默认两轮；`src/ai_nexus/workflow.py:11` 仅约束旧计划工厂。建议制定经授权的三轮扩展策略并校验轮次、重复成员和总时长。
- **M4 并发状态写入非原子**：`src/ai_nexus/arbiter.py:449`、`src/ai_nexus/arbiter.py:453`、`src/ai_nexus/github_port.py:194`。静态推断：先写板后写标签，失败可暂留旧标签；标签读取后逐项删加无 CAS，其他写入者可竞态；并发初建也可能创建双板。建议单写入者跨运行互斥、版本条件写入与恢复测试。
- **M5 board 计划冻结改善但仍需人工锚定**：`src/ai_nexus/arbiter.py:394`、`src/ai_nexus/arbiter.py:398`。静态推断：摘要能检测已记录计划变化，旧板迁移却按当前计划补录，不能证明历史；G1.2 B3 对已固定新板改善，旧板与板丢失场景未完全关闭。建议迁移前核验独立证据并冻结计划。
- **M6 唤醒查重覆盖不全**：`src/ai_nexus/wake.py:108`、`src/ai_nexus/wake.py:115`；`src/ai_nexus/store.py:50`。静态推断：wake 不使用 Store 消息表，先生成后查重；任意评论的匹配 msg_id 可阻塞发布，且并发非原子。Store 的 msg_id 主键及评论/聊天 ID 唯一约束只保护其自身数据库。建议绑定可信身份及原子投递记录，覆盖所有入口。

### Minor

- **N1 单次重试有界但跨唤醒无总预算**：`src/ai_nexus/wake.py:124`、`src/ai_nexus/arbiter.py:483`。静态推断：每次发布最多两次，扫描逐 Issue 一遍；未发现单次无限循环，但外部重复唤醒无持久总重试上限。建议持久化尝试次数和退避上限。
- **N2 停止恢复语义需明确**：`src/ai_nexus/arbiter.py:227`。静态核查：M4 原问题已修，暂停时先返回，不消费新评论；解除 stop 后仍会裁决暂停期间评论（`tests/test_g2_rehearsal.py:128`）。建议验收明确此恢复语义并核查停止与发布之间竞态。

## 其他核查

- 唯一写标签：`src/ai_nexus/runner.py:153` 的旧 runner 不再写标签，且 `src/ai_nexus/runner.py:49` 默认禁用；wake 未调用标签写接口。`src/ai_nexus/github_port.py:194` 仍公开写接口，真实权限和其他调用者未核实。
- 身份：`src/ai_nexus/arbiter.py:198` 按 App 数字 ID 校验，未映射或 ID 不匹配拒绝；真实性依赖 GitHub timeline 和权限。
- 消息 ID：`src/ai_nexus/protocol.py:41` 由任务及槽位确定；`src/ai_nexus/arbiter.py:203` 校验预期 ID，重复评论仅第一条计入。跨系统全局唯一性依赖 task_id 管理。
- 超时与停止：`src/ai_nexus/arbiter.py:110` 限制最短超时，`src/ai_nexus/arbiter.py:253` 标 stalled 并保留 turn；wake 再检查 stop（`src/ai_nexus/wake.py:120`），无法保证检查之后并发停止立即生效。
- Store 租约：`src/ai_nexus/store.py:184` 事务认领，`src/ai_nexus/store.py:214` 守卫状态和租约；发布映射插入在守卫事务内。测试重启并拒绝过期租约；这不保护独立 wake 路径。
- 新付费 API：对所列源码检查调用入口，未发现新增模型付费 API；`src/ai_nexus/github_port.py:110` 是 GitHub REST，generator 由调用者提供，其实际费用和外部实现未核实。

## 合入检查清单

以下每项均为合入门槛，不通过不合入：

- [ ] token：检查 arbiter、runner、wake 所有标签写路径及部署权限；跑 arbiter 测试。
- [ ] 不可信内容：检查桥接、wake 的数据边界、工具权限和输出过滤；跑安全测试并增加真实入口注入/敏感信息回显测试。
- [ ] 桥接只钉 g:1：审查桥接会话校验并测试 g:1、g:2、d:1_2；基线无实现。
- [ ] 去重：审查消息唯一索引、发布幂等及所有路径；运行并发测试，消除严格 xfail。
- [ ] 轮数/超时/重试/停止：检查计划校验、持久重试上限及停止竞态；跑 arbiter、wake 和并发测试，核准三轮例外。
- [ ] 额度：检查不可用持久状态、其他节点继续及人工恢复；增加真实调度入口假额度测试。
- [ ] 无新付费 API：审查合入 diff 和依赖、generator 配置与调用入口，核对授权渠道和费用。

## 范围与边界

未做真实破坏性操作，未核实真实权限或真实运行；未执行真实验收。测试假端口不能证明跨进程、外部服务或模型行为；未实现的能力不得由假对象自证。未宣布 G2 通过。
