"""隔离验证已安装的包。"""

import json
import sys
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from importlib import import_module
from importlib.metadata import distribution
from itertools import islice
from pathlib import Path

import ziwei
from ziwei.birth import (
  CalculationInput,
  Gender,
  GregorianBirthRecord,
  LunarBirthRecord,
  TimePrecision,
)
from ziwei.brightness import BrightnessLevel, BrightnessTable, star_brightness
from ziwei.bureau import WuxingJu
from ziwei.calendar import LunarAlgorithm
from ziwei.chart import (
  ZiweiChart,
  chart_brightness,
  create_chart,
  liunian_palaces,
  liunian_view,
  palace_view,
)
from ziwei.config import ChartConfig, DayRollover, LeapMonthPolicy, YearBoundary
from ziwei.decades import Direction, decade_periods, place_decades
from ziwei.ganzhi import Dizhi, Tiangan, 地支
from ziwei.knowledge import load_catalog
from ziwei.knowledge.model import EvidenceAspect, KnowledgeEntry, PremiseStatus, Source
from ziwei.liunian import (
  LIUNIAN_STARS_RULE_ID,
  LiunianBoundary,
  LiunianStars,
  liunian_minggong,
  liunian_on_date,
  liunian_palace_dizhi,
  liunian_sihua,
  liunian_stars,
  流年星曜,
)
from ziwei.palaces import Palace, PalaceName, effective_month
from ziwei.render import render_text
from ziwei.result import ChartResult, dumps, iter_liunian, iter_yunxian, loads, result_of
from ziwei.sihua import SihuaVariant, shengnian_sihua, sihua_for_stem
from ziwei.stars import Star
from ziwei.timezone import AmbiguousTimeError, IanaTimezone, NonexistentTimeError
from ziwei.tongxian import TongxianBoundary, tongxian_at_age
from ziwei.xiaoxian import xiaoxian_at_age
from ziwei.yunxian import yunxian_at_age


def check_inputs() -> None:
  """消费已安装的出生输入与时区数据，不触发历法初始化。"""
  record = GregorianBirthRecord(
    birth_date=date(1988, 7, 1),
    birth_time=time(12),
    time_precision=TimePrecision.分,
    timezone=IanaTimezone("Asia/Shanghai"),
    gender=Gender.男,
  )
  result = record.resolve_time()
  dependency = distribution("tzdata")
  if f"tzdata=={dependency.version}" not in (distribution("ziwei").requires or ()):
    raise ValueError("Installed timezone data differs from the declared pin")
  if result.data is None or result.data.package_version != dependency.version:
    raise ValueError("Timezone data provenance is missing or inconsistent")
  if result.data.iana_version != import_module("tzdata").IANA_VERSION:
    raise ValueError("Timezone IANA release differs from the installed data")
  if result.offset != timedelta(hours=9) or result.utc != datetime(1988, 7, 1, 3, tzinfo=UTC):
    raise ValueError("Installed timezone data did not resolve Shanghai summer time")
  for birth_date, clock, error in (
    (date(1988, 4, 17), time(2, 30), NonexistentTimeError),
    (date(1988, 9, 11), time(1, 30), AmbiguousTimeError),
  ):
    try:
      GregorianBirthRecord(
        birth_date=birth_date,
        birth_time=clock,
        time_precision=TimePrecision.分,
        timezone=IanaTimezone("Asia/Shanghai"),
        gender=Gender.男,
      ).resolve_time()
    except error:
      pass
    else:
      raise ValueError("Installed timezone validation accepted an unresolved local time")
  choices = ChartConfig(
    leap_month_policy=LeapMonthPolicy.全月归本月,
    day_rollover=DayRollover.晚子时归次日,
    year_boundary=YearBoundary.农历正月初一,
  )
  # 合成计算输入只检验消费合同，不作为历法转换或参考盘例。
  value = CalculationInput(
    record=record,
    lunar_year=2000,
    month=1,
    day=1,
    is_leap_month=False,
    shichen=Dizhi.子,
    ganzhi_year=2000,
    config=choices,
    lunar_algorithm=LunarAlgorithm.ALGO3,
    lunar_algorithm_version="0.8.0",
    apparent_solar=False,
    day_rolled=False,
    ut1_jd=None,
    lichun_jd=None,
  )
  value.require_complete()
  try:
    Palace(dizhi="子", tiangan=Tiangan.甲, name=PalaceName.命宫)  # type: ignore[arg-type]
  except TypeError:
    pass
  else:
    raise ValueError("Installed Palace accepted a non-enum branch")
  try:
    effective_month(1, 31, False, LeapMonthPolicy.全月归本月)
  except ValueError:
    pass
  else:
    raise ValueError("Installed effective_month accepted day 31")
  check_sihua_decades()
  annual = 流年星曜(2024)
  if (
    流年星曜 is not LiunianStars
    or annual.纪年 != 2024
    or str(annual.年干支) != "甲辰"
    or annual.陀罗 is not annual.tuoluo
    or annual.陀罗 is not 地支.丑
    or load_catalog().get(annual.rule_id).id != LIUNIAN_STARS_RULE_ID
  ):
    raise ValueError("Installed Chinese query differs from the original API")


