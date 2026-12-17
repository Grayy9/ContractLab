# 模块联调约定

每个接口从对应包的 `__init__.py` 导出。参数和返回类型见 [models.py](../contractlab/models.py)。

| 负责人 | 包 | 入口 |
| --- | --- | --- |
| [Grayy9](https://github.com/Grayy9) | `contractlab.analysis` | `analyze(sample: Sample) -> FunctionInfo` |
| [Zephyr-Leaf](https://github.com/Zephyr-Leaf) | `contractlab.generation` | `generate(sample: Sample, strategy: Strategy, seed: int, limit: int) -> GenerationResult` |
| [pervenio42](https://github.com/pervenio42) | `contractlab.execution` | `replay(sample: Sample, cases: list[Case]) -> ExecutionResult` |
| [pervenio42](https://github.com/pervenio42) | `contractlab.reporting` | `render_report(report: RunReport) -> None` 和 `export_report(report: RunReport, output_dir: Path) -> None` |

## 样本登记

每组样本在 `samples/` 中用独立模块维护，导出 `SAMPLES` 元组。两个 `Sample` 使用相同的 `sample_id` 和不同的 `variant`。`target` 与 `oracle` 使用 `samples.grade.is_pass` 形式的可导入路径。`domain` 中的上下界均包含在输入域内，人工输入按字典保存。每组的两个版本共用一套参考规则。

## 生成与回放

- Windows 下建议 Zephyr-Leaf 使用 `[sys.executable, "-X", "utf8", "-m", "crosshair", ...]` 并以 UTF-8 读取子进程输出，让含中文的路径与契约诊断准确显示。
- 策略取 `manual`、`random` 或 `symbolic`。`limit` 限制有效且去重后的输入数。用 `sample.accepts(args)` 检查参数集合和整数范围。候选输入按 `sample.domain` 的键顺序去重，合并其 `sources`。
- `GenerationResult.diagnostics` 保留 `cover` 和 `check` 各自的原始诊断。超时和工具错误保留已有样例。调用失败可抛异常，调度器记录失败阶段。
- 只要生成了有效输入，即使某一路工具超时，调度器也会继续回放。生成结果为空时跳过回放，标记 `failed_stage="generation"`。配对运行保留两条失败记录，只有错误版保存原始诊断和生成耗时。
- 批次清单的 `case_count` 记录该版本可供回放的用例数。空列表记为 `0`，未取得生成结果时记为 `null`。该字段与预算 `limit`、实际回放结果数分别统计。
- `replay` 按传入顺序返回等长结果。`violation` 表示捕获到契约异常，此时 `actual` 可为空。`error` 表示执行环境或工具故障。每次回放独立采集目标函数的行号和分支对，沿用 coverage.py 的原始文件行号。
- `RunReport` 保存部分完成的阶段。所有 `elapsed_s` 以秒为单位。`export_report` 接收该轮独立的输出目录。界面只将执行完成的报告传给 `render_report`。

## 第一组联调数据

[grade.json](../tests/fixtures/grade.json) 提供三条固定用例。前两条来自人工清单，第三条专门用来校验边界与异常处理。将 JSON 中的 `sources` 转成元组后可直接构造 `Case`。错误版预期依次通过、通过、违反契约。切换修正版时一并更新 `Case.variant`。
