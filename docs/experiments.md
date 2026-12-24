# 用例回放、覆盖采集与实验统计说明

本文记录组员 C 负责的 `contractlab.execution`、`contractlab.reporting` 以及原创样本 `parking`、`maximum` 的实现口径、验证结果与统计重算方法。

## 回放与判定规则

`contractlab.execution.replay(sample, cases)` 按传入顺序加载 `sample.target` 和 `sample.oracle`，先校验每条用例的 `sample_id`、`variant` 与输入域（`sample.accepts(args)`），再逐例执行参考函数与被测函数。

| 判定 (`verdict`) | 触发条件 | 字段记录 |
| --- | --- | --- |
| `pass` | 被测函数正常返回，且返回值与 `oracle` **类型与值均一致** | `actual` 为返回值，`error=None` |
| `fail` | 被测函数正常返回，但类型或值与 `oracle` 不同（如 `0` 与 `False`） | `actual` 为返回值，`error=None` |
| `violation` | 捕获 `icontract.ViolationError`（前置/后置契约被违反） | `actual=None`，`error` 保留异常原文，继续下一条 |
| `error` | 目标函数抛出其他异常 | `actual=None`，`error` 记录异常类型、消息和参数，继续下一条 |

若 `target`/`oracle` 无法加载、不可调用，或 `oracle` 执行失败/返回非 `int | bool` 类型，回放器携带样本标识与参数抛出异常，由调度器记录为 `failed_stage="execution"`。

## 函数级覆盖采集与隔离

- 每次 `replay()` 独立创建 `coverage.Coverage(branch=True, data_file=None, config_file=False, include=[str(source_path)])`，不生成磁盘 `.coverage` 文件，避免跨轮状态残留。
- 通过 `inspect.unwrap(target)` 穿透 `icontract` 装饰器定位真实源文件与限定名，避免误采 `icontract/_checkers.py`。
- 仅在调用 `target(**args)` 期间执行 `measured.start()` / `measured.stop()`（`oracle` 执行不计入覆盖）。
- 从临时 `coverage.json` 的 `functions` 中仅读取目标函数条目，排除同文件其他函数及模块级登记代码，并将分支对转换为 `tuple[int, int]`，沿用原始源文件行号。
- 空输入时仍初始化分支采集上下文以完整输出 `missing_lines` 与 `missing_branches`；分母为零时显式格式化为“无可执行语句”或“无分支”。

### 隔离验收结果（成绩样例）

| 独立回放顺序 | 语句覆盖 | 分支覆盖 | 已执行分支（`buggy`） |
| --- | --- | --- | --- |
| `[50]` | `2/3 行` | `1/2 条` | `[(11, 13)]` |
| `[50, 80]` | `3/3 行` | `2/2 条` | `[(11, 12), (11, 13)]` |
| `[50]` | `2/3 行` | `1/2 条` | `[(11, 13)]` |

`grade/fixed` 独立回放使用自身源码行号（`(19, 20)` 与 `(19, 21)`），同样得到 `1/2`、`2/2`、`1/2`。

## 原创样本校验

两份样本均使用相同契约、输入域和独立参考函数，人工用例在符号检查前冻结且数量均不超过预算上限 10。

| 样本模块 | 输入域 | 冻结人工输入 | 穷举验证 | CrossHair 符号检查 |
| --- | --- | --- | --- | --- |
| `samples/parking.py` | `minutes ∈ [0, 240]` | `0, 1, 15, 29, 30, 31, 75, 240`（8 条） | 241/241 修正版通过；错误版仅在 `30, 60, …, 240` 共 8 处多收 5 元并触发后置条件异常 | `parking_fee(30)` 返回 `10`；修正版全路径确认通过 |
| `samples/maximum.py` | `a, b ∈ [-10, 10]` | `(-10,10), (-5,-1), (-1,-5), (0,5), (5,0), (10,-10), (3,3), (10,10)`（8 条） | 441/441 修正版通过；错误版仅在 21 组相等输入触发后置条件异常 | `maximum(0, 0)` 返回 `-1`；修正版全路径确认通过 |

## 报告导出与页面一致性

- `contractlab.reporting.summary.summarize_report(report)` 作为唯一汇总口径，供 Streamlit 组件 `render_report(report)`、`report.json` 的 `summary` 字段及 `summary.csv` 共用。
- `export_report(report, output_dir)` 在每轮独立目录写入：
  - `report.json`：包含 `summary`、完整 `sample`、`failed_stage`、`error`、`analysis`、`generation`（含逐例参数、来源和原始诊断）与 `execution`（含逐例结果、异常、耗时及覆盖数据）。
  - `summary.csv`：按 `SUMMARY_FIELDS` 顺序输出单行汇总，未完成阶段输出空单元格（JSON 中为 `null`），以区分“未执行”与“计数为 0”。

## 多轮统计与重算方法

正式比较排除演示组 `grade`，以五组样本（`temperature`、`discount`、`clamp`、`parking`、`maximum`）作为计划分母 `5`：

- `aggregate_experiments(reports)` 按 `run_id` 去重（重复 ID 记录于 `duplicate_run_ids`），同一 `(strategy, seed)` 轮次内按 `sample_id` 去重（同一组重复命中只计一次）。
- 检出率分子为该轮 `buggy` 版本出现 `fail` 或 `violation` 的已规划样本数，分母恒为计划分母 `5`。`random` 策略（种子 `0..9`）报告十轮检出率的均值、最小值与最大值。
- 超时（`timeout`）、无结论（`unknown`）、工具故障（`failed_stage` 或诊断 `error`）、实际输出错误（`fail`）、契约违反（`violation`）和执行异常（`error`）分开计数。
- 修正版（`fixed`）上出现的 `fail` 或 `violation` 单独记入 `false_positive_runs`，须结合规则复核。
- 配对运行中仅 `buggy` 版本持有生成耗时，避免重复累加；回放耗时按各次独立执行记录统计。
- `export_experiment_summary(reports, output_dir)` 输出 `experiment_summary.json`、`experiment_rounds.csv`、`experiment_runs.csv` 和纯标准库生成的 `detection_rate.svg`（每个柱体 `data-run-ids` 与 `<title>` 均保留 `run_id`、分子与分母，可反查原始用例）。

### 限制说明

实验基于 5 组小样本纯函数，每轮预算上限为 10 个有效去重输入；随机策略波动受种子影响明显，符号检查受单条件与进程超时限制，统计结论不能直接外推至大型真实工程。

## 复现命令

```powershell
# 运行全部回归测试（含回放、覆盖隔离、报告一致性、样本穷举与多轮统计）
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v

# 静态分析原创样本契约与分支行号
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --analyze --sample parking --variant both
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --analyze --sample maximum --variant both

# 符号检查原创样本
.\.venv\Scripts\python.exe -X utf8 -m crosshair check samples.parking.parking_fee samples.parking.parking_fee_fixed --report_all --per_condition_timeout 3
.\.venv\Scripts\python.exe -X utf8 -m crosshair check samples.maximum.maximum samples.maximum.maximum_fixed --report_all --per_condition_timeout 3
```