def check_sihua_decades() -> None:
  """在原生历法初始化前消费四化、大限与其知识关联。"""
  catalog = load_catalog()
  for variant, expected in (
    (SihuaVariant.排命盘口诀转录, (Star.天同, Star.太阴)),
    (SihuaVariant.王亭之讲义转录, (Star.天府, Star.天同)),
  ):
    result = sihua_for_stem(Tiangan.庚, variant)
    if (result.ke, result.ji) != expected or not catalog.references(result.rule_id):
      raise ValueError("Installed sihua variant or source association differs")
  periods = decade_periods(Dizhi.亥, WuxingJu.水二局, Tiangan.甲, Gender.男)
  if len(periods) != 12 or (periods[1].dizhi, periods[0].end_age) != (Dizhi.子, 11):
    raise ValueError("Installed decade direction or age labels differ")
  if periods[0].age_convention != "虚岁" or not catalog.references(periods[0].rule_id):
    raise ValueError("Installed decade convention or source association differs")


def check_calendar() -> None:
  """消费已安装包的历法适配与安星基础；会加载 celestial 原生库，须在隔离检查之后。"""
  from ziwei.bureau import WuxingJu, bureau_of
  from ziwei.calendar import celestial_version, supported_lunar_year_range
  from ziwei.palaces import effective_month, minggong_dizhi, palace_ganzhi
  from ziwei.resolver import resolve

  installed_version = celestial_version()
  if f"celestial-calendar=={installed_version}" not in (distribution("ziwei").requires or ()):
    raise ValueError("Installed celestial-calendar version differs from the declared pin")
  record = GregorianBirthRecord(
    birth_date=date(1988, 7, 1),
    birth_time=time(12),
    time_precision=TimePrecision.分,
    timezone=IanaTimezone("Asia/Shanghai"),
    gender=Gender.男,
  )
  choices = ChartConfig(
    leap_month_policy=LeapMonthPolicy.全月归本月,
    day_rollover=DayRollover.晚子时归次日,
    year_boundary=YearBoundary.农历正月初一,
  )
  algorithm = LunarAlgorithm.混合
  value = resolve(record, choices, algorithm)
  if (value.lunar_year, value.month, value.day) != (1988, 5, 18):
    raise ValueError("Installed resolver produced a wrong lunar date")
  if str(value.year_ganzhi) != "戊辰":
    raise ValueError("Installed resolver produced a wrong ganzhi year")
  supported_range = supported_lunar_year_range(algorithm)
  if (
    value.lunar_algorithm is not algorithm
    or value.lunar_algorithm_version != installed_version
    or value.supported_lunar_year_range != supported_range
  ):
    raise ValueError("Installed calendar provenance differs from algorithm, version or range")
  effective = effective_month(
    value.month, value.day, value.is_leap_month, choices.leap_month_policy
  )
  if value.shichen is None or minggong_dizhi(effective, value.shichen) != Dizhi.子:
    raise ValueError("Installed palace rule produced a wrong minggong")
  if bureau_of(palace_ganzhi(Dizhi.子, value.ganzhi_year)) is not WuxingJu.JIN_SI:
    raise ValueError("Installed bureau rule produced a wrong wuxingju")
  if shengnian_sihua(value, SihuaVariant.排命盘口诀转录).ke is not Star.右弼:
    raise ValueError("Installed sihua did not use the resolved birth year")
  periods = place_decades(value)
  if (periods[0].dizhi, periods[0].start_age, periods[1].dizhi, periods[0].direction) != (
    Dizhi.子,
    4,
    Dizhi.丑,
    Direction.顺行,
  ):
    raise ValueError("Installed decade composition differs")
  print(
    f"Installed calendar: {algorithm.name}, celestial {installed_version}, "
    f"lunar years {supported_range[0]}-{supported_range[1]}"
  )


