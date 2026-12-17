#!/usr/bin/env python3
"""Standalone CLI for the 12306 query tools."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from functools import cmp_to_key
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Callable, Literal
from urllib.parse import urljoin

import requests

VERSION = "0.2.0"
API_BASE = "https://kyfw.12306.cn"
SEARCH_API_BASE = "https://search.12306.cn"
WEB_URL = "https://www.12306.cn/index/"
TICKETS_INIT_URL = f"{API_BASE}/otn/leftTicket/init"
SHANGHAI = timezone(timedelta(hours=8))
CACHE_DIR = Path(__file__).resolve().parent
STATION_CACHE = CACHE_DIR / "stations.json"
SESSION = requests.Session()
SESSION.headers.update({"Accept-Language": "zh-CN,zh;q=0.9", "User-Agent": "Mozilla/5.0"})

MISSING_STATIONS = [{"station_id":"@cdd","station_name":"成  都东","station_code":"WEI","station_pinyin":"chengdudong","station_short":"cdd","station_index":"","code":"1707","city":"成都","r1":"","r2":""}]

TICKET_DATA_KEYS = ["secret_Sstr","button_text_info","train_no","station_train_code","start_station_telecode","end_station_telecode","from_station_telecode","to_station_telecode","start_time","arrive_time","lishi","canWebBuy","yp_info","start_train_date","train_seat_feature","location_code","from_station_no","to_station_no","is_support_card","controlled_train_flag","gg_num","gr_num","qt_num","rw_num","rz_num","tz_num","wz_num","yb_num","yw_num","yz_num","ze_num","zy_num","swz_num","srrb_num","yp_ex","seat_types","exchange_train_flag","houbu_train_flag","houbu_seat_limit","yp_info_new","40","41","42","43","44","45","dw_flag","47","stopcheckTime","country_flag","local_arrive_time","local_start_time","52","bed_level_info","seat_discount_info","sale_time","56"]
STATION_DATA_KEYS = ["station_id","station_name","station_code","station_pinyin","station_short","station_index","code","city","r1","r2"]

SEAT_SHORT_TYPES = {"swz":"商务座","tz":"特等座","zy":"一等座","ze":"二等座","gr":"高软卧","srrb":"动卧","rw":"软卧","yw":"硬卧","rz":"软座","yz":"硬座","wz":"无座","qt":"其他","gg":"","yb":""}
SEAT_TYPES = {"9":{"name":"商务座","short":"swz"},"P":{"name":"特等座","short":"tz"},"M":{"name":"一等座","short":"zy"},"D":{"name":"优选一等座","short":"zy"},"O":{"name":"二等座","short":"ze"},"S":{"name":"二等包座","short":"ze"},"6":{"name":"高级软卧","short":"gr"},"A":{"name":"高级动卧","short":"gr"},"4":{"name":"软卧","short":"rw"},"I":{"name":"一等卧","short":"rw"},"F":{"name":"动卧","short":"rw"},"3":{"name":"硬卧","short":"yw"},"J":{"name":"二等卧","short":"yw"},"2":{"name":"软座","short":"rz"},"1":{"name":"硬座","short":"yz"},"W":{"name":"无座","short":"wz"},"WZ":{"name":"无座","short":"wz"},"H":{"name":"其他","short":"qt"}}
DW_FLAGS = ["智能动车组","复兴号","静音车厢","温馨动卧","动感号","支持选铺","老年优惠"]

STATIONS: dict[str, dict[str, str]] = {}
CITY_STATIONS: dict[str, list[dict[str, str]]] = {}
CITY_CODES: dict[str, dict[str, str]] = {}
NAME_STATIONS: dict[str, dict[str, str]] = {}

def parse_station_code(station: str) -> str | None:
    if re.fullmatch(r"[A-Z]+", station or "") and station in STATIONS:
        return station
    station = station[:-1] if station.endswith("站") else station
    if station in NAME_STATIONS:
        return NAME_STATIONS[station]["station_code"]
    return None


def parse_route_stations_data(raw_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(item) for item in raw_data]


def parse_route_stations_info(route_stations_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not route_stations_data: return []
    first = route_stations_data[0]
    result: list[dict[str, Any]] = [{
        "train_class_name": first.get("train_class_name"),
        "service_type": first.get("service_type"),
        "end_station_name": first.get("end_station_name"),
        "station_name": first.get("station_name"),
        "station_train_code": first.get("station_train_code"),
        "arrive_time": first.get("arrive_time"),
        "start_time": first.get("start_time"),
        "lishi": first.get("running_time"),
        "arrive_day_str": first.get("arrive_day_str")
    }]
    for routeStationData in route_stations_data[1:]:
        result.append({
            "station_name": routeStationData.get("station_name"),
            "station_train_code": routeStationData.get("station_train_code"),
            "arrive_time": routeStationData.get("arrive_time"),
            "start_time": routeStationData.get("start_time"),
            "lishi": routeStationData.get("running_time"),
            "arrive_day_str": routeStationData.get("arrive_day_str")
        })
    return result


def parse_tickets_data(raw_data: list[str]) -> list[dict[str, Any]]:
    result = []
    for item in raw_data:
        values = item.split("|")
        if len(values) < 14:
            raise ValueError("12306 余票记录缺少必要字段。")
        result.append(dict(zip(TICKET_DATA_KEYS, values)))
    return result


def sale_note(ticket: dict[str, Any]) -> str:
    if ticket.get("canWebBuy") != "IS_TIME_NOT_BUY":
        return ""
    # 暂停发售与未到起售时间共用 IS_TIME_NOT_BUY。
    hint = re.sub(r"<[^>]*>", " ", ticket.get("button_text_info") or "").strip()
    if "暂停" in hint or "停运" in hint:
        return hint
    raw = ticket.get("sale_time") or ""
    if re.fullmatch(r"\d{12}", raw):
        try:
            start = datetime.strptime(raw, "%Y%m%d%H%M")
            return f"尚未开售，起售时间 {start:%Y-%m-%d %H:%M}"
        except ValueError:
            pass
    return hint if hint and hint != "预订" else "暂不可售，请以 12306 为准"


def standby_note(ticket: dict[str, Any]) -> str:
    limit = ticket.get("houbu_seat_limit") or ""
    if limit:
        names = [SEAT_TYPES.get(code, {}).get("name", code) for code in limit]
        return "候补受限席别：" + "、".join(names)
    if ticket.get("houbu_train_flag") == "1":
        return "候补能否提交请以 12306 为准"
    return ""


def parse_ticket(ticket: dict[str, Any], stations: dict[str, str] | None, date: str | None) -> dict[str, Any]:
    # 过路车的始发日期可能早于乘车日期。用时间差处理 24:00 和跨日行程。
    day = datetime.strptime(date, "%Y-%m-%d") if date else datetime.strptime(ticket["start_train_date"], "%Y%m%d")
    hour, minute = map(int, ticket["start_time"].split(":"))
    hours, minutes = map(int, ticket["lishi"].split(":"))
    start = day + timedelta(hours=hour, minutes=minute)
    arrival = start + timedelta(hours=hours, minutes=minutes)
    price_key = "yp_info_new" if stations is not None else "yp_info"
    prices = extract_prices(ticket.get(price_key) or "", ticket.get("seat_discount_info") or "", ticket)
    names = stations or {}
    return {
        "train_no": ticket.get("train_no"),
        "start_train_code": ticket.get("station_train_code"),
        "start_date": start.date().isoformat(),
        "arrive_date": arrival.date().isoformat(),
        "start_time": start.strftime("%H:%M"),
        "arrive_time": ticket.get("arrive_time"),
        "lishi": f"{hours:02d}:{minutes:02d}",
        "from_station": ticket.get("from_station_name") or names.get(ticket.get("from_station_telecode"), ""),
        "to_station": ticket.get("to_station_name") or names.get(ticket.get("to_station_telecode"), ""),
        "from_station_telecode": ticket.get("from_station_telecode"),
        "to_station_telecode": ticket.get("to_station_telecode"),
        "prices": prices,
        "dw_flag": extract_dw_flags(ticket.get("dw_flag", "")),
        "sale_time": ticket.get("sale_time", ""),
        "canWebBuy": ticket.get("canWebBuy", ""),
        "button_text_info": ticket.get("button_text_info", ""),
        "houbu_train_flag": ticket.get("houbu_train_flag", ""),
        "houbu_seat_limit": ticket.get("houbu_seat_limit", ""),
        "sale_note": sale_note(ticket),
        "standby_note": standby_note(ticket),
    }


def parse_tickets_info(tickets_data: list[dict[str, Any]], stations: dict[str, str], date: str | None = None) -> list[dict[str, Any]]:
    return [parse_ticket(ticket, stations, date) for ticket in tickets_data]


def format_ticket_status(num: str) -> str:
    num = str(num if num is not None else "")
    if num.isdigit():
        return "无票" if int(num) == 0 else f"剩余{num}张票"
    if num in ("有", "充足"):
        return "有票"
    if num == "无":
        return "无票"
    if num in ("*", "--", ""):
        return "余票未知"
    return num


def price_lines(ticket: dict[str, Any]) -> list[str]:
    lines = []
    for price in ticket["prices"]:
        status = "暂不可售" if ticket.get("sale_note") else format_ticket_status(price.get("num"))
        lines.append(f"{price['seat_name']}: {status} {price['price']}元")
    return lines


def ticket_columns(ticket: dict[str, Any]) -> list[str]:
    return [
        ticket["start_train_code"],
        f"{ticket['from_station']}(telecode:{ticket['from_station_telecode']})",
        f"{ticket['to_station']}(telecode:{ticket['to_station_telecode']})",
        ticket["start_time"], ticket["arrive_time"], ticket["lishi"],
    ]


def format_tickets_info(tickets_info: list[dict[str, Any]]) -> str:
    if not tickets_info:
        return "没有查询到相关车次信息"
    lines = ["车次|出发站 -> 到达站|出发时间 -> 到达时间|历时"]
    for ticket in tickets_info:
        code, origin, destination, start, arrival, duration = ticket_columns(ticket)
        lines.append(f"{code} {origin} -> {destination} {start} -> {arrival} 历时：{duration}")
        for note in (ticket.get("sale_note"), ticket.get("standby_note")):
            if note:
                lines.append(f"- {note}")
        lines.extend(f"- {line}" for line in price_lines(ticket))
    return "\n".join(lines)


def format_tickets_info_csv(tickets_info: list[dict[str, Any]]) -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["车次", "出发站", "到达站", "出发时间", "到达时间", "历时", "票价", "特色标签", "起售提示", "候补提示"])
    for ticket in tickets_info:
        writer.writerow([
            *ticket_columns(ticket), ", ".join(price_lines(ticket)), "&".join(ticket["dw_flag"]) or "/",
            ticket.get("sale_note", ""), ticket.get("standby_note", ""),
        ])
    return output.getvalue().rstrip("\n")


def format_route_stations_info(route_stations_info: list[dict[str, Any]]) -> str:
    if not route_stations_info:
        return "未查询到相关车次信息。"
    first = route_stations_info[0]
    ac = "无空调" if first.get("service_type") == "0" else "有空调"
    result = f"{first.get('station_train_code')}次列车（{first.get('train_class_name')} {ac}）\n站序|车站|车次|到达时间|出发时间|历时(hh:mm)\n"
    for idx, station in enumerate(route_stations_info, start=1):
        result += f"{idx}|{station.get('station_name')}|{station.get('station_train_code')}|{station.get('arrive_time')}|{station.get('start_time')}|{station.get('arrive_day_str')} {station.get('lishi')}\n"
    return result


def train_filter_G(ticket_info: dict[str, Any]) -> bool:
    code = ticket_info.get("start_train_code", "")
    return code.startswith("G") or code.startswith("C")
def train_filter_D(ticket_info: dict[str, Any]) -> bool: return ticket_info.get("start_train_code", "").startswith("D")
def train_filter_Z(ticket_info: dict[str, Any]) -> bool: return ticket_info.get("start_train_code", "").startswith("Z")
def train_filter_T(ticket_info: dict[str, Any]) -> bool: return ticket_info.get("start_train_code", "").startswith("T")
def train_filter_K(ticket_info: dict[str, Any]) -> bool: return ticket_info.get("start_train_code", "").startswith("K")
def train_filter_O(ticket_info: dict[str, Any]) -> bool: return not (train_filter_G(ticket_info) or train_filter_D(ticket_info) or train_filter_Z(ticket_info) or train_filter_T(ticket_info) or train_filter_K(ticket_info))

def train_filter_F(ticket_info: dict[str, Any]) -> bool:
    if "dw_flag" in ticket_info:
        return "复兴号" in (ticket_info.get("dw_flag") or [])
    ticket_list = ticket_info.get("ticketList", [])
    return bool(ticket_list and "复兴号" in (ticket_list[0].get("dw_flag") or []))

def train_filter_S(ticket_info: dict[str, Any]) -> bool:
    if "dw_flag" in ticket_info:
        return "智能动车组" in (ticket_info.get("dw_flag") or [])
    ticket_list = ticket_info.get("ticketList", [])
    return bool(ticket_list and "智能动车组" in (ticket_list[0].get("dw_flag") or []))

TRAIN_FILTERS: dict[str, Callable[[dict[str, Any]], bool]] = {"G": train_filter_G, "D": train_filter_D, "Z": train_filter_Z, "T": train_filter_T, "K": train_filter_K, "O": train_filter_O, "F": train_filter_F, "S": train_filter_S}


def _compare_by_date_and_time(a_date: str, a_time: str, b_date: str, b_time: str) -> int:
    ad = datetime.strptime(a_date, "%Y-%m-%d")
    bd = datetime.strptime(b_date, "%Y-%m-%d")
    if ad != bd:
        return -1 if ad < bd else 1
    ah, am = [int(x) for x in a_time.split(":")]
    bh, bm = [int(x) for x in b_time.split(":")]
    if ah != bh:
        return ah - bh
    return am - bm

def compare_start_time(a: dict[str, Any], b: dict[str, Any]) -> int: return _compare_by_date_and_time(a["start_date"], a["start_time"], b["start_date"], b["start_time"])
def compare_arrive_time(a: dict[str, Any], b: dict[str, Any]) -> int: return _compare_by_date_and_time(a["arrive_date"], a["arrive_time"], b["arrive_date"], b["arrive_time"])

def compare_duration(a: dict[str, Any], b: dict[str, Any]) -> int:
    ah, am = [int(x) for x in a["lishi"].split(":")]
    bh, bm = [int(x) for x in b["lishi"].split(":")]
    if ah != bh:
        return ah - bh
    return am - bm

TIME_COMPARETOR: dict[str, Callable[[dict[str, Any], dict[str, Any]], int]] = {"startTime": compare_start_time, "arriveTime": compare_arrive_time, "duration": compare_duration}


def filter_tickets_info(tickets_info: list[dict[str, Any]], train_filter_flags: str, earliest_start_time: int = 0, latest_start_time: int = 24, sort_flag: Literal["", "startTime", "arriveTime", "duration"] = "", sort_reverse: bool = False, limited_num: int = 0) -> list[dict[str, Any]]:
    result = tickets_info if not train_filter_flags else []
    if train_filter_flags:
        for ticket_info in tickets_info:
            for flag in train_filter_flags:
                if flag in TRAIN_FILTERS and TRAIN_FILTERS[flag](ticket_info):
                    result.append(ticket_info)
                    break
    result = [item for item in result if earliest_start_time <= int(item.get("start_time", "00:00").split(":")[0]) < latest_start_time]
    if sort_flag in TIME_COMPARETOR:
        result.sort(key=cmp_to_key(TIME_COMPARETOR[sort_flag]))
        if sort_reverse:
            result.reverse()
    return result if limited_num == 0 else result[:limited_num]


def parse_interlines_info(interline_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for row in interline_data:
        legs = [
            parse_ticket(ticket, None, row.get("train_date" if i == 0 else "middle_date"))
            for i, ticket in enumerate(row.get("fullList") or [])
        ]
        if not legs:
            continue
        result.append({
            "lishi": extract_lishi(row["all_lishi"]),
            "start_time": legs[0]["start_time"],
            "start_date": legs[0]["start_date"],
            "middle_date": row.get("middle_date"),
            "arrive_date": row.get("arrive_date"),
            "arrive_time": row.get("arrive_time"),
            "from_station_code": row.get("from_station_code"),
            "from_station_name": row.get("from_station_name"),
            "middle_station_code": row.get("middle_station_code"),
            "middle_station_name": row.get("middle_station_name"),
            "end_station_code": row.get("end_station_code"),
            "end_station_name": row.get("end_station_name"),
            "start_train_code": legs[0]["start_train_code"],
            "first_train_no": row.get("first_train_no"),
            "second_train_no": row.get("second_train_no"),
            "train_count": row.get("train_count"),
            "ticketList": legs,
            "same_station": row.get("same_station") == "0",
            "same_train": row.get("same_train") == "Y",
            "wait_time": row.get("wait_time"),
        })
    return result


def format_interlines_info(interlines_info: list[dict[str, Any]]) -> str:
    if not interlines_info:
        return "没有查询到相关中转方案"
    result = "出发时间 -> 到达时间 | 出发车站 -> 中转车站 -> 到达车站 | 换乘标志 |换乘等待时间| 总历时\n\n"
    for interlineInfo in interlines_info:
        line = f"{interlineInfo['start_date']} {interlineInfo['start_time']} -> {interlineInfo['arrive_date']} {interlineInfo['arrive_time']} | {interlineInfo['from_station_name']} -> {interlineInfo['middle_station_name']} -> {interlineInfo['end_station_name']} | "
        transfer = "同车换乘" if interlineInfo.get("same_train") else ("同站换乘" if interlineInfo.get("same_station") else "换站换乘")
        line += f"{transfer} | {interlineInfo['wait_time']} | {interlineInfo['lishi']}\n\n"
        line += "\t" + format_tickets_info(interlineInfo.get("ticketList", [])).replace("\n", "\n\t") + "\n"
        result += line
    return result

def parse_stations_data(raw_data: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    data_array = raw_data.split("|")
    data_list = [data_array[i : i + 10] for i in range(0, len(data_array) // 10 * 10, 10)]
    for group in data_list:
        station = {k: (group[idx] if idx < len(group) else "") for idx, k in enumerate(STATION_DATA_KEYS)}
        code = station.get("station_code")
        if code:
            result[code] = station
    return result


def extract_lishi(all_lishi: str) -> str:
    match = re.fullmatch(r"(?:(\d+)小时)?(?:(\d+)分钟)?", all_lishi.strip())
    if not match or not match.group():
        raise ValueError(f"无法识别中转总历时：{all_lishi}")
    return f"{int(match[1] or 0):02d}:{int(match[2] or 0):02d}"


def extract_prices(yp_info: str, seat_discount_info: str, ticket_data: dict[str, Any]) -> list[dict[str, Any]]:
    PRICE_STR_LENGTH = 10
    DISCOUNT_STR_LENGTH = 5
    prices: list[dict[str, Any]] = []
    discounts: dict[str, int] = {}
    for i in range(len(seat_discount_info) // DISCOUNT_STR_LENGTH):
        discount_str = seat_discount_info[i * DISCOUNT_STR_LENGTH : (i + 1) * DISCOUNT_STR_LENGTH]
        if len(discount_str) == DISCOUNT_STR_LENGTH:
            discounts[discount_str[0]] = int(discount_str[1:])
    for i in range(len(yp_info) // PRICE_STR_LENGTH):
        price_str = yp_info[i * PRICE_STR_LENGTH : (i + 1) * PRICE_STR_LENGTH]
        if len(price_str) < PRICE_STR_LENGTH:
            continue
        if int(price_str[6:10]) >= 3000:
            seat_type_code = "W"
        elif price_str[0] not in SEAT_TYPES:
            seat_type_code = "H"
        else:
            seat_type_code = price_str[0]
        seat_type = SEAT_TYPES[seat_type_code]
        prices.append({"seat_name": seat_type["name"],"short": seat_type["short"],"seat_type_code": seat_type_code,"num": ticket_data.get(f"{seat_type['short']}_num", ""),"price": int(price_str[1:6]) / 10,"discount": discounts.get(seat_type_code)})
    return prices


def extract_dw_flags(dw_flag_str: str) -> list[str]:
    dw_flag_list = (dw_flag_str or "").split("#")
    result: list[str] = []
    if len(dw_flag_list) > 0 and dw_flag_list[0] == "5": result.append(DW_FLAGS[0])
    if len(dw_flag_list) > 1 and dw_flag_list[1] == "1": result.append(DW_FLAGS[1])
    if len(dw_flag_list) > 2:
        if dw_flag_list[2].startswith("Q"): result.append(DW_FLAGS[2])
        elif dw_flag_list[2].startswith("R"): result.append(DW_FLAGS[3])
    if len(dw_flag_list) > 5 and dw_flag_list[5] == "D": result.append(DW_FLAGS[4])
    if len(dw_flag_list) > 6 and dw_flag_list[6] != "z": result.append(DW_FLAGS[5])
    if len(dw_flag_list) > 7 and dw_flag_list[7] != "z": result.append(DW_FLAGS[6])
    return result


def validate_date(value: str, *, allow_past: bool = False) -> None:
    try:
        date = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("日期必须是有效的 YYYY-MM-DD。") from None
    if date.isoformat() != value:
        raise ValueError("日期格式必须为 YYYY-MM-DD。")
    if not allow_past and date < datetime.now(SHANGHAI).date():
        raise ValueError("出发日期不能早于今天（北京时间）。")


def make_12306_request(url: str, scheme: dict[str, str] | None = None, *, return_text: bool = False) -> Any:
    headers = {"Referer": TICKETS_INIT_URL} if url.startswith(API_BASE + "/") else {}
    try:
        response = SESSION.get(url, params=scheme, headers=headers, timeout=15)
        response.raise_for_status()
    except requests.RequestException as error:
        raise RuntimeError(f"请求 12306 失败（{type(error).__name__}）：{url}") from error
    if return_text:
        return response.text
    try:
        result = response.json()
    except ValueError as error:
        raise RuntimeError("12306 未返回 JSON，可能跳转到了登录页或服务暂不可用。") from error
    if not isinstance(result, dict):
        raise RuntimeError("12306 返回的数据格式异常。")
    return result


def read_cache(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def write_cache(path: Path, content: str, *, required: bool = False) -> None:
    pending = None
    try:
        with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as temp:
            pending = Path(temp.name)
            temp.write(content)
        pending.replace(path)
    except OSError as error:
        if pending:
            pending.unlink(missing_ok=True)
        if required:
            raise
        print(f"警告：无法写入 {path.name}，本次使用内存数据。{error}", file=sys.stderr)


def query_paths(*, refresh: bool = False) -> tuple[str, str]:
    # 取 Cookie 的同一次请求也提供直达和中转路径，页面缺字段时才使用缓存。
    html = make_12306_request(TICKETS_INIT_URL, return_text=True)
    paths = []
    for key, filename, prefix in (
        ("CLeftTicketUrl", "ticket_path", "leftTicket/query"),
        ("lc_search_url", "lcquery_path", "/lcquery/query"),
    ):
        cache = CACHE_DIR / filename
        cached = read_cache(cache)
        match = re.search(rf"""\b{key}\s*=\s*['"]({prefix}[A-Za-z0-9]*)['"]""", html)
        if match:
            path = match.group(1)
            if refresh or path != cached:
                write_cache(cache, path, required=refresh)
        elif refresh:
            raise RuntimeError(f"余票页缺少 {key}，未刷新对应缓存。")
        elif re.fullmatch(prefix + r"[A-Za-z0-9]*", cached):
            path = cached
        else:
            path = prefix + "G"
        paths.append(path)
    return paths[0], paths[1]


