"""Technical chart pattern analyzer:
1) Tight Box Breakout + Volume Surge (default >= 4.0x vs prior 20-day avg)
2) Cup & Handle (William O'Neil style U-shaped base + gentle handle pullback)
"""

from typing import List, Dict, Any, Optional


def krx_tick(price: float) -> int:
    if price < 2000:
        return 1
    if price < 5000:
        return 5
    if price < 20000:
        return 10
    if price < 50000:
        return 50
    if price < 200000:
        return 100
    if price < 500000:
        return 500
    return 1000


def round_price(price: float, nation: str = "KOR") -> float:
    if price <= 0:
        return 0
    if nation == "USA":
        return round(price, 2)
    t = krx_tick(price)
    return int(round(price / t) * t)


def calc_ma(closes: List[float], period: int) -> Optional[float]:
    if len(closes) < period:
        return None
    return sum(closes[-period:]) / period


def analyze_box_breakout(bars: List[Dict[str, Any]], vol_mult: float = 4.0, box_days: int = 30) -> Dict[str, Any]:
    """Check whether price broke out upward from a tight box with volume >= vol_mult * avg20."""
    n = len(bars)
    min_needed = box_days + 25
    if n < min_needed:
        return {
            "status": "none",
            "label": "데이터 부족",
            "score": 0,
            "checks": [{"name": "차트 기간", "ok": False, "detail": f"최소 {min_needed}영업일 필요 (현재 {n}일)"}],
            "metrics": {},
            "chart": None,
        }

    closes = [b["c"] for b in bars]
    highs = [b["h"] for b in bars]
    lows = [b["l"] for b in bars]
    vols = [b["v"] for b in bars]
    dates = [b["d"] for b in bars]

    # Try breakout occurring on any of the last 5 trading days (most recent winning first)
    best = None
    for age in range(0, 5):  # age=0 is latest bar, age=4 is 4 bars ago
        brk_idx = n - 1 - age
        box_end = brk_idx  # exclusive
        box_start = box_end - box_days
        if box_start < 20:
            continue

        b_closes = closes[box_start:box_end]
        b_highs = highs[box_start:box_end]
        b_lows = lows[box_start:box_end]
        box_high = max(b_closes)
        box_high_wick = max(b_highs)
        box_low = min(b_lows)
        if box_low <= 0 or box_high <= 0:
            continue

        # Box width (%) using close-to-low range (ignoring one extreme outlier wick? keep high-low honest too)
        width_pct = (box_high - box_low) / box_low * 100.0
        width_wick_pct = (box_high_wick - box_low) / box_low * 100.0

        brk_close = closes[brk_idx]
        cur_close = closes[-1]
        brk_vol = vols[brk_idx]
        avg20_vol = sum(vols[brk_idx - 20:brk_idx]) / 20.0
        vol_ratio = (brk_vol / avg20_vol) if avg20_vol > 0 else 0.0

        # Breakout % vs box_high
        brk_pct = (brk_close - box_high) / box_high * 100.0
        cur_vs_box = (cur_close - box_high) / box_high * 100.0

        # Criteria checks
        tight_ok = width_pct <= 25.0
        tight_near = width_pct <= 36.0
        broke_ok = brk_pct >= 0.5 and cur_vs_box >= -1.5
        pre_brk_ok = -3.5 <= cur_vs_box < 0.5
        vol_ok = vol_ratio >= vol_mult
        vol_near = vol_ratio >= max(1.5, vol_mult * 0.45)

        # Scoring (prefer tight box, recent breakout, high volume, still holding above box)
        score = 0.0
        if tight_ok:
            score += 30
        elif tight_near:
            score += 18
        else:
            score += max(0, 12 - (width_pct - 36) * 0.5)

        if broke_ok:
            score += 30
        elif pre_brk_ok:
            score += 16

        if vol_ok:
            score += 40 + min(15, (vol_ratio - vol_mult) * 2)
        elif vol_near:
            score += 15 + (vol_ratio / vol_mult) * 18
        else:
            score += min(10, (vol_ratio / vol_mult) * 10)

        # Slight bonus for fresher breakout (age=0)
        score += max(0, 4 - age)

        # Status classification
        if tight_ok and broke_ok and vol_ok:
            status = "match"
            label = "패턴 일치"
        elif (tight_near and broke_ok and vol_near) or (tight_ok and pre_brk_ok and vol_ratio >= 2.0):
            status = "near"
            label = "근접 · 관찰"
        else:
            status = "none"
            label = "해당 없음"

        cand = {
            "status": status,
            "label": label,
            "score": round(score, 1),
            "age": age,
            "box_start_idx": box_start,
            "box_end_idx": box_end - 1,
            "brk_idx": brk_idx,
            "box_start": dates[box_start],
            "box_end": dates[box_end - 1],
            "brk_date": dates[brk_idx],
            "box_high": box_high,
            "box_high_wick": box_high_wick,
            "box_low": box_low,
            "width_pct": width_pct,
            "width_wick_pct": width_wick_pct,
            "brk_close": brk_close,
            "brk_pct": brk_pct,
            "cur_vs_box": cur_vs_box,
            "brk_vol": brk_vol,
            "avg20_vol": avg20_vol,
            "vol_ratio": vol_ratio,
            "tight_ok": tight_ok,
            "tight_near": tight_near,
            "broke_ok": broke_ok,
            "pre_brk_ok": pre_brk_ok,
            "vol_ok": vol_ok,
            "vol_near": vol_near,
        }
        if best is None or (
            {"match": 2, "near": 1, "none": 0}[cand["status"]],
            cand["score"],
        ) > (
            {"match": 2, "near": 1, "none": 0}[best["status"]],
            best["score"],
        ):
            best = cand

    if best is None:
        return {"status": "none", "label": "해당 없음", "score": 0, "checks": [], "metrics": {}, "chart": None}

    checks = [
        {
            "name": f"박스권 횡보 ({box_days}일 폭)",
            "ok": best["tight_ok"],
            "near": (not best["tight_ok"]) and best["tight_near"],
            "detail": f"폭 {best['width_pct']:.1f}% (기준 25% 이하 · 저가~종가고가)",
        },
        {
            "name": "상단 돌파 & 지지 유지",
            "ok": best["broke_ok"],
            "near": (not best["broke_ok"]) and best["pre_brk_ok"],
            "detail": (
                f"{best['brk_date'][4:6]}/{best['brk_date'][6:]} 상단 돌파 ({best['brk_pct']:+.1f}%), 현재 상단 대비 {best['cur_vs_box']:+.1f}%"
                if best["broke_ok"]
                else (
                    f"상단 직전 대기 (현재 상단 대비 {best['cur_vs_box']:+.1f}%)"
                    if best["pre_brk_ok"]
                    else f"상단 대비 {best['cur_vs_box']:+.1f}% (돌파 미확인)"
                )
            ),
        },
        {
            "name": f"거래량 급증 ({vol_mult:g}배 이상)",
            "ok": best["vol_ok"],
            "near": (not best["vol_ok"]) and best["vol_near"],
            "detail": f"20일 평균 대비 {best['vol_ratio']:.2f}배 ({int(best['brk_vol']):,} / 평균 {int(best['avg20_vol']):,})",
        },
    ]

    return {
        "status": best["status"],
        "label": best["label"],
        "score": best["score"],
        "checks": checks,
        "metrics": {
            "box_days": box_days,
            "box_low": best["box_low"],
            "box_high": best["box_high"],
            "width_pct": round(best["width_pct"], 1),
            "vol_ratio": round(best["vol_ratio"], 2),
            "vol_mult_target": vol_mult,
            "brk_date": best["brk_date"],
            "cur_vs_box": round(best["cur_vs_box"], 1),
            "days_ago": best["age"],
        },
        "chart": {
            "type": "box",
            "box_start": best["box_start"],
            "box_end": best["box_end"],
            "brk_date": best["brk_date"],
            "box_low": best["box_low"],
            "box_high": best["box_high"],
        },
    }


