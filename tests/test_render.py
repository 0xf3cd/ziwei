"""显示只读、同宫多星保全和等宽终端列宽；不把显示当计算参考。"""

import subprocess
import sys
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
from typing import Never
from unicodedata import east_asian_width

import pytest

from ziwei import calendar, chart, render, resolver, timezone
from ziwei.birth import Gender, LunarBirthRecord
from ziwei.brightness import BrightnessLevel, BrightnessTable
from ziwei.chart import ZiweiChart, create_chart
from ziwei.config import ChartConfig
from ziwei.ganzhi import Dizhi
from ziwei.render import render_text
from ziwei.result import dumps, loads, result_of
from ziwei.sihua import SihuaVariant


def test_grid_shows_twelve_palaces_and_all_stars(lunar_chart: ZiweiChart) -> None:
  before = asdict(lunar_chart)
  text = render_text(lunar_chart)
  assert text.endswith("\n")
  for palace in lunar_chart.palaces:
    assert text.count(palace.name.value) == 1
    assert str(palace.ganzhi) in text
  for star in lunar_chart.stars:
    assert text.count(star.star.value) == 1
  for decade in lunar_chart.decades:
    assert f"{decade.start_age}-{decade.end_age}虚岁" in text
  assert text.count("身宫") == 1
  assert "命宫 甲戌 身宫" in text
  assert all(label in text for label in ("廉贞[禄]", "破军[权]", "武曲[科]", "太阳[忌]"))
  assert asdict(lunar_chart) == before
  rows = [line for line in text.splitlines() if line.startswith(("+", "|"))]
  widths = {sum(2 if east_asian_width(c) in ("W", "F") else 1 for c in row) for row in rows}
  assert len(widths) == 1
  top = rows[1]
  assert top.index("己巳") < top.index("庚午") < top.index("辛未") < top.index("壬申")


def test_both_inputs_show_xusui_and_stored_ranges(lunar_chart: ZiweiChart) -> None:
  saved = loads(dumps(result_of(lunar_chart)))
  text = render_text(saved)
  assert text == render_text(lunar_chart)
  assert text.count("虚岁") == 13
  assert all(f"{d.start_age}-{d.end_age}虚岁" in text for d in saved.decades.periods)
  assert all(decade.age_convention == "虚岁" for decade in lunar_chart.decades)


def test_saved_brightness_keeps_levels_but_not_table_name(lunar_chart: ZiweiChart) -> None:
  table = BrightnessTable.全书卷二录文
  saved = loads(dumps(result_of(lunar_chart, brightness_table=table)))
  text = render_text(saved)
  runtime = render_text(lunar_chart, brightness_table=table)
  assert text.splitlines()[1:] == runtime.splitlines()[1:]
  assert runtime.splitlines()[0] == text.splitlines()[0] + " · " + table.value
  assert saved.brightness
  assert all(f"({item.level.value})" in text for item in saved.brightness)
  with pytest.raises(ValueError, match="不能另选"):
    render_text(saved, brightness_table=table)
  assert render_text(replace(saved, brightness=())) == render_text(lunar_chart)


@pytest.mark.parametrize("name", ["result-lunar.json", "result-civil.json"])
def test_saved_rendering_ignores_yunxian_and_liunian(name: str) -> None:
  saved = loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))
  assert saved.yunxian and saved.liunian
  natal = replace(saved, yunxian=None, liunian=None)
  assert render_text(saved) == render_text(natal)


def test_saved_rendering_uses_altered_readings_and_order(lunar_chart: ZiweiChart) -> None:
  saved = result_of(lunar_chart, brightness_table=BrightnessTable.全书卷二录文)
  assert saved.brightness
  star = saved.stars[0].star
  positions = tuple(
    replace(item, dizhi=Dizhi.亥) if item.star is star else item for item in saved.stars
  )[::-1]
  levels = tuple(
    replace(item, level=BrightnessLevel.落陷) if item.star is star else item
    for item in saved.brightness
  )
  altered = replace(saved, stars=positions, brightness=levels)
  text = render_text(loads(dumps(altered)))
  same_palace = [item.star.value for item in positions if item.dizhi is Dizhi.亥]
  offsets = [text.index(name) for name in same_palace]
  assert offsets == sorted(offsets)
  assert "紫微 (落陷)" in text
  assert text != render_text(saved)


