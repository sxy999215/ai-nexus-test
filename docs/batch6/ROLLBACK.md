# G1.2 回滚方案

前提：`g1.2` 是未合并分支，`main` 未动（`main` 仍为 `07dc320`）；全程只用 FakeGitHub / REST 桩测试，未操作任何生产 Issue、评论、标签，未动生产数据。**回滚即不合并**——不合并 `g1.2` 就等于回滚，无需数据恢复。

## 情形一：尚未合并（当前状态）

- 什么都不用做：不把 `g1.2` 合入 `main`，不推送 `g1.2` 以外分支。
- lane3 本批只新增/修改 4 个文档（`docs/REPORT-G1.2.md`、`docs/batch6/EVIDENCE.md`、`docs/batch6/ROLLBACK.md`、`docs/batch6/REVIEW.md`），不改源码；丢弃 lane3 分支即丢弃本批全部内容。

## 情形二：已合并到 main 之后才需回滚

按从新到旧的顺序逐批 revert（每 revert 一批跑一次三门禁，确认全绿再继续）：

```bash
git revert --no-commit 03c38a3   # 批 4：M1、M2、M4、M6、M7、N4
git revert --no-commit 7e81775   # 批 3（完成）：计划摘要冻结、数字 ID、元数据全量校验
git revert --no-commit 6c9c17b   # 批 3（部分）：严格解析
git revert --no-commit 2680afc   # 批 2（绿）：B2 fail-closed 加固
git revert --no-commit 11bed42   # 批 2（红）：B2 失败测试
git revert --no-commit 58bba30   # 批 2（部分）：B2 设计草稿与恢复流程文档
git revert --no-commit 58a2153   # 批 1：第 54 项测试、类型修复、基线文档
git commit -m "Revert G1.2 batches 1-4"
```

每批 revert 后验证：

```bash
/home/hatch/workspace/tools/g12-venv/bin/python -m pytest -q
/home/hatch/workspace/tools/ruff-venv/bin/ruff check .
/home/hatch/workspace/tools/g12-venv/bin/python -m mypy --strict src tests
git diff --check
```

 revert 到 `b2cdcf5`（审计与计划提交）时，期望基线回到：pytest 53 passed、ruff 全过、`mypy --strict src tests` 27 错（全在测试文件）——即 G1.2 审计时记录的基线；若数字不符，停下核查，不要继续。

## 各批可独立 revert 性

| 批 | 可独立 revert | 说明 |
|---|---|---|
| 批 1（`58a2153`） | 是 | 仅测试＋文档；但 revert 后第 54 项测试消失、收集数回到 53，mypy 回到 27 错，属预期基线 |
| 批 2 红（`11bed42`） | 否（须与 `2680afc` 同进退） | 只 revert 红提交会留下无实现对应的失败测试；只 revert 绿提交会留下无测试的加固代码。两者须成对 revert |
| 批 2 绿（`2680afc`） | 否（同上） | 见上 |
| 批 2 部分（`58bba30`） | 是 | 仅文档（B2 设计草稿、恢复流程） |
| 批 3 部分（`6c9c17b`） | 否（须与 `7e81775` 同进退） | 严格解析是 `7e81775` 全量校验的前提；单独 revert 会留下半套校验 |
| 批 3 完成（`7e81775`） | 否（须与 `6c9c17b` 同进退；且批 4 依赖它） | `Plan.digest()` 与板内 `plan_hash` 字段由本批引入，批 4 代码引用它们；先 revert 批 4，再成对 revert 批 3 |
| 批 4（`03c38a3`） | 是（在批 3 保留的前提下） | 依赖批 3 的 `plan_hash`/`digest`，但批 3 不依赖批 4；先 revert 批 4 不影响批 3 |

**顺序铁律：严格从新到旧 revert，禁止跳批、禁止先 revert 批 3 而留批 4。**

## 数据恢复

- 无需数据恢复：G1.2 全程未写生产数据（无真实 Issue 评论、无真实标签写入、无真实删除）；状态板、台账、检查点全部存在于 Fake/桩内，随测试进程销毁。
- 唯一例外是人工核对类事项（旧板迁移核对、独立检查点）——这些从未落地，不存在需要恢复的线上状态。

## 回滚后状态

- 代码回到 `b2cdcf5` 的审计基线；G1.1 的仲裁器行为（`07dc320` 的功能）不受影响，因为 G1.2 未改 `main` 的任何行为——`g1.2` 分支的全部改动都在分支内。
- 若已合并后回滚，须同步通知：PR 关闭、Actions 仲裁器仍跑 `main` 旧版、schedule 实测继续暂缓、Issue #3/#5 仍不关闭（须店主本人授权）。
