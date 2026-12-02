#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海外 runner 代抓平博 guest API 公开盘口（NBA leagueId=487）。
输出 out/pinnacle_raw_latest.json，结构与《免费数据自动获取原理说明》2.3 一致：
{"_抓取日期":"YYYY-MM-DD","_抓取时间CST":"...","_source_urls":{...},"<matchupId>":{"meta":{...},"markets":[...]}}
仅公开赔率，无个人信息。
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

KEY = os.environ.get("PIN_KEY", "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi2R")
BASE = "https://guest.api.arcadia.pinnacle.com/0.1"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEEP = ("cutoffAt", "isAlternate", "key", "limits", "matchupId", "period",
        "prices", "status", "type", "version")


def get(url, tries=3):
    last = None
    for i in range(tries):
        req = urllib.request.Request(url, headers={
            "X-API-Key": KEY, "User-Agent": UA,
            "Accept": "application/json",
            "Origin": "https://www.pinnacle.com",
            "Referer": "https://www.pinnacle.com/",
        })
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            last = "%s: %s" % (type(e).__name__, e)
            print("WARN", url, last, file=sys.stderr)
            time.sleep(2 + 2 * i)
    raise SystemExit("FETCH_FAIL %s %s" % (url, last))


def main():
    ups = get(BASE + "/leagues/487/matchups?brandId=0")
    matches = ups if isinstance(ups, list) else ups.get("matchups", [])
    now_cst = datetime.now(ZoneInfo("Asia/Shanghai"))
    out = {
        "_抓取日期": now_cst.strftime("%Y-%m-%d"),
        "_抓取时间CST": now_cst.strftime("%Y-%m-%d %H:%M:%S"),
        "_说明": "海外 runner 代抓；原始值未改写；仅保留 period=0 非 alternate 的 moneyline/spread/total",
        "_source_urls": {
            "matchups": BASE + "/leagues/487/matchups?brandId=0",
            "markets": BASE + "/matchups/{id}/markets/related/straight",
            "sport": "Basketball sportId=4, NBA leagueId=487",
        },
    }
    n = 0
    for m in matches:
        mid = m.get("id")
        parts = m.get("participants") or []
        home = next((p.get("name") for p in parts if p.get("alignment") == "home"), None)
        away = next((p.get("name") for p in parts if p.get("alignment") == "away"), None)
        start = m.get("startTime")
        if not (mid and home and away and start):
            print("SKIP_INCOMPLETE", mid, file=sys.stderr)
            continue
        mk_list = get(BASE + "/matchups/%s/markets/related/straight" % mid)
        if isinstance(mk_list, dict):
            mk_list = mk_list.get("markets", [])
        keep = [x for x in mk_list
                if x.get("period") == 0 and x.get("isAlternate") is False
                and x.get("type") in ("moneyline", "spread", "total")]
        if not keep:
            print("SKIP_NO_MARKET", mid, file=sys.stderr)
            continue
        out[str(mid)] = {
            "meta": {"league": "NBA", "home": home, "away": away, "startTime": start},
            "markets": [{k: x.get(k) for k in KEEP} for x in keep],
        }
        n += 1
    if n == 0:
        raise SystemExit("GATE_FAIL n_games=0")
    os.makedirs("out", exist_ok=True)
    with open("out/pinnacle_raw_latest.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    with open("out/relay_status.json", "w", encoding="utf-8") as f:
        json.dump({"ok": True, "n_games": n, "cst": out["_抓取时间CST"]}, f,
                  ensure_ascii=False)
    print("RELAY_OK n_games=%d cst=%s" % (n, out["_抓取时间CST"]))


if __name__ == "__main__":
    main()
