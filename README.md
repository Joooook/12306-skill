# <div align="center">12306-skill</div>

<div align="center">

[![](https://img.shields.io/badge/Joooook-blue.svg?logo=github&labelColor=497568&color=497568&style=flat-square)](https://github.com/Joooook)
[![](https://img.shields.io/badge/Python-3.10%2B-blue.svg?logo=python&logoColor=white&labelColor=192c3b&color=192c3b&style=flat-square)](https://www.python.org/)
![](https://img.shields.io/badge/Agent-Skill-2f855a.svg?style=flat-square)
![](https://img.shields.io/badge/12306-API-f59e0b.svg?style=flat-square)

</div>

基于 Python 的 12306 查询 Skill，在对话中调用。支持站点查询、直达余票查询、中转查询、车次经停查询。

## <div align="center">🚩Features</div>

<div align="center">

| 功能 | 状态 |
|---|---|
| 查询城市下全部车站编码 | ✅ |
| 查询城市代表站编码 | ✅ |
| 查询站名对应编码 | ✅ |
| 查询站点详情 | ✅ |
| 查询直达余票（筛选/排序/限制） | ✅ |
| 显示起售时间、暂停发售原因和候补限制 | ✅ |
| 查询中转余票（支持指定中转站） | ✅ |
| 查询车次经停信息 | ✅ |

</div>

## <div align="center">⚙️Requirements</div>

- Python `3.10+`
- 依赖：`requests`

安装依赖：

```bash
python -m pip install requests
```

## <div align="center">▶️Quick Start</div>

在 Skill 根目录执行。下面的命令适用于 Bash 和 PowerShell，使用脚本返回的北京时间日期。

```bash
python scripts/12306_apis.py list-tools
python scripts/12306_apis.py get-current-date
python scripts/12306_apis.py get-stations-code-in-city --city "北京"
python scripts/12306_apis.py get-tickets --date "$(python scripts/12306_apis.py get-current-date)" --from_station "北京" --to_station "上海" --train_filter_flags G --limited_num 5
python scripts/12306_apis.py get-interline-tickets --date "$(python scripts/12306_apis.py get-current-date)" --from_station "北京" --to_station "上海" --limited_num 3
```

## <div align="center">💡Notes</div>

- 直达和中转的 `--date` 使用 `YYYY-MM-DD`，不能早于北京时间当天。完整参数见 [SKILL.md](SKILL.md)。
- 直达查询支持 `text`、`csv` 和 `json`。CSV 保留原有 8 列，末尾新增「起售提示」和「候补提示」。中转和经停支持 `text`、`json`。
- 尚未开售时显示接口提供的起售时间。暂停发售时显示原因。候补限制仅作参考，能否提交以 12306 实际操作为准。
- `list-tools` 和 `get-current-date` 可离线执行。查询失败时错误写入标准错误，进程返回非零退出码。
- `scripts/stations.json` 缓存 1 天，更新失败时可使用上次有效数据。查票时从官网读取直达和中转路径，缺失时使用 `scripts/ticket_path`、`scripts/lcquery_path` 中的有效记录或默认路径。可执行 `python scripts/12306_apis.py refresh-cache` 强制刷新。

## <div align="center">☕️Donate</div>
请我喝杯奶茶吧。
<div align="center"> 
<a href="https://afdian.com/item/2a0e0cdcadf911ef9f725254001e7c00">
  <img src="https://s2.loli.net/2024/11/29/1JBxzphs7V6WcK9.jpg" width="500px">
</a>
</div>

