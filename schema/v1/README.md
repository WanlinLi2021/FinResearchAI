# FinResearch AI · Schema v1.1

独立新库，39 表、66 外键。DBML 用于 dbdiagram.io，触发器和 CHECK 以 schema.sql 为准。不要覆盖原库。Python 3.12，SQLite 需支持 JSON 函数。

```bash
python verify.py
test ! -e research_v11.db && sqlite3 -bail research_v11.db < schema.sql
sqlite3 research_v11.db "PRAGMA foreign_keys=ON; PRAGMA foreign_key_check; PRAGMA integrity_check;"
```

每次连接都执行 PRAGMA foreign_keys=ON。先在新库验证 IBM，再扩 10 股。旧 run.py 不兼容，暂不直接运行。build.py 和 rules.py 是维护用生成器，依次运行 python rules.py、python build.py、python verify.py。

## 写入合同
1. companies → securities → listings；universes → members。有效期左闭右开。datasets.cutoff_at 为数据集范围上限（例如年度末 UTC 23:59:59），pipeline_runs.cutoff_at 为实际信息截止时间，不得超过上限。日期 YYYY-MM-DD，时间使用 UTC ISO 8601。trading_sessions 存各市场实际开收盘时刻。按证券、日期、交易所解析历史代码，拒绝歧义。
2. 用唯一 run_key 建 running 任务，成功后重复触发跳过。下载原始对象并验证 S3 内容哈希，在临时区校验日历、成分、交易状态、复权、缺口和时间戳。原始数据和清单用不可变对象键。若对账失败则记录 failed 和 data_quality_issues，不发布。
3. SQLite 单事务 UPSERT 当前行情、事件、因子、收益和评价，标记 complete 后写 dataset_snapshots 与 pipeline_watermarks，再提交。任何异常必须整体回滚，另起事务记录失败。触发器拒绝失败水位，不能替代事务管理。S3 无法随 SQLite 回滚，孤立对象按清单对账。
4. 业务键使用 dataset 加证券和日期，因子再加 version，收益再加 horizon。run 标记最后变更来源。使用 ON CONFLICT DO UPDATE WHERE 有业务变化，禁止 REPLACE 或删除重插。verify.py 只演示 close，实际适配器需要比较所有原始和复权字段。修订使用新的 run，更新触发器将旧行情保存为 JSON。当前查询按 dataset 查询，不要限定单一 run，否则会遗漏昨天未变化的股票。旧 v1.0 单 run 完整快照规则作废。
5. 每次发布的 manifest_uri 和 sha256 指向 S3 不可变清单，列出完整输入文件版本、股票池、日历、复权、代码提交、公式版本及评价参数。历史研究按 experiments.snapshot 还原输入并重算。因子和标签仅保留当前值，SQL 本身无法复原全部历史。feature 变动需重算受影响窗口和横截面，排名分组也要刷新。若重算后无值，清理对应过期结果。未到期标签保持缺行。当前 forward_returns 约定简单价格收益，非含息总收益。
6. 旧库迁移先只读比对成功批次，按交易日和历史证券映射去重。缺来源时不要虚构快照，先回填真实数据。核对行数、日期、随机行情、缺失报告，最后切换读写入口。此包不含自动迁移或 AWS 操作。
7. Bedrock 后续设计：SQL 保存来源、权限、版本、撤回及评价，S3 保存脱敏文档，Knowledge Bases 负责语义检索。检索时再次检查 SQL 权限和有效期。D10 先用独立脱敏日志记录 model ID、region、token、latency，后续再加模型调用表和文档注册表。
