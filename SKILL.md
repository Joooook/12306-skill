---
name: 12306-skill
description: 使用 Python 脚本调用 12306 接口，查询车票、车站和列车信息。
---

# 12306 Skill

查询中国铁路 12306 的车次、余票、经停、车站编码。只读，不涉及登录与购票。

## 本机落地位置（重要）

脚本在 `/opt/data/skills/travel/12306-skill/`，**不用先 cd**，直接绝对路径调用：

```bash
python3 /opt/data/skills/travel/12306-skill/scripts/12306_apis.py <tool-name> [--arg value ...]
```

缓存文件（`stations.json`、`lcquery_path`）落在 skill 根目录，有效期 1 天，别手动删。

## Quick Start

- 查当前日期：`get-current-date`（相对日期先问它，别自己算）
- 查城市所有车站：`get-stations-code-in-city --city "北京"`
- 查直达余票：`get-tickets --date YYYY-MM-DD --from_station 北京 --to_station 上海`
- 查车次经停：`get-train-route-stations --train_code G547 --depart_date YYYY-MM-DD`

## 硬约束（踩过的坑）

1. **必须限流**：不加 `--train_filter_flags`（G/D/Z/T/K 组合）和 `--limited_num`，一次查询会把整天几十趟车全吐出来。默认带上这两个参数。
2. **`date` 不能早于今天**（Asia/Shanghai），查历史车次会直接报错。
3. **中转查询不可用**：`get-interline-tickets` 依赖的 `/otn/lcQuery/queryG` 对未登录请求返回登录页 HTML，脚本已改成返回明确提示。要中转方案就让用户自己在 12306 网页/App 看，不要反复重试。
4. 站名可传中文站名（`北京南`）或电报码（`VNP`）；只传城市名（`北京`）时脚本自己选代表站。
5. 上游脚本本身有三个 bug（已在本机修复，更新上游时别覆盖掉）：`__file__` 直接拼路径、init 页正则失效、缺 UA/session。修复细节见下方"本机修补记录"。

## Tool Commands

- `refresh-cache`: 刷新本地缓存（站点数据与 lcquery 路径）,非特殊情况不调用。
- `get-current-date`: 获取当前日期，以上海时区（Asia/Shanghai, UTC+8）为准，返回格式 `yyyy-MM-dd`。主要用于解析相对日期。
- `get-stations-code-in-city`: 通过中文城市名查询该城市所有火车站的名称及其对应的 `station_code`。
- `get-station-code-of-citys`: 通过中文城市名查询代表该城市的 `station_code`。
- `get-station-code-by-names`: 通过具体中文车站名查询其 `station_code` 和车站名。
- `get-station-by-telecode`: 通过 `station_telecode` 查询车站详细信息（名称、拼音、所属城市等），常用于补充查询与调试。
- `get-tickets`: 查询 12306 直达余票信息。
- `get-interline-tickets`: 查询 12306 中转余票信息。
- `get-train-route-stations`: 查询特定车次在指定日期的经停站、到发时间和停留信息。

## 函数调用参数说明

### `refresh-cache`

- 无参数。

### `get-current-date`

- 无参数。

### `get-stations-code-in-city`

- `city` (必填, string): 城市名，例如 `北京`。

### `get-station-code-of-citys`

- `citys` (必填, string): 一个或多个城市名，使用 `|` 分隔，例如 `北京|上海`。

### `get-station-code-by-names`

- `station_names` (必填, string): 一个或多个车站名，使用 `|` 分隔，例如 `北京南|上海虹桥`。

### `get-station-by-telecode`

- `station_telecode` (必填, string): 车站电报码，例如 `BJP`。

### `get-tickets`

- `date` (必填, string): 出发日期，格式 `YYYY-MM-DD`，且不能早于当天。
- `from_station` (必填, string): 出发站，可传站名（如 `北京南`）或电报码（如 `VNP`）。
- `to_station` (必填, string): 到达站，可传站名或电报码。
- `train_filter_flags` (可选, string, 默认 `""`): 车次过滤标记，可组合（如 `GD`）。支持：
  - `G` 高铁/城际
  - `D` 动车
  - `Z` 直达
  - `T` 特快
  - `K` 快速
  - `O` 其他
  - `F` 复兴号
  - `S` 智能动车组
- `earliest_start_time` (可选, int, 默认 `0`): 最早发车小时（含），范围建议 `0-23`。
- `latest_start_time` (可选, int, 默认 `24`): 最晚发车小时（不含），范围建议 `1-24`。
- `sort_flag` (可选, string, 默认 `""`): 排序字段，可选 `startTime` / `arriveTime` / `duration`。
- `sort_reverse` (可选, bool, 默认 `false`): 是否倒序。
- `limited_num` (可选, int, 默认 `0`): 返回数量限制，`0` 表示不限制。
- `format` (可选, string, 默认 `text`): 输出格式，可选 `text` / `csv` / `json`。

