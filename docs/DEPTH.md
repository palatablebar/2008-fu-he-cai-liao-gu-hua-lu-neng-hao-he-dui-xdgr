# AI/ML · 传统 ML 深度登记

## 功能模块

| 模块 | 责任 | 依赖 | 核心文件 | 测试文件 |
| --- | --- | --- | --- | --- |
| M1 | 可追溯收单与修订 | 无 | `src/fiber_cure/oven_card/service.py` | `tests/test_intake.py` |
| M2 | 训练和在线特征投影 | M1 | `src/fiber_cure/cycle_vector/service.py` | `tests/test_features.py` |
| M3 | 拟合及偏离识别 | M2 | `src/fiber_cure/energy_ridge/service.py` | `tests/test_model.py` |
| M4 | 时间留出与误差估计 | M3 | `src/fiber_cure/tariff_baseline/service.py` | `tests/test_review.py` |
| M5 | 业务约束及资源安排 | M3 | `src/fiber_cure/energy_audits/service.py` | `tests/test_planning.py` |
| M6 | 发布台账及版本回读 | M1 | `src/fiber_cure/batch_reports/service.py` | `tests/test_ledger.py` |
| M7 | 换探头校温依据与证据可用性 | M1,M3 | `src/fiber_cure/probe_calibration/service.py` | `tests/test_probe_calibration.py` |

## 深度登记

| 编号 | 现场风险 | 预期 | 核心文件 | 复现测试 |
| --- | --- | --- | --- | --- |
| TRAP-20 | 同号修订冲突 | 最高版本冲突后整单隔离 | `src/fiber_cure/oven_card/service.py` | `tests/test_intake.py::test_conflicting_latest_is_quarantined` |
| TRAP-42 | 未来资料污染训练 | 留出期开始之后确认的实绩无法进入训练 | `src/fiber_cure/tariff_baseline/service.py` | `tests/test_review.py::test_future_label_cannot_train` |
| TRAP-43 | 空评估分组 | 空留出保留空指标 | `src/fiber_cure/tariff_baseline/service.py` | `tests/test_review.py::test_empty_holdout_has_no_loss` |
| TRAP-44 | 新作业区高分误放 | 未知区域有显式复核原因 | `src/fiber_cure/energy_ridge/service.py` | `tests/test_model.py::test_new_zone_is_distinct` |
| TRAP-53 | 批量推理受相邻行影响 | 输入顺序影响不了同一单项预测 | `src/fiber_cure/energy_ridge/service.py` | `tests/test_model.py::test_prediction_is_independent` |
| TRAP-54 | 重算读取旧特征快照 | 更改观测数值后特征向量重新投影 | `src/fiber_cure/cycle_vector/service.py` | `tests/test_features.py::test_changed_readings_are_reflected` |
| TRAP-24 | 资源超账 | 零额度不产生安排量 | `src/fiber_cure/energy_audits/service.py` | `tests/test_planning.py::test_zero_capacity_cannot_allocate` |
| TRAP-26 | 重试重复签发 | 重复签发返回原凭证 | `src/fiber_cure/batch_reports/service.py` | `tests/test_ledger.py::test_duplicate_issue_keeps_first_receipt` |
| TRAP-61 | 新探头温区无对照仍照用旧证据 | 无配对或离散超限时炉次挂复核，不进训练不派核查 | `src/fiber_cure/probe_calibration/service.py` | `tests/test_probe_calibration.py::test_untrusted_zone_batches_are_held_but_not_audited` |
| TRAP-62 | 晚到校温污染交班依据 | 截点后确认的配对不参与，预览指纹改变而凭证照旧 | `src/fiber_cure/probe_calibration/service.py` | `tests/test_probe_calibration.py::test_late_calibration_changes_fingerprint_but_receipts_remain` |
| TRAP-63 | 训练与在线温度口径不一致 | 同一可信偏差先校正再分流，两侧共用一个口径 | `src/fiber_cure/workbench.py` | `tests/test_probe_calibration.py::test_calibration_uses_one_consistent_temperature_basis` |
| TRAP-64 | 可信偏差带内结论翻转仍派单 | 端点重算结论不一致的炉次留待复核 | `src/fiber_cure/probe_calibration/review.py` | `tests/test_probe_calibration.py::test_flip_review_holds_when_verdict_changes_inside_band` |
