# 测试输入生成与契约反例

## 范围与接口

组员 B 维护 `contractlab/generation/`、`tests/generation/`、`docs/generation.md`，以及 `samples/discount.py`、`samples/clamp.py`。公共入口只有 `contractlab.generation.generate(sample, strategy, seed, limit)`；它接收 A 提供的 `Sample` 和非负随机种子、正整数预算，返回保持顺序的 `GenerationResult`。用例由 C 按原序回放，B 不执行函数判定，也不采集覆盖率。

```python
from samples import catalog
from contractlab.generation import generate

sample = catalog()["grade", "buggy"]
result = generate(sample, "manual", seed=0, limit=10)
assert [case.args["score"] for case in result.cases] == [50, 80]
```

每个 `Case` 的参数都按 `sample.domain` 的键顺序重新生成字典。`manual` 用例来源为 `manual`，`random` 为 `random`，`cover` 为 `cover`，`check` 为 `check`。手动和随机策略不产生工具诊断；符号策略按 `check`、`cover` 的次序同时保留两路诊断。`elapsed_s` 使用单调时钟记录一次 `generate` 调用的墙钟秒数。

## 人工与随机策略

人工策略只读取 `sample.manual_cases`。每条候选先经过 `sample.accepts`，再按参数取值去重；键名错误、布尔值、浮点数、域外整数及重复值被忽略，首个合法值保留原位置。预算只统计已经通过校验且首次出现的输入，因此成绩样例在预算 10 下仍只返回 50、80，输入 80 不会因为位于 50 后面而丢失来源。

随机策略在调用内部创建 `random.Random(seed)`，不读写模块级随机数生成器。算法把有界整数笛卡尔积一一映射为 `0 .. product(high-low+1)-1` 的混合基数索引，再调用该局部生成器的 `sample` 抽取不重复索引。每个索引逐参数还原为闭区间内的整数，例如一维 0 到 2 的三个组合对应索引 0、1、2。

这种做法满足三个约束：相同种子与相同版本得到相同有序列表；抽样不放回，不会在接近域尾时反复碰撞；预算大于有限输入域时只返回域内全部组合并立即结束。随机排列使用了 Python 标准库的采样算法，因此跨 Python 大版本的逐项顺序不作兼容性承诺；同一提交和解释器内可完全复现。随机策略没有边界偏向，小预算可能漏掉阈值，这一局限由固定人工清单、符号策略和实验结果共同说明。

## CrossHair 工具封装

两路工具都由独立参数列表启动，不经过 shell。解释器使用当前 `sys.executable`，并加 `-X utf8`，使中文路径与诊断按 UTF-8 传递。工作目录是仓库根目录，以便模块名作为 `sample.target` 导入。每个条件限制 2 个 CPU 秒，每个子进程另设 10 秒墙钟上限；限制由 Python 子进程与 CrossHair 参数分别执行。

`cover` 的命令为：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m crosshair cover `
  --example_output_format arg_dictionary --per_condition_timeout 2 samples.grade.is_pass
```

标准输出逐行解析为 Python 字典。合法整数候选写入 `sources=("cover",)` 的用例；空行跳过，重复输入只保留首次出现。语法错误、非字典行、错误键名、布尔值或域外整数各自形成 `tool="cover", status="error"` 的诊断，消息记录行号、原因和该行原文，不丢弃同一输出中已经解析出的合法输入。工具退出码 0 的完整命令、退出码、标准输出和标准错误另存为原始 `ok` 记录；退出码 2、无法启动或其他非零退出形成 `error` 记录，墙钟超时形成 `timeout` 记录，超时时保留捕获到的部分输出。

`check` 的命令为：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m crosshair check `
  --analysis_kind icontract --report_all --per_condition_timeout 2 samples.grade.is_pass
```

CrossHair 找到反例时退出码为 1，标准输出的错误行形如 `is_pass(60) (which returns False)`。解析器只用 AST 读取字面量调用，不执行诊断文本。它从 `when calling` 后的配对括号中取出调用，再把位置参数和关键字参数绑定到 `sample.target` 的真实签名，最后按 `sample.domain` 的键序复制参数。该过程覆盖单参数、双参数、负数、混合位置/关键字参数以及仅关键字参数；`**` 展开、星号展开、未知形参和重复关键字分别产生带原因的解析诊断。

调用完成后按退出码与原文分类：

| 情况 | Diagnostic.status | cases |
| --- | --- | --- |
| `check` 退出码 1 且至少解析出一个合法反例 | `counterexample` | 保留全部合法反例 |
| 退出码 0，原文含 `Confirmed over all paths.` | `ok` | 空 |
| 退出码 0，原文含 `Not confirmed.` 或没有可检查目标 | `unknown` | 空 |
| 墙钟超时 | `timeout` | 空，保留两面部分输出 |
| 非预期退出码、无法启动或程序异常 | `error` | 空或保留其他可解析行 |

