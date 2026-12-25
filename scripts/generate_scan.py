#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""주식 4스타 올인원 — 매일 자동 스캔 스크립트 (GitHub Actions 무료 실행용)

미국 대표 84종목 + 코스피 시가총액 상위 80종목 + 코스닥 상위 80종목 = 244종목의
일봉을 Naver Finance / Yahoo Finance 에서 받아 patterns.analyze_stock() 으로
'박스권 돌파(거래량 4배+) · 컵 앤 핸들' 패턴을 판정하고,
프런트엔드가 한 번에 읽는 작은 JSON(data/latest-scan.json)을 만든다.

사용:
    python scripts/generate_scan.py --out data/latest-scan.json
"""
import argparse
import ast
import gzip
import json
import os
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patterns import analyze_stock  # noqa: E402

KST = timezone(timedelta(hours=9))
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
VOL_MULT = 4.0
BOX_DAYS = 30
US_LIMIT = 84
KR_LIMIT = 80
DEFAULT_WORKERS = 4          # 최대 4개 스레드 (과도한 동시 요청 방지)
REQUEST_TIMEOUT = 6.0
MIN_REQUEST_INTERVAL = 0.08  # 스레드 전체 합쳐 초당 약 12건 이하로 속도 제한

_rate_lock = threading.Lock()
_last_request_at = [0.0]


def _throttle():
    """스레드가 몇 개든 사이트에 순간 폭주하지 않도록 요청 간 최소 간격을 둔다."""
    with _rate_lock:
        wait = _last_request_at[0] + MIN_REQUEST_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request_at[0] = time.monotonic()


def _get(url, params=None, timeout=REQUEST_TIMEOUT):
    _throttle()
    return requests.get(url, params=params, headers=HEADERS, timeout=timeout)


# ---------------------------------------------------------------------------
# 종목 목록 (미국 84종목: mini-apps/stock-allinone/app.py 와 동일한 리스트)
# ---------------------------------------------------------------------------
US_UNIVERSE = [
    ("NVDA", "엔비디아"), ("AAPL", "애플"), ("MSFT", "마이크로소프트"), ("AMZN", "아마존"),
    ("GOOGL", "알파벳 A"), ("META", "메타"), ("TSLA", "테슬라"), ("AVGO", "브로드컴"),
    ("TSM", "TSMC"), ("BRK-B", "버크셔 해서웨이"), ("LLY", "일라이 릴리"), ("JPM", "JP모건"),
    ("V", "비자"), ("MA", "마스터카드"), ("UNH", "유나이티드헬스"), ("XOM", "엑슨모빌"),
    ("COST", "코스트코"), ("WMT", "월마트"), ("NFLX", "넷플릭스"), ("ORCL", "오라클"),
    ("PLTR", "팔란티어"), ("AMD", "AMD"), ("MU", "마이크론"), ("QCOM", "퀄컴"),
    ("INTC", "인텔"), ("ARM", "ARM 홀딩스"), ("MRVL", "마벨 테크"), ("ASML", "ASML"),
    ("AMAT", "어플라이드 머티리얼즈"), ("LRCX", "램리서치"), ("KLAC", "KLA"), ("TXN", "텍사스 인스트루먼트"),
    ("CRM", "세일즈포스"), ("NOW", "서비스나우"), ("ADBE", "어도비"), ("PANW", "팔로알토 네트웍스"),
    ("CRWD", "크라우드스트라이크"), ("ZS", "지스케일러"), ("SNOW", "스노우플레이크"), ("DDOG", "데이터독"),
    ("NET", "클라우드플레어"), ("APP", "앱러빈"), ("SHOP", "쇼피파이"), ("UBER", "우버"),
    ("ABNB", "에어비앤비"), ("BKNG", "부킹홀딩스"), ("DASH", "도어대시"), ("SPOT", "스포티파이"),
    ("COIN", "코인베이스"), ("HOOD", "로빈후드"), ("SOFI", "소파이"), ("MSTR", "마이크로스트래티지"),
    ("PYPL", "페이팔"), ("BAC", "뱅크오브아메리카"), ("GS", "골드만삭스"), ("BLK", "블랙록"),
    ("JNJ", "존슨앤드존슨"), ("ABBV", "애브비"), ("MRK", "머크"), ("ISRG", "인튜이티브 서지컬"),
    ("TMO", "써모피셔"), ("NVO", "노보노디스크"), ("PG", "P&G"), ("KO", "코카콜라"),
    ("PEP", "펩시코"), ("MCD", "맥도날드"), ("SBUX", "스타벅스"), ("NKE", "나이키"),
    ("DIS", "디즈니"), ("HD", "홈디포"), ("LOW", "로우스"), ("CAT", "캐터필러"),
    ("DE", "디어"), ("GE", "GE 에어로스페이스"), ("BA", "보잉"), ("LMT", "록히드마틴"),
    ("RKLB", "로켓랩"), ("IONQ", "아이온큐"), ("SMCI", "슈퍼마이크로"), ("VST", "비스트라"),
    ("CEG", "컨스텔레이션 에너지"), ("OKLO", "오클로"), ("DELL", "델"), ("IBIT", "비트코인 ETF(IBIT)"),
]


# 영문 이름 검색용 별칭 (티커 → 영문 회사명). 국내 종목은 한글명·종목코드로 검색한다.
US_NAME_EN = {
    "NVDA": "NVIDIA", "AAPL": "Apple", "MSFT": "Microsoft", "AMZN": "Amazon",
    "GOOGL": "Alphabet", "META": "Meta Platforms", "TSLA": "Tesla", "AVGO": "Broadcom",
    "TSM": "TSMC", "BRK-B": "Berkshire Hathaway", "LLY": "Eli Lilly", "JPM": "JPMorgan",
    "V": "Visa", "MA": "Mastercard", "UNH": "UnitedHealth", "XOM": "Exxon Mobil",
    "COST": "Costco", "WMT": "Walmart", "NFLX": "Netflix", "ORCL": "Oracle",
    "PLTR": "Palantir", "AMD": "AMD", "MU": "Micron", "QCOM": "Qualcomm",
    "INTC": "Intel", "ARM": "Arm Holdings", "MRVL": "Marvell", "ASML": "ASML",
    "AMAT": "Applied Materials", "LRCX": "Lam Research", "KLAC": "KLA", "TXN": "Texas Instruments",
    "CRM": "Salesforce", "NOW": "ServiceNow", "ADBE": "Adobe", "PANW": "Palo Alto Networks",
    "CRWD": "CrowdStrike", "ZS": "Zscaler", "SNOW": "Snowflake", "DDOG": "Datadog",
    "NET": "Cloudflare", "APP": "AppLovin", "SHOP": "Shopify", "UBER": "Uber",
    "ABNB": "Airbnb", "BKNG": "Booking Holdings", "DASH": "DoorDash", "SPOT": "Spotify",
    "COIN": "Coinbase", "HOOD": "Robinhood", "SOFI": "SoFi", "MSTR": "MicroStrategy",
    "PYPL": "PayPal", "BAC": "Bank of America", "GS": "Goldman Sachs", "BLK": "BlackRock",
    "JNJ": "Johnson & Johnson", "ABBV": "AbbVie", "MRK": "Merck", "ISRG": "Intuitive Surgical",
    "TMO": "Thermo Fisher", "NVO": "Novo Nordisk", "PG": "Procter & Gamble", "KO": "Coca-Cola",
    "PEP": "PepsiCo", "MCD": "McDonald's", "SBUX": "Starbucks", "NKE": "Nike",
    "DIS": "Disney", "HD": "Home Depot", "LOW": "Lowe's", "CAT": "Caterpillar",
    "DE": "Deere", "GE": "GE Aerospace", "BA": "Boeing", "LMT": "Lockheed Martin",
    "RKLB": "Rocket Lab", "IONQ": "IonQ", "SMCI": "Supermicro", "VST": "Vistra",
    "CEG": "Constellation Energy", "OKLO": "Oklo", "DELL": "Dell", "IBIT": "iShares Bitcoin Trust",
}


def is_clean_common_stock(item):
    """우선주·스팩·ETF·리츠·ETN 제외 (app.py 와 동일 기준)."""
    name = item.get("stockName", "")
    code = item.get("itemCode", "")
    if item.get("stockEndType") != "stock":
        return False
    if not code or len(code) != 6 or not code.isdigit():
        return False
    bad_words = ("스팩", "ETF", "ETN", "리츠", "인프라")
    if any(w in name for w in bad_words):
        return False
    if name.endswith(("우", "우B", "우C", "우(전환)")):
        return False
    return True


def get_kr_universe(market, limit=KR_LIMIT, retries=3):
    """네이버 시가총액 순위(페이지당 100)에서 우선주·스팩을 걸러 상위 limit 종목을 뽑는다."""
    items = []
    seen = set()
    last_err = None
    for page in (1, 2, 3, 4):
        stocks = None
        for attempt in range(retries):
            try:
                r = _get(
                    "https://m.stock.naver.com/api/stocks/marketValue/%s" % market,
                    params={"page": str(page), "pageSize": "100"},
                    timeout=8.0,
                )
                r.raise_for_status()
                stocks = r.json().get("stocks", [])
                break
            except Exception as e:  # noqa: BLE001
                last_err = e
                time.sleep(0.8 + attempt)
        if stocks is None:
            raise RuntimeError("%s 종목 목록 조회 실패: %s" % (market, last_err))
        for s in stocks:
            if not is_clean_common_stock(s):
                continue
            code = s["itemCode"]
            if code in seen:
                continue
            seen.add(code)
            items.append({
                "code": code,
                "name": s["stockName"],
                "market": market,
                "nation": "KOR",
            })
            if len(items) >= limit:
                break
        if len(items) >= limit or len(stocks) < 100:
            break
    return items[:limit]


# ---------------------------------------------------------------------------
# 시세 수집 (app.py 의 Naver / Yahoo 로직 재사용, 실패는 예외로 올려 skip)
# ---------------------------------------------------------------------------
def fetch_kr_bars(code, days=290):
    now = datetime.now(KST)
    r = _get(
        "https://api.finance.naver.com/siseJson.naver",
        params={
            "symbol": code,
            "requestType": "1",
            "startTime": (now - timedelta(days=days)).strftime("%Y%m%d"),
            "endTime": now.strftime("%Y%m%d"),
            "timeframe": "day",
        },
    )
    r.raise_for_status()
    rows = ast.literal_eval(r.text.strip())
    bars = []
    for row in rows[1:]:
        if len(row) >= 6 and row[4] is not None and row[4] > 0:
            bars.append({
                "d": str(row[0]).strip(),
                "o": float(row[1]),
                "h": float(row[2]),
                "l": float(row[3]),
                "c": float(row[4]),
                "v": int(row[5] or 0),
            })
    return bars


def fetch_us_bars(symbol):
    r = _get(
        "https://query1.finance.yahoo.com/v8/finance/chart/%s" % symbol,
        params={"range": "9mo", "interval": "1d"},
    )
    r.raise_for_status()
    data = r.json()
    res = data["chart"]["result"][0]
    ts = res.get("timestamp", []) or []
    q = res["indicators"]["quote"][0]
    bars = []
    for i, t in enumerate(ts):
        c = q["close"][i]
        o = q["open"][i]
        h = q["high"][i]
        l = q["low"][i]
        v = q["volume"][i]
        if c is None or h is None or l is None or o is None or c <= 0:
            continue  # 장중 미완성 봉 등은 건너뛴다
        dt = datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y%m%d")
        bars.append({
            "d": dt,
            "o": round(float(o), 2),
            "h": round(float(h), 2),
            "l": round(float(l), 2),
            "c": round(float(c), 2),
            "v": int(v or 0),
        })
    return bars


def fetch_bars(stock):
    if stock["nation"] == "USA":
        return fetch_us_bars(stock["code"])
    return fetch_kr_bars(stock["code"], days=290)


def scan_one(stock, vol_mult=VOL_MULT, box_days=BOX_DAYS, attempts=1):
    """한 종목을 조회·분석한다. 한 번 실패하면 짧게 쉬었다가 한 번 더 시도."""
    last_err = None
    for attempt in range(max(1, attempts)):
        try:
            bars = fetch_bars(stock)
            if not bars or len(bars) < 35:
                raise RuntimeError("차트 데이터 부족 (%d일)" % len(bars or []))
            ana = analyze_stock(bars, nation=stock["nation"], vol_mult=vol_mult,
                                box_days=box_days, include_chart_bars=False)
            if not ana or ana.get("error"):
                raise RuntimeError((ana or {}).get("error", "분석 실패"))
            return ana, bars
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt + 1 < attempts:
                time.sleep(0.5)
    raise RuntimeError(str(last_err))


# ---------------------------------------------------------------------------
# JSON 아이템 만들기 (크기 최적화)
# ---------------------------------------------------------------------------
def _px(v, nation):
    """가격 반올림: 미국은 소수 2자리, 국내는 정수 원."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if nation == "USA":
        return round(f, 2)
    return int(round(f))