def get_stations() -> dict[str, dict[str, str]]:
    html = make_12306_request(WEB_URL, return_text=True)
    candidates = re.findall(r"""src\s*=\s*['"](\./script/core/common/station_name[\w.-]*\.js(?:\?[^'"]*)?)['"]""", html)
    for candidate in candidates:
        try:
            station_js = make_12306_request(urljoin(WEB_URL, candidate), return_text=True)
        except RuntimeError:
            continue
        match = re.search(r"""station_names\s*=\s*['"]([^'"]+)['"]""", station_js)
        if match:
            stations = parse_stations_data(match.group(1))
            if stations:
                for station in MISSING_STATIONS:
                    stations.setdefault(station["station_code"], station)
                return stations
    raise RuntimeError("未能从 12306 获取有效的站点数据。")


def load_stations(*, refresh: bool = False) -> dict[str, dict[str, str]]:
    cached = None
    if not refresh:
        try:
            data = json.loads(read_cache(STATION_CACHE))
            if isinstance(data, dict) and data and all(
                isinstance(s, dict) and s.get("station_code") == code
                and isinstance(s.get("city"), str) and isinstance(s.get("station_name"), str)
                for code, s in data.items()
            ):
                cached = data
                if STATION_CACHE.stat().st_mtime > time.time() - 86400:
                    return cached
        except (ValueError, OSError):
            pass
    try:
        stations = get_stations()
    except RuntimeError:
        if not cached:
            raise
        print("警告：站点更新失败，使用上次有效缓存。", file=sys.stderr)
        return cached
    write_cache(STATION_CACHE, json.dumps(stations, ensure_ascii=False), required=refresh)
    return stations