def main(expected_version: str) -> None:
  """检查已安装ziwei的版本、导入路径及原生历法库隔离。"""
  metadata = distribution("ziwei")
  origin = Path(str(ziwei.__file__)).resolve()
  if not origin.is_relative_to(Path(sys.prefix).resolve()):
    raise ValueError("Imported ziwei from outside the consumer environment")
  if metadata.version != expected_version:
    raise ValueError("Installed version differs from the built version")
  if not origin.with_name("py.typed").is_file():
    raise ValueError("Installed package is missing py.typed")
  check_knowledge()
  check_inputs()
  if any(
    name == "celestial_calendar" or name.startswith("celestial_calendar.") for name in sys.modules
  ):
    raise ValueError("Import initialized the calendar adapter")
  check_calendar()
  check_liunian()
  check_chart()
  print(f"Installed ziwei {metadata.version}; optimized={sys.flags.optimize}")


def check_liunian() -> None:
  """消费已安装的年度宫位、四化、三曜和两种日期查询。"""
  sihua = liunian_sihua(2030, variant=SihuaVariant.王亭之讲义转录)
  if (
    sihua.ke is not Star.天府
    or sihua.ji is not Star.天同
    or sihua.table_id != SihuaVariant.王亭之讲义转录.rule_id
    or not load_catalog().references(sihua.rule_id)
    or liunian_palace_dizhi(1978, PalaceName.夫妻) is not Dizhi.辰
  ):
    raise ValueError("Installed full annual query differs from the named rules")
  annual = liunian_stars(2012)
  if (annual.lucun, annual.qingyang, annual.tuoluo) != (Dizhi.亥, Dizhi.子, Dizhi.戌):
    raise ValueError("Installed liunian annual stars differ from the direct example")
  if annual.rule_id != LIUNIAN_STARS_RULE_ID or not load_catalog().references(annual.rule_id):
    raise ValueError("Installed liunian annual rule or sources differ")
  if liunian_minggong(2025) is not Dizhi.巳:
    raise ValueError("Installed liunian year position differs")
  lunar = liunian_on_date(
    date(2024, 2, 4), boundary=LiunianBoundary.正月初一日期, lunar_algorithm=LunarAlgorithm.ALGO3
  )
  solar = liunian_on_date(date(2024, 2, 4), boundary=LiunianBoundary.立春日期)
  if (lunar.ganzhi_year, solar.ganzhi_year) != (2023, 2024):
    raise ValueError("Installed liunian year boundaries differ")
  if (lunar.start, lunar.end, solar.start, solar.end) != (
    date(2023, 1, 22),
    date(2024, 2, 10),
    date(2024, 2, 4),
    date(2025, 2, 3),
  ):
    raise ValueError("Installed liunian intervals differ")
  if (
    lunar.boundary is not LiunianBoundary.正月初一日期
    or solar.boundary is not LiunianBoundary.立春日期
    or lunar.lunar_algorithm is not LunarAlgorithm.ALGO3
    or solar.lunar_algorithm is not None
    or lunar.celestial_version != distribution("celestial-calendar").version
    or solar.celestial_version != lunar.celestial_version
  ):
    raise ValueError("Installed liunian metadata differs")
  catalog = load_catalog()
  if not all(catalog.references(reading.boundary.rule_id) for reading in (lunar, solar)):
    raise ValueError("Installed liunian lost its sources")
  print("Installed liunian: pure year and both date boundaries consumed")


