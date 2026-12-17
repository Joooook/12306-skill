"""离线回归检查，不访问 12306 或用户缓存。"""

import csv
import importlib.util
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / "scripts" / "12306_apis.py"
spec = importlib.util.spec_from_file_location("api", script)
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class SkillTests(unittest.TestCase):
    def test_offline_commands_and_validation(self):
        with patch.object(api, "init", side_effect=AssertionError), patch.object(api.SESSION, "get", side_effect=AssertionError):
            self.assertIn("get-tickets", json.loads(api.run_tool("list-tools"))["tools"])
            today = api.run_tool("get-current-date")
            with self.assertRaises(ValueError):
                api.run_tool("get-interline-tickets", date=today, from_station="北京", to_station="上海", limited_num=0)

    def test_paths_and_cache_recovery(self):
        with TemporaryDirectory() as tmp, patch.object(api, "CACHE_DIR", Path(tmp)):
            html = """var CLeftTicketUrl='leftTicket/queryX'; lc_search_url = "/lcquery/queryY";"""
            with patch.object(api, "make_12306_request", side_effect=[html, "<html/>"]):
                self.assertEqual(api.query_paths(), ("leftTicket/queryX", "/lcquery/queryY"))
                self.assertEqual(api.query_paths(), ("leftTicket/queryX", "/lcquery/queryY"))
            path = Path(tmp) / "stations.json"
            path.write_text("{", encoding="utf-8")
            stations = {"BJP": {"station_code": "BJP", "city": "北京", "station_name": "北京"}}
            with patch.object(api, "STATION_CACHE", path), patch.object(api, "get_stations", side_effect=[stations, RuntimeError()]):
                self.assertEqual(api.load_stations(), stations)
                os.utime(path, (1, 1))
                with patch("sys.stderr"):
                    self.assertEqual(api.load_stations(), stations)

    def test_sale_status_and_csv(self):
        ticket = {
            "start_time": "24:00", "lishi": "07:09", "canWebBuy": "IS_TIME_NOT_BUY",
            "sale_time": "202612281400", "yp_info_new": "O008700000M010000000",
            "ze_num": "*", "zy_num": "*",
        }
        info = api.parse_ticket(ticket, {}, "2026-12-31")
        self.assertEqual((info["start_date"], info["start_time"]), ("2027-01-01", "00:00"))
        self.assertIn("2026-12-28 14:00", api.format_tickets_info([info]))
        header, row = csv.reader(api.format_tickets_info_csv([info]).splitlines())
        self.assertEqual(len(header), len(row))
        self.assertIn("二等座", row[6])
        self.assertIn("一等座", row[6])
        self.assertIn("暂停发售", api.sale_note(dict(ticket, button_text_info="列车运行图调整,暂停发售")))
        self.assertIn("二等座", api.standby_note({"houbu_seat_limit": "O"}))
        self.assertNotIn("可提交", api.standby_note({"houbu_train_flag": "1"}))

    def test_interline_stops_on_repeated_index(self):
        self.assertEqual(api.extract_lishi("7小时9分钟"), "07:09")
        self.assertEqual(api.extract_lishi("9分钟"), "00:09")
        page = {"data": {"middleList": [{}], "can_query": "Y", "result_index": "0"}}
        with (
            patch.object(api, "init"),
            patch.object(api, "STATIONS", {"BJP": {}, "SHH": {}}),
            patch.object(api, "query_paths", return_value=("", "/lcquery/queryG")),
            patch.object(api, "make_12306_request", side_effect=[page]) as request,
        ):
            api.tool_get_interline_tickets(api.tool_get_current_date(), "BJP", "SHH")
            request.assert_called_once()