def _slim_pattern(p):
    p = p or {}
    out = {
        "status": p.get("status", "none"),
        "label": p.get("label", "해당 없음"),
        "score": p.get("score", 0),
        "metrics": p.get("metrics") or {},
    }
    if p.get("checks"):
        out["checks"] = p["checks"]
    if p.get("chart"):
        out["chart"] = p["chart"]
    return out


def build_item(stock, ana, bars, vol_mult=VOL_MULT):
    nation = stock["nation"]
    overall = ana.get("overall", "none")
    box = ana.get("box") or {}
    cup = ana.get("cup") or {}
    rules4 = ana.get("rules4") or {}

    closes = [b["c"] for b in bars]
    n = len(bars)
    # 20일 이동평균선 (차트용): i번째 봉까지 20일 종가 평균
    ma20_series = [None] * n
    running = 0.0
    for i, c in enumerate(closes):
        running += c
        if i >= 20:
            running -= closes[i - 20]
        if i >= 19:
            ma20_series[i] = running / 20.0

    if overall in ("match", "near"):
        # 일치·근접: 최근 120일 전체 OHLCV + 20일선  [날짜, 시, 고, 저, 종, 거래량, 20일선]
        start = max(0, n - 120)
        chart_bars = [
            [bars[i]["d"], _px(bars[i]["o"], nation), _px(bars[i]["h"], nation),
             _px(bars[i]["l"], nation), _px(bars[i]["c"], nation), int(bars[i]["v"]),
             _px(ma20_series[i], nation)]
            for i in range(start, n)
        ]
    else:
        # 해당 없음: 최근 60일 종가·거래량·20일선만  [날짜, 종, 거래량, 20일선]
        start = max(0, n - 60)
        chart_bars = [
            [bars[i]["d"], _px(bars[i]["c"], nation), int(bars[i]["v"]), _px(ma20_series[i], nation)]
            for i in range(start, n)
        ]

    box_metrics = box.get("metrics") or {}
    vol_ratio = box_metrics.get("vol_ratio")
    if vol_ratio is None:
        vol_ratio = ana.get("today_vol_ratio", 0.0)

    item = {
        "code": stock["code"],
        "name": stock["name"],
        "market": stock["market"],
        "nation": nation,
        "currency": "USD" if nation == "USA" else "KRW",
        "price": _px(ana.get("close"), nation),
        "as_of": ana.get("last_date"),
        "overall": overall,
        "box": _slim_pattern(box),
        "cup": _slim_pattern(cup),
        "ma20": _px(ana.get("ma20"), nation),
        "stop_price": rules4.get("stop8"),
        "tp1_price": rules4.get("tp20"),
        "tp2_price": rules4.get("tp25"),
        "vol_ratio": round(float(vol_ratio or 0.0), 2),
        "today_vol_ratio": round(float(ana.get("today_vol_ratio") or 0.0), 2),
        "change_pct": round(float(ana.get("day_chg_pct") or 0.0), 2),
        "rules4": rules4,
        "bars": chart_bars,
    }
    if nation == "USA" and US_NAME_EN.get(stock["code"]):
        item["en"] = US_NAME_EN[stock["code"]]
    return item


