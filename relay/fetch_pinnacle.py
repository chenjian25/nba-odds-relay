#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海外 runner 代抓平博 guest API 公开盘口（NBA leagueId=487）。
输出 out/pinnacle_raw_latest.json，结构与《免费数据自动获取原理说明》2.3 一致。
追加 out/pin_history.jsonl（append-only）：每轮一行，记该轮全部场次的
让球/大小/独赢原始值 + 市场 version，用于"建盘即录"——某场第一次出现的帧
就是平博真实开盘价（官方 API 不提供 open 字段，只能自建首现档案）。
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


def frame(mid, home, away, start, markets):
    """把一轮的让球/大小/独赢压成可长期存档的一行（原始值不改写）。"""
    g = {"mid": str(mid), "home": home, "away": away, "start": start}
    for m in markets:
        t = m.get("type")
        prices = m.get("prices") or []
        d = {p.get("designation"): [p.get("points"), p.get("price")] for p in prices}
        if t == "spread":
            g["spread"] = {"home": d.get("home"), "away": d.get("away")}
        elif t == "total":
            g["total"] = {"over": d.get("over"), "under": d.get("under")}
        elif t == "moneyline":
            g["ml"] = {"home": d.get("home"), "away": d.get("away")}
        g.setdefault("version", {})[t] = m.get("version")
    return g


def append_history(rec):
    os.makedirs("out", exist_ok=True)
    path = "out/pin_history.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    print("HISTORY_APPEND %s games=%d" % (rec["t_utc"], len(rec["games"])))


def main():
    ups = get(BASE + "/leagues/487/matchups?brandId=0")
    matches = ups if isinstance(ups, list) else ups.get("matchups", [])
    now_cst = datetime.now(ZoneInfo("Asia/Shanghai"))
    now_utc = datetime.now(ZoneInfo("UTC"))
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
    frames = []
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
        frames.append(frame(mid, home, away, start, keep))
        n += 1
    if n == 0:
        raise SystemExit("GATE_FAIL n_games=0")
    os.makedirs("out", exist_ok=True)
    with open("out/pinnacle_raw_latest.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    with open("out/relay_status.json", "w", encoding="utf-8") as f:
        json.dump({"ok": True, "n_games": n, "cst": out["_抓取时间CST"]}, f,
                  ensure_ascii=False)
    append_history({
        "t_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "t_cst": out["_抓取时间CST"],
        "n_games": n,
        "games": frames,
    })
    print("RELAY_OK n_games=%d cst=%s" % (n, out["_抓取时间CST"]))


if __name__ == "__main__":
    main()
