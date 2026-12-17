---
name: 12306-skill
description: 查询中国铁路 12306 的直达余票、票价、起售时间、候补限制、中转换乘、列车经停和车站电报码。适用于高铁、动车和普速列车出行查询。
---

# 12306 Skill

## Quick Start

- 在本文件所在目录运行，使用 Python 3.10+ 和 `requests`。命令输出采用 UTF-8。
- 查看可用工具：`python scripts/12306_apis.py list-tools`
- 调用工具：`python scripts/12306_apis.py <tool-name> [--arg value ...]`

## Tool Commands

- `refresh-cache`: 强制刷新站点数据和直达、中转查询路径。正常查询会自动管理缓存。
- `get-current-date`: 获取当前日期，以上海时区（Asia/Shanghai, UTC+8）为准，返回格式 `yyyy-MM-dd`。主要用于解析相对日期。
- `get-stations-code-in-city`: 通过中文城市名查询该城市所有火车站的名称及其对应的 `station_code`。
- `get-station-code-of-citys`: 通过中文城市名查询代表该城市的 `station_code`。
- `get-station-code-by-names`: 通过具体中文车站名查询其 `station_code` 和车站名。
- `get-station-by-telecode`: 通过 `station_telecode` 查询车站详细信息（名称、拼音、所属城市等），常用于补充查询与调试。
- `get-tickets`: 查询直达余票、票价、起售时间和候补提示。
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
- `train_filter_flags` (可选, string, 默认 `""`): 最多 8 个大写标记，匹配任一标记即可，例如 `GD`。支持：
  - `G` 高铁/城际
  - `D` 动车
  - `Z` 直达
  - `T` 特快
  - `K` 快速
  - `O` 其他
  - `F` 复兴号
  - `S` 智能动车组
- `earliest_start_time` (可选, int, 默认 `0`): 最早发车小时（含），范围 `0-23`。
- `latest_start_time` (可选, int, 默认 `24`): 最晚发车小时（不含），须大于最早小时且不超过 24。
- `sort_flag` (可选, string, 默认 `""`): 排序字段，可选 `startTime` / `arriveTime` / `duration`。
- `sort_reverse` (可选, bool, 默认 `false`): 是否倒序。
- `limited_num` (可选, int, 默认 `0`): 非负整数，`0` 表示不限制。
- `format` (可选, string, 默认 `text`): 输出格式，可选 `text` / `csv` / `json`。

### `get-interline-tickets`

- `date` (必填, string): 出发日期，格式 `YYYY-MM-DD`，且不能早于当天。
- `from_station` (必填, string): 出发站，站名或电报码。
- `to_station` (必填, string): 到达站，站名或电报码。
- `middle_station` (可选, string, 默认 `""`): 指定中转站，站名或电报码；留空表示自动推荐中转站。
- `show_wz` (可选, bool, 默认 `false`): 是否显示无座方案。
- `train_filter_flags` (可选, string, 默认 `""`): 过滤规则同 `get-tickets`，按第一程判断。
- `earliest_start_time` (可选, int, 默认 `0`): 最早发车小时（含）。
- `latest_start_time` (可选, int, 默认 `24`): 最晚发车小时（不含）。时间范围同直达查询。
- `sort_flag` (可选, string, 默认 `""`): 排序字段，可选 `startTime` / `arriveTime` / `duration`。
- `sort_reverse` (可选, bool, 默认 `false`): 是否倒序。
- `limited_num` (可选, int, 默认 `10`): 至少为 1。筛选后结果可能少于此数量。
- `format` (可选, string, 默认 `text`): 输出格式，可选 `text` / `json`。

### `get-train-route-stations`

- `train_code` (必填, string): 车次号，例如 `G1033`。
- `depart_date` (必填, string): 运行日期，格式 `YYYY-MM-DD`。
- `format` (可选, string, 默认 `text`): 输出格式，可选 `text` / `json`。

## Args Examples

```bash
python scripts/12306_apis.py get-current-date
python scripts/12306_apis.py get-stations-code-in-city --city "北京"
python scripts/12306_apis.py get-tickets --date "$(python scripts/12306_apis.py get-current-date)" --from_station "北京" --to_station "上海" --train_filter_flags G --sort_flag duration --limited_num 5
python scripts/12306_apis.py get-interline-tickets --date "$(python scripts/12306_apis.py get-current-date)" --from_station "成都" --to_station "广州" --limited_num 5 --format json
python scripts/12306_apis.py get-train-route-stations --train_code G531 --depart_date "$(python scripts/12306_apis.py get-current-date)"
```

## Execution Rules

- 用户说今天、明天、下周等相对日期时，先运行 `get-current-date`，按北京时间计算目标日期。示例使用 Bash 或 PowerShell 的命令替换。
- 优先按车次类型、发车时段和数量筛选。开启倒序或显示无座时直接传 `--sort_reverse` 或 `--show_wz`，无需传入布尔值。
- 跨日行程用 `--format json` 核对 `start_date` 和 `arrive_date`。中转结果的 `ticketList` 包含分段车次、时间和票价，换站时提醒用户预留交通时间。
- 优先使用 `sale_note` 和 `standby_note` 解读售票状态。区分尚未开售、暂停发售、无票和余票未知。已开售车次也可能有 `sale_time`，不能仅凭该字段判断。候补限制为空不保证能提交。
- 命令返回非零退出码时，按标准错误说明查询失败。查询成功且结果为空时，说明当前条件下未查到结果。批量查询站名或城市时逐项检查 `error`。