RANK = {"match": 2, "near": 1, "none": 0}


def sort_key(it):
    """match → near → none, 같은 등급 안에서는 거래량 배수 · 패턴 점수 순."""
    grade = RANK.get(it.get("overall", "none"), 0)
    score = max(it["box"].get("score") or 0, it["cup"].get("score") or 0)
    return (-grade, -float(it.get("vol_ratio") or 0.0), -float(score), it["market"], it["code"])


def build_market_meta(universe, items):
    out = {}
    for m in ("US", "KOSPI", "KOSDAQ"):
        uni = [s for s in universe if s["market"] == m]
        its = [it for it in items if it["market"] == m]
        as_of = None
        if its:
            counts = Counter(it["as_of"] for it in its if it.get("as_of"))
            if counts:
                as_of = counts.most_common(1)[0][0]
        out[m] = {
            "total": len(uni),
            "scanned": len(its),
            "failed": len(uni) - len(its),
            "match": sum(1 for it in its if it["overall"] == "match"),
            "near": sum(1 for it in its if it["overall"] == "near"),
            "as_of": as_of,
        }
    return out


# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="주식 4스타 올인원 자동 스캔 → latest-scan.json")
    ap.add_argument("--out", default="data/latest-scan.json", help="출력 JSON 경로")
    ap.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="동시 조회 스레드 (최대 4)")
    ap.add_argument("--vol-mult", type=float, default=VOL_MULT, help="박스권 돌파 거래량 배수 기준")
    ap.add_argument("--box-days", type=int, default=BOX_DAYS, help="박스권 기간(영업일)")
    ap.add_argument("--us-limit", type=int, default=US_LIMIT)
    ap.add_argument("--kr-limit", type=int, default=KR_LIMIT)
    args = ap.parse_args(argv)

    workers = max(1, min(4, args.workers))
    t0 = time.time()

    # 1) 종목 목록 ---------------------------------------------------------
    universe = [
        {"code": code, "name": name, "market": "US", "nation": "USA"}
        for code, name in US_UNIVERSE[:args.us_limit]
    ]
    for market in ("KOSPI", "KOSDAQ"):
        try:
            univ = get_kr_universe(market, limit=args.kr_limit)
        except Exception as e:  # noqa: BLE001
            print("[error] %s 종목 목록을 받지 못했습니다: %s" % (market, e), file=sys.stderr)
            return 2
        if not univ:
            print("[error] %s 종목 목록이 비어 있습니다." % market, file=sys.stderr)
            return 2
        universe.extend(univ)
    print("[1/3] 종목 목록: 총 %d종목 (US %d · KOSPI %d · KOSDAQ %d)" % (
        len(universe),
        sum(1 for s in universe if s["market"] == "US"),
        sum(1 for s in universe if s["market"] == "KOSPI"),
        sum(1 for s in universe if s["market"] == "KOSDAQ"),
    ))

    # 2) 스캔 (안전한 스레드 최대 4개) -------------------------------------
    results = []
    failures = []

    def work(stock):
        try:
            ana, bars = scan_one(stock, args.vol_mult, args.box_days, attempts=2)
            return stock, build_item(stock, ana, bars, args.vol_mult), None
        except Exception as e:  # noqa: BLE001
            return stock, None, str(e)

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, s) for s in universe]
        for fut in as_completed(futs):
            stock, item, err = fut.result()
            done += 1
            if item is None:
                failures.append({"code": stock["code"], "name": stock["name"],
                                 "market": stock["market"], "error": err})
            else:
                results.append(item)
            if done % 20 == 0 or done == len(universe):
                print("      진행 %d/%d · 성공 %d · 실패 %d (%.1fs)" % (
                    done, len(universe), len(results), len(failures), time.time() - t0))

    for f in failures:
        print("      [skip] %s %s %s — %s" % (f["market"], f["code"], f["name"], f["error"]), file=sys.stderr)

    if not results:
        print("[error] 성공한 종목이 0개라 파일을 쓰지 않습니다.", file=sys.stderr)
        return 3

    # 3) 정렬·저장 ---------------------------------------------------------
    results.sort(key=sort_key)
    doc = {
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "vol_mult": args.vol_mult,
        "markets": build_market_meta(universe, results),
        "items": results,
    }

    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp_path = out_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp_path, out_path)

    raw_size = os.path.getsize(out_path)
    gz_size = len(gzip.compress(open(out_path, "rb").read(), 6))

    print("[3/3] 저장 완료: %s (%.2f MB · gzip %.0f KB · %.1fs)" % (
        out_path, raw_size / 1024 / 1024, gz_size / 1024, time.time() - t0))
    for m in ("US", "KOSPI", "KOSDAQ"):
        mm = doc["markets"][m]
        print("      %-6s total %d · scanned %d · failed %d · match %d · near %d · as_of %s" % (
            m, mm["total"], mm["scanned"], mm["failed"], mm["match"], mm["near"], mm["as_of"]))
    total_match = sum(1 for it in results if it["overall"] == "match")
    total_near = sum(1 for it in results if it["overall"] == "near")
    print("      전체: %d종목 · 일치 %d · 근접 %d · 해당 없음 %d" % (
        len(results), total_match, total_near, len(results) - total_match - total_near))
    print("      상위 5종목:")
    for it in results[:5]:
        print("       - [%s] %s %s (%s) · 거래량 %.2f배 · 점수 box %.1f / cup %.1f · %s %s" % (
            it["overall"], it["market"], it["name"], it["code"], it["vol_ratio"],
            it["box"].get("score") or 0, it["cup"].get("score") or 0,
            it["price"], it["currency"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
