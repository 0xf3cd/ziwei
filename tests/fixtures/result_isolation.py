"""读取并渲染结果JSON不加载出生、时区、排盘与原生历法，校验在python -O下仍有效。

参数为结果JSON路径、导入包名；--installed要求模块来自当前虚拟环境。
"""

import argparse
import json
import sys
from collections.abc import Sequence
from importlib import import_module
from importlib.abc import MetaPathFinder
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType


class Block(MetaPathFinder):
  def find_spec(
    self, fullname: str, path: Sequence[str] | None = None, target: ModuleType | None = None
  ) -> ModuleSpec | None:
    if fullname.split(".")[0] in (
      "celestial_calendar",
      "tzdata",
      "zoneinfo",
      "bazi",
    ) or fullname in (
      f"{package}.{module}"
      for package in ("ziwei", "doushu")
      for module in ("birth", "timezone", "chart", "calendar", "resolver")
    ):
      raise RuntimeError("result reading tried to initialize a foreign boundary: " + fullname)
    return None


parser = argparse.ArgumentParser()
parser.add_argument("file", type=Path)
parser.add_argument("package", choices=("ziwei", "doushu"), nargs="?", default="ziwei")
parser.add_argument("--installed", action="store_true")
arguments = parser.parse_args()
sys.meta_path.insert(0, Block())
renderer = import_module(f"{arguments.package}.render")
reader = import_module(f"{arguments.package}.result")
if arguments.installed:
  for module in (reader, renderer):
    if module.__file__ is None or not Path(module.__file__).resolve().is_relative_to(
      Path(sys.prefix).resolve()
    ):
      raise RuntimeError("result module is outside the consumer environment")
loads, render_text = reader.loads, renderer.render_text

text = arguments.file.read_text(encoding="utf-8")
result = loads(text)
stars = {item.star: item.dizhi for item in result.stars}
if len(result.palaces) != 12 or result.sihua.lu not in stars or not result.liunian:
  raise RuntimeError("result reading lost readings")
for year in result.liunian:
  if year.sihua is not None and year.sihua.ji not in stars:
    raise RuntimeError("annual sihua lost its natal star")
rendered = render_text(result)
if rendered.count("虚岁") != 13 or any(p.name.value not in rendered for p in result.palaces):
  raise RuntimeError("result rendering lost palaces or age units")
data = json.loads(text)
data["decades"]["periods"][0]["end_age"] += 1
try:
  loads(json.dumps(data, ensure_ascii=False))
except ValueError as error:
  if str(error) != "$.decades.periods[0].end_age: 一限首尾包含共十年":
    raise
else:
  raise RuntimeError("result reading accepted a wrong decade length")