def check_yunxian(chart: ZiweiChart) -> None:
  """验证安装包的小限、童限、运限并读及规则引用。"""
  small = xiaoxian_at_age(Dizhi.寅, Gender.女, 3)
  if small.dizhi is not Dizhi.寅:
    raise ValueError("Installed yunxian xiaoxian position differs")
  through = tongxian_at_age(Dizhi.辰, WuxingJu.木三局, 3, boundary=TongxianBoundary.起限当岁包含)
  before = tongxian_at_age(Dizhi.辰, WuxingJu.木三局, 3, boundary=TongxianBoundary.起限当岁不含)
  if through.dizhi is not Dizhi.亥 or before.dizhi is not None:
    raise ValueError("Installed yunxian ignored the selected boundary")
  readings = [
    yunxian_at_age(chart, chart.bureau.number, tongxian_boundary=boundary)
    for boundary in TongxianBoundary
  ]
  if (
    readings[0].xiaoxian != readings[1].xiaoxian
    or readings[0].decade is not chart.decades[0]
    or readings[1].decade is not chart.decades[0]
    or readings[0].tongxian.dizhi is not None
    or readings[1].tongxian.dizhi is None
  ):
    raise ValueError("Installed yunxian composition differs")
  catalog = load_catalog()
  if not all(
    catalog.references(identifier)
    for identifier in (small.rule_id, through.rule_id, *(b.rule_id for b in TongxianBoundary))
  ):
    raise ValueError("Installed yunxian lost its sources")
  print("Installed yunxian: independent positions and both explicit boundaries consumed")