def init(*, refresh: bool = False) -> None:
    global STATIONS, CITY_STATIONS, CITY_CODES, NAME_STATIONS
    STATIONS = load_stations(refresh=refresh)
    city_stations: dict[str, list[dict[str, str]]] = {}
    for station in STATIONS.values():
        city = station.get("city", "")
        city_stations.setdefault(city, []).append({"station_code": station["station_code"], "station_name": station["station_name"]})
    city_codes: dict[str, dict[str, str]] = {}
    for city, stations in city_stations.items():
        for station in stations:
            if station["station_name"] == city:
                city_codes[city] = station
                break
    name_stations: dict[str, dict[str, str]] = {}
    for station in STATIONS.values():
        name_stations[station["station_name"]] = {"station_code": station["station_code"],"station_name": station["station_name"]}
    CITY_STATIONS, CITY_CODES, NAME_STATIONS = city_stations, city_codes, name_stations


def tool_get_current_date() -> str:
    return datetime.now(SHANGHAI).date().isoformat()


def tool_refresh_cache() -> str:
    init(refresh=True)
    query_paths(refresh=True)
    return "缓存刷新完成：站点数据、直达与中转查询路径。"


def tool_get_stations_code_in_city(city: str) -> str:
    if city not in CITY_STATIONS:
        raise ValueError(f"未检索到城市 {city}。")
    return json.dumps(CITY_STATIONS[city], ensure_ascii=False)


