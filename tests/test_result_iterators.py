"""结果迭代的端点、按需计算与领域查询对照。"""

from itertools import islice
from typing import Any

import pytest

from ziwei.birth import Gender, LunarBirthRecord
from ziwei.chart import ZiweiChart, create_chart
from ziwei.config import ChartConfig
from ziwei.ganzhi import Dizhi, year_ganzhi
from ziwei.result import iter_liunian, iter_yunxian
from ziwei.sihua import SihuaVariant
from ziwei.tongxian import TongxianBoundary
from ziwei.yunxian import yunxian_at_age


@pytest.mark.parametrize("gender", [Gender.男, Gender.女])
@pytest.mark.parametrize("boundary", tuple(TongxianBoundary))
def test_yunxian_covers_all_bureaus_through_last_age(
  chart_choices: ChartConfig, gender: Gender, boundary: TongxianBoundary
) -> None:
  seen = set()
  for month in range(1, 13):
    chart = create_chart(
      LunarBirthRecord(
        year=2024,
        month=month,
        day=1,
        is_leap_month=False,
        shichen=Dizhi.子,
        gender=gender,
      ),
      chart_choices,
      sihua_variant=SihuaVariant.排命盘口诀转录,
    )
    if chart.bureau in seen:
      continue
    seen.add(chart.bureau)
    source = iter_yunxian(chart, tongxian_boundary=boundary)
    readings = tuple(source)
    assert [r.age for r in readings] == list(range(1, chart.decades[-1].end_age + 1))
    for actual in readings:
      expected = yunxian_at_age(chart, actual.age, tongxian_boundary=boundary)
      assert actual.xiaoxian is expected.xiaoxian.dizhi
      assert actual.tongxian is expected.tongxian.dizhi
      assert actual.decade is (None if expected.decade is None else expected.decade.dizhi)
    with pytest.raises(StopIteration):
      next(source)
  assert len(seen) == 5


@pytest.mark.parametrize(
  ("start", "error"),
  [
    (True, TypeError),
    (False, TypeError),
    (2024.0, TypeError),
    ("2024", TypeError),
    (None, TypeError),
    (0, ValueError),
    (-1, ValueError),
    (10000, ValueError),
  ],
)
def test_liunian_rejects_start_on_first_iteration(start: Any, error: type[Exception]) -> None:
  source = iter_liunian(start)
  with pytest.raises(error):
    next(source)


@pytest.mark.parametrize("variant", [None, SihuaVariant.王亭之讲义转录])
def test_liunian_endpoints_and_exhaustion(variant: SihuaVariant | None) -> None:
  assert next(iter_liunian(1, sihua_variant=variant)).ganzhi_year == 1
  source = iter_liunian(9998, sihua_variant=variant)
  readings = tuple(source)
  assert [r.ganzhi_year for r in readings] == [9998, 9999]
  assert tuple(iter_liunian(9999, sihua_variant=variant)) == readings[-1:]
  assert all((r.sihua is None) == (variant is None) for r in readings)
  with pytest.raises(StopIteration):
    next(source)
  with pytest.raises(ValueError):
    year_ganzhi(readings[-1].ganzhi_year + 1)


@pytest.mark.parametrize("bad", [None, "起限当岁不含", 1])
def test_yunxian_rejects_boundary_on_first_iteration(lunar_chart: ZiweiChart, bad: Any) -> None:
  source = iter_yunxian(lunar_chart, tongxian_boundary=bad)
  with pytest.raises(TypeError):
    next(source)


def test_yunxian_rejects_non_chart_on_first_iteration() -> None:
  source = iter_yunxian(None, tongxian_boundary=TongxianBoundary.起限当岁不含)  # type: ignore[arg-type]
  with pytest.raises(TypeError):
    next(source)


@pytest.mark.parametrize(
  ("variant", "error"),
  [("王亭之讲义转录", TypeError), (SihuaVariant.排命盘口诀转录, ValueError)],
)
def test_liunian_rejects_invalid_variant_on_first_iteration(
  variant: Any, error: type[Exception]
) -> None:
  source = iter_liunian(2024, sihua_variant=variant)
  with pytest.raises(error):
    next(source)


def test_iterators_compute_only_requested_items(
  lunar_chart: ZiweiChart, monkeypatch: pytest.MonkeyPatch
) -> None:
  from ziwei import liunian, yunxian

  age_calls: list[int] = []
  year_calls: list[int] = []
  age_query, year_query = yunxian.yunxian_at_age, liunian.liunian_stars

  def age_spy(chart: ZiweiChart, age: int, *, tongxian_boundary: TongxianBoundary) -> Any:
    age_calls.append(age)
    return age_query(chart, age, tongxian_boundary=tongxian_boundary)

  def year_spy(year: int) -> Any:
    year_calls.append(year)
    return year_query(year)

  monkeypatch.setattr(yunxian, "yunxian_at_age", age_spy)
  monkeypatch.setattr(liunian, "liunian_stars", year_spy)
  ages = iter_yunxian(lunar_chart, tongxian_boundary=TongxianBoundary.起限当岁不含)
  years = iter_liunian(2024)
  assert age_calls == year_calls == []
  assert len(tuple(islice(ages, 3))) == len(tuple(islice(years, 2))) + 1 == 3
  assert age_calls == [1, 2, 3] and year_calls == [2024, 2025]