def check_chart() -> None:
  """用安装包排整盘和显示；普通与-O由同一个入口执行。"""
  record = GregorianBirthRecord(
    birth_date=date(1988, 7, 1),
    birth_time=time(12),
    time_precision=TimePrecision.分,
    timezone=IanaTimezone("Asia/Shanghai"),
    gender=Gender.男,
    place="江苏省",
    source="合成安装例",
  )
  choices = ChartConfig(
    leap_month_policy=LeapMonthPolicy.全月归本月,
    day_rollover=DayRollover.早晚子时同日,
    year_boundary=YearBoundary.立春,
  )
  chart = create_chart(record, choices, sihua_variant=SihuaVariant.排命盘口诀转录)
  check_yunxian(chart)
  if chart.palaces[0].dizhi is not Dizhi.子 or chart.bureau is not WuxingJu.金四局:
    raise ValueError("Installed full chart has wrong palace or bureau")
  if len(chart.stars) != len(Star) or len(chart.palaces) != 12 or len(chart.decades) != 12:
    raise ValueError("Installed full chart is incomplete")
  expected_pair = ((Star.红鸾, Dizhi.亥), (Star.天喜, Dizhi.巳))
  placements = {position.star: position for position in chart.stars}
  for star, branch in expected_pair:
    position = placements.get(star)
    if (
      position is None
      or position.dizhi is not branch
      or position.rule_id != "variant.star.hongluan-tianxi-year-branch"
    ):
      raise ValueError("Installed hongluan/tianxi placement or rule differs")
  resolved = chart.calculation.resolved_time
  if resolved is None or resolved.data is None or resolved.offset != timedelta(hours=9):
    raise ValueError("Installed full chart lost resolved timezone provenance")
  text = render_text(chart)
  if not all(
    part in text for part in ("命宫", "甲子", "大限 4-13虚岁", "紫微", "右弼[科]", "红鸾", "天喜")
  ):
    raise ValueError("Installed text chart is incomplete")
  check_result(chart)
  # 论坛《排命盘口诀》1954例第6至9步的独立星位；大限按同页规则推得，不由待测实现生成。
  reference = create_chart(
    LunarBirthRecord(
      year=1954, month=9, day=7, is_leap_month=False, shichen=Dizhi.子, gender=Gender.男
    ),
    replace(choices, year_boundary=YearBoundary.农历正月初一),
    sihua_variant=SihuaVariant.排命盘口诀转录,
  )
  positions = {p.star: p.dizhi for p in reference.stars}
  if (positions[Star.紫微], positions[Star.天机], positions[Star.天府]) != (
    Dizhi.戌,
    Dizhi.酉,
    Dizhi.午,
  ):
    raise ValueError("Installed full chart differs from independent star positions")
  if [(p.dizhi.value, p.start_age, p.end_age) for p in reference.decades] != [
    (branch, 6 + 10 * index, 15 + 10 * index)
    for index, branch in enumerate("戌亥子丑寅卯辰巳午未申酉")
  ]:
    raise ValueError("Installed full chart differs from independent decade labels")
  view = palace_view(chart, PalaceName.命宫)
  if view.palace != chart.palaces[0] or view.stars != tuple(
    position for position in chart.stars if position.dizhi is Dizhi.子
  ):
    raise ValueError("Installed palace query lost palace or stars")
  ke_palace = next(position.dizhi for position in chart.stars if position.star is Star.右弼)
  if palace_view(chart, ke_palace).ke is not Star.右弼:
    raise ValueError("Installed palace query lost sihua")
  annual = liunian_view(chart, 2012)
  if (
    annual.liunian != liunian_stars(2012)
    or annual.natal.palace.dizhi is not Dizhi.辰
    or annual.natal.palace.name is not PalaceName.官禄
    or annual.natal != palace_view(chart, Dizhi.辰)
  ):
    raise ValueError("Installed liunian overlay changed annual or natal content")
  print("Installed liunian: annual stars and separate natal palace consumed")
  rows = liunian_palaces(reference, 2028, sihua_variant=SihuaVariant.王亭之讲义转录)
  sun = next((row for row in rows if row.ke is Star.太阳), None)
  if (
    sun is None
    or len(rows) != 12
    or sun.natal.ji is not Star.太阳
    or tuple(row.name for row in rows) != tuple(PalaceName)
    or sum(len(row.natal.stars) for row in rows) != len(Star)
  ):
    raise ValueError("Installed annual palaces lost natal content or separate marks")
  table = BrightnessTable.全书卷二录文
  if star_brightness(Star.紫微, Dizhi.辰, table=table).level is not BrightnessLevel.得地:
    raise ValueError("Installed brightness differs from the named table")
  readings = chart_brightness(chart, table=table)
  if len(readings) != len(Star) or sum(item.level is not None for item in readings) != 14:
    raise ValueError("Installed brightness is incomplete")
  if tuple((item.star, item.dizhi) for item in readings) != tuple(
    (item.star, item.dizhi) for item in chart.stars
  ):
    raise ValueError("Installed brightness changed chart positions")
  if table.value not in render_text(chart, brightness_table=table).splitlines()[0]:
    raise ValueError("Installed brightness text display is incomplete")
  print("Installed brightness: named table queried; text consumed")
  mixed = create_chart(
    LunarBirthRecord(
      year=2023, month=2, day=16, is_leap_month=True, shichen=Dizhi.子, gender=Gender.女
    ),
    replace(
      choices,
      year_boundary=YearBoundary.农历正月初一,
      month_star_leap_month_policy=LeapMonthPolicy.上半月归本月下半月归下月,
    ),
    sihua_variant=SihuaVariant.排命盘口诀转录,
  )
  if (
    mixed.calculation.config.month_star_policy is not LeapMonthPolicy.上半月归本月下半月归下月
    or mixed.palaces[0].dizhi is not Dizhi.卯
    or tuple((p.star, p.dizhi, p.rule_id) for p in mixed.stars if p.star in (Star.天刑, Star.天姚))
    != (
      (Star.天刑, Dizhi.亥, "variant.star.tianxing-tianyao-month"),
      (Star.天姚, Dizhi.卯, "variant.star.tianxing-tianyao-month"),
    )
    or not all(name in render_text(mixed) for name in ("天刑", "天姚"))
  ):
    raise ValueError("Installed xingyao or separate month policy differs")
  if len(mixed.stars) != 36 or tuple((p.star, p.dizhi) for p in mixed.stars[-4:]) != (
    (Star.天哭, Dizhi.卯),
    (Star.天虚, Dizhi.酉),
    (Star.天伤, Dizhi.申),
    (Star.天使, Dizhi.戌),
  ):
    raise ValueError("Installed kuxu or fixed shangshi differs")
  for position in mixed.stars[-4:]:
    if position not in palace_view(mixed, position.dizhi).stars:
      raise ValueError("Installed minor star palace query differs")
    if render_text(mixed).count(position.star.value) != 1:
      raise ValueError("Installed minor star text is incomplete")
  print("Installed full chart: calculated, rendered; independent positions and decades checked")