@pytest.mark.parametrize("surrogate", ["\ud800", "\udc00", "\ud800\udc00"])
def test_render_does_not_interpolate_untrusted_metadata(
  lunar_chart: ZiweiChart, surrogate: str
) -> None:
  record = replace(
    lunar_chart.calculation.record, place="\x1b[31m" + surrogate, source="\n\x00控制字符"
  )
  chart = replace(lunar_chart, calculation=replace(lunar_chart.calculation, record=record))
  text = render_text(chart)
  assert "\x1b" not in text and "\x00" not in text and surrogate not in text
  assert text == render_text(lunar_chart)


def test_render_uses_stored_palaces_not_name_sorting(lunar_chart: ZiweiChart) -> None:
  assert sum(p.dizhi is Dizhi.戌 for p in lunar_chart.stars) >= 3
  assert lunar_chart.palaces[0].dizhi is Dizhi.戌
  assert "紫微" in render_text(lunar_chart) and "天相" in render_text(lunar_chart)


def test_render_rejects_non_chart() -> None:
  with pytest.raises(TypeError):
    render_text(None)  # type: ignore[arg-type]


def test_body_palace_marker_is_not_always_on_minggong(chart_choices: ChartConfig) -> None:
  result = create_chart(
    LunarBirthRecord(
      year=1984, month=1, day=1, is_leap_month=False, shichen=Dizhi.丑, gender=Gender.女
    ),
    chart_choices,
    sihua_variant=SihuaVariant.排命盘口诀转录,
  )
  assert result.palaces[0].dizhi is Dizhi.丑 and result.shengong is Dizhi.卯
  marked = [
    cell.strip()
    for line in render_text(result).splitlines()
    for cell in line.split("|")
    if "身宫" in cell
  ]
  assert marked == ["福德 丁卯 身宫"]


@pytest.fixture
def forbid_computation(monkeypatch: pytest.MonkeyPatch) -> None:
  """让排盘、解析、历法与时区入口一经调用即失败，并使原生历法与时区数据无法导入。

  测试须先取得命盘等输入，再请求本夹具。
  """

  def forbidden(*args: object, **kwargs: object) -> Never:
    raise AssertionError("调用了计算或资源入口")

  for owner, names in (
    (
      chart,
      ("resolve", "create_chart", "place_stars", "shengnian_sihua", "place_decades", "chart_frame"),
    ),
    (resolver, ("resolve",)),
    (
      calendar,
      (
        "validate_lunar_date",
        "gregorian_to_lunar",
        "lunar_to_gregorian",
        "lichun_jd",
        "utc_to_ut1_jd",
        "apparent_solar",
        "celestial_version",
      ),
    ),
    (timezone, ("_load_zone", "current_timezone_data", "resolve_civil_time")),
  ):
    for name in names:
      monkeypatch.setattr(owner, name, forbidden)
  for name in tuple(sys.modules):
    if name.split(".")[0] in ("celestial_calendar", "tzdata"):
      monkeypatch.delitem(sys.modules, name)
  monkeypatch.setitem(sys.modules, "celestial_calendar", None)
  monkeypatch.setitem(sys.modules, "tzdata", None)


@pytest.mark.usefixtures("unload_celestial")
def test_text_display_does_not_recompute_or_access_calendar(
  lunar_chart: ZiweiChart, forbid_computation: None
) -> None:
  before = deepcopy(lunar_chart)
  render_text(lunar_chart)
  assert lunar_chart == before


def test_render_module_import_does_not_initialize_native_resources() -> None:
  script = """
import sys
sys.modules['celestial_calendar'] = None
sys.modules['tzdata'] = None
from ziwei.render import render_text
if not callable(render_text):
  raise RuntimeError('text entry is missing')
"""
  result = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True)
  assert result.returncode == 0, result.stderr


def test_svg_entry_and_its_generation_code_are_removed() -> None:
  # wheel的代码成员与src逐字节相同，核src即可。
  assert not hasattr(render, "render_svg")
  package = Path(render.__file__).parent
  assert [
    p.name for p in package.rglob("*.py") if "svg" in p.read_text(encoding="utf-8").lower()
  ] == []
