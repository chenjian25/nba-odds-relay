#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
探测平博 guest API 是否公开"开盘价/线路历史"。
官方 matchups/markets 结构只有 cutoffAt/version，没有 open 字段（2026-12-02 审计结论）。
本脚本把可能承载历史的端点全部试一遂，把状态码与响应头部落盘，结论可复核。
输出：out/probe_result.json
"""
import json
import os
import sys
import urllib.error
import urllib.request

KEY = os.environ.get("PIN_KEY", "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi2R")
BASE = "https://guest.api.arcadia.pinnacle.com/0.1"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def raw(url):
    req = urllib.request.Request(url, headers={
        "X-API-Key": KEY, "User-Agent": UA, "Accept": "application/json",
        "Origin": "https://www.pinnacle.com", "Referer": "https://www.pinnacle.com/",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:800]
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, e)


def main():
    res = {"probed": [], "notes": []}
    st, body = raw(BASE + "/leagues/487/matchups?brandId=0")
    res["matchups_http"] = st
    if st != 200:
        print("MATCHUPS_FAIL", st, body[:300])
        raise SystemExit(2)
    ups = json.loads(body)
    matches = ups if isinstance(ups, list) else ups.get("matchups", [])
    res["n_matchups"] = len(matches)
    if not matches:
        raise SystemExit(3)
    m0 = matches[0]
    mid = m0.get("id")
    res["matchup_keys"] = sorted(m0.keys())
    st, body = raw(BASE + "/matchups/%s/markets/related/straight" % mid)
    res["straight_http"] = st
    mks = json.loads(body) if st == 200 else []
    if isinstance(mks, dict):
        mks = mks.get("markets", [])
    res["n_markets"] = len(mks)
    mkid = mks[0].get("id") if mks else None
    res["market_keys"] = sorted(mks[0].keys()) if mks else []
    res["market_sample"] = {k: mks[0].get(k) for k in ("id", "type", "key", "period",
                                                      "version", "cutoffAt", "status")} if mks else {}
    targets = [
        ("control_straight", "/matchups/%s/markets/related/straight" % mid),
        ("matchup_line_history", "/matchups/%s/line-history" % mid),
        ("matchup_history", "/matchups/%s/history" % mid),
        ("matchup_markets_history", "/matchups/%s/markets/straight/history" % mid),
        ("market_line_history", "/markets/%s/line-history" % mkid),
        ("market_history", "/markets/%s/history" % mkid),
        ("market_line", "/markets/%s/line" % mkid),
        ("market_related", "/markets/%s/related/straight" % mkid),
        ("league_markets", "/leagues/487/markets/straight?period=0"),
        ("matchups_v02", "/../0.2/matchups/%s/markets/related/straight" % mid),
    ]
    for name, path in targets:
        url = BASE + path if path.startswith("/") else "https://guest.api.arcadia.pinnacle.com" + path
        st, body = raw(url)
        item = {"name": name, "url": url, "http": st, "bytes": len(body),
                "head": body[:300]}
        res["probed"].append(item)
        print("PROBE %-24s http=%-4s bytes=%s" % (name, st, len(body)))
    hits = [x for x in res["probed"] if x["http"] == 200 and x["name"] != "control_straight"]
    res["verdict"] = ("HISTORY_ENDPOINT_FOUND %s" % [x["name"] for x in hits]) if hits \
        else "NO_PUBLIC_HISTORY_ENDPOINT"
    os.makedirs("out", exist_ok=True)
    with open("out/probe_result.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("VERDICT", res["verdict"])


if __name__ == "__main__":
    main()
