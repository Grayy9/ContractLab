# ContractLab

用同一个 Python 函数比较人工选例、随机选例和符号执行，研究分支覆盖率与边界错误检出之间的关系。

## 启动页面

在仓库根目录打开 Windows PowerShell，先用 `python --version` 确认解释器是 Python 3.12。首次运行时创建虚拟环境并安装依赖。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -X utf8 -m streamlit run app.py
```

在浏览器中打开终端显示的本机地址。以后只需运行最后一条命令。macOS 和 Linux 上用 `.venv/bin/python` 执行相同的模块命令。页面用 Python 的 `graphviz` 包生成 DOT，浏览器负责绘图。

## 复现 60 分边界错误

选择“成绩是否及格”和“错误版”。在源码下方的“成绩演示”中依次切换累计输入。页面从 `tests/fixtures/grade_preview.json` 读取固定实测快照，可直接演示。

| 累计输入 | 语句覆盖 | 分支覆盖 | 最新一次调用 |
| --- | --- | --- | --- |
| 50 | 2/3 | 1/2 | 返回 `False`，符合预期 |
| 50、80 | 3/3 | 2/2 | 返回 `True`，两例均通过 |
| 50、80、60 | 3/3 | 2/2 | 60 分应及格，错误版触发后置条件异常 |

保留第三步，切换到“修正版”。第 19 行的 `score >= 60` 包含了及格线，60 分返回 `True`。图中绿色实线表示已覆盖的条件分支，橙色虚线表示缺失分支。普通连线和缺少测量数据的边使用灰色。

实际运行优先显示本次记录。关闭侧栏的“显示本次运行记录”即可返回成绩演示。页面按源码摘要和函数起始行核对快照。修改成绩样本后，可用以下命令重新采集并核对六组结果。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m tests.analysis.test_grade_preview
.\.venv\Scripts\python.exe -X utf8 -m unittest tests.analysis.test_grade_preview -v
```

## 命令行与实验输出

静态分析可直接查看两版函数的契约和判断行。支持顶层同步函数、顺序语句、嵌套的 `if/elif/else`、提前返回和 `raise`。请把判断与分支体分行书写。循环等超出分析范围的语句会给出行号提示。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --analyze --sample temperature --variant both
```

侧栏的“运行当前版本”“配对运行”和以下命令依赖 Zephyr-Leaf 的输入生成模块、pervenio42 的回放与报告模块。配对时先在错误版生成一次输入，再把相同的参数和来源交给两个版本。两版各有独立的运行编号。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --sample temperature --variant fixed --strategy random --seed 7 --limit 10
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --sample grade --variant both --strategy manual
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --sample grade --variant both --strategy symbolic
```

命令行自动导出，页面可点击“导出记录”或“导出两版记录”。批次清单位于 `runs/<批次编号>/manifest.json`，包含 Git 提交、Python 与依赖版本、`pair_id`、`run_id` 和失败阶段。单轮报告保存在该批次的 `<run_id>/` 下。命令行支持 `--output` 指定输出根目录。

每完成一组就更新清单。`finished` 表示是否走完批次，逐轮结果看 `failed_stage`。缺少生成或回放模块时分别记录 `generation` 或 `execution`。报告导出失败时，清单的 `export_error` 保留原因，`snapshot` 保存该轮已有数据。

单个样本加载失败时，页面和命令行都会提示出错模块并保留其他可用样本。命令行会在创建输出目录前检查本轮所需的样本和版本，列出缺失项。

## 回归测试和正式联调

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

成绩快照测试调用真实函数、`icontract` 和 `coverage.py`。调度、页面与命令行一致性测试使用 `unittest.mock` 模拟生成、回放和报告接口。组员模块合入后，按下面的顺序验收实际调用。

1. 在页面和命令行分别跑成绩人工配对。核对两版输入都是 50、80，分支覆盖均为 2/2。
2. 运行符号配对。核对 60 分的来源、错误版契约异常、修正版返回值和导出记录。
3. 登记 `temperature`、`discount`、`clamp`、`parking`、`maximum` 两版后，执行正式实验。每组人工 1 轮、随机种子 0 至 9 共 10 轮、符号执行 1 轮。每轮最多 10 个输入，共 60 批、120 条版本记录。成绩组仅用于演示。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m contractlab.cli --experiment
```

## 代码分工

| GitHub 账号 | 模块 | 职责 |
| --- | --- | --- |
| [Grayy9](https://github.com/Grayy9) | `contractlab/analysis`、`pipeline.py`、`batch.py`、`cli.py` 和 `app.py` | 静态分析、流程编排、控制流图、批量实验和交互入口 |
| [Zephyr-Leaf](https://github.com/Zephyr-Leaf) | `contractlab/generation` | 生成人工、随机和符号输入，提取契约反例 |
| [pervenio42](https://github.com/pervenio42) | `contractlab/execution` 和 `contractlab/reporting` | 回放用例，采集函数级覆盖率，汇总和导出报告 |

三位成员分别维护自己的 `samples` 样本和 `tests` 测试。每次修改在独立分支完成，PR 中记录验证命令和结果。

共享接口、样本登记方法和联调用例见[模块联调约定](docs/interfaces.md)。

需求、控制流构建方法、实测结果及页面截图见[系统设计与集成验证](docs/design.md)。
