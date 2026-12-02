"""只读文本盘面；不执行历法、改变星位或输出任意出生元数据。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final
from unicodedata import east_asian_width

from ziwei.brightness import BrightnessTable
from ziwei.decades import _AGE_CONVENTION
from ziwei.ganzhi import Dizhi
from ziwei.result import ChartResult, result_of

if TYPE_CHECKING:
  from ziwei.chart import ZiweiChart

_PALACE_LAYOUT: Final = (
  (Dizhi.巳, Dizhi.午, Dizhi.未, Dizhi.申),
  (Dizhi.辰, None, None, Dizhi.酉),
  (Dizhi.卯, None, None, Dizhi.戌),
  (Dizhi.寅, Dizhi.丑, Dizhi.子, Dizhi.亥),
)


def _width(text: str) -> int:
  return sum(2 if east_asian_width(char) in ("W", "F") else 1 for char in text)


def render_text(
  chart: ZiweiChart | ChartResult, *, brightness_table: BrightnessTable | None = None
) -> str:
  """返回十二宫边框格（巳午未申在上，寅丑子亥在下），末尾换行。

  每宫显示宫名、宫干支、身宫标记、星曜与禄权科忌、大限虚岁。不输出地点、来源等任意文本，
  因此记录中的控制字符不会成为终端指令。对齐假定等宽终端，东亚宽字符占两列。
  ZiweiChart显式选择brightness_table后，首行标明表名，主星后附原名等级。
  ChartResult显示已存亮度等级，不标表名；同时传brightness_table时抛ValueError。
  宫内星曜按存储顺序显示，本盘面不显示所存的运限与流年层。
  """
  if isinstance(chart, ChartResult):
    if brightness_table is not None:
      raise ValueError("ChartResult已有亮度读数，不能另选brightness_table")
    result = chart
  else:
    from ziwei.chart import ZiweiChart

    if not isinstance(chart, ZiweiChart):
      raise TypeError("文本盘面须使用 ZiweiChart 或 ChartResult")
    result = result_of(chart, brightness_table=brightness_table)
  levels = {reading.star: reading.level for reading in result.brightness or ()}
  changes = dict(
    zip(
      (result.sihua.lu, result.sihua.quan, result.sihua.ke, result.sihua.ji),
      ("禄", "权", "科", "忌"),
      strict=True,
    )
  )
  cells: dict[Dizhi | None, list[str]] = {None: []}
  for palace in result.palaces:
    decade = next(p for p in result.decades.periods if p.dizhi is palace.dizhi)
    stars = [
      p.star.value
      + ("[" + changes[p.star] + "]" if p.star in changes else "")
      + (" (" + level.value + ")" if (level := levels.get(p.star)) is not None else "")
      for p in result.stars
      if p.dizhi is palace.dizhi
    ]
    cells[palace.dizhi] = [
      palace.name.value
      + " "
      + palace.tiangan.value
      + palace.dizhi.value
      + (" 身宫" if palace.dizhi is result.shengong else ""),
      *stars,
      f"大限 {decade.start_age}-{decade.end_age}{_AGE_CONVENTION}",
    ]
  width = max(_width(line) for lines in cells.values() for line in lines)
  border = "+" + "+".join("-" * (width + 2) for _ in range(4)) + "+"
  output = [
    result.bureau.value
    + " · 大限"
    + result.decades.direction.value
    + " · "
    + _AGE_CONVENTION
    + "首尾包含"
    + (" · " + brightness_table.value if brightness_table is not None else ""),
    border,
  ]
  for row in _PALACE_LAYOUT:
    height = max(len(cells[branch]) for branch in row)
    for index in range(height):
      lines = [cells[branch][index] if index < len(cells[branch]) else "" for branch in row]
      output.append(
        "|" + "|".join(" " + line + " " * (width - _width(line) + 1) for line in lines) + "|"
      )
    output.append(border)
  return "\n".join(output) + "\n"
