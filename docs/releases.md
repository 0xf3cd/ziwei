# 版本变化

[项目入口](../README.md) · [完整命盘与盘面](chart.md) · [发布操作与失败处理](releasing.md)

本页记录各版本源码的功能与兼容变化。是否已经公开发行，以
[PyPI](https://pypi.org/project/ziwei/)和[GitHub Releases](https://github.com/0xf3cd/ziwei/releases)为准。

## 0.6.0

### 新增

- 卷一《诸星问答论》增加昌曲、流年昌曲、辅弼魁钺、禄存、天马、四化与羊陀火铃等十八节的33条记录，总计71条。
  流年昌曲及四化含义可独立查询；魁钺和总论按多概念共用条目，条件与例外随记录保留。
  用法见[四化、年度与共享总论](knowledge.md#读取四化年度与共享总论)。
- 知识目录支持主题阅读、正文及原引检索、选中条目连同出处读取，以及前端可编码的五类完整记录。
  条件、例外、待决状态和来源谱系随记录保留；增加“年支天空”知识概念，不增加安星实现。
  用法见[多源读取示例](knowledge.md#阅读主题与检索正文)和[中文入口](knowledge.md#中文入口)。
- `ziwei.result`把已有命盘的读数导出为结果记录并与JSON文本互转：本命十二宫、身宫、五行局、
  星位、生年四化与大限，以及导出时选择的亮度、运限和流年。结果不保存原始出生记录、口径、所选表、
  规则标识或版本；读回时不调用历法、不重新排盘，也不按现行规则重算。字段与读取检查见[结果JSON](result.md)。
- `iter_yunxian()`与`iter_liunian()`分别逐岁、逐年产生读数，用`islice`取所需窗口交给`result_of()`。
  `render_text()`也接受读回的结果，显示保存的亮度等级；用法见[结果读盘](result.md#用文本盘面读保存结果)。

### 兼容变化

- `KnowledgeEntry`移除`show_by_default`、`recheck`和`tracking_url`，`RuleVariant`移除`tracking_url`。
  `Catalog.to_dict()`不再导出这些字段，`search_entries()`也不再检索复核事项。
  调用`filter_entries()`或`search_entries()`时请删去`show_by_default`，由调用方决定展示哪些条目。
  `premise_status`只说明前提是否明确。安星与口径的待核事项见[#43](https://github.com/0xf3cd/ziwei/issues/43)，
  卷一解释的纸本核对见[#11](https://github.com/0xf3cd/ziwei/issues/11)。
- 宫名主成员改为`FUQI = "夫妻"`、`JIAOYOU = "交友"`，文本与JSON采用新值，官禄保持不变。
  旧拼音成员`QIQIE`、`NUPU`及中文`妻妾`、`奴仆`、`仆役`保留别名；用旧中文字符串构造枚举会失败。
- 移除`ziwei.render.render_svg()`，`doushu.render`中的同名入口随之移除。需要图形盘面时，
  读取结果JSON后自行绘制；文本盘面`render_text()`保留。
- 文档修复API重复锚点，自动编号的节锚点由`id…`改为`sec…`。引用旧编号锚点的外部链接需重新定位；
  手工命名的锚点（如`month-star-policy`）保持不变。

## 0.5.0

### 新增

- 天刑、天姚按生月，天哭、天虚按解析后年支安入；天伤固定奴仆宫、天使固定疾厄宫。
  完整星集由30增至36，旧星顺序与规则标识保持。
  月系归月可用`ChartConfig.month_star_leap_month_policy`单独指定，省略时跟随命身；
  用`month_star_policy`读取实际选择。用法见[安星与归月](stars.md)。
- 独立知识目录补齐其余十二主星的星性与条件解释，十四主星各两条，共28条。
  另加天空地劫、伤使、刑、姚、哭虚五节各两条，共38条；成对论述关联两概念，天空仅作局部文献称名。
  原引、前提、例外与展示资格分别读取，全部不默认展示；不增加按盘匹配。
  用法见[按星曜和来源查解释](knowledge.md#按星曜和来源查解释)。
- 新增`liunian_palace_dizhi()`和`liunian_palaces()`查询年度十二宫及同支本命内容；
  `liunian_sihua()`显式选择讲义表查询年度四化，生年与年度标记分别读取。
  旧`liunian_view()`保持一宫含义，完整例子与六列文本表见[流年指南](liunian.md#从出生记录读取年度十二宫)。
- 领域类型提供直接中文别名，结果提供只读中文属性，例如`流年星曜(2024).陀罗`。
  两种名称使用同一类型与计算结果；原构造关键字和英文／拼音入口保持。双名映射及完整示例见
  [中文领域入口](api.md#中文领域入口)，也可从对应`doushu.*`模块导入。

### 兼容变化

- 依赖完整星集数量的调用方需适配36星；`place_month_stars()`现在返回辅弼与刑姚四星。
  `ChartConfig`增加可选字段，`asdict()`也会包含它；原有三项必填口径不变。
  未指定月系覆盖时，原有星曜仍沿用旧调用的归月选择。显式改选月系归月会影响辅弼与刑姚；
  天马默认按年支，不随之改变，改用月支天马时才随月系取月。
- 精确依赖升级为`celestial-calendar==1.1.1`与`tzdata==2026.6`；解析结果记录实际使用的新版历法与时区版本。
- tzdata 2026.6（IANA 2026f）采用古巴取消2026-11-01回拨的安排。例如，`America/Havana`的2027-01-15 12:00
  从UTC−05改为UTC−04，对应UTC从17:00改为16:00；`Cuba`别名相同。数据变化见
  [IANA 2026f说明](https://github.com/eggert/tz/blob/2026f/NEWS)。
- macOS arm64的最低版本从14升至15。Linux仍要求x86_64 glibc 2.26或aarch64 glibc 2.24，Windows仍为amd64。
- 上游将原生层识别的输入越界统一为`ValueError`；本仓既有的日期范围校验继续拒绝越界输入。
  计算、资源及内部故障仍以`celestial_calendar.CelestialError`原样传播。调用方应按异常类处理，不要依赖上游消息文本做分支。
- UTC换算改用上游时间接口，删除本仓自持闰秒表与儒略日换算。需要UTC瞬间的入口仍拒绝1972年前输入，
  三种农历算法的范围与流年日期政策不变。
- 换算舍入可能使极贴近立春的微秒输入改变归年及命盘。例如，采用立春换年时，UTC
  `2024-02-04 08:27:06.443958`在旧组合下归2024年，新组合下归2023年；生年四化、五行局等随之改变。
  立春UT1时刻及“出生UT1日数大于或等于立春日数时归新年”的比较规则不变，不加容差。

## 0.4.1

- 新增同版安装与导入别名`doushu`。它精确依赖`ziwei==0.4.1`，转发对应公开子模块中的原对象，
  支持`from doushu.chart import create_chart`及独立知识查询；原有`ziwei.*`路径不变。
- `doushu`只提供纯Python wheel，Python与平台要求不扩大；领域算法、历法依赖和已有API不变。

## 0.4.0

### 新增

- 独立知识目录增加《诸星问答论》中紫微、天府的首批解释，按星曜和来源读取原引及条件。
  `EvidenceAspect`新增`INTERPRETATION`及中文别名`解释`；原有成员不变。
  首批四条不默认展示，用法见[按星曜和来源查解释](knowledge.md#按星曜和来源查解释)。
- 新增小限、童限的虚岁查询，以及已有命盘的三套运限并读。童限可选择包含或不含大限起限当岁。
  用法和规则出处见[运限指南](yunxian.md)。
- 新增`liunian_stars()`查询年度禄存、擎羊与陀罗，`liunian_view()`一起读取流年命宫对应的本命宫内容。
  `LiunianView`的`liunian`与`natal`分别保存年度和本命内容，`ZiweiChart`不增加字段；日期仍先按所选年界确定纪年。
  用法见[流年指南](liunian.md)。

### 改进

- 精简工具链自测中的重复文档构建与发布脚本用例；真实文档导出、发布身份和制品字节检查保留。
- 重复的总星数断言改从星曜枚举派生，总星数的字面检查只保留一处；README安装示例不再钉项目版本。
- 文档补充按星名查询规则与出处的示例，以及已有主星名单、批量亮度查询和命盘相等性行为的说明；这些接口与行为不变。

### 兼容变化

- 删除`ziwei.knowledge.data.CATALOG_VERSION`和`Catalog.version`，构造目录不再接收`version=`。
  语料变化由源码提交与发行版本定位；来源版次、核验日期和快照摘要保留。
- 删除`KnowledgeEntry.chart_match`；目录仍只提供独立知识查询，不判定某张命盘是否满足条目前提。
- 删除`LiunianYear.precision`；区间端点仍为`date`，日期年界与输入要求不变。
- 删除`DisplayEligibility`枚举，将`KnowledgeEntry.display`改为必填的`show_by_default: bool`。
  原`可默认展示`对应`True`，`暂不默认展示`对应`False`；默认展示仍须前提明确、整理完成并引用已核来源。
- `filter_entries()`删除`display=`与`default_only=`参数，改用`show_by_default=`：
  `None`（默认）不按展示资格筛选，`True`只取可默认展示条目，`False`只取暂不默认展示条目。
  原`default_only=True`改写为`show_by_default=True`；原`default_only=False`改写为不传该参数或传`None`，
  不应改成`show_by_default=False`。字段与查询不接受整数或字符串代替布尔值。

上述兼容精简不改变原有排盘规则、数值、依赖版本或公开结果的构造校验。

## 0.3.0

### 新增与改进

- **红鸾／天喜**：完整星集由28星增至30星，按年支安入，文本和SVG盘面随之显示两星。
  用法与规则来源见[30星安星](stars.md)。
- **十四主星七级亮度**：提供《紫微斗數全書》卷二固定电子录文的具名表，按已有星位查询；
  文本与SVG可显式选择显示亮度，不改变安星位置。表的范围、校异与底本限度见[亮度指南](brightness.md)。
- **第一层流年**：`liunian_minggong()`按已确定纪年定位命宫；`liunian_on_date()`按显式选择的
  正月初一日期或立春日期确定纪年及`[start, end)`区间。与本命盘叠读可组合已有`palace_view()`，
  不给本命结果增加字段。输入、范围及日期基准见[流年指南](liunian.md)。
- **组合与验证说明**：明确工厂与公开直接构造各自核验的关系，保留原有构造行为；
  两星、亮度和流年分别增加有出处的离线对照，外部观测与项目采用预期分开保存。

### 兼容与范围

- 依赖完整星集数量为28的调用方需适配30星；原星曜身份与规则标识保留。
- 流年年界不设默认，也不继承本命配置。日期查询只接收`date`，拒绝`datetime`；
  立春日期把所在整日归新年，不提供交接瞬间查询。本命立春换年仍按瞬间处理。
- 亮度表的纸本底本仍未核定，流年仍缺独立完整生辰盘与专业软件原始样本。
  来源单元测试、安装消费和合成组合不作为独立整盘认证，见[亮度指南](brightness.md)及
  [流年验证限度](liunian.md#来源与验证限度)。
- 依赖版本与支持平台不变，见[安装要求](../README.md#安装要求)。
  本版不增加小限、流月、流日、流曜或运限四化。

## 0.2.0

### 新增与改进

- **按宫查询**：`ziwei.chart.palace_view()`返回已有命盘中一宫的星曜、生年四化及身宫标记；
  `ziwei.palaces.opposite_dizhi()`与`sanfang_sizheng()`查询对宫和三方四正。用法见[按宫查询](chart.md#按宫读取)。
- **静态SVG**：`ziwei.render.render_svg()`显示十二宫、28星、生年四化、身宫与大限，
  可突出选定宫位的三方四正。原文本盘面保留。SVG入口已在0.6.0移除，见上文0.6.0的兼容变化。
- **输入与时间边界**：公开值对象更早拒绝非法类型、值域及字段组合，完整盘进一步核对组件关系。
  民用钟面标签与需要瞬间的消歧路径分别说明，补齐立春、真太阳时跨日和算法范围端点的检查。
  具体行为见[出生输入](birth.md)、[时区与历法](calendar.md)和[解析层](resolver.md)。
- **知识与出处**：参考表消费实际执行定义，补充来源短引、异读与未决前提的说明；
  既有稳定标识与中文别名保留，不把未核实出处标成定论，见[知识组织](knowledge.md)。

### 兼容变化

- 移除`ziwei.serialization`模块及其`dumps_chart()`、`loads_chart()`，不再读取旧JSON命盘。
  同时移除`ziwei.chart.recalculate()`和`ZiweiChart.software_version`字段。
  不提供替代存储格式、兼容壳或迁移入口；需要新盘时，从原始出生记录与显式口径调用`create_chart()`。
  已发布的0.1.0及其制品不变，旧版JSON文字往返问题保留在[#32](https://github.com/0xf3cd/ziwei/issues/32)，关闭不表示修复该版本。
- 原先可能延后失败的非法值现在会在构造时拒绝；不要依赖无效对象能先构造成功。
  具体校验边界见[组合与失败](architecture.md#组合与失败)。
- 时区资源不可用统一抛`zoneinfo.ZoneInfoNotFoundError`并保留原因。
  直接调用`IanaTimezone.require_resolvable()`且捕获`ValueError`的代码需调整；权限与不相关读取故障仍原样传播。
  独立调用`current_timezone_data()`读取版本时仍保留原异常，见[时区资源错误](calendar.md)。
- `CalculationInput.supported_lunar_year_range`保存所选算法在构造时的支持范围，由构造器取得，
  不是调用者新增的必填参数。直接构造完整盘仍不重新验证公农历对应或时区偏移，应优先使用`create_chart()`。

依赖版本与支持平台不变，见[安装要求](../README.md#安装要求)。本版不扩充星数，不增加格局、运限或吉凶解释。

## 0.1.0

首个公开发行：[PyPI 0.1.0](https://pypi.org/project/ziwei/0.1.0/)与
[v0.1.0 Release](https://github.com/0xf3cd/ziwei/releases/tag/v0.1.0)，
对应源码`206723d794bbf9333062ab0f07beb0d9e4751b2e`。
交付出生输入、历法解析、28星安星、生年四化、大限、完整命盘与文本显示，以及独立知识目录。