def check_result(chart: ZiweiChart) -> None:
  """写出结果JSON，用标准库读成字典核宫位、星位与生年四化，查所选层已写出，再经包内读取往返。"""

  def export() -> ChartResult:
    return result_of(
      chart,
      brightness_table=BrightnessTable.全书卷二录文,
      yunxian=(
        reading
        for reading in iter_yunxian(chart, tongxian_boundary=TongxianBoundary.起限当岁不含)
        if reading.age in (1, 30)
      ),
      liunian=islice(iter_liunian(2026, sihua_variant=SihuaVariant.王亭之讲义转录), 1),
    )

  saved = dumps(export())
  document = json.loads(saved)
  if [(item["name"], item["tiangan"] + item["dizhi"]) for item in document["palaces"]] != [
    (palace.name.value, str(palace.ganzhi)) for palace in chart.palaces
  ]:
    raise ValueError("Installed result JSON lost palace readings")
  if [(item["star"], item["dizhi"]) for item in document["stars"]] != [
    (position.star.value, position.dizhi.value) for position in chart.stars
  ]:
    raise ValueError("Installed result JSON lost star positions")
  if document["sihua"] != {
    "lu": chart.sihua.lu.value,
    "quan": chart.sihua.quan.value,
    "ke": chart.sihua.ke.value,
    "ji": chart.sihua.ji.value,
  }:
    raise ValueError("Installed result JSON lost natal sihua")
  if (
    len(document["brightness"]) != 14
    or [item["age"] for item in document["yunxian"]] != [1, 30]
    or document["liunian"][0]["sihua"] is None
  ):
    raise ValueError("Installed result JSON lost selected layers")
  if loads(saved) != export():
    raise ValueError("Installed result JSON did not read back")
  if render_text(loads(dumps(result_of(chart)))) != render_text(chart):
    raise ValueError("Installed result rendering differs")
  print("Installed result JSON: written, read as plain JSON and read back")


INTERPRETATION_ENTRY_COUNT = 71


