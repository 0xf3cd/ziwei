# 结果JSON固定样本

`result-lunar.json`和`result-civil.json`在0.6.0结果格式确定后生成。
正常测试只读取它们，逐字核对读写往返；修改读取器时不重新生成样本。
格式扩展仍须保留旧文件的读取验证。

两份输入来自`tests/conftest.py`：

| 样本 | 输入与口径 | 选取的读数 |
|---|---|---|
| lunar | 农历1954年九月初七子时，男；闰月全月归本月、早晚子时同日、正月初一换年、月支天马，排命盘口诀四化 | 全书卷二亮度；童限起限当岁不含；虚岁1、4、30、60、125；2024无年度四化、2025用王亭之讲义表 |
| civil | 公历1988-09-11 01:30:00.123456，女；Asia/Shanghai、fold=1，立春换年，其余配置同上，王亭之讲义四化 | 空亮度层；童限起限当岁包含；虚岁1、2、3、30、122；2026无年度四化 |

原始记录中的来源、地点和时刻没有写入结果。两份文件共同覆盖童限、大限和年度四化的
`null`与非`null`，公历例保留空数组。省略层由`test_omitted_and_empty_layers_stay_distinct`另测。

生成时在仓根运行`uv run --locked python`，执行以下配方；本配方不是测试步骤：

```python
import runpy
from dataclasses import replace
from pathlib import Path

from ziwei.brightness import BrightnessTable
from ziwei.result import dumps, iter_liunian, iter_yunxian, result_of
from ziwei.sihua import SihuaVariant
from ziwei.tongxian import TongxianBoundary

fixtures = runpy.run_path("tests/conftest.py")
choices = fixtures["chart_choices"].__wrapped__()
for name, ages, boundary, years in (
  ("lunar", (1, 4, 30, 60, 125), TongxianBoundary.起限当岁不含, (2024, 2025)),
  ("civil", (1, 2, 3, 30, 122), TongxianBoundary.起限当岁包含, (2026,)),
):
  chart = fixtures[f"{name}_chart"].__wrapped__(choices)
  saved = result_of(
    chart,
    brightness_table=BrightnessTable.全书卷二录文 if name == "lunar" else None,
    yunxian=(r for r in iter_yunxian(chart, tongxian_boundary=boundary) if r.age in ages),
    liunian=(
      next(iter_liunian(year, sihua_variant=SihuaVariant.王亭之讲义转录 if year == 2025 else None))
      for year in years
    ),
  )
  if name == "civil":
    saved = replace(saved, brightness=())
  Path(f"tests/fixtures/result-{name}.json").write_text(dumps(saved), encoding="utf-8")
```
