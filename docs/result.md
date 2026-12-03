# 结果JSON

[项目入口](../README.md) · [完整命盘与盘面](chart.md) · [API](api.md#结果json)

把已排好的命盘存成JSON，交给别的程序读取和绘制。结果只存读数：宫位、星位、四化、大限，
以及导出时选择的亮度、运限和流年。读回时不调用历法，也不重新排盘。

## 导出与读回

下面沿用[完整命盘](chart.md#排盘与显示)的合成输入。`result_of()`从已有命盘取读数，
`dumps()`写成JSON文本，`loads()`读回同样的值。

```{doctest}
>>> import json
>>> from itertools import islice
>>> from ziwei.birth import Gender, LunarBirthRecord
>>> from ziwei.brightness import BrightnessTable
>>> from ziwei.chart import create_chart
>>> from ziwei.config import ChartConfig, DayRollover, LeapMonthPolicy, YearBoundary
>>> from ziwei.ganzhi import Dizhi
>>> from ziwei.result import dumps, iter_liunian, iter_yunxian, loads, result_of
>>> from ziwei.sihua import SihuaVariant
>>> from ziwei.tongxian import TongxianBoundary
>>> chart = create_chart(
...   LunarBirthRecord(
...     year=2024, month=1, day=1, is_leap_month=False, shichen=Dizhi.子, gender=Gender.女,
...   ),
...   ChartConfig(
...     leap_month_policy=LeapMonthPolicy.上半月归本月下半月归下月,
...     day_rollover=DayRollover.早晚子时同日,
...     year_boundary=YearBoundary.农历正月初一,
...   ),
...   sihua_variant=SihuaVariant.排命盘口诀转录,
... )
>>> result = result_of(
...   chart,
...   brightness_table=BrightnessTable.全书卷二录文,
...   yunxian=(
...     reading
...     for reading in islice(iter_yunxian(chart, tongxian_boundary=TongxianBoundary.起限当岁不含), 30)
...     if reading.age in (3, 30)
...   ),
...   liunian=islice(iter_liunian(2026, sihua_variant=SihuaVariant.王亭之讲义转录), 1),
... )
>>> text = dumps(result)
>>> loads(text) == result
True
>>> data = json.loads(text)
>>> list(data)
['palaces', 'shengong', 'bureau', 'stars', 'sihua', 'decades', 'brightness', 'yunxian', 'liunian']
>>> print(json.dumps(data["yunxian"], ensure_ascii=False))
[{"age": 3, "xiaoxian": "申", "tongxian": "酉", "decade": null}, {"age": 30, "xiaoxian": "巳", "tongxian": null, "decade": "子"}]
```

`dumps()`的文本不转义中文，保存时用UTF-8。

示例的本命四化与年度四化分别选表；年度入口当前只支持`SihuaVariant.王亭之讲义转录`。
选表用法见[生年四化](sihua-decades.md)与[年度四化](liunian.md#具名年度四化)。
另外两项导出选择见[亮度表](brightness.md)与[童限的起限当岁边界](yunxian.md#选择童限的起限当岁边界)。

## 按需取运限与流年

`iter_yunxian()`从虚岁1读到命盘末限终止虚岁，包含两端；须显式选择童限边界。
`iter_liunian()`从指定纪年读到9999年，包含两端，不需要本命盘。
省略`sihua_variant`时流年不含年度四化。两个入口都在首次迭代时校验参数；
起始纪年须为1至9999的整数，布尔值和其他类型抛`TypeError`，越界抛`ValueError`。

用`islice`截取窗口，也可按读数筛选。下面各取前三条，流年从出生干支纪年起读：

```{doctest}
>>> selected = result_of(
...   chart,
...   yunxian=islice(iter_yunxian(chart, tongxian_boundary=TongxianBoundary.起限当岁不含), 3),
...   liunian=islice(iter_liunian(chart.calculation.ganzhi_year), 3),
... )
>>> [reading.age for reading in selected.yunxian]
[1, 2, 3]
>>> [reading.ganzhi_year for reading in selected.liunian]
[2024, 2025, 2026]
```

运限和流年是独立的两组读数，窗口可以不同，不能按数组下标配对。只有调用方已知出生纪年，
并采用同一纪年口径时，虚岁n才对应出生纪年+n−1；结果文件本身不另存出生纪年。

`result_of()`在调用时消费传入的可迭代对象，按选取顺序冻结成元组；也接受不连续或倒序选择，
但同组不能重复年龄或纪年。一次性迭代对象用过即耗尽；传入的可迭代对象中途抛错时，
异常原样传出，已消费条目不回滚。
导出会做下文所列的[结果内部一致性检查](#读取时检查什么)，不重算小限、童限或年度值。
通过这些检查不代表运限读数来自同一张命盘。调用方须保证它们来自传给`result_of()`的那张`chart`。

## 用文本盘面读保存结果

`render_text()`接受`loads()`读回的结果。无亮度时，与直接显示运行时命盘逐字相同：

```{doctest}
>>> from ziwei.render import render_text
>>> saved = loads(dumps(result_of(chart)))
>>> render_text(saved) == render_text(chart)
True
>>> print(render_text(saved).splitlines()[0])
火六局 · 大限逆行 · 虚岁首尾包含
```

有亮度时显示文件里的等级，首行不补表名。
无论结果是否含亮度，给`ChartResult`另传非`None`的`brightness_table`都会抛`ValueError`。
宫内星曜按文件中的顺序显示。文本十二宫格显示本命读数，不显示保存的运限与流年层。

## 存了什么

键名与Python读数类型的字段同名，值是领域枚举的中文值，年龄与纪年是整数。年龄都是虚岁。

| 键 | 内容 |
|---|---|
| `palaces` | 本命十二宫，按宫名序，每宫有`name`、`tiangan`、`dizhi` |
| `shengong`、`bureau` | 身宫地支、五行局 |
| `stars` | 每颗星的`star`与所在`dizhi` |
| `sihua` | 生年四化的`lu`、`quan`、`ke`、`ji`四颗星；落宫从`stars`查 |
| `decades` | 行运方向`direction`和十二限`periods`；每限有`dizhi`与首尾包含的`start_age`、`end_age` |
| `brightness` | 所选亮度表中十四主星的`star`与`level` |
| `yunxian` | 所选虚岁`age`及其小限`xiaoxian`、童限`tongxian`、大限`decade`地支 |
| `liunian` | 所选纪年`ganzhi_year`、流年十二宫`palaces`（每宫有`name`、`dizhi`）、`lucun`、`qingyang`、`tuoluo`地支与年度四化`sihua` |

后三层只在导出时选择后出现。`brightness_table`、`yunxian`、`liunian`省略或传`None`时省略对应层；
`yunxian`、`liunian`传空迭代对象时写出空数组。完整签名见[API](api.md#结果json)。
`yunxian`中`tongxian`为`null`表示该岁不在所选边界的童限内，
`decade`为`null`表示首限之前；`liunian`中`sihua`为`null`表示未请求年度四化。

## 没存什么

结果不保存原始出生记录、`ChartConfig`中的口径与选择（含月系归月和天马查法）、
所选四化表或亮度表、童限边界、规则标识和软件版本，
也没有格式版本号。同一份结果读回后，看不出亮度来自哪张表、四化按哪张表查得。
需要留档时，另行保存出生资料、配置和导出时的选择。
从出生纪年开始导出流年时，首条读数会带出该纪年，如[按需取运限与流年](#按需取运限与流年)示例中的2024。
因此，不保存原始出生记录并不表示结果隐藏了出生纪年；分享前须检查所选读数。

## 读取时检查什么

`loads()`拒绝未知或缺少的键、错类型（布尔值和小数不当整数）、不认识的枚举值、重复键、
`NaN`与`Infinity`，也拒绝层内互相矛盾的读数：星曜重复、四化星不在`stars`中、
大限不相接或方向与地支走向不符、运限的大限不覆盖该岁等。除`NaN`、`Infinity`、`-Infinity`和JSON语法错误外，
错误消息以JSON路径开头：

```{doctest}
>>> loads(text.replace('"age": 30', '"age": 3'))
Traceback (most recent call last):
...
ValueError: $.yunxian: 虚岁不得重复
```

读取不按现行规则重算星位、亮度或四化。以后修正规则或增加星曜，已保存的结果仍按原值读回；
要按新规则得到新读数，从出生资料重新排盘再导出。
以后新增的键都是可选键，旧文件仍能读回；旧读取器仍拒绝不认识的新键。