def tool_get_station_code_of_citys(citys: str) -> str:
    result: dict[str, Any] = {}
    for city in citys.split("|"):
        result[city] = CITY_CODES[city] if city in CITY_CODES else {"error": "未检索到城市。"}
    return json.dumps(result, ensure_ascii=False)


def tool_get_station_code_by_names(station_names: str) -> str:
    result: dict[str, Any] = {}
    for station_name in station_names.split("|"):
        station_name = station_name[:-1] if station_name.endswith("站") else station_name
        result[station_name] = NAME_STATIONS.get(station_name, {"error": "未检索到车站。"})
    return json.dumps(result, ensure_ascii=False)


def tool_get_station_by_telecode(station_telecode: str) -> str:
    if station_telecode not in STATIONS:
        raise ValueError(f"未检索到车站 {station_telecode}。")
    return json.dumps(STATIONS[station_telecode], ensure_ascii=False)


def validate_ticket_args(date: str, flags: str, earliest: int, latest: int, sort: str, limit: int, minimum: int) -> None:
    validate_date(date)
    if not re.fullmatch(r"[GDZTKOFS]{0,8}", flags):
        raise ValueError("train_filter_flags 只接受 GDZTKOFS 中的字符，最多 8 个。")
    if not 0 <= earliest < latest <= 24:
        raise ValueError("发车时间须满足 0 ≤ earliest_start_time < latest_start_time ≤ 24。")
    if sort and sort not in TIME_COMPARETOR:
        raise ValueError("sort_flag 只接受 startTime、arriveTime 或 duration。")
    if limit < minimum:
        raise ValueError(f"limited_num 不能小于 {minimum}。")


