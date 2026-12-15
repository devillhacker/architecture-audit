#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
option_data.py  —  لایه‌ی داده‌ی Option Sentinel (بدون سلنیوم)

منبع: BrsApi  (https://Api.BrsApi.ir/Tsetmc/Option.php)

کارهایی که این ماژول می‌کند:
  1. دریافت داده با requests (timeout + retry) و اعتبارسنجی ساختار
  2. پارس عددهای ایرانی (منفیِ آخر عدد مثل "13.75-"، ارقام فارسی، ویرگول)
  3. تبدیل تاریخ شمسی سررسید به میلادی
  4. محاسبه‌ی مقادیر مشتق: اسپرد، ارزش ذاتی/زمانی، سر به سری،
     قدرت خریدار حقیقی، IV و یونانی‌ها (بلک‌شولز)
  5. تحویل ردیف‌ها با «کلیدهای فارسی قدیمی» تا بقیه‌ی برنامه بدون تغییر کار کند

کلید API هرگز داخل کد نیست. به ترتیب از این‌ها خوانده می‌شود:
  - متغیر محیطی BRSAPI_KEY
  - فایل brsapi_key.txt کنار برنامه
"""

import json
import math
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

import requests

API_URL = "https://Api.BrsApi.ir/Tsetmc/Option.php"
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))   # ایران ساعت تابستانی ندارد

# نرخ بدون ریسک سالانه (تقریبی؛ مطابق شرایط روز تنظیم شود)
DEFAULT_RISK_FREE = 0.30
# اگر داده‌ی یک ردیف قدیمی‌تر از این (ثانیه) باشد «کهنه» علامت می‌خورد
STALE_AFTER_SEC = 15 * 60
# ساعت بازار (تقریبی و قابل تنظیم): شنبه تا چهارشنبه، ۰۹:۰۰ تا ۱۲:۴۵ به وقت تهران
MARKET_DAYS = (5, 6, 0, 1, 2)          # weekday پایتون: Sat=5, Sun=6, Mon=0, Tue=1, Wed=2
MARKET_OPEN, MARKET_CLOSE = (9, 0), (12, 45)


def market_is_open(now=None):
    now = now or datetime.now(TEHRAN_TZ)
    hm = (now.hour, now.minute)
    return now.weekday() in MARKET_DAYS and MARKET_OPEN <= hm <= MARKET_CLOSE

REQUIRED_FIELDS = ("l18", "base_l18", "type", "date_end", "day_remain",
                   "price_strike", "base_pl", "pl", "tvol")


# ------------------------------------------------------------------
# کلید و دریافت
# ------------------------------------------------------------------
def load_api_key():
    key = os.environ.get("BRSAPI_KEY", "").strip()
    if key:
        return key
    base = os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__))
    for path in (os.path.join(base, "brsapi_key.txt"), os.path.join(os.getcwd(), "brsapi_key.txt")):
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                key = f.read().strip()
            if key:
                return key
    raise RuntimeError(
        "کلید API پیدا نشد. یکی از این دو کار را بکن:\n"
        "۱) فایلی به نام brsapi_key.txt کنار برنامه بساز و فقط کلید را داخلش بنویس\n"
        "۲) متغیر محیطی BRSAPI_KEY را تنظیم کن")


def fetch_raw(api_key=None, retries=3, timeout=30):
    """JSON خام را برمی‌گرداند. خطاها پیام فارسی و مشخص دارند."""
    api_key = api_key or load_api_key()
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(API_URL, params={"key": api_key}, timeout=timeout,
                             headers={"User-Agent": "OptionSentinel/4.0"})
            if r.status_code != 200:
                raise RuntimeError(f"کد پاسخ سرور {r.status_code}: {r.text[:200]}")
            data = r.json()
            if isinstance(data, dict):          # معمولاً یعنی پیام خطا (کلید نامعتبر، محدودیت و...)
                raise RuntimeError(f"سرور به‌جای لیست قراردادها این را برگرداند: {str(data)[:300]}")
            if not isinstance(data, list) or not data:
                raise RuntimeError("پاسخ خالی یا نامعتبر است")
            return data
        except Exception as e:                  # noqa: BLE001
            last_err = e
            if attempt < retries:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"دریافت داده از BrsApi ناموفق بود ({retries} تلاش): {last_err}")


# ------------------------------------------------------------------
# ابزارهای پارس
# ------------------------------------------------------------------
_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬،−", "01234567890123456789.,,-")


def num(v, default=None):
    """
    عدد را امن می‌خواند.  داده‌ی نامعتبر = default (نه صفر!)
    پشتیبانی: 13.75-  ،  (5.2)  ،  ۱٬۲۳۴  ،  1,234  ،  '-'
    """
    if v is None or isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and math.isnan(v)) else float(v)
    s = str(v).translate(_FA_DIGITS).replace(",", "").replace("%", "").strip()
    if s in ("", "-", "--", "—", "null", "None"):
        return default
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    try:
        x = float(s)
    except ValueError:
        return default
    return -x if neg else x


def jalali_to_gregorian(jy, jm, jd):
    jy += 1595
    days = (-355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
            + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186))
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    months = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > months[gm]:
        gd -= months[gm]
        gm += 1
    return gy, gm, gd


def parse_jalali(s):
    """'1405-09-25' یا '1405/09/25' → date میلادی یا None"""
    try:
        parts = str(s).translate(_FA_DIGITS).replace("/", "-").split("-")
        y, m, d = (int(p) for p in parts[:3])
        return date(*jalali_to_gregorian(y, m, d))
    except Exception:                           # noqa: BLE001
        return None


def age_seconds(hhmmss, now=None):
    """سن داده نسبت به الان (ساعت تهران). اگر امروز نبود/نامعتبر بود None."""
    try:
        now = now or datetime.now(TEHRAN_TZ)
        h, m, s = (int(x) for x in str(hhmmss).split(":"))
        t = now.replace(hour=h, minute=m, second=s, microsecond=0)
        diff = (now - t).total_seconds()
        return diff if diff >= 0 else None
    except Exception:                           # noqa: BLE001
        return None


# ------------------------------------------------------------------
# بلک‌شولز (اروپایی، بدون سود نقدی)
# ------------------------------------------------------------------
def _ncdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _npdf(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def bs_price(S, K, T, r, sigma, is_call):
    if T <= 0 or sigma <= 0:
        return max(S - K, 0.0) if is_call else max(K - S, 0.0)
    sq = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / sq
    d2 = d1 - sq
    disc = math.exp(-r * T)
    if is_call:
        return S * _ncdf(d1) - K * disc * _ncdf(d2)
    return K * disc * _ncdf(-d2) - S * _ncdf(-d1)


def implied_vol(price, S, K, T, r, is_call):
    """IV سالانه با bisection. اگر قیمت زیر ارزش ذاتیِ تنزیل‌شده باشد → None (نه عدد جعلی)."""
    if price is None or price <= 0 or S <= 0 or K <= 0 or T <= 0:
        return None
    lo, hi = 1e-4, 8.0
    if price < bs_price(S, K, T, r, lo, is_call) - 1e-9:
        return None
    if price > bs_price(S, K, T, r, hi, is_call):
        return None
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if bs_price(S, K, T, r, mid, is_call) > price:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def greeks(S, K, T, r, sigma, is_call):
    """دلتا، گاما، وگا (به‌ازای ۱٪ نوسان)، تتا (روزانه)، رو (به‌ازای ۱٪ نرخ)"""
    if T <= 0 or sigma is None or sigma <= 0:
        return None
    sq = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / sq
    d2 = d1 - sq
    disc = math.exp(-r * T)
    pdf = _npdf(d1)
    delta = _ncdf(d1) if is_call else _ncdf(d1) - 1.0
    gamma = pdf / (S * sq)
    vega = S * pdf * math.sqrt(T) / 100.0
    if is_call:
        theta = (-S * pdf * sigma / (2 * math.sqrt(T)) - r * K * disc * _ncdf(d2)) / 365.0
        rho = K * T * disc * _ncdf(d2) / 100.0
    else:
        theta = (-S * pdf * sigma / (2 * math.sqrt(T)) + r * K * disc * _ncdf(-d2)) / 365.0
        rho = -K * T * disc * _ncdf(-d2) / 100.0
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta": theta, "rho": rho}


# ------------------------------------------------------------------
# نرمال‌سازی یک قرارداد
# ------------------------------------------------------------------
def normalize(rec, r=DEFAULT_RISK_FREE, now=None):
    """
    یک رکورد خام API → دیکشنری انگلیسیِ تمیز + مشتق‌ها + پرچم‌های کیفیت.
    مقدار نامعلوم = None (هرگز صفر جعلی).
    """
    missing = [f for f in REQUIRED_FIELDS if rec.get(f) in (None, "")]
    if missing:
        return None, f"فیلدهای ضروری ناقص: {missing}"

    is_call = str(rec["type"]).lower().startswith("c")
    K = num(rec["price_strike"])
    S = num(rec["base_pl"])
    S_close = num(rec.get("base_pc"))
    S_yest = num(rec.get("base_py"))
    last = num(rec["pl"])
    days = num(rec["day_remain"])
    if not K or not S or K <= 0 or S <= 0 or days is None:
        return None, "قیمت اعمال/قیمت پایه/سررسید نامعتبر"

    bid, ask = num(rec.get("pd1")), num(rec.get("po1"))
    bid = bid if bid and bid > 0 else None
    ask = ask if ask and ask > 0 else None
    flags = []
    if bid is None or ask is None:
        flags.append("صف یک‌طرفه")
    elif bid > ask:
        flags.append("دفتر سفارش معیوب (bid>ask)")
        bid = ask = None

    mid = (bid + ask) / 2 if bid and ask else None
    spread_pct = (ask - bid) / ask * 100 if bid and ask else None
    ref_price = mid or last                     # قیمت مرجع برای IV
    intrinsic = max(S - K, 0.0) if is_call else max(K - S, 0.0)

    T = max(days, 0) / 365.0
    iv = implied_vol(ref_price, S, K, T, r, is_call) if ref_price else None
    g = greeks(S, K, T, r, iv, is_call) if iv else None
    fair = bs_price(S, K, T, r, iv, is_call) if iv else None

    # سر به سری با قیمت واقعیِ خرید (best ask)، نه آخرین معامله
    buy_price = ask if ask else None
    breakeven = (K + buy_price if is_call else K - buy_price) if buy_price else None
    be_pct = ((breakeven / S - 1) * 100 if is_call else (1 - breakeven / S) * 100) if breakeven else None

    # قدرت خریدار حقیقی = (میانگین حجم هر خریدار) / (میانگین حجم هر فروشنده)
    bi, bc = num(rec.get("Buy_I_Volume")), num(rec.get("Buy_CountI"))
    si, sc = num(rec.get("Sell_I_Volume")), num(rec.get("Sell_CountI"))
    buyer_power = None
    if bi and bc and si and sc and bc > 0 and sc > 0 and si > 0:
        buyer_power = (bi / bc) / (si / sc)

    if ref_price and ref_price < intrinsic * 0.995 and days > 0:
        flags.append("قیمت زیر ارزش ذاتی (قیمت پایه کهنه یا فرصت)")
    age = age_seconds(rec.get("time"), now)
    # «کهنه» فقط وقتی معنا دارد که بازار باز است (بعد از بسته شدن، آخرین داده‌ی روز طبیعی است)
    if age is not None and age > STALE_AFTER_SEC and market_is_open(now):
        flags.append(f"داده کهنه ({int(age // 60)} دقیقه)")

    d = {
        "symbol": rec["l18"], "name": rec.get("l30"), "base": rec["base_l18"],
        "is_call": is_call, "strike": K, "days": days,
        "expiry_g": parse_jalali(rec["date_end"]), "expiry_j": rec["date_end"],
        "size": num(rec.get("size_contract"), 1), "open_interest": num(rec.get("interest_open")),
        "S": S, "S_close": S_close, "S_yest": S_yest,
        "S_chg_pct": num(rec.get("base_plp")), "S_close_pct": num(rec.get("base_pcp")),
        "S_last_vs_close_pct": ((S - S_close) / S_close * 100) if S_close else None,
        "last": last, "last_pct": num(rec.get("plp")), "close": num(rec.get("pc")),
        "high": num(rec.get("pmax")), "low": num(rec.get("pmin")),
        "volume": num(rec.get("tvol")), "value": num(rec.get("tval")), "trades": num(rec.get("tno")),
        "bid": bid, "ask": ask, "mid": mid, "spread_pct": spread_pct,
        "book": {
            "bids": [(num(rec.get(f"pd{i}")), num(rec.get(f"qd{i}"))) for i in range(1, 6)],
            "asks": [(num(rec.get(f"po{i}")), num(rec.get(f"qo{i}"))) for i in range(1, 6)],
        },
        "intrinsic": intrinsic, "time_value": (ref_price - intrinsic) if ref_price else None,
        "breakeven": breakeven, "breakeven_pct": be_pct,
        "iv": iv, "bs_price": fair,
        "bs_dist_pct": ((ask / fair - 1) * 100) if (ask and fair and fair > 0) else None,
        "greeks": g, "buyer_power": buyer_power,
        "leverage": (g["delta"] * S / ref_price) if (g and ref_price) else None,
        "time": rec.get("time"), "age_sec": age, "flags": flags,
    }
    return d, None


# ------------------------------------------------------------------
# تبدیل به کلیدهای فارسی قدیمی (سازگاری با بقیه‌ی برنامه)
# ------------------------------------------------------------------
def _fmt(x):
    return "-" if x is None else x


def to_legacy_row(d):
    """
    مقدارهای نامعلوم به‌صورت '-' می‌آیند؛ safe_float قدیمی آن را ۰ می‌کند
    (رفتار قبلی برنامه). امتیازدهی جدید باید None را مستقیم از normalize بگیرد.
    نکته: تعریف «حباب» و «سر به سری» این‌جا تعریف خودِ ماست و ممکن است با
    مقدار سایت tradersarena کمی فرق کند.
    """
    g = d["greeks"] or {}
    S, ask, last, K = d["S"], d["ask"], d["last"], d["strike"]
    bubble = ((ask - d["intrinsic"]) / S * 100) if ask else None
    return {
        "نماد": d["symbol"],
        "نوع قرارداد": "اختیار خرید" if d["is_call"] else "اختیار فروش",
        "سهم پایه": d["base"],
        "وضعیت قرارداد": "-",
        "حجم": _fmt(d["volume"]), "ارزش": _fmt(d["value"]),
        "قیمت اعمال": K, "قیمت سهم پایه": S,
        "% تغییر قیمت سهم پایه": _fmt(d["S_chg_pct"]),
        "% اختلاف آخرین و پایانی سهم پایه": _fmt(d["S_last_vs_close_pct"]),
        "قیمت سر به سری": _fmt(d["breakeven"]), "درصد سر به سری": _fmt(d["breakeven_pct"]),
        "تقاضا": _fmt(d["bid"]), "عرضه": _fmt(d["ask"]),
        "آخرین": _fmt(last), "%آخرین": _fmt(d["last_pct"]),
        "بیشترین": _fmt(d["high"]), "کمترین": _fmt(d["low"]), "نوسان": "-",
        "سررسید": d["expiry_j"], "فاصله تا سررسید": d["days"],
        "اندازه قرارداد": d["size"], "موقعیت های باز": _fmt(d["open_interest"]),
        "حباب فروش بر پایه بهترین تقاضا": "-", "حباب پریمیوم": "-",
        "حباب خرید بر پایه بهترین عرضه": _fmt(bubble),
        "بلک شولز": _fmt(d["bs_price"]), "فاصله تا بلک شولز": _fmt(d["bs_dist_pct"]),
        "دلتا": _fmt(g.get("delta")), "گاما": _fmt(g.get("gamma")), "وگا": _fmt(g.get("vega")),
        "تتا": _fmt(g.get("theta")), "رو": _fmt(g.get("rho")),
        "نوسان پذیری ضمنی": _fmt(d["iv"] * 100 if d["iv"] else None),
        "نوسان پذیری": "-",          # نیازمند تاریخچه‌ی قیمت سهم پایه (مرحله‌ی بعد)
        "اهرم": _fmt(d["leverage"]),
        "ارزش ذاتی": d["intrinsic"], "ارزش زمانی": _fmt(d["time_value"]),
        "کاورد کال": "-", "بتای سهم پایه": "-", "ضریب همبستگی": "-",
        "قدرت خرید": _fmt(d["buyer_power"]),
    }


RAW_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "options_raw_cache.json")
LAST = {"clean": [], "ts": None}          # آخرین نتیجه‌ی نرمال‌شده در حافظه


def get_clean(r=DEFAULT_RISK_FREE, max_age_hours=12):
    """
    لیست تمیز آخرین داده برای موتور امتیازدهی.
    اگر در حافظه نبود از فایل خام کش می‌خواند. خروجی: (clean, ts) یا ([], None)
    """
    if LAST["clean"]:
        return LAST["clean"], LAST["ts"]
    try:
        if os.path.isfile(RAW_CACHE_FILE):
            ts = datetime.fromtimestamp(os.path.getmtime(RAW_CACHE_FILE))
            if (datetime.now() - ts).total_seconds() <= max_age_hours * 3600:
                with open(RAW_CACHE_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                clean = [d for d, _ in (normalize(x, r=r) for x in raw) if d]
                LAST["clean"], LAST["ts"] = clean, ts
                return clean, ts
    except Exception:                       # noqa: BLE001
        pass
    return [], None


def load_options(api_key=None, r=DEFAULT_RISK_FREE, raw=None):
    """
    خروجی: (rows_legacy, clean, report)
      rows_legacy : لیست دیکشنری با کلیدهای فارسی برای رابط فعلی
      clean       : لیست دیکشنری‌های تمیز انگلیسی برای موتور امتیازدهی جدید
      report      : آمار کیفیت (چند ردیف رد شد و چرا)
    """
    fresh = raw is None
    raw = raw if raw is not None else fetch_raw(api_key)
    clean, rows, rejected = [], [], []
    for rec in raw:
        d, err = normalize(rec, r=r)
        if d is None:
            rejected.append((rec.get("l18", "?"), err))
            continue
        clean.append(d)
        rows.append(to_legacy_row(d))
    LAST["clean"], LAST["ts"] = clean, datetime.now()
    if fresh:
        try:
            with open(RAW_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(raw, f, ensure_ascii=False)
        except Exception:                   # noqa: BLE001
            pass
    report = {
        "total": len(raw), "ok": len(clean), "rejected": rejected,
        "with_flags": sum(1 for d in clean if d["flags"]),
        "no_iv": sum(1 for d in clean if d["iv"] is None),
    }
    return rows, clean, report


# ------------------------------------------------------------------
# اجرای مستقیم: تست روی فایل نمونه یا دیتای زنده
#   python option_data.py --sample option_sample.json
#   python option_data.py --live
# ------------------------------------------------------------------
if __name__ == "__main__":
    if "--live" in sys.argv:
        raw = fetch_raw()
    else:
        path = sys.argv[sys.argv.index("--sample") + 1] if "--sample" in sys.argv else "option_sample.json"
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    rows, clean, rep = load_options(raw=raw)
    print(f"کل: {rep['total']} | سالم: {rep['ok']} | ردشده: {len(rep['rejected'])} "
          f"| دارای پرچم: {rep['with_flags']} | بدون IV: {rep['no_iv']}")
    for sym, why in rep["rejected"][:10]:
        print("  رد:", sym, why)
    for d in clean[:8]:
        g = d["greeks"] or {}
        print("-" * 70)
        print(f"{d['symbol']}  {'CALL' if d['is_call'] else 'PUT'}  K={d['strike']:,.0f}  "
              f"S={d['S']:,.0f}  {d['days']:.0f}روز  سررسید میلادی={d['expiry_g']}")
        print(f"  bid/ask={d['bid']}/{d['ask']}  اسپرد={d['spread_pct'] and round(d['spread_pct'], 2)}%  "
              f"ارزش ذاتی={d['intrinsic']:,.0f}  ارزش زمانی={d['time_value'] and round(d['time_value'])}")
        print(f"  سر به سری={d['breakeven_pct'] and round(d['breakeven_pct'], 2)}%  "
              f"IV={d['iv'] and round(d['iv'] * 100, 1)}%  دلتا={g.get('delta') and round(g['delta'], 3)}  "
              f"قدرت خریدار حقیقی={d['buyer_power'] and round(d['buyer_power'], 2)}")
        if d["flags"]:
            print("  ⚠", " | ".join(d["flags"]))
