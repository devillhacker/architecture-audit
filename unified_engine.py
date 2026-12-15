#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
unified_engine.py — موتور امتیاز واحد Option Sentinel (نسخه‌ی ۱)

ورودی : لیست قراردادهای تمیز از option_data.load_options()/get_clean()
خروجی : برای هر «سهم پایه» یک امتیاز ۰ تا ۱۰۰، توصیه، بهترین قرارداد، کارت معامله
         (ورود، هدف، حد ضرر، ریسک/بازده) و استراتژی‌های جایگزین

اصول:
  • اول گیت‌های «قابل معامله بودن»؛ رد شدن = بدون امتیاز، با ذکر دلیل
  • داده‌ی نامعلوم هرگز صفر حساب نمی‌شود (امتیاز خنثی + پرچم)
  • همه‌ی امتیازها پیوسته‌اند (بدون پرش ناگهانی)
  • امتیاز یک «رتبه‌بندی شفاف» است، نه تضمین سود؛ تا وقتی با پرتفوی کاغذی
    کالیبره نشده، به‌عنوان احتمال واقعی تفسیر نشود.
"""

import math
from datetime import timedelta

from option_data import bs_price, _ncdf, DEFAULT_RISK_FREE

# ------------------------------------------------------------------
# پارامترها (قابل تغییر)
# ------------------------------------------------------------------
PARAMS = {
    # گیت‌ها
    "min_days": 7, "max_days": 120,
    "max_spread_pct": 8.0,
    "min_volume": 100, "min_open_interest": 100,
    "min_delta": 0.25, "max_delta": 0.92,
    # سناریوی معامله
    "hold_days": 5,            # افق نگهداری (روز تقویمی)
    "exit_before_expiry": 3,   # خروج وقتی این‌قدر به سررسید مانده
    "move_sigma": 1.0,         # هدف و حد ضرر = ±این‌قدر انحراف معیار حرکت سهم در افق نگهداری
    "commission_pct": 0.3,     # کارمزد هر طرف (٪) — تقریبی
    # آستانه‌ی توصیه
    "buy_score": 65, "watch_score": 50,
    # بازده مورد انتظار خالصِ یک اختیار خرید (بعد از اسپرد، کارمزد و فرسایش زمانی) بدون «مزیت» تقریباً
    # منفی است. این حد یعنی «هزینه‌ی انجام معامله» از این بیشتر نباشد.
    "buy_min_ev_pct": -5.0,
    "risk_free": DEFAULT_RISK_FREE,
}


# سه دسته‌ی زمانی. هر دسته گیت، افق نگهداری و وزن بخش‌های امتیاز را عوض می‌کند.
HORIZONS = {
    "short": {"label": "کوتاه‌مدت", "desc": "۱ تا ۵ روز نگهداری", "min_days": 7, "max_days": 25,
              "hold_days": 3, "exit_before_expiry": 3, "ideal_days": (8, 20), "min_delta": 0.40,
              "w": {"A": 1.0, "B": 0.8, "C": 1.0, "D": 1.7, "E": 1.0}},
    "mid": {"label": "میان‌مدت", "desc": "۱ تا ۳ هفته نگهداری", "min_days": 15, "max_days": 60,
            "hold_days": 8, "exit_before_expiry": 3, "ideal_days": (20, 45), "min_delta": 0.30,
            "w": {"A": 1.0, "B": 1.0, "C": 1.0, "D": 1.0, "E": 1.0}},
    "long": {"label": "بلندمدت", "desc": "۱ تا ۳ ماه نگهداری", "min_days": 40, "max_days": 150,
             "hold_days": 20, "exit_before_expiry": 7, "ideal_days": (50, 100), "min_delta": 0.50,
             "w": {"A": 1.0, "B": 1.4, "C": 1.2, "D": 0.6, "E": 1.0}},
}
_PART_MAX = {"A": 30, "B": 25, "C": 25, "D": 12, "E": 8}


def lin(x, x0, x1, y0, y1):
    """درون‌یابی خطی با محدود کردن دو سر"""
    if x0 == x1:
        return y1
    t = max(0.0, min(1.0, (x - x0) / (x1 - x0)))
    return y0 + t * (y1 - y0)


def _price_at(c, S_new, days_left, r):
    return bs_price(S_new, c["strike"], max(days_left, 0.0) / 365.0, r, c["iv"], c["is_call"])


# ------------------------------------------------------------------
# گیت‌ها
# ------------------------------------------------------------------
def gates(c, P):
    g = []
    if not c["is_call"]:
        g.append("قرارداد فروش (در نسخه‌ی ۱ فقط خرید کال ارزیابی می‌شود)")
        return g
    if c["days"] < P["min_days"]:
        g.append(f"فقط {c['days']:.0f} روز تا سررسید (حداقل {P['min_days']})")
    if c["days"] > P["max_days"]:
        g.append(f"بیش از {P['max_days']} روز تا سررسید")
    if c["bid"] is None or c["ask"] is None:
        g.append("صف خرید یا فروش خالی/نامعتبر")
    elif c["spread_pct"] > P["max_spread_pct"]:
        g.append(f"اسپرد {c['spread_pct']:.1f}٪ بیش از {P['max_spread_pct']:.0f}٪")
    if (c["volume"] or 0) < P["min_volume"]:
        g.append(f"حجم {int(c['volume'] or 0):,} کمتر از {P['min_volume']}")
    if (c["open_interest"] or 0) < P["min_open_interest"]:
        g.append(f"موقعیت باز {int(c['open_interest'] or 0):,} کمتر از {P['min_open_interest']}")
    if c["iv"] is None or not c["greeks"]:
        g.append("IV قابل محاسبه نیست (قیمت زیر ارزش ذاتی یا داده‌ی ناقص)")
    else:
        d = c["greeks"]["delta"]
        if d < P["min_delta"]:
            g.append(f"دلتا {d:.2f} زیر {P['min_delta']}")
        if d > P["max_delta"]:
            g.append(f"دلتا {d:.2f} بالای {P['max_delta']} (عملاً خود سهم، بدون مزیت اهرم)")
    for f in c["flags"]:
        if "کهنه" in f and "ارزش ذاتی" not in f:
            g.append(f)
        if "معیوب" in f:
            g.append(f)
    return g


# ------------------------------------------------------------------
# ارزیابی یک قرارداد کال
# ------------------------------------------------------------------
def _iv_vs_neighbors(c, chain):
    """IV نسبت به همسایه‌های هم‌سررسید (کسری). منفی = ارزان‌تر از همسایه‌ها. None = نامعلوم"""
    pool = sorted((x for x in chain if x is not c and x["iv"] and x["bid"] and x["ask"]
                   and abs(math.log(x["strike"] / c["strike"])) < 0.15), key=lambda x: x["strike"])
    lower = [x for x in pool if x["strike"] < c["strike"]]
    upper = [x for x in pool if x["strike"] > c["strike"]]
    lo = lower[-1] if lower else None
    hi = upper[0] if upper else None
    if lo and hi:
        w = (c["strike"] - lo["strike"]) / (hi["strike"] - lo["strike"])
        exp_iv = lo["iv"] * (1 - w) + hi["iv"] * w
    elif lo or hi:
        exp_iv = (lo or hi)["iv"]
    else:
        return None, None
    return c["iv"] / exp_iv - 1.0, exp_iv


def evaluate_call(c, chain, P):
    """امتیاز ۰..۱۰۰ + کارت معامله برای خرید یک کال. اگر گیت رد شد score=0."""
    r = P["risk_free"]
    gl = gates(c, P)
    out = {"symbol": c["symbol"], "contract": c, "gates": gl, "score": 0.0, "parts": {},
           "reasons": [], "warnings": list(c["flags"]), "card": None}
    if gl:
        return out

    S, K, iv, days = c["S"], c["strike"], c["iv"], c["days"]
    ask, bid = c["ask"], c["bid"]
    comm = P["commission_pct"] / 100.0
    delta = c["greeks"]["delta"]
    sig = iv

    # ---- سناریوی معامله: ±move_sigma انحراف معیار در افق نگهداری ----
    h = max(1.0, min(P["hold_days"], days - P["exit_before_expiry"]))
    em = sig * math.sqrt(h / 365.0)                        # حرکت مورد انتظار سهم در h روز
    S_t, S_s = S * math.exp(P["move_sigma"] * em), S * math.exp(-P["move_sigma"] * em)
    m0 = _price_at(c, S, days, r)
    m_tgt = _price_at(c, S_t, days - h, r)
    m_stp = _price_at(c, S_s, days - h, r)
    exit_f = 1.0 - c["spread_pct"] / 200.0                 # خروج به bid ≈ قیمت مدل منهای نصف اسپرد
    cost_in = ask * (1 + comm)
    tgt_pct = (m_tgt * exit_f * (1 - comm) / cost_in - 1) * 100
    stp_pct = (m_stp * exit_f * (1 - comm) / cost_in - 1) * 100
    p_up = 0.5                                             # ±یک‌اندازه ⇒ احتمال برخورد اول = ۰٫۵ (مدل بدون جهت)
    ev_pct = p_up * tgt_pct + (1 - p_up) * stp_pct
    rr = tgt_pct / -stp_pct if stp_pct < 0 else 5.0
    rr = min(rr, 5.0)
    decay_pct = (m0 - _price_at(c, S, days - h, r)) / ask * 100   # فرسایش زمانی در افق نگهداری (قیمت ثابت)

    # ---- احتمال سودآوری در سررسید (مدل لگ‌نرمال با IV بازار) ----
    BE = K + ask
    T = days / 365.0
    p_profit = _ncdf((math.log(S / BE) + (r - 0.5 * iv * iv) * T) / (iv * math.sqrt(T)))

    # ---- الف) هزینه و نقدشوندگی (۳۰) ----
    s_spread = lin(c["spread_pct"], 1.0, P["max_spread_pct"], 15, 0)
    s_vol = lin(math.log10(max(c["volume"], 1)), math.log10(P["min_volume"]), math.log10(5000), 0, 8)
    s_oi = lin(math.log10(max(c["open_interest"], 1)), math.log10(P["min_open_interest"]), 4, 0, 7)
    A = s_spread + s_vol + s_oi

    # ---- ب) ارزش (۲۵) ----
    rel, exp_iv = _iv_vs_neighbors(c, chain)
    fair_price = val_pct = None
    if rel is None or delta > 0.85:
        s_rel, rel_txt = 6.0, "IV نسبت به همسایه‌ها نامعلوم/غیرقابل‌اتکا → خنثی"
    else:
        fair_price = bs_price(S, K, days / 365.0, r, exp_iv, True)
        val_pct = (ask / fair_price - 1) * 100 if fair_price > 0 else None
        s_rel = lin(rel, 0.10, -0.10, 0, 12)
        rel_txt = f"IV {rel * 100:+.1f}٪ نسبت به استرایک‌های همسایه"
    s_decay = lin(decay_pct, 1.0, 12.0, 13, 0)
    B = s_rel + s_decay

    # ---- ج) کیفیت بازده (۲۵) ----
    s_ev = lin(ev_pct, -10.0, 3.0, 0, 13)
    s_pp = lin(p_profit, 0.30, 0.60, 0, 12)
    C = s_ev + s_pp

    # ---- د) مومنتوم و جریان (۱۲) — شواهد ضعیف‌تر، وزن کم ----
    chg = c["S_chg_pct"]
    if chg is None:
        s_chg, chg_txt = 2.5, "تغییر سهم نامعلوم → خنثی"
    else:
        if chg < 0:
            s_chg = lin(chg, -3, 0, 0, 0.5)
        elif chg <= 0.5:
            s_chg = lin(chg, 0, 0.5, 0.5, 3)
        elif chg <= 3:
            s_chg = lin(chg, 0.5, 3, 3, 5)
        else:
            s_chg = lin(chg, 3, 6.5, 5, 1)
        chg_txt = f"سهم پایه {chg:+.2f}٪"
    bp = c["buyer_power"]
    s_bp = 1.5 if bp is None else lin(bp, 0.9, 1.5, 0, 4)
    oc = c["last_pct"]
    if oc is None:
        s_oc = 1.5
    elif oc < 0:
        s_oc = lin(oc, -10, 0, 0, 1.5)
    elif oc <= 12:
        s_oc = 3.0
    else:
        s_oc = lin(oc, 12, 25, 3, 0)
    D = s_chg + s_bp + s_oc

    # ---- هـ) زمان‌بندی (۸) ----
    lo_d, hi_d = P["ideal_days"]
    if lo_d <= days <= hi_d:
        E = 8.0
    elif days < lo_d:
        E = lin(days, P["min_days"], lo_d, 0, 8)
    else:
        E = lin(days, hi_d, hi_d * 2, 8, 3)

    # جمع وزنی هر دسته‌ی زمانی، نرمال‌شده به ۱۰۰
    W = P["w"]
    raw = {"A": A, "B": B, "C": C, "D": D, "E": E}
    total = round(min(sum(raw[k] * W[k] for k in raw) / sum(_PART_MAX[k] * W[k] for k in raw) * 100, 100.0), 1)
    out["score"] = total
    out["parts"] = {
        "هزینه و نقدشوندگی": (round(A, 1), 30), "ارزش": (round(B, 1), 25),
        "کیفیت بازده": (round(C, 1), 25), "مومنتوم و جریان": (round(D, 1), 12),
        "زمان‌بندی": (round(E, 1), 8),
    }
    out["reasons"] = [
        f"اسپرد {c['spread_pct']:.2f}٪ | حجم {int(c['volume']):,} | موقعیت باز {int(c['open_interest']):,}",
        f"{rel_txt} | فرسایش زمانی در {h:.0f} روز: {decay_pct:.1f}٪ از قیمت خرید",
        f"احتمال سود در سررسید (IV بازار): {p_profit * 100:.0f}٪ | بازده مورد انتظار خالص سناریو: {ev_pct:+.1f}٪",
        f"{chg_txt} | قدرت خریدار حقیقی: {'نامعلوم' if bp is None else f'{bp:.2f}'}",
    ]
    if c["spread_pct"] and c["bid"] and c["book"]["asks"][0][1] is not None:
        out["reasons"].append(f"حجم موجود در بهترین عرضه: {int(c['book']['asks'][0][1]):,}")

    exit_date = c["expiry_g"] - timedelta(days=P["exit_before_expiry"]) if c["expiry_g"] else None
    out["card"] = {
        "strategy": "خرید کال",
        "entry_max": ask, "S_now": S, "breakeven": BE, "breakeven_pct": c["breakeven_pct"],
        "hold_days": h, "exit_by": exit_date, "exit_before": P["exit_before_expiry"],
        "S_target": S_t, "S_stop": S_s,
        "target_price": m_tgt * exit_f, "stop_price": m_stp * exit_f,
        "target_pct": tgt_pct, "stop_pct": stp_pct, "ev_pct": ev_pct, "rr": rr,
        "p_profit_expiry": p_profit, "decay_pct": decay_pct, "required_win_rate": (-stp_pct) / (tgt_pct - stp_pct) if tgt_pct > stp_pct else 1.0,
        "max_loss_per_contract": ask * c["size"], "stop_loss_per_contract": max(ask - m_stp * exit_f, 0) * c["size"],
        "iv_pct": iv * 100, "delta": delta, "size": c["size"],
        "fair_price": fair_price, "valuation_pct": val_pct,
        "valuation_label": (None if val_pct is None else
                            "ارزان" if val_pct < -3 else "گران" if val_pct > 3 else "منصفانه"),
    }
    if c["spread_pct"] > 5:
        out["warnings"].append("اسپرد بالای ۵٪؛ حتماً با سفارش محدود (Limit) وارد شو")
    return out


# ------------------------------------------------------------------
# استراتژی‌های جایگزین / برای دارندگان سهم
# ------------------------------------------------------------------
def _liquid(c, P):
    return (c["bid"] and c["ask"] and c["spread_pct"] is not None and c["spread_pct"] <= P["max_spread_pct"]
            and (c["volume"] or 0) >= P["min_volume"] and c["iv"])


def bull_call_spread(best, chain, P):
    """خرید کال best + فروش کال استرایک بالاتر (هم‌سررسید). بهترین نسبت سود/ضرر را برمی‌گرداند."""
    c1 = best["contract"]
    cands = []
    for c2 in chain:
        if (not c2["is_call"] or c2["strike"] <= c1["strike"] or c2["expiry_j"] != c1["expiry_j"]
                or not _liquid(c2, P)):
            continue
        debit = c1["ask"] - c2["bid"]
        width = c2["strike"] - c1["strike"]
        if debit <= 0 or width - debit <= 0:
            continue
        be = c1["strike"] + debit
        T = c1["days"] / 365.0
        pp = _ncdf((math.log(c1["S"] / be) + (P["risk_free"] - 0.5 * c1["iv"] ** 2) * T) / (c1["iv"] * math.sqrt(T)))
        cands.append({"short": c2, "debit": debit, "max_profit": width - debit, "breakeven": be,
                      "rr": (width - debit) / debit, "p_profit": pp,
                      "breakeven_pct": (be / c1["S"] - 1) * 100})
    if not cands:
        return None
    # ترجیح: نسبت سود/ضرر بالا ولی با احتمال سود معقول
    return max(cands, key=lambda x: x["rr"] * min(x["p_profit"], 0.6))


def covered_call(chain, P):
    """برای دارنده‌ی سهم: فروش کال OTM با دلتا ~۰٫۲–۰٫۳۵ و ۱۵ تا ۶۰ روز."""
    best = None
    for c in chain:
        if not c["is_call"] or not _liquid(c, P) or not c["greeks"]:
            continue
        if not (15 <= c["days"] <= 60) or c["strike"] < c["S"] or not (0.15 <= c["greeks"]["delta"] <= 0.35):
            continue
        comm = P["commission_pct"] / 100.0
        prem = c["bid"] * (1 - comm)
        y = prem / c["S"] * 100
        cand = {"contract": c, "premium": c["bid"], "yield_pct": y, "annual_pct": y * 365 / c["days"],
                "cushion_pct": c["bid"] / c["S"] * 100,
                "cap_pct": (c["strike"] - c["S"] + c["bid"]) / c["S"] * 100}
        if best is None or cand["annual_pct"] > best["annual_pct"]:
            best = cand
    return best


def protective_put(chain, P):
    """برای دارنده‌ی سهم: پوت با کف حدود ۹۵–۱۰۰٪ قیمت و ۱۵ تا ۶۰ روز. اگر پوت در داده نیست None."""
    best = None
    for c in chain:
        if c["is_call"] or not (c["ask"] and c["spread_pct"] is not None) or c["spread_pct"] > P["max_spread_pct"]:
            continue
        if not (15 <= c["days"] <= 60) or (c["volume"] or 0) < P["min_volume"]:
            continue
        floor = c["strike"] / c["S"]
        if not (0.90 <= floor <= 1.02):
            continue
        cost = c["ask"] / c["S"] * 100
        worst = (c["S"] - c["strike"] + c["ask"]) / c["S"] * 100
        cand = {"contract": c, "cost_pct": cost, "worst_loss_pct": worst, "floor_pct": floor * 100}
        key = worst + cost * 0.5        # ترکیبی از بدترین حالت و هزینه
        if best is None or key < best["_k"]:
            cand["_k"] = key
            best = cand
    return best


# ------------------------------------------------------------------
# تجمیع: یک امتیاز برای هر سهم پایه
# ------------------------------------------------------------------
def analyze(clean, params=None, horizon="mid"):
    P = dict(PARAMS)
    prof = {k: v for k, v in HORIZONS[horizon].items() if k not in ("label", "desc")}
    P.update(prof)
    if params:
        P.update(params)
    by_base = {}
    for c in clean:
        by_base.setdefault(c["base"], []).append(c)

    results = []
    for base, items in by_base.items():
        # زنجیره‌ها بر اساس سررسید
        by_exp = {}
        for c in items:
            if c["is_call"]:
                by_exp.setdefault(c["expiry_j"], []).append(c)
        evals = []
        for c in items:
            if c["is_call"]:
                evals.append(evaluate_call(c, by_exp.get(c["expiry_j"], []), P))
        if not evals:
            continue
        viable = [e for e in evals if e["card"]]
        n_calls = len(evals)
        res = {"base": base, "horizon": horizon, "n_calls": n_calls, "n_viable": len(viable), "all": evals,
               "has_puts": any(not c["is_call"] for c in items)}
        if not viable:
            # بیشترین دلیل رد را نشان بده
            reasons = {}
            for e in evals:
                for g in e["gates"]:
                    reasons[g] = reasons.get(g, 0) + 1
            top = sorted(reasons.items(), key=lambda kv: -kv[1])[:3]
            res.update({"score": 0.0, "verdict": "⛔ غیرقابل معامله", "best": None,
                        "why": "؛ ".join(f"{t} ({n} قرارداد)" for t, n in top)})
            results.append(res)
            continue
        best = max(viable, key=lambda e: e["score"])
        card = best["card"]
        if best["score"] >= P["buy_score"] and card["ev_pct"] >= P["buy_min_ev_pct"]:
            verdict = "🟢 خرید"
        elif best["score"] >= P["watch_score"]:
            verdict = "🟡 نظارت"
        else:
            verdict = "⚪ ضعیف"
        chain = by_exp.get(best["contract"]["expiry_j"], [])
        spread = bull_call_spread(best, chain, P)
        alt_pref = None
        if spread and (card["decay_pct"] > 8 or (best["parts"]["ارزش"][0] < 10)) and spread["rr"] >= 1.2:
            alt_pref = "اسپرد صعودی ممکن است بهتر باشد (فرسایش زمانی/IV بالاتر از همسایه‌ها)"
        res.update({
            "score": best["score"], "verdict": verdict, "best": best, "spread": spread,
            "spread_note": alt_pref,
            "covered_call": covered_call([c for c in items if c["is_call"]], P),
            "protective_put": protective_put(items, P),
        })
        results.append(res)

    results.sort(key=lambda r: (-r["score"], r["base"]))
    for i, r in enumerate(results, 1):
        r["rank"] = i
    return results


def analyze_all(clean, params=None):
    """
    سه دسته‌ی زمانی را حساب می‌کند و برای هر سهم یک «امتیاز کل» می‌سازد
    (= امتیاز بهترین دسته). خروجی:
      overall : لیست سهم‌ها مرتب‌شده   {base, score, best_h, by_h, verdict, best}
      per     : {"short": [...], "mid": [...], "long": [...]}
      picks   : بهترین انتخاب کلی و هر دسته (یا None اگر هیچ قرارداد قابل‌معامله‌ای نیست)
    """
    per = {h: analyze(clean, params, h) for h in HORIZONS}
    bases = {}
    for h, res in per.items():
        for r in res:
            bases.setdefault(r["base"], {})[h] = r
    overall = []
    for base, d in bases.items():
        best_h = max(d, key=lambda h: d[h]["score"])
        br = d[best_h]
        overall.append({"base": base, "score": br["score"], "best_h": best_h, "by_h": d,
                        "verdict": br["verdict"], "best": br.get("best"), "res": br,
                        "n_calls": br["n_calls"]})
    overall.sort(key=lambda r: (-r["score"], r["base"]))
    for i, r in enumerate(overall, 1):
        r["rank"] = i

    def top(lst):
        for r in lst:
            if r.get("best"):
                return r
        return None
    picks = {"overall": (lambda t: t["res"] if t else None)(top(overall))}
    for h in HORIZONS:
        picks[h] = top(per[h])
    return {"overall": overall, "per": per, "picks": picks}


def contract_colors(clean_all):
    """برای رنگ‌آمیزی جدول اصلی: symbol → green/yellow/orange/gray بر اساس بهترین امتیاز قرارداد در سه دسته."""
    P = PARAMS
    best = {}
    for h, res in clean_all["per"].items():
        for r in res:
            for e in r["all"]:
                if e["card"]:
                    best[e["symbol"]] = max(best.get(e["symbol"], 0), e["score"])
    col = {}
    for sym, sc in best.items():
        col[sym] = "green" if sc >= P["buy_score"] else "yellow" if sc >= P["watch_score"] else "orange"
    return col


# ------------------------------------------------------------------
# متن کارت
# ------------------------------------------------------------------
def render_card(res):
    L = []
    if not res.get("best"):
        L.append(f"سهم پایه: {res['base']}   —   {res['verdict']}")
        L.append(f"هیچ‌کدام از {res['n_calls']} قرارداد کال شرایط معامله را ندارد.")
        L.append(f"دلیل‌های اصلی: {res.get('why', '')}")
        return "\n".join(L)
    b, c, cd = res["best"], res["best"]["contract"], res["best"]["card"]
    exp = c["expiry_g"].isoformat() if c["expiry_g"] else "?"
    hz = HORIZONS.get(res.get("horizon", "mid"), {})
    L += [
        f"سهم پایه: {res['base']}   |   دسته: {hz.get('label', '')} ({hz.get('desc', '')})   |   امتیاز: {res['score']:.1f} / 100   |   {res['verdict']}",
        f"بهترین قرارداد: {c['symbol']}  ({c['name']})",
        f"سررسید: {c['expiry_j']}  (میلادی {exp})  —  {c['days']:.0f} روز مانده",
        "",
        "── کارت معامله: خرید کال ──",
        f"• ورود: سفارش محدود (Limit) با سقف قیمت {cd['entry_max']:,.0f}   (قیمت سهم الان {cd['S_now']:,.0f})",
        f"• سر به سری در سررسید: {cd['breakeven']:,.0f}  ({cd['breakeven_pct']:+.2f}٪ از قیمت سهم)",
        f"• افق نگهداری: حدود {cd['hold_days']:.0f} روز؛ حداکثر تا {cd['exit_by']} (یا {cd['exit_before']} روز مانده به سررسید)",
        f"• هدف: سهم پایه ≈ {cd['S_target']:,.0f}  ⇒ قیمت آپشن ≈ {cd['target_price']:,.0f}  ({cd['target_pct']:+.0f}٪ خالص)",
        f"• حد ضرر: سهم پایه ≈ {cd['S_stop']:,.0f}  ⇒ قیمت آپشن ≈ {cd['stop_price']:,.0f}  ({cd['stop_pct']:+.0f}٪ خالص)",
        f"• نسبت ریسک/بازده سناریو: 1 به {cd['rr']:.2f}   |   بازده مورد انتظار خالص: {cd['ev_pct']:+.1f}٪",
        f"• ضرر در حد ضرر برای هر قرارداد: {cd['stop_loss_per_contract']:,.0f} ریال   |   بیشترین ضرر ممکن (کل پریمیوم): {cd['max_loss_per_contract']:,.0f} ریال",
        f"• IV بازار: {cd['iv_pct']:.0f}٪   |   دلتا: {cd['delta']:.2f}   |   احتمال سود در سررسید: {cd['p_profit_expiry'] * 100:.0f}٪",
        ("• ارزش‌گذاری: قیمت منصفانه ≈ {:,.0f} (بر اساس IV استرایک‌های همسایه) ⇒ قیمت فعلی {:+.1f}٪ نسبت به آن → {}"
         .format(cd["fair_price"], cd["valuation_pct"], cd["valuation_label"])
         if cd.get("fair_price") else "• ارزش‌گذاری: برای این قرارداد همسایه‌ی قابل‌اتکا نیست (خنثی)"),
        "",
        "── تفکیک امتیاز ──",
    ]
    for k, (s, mx) in b["parts"].items():
        L.append(f"• {k}: {s} از {mx}")
    L += ["", "── دلیل‌ها ──"] + [f"• {x}" for x in b["reasons"]]
    if b["warnings"]:
        L += ["", "── هشدارها ──"] + [f"⚠ {w}" for w in b["warnings"]]

    sp = res.get("spread")
    if sp:
        s2 = sp["short"]
        L += ["", "── جایگزین: اسپرد صعودی (خرید این کال + فروش کال بالاتر) ──",
              f"• فروش {s2['symbol']} (اعمال {s2['strike']:,.0f}) به قیمت {s2['bid']:,.0f}",
              f"• هزینه‌ی خالص (Debit): {sp['debit']:,.0f}   |   بیشترین سود: {sp['max_profit']:,.0f}   |   نسبت سود/ضرر: {sp['rr']:.2f}",
              f"• سر به سری: {sp['breakeven']:,.0f} ({sp['breakeven_pct']:+.2f}٪)   |   احتمال سود در سررسید: {sp['p_profit'] * 100:.0f}٪",
              "• توجه: پای فروش نیازمند وجه تضمین نزد کارگزار است."]
        if res.get("spread_note"):
            L.append(f"• {res['spread_note']}")

    cc, pp = res.get("covered_call"), res.get("protective_put")
    if cc or pp or not res.get("has_puts"):
        L += ["", "── اگر همین سهم پایه را داری ──"]
        if cc:
            k = cc["contract"]
            L.append(f"• کاورد کال: فروش {k['symbol']} (اعمال {k['strike']:,.0f}، {k['days']:.0f} روز) به {cc['premium']:,.0f} "
                     f"⇒ درآمد {cc['yield_pct']:.1f}٪ (سالانه ≈ {cc['annual_pct']:.0f}٪)؛ سقف سود {cc['cap_pct']:.1f}٪")
        else:
            L.append("• کاورد کال مناسب (دلتا ۰٫۱۵–۰٫۳۵، ۱۵–۶۰ روز، نقدشونده) پیدا نشد.")
        if pp:
            k = pp["contract"]
            L.append(f"• پوت محافظ: خرید {k['symbol']} (اعمال {k['strike']:,.0f}) ⇒ هزینه {pp['cost_pct']:.1f}٪ از سهم؛ "
                     f"بیشترین ضرر ≈ {pp['worst_loss_pct']:.1f}٪")
        elif not res.get("has_puts"):
            L.append("• پوت محافظ: در داده‌ی دریافتی قرارداد فروش برای این سهم نیست.")
        else:
            L.append("• پوت محافظ مناسب (کف ۹۰–۱۰۲٪، نقدشونده) پیدا نشد.")
    L += ["", "یادآوری: امتیاز یک رتبه‌بندی شفاف بر اساس هزینه، ارزش و ساختار قرارداد است و هنوز با نتایج واقعی کالیبره نشده؛",
          "اعتبار آن را با پرتفوی کاغذی (دکمه‌ی خرید فرضی) بسنج."]
    return "\n".join(L)