def tool_get_tickets(
    date: str,
    from_station: str,
    to_station: str,
    train_filter_flags: str = "",
    earliest_start_time: int = 0,
    latest_start_time: int = 24,
    sort_flag: Literal["", "startTime", "arriveTime", "duration"] = "",
    sort_reverse: bool = False,
    limited_num: int = 0,
    format: Literal["text", "csv", "json"] = "text",
) -> str:
    validate_ticket_args(date, train_filter_flags, earliest_start_time, latest_start_time, sort_flag, limited_num, 0)
    init()
    from_station_code = parse_station_code(from_station)
    to_station_code = parse_station_code(to_station)
    if not from_station_code or not to_station_code:
        raise ValueError(f"未找到车站，请核对出发站 {from_station} 和到达站 {to_station}。")

    path, _ = query_paths()
    params = {
        "leftTicketDTO.train_date": date,
        "leftTicketDTO.from_station": from_station_code,
        "leftTicketDTO.to_station": to_station_code,
        "purpose_codes": "ADULT",
    }
    response = make_12306_request(f"{API_BASE}/otn/{path}", params)
    redirect = response.get("c_url")
    if isinstance(redirect, str) and redirect != path and re.fullmatch(r"leftTicket/query[A-Za-z0-9]*", redirect):
        response = make_12306_request(f"{API_BASE}/otn/{redirect}", params)
    data = response.get("data")
    if response.get("status") is False or not isinstance(data, dict) or not isinstance(data.get("result"), list):
        raise RuntimeError(response.get("messages") or "12306 未返回有效的直达余票数据。")
    tickets_data = parse_tickets_data(data["result"])
    tickets_info = parse_tickets_info(tickets_data, data.get("map") or {}, date)

    filtered = filter_tickets_info(
        tickets_info,
        train_filter_flags,
        earliest_start_time,
        latest_start_time,
        sort_flag,
        sort_reverse,
        limited_num,
    )

    out_format = format.lower()
    if out_format == "csv":
        return format_tickets_info_csv(filtered)
    if out_format == "json":
        return json.dumps(filtered, ensure_ascii=False)
    return format_tickets_info(filtered)


