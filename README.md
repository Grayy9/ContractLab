# ContractLab

用同一个 Python 函数比较人工选例、随机选例和符号执行，研究分支覆盖率与边界错误检出之间的关系。

## 开发环境

在仓库根目录使用 Python 3.12 创建虚拟环境。以下命令适用于 Windows PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\python -m unittest discover -s tests -v
```

macOS 和 Linux 上使用 `.venv/bin/python` 执行相同的模块命令。

## 代码分工

| 模块 | 职责 |
| --- | --- |
| A · `contractlab/analysis`、`pipeline.py` 和 `app.py` | 静态分析、流程编排、控制流图和交互入口 |
| B · `contractlab/generation` | 生成人工、随机和符号输入，提取契约反例 |
| C · `contractlab/execution` 和 `contractlab/reporting` | 回放用例，采集函数级覆盖率，汇总和导出报告 |

三位成员分别维护自己的 `samples` 样本和 `tests` 测试。每次修改在独立分支完成，PR 中记录验证命令和结果。
