"""每天收盤後從 FinMind 抓台股資料，寫成 docs/data.json 給網站讀。

在 GitHub Actions 上執行，FinMind token 放在 repository secret「FINMIND_TOKEN」。
沒有 token 也能跑，只是使用次數上限較低。
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import requests

API = "https://api.finmindtrade.com/api/v4/data"
TOKEN = os.environ.get("FINMIND_TOKEN", "").strip()
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data.json"
TPE = dt.timezone(dt.timedelta(hours=8))


class QuotaError(RuntimeError):
    pass


def get(dataset, data_id=None, start=None):
    params = {"dataset": dataset}
    if data_id:
        params["data_id"] = data_id
    if start:
        params["start_date"] = start
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    for attempt in range(3):
        try:
            r = requests.get(API, params=params, headers=headers, timeout=60)
        except requests.RequestException as e:
            if attempt == 2:
                raise
            time.sleep(5)
            continue
        if r.status_code == 200:
            j = r.json()
            if j.get("status", 200) != 200:
                raise RuntimeError(j.get("msg", "unknown error"))
            return j.get("data", [])
        # 4xx 不重試：FinMind 會封鎖短時間內大量錯誤請求的 IP
        if r.status_code in (402, 403, 429):
            raise QuotaError(f"HTTP {r.status_code}: {r.text[:200]}")
        if 400 <= r.status_code < 500:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        time.sleep(5)
    raise RuntimeError(f"HTTP {r.status_code}")


def days_ago(n):
    return (dt.datetime.now(TPE).date() - dt.timedelta(days=n)).isoformat()


def num(v):
    try:
        f = float(v)
        return f
    except (TypeError, ValueError):
        return None


def price_bars(rows):
    bars = []
    for r in rows:
        o, h, l, c = (num(r.get(k)) for k in ("open", "max", "min", "close"))
        if not c or not o:  # 沒成交的日子 FinMind 會給 0
            continue
        vol = round((num(r.get("Trading_Volume")) or 0) / 1000)  # 股 → 張
        bars.append([r["date"], o, h, l, c, vol])
    bars.sort(key=lambda b: b[0])
    return bars


def foreign_info(rows):
    net = {}
    for r in rows:
        if r.get("name") != "Foreign_Investor":
            continue
        d = r["date"]
        net[d] = net.get(d, 0) + (num(r.get("buy")) or 0) - (num(r.get("sell")) or 0)
    dates = sorted(net)
    streak = 0
    for d in reversed(dates):
        if net[d] > 0:
            streak += 1
        else:
            break
    last5 = [[d, round(net[d] / 1000)] for d in dates[-5:]]  # 張
    return streak, last5


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    watch = [str(s) for s in cfg["watchlist"]]
    pool = [str(s) for s in cfg.get("pool", [])]
    universe = list(dict.fromkeys(watch + pool))
    long_start = days_ago(int(cfg.get("history_years_watchlist", 3)) * 366)
    short_start = days_ago(int(cfg.get("history_days_pool", 150)))

    errors = []
    names = {}
    try:
        for r in get("TaiwanStockInfo"):
            sid = r.get("stock_id")
            if sid in universe and sid not in names:
                names[sid] = {"name": r.get("stock_name", sid), "market": "上櫃" if r.get("type") == "tpex" else "上市"}
    except QuotaError:
        raise
    except Exception as e:
        errors.append(f"股票名稱：{e}")

    indices = []
    for sid, label in (("TAIEX", "加權指數"), ("TPEx", "櫃買指數")):
        try:
            bars = price_bars(get("TaiwanStockPrice", sid, days_ago(20)))
            if len(bars) >= 2:
                c, p = bars[-1][4], bars[-2][4]
                indices.append({"name": label, "close": c, "change": round(c - p, 2), "pct": round((c / p - 1) * 100, 2), "date": bars[-1][0]})
        except QuotaError:
            raise
        except Exception as e:
            errors.append(f"{label}：{e}")

    stocks = {}
    for i, sid in enumerate(universe):
        try:
            start = long_start if sid in watch else short_start
            bars = price_bars(get("TaiwanStockPrice", sid, start))
            if not bars:
                errors.append(f"{sid}：沒有股價資料")
                continue
            info = names.get(sid, {"name": sid, "market": "上市"})
            item = {"name": info["name"], "market": info["market"], "bars": bars,
                    "pe": None, "pb": None, "yield": None, "foreignDays": None, "foreign5": []}
            time.sleep(0.4)
            per = get("TaiwanStockPER", sid, days_ago(14))
            if per:
                last = per[-1]
                item["pe"] = num(last.get("PER")) or None
                item["pb"] = num(last.get("PBR")) or None
                item["yield"] = num(last.get("dividend_yield"))
            time.sleep(0.4)
            item["foreignDays"], item["foreign5"] = foreign_info(
                get("TaiwanStockInstitutionalInvestorsBuySell", sid, days_ago(30)))
            stocks[sid] = item
            print(f"[{i + 1}/{len(universe)}] {sid} {item['name']} 收 {bars[-1][4]}")
        except QuotaError as e:
            errors.append(f"FinMind 使用次數已達上限，停在 {sid}：{e}")
            break
        except Exception as e:
            errors.append(f"{sid}：{e}")
        time.sleep(0.4)

    if not stocks:
        print("一檔資料都沒抓到，保留舊的 data.json。", *errors, sep="\n", file=sys.stderr)
        sys.exit(1)

    last_date = max(s["bars"][-1][0] for s in stocks.values())
    data = {
        "updated": dt.datetime.now(TPE).strftime("%Y-%m-%d %H:%M"),
        "date": last_date,
        "indices": indices,
        "watchlist": [s for s in watch if s in stocks],
        "pool": [s for s in universe if s in stocks],
        "stocks": stocks,
        "errors": errors,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"完成：{len(stocks)} 檔，資料日期 {last_date}，錯誤 {len(errors)} 筆")
    for e in errors:
        print("  -", e)


if __name__ == "__main__":
    main()