退出码 1 却没有可解析反例时原始记录为 `error`，同时保留逐行解析诊断。所有原始记录都包含命令、退出码、标准输出和标准错误；异常记录额外包含异常类型与原因。`ok`、`unknown`、`timeout`、`error` 不会互相合并。

## 符号候选的优先级合并

符号策略先调用 `check`，再调用 `cover`。任一路返回 `timeout` 或 `error` 都只影响该路，另一条路产生的候选和诊断继续保留。若封装函数意外抛出 `TimeoutError`，生成入口把该路记为 `timeout`；其他异常记为 `error`，随后仍调用另一工具。

合并分两步完成，预算不参与来源合并：

1. 按 `check` 全部候选、`cover` 全部候选的次序建立首次出现顺序；以按域键排序后的参数值作唯一键。同一参数再次出现不增加用例，只在原用例上追加尚未记录的来源。因此来源顺序稳定为 `check` 优先，随后补充 `cover`。
2. 来源合并完成后，按第一步的唯一输入顺序截取前 `limit` 个。截取发生在合并之后，所以排在预算外的重复参数仍会把来源补到已保留的用例上。

验收例子为 `check=[60]`、`cover=[0,60,62]`、`limit=2`。合并后的唯一顺序是 60、0、62；预算 2 返回 60、0，其中 60 的 `sources=("check", "cover")`，0 的 `sources=("cover",)`。两路原始诊断按 `check`、`cover` 次序保存在同一 `GenerationResult.diagnostics` 中。

## 两份样本与穷举记录

两份样本都在文件中导出 `SAMPLES` 元组，每份包含错误版和修正版。两版共用同一输入域、契约表达式和独立 `expected` 参考函数；人工清单在运行任何符号工具前按规格冻结。

| 样本 | 输入域 | 正确规则 | 错误版 | 冻结的人工输入 |
| --- | --- | --- | --- | --- |
| `discount` | 0 至 300 | 未满 100 返回 0；满 100 返回 10；满 200 返回 20 | 最高档写成 `amount > 200` | 0、99、100、199、200、201、300 |
| `clamp` | −50 至 150 | 输出为 `min(max(value, -10), 100)` | 超过 100 时返回 99 | −50、−11、−10、0、99、100、101、150 |

折扣样本的后置条件直接表达三档规则，因此 200 的返回 10 会触发契约异常。限幅样本的后置条件核对夹取后的精确值，而不仅是“结果在范围内”，因此错误版返回 99 时也会触发异常。

实际穷举结果：

| 样本 | 穷举整数数 | 修正版与 oracle 不一致数 | 错误版触发后置条件的输入 |
| --- | ---: | ---: | --- |
| `discount` | 301 | 0 | `[200]` |
| `clamp` | 201 | 0 | `101, 102, …, 150`，共 50 个 |

在上述 Python 3.12.14、crosshair-tool 0.0.118 与 z3-solver 5.5.0.0 环境中，以 `seed=0, limit=10` 复验的结果为：

| 样本与版本 | 合并后的输入与来源 | check 状态 | cover 状态 |
| --- | --- | --- | --- |
| `grade/buggy` | 60（check）、0（cover）、62（cover） | `counterexample` | `ok` |
| `discount/buggy` | 200（check）、201（cover）、0（cover）、100（cover） | `counterexample` | `ok` |
| `clamp/buggy` | 101（check + cover）、0（cover）、−11（cover） | `counterexample` | `ok` |

三组修正版的 `check` 均为 `ok` 且不贡献反例；`cover` 仍生成输入。限幅错误版的 101 同时被两路发现，合并后只保留一个用例和两个来源。不同的工具版本可能改变 cover 展示的其他数值，因此回归测试只要求候选合法、顺序符合合并规则和预期违约值，不固定完整 cover 序列。

## 验证命令与局限

在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/generation -v
.\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_samples -v
```

生成模块的回归覆盖人工顺序与预算、非法值过滤、固定种子复现、双参数和负数、有限域终止、`cover` 命令与坏行隔离、`check` 签名映射与五种状态、子进程超时/失败、两路合并及单路失败保留。调用层单元测试注入进程结果而不依赖网络；`tests/generation/test_cover_parse.py` 和 `tests/generation/test_check_tool.py` 还会对成绩错误版、修正版运行真实 CrossHair。在 Python 3.12.14、icontract 2.7.3、crosshair-tool 0.0.118 与 z3-solver 5.5.0.0 环境下，55 项测试全部通过：`cover` 从成绩错误版取得合法字典候选，`check` 提取 60，修正版检查确认通过。纯逻辑与穷举部分不依赖 CrossHair。

首版只处理有一至两个有界整数参数、返回整数或布尔值的顶层纯函数。CrossHair 是有预算的符号分析器：`unknown` 表示没有确认，不等于证明不存在反例；`timeout` 或启动失败也不能当作修正版通过。具体 cover 候选、check 反例的展示顺序可随 CrossHair 与 Z3 版本变化，因此比较时保存提交号、依赖版本和原始诊断，不把某个固定数字序列写进合并契约。
