#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ai_analyst.py — دکمه‌ی «🤖 تحلیل هوشمند»

یک مشاور هوش مصنوعی که خروجی موتور امتیازدهی را نقد می‌کند و چک‌لیست پیش از ورود می‌دهد.
  • فقط «نظر مشورتی» است؛ در امتیاز و توصیه‌ی برنامه هیچ اثری ندارد.
  • داده‌ی زنده‌ی بازار را خود برنامه (از BrsApi) می‌دهد؛ مدل خودش اینترنت نمی‌گردد
    و نباید قیمت یا خبری از خودش بسازد (در دستورش ممنوع شده، ولی تضمین کامل نیست).

ارائه‌دهنده‌ها (همه با رابط سازگار با OpenAI):
  ollama      روی کامپیوتر خودت، رایگان و بدون محدودیت کشور (پیشنهاد اول)
  openrouter  ابری؛ مدل‌های رایگان با پسوند :free (محدودیت تعداد دارند)
  gemini      ابری؛ سطح رایگان دارد ولی بسته به کشور ممکن است در دسترس نباشد
  groq        ابری؛ بعضی کشورها از جمله ایران را مسدود کرده
  custom      هر سرویس دیگر با آدرس دلخواه

تنظیمات: فایل ai_config.json کنار برنامه. کلید API (اگر لازم بود): فایل ai_key.txt یا متغیر AI_API_KEY.
"""

import json
import os
import sys

import requests

_HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(_HERE, "ai_config.json")
KEY_FILE = os.path.join(_HERE, "ai_key.txt")

PROVIDERS = {
    "ollama": {"base_url": "http://localhost:11434/v1", "needs_key": False},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "needs_key": True},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "needs_key": True},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "needs_key": True},
    "custom": {"base_url": "", "needs_key": True},
}

DEFAULT_CONFIG = {
    "_راهنما": "provider را از ollama/openrouter/gemini/groq/custom انتخاب کن. model خالی = انتخاب خودکار (برای ollama و openrouter).",
    "provider": "ollama",
    "model": "",
    "base_url": "",
    "temperature": 0.2,
    "max_tokens": 1200,
    "timeout": 180,
}

SYSTEM_PROMPT = (
    "You are a cautious options risk analyst for the Iranian stock-options market (Tehran Stock Exchange / Iran Fara Bourse). "
    "You receive the structured output of a deterministic scoring engine for ONE underlying and its best contract. "
    "Write the answer in simple, natural Persian (Farsi), under 350 words, with exactly these sections:\n"
    "1) خلاصه — what the engine says, in 2-3 sentences.\n"
    "2) نقاط قوت — only strengths supported by the numbers given.\n"
    "3) ریسک‌ها و چیزی که می‌تواند این سناریو را باطل کند — concrete, using the numbers (spread, time decay, breakeven distance, liquidity, expected return).\n"
    "4) چک‌لیست پیش از ورود — things the trader must verify manually because you cannot see them: Codal announcements "
    "(dividend, capital increase, general meeting), market index trend, the underlying's order-book queue, trading halts, "
    "exact bid/ask depth right now.\n"
    "5) نظر نهایی — exactly one of: «موافق» / «با احتیاط» / «مخالف», with a one-sentence reason based ONLY on the data.\n"
    "STRICT RULES: Never invent prices, news, dates, or statistics that are not in the data. If something is unknown, say it is unknown. "
    "Do not promise profit; expected return after costs is usually slightly negative for long options, and you must not hide that. "
    "You are not a financial advisor; do not give certainty. Your opinion does not change the engine's score."
)


# ------------------------------------------------------------------
# تنظیمات
# ------------------------------------------------------------------
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:                      # noqa: BLE001
            raise RuntimeError(f"فایل ai_config.json خراب است ({e}). آن را پاک کن تا نسخه‌ی پیش‌فرض ساخته شود.")
    else:
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        except Exception:                           # noqa: BLE001
            pass
    return cfg


def _api_key():
    k = os.environ.get("AI_API_KEY", "").strip()
    if k:
        return k
    if os.path.isfile(KEY_FILE):
        with open(KEY_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def _base_url(cfg):
    url = (cfg.get("base_url") or "").strip() or PROVIDERS.get(cfg["provider"], {}).get("base_url", "")
    if not url:
        raise RuntimeError("آدرس سرویس (base_url) در ai_config.json خالی است.")
    return url.rstrip("/")


def _pick_model(cfg, base, headers):
    """اگر model خالی بود: ollama → اولین مدل نصب‌شده؛ openrouter → اولین مدل رایگان."""
    if cfg.get("model"):
        return cfg["model"]
    prov = cfg["provider"]
    try:
        if prov == "ollama":
            r = requests.get(base.replace("/v1", "") + "/api/tags", timeout=10)
            models = [m["name"] for m in r.json().get("models", [])]
            if models:
                return models[0]
            raise RuntimeError("هیچ مدلی در Ollama نصب نیست. در ترمینال یک مدل بگیر: ollama pull <نام مدل> "
                               "(با «ollama list» نصب‌شده‌ها را ببین).")
        if prov == "openrouter":
            r = requests.get(base + "/models", headers=headers, timeout=20)
            free = [m["id"] for m in r.json().get("data", []) if str(m.get("id", "")).endswith(":free")]
            if free:
                return free[0]
    except requests.exceptions.ConnectionError:
        raise RuntimeError("به Ollama وصل نشد. برنامه‌ی Ollama را اجرا کن (ollama.com) و دوباره امتحان کن.")
    raise RuntimeError("نام مدل (model) را در ai_config.json بنویس. نام دقیق را از صفحه‌ی مدل‌های همان سرویس کپی کن.")


# ------------------------------------------------------------------
# ساخت پیام
# ------------------------------------------------------------------
def build_prompt(res, card_text):
    """res: نتیجه‌ی موتور برای یک سهم و یک دسته. card_text: متن کارت معامله."""
    b = res["best"]
    c, cd = b["contract"], b["card"]
    data = {
        "underlying": res["base"], "horizon": res.get("horizon"), "score_0_100": res["score"], "verdict": res["verdict"],
        "score_parts": {k: f"{v[0]}/{v[1]}" for k, v in b["parts"].items()},
        "contract": c["symbol"], "strike": c["strike"], "days_to_expiry": c["days"],
        "underlying_price": c["S"], "ask": c["ask"], "bid": c["bid"], "spread_pct": round(c["spread_pct"], 2),
        "volume": c["volume"], "open_interest": c["open_interest"],
        "iv_pct": round(cd["iv_pct"], 1), "delta": round(cd["delta"], 2),
        "breakeven": cd["breakeven"], "breakeven_pct": round(cd["breakeven_pct"], 2),
        "hold_days": cd["hold_days"], "time_decay_pct_over_hold": round(cd["decay_pct"], 1),
        "scenario_target_pct": round(cd["target_pct"], 1), "scenario_stop_pct": round(cd["stop_pct"], 1),
        "expected_return_net_pct": round(cd["ev_pct"], 1),
        "p_profit_at_expiry": round(cd["p_profit_expiry"], 2),
        "valuation_vs_neighbors": cd.get("valuation_label"), "valuation_pct": cd.get("valuation_pct"),
        "buyer_power_real": c.get("buyer_power"), "underlying_change_pct": c.get("S_chg_pct"),
        "warnings": b.get("warnings", []),
        "n_viable_contracts_for_underlying": res.get("n_viable"),
    }
    return ("Engine output (JSON):\n" + json.dumps(data, ensure_ascii=False, default=str, indent=1)
            + "\n\nTrade card (Persian text from the app):\n" + card_text)


# ------------------------------------------------------------------
# فراخوانی
# ------------------------------------------------------------------
def ask(prompt, system=SYSTEM_PROMPT):
    cfg = load_config()
    prov = cfg["provider"]
    if prov not in PROVIDERS:
        raise RuntimeError(f"provider نامعتبر: {prov}. یکی از {', '.join(PROVIDERS)} را بنویس.")
    base = _base_url(cfg)
    key = _api_key()
    if PROVIDERS[prov]["needs_key"] and not key:
        raise RuntimeError(f"برای {prov} کلید API لازم است. آن را در فایل ai_key.txt (کنار برنامه) بنویس.")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    model = _pick_model(cfg, base, headers)
    payload = {
        "model": model, "temperature": cfg["temperature"], "max_tokens": cfg["max_tokens"],
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    try:
        r = requests.post(base + "/chat/completions", headers=headers, json=payload, timeout=cfg["timeout"])
    except requests.exceptions.ConnectionError:
        if prov == "ollama":
            raise RuntimeError("به Ollama وصل نشد. برنامه‌ی Ollama را اجرا کن و دوباره امتحان کن.")
        raise RuntimeError("اتصال به سرویس برقرار نشد. اینترنت/VPN را بررسی کن (بعضی سرویس‌ها بعضی کشورها را مسدود می‌کنند).")
    except requests.exceptions.Timeout:
        raise RuntimeError("پاسخ دیر آمد (timeout). مدل محلی روی سیستم ضعیف کند است؛ مدل کوچک‌تر انتخاب کن یا timeout را زیاد کن.")

    if r.status_code in (401, 403):
        raise RuntimeError("دسترسی رد شد (۴۰۱/۴۰۳): کلید نامعتبر است یا کشور/IP تو توسط سرویس مسدود شده.")
    if r.status_code == 404:
        raise RuntimeError(f"یافت نشد (۴۰۴): نام مدل «{model}» یا آدرس نادرست است، یا IP تو مسدود شده.")
    if r.status_code == 429:
        raise RuntimeError("سقف استفاده‌ی رایگان پر شده (۴۲۹). چند دقیقه بعد دوباره امتحان کن یا مدل/سرویس دیگری بگذار.")
    if r.status_code >= 400:
        raise RuntimeError(f"خطای سرویس {r.status_code}: {r.text[:300]}")
    try:
        text = r.json()["choices"][0]["message"]["content"]
    except Exception:                               # noqa: BLE001
        raise RuntimeError(f"پاسخ نامعتبر از سرویس: {r.text[:300]}")
    text = (text or "").strip()
    if not text:
        raise RuntimeError("مدل پاسخ خالی داد. دوباره امتحان کن.")
    return f"[{prov} · {model}]\n\n{text}"


if __name__ == "__main__":
    # تست سریع اتصال:  python ai_analyst.py
    try:
        print(ask("Say OK in Persian, one short sentence."))
    except Exception as e:                          # noqa: BLE001
        print("خطا:", e)
        sys.exit(1)