def check_knowledge() -> None:
  """消费安装包中的语料、别名、前提与原文引用，不只检查导入成功。"""
  catalog = load_catalog()
  if not catalog.find("天馬") or len(catalog.find("庚干四化")) != 3:
    raise ValueError("Installed knowledge corpus or aliases are incomplete")
  topic = catalog.topic("concept.star.tiankong")
  matches = topic.search_entries("前一位丑宫即安天空")
  if [entry.id for entry in matches] != ["entry.star.tiankong-year"]:
    raise ValueError("Installed independent knowledge topic or quote search failed")
  document = json.loads(json.dumps(catalog.select_entries([matches[0].id]).to_dict()))
  if (
    document["citations"][0]["quote"] != "前一位丑宫即安天空"
    or not document["entries"][0]["premises"]
  ):
    raise ValueError("Installed knowledge JSON lost its citation or premises")
  for choice in (False, True):
    expected = tuple(item for item in catalog.entries if item.show_by_default is choice)
    if catalog.filter_entries(show_by_default=choice) != expected:
      raise ValueError("Installed knowledge default display filter differs from its entries")
  pending = catalog.filter_entries(premise_status=PremiseStatus.待定)
  if not pending:
    raise ValueError("Installed knowledge lost unresolved premises")
  leap = catalog.get("entry.leap-month.month-stars-scope")
  if not isinstance(leap, KnowledgeEntry) or len(leap.alternatives) != 2:
    raise ValueError("Installed knowledge lost unresolved premises")
  references = catalog.references("entry.tianma.year-branch")
  if not references or references[0].quote != "论本生年支":
    raise ValueError("Installed knowledge citation differs from its source")
  references = catalog.references(BrightnessTable.全书卷二录文.table_id)
  if not references or not any(
    item.source_id == "source.quanshu-wikisource" for item in references
  ):
    raise ValueError("Installed brightness knowledge lost its source")
  interpretation_sources = catalog.filter_sources(aspect=EvidenceAspect.解释)
  if (
    EvidenceAspect.__members__["解释"] is not EvidenceAspect.INTERPRETATION
    or len(interpretation_sources) != 1
    or interpretation_sources[0].id != "source.quanshu-juan1-wikisource"
  ):
    raise ValueError("Installed knowledge interpretation source or aspect changed")
  source = interpretation_sources[0]
  if not isinstance(source, Source) or source.lineage_id != "lineage.quanshu-wikisource":
    raise ValueError("Installed knowledge interpretation lineage changed")
  entries = catalog.filter_entries(source_id=source.id)
  if len(entries) != INTERPRETATION_ENTRY_COUNT or any(
    entry.show_by_default or not entry.recheck or not entry.tracking_url for entry in entries
  ):
    raise ValueError("Installed knowledge interpretation entries or default display changed")
  # 全量内容由源码侧参考核对；这里消费主星、杂曜、年度、四化与总论代表条目。
  for identifier, quote in (
    ("entry.interpretation.ziwei-fubi", "無輔弼同行則為孤君，雖美玉不足。"),
    ("entry.interpretation.tianxing-rumiao", "入庙则吉。"),
  ):
    entry = catalog.get(identifier)
    citations = catalog.references(identifier)
    if (
      not isinstance(entry, KnowledgeEntry)
      or entry.premise_status is not PremiseStatus.待定
      or entry.statement == quote
      or not citations
      or citations[0].quote != quote
      or citations[0].aspects != (EvidenceAspect.解释,)
    ):
      raise ValueError("Installed knowledge interpretation citation changed")
  for name, query, suffix, concept_ids, detail_field, fragment in (
    (
      "流年昌曲",
      "不能耐久",
      "liunian-changqu",
      ("concept.liunian.changqu",),
      "exceptions",
      "不能耐久",
    ),
    (
      "化祿",
      "科权相逢必作大臣之职",
      "hualu-kequan",
      ("concept.sihua.hualu",),
      "limits",
      "小限、大限",
    ),
    (
      "火星",
      "金谷常安乐",
      "yangtuohuoling-general",
      (
        "concept.star.qingyang",
        "concept.star.tuoluo",
        "concept.star.huoxing",
        "concept.star.lingxing",
      ),
      "exceptions",
      "山寺僧",
    ),
  ):
    (concept,) = catalog.find(name)
    matches = catalog.topic(concept.id).search_entries(query)
    if [e.id for e in matches] != ["entry.interpretation." + suffix]:
      raise ValueError("Installed interpretation topic or quote search changed")
    document = json.loads(json.dumps(catalog.select_entries([matches[0].id]).to_dict()))
    entry_data = document["entries"][0]
    detail = entry_data[detail_field]
    detail_text = " ".join(detail) if isinstance(detail, list) else detail
    if (
      entry_data["concept_ids"] != list(concept_ids)
      or not entry_data["premises"]
      or fragment not in detail_text
      or entry_data["premise_status"] != PremiseStatus.待定.value
      or query not in document["citations"][0]["quote"]
    ):
      raise ValueError("Installed interpretation JSON lost subjects or conditions")


if __name__ == "__main__":
  main(sys.argv[1])