def tool_get_interline_tickets(
    date: str,
    from_station: str,
    to_station: str,
    middle_station: str = "",
    show_wz: bool = False,
    train_filter_flags: str = "",
    earliest_start_time: int = 0,
    latest_start_time: int = 24,
    sort_flag: Literal["", "startTime", "arriveTime", "duration"] = "",
    sort_reverse: bool = False,
    limited_num: int = 10,
    format: Literal["text", "json"] = "text",
) -> str:
    validate_ticket_args(date, train_filter_flags, earliest_start_time, latest_start_time, sort_flag, limited_num, 1)
    init()
    from_station_code = parse_station_code(from_station)
    to_station_code = parse_station_code(to_station)
    middle_station_code = parse_station_code(middle_station)
    if not from_station_code or not to_station_code or (middle_station and not middle_station_code):
        raise ValueError("未找到车站，请核对出发站、到达站和中转站。")

    _, path = query_paths()
    query_url = f"{API_BASE}{path}"
    interline_data: list[dict[str, Any]] = []
    query_params = {
        "train_date": date,
        "from_station_telecode": from_station_code,
        "to_station_telecode": to_station_code,
        "middle_station": middle_station_code or "",
        "result_index": "0",
        "can_query": "Y",
        "isShowWZ": "Y" if show_wz else "N",
        "purpose_codes": "00",
        "channel": "E",
    }

    seen_indices = set()
    while len(interline_data) < limited_num:
        seen_indices.add(query_params["result_index"])
        response = make_12306_request(query_url, query_params)
        data = response.get("data")
        if isinstance(data, str):
            if response.get("errorMsg") or response.get("status") is False:
                raise RuntimeError(response.get("errorMsg") or "中转查询失败。")
            break
        if response.get("status") is False or not isinstance(data, dict) or not isinstance(data.get("middleList"), list):
            raise RuntimeError(response.get("errorMsg") or "12306 未返回有效的中转数据。")
        page = data["middleList"]
        interline_data.extend(page)
        next_index = str(data.get("result_index") or "")
        if not page or data.get("can_query") == "N" or not next_index or next_index in seen_indices:
            break
        query_params["result_index"] = next_index

    interline_info = parse_interlines_info(interline_data)
    filtered = filter_tickets_info(
        interline_info,
        train_filter_flags,
        earliest_start_time,
        latest_start_time,
        sort_flag,
        sort_reverse,
        limited_num,
    )

    return json.dumps(filtered, ensure_ascii=False) if format.lower() == "json" else format_interlines_info(filtered)