### `get-interline-tickets`

- `date` (必填, string): 出发日期，格式 `YYYY-MM-DD`，且不能早于当天。
- `from_station` (必填, string): 出发站，站名或电报码。
- `to_station` (必填, string): 到达站，站名或电报码。
- `middle_station` (可选, string, 默认 `""`): 指定中转站，站名或电报码；留空表示自动推荐中转站。
- `show_wz` (可选, bool, 默认 `false`): 是否显示无座方案。
- `train_filter_flags` (可选, string, 默认 `""`): 过滤规则同 `get-tickets`。
- `earliest_start_time` (可选, int, 默认 `0`): 最早发车小时（含）。
- `latest_start_time` (可选, int, 默认 `24`): 最晚发车小时（不含）。
- `sort_flag` (可选, string, 默认 `""`): 排序字段，可选 `startTime` / `arriveTime` / `duration`。
- `sort_reverse` (可选, bool, 默认 `false`): 是否倒序。
- `limited_num` (可选, int, 默认 `10`): 返回数量限制。
- `format` (可选, string, 默认 `text`): 输出格式，可选 `text` / `json`。

### `get-train-route-stations`

- `train_code` (必填, string): 车次号，例如 `G1033`。
- `depart_date` (必填, string): 运行日期，格式 `YYYY-MM-DD`。
- `format` (可选, string, 默认 `text`): 输出格式，可选 `text` / `json`。

## Args Examples

```bash
B=/opt/data/skills/travel/12306-skill/scripts/12306_apis.py
python3 $B get-current-date
python3 $B get-stations-code-in-city --city "北京"
python3 $B get-tickets --date "2026-12-15" --from_station "北京" --to_station "上海" --train_filter_flags "G" --limited_num 8 --sort_flag startTime --format text
python3 $B get-train-route-stations --train_code "G547" --depart_date "2026-12-15"
```

## Execution Rules

- 请尽量使用接口的筛选功能，来筛选必要的信息，以此节省Token。

## 安全边界（2026-12-11 审查结论）

- **不接触凭证**：只读查询，不登录、不使用任何 token/cookie 以外的隐私数据。脚本自取的 JSESSIONID 是匿名会话，进程退出即废弃，不落盘。
- **数据出站仅限 4 个 12306 官方域**：`kyfw.12306.cn`、`search.12306.cn`、`www.12306.cn`（第三个只用来抓站名字典）。没有任何第三方上报、埋点、遥测。
- **无代码执行面**：全文无 `eval` / `exec` / `subprocess` / `__import__` / `pickle`。参数（站名、日期）只做字典查表和 `urlencode`，f-string 里的站名不会被求值（已用 `{__import__("os").system(...)}` 探针实测确认）。
- **写盘只有两个文件**，都在 skill 根目录、700 权限：`stations.json`（站名字典）和 `lcquery_path`（一行常量）。无路径穿越。
- **缓存已被当外部输入处理**：`stations.json` 加载失败或结构异常时自动重抓，不会让 skill 崩掉。
- 上游仓库全貌只有 4 个文件，无 `.github`、无安装脚本、无 postinstall 钩子。
- 运行时副作用：每次查询会向 12306 发 1~3 个匿名 GET。频率过高可能触发 12306 IP 限流（返回空结果或验证码页），不是安全问题但会影响可用性——不要拿它做高频轮询。

## 本机修补记录（2026-12-11）

上游 v0.1.0 在本机开箱不可用，已直接改 `scripts/12306_apis.py`，四处：

1. `os.path.join(__file__, "..", ...)` → `os.path.dirname(os.path.abspath(__file__))`。原写法把 `__file__` 当目录拼，Python 3.14 下直接 `NotADirectoryError`，任何命令都跑不起来。
2. `get_lc_query_path()` 原来正则在 `/otn/lcQuery/init` 页里抠 `var lc_search_url = '...'`。该页现已 302 到登录页，正则永远失败、`init()` 抛错连累所有命令。现改为直接返回常量 `/otn/lcQuery/queryG`。
3. 全局 `SESSION` + 固定 `User-Agent` + `Referer` + `timeout=20`。原代码裸 `requests.get` 无 UA 无超时。
4. `get-interline-tickets` 加了预检：接口回 HTML（登录墙）时直接返回明确错误，不再走到 JSON 解析炸栈。

更新上游时这四处要重新打，或直接不更新。