def analyze_cup_handle(bars: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Detect Cup & Handle base pattern over last ~140 trading days."""
    n = len(bars)
    if n < 60:
        return {
            "status": "none",
            "label": "데이터 부족",
            "score": 0,
            "checks": [{"name": "차트 기간", "ok": False, "detail": f"최소 60영업일 필요 (현재 {n}일)"}],
            "metrics": {},
            "chart": None,
        }

    closes = [b["c"] for b in bars]
    highs = [b["h"] for b in bars]
    lows = [b["l"] for b in bars]
    vols = [b["v"] for b in bars]
    dates = [b["d"] for b in bars]

    lookback = min(n, 150)
    base_offset = n - lookback
    cur_close = closes[-1]

    best = None
    # Try different handle lengths: from 3 to 22 trading days ending at latest bar (or just broke out)
    for h_len in range(3, 23):
        r_search_end = n - h_len
        if r_search_end < base_offset + 30:
            continue

        # Right rim: peak near end of cup (within last 10 bars before handle starts)
        r_start = max(base_offset + 25, r_search_end - 8)
        r_idx = max(range(r_start, r_search_end + 1), key=lambda i: highs[i])
        r_high = highs[r_idx]
        r_close = closes[r_idx]
        if r_high <= 0:
            continue

        # Left rim: highest peak at least 22 bars before right rim (up to lookback start)
        l_end = r_idx - 22
        if l_end <= base_offset + 2:
            continue
        l_idx = max(range(base_offset, l_end + 1), key=lambda i: highs[i])
        l_high = highs[l_idx]
        if l_high <= 0:
            continue

        cup_len = r_idx - l_idx
        if cup_len < 22 or cup_len > 130:
            continue

        # Cup bottom strictly inside (l_idx, r_idx)
        b_slice_start = l_idx + 3
        b_slice_end = r_idx - 3
        if b_slice_end <= b_slice_start:
            continue
        b_idx = min(range(b_slice_start, b_slice_end + 1), key=lambda i: lows[i])
        b_low = lows[b_idx]
        if b_low <= 0 or b_low >= l_high:
            continue

        # Cup depth (%)
        depth_pct = (l_high - b_low) / l_high * 100.0
        # Right rim recovery relative to left rim
        rim_ratio = (r_high / l_high) * 100.0

        # Rounding (U-shape vs sharp V-shape): fraction of cup days inside lower 45% of cup
        cup_closes = closes[l_idx:r_idx + 1]
        lower_thresh = b_low + (l_high - b_low) * 0.45
        lower_days = sum(1 for c in cup_closes if c <= lower_thresh)
        lower_frac = lower_days / len(cup_closes) if cup_closes else 0.0
        # Bottom should sit reasonably near middle (not right next to either rim)
        b_pos = (b_idx - l_idx) / cup_len

        # Handle metrics: bars after right rim up to now
        h_bars_low = lows[r_idx + 1:n]
        h_bars_high = highs[r_idx + 1:n]
        h_bars_vol = vols[r_idx + 1:n]
        if not h_bars_low:
            continue
        handle_low = min(h_bars_low)
        handle_high = max(h_bars_high)
        handle_len_actual = n - 1 - r_idx
        # Pullback from right rim high
        handle_drop_pct = (r_high - handle_low) / r_high * 100.0
        cup_mid = (max(l_high, r_high) + b_low) / 2.0
        handle_upper_half = handle_low >= cup_mid * 0.98

        # Pivot = right rim high (or handle high before breakout)
        pivot = max(r_high, max(h_bars_high[:-1]) if len(h_bars_high) > 1 else r_high)
        cur_vs_pivot = (cur_close - pivot) / pivot * 100.0

        # Handle volume quieter than rebound (last 15 days of cup)
        rebound_vols = vols[max(b_idx, r_idx - 15):r_idx + 1]
        avg_rebound_vol = sum(rebound_vols) / len(rebound_vols) if rebound_vols else 1.0
        # exclude last day in handle volume if breaking out today
        quiet_h_vols = h_bars_vol[:-1] if len(h_bars_vol) > 2 else h_bars_vol
        avg_handle_vol = sum(quiet_h_vols) / len(quiet_h_vols) if quiet_h_vols else 0.0
        handle_vol_ratio = (avg_handle_vol / avg_rebound_vol) if avg_rebound_vol > 0 else 1.0
        vol_dry_ok = handle_vol_ratio <= 0.95

        # Checks
        depth_ok = 12.0 <= depth_pct <= 40.0
        depth_near = 9.0 <= depth_pct <= 48.0
        rim_ok = 90.0 <= rim_ratio <= 112.0
        rim_near = 85.0 <= rim_ratio <= 116.0
        u_shape_ok = (lower_frac >= 0.22 and 0.18 <= b_pos <= 0.82)
        u_shape_near = (lower_frac >= 0.14 and 0.12 <= b_pos <= 0.88)
        handle_ok = (2.5 <= handle_drop_pct <= 15.0) and handle_upper_half and (3 <= handle_len_actual <= 22)
        handle_near = (1.5 <= handle_drop_pct <= 20.0) and (handle_low >= b_low + (max(l_high, r_high) - b_low) * 0.40)
        pivot_ok = -5.5 <= cur_vs_pivot <= 8.0
        pivot_near = -10.0 <= cur_vs_pivot <= 12.0

        # Score
        score = 0.0
        score += 22 if depth_ok else (12 if depth_near else 0)
        score += 22 if rim_ok else (12 if rim_near else 0)
        score += 18 if u_shape_ok else (10 if u_shape_near else 0)
        score += 22 if handle_ok else (12 if handle_near else 0)
        score += 16 if pivot_ok else (8 if pivot_near else 0)
        if vol_dry_ok:
            score += 6
        if 0.0 <= cur_vs_pivot <= 6.0:
            score += 5  # active breakout right at pivot

        if depth_ok and rim_ok and u_shape_ok and handle_ok and pivot_ok:
            status = "match"
            label = "패턴 일치"
        elif (
            depth_near and rim_near and u_shape_near and handle_near and pivot_near
            and sum([depth_ok, rim_ok, u_shape_ok, handle_ok, pivot_ok]) >= 3
        ):
            status = "near"
            label = "근접 · 관찰"
        else:
            status = "none"
            label = "해당 없음"

        cand = {
            "status": status,
            "label": label,
            "score": round(score, 1),
            "l_date": dates[l_idx],
            "b_date": dates[b_idx],
            "r_date": dates[r_idx],
            "l_high": l_high,
            "b_low": b_low,
            "r_high": r_high,
            "cup_len": cup_len,
            "depth_pct": depth_pct,
            "rim_ratio": rim_ratio,
            "lower_frac": lower_frac,
            "b_pos": b_pos,
            "handle_len": handle_len_actual,
            "handle_low": handle_low,
            "handle_drop_pct": handle_drop_pct,
            "handle_upper_half": handle_upper_half,
            "handle_vol_ratio": handle_vol_ratio,
            "pivot": pivot,
            "cur_vs_pivot": cur_vs_pivot,
            "depth_ok": depth_ok,
            "depth_near": depth_near,
            "rim_ok": rim_ok,
            "rim_near": rim_near,
            "u_shape_ok": u_shape_ok,
            "u_shape_near": u_shape_near,
            "handle_ok": handle_ok,
            "handle_near": handle_near,
            "pivot_ok": pivot_ok,
            "pivot_near": pivot_near,
            "vol_dry_ok": vol_dry_ok,
        }

        if best is None or (
            {"match": 2, "near": 1, "none": 0}[cand["status"]],
            cand["score"],
        ) > (
            {"match": 2, "near": 1, "none": 0}[best["status"]],
            best["score"],
        ):
            best = cand

    if best is None:
        return {"status": "none", "label": "해당 없음", "score": 0, "checks": [], "metrics": {}, "chart": None}

    checks = [
        {
            "name": "컵 깊이 & U자 바닥",
            "ok": best["depth_ok"] and best["u_shape_ok"],
            "near": (not (best["depth_ok"] and best["u_shape_ok"])) and best["depth_near"] and best["u_shape_near"],
            "detail": f"깊이 {best['depth_pct']:.1f}% ({best['cup_len']}영업일) · 바닥 체류 {best['lower_frac']*100:.0f}%",
        },
        {
            "name": "오른쪽 림 회복",
            "ok": best["rim_ok"],
            "near": (not best["rim_ok"]) and best["rim_near"],
            "detail": f"좌고점 대비 {best['rim_ratio']:.1f}% 회복",
        },
        {
            "name": "핸들(마지막 흔들림)",
            "ok": best["handle_ok"],
            "near": (not best["handle_ok"]) and best["handle_near"],
            "detail": f"{best['handle_len']}일 조정 · 고점 대비 -{best['handle_drop_pct']:.1f}% (컵 상단 {'유지' if best['handle_upper_half'] else '이탈'})",
        },
        {
            "name": "돌파 기준선(피벗) 위치",
            "ok": best["pivot_ok"],
            "near": (not best["pivot_ok"]) and best["pivot_near"],
            "detail": f"피벗 대비 {best['cur_vs_pivot']:+.1f}% ({'돌파 진행' if best['cur_vs_pivot'] >= 0 else '돌파 직전 대기' if best['cur_vs_pivot'] >= -5.5 else '거리 남음'})",
        },
    ]

    return {
        "status": best["status"],
        "label": best["label"],
        "score": best["score"],
        "checks": checks,
        "metrics": {
            "cup_len": best["cup_len"],
            "depth_pct": round(best["depth_pct"], 1),
            "rim_ratio": round(best["rim_ratio"], 1),
            "l_high": best["l_high"],
            "b_low": best["b_low"],
            "r_high": best["r_high"],
            "handle_len": best["handle_len"],
            "handle_drop_pct": round(best["handle_drop_pct"], 1),
            "handle_vol_ratio": round(best["handle_vol_ratio"], 2),
            "pivot": best["pivot"],
            "cur_vs_pivot": round(best["cur_vs_pivot"], 1),
        },
        "chart": {
            "type": "cup",
            "l_date": best["l_date"],
            "b_date": best["b_date"],
            "r_date": best["r_date"],
            "l_high": best["l_high"],
            "b_low": best["b_low"],
            "r_high": best["r_high"],
            "handle_low": best["handle_low"],
            "pivot": best["pivot"],
        },
    }


def analyze_stock(
    bars: List[Dict[str, Any]],
    nation: str = "KOR",
    vol_mult: float = 4.0,
    box_days: int = 30,
    include_chart_bars: bool = True,
) -> Dict[str, Any]:
    if not bars:
        return {"error": "주가 데이터를 불러오지 못했어요."}

    closes = [b["c"] for b in bars]
    cur = bars[-1]
    prev = bars[-2] if len(bars) >= 2 else cur
    day_chg_pct = ((cur["c"] - prev["c"]) / prev["c"] * 100.0) if prev["c"] > 0 else 0.0
    ma20 = calc_ma(closes, 20)
    ma60 = calc_ma(closes, 60)
    avg20_vol = (sum(b["v"] for b in bars[-21:-1]) / 20.0) if len(bars) >= 21 else (sum(b["v"] for b in bars) / len(bars))
    today_vol_ratio = (cur["v"] / avg20_vol) if avg20_vol > 0 else 0.0

    box = analyze_box_breakout(bars, vol_mult=vol_mult, box_days=box_days)
    cup = analyze_cup_handle(bars)

    # 4-rule guide prices anchored on current close (rounded to tick)
    buy_ref = cur["c"]
    rules_4 = {
        "buy": buy_ref,
        "stop8": round_price(buy_ref * 0.92, nation),
        "tp20": round_price(buy_ref * 1.20, nation),
        "tp25": round_price(buy_ref * 1.25, nation),
        "ma20": round_price(ma20, nation) if ma20 else None,
        "above_ma20": (cur["c"] >= ma20) if ma20 else None,
    }

    overall_rank = max(
        {"match": 2, "near": 1, "none": 0}[box["status"]],
        {"match": 2, "near": 1, "none": 0}[cup["status"]],
    )
    overall = "match" if overall_rank == 2 else ("near" if overall_rank == 1 else "none")

    result = {
        "last_date": cur["d"],
        "close": cur["c"],
        "day_chg_pct": round(day_chg_pct, 2),
        "volume": cur["v"],
        "avg20_vol": int(avg20_vol),
        "today_vol_ratio": round(today_vol_ratio, 2),
        "ma20": round(ma20, 2) if ma20 else None,
        "ma60": round(ma60, 2) if ma60 else None,
        "overall": overall,
        "box": box,
        "cup": cup,
        "rules4": rules_4,
    }

    if include_chart_bars:
        # Return last 120 bars compactly: [date, o, h, l, c, v]
        tail = bars[-120:]
        result["bars"] = [[b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]] for b in tail]

    return result