def tool_get_train_route_stations(train_code: str, depart_date: str, format: Literal["text", "json"] = "text") -> str:
    validate_date(depart_date, allow_past=True)
    train_code = train_code.strip().upper()
    if not train_code:
        raise ValueError("车次号不能为空。")
    search_response = make_12306_request(
        f"{SEARCH_API_BASE}/search/v1/train/search",
        {"keyword": train_code, "date": depart_date.replace("-", "")},
    )
    if search_response.get("status") is False:
        raise RuntimeError(search_response.get("messages") or "车次搜索失败。")
    matches = search_response.get("data") or []
    train = next((item for item in matches if item.get("station_train_code") == train_code), None)
    if not train:
        return "[]" if format == "json" else "未查询到对应车次。"

    make_12306_request(TICKETS_INIT_URL, return_text=True)
    response = make_12306_request(
        f"{API_BASE}/otn/queryTrainInfo/query",
        {
            "leftTicketDTO.train_no": train["train_no"],
            "leftTicketDTO.train_date": depart_date,
            "rand_code": "",
        },
    )
    if response.get("status") is False:
        raise RuntimeError(response.get("messages") or "经停查询失败。")
    data = response.get("data") or {}
    route_info = parse_route_stations_info(data.get("data") or [])
    return json.dumps(route_info, ensure_ascii=False) if format.lower() == "json" else format_route_stations_info(route_info)


TOOL_NAMES = [
    "refresh-cache",
    "get-current-date",
    "get-stations-code-in-city",
    "get-station-code-of-citys",
    "get-station-code-by-names",
    "get-station-by-telecode",
    "get-tickets",
    "get-interline-tickets",
    "get-train-route-stations",
]


def list_tools() -> dict[str, Any]:
    return {"tools": TOOL_NAMES, "version": VERSION}


def run_tool(tool_name: Literal["list-tools", "refresh-cache", "get-current-date", "get-stations-code-in-city", "get-station-code-of-citys", "get-station-code-by-names", "get-station-by-telecode", "get-tickets", "get-interline-tickets", "get-train-route-stations"], **kwargs: Any) -> str:
    if tool_name == "list-tools":
        return json.dumps(list_tools(), ensure_ascii=False)
    if tool_name == "refresh-cache":
        return tool_refresh_cache()
    if tool_name == "get-current-date":
        return tool_get_current_date()
    if tool_name == "get-tickets":
        return tool_get_tickets(**kwargs)
    if tool_name == "get-interline-tickets":
        return tool_get_interline_tickets(**kwargs)
    if tool_name == "get-train-route-stations":
        return tool_get_train_route_stations(**kwargs)

    init()
    if tool_name == "get-stations-code-in-city":
        return tool_get_stations_code_in_city(kwargs["city"])
    if tool_name == "get-station-code-of-citys":
        return tool_get_station_code_of_citys(kwargs["citys"])
    if tool_name == "get-station-code-by-names":
        return tool_get_station_code_by_names(kwargs["station_names"])
    if tool_name == "get-station-by-telecode":
        return tool_get_station_by_telecode(kwargs["station_telecode"])
    raise KeyError(f"Unknown tool: {tool_name}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="12306 standalone skill tool runner")
    subparsers = parser.add_subparsers(dest="tool", required=True)

    subparsers.add_parser("list-tools", help="List available tools")
    subparsers.add_parser(
        "refresh-cache",
        help="Refresh station data and both ticket query paths.",
    )
    subparsers.add_parser("get-current-date", help="Get current date in Asia/Shanghai")

    p_city = subparsers.add_parser("get-stations-code-in-city", help="Get all station codes in a city")
    p_city.add_argument("--city", required=True)

    p_citys = subparsers.add_parser("get-station-code-of-citys", help="Get representative station code of city/cities")
    p_citys.add_argument("--citys", required=True)

    p_names = subparsers.add_parser("get-station-code-by-names", help="Get station codes by station names")
    p_names.add_argument("--station_names", required=True)

    p_tele = subparsers.add_parser("get-station-by-telecode", help="Get station detail by telecode")
    p_tele.add_argument("--station_telecode", required=True)

    p_tickets = subparsers.add_parser("get-tickets", help="Query 12306 tickets")
    p_tickets.add_argument("--date", required=True)
    p_tickets.add_argument("--from_station", required=True)
    p_tickets.add_argument("--to_station", required=True)
    p_tickets.add_argument("--train_filter_flags", default="")
    p_tickets.add_argument("--earliest_start_time", type=int, default=0)
    p_tickets.add_argument("--latest_start_time", type=int, default=24)
    p_tickets.add_argument("--sort_flag", default="")
    p_tickets.add_argument("--sort_reverse", action="store_true")
    p_tickets.add_argument("--limited_num", type=int, default=0)
    p_tickets.add_argument("--format", choices=["text", "csv", "json"], default="text")

    p_inter = subparsers.add_parser("get-interline-tickets", help="Query interline tickets")
    p_inter.add_argument("--date", required=True)
    p_inter.add_argument("--from_station", required=True)
    p_inter.add_argument("--to_station", required=True)
    p_inter.add_argument("--middle_station", default="")
    p_inter.add_argument("--show_wz", action="store_true")
    p_inter.add_argument("--train_filter_flags", default="")
    p_inter.add_argument("--earliest_start_time", type=int, default=0)
    p_inter.add_argument("--latest_start_time", type=int, default=24)
    p_inter.add_argument("--sort_flag", default="")
    p_inter.add_argument("--sort_reverse", action="store_true")
    p_inter.add_argument("--limited_num", type=int, default=10)
    p_inter.add_argument("--format", choices=["text", "json"], default="text")

    p_route = subparsers.add_parser("get-train-route-stations", help="Query train route stations")
    p_route.add_argument("--train_code", required=True)
    p_route.add_argument("--depart_date", required=True)
    p_route.add_argument("--format", choices=["text", "json"], default="text")
    return parser


def _main() -> int:
    parser = _build_parser()
    ns = parser.parse_args()
    try:
        kwargs = vars(ns)
        tool_name = kwargs.pop("tool")
        print(run_tool(tool_name, **kwargs))
        return 0
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(_main())
