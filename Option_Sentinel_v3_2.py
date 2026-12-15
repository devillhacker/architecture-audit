#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import time
import csv
import json
import os
import threading
import re
import subprocess
import warnings
from datetime import datetime, timedelta
from collections import deque
import math
import random

# نادیده گرفتن هشدارهای DeprecationWarning
warnings.filterwarnings("ignore", category=DeprecationWarning)

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *

# پوشه‌ی برنامه را به مسیر جستجوی ماژول‌ها اضافه می‌کنیم (option_data.py و unified_engine.py)
_BASE_DIR = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) \
    else os.path.dirname(os.path.abspath(__file__))
for _p in (_BASE_DIR, os.getcwd()):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _import_local(name):
    """
    ماژول محلی (option_data / unified_engine) را می‌آورد؛ حتی اگر اسم فایل موقع دانلود عوض شده باشد
    (مثلاً «option data.py»، «option_data (1).py»، «Option_Data.py»).
    """
    import importlib
    import importlib.util
    import glob
    if name in sys.modules:
        return sys.modules[name]
    if name == "unified_engine":
        _import_local("option_data")          # unified_engine به option_data وابسته است
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError:
        pass
    key = name.replace("_", "").lower()
    tried = []
    for folder in dict.fromkeys((_BASE_DIR, os.getcwd())):
        for path in sorted(glob.glob(os.path.join(folder, "*.py"))):
            base = os.path.splitext(os.path.basename(path))[0]
            norm = "".join(ch for ch in base.lower() if ch.isalnum())
            tried.append(os.path.basename(path))
            if norm == key or (norm.startswith(key) and norm[len(key):].isdigit()):
                spec = importlib.util.spec_from_file_location(name, path)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[name] = mod
                spec.loader.exec_module(mod)
                return mod
    raise ModuleNotFoundError(
        f"فایل {name}.py پیدا نشد.\nپوشه‌ی برنامه: {_BASE_DIR}\n"
        f"فایل‌های پایتون این پوشه: {', '.join(sorted(set(tried))) or '(هیچ)'}\n"
        f"فایل را با نام دقیق {name}.py (زیرخط، بدون فاصله) کنار برنامه بگذار.")

# ===================================================================
# تنظیمات
# ===================================================================
CACHE_FILE = "options_cache.json"
VOLUME_DATA_FILE = "volumes_data.json"
FILTERS_FILE = "saved_filters.json"
ALERTS_FILE = "alerts.log"
ALERT_STATE_FILE = "alert_state.json"
SETTINGS_FILE = "app_settings.json"
CACHE_DURATION_MINUTES = 5

APP_NAME = "OPTION SENTINEL"
APP_VERSION = "4.0"
LOGO_FILE = "OPTION SENTINEL.png"
LOADING_FILE = "loadingimage.png"
AUTHOR = "سامان منتظری (Saman Montazeri)"

# ستون‌های اصلی
OPTIONS_COLUMNS = [
    "نماد", "نوع قرارداد", "سهم پایه", "وضعیت قرارداد", "حجم", "ارزش",
    "قیمت اعمال", "قیمت سهم پایه", "% تغییر قیمت سهم پایه",
    "% اختلاف آخرین و پایانی سهم پایه", "قیمت سر به سری", "درصد سر به سری",
    "تقاضا", "عرضه", "آخرین", "%آخرین", "بیشترین", "کمترین", "نوسان",
    "سررسید", "فاصله تا سررسید", "اندازه قرارداد", "موقعیت های باز",
    "حباب فروش بر پایه بهترین تقاضا", "حباب پریمیوم",
    "حباب خرید بر پایه بهترین عرضه", "بلک شولز", "فاصله تا بلک شولز",
    "دلتا", "گاما", "وگا", "تتا", "رو", "نوسان پذیری ضمنی",
    "نوسان پذیری", "اهرم", "ارزش ذاتی", "ارزش زمانی", "کاورد کال",
    "بتای سهم پایه", "ضریب همبستگی", "قدرت خرید"
]

# ستون‌های اضافی برای حجم
EXTRA_COLUMNS = [
    "میانگین حجم 3 روزه",
    "میانگین حجم 5 روزه",
    "میانگین حجم 7 روزه",
    "نسبت به میانگین 3 روزه",
    "نسبت به میانگین 5 روزه",
    "نسبت به میانگین 7 روزه"
]

ALL_COLUMNS = OPTIONS_COLUMNS + EXTRA_COLUMNS

# ===================================================================
# تنظیمات پیش‌فرض برنامه
# ===================================================================
DEFAULT_SETTINGS = {
    "theme": "light",  # light / dark
    "alert_rules": {
        "deepseek": {
            "enabled": True,
            "min_score": 70,
            "color": "green"
        },
        "grok": {
            "enabled": True,
            "min_score": 70,
            "color": "purple"
        },
        "pgpt": {
            "enabled": True,
            "min_score": 70,
            "color": "green"
        },
        "combined": {
            "enabled": True,
            "deepseek_min": 80,
            "grok_min": 50,
            "pgpt_min": 70,
            "color": "gold"
        },
        "early_buy": {
            "enabled": True,
            "min_score": 80,
            "color": "bright_green"
        },
        "starting": {
            "enabled": True,
            "min_score": 65,
            "color": "orange"
        },
        "claude": {
            "enabled": True,
            "min_score": 75,
            "color": "teal"
        }
    },
    "alert_sounds": {
        "deepseek": True,
        "grok": True,
        "pgpt": True,
        "combined": True,
        "early_buy": True,
        "starting": True,
        "claude": True
    },
    "claude_params": {},
    "paper_params": {},
    "alert_dismiss_buttons": {
        "show_dismiss_forever": True,
        "show_paper_buy": True,
        "show_buy_quick": True,
        "show_close": True
    },
    "alert_timeout": 120,  # seconds
    "alert_cooldown": 300,  # seconds between same symbol alerts
    "show_score_in_tooltip": True,
    "auto_refresh_interval": 300,  # seconds
    "volume_refresh_on_start": True
}


# ===================================================================
# مدیریت تنظیمات برنامه
# ===================================================================
class SettingsManager:
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance
    
    def __init__(self):
        self.settings = {}
        self._load()
    
    def _load(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    self.settings = json.load(f)
                    # پر کردن تنظیمات پیش‌فرض برای موارد جدید
                    self._merge_defaults()
            else:
                self.settings = DEFAULT_SETTINGS.copy()
                self._save()
        except:
            self.settings = DEFAULT_SETTINGS.copy()
            self._save()
    
    def _merge_defaults(self):
        """ادغام تنظیمات پیش‌فرض با تنظیمات موجود"""
        changed = False
        
        # بررسی تنظیمات اصلی
        for key, value in DEFAULT_SETTINGS.items():
            if key not in self.settings:
                self.settings[key] = value
                changed = True
            elif isinstance(value, dict) and isinstance(self.settings.get(key), dict):
                # ادغام دیکشنری‌های تو در تو
                for sub_key, sub_value in value.items():
                    if sub_key not in self.settings[key]:
                        self.settings[key][sub_key] = sub_value
                        changed = True
        
        if changed:
            self._save()
    
    def _save(self):
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except:
            pass
    
    def get(self, key, default=None):
        return self.settings.get(key, default)
    
    def set(self, key, value):
        self.settings[key] = value
        self._save()
    
    def get_alert_rule(self, rule_name):
        """دریافت قانون هشدار مشخص"""
        rules = self.settings.get("alert_rules", {})
        return rules.get(rule_name, {})
    
    def is_alert_enabled(self, rule_name):
        rule = self.get_alert_rule(rule_name)
        return rule.get("enabled", True)
    
    def get_theme(self):
        return self.settings.get("theme", "light")
    
    def set_theme(self, theme):
        if theme in ["light", "dark"]:
            self.settings["theme"] = theme
            self._save()


# ===================================================================
# اسپلش اسکرین
# ===================================================================
class SplashScreen(QSplashScreen):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setWindowTitle("در حال بارگذاری...")
        
        if os.path.exists(LOADING_FILE):
            pixmap = QPixmap(LOADING_FILE)
            if not pixmap.isNull():
                if pixmap.width() > 600:
                    pixmap = pixmap.scaled(600, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.setPixmap(pixmap)
                self.setFixedSize(pixmap.size())
            else:
                self.setup_default_splash()
        else:
            self.setup_default_splash()
        
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())
        
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.close)
    
    def setup_default_splash(self):
        pixmap = QPixmap(500, 300)
        pixmap.fill(QColor("#1565C0"))
        painter = QPainter(pixmap)
        painter.setPen(QColor("white"))
        font = painter.font()
        font.setPointSize(24)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignCenter, f"{APP_NAME}\nدر حال بارگذاری...")
        painter.end()
        self.setPixmap(pixmap)
        self.setFixedSize(500, 300)
    
    def show_message(self, message):
        self.showMessage(message, Qt.AlignBottom | Qt.AlignCenter, QColor("white"))


# ===================================================================
# توابع کمکی
# ===================================================================
def safe_float(value, default=0.0):
    try:
        if value is None:
            return default
        s = str(value).replace(',', '').replace('٬', '').replace('%', '').strip()
        return float(s) if s else default
    except:
        return default


def safe_div(a, b, default=0.0):
    try:
        b = float(b)
        if b == 0:
            return default
        return float(a) / b
    except:
        return default


def parse_numeric(value):
    try:
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).replace(',', '').replace('٬', '').replace('%', '').replace(' ', '').strip()
        return float(s) if s else 0.0
    except:
        return 0.0


# ===================================================================
# سیستم تفسیر فیلتر کد متنی
# ===================================================================
class TextFilterParser:
    @staticmethod
    def parse(text):
        if not text or not text.strip():
            return {}
        
        filters = {}
        lines = text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            if '//' in line:
                line = line.split('//')[0].strip()
            
            between_match = re.match(r'^\s*(.+?)\s+BETWEEN\s+([0-9,]+(?:\.[0-9]+)?)\s+AND\s+([0-9,]+(?:\.[0-9]+)?)\s*$', line, re.IGNORECASE)
            if between_match:
                col = between_match.group(1).strip()
                val1 = parse_numeric(between_match.group(2))
                val2 = parse_numeric(between_match.group(3))
                filters[col] = {
                    "condition": "بازه",
                    "value1": str(val1),
                    "value2": str(val2)
                }
                continue
            
            match = re.match(r'^\s*(.+?)\s*>=\s*([0-9,]+(?:\.[0-9]+)?)\s*$', line)
            if match:
                col = match.group(1).strip()
                val = parse_numeric(match.group(2))
                filters[col] = {"condition": ">=", "value1": str(val), "value2": None}
                continue
            
            match = re.match(r'^\s*(.+?)\s*<=\s*([0-9,]+(?:\.[0-9]+)?)\s*$', line)
            if match:
                col = match.group(1).strip()
                val = parse_numeric(match.group(2))
                filters[col] = {"condition": "<=", "value1": str(val), "value2": None}
                continue
            
            match = re.match(r'^\s*(.+?)\s*>\s*([0-9,]+(?:\.[0-9]+)?)\s*$', line)
            if match:
                col = match.group(1).strip()
                val = parse_numeric(match.group(2))
                filters[col] = {"condition": ">", "value1": str(val), "value2": None}
                continue
            
            match = re.match(r'^\s*(.+?)\s*<\s*([0-9,]+(?:\.[0-9]+)?)\s*$', line)
            if match:
                col = match.group(1).strip()
                val = parse_numeric(match.group(2))
                filters[col] = {"condition": "<", "value1": str(val), "value2": None}
                continue
            
            match = re.match(r'^\s*(.+?)\s*=\s*([0-9,]+(?:\.[0-9]+)?)\s*$', line)
            if match:
                col = match.group(1).strip()
                val = parse_numeric(match.group(2))
                filters[col] = {"condition": "=", "value1": str(val), "value2": None}
                continue
        
        return filters
    
    @staticmethod
    def filters_to_text(filters):
        lines = []
        for col, data in filters.items():
            condition = data.get("condition", "=")
            v1 = data.get("value1", "")
            v2 = data.get("value2")
            
            if condition == "بازه" and v2:
                lines.append(f"{col} BETWEEN {v1} AND {v2}")
            else:
                lines.append(f"{col} {condition} {v1}")
        
        return "\n".join(lines)


# ===================================================================
# مدیریت وضعیت هشدارها
# ===================================================================
class AlertStateManager:
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance
    
    def __init__(self):
        self.alerts = {}
        self._load()
    
    def _load(self):
        try:
            if os.path.exists(ALERT_STATE_FILE):
                with open(ALERT_STATE_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.alerts = data.get('alerts', {})
                    for symbol, info in self.alerts.items():
                        if 'last_alert_time' in info:
                            try:
                                info['last_alert_time'] = datetime.fromisoformat(info['last_alert_time'])
                            except:
                                info['last_alert_time'] = None
        except:
            self.alerts = {}
    
    def _save(self):
        try:
            save_data = {}
            for symbol, info in self.alerts.items():
                save_data[symbol] = {
                    'dismissed': info.get('dismissed', False),
                    'last_alert_time': info.get('last_alert_time').isoformat() if isinstance(info.get('last_alert_time'), datetime) else None,
                    'dismissed_status': info.get('dismissed_status', ''),
                    'last_score': info.get('last_score', 0),
                    'alert_type': info.get('alert_type', '')
                }
            
            with open(ALERT_STATE_FILE, 'w', encoding='utf-8') as f:
                json.dump({'alerts': save_data}, f, ensure_ascii=False, indent=2)
        except:
            pass
    
    def should_alert(self, symbol, current_score, current_status, alert_type=""):
        with self._lock:
            settings = SettingsManager()
            cooldown = settings.get("alert_cooldown", 300)
            
            if symbol in self.alerts and self.alerts[symbol].get('dismissed', False):
                if 'dismissed_status' in self.alerts[symbol]:
                    if self.alerts[symbol]['dismissed_status'] == current_status:
                        return False
                    else:
                        self.alerts[symbol]['dismissed'] = False
                        self._save()
                        return True
                return False
            
            if symbol in self.alerts:
                last_time = self.alerts[symbol].get('last_alert_time')
                if last_time:
                    time_diff = (datetime.now() - last_time).total_seconds()
                    if time_diff < cooldown:
                        return False
            
            return True
    
    def alert_shown(self, symbol, score, status, alert_type=""):
        with self._lock:
            self.alerts[symbol] = {
                'last_alert_time': datetime.now(),
                'dismissed': False,
                'dismissed_status': status,
                'last_score': score,
                'alert_type': alert_type
            }
            self._save()
    
    def dismiss_alert(self, symbol):
        with self._lock:
            if symbol in self.alerts:
                self.alerts[symbol]['dismissed'] = True
                self.alerts[symbol]['dismissed_status'] = self.alerts[symbol].get('dismissed_status', 'green')
                self._save()


# ===================================================================
# مدیریت حجم از فایل volapp
# ===================================================================
class VolumeDataManager:
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load_data()
        return cls._instance
    
    def __init__(self):
        self._data = {}
        self._timestamp = None
        self._load_data()
    
    def _load_data(self):
        try:
            if os.path.exists(VOLUME_DATA_FILE):
                with open(VOLUME_DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._timestamp = data.get('timestamp')
                    self._data = data.get('data', {})
                    return True
            return False
        except Exception as e:
            return False
    
    def reload(self):
        return self._load_data()
    
    def get_volumes(self, symbol):
        if symbol not in self._data:
            return {
                'today': 0, 'day_1': 0, 'day_2': 0, 'day_3': 0,
                'day_4': 0, 'day_5': 0, 'day_6': 0
            }
        return self._data[symbol]
    
    def get_avg_volume(self, symbol, days):
        volumes = self.get_volumes(symbol)
        vol_list = [
            volumes.get('today', 0),
            volumes.get('day_1', 0),
            volumes.get('day_2', 0),
            volumes.get('day_3', 0),
            volumes.get('day_4', 0),
            volumes.get('day_5', 0),
            volumes.get('day_6', 0)
        ]
        selected = vol_list[:days]
        if not selected:
            return 0
        valid = [v for v in selected if v > 0]
        if not valid:
            return 0
        return sum(valid) / len(valid)
    
    def get_volume_stats(self, symbol, current_volume):
        avg_3d = self.get_avg_volume(symbol, 3)
        avg_5d = self.get_avg_volume(symbol, 5)
        avg_7d = self.get_avg_volume(symbol, 7)
        
        return {
            'avg_3d': avg_3d,
            'avg_5d': avg_5d,
            'avg_7d': avg_7d,
            'ratio_3d': safe_div(current_volume, avg_3d, 0),
            'ratio_5d': safe_div(current_volume, avg_5d, 0),
            'ratio_7d': safe_div(current_volume, avg_7d, 0),
            'ratio_3d_pct': (safe_div(current_volume, avg_3d, 0) - 1) * 100 if avg_3d > 0 else 0,
            'ratio_5d_pct': (safe_div(current_volume, avg_5d, 0) - 1) * 100 if avg_5d > 0 else 0,
            'ratio_7d_pct': (safe_div(current_volume, avg_7d, 0) - 1) * 100 if avg_7d > 0 else 0
        }
    
    def has_data(self, symbol):
        return symbol in self._data


# ===================================================================
# دیالوگ تنظیمات پیشرفته
# ===================================================================
class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.settings = SettingsManager()
        self.setWindowTitle("⚙️ تنظیمات پیشرفته")
        self.setGeometry(100, 100, 800, 700)
        self.setStyleSheet("""
            QDialog { background-color: #f5f7fa; }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #1565C0;
                border-radius: 10px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 10px 0 10px;
                color: #1565C0;
            }
            QPushButton {
                background-color: #1565C0;
                color: white;
                padding: 8px 16px;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #0d47a1; }
            QPushButton#save_btn { background-color: #2e7d32; }
            QPushButton#save_btn:hover { background-color: #1b5e20; }
            QPushButton#cancel_btn { background-color: #757575; }
            QPushButton#cancel_btn:hover { background-color: #616161; }
            QTabWidget::pane { border: 1px solid #90CAF9; border-radius: 8px; background: white; }
            QTabBar::tab { background: #e3f2fd; padding: 8px 16px; border-radius: 6px 6px 0 0; font-weight: bold; }
            QTabBar::tab:selected { background: #1565C0; color: white; }
            QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {
                padding: 5px 8px;
                border: 1px solid #90CAF9;
                border-radius: 6px;
                background: white;
            }
            QCheckBox { font-weight: bold; }
            QLabel { font-size: 12px; }
        """)
        
        self.initUI()
        self.load_settings()
    
    def initUI(self):
        layout = QVBoxLayout(self)
        
        title = QLabel("⚙️ تنظیمات پیشرفته")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #0d47a1;")
        layout.addWidget(title)
        
        tabs = QTabWidget()
        
        # تب تم
        theme_tab = self.create_theme_tab()
        tabs.addTab(theme_tab, "🎨 ظاهر")
        
        # تب قوانین هشدار
        alert_rules_tab = self.create_alert_rules_tab()
        tabs.addTab(alert_rules_tab, "🚨 قوانین هشدار")
        
        # تب تنظیمات هشدار
        alert_settings_tab = self.create_alert_settings_tab()
        tabs.addTab(alert_settings_tab, "🔔 تنظیمات هشدار")
        
        # تب دکمه‌های هشدار
        buttons_tab = self.create_buttons_tab()
        tabs.addTab(buttons_tab, "🔘 دکمه‌های هشدار")
        
        # تب پارامترهای کلود
        claude_tab = self.create_claude_params_tab()
        tabs.addTab(claude_tab, "💎 تنظیمات کلود")
        
        # تب خرید فرضی
        paper_tab = self.create_paper_params_tab()
        tabs.addTab(paper_tab, "🧪 خرید فرضی")
        
        layout.addWidget(tabs)
        
        # دکمه‌ها
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        save_btn = QPushButton("💾 ذخیره تنظیمات")
        save_btn.setObjectName("save_btn")
        save_btn.clicked.connect(self.save_settings)
        btn_layout.addWidget(save_btn)
        
        cancel_btn = QPushButton("❌ لغو")
        cancel_btn.setObjectName("cancel_btn")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)
    
    def create_theme_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        group = QGroupBox("🎨 انتخاب تم")
        group_layout = QVBoxLayout(group)
        
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["روشن (Light)", "تاریک (Dark)"])
        group_layout.addWidget(QLabel("تم:"))
        group_layout.addWidget(self.theme_combo)
        
        # پیش‌نمایش
        preview_label = QLabel("پیش‌نمایش:")
        group_layout.addWidget(preview_label)
        
        preview_frame = QFrame()
        preview_frame.setStyleSheet("""
            QFrame {
                border: 2px solid #90CAF9;
                border-radius: 10px;
                padding: 10px;
                min-height: 100px;
            }
        """)
        preview_layout = QVBoxLayout(preview_frame)
        
        preview_text = QLabel("""
            <div style="text-align: center;">
                <b>نمونه متن</b><br>
                <span style="color: #2e7d32;">🟢 سبز</span>
                <span style="color: #f57f17;">🟡 زرد</span>
                <span style="color: #c62828;">🔴 قرمز</span>
            </div>
        """)
        preview_text.setAlignment(Qt.AlignCenter)
        preview_layout.addWidget(preview_text)
        
        group_layout.addWidget(preview_frame)
        
        layout.addWidget(group)
        layout.addStretch()
        
        return widget
    
    def create_alert_rules_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        
        # ذخیره‌سازی ویجت‌ها برای دسترسی
        self.rule_widgets = {}
        
        # قوانین هشدار
        rules = [
            ("deepseek", "🤖 دیپ سیک (DeepSeek)", "min_score", 0, 100),
            ("grok", "🟣 گروک (GROK)", "min_score", 0, 100),
            ("pgpt", "🧠 پن جی بی تی (PGPT)", "min_score", 0, 100),
            ("combined", "🔀 ترکیبی (Combined)", "deepseek_min", 0, 100),
            ("early_buy", "🔥 EARLY BUY", "min_score", 0, 100),
            ("starting", "⚡ STARTING", "min_score", 0, 100),
            ("claude", "💎 کلود (CLAUDE) - ارزش منصفانه", "min_score", 0, 100),
        ]
        
        for rule_name, label, score_key, min_val, max_val in rules:
            group = QGroupBox(label)
            group_layout = QGridLayout(group)
            
            # فعال/غیرفعال
            enabled_check = QCheckBox("فعال")
            enabled_check.setObjectName(f"{rule_name}_enabled")
            group_layout.addWidget(enabled_check, 0, 0, 1, 2)
            
            # حداقل امتیاز
            group_layout.addWidget(QLabel("حداقل امتیاز:"), 1, 0)
            
            if rule_name == "combined":
                # برای ترکیبی، سه مقدار جداگانه
                ds_spin = QSpinBox()
                ds_spin.setRange(min_val, max_val)
                ds_spin.setObjectName(f"{rule_name}_ds_min")
                group_layout.addWidget(QLabel("دیپ سیک:"), 2, 0)
                group_layout.addWidget(ds_spin, 2, 1)
                
                grok_spin = QSpinBox()
                grok_spin.setRange(min_val, max_val)
                grok_spin.setObjectName(f"{rule_name}_grok_min")
                group_layout.addWidget(QLabel("گروک:"), 3, 0)
                group_layout.addWidget(grok_spin, 3, 1)
                
                pgpt_spin = QSpinBox()
                pgpt_spin.setRange(min_val, max_val)
                pgpt_spin.setObjectName(f"{rule_name}_pgpt_min")
                group_layout.addWidget(QLabel("پن جی بی تی:"), 4, 0)
                group_layout.addWidget(pgpt_spin, 4, 1)
                
                claude_spin = QSpinBox()
                claude_spin.setRange(min_val, max_val)
                claude_spin.setObjectName(f"{rule_name}_claude_min")
                group_layout.addWidget(QLabel("کلود (۰ = نادیده):"), 2, 2)
                group_layout.addWidget(claude_spin, 2, 3)
                
                self.rule_widgets[rule_name] = {
                    "enabled": enabled_check,
                    "ds_min": ds_spin,
                    "grok_min": grok_spin,
                    "pgpt_min": pgpt_spin,
                    "claude_min": claude_spin
                }
            else:
                score_spin = QSpinBox()
                score_spin.setRange(min_val, max_val)
                score_spin.setObjectName(f"{rule_name}_{score_key}")
                group_layout.addWidget(score_spin, 1, 1)
                self.rule_widgets[rule_name] = {
                    "enabled": enabled_check,
                    "min_score": score_spin
                }
            
            # رنگ
            group_layout.addWidget(QLabel("رنگ:"), 1, 2)
            color_combo = QComboBox()
            color_combo.addItems(["سبز", "زرد", "نارنجی", "قرمز", "بنفش", "طلایی", "سبز روشن"])
            color_combo.setObjectName(f"{rule_name}_color")
            group_layout.addWidget(color_combo, 1, 3)
            
            # توضیحات
            desc_label = QLabel(self._get_rule_description(rule_name))
            desc_label.setStyleSheet("color: #757575; font-size: 11px;")
            desc_label.setWordWrap(True)
            group_layout.addWidget(desc_label, 5, 0, 1, 4)
            
            scroll_layout.addWidget(group)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        return widget
    
    def _get_rule_description(self, rule_name):
        descriptions = {
            "deepseek": "هشدار بر اساس امتیاز سیستم دیپ سیک",
            "grok": "هشدار بر اساس امتیاز سیستم گروک",
            "pgpt": "هشدار بر اساس امتیاز سیستم پن جی بی تی",
            "combined": "هشدار ترکیبی - زمانی که هر سه سیستم به حداقل امتیاز مورد نظر برسند",
            "early_buy": "هشدار ویژه برای سیگنال EARLY BUY (خرید زودهنگام)",
            "starting": "هشدار ویژه برای سیگنال STARTING (شروع حرکت)",
            "claude": "هشدار کلود - قرارداد با ارزش منصفانه (جزئیات شرایط در تب «تنظیمات کلود»)"
        }
        return descriptions.get(rule_name, "")
    
    def create_alert_settings_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # گروه صدا
        sound_group = QGroupBox("🔊 صدای هشدار")
        sound_layout = QGridLayout(sound_group)
        
        sound_rules = [
            ("deepseek", "دیپ سیک"),
            ("grok", "گروک"),
            ("pgpt", "پن جی بی تی"),
            ("combined", "ترکیبی"),
            ("early_buy", "EARLY BUY"),
            ("starting", "STARTING"),
            ("claude", "کلود")
        ]
        
        self.sound_checks = {}
        for i, (rule_name, label) in enumerate(sound_rules):
            check = QCheckBox(label)
            check.setObjectName(f"sound_{rule_name}")
            sound_layout.addWidget(check, i, 0)
            self.sound_checks[rule_name] = check
        
        layout.addWidget(sound_group)
        
        # تنظیمات زمان
        time_group = QGroupBox("⏱️ تنظیمات زمان")
        time_layout = QGridLayout(time_group)
        
        time_layout.addWidget(QLabel("مدت نمایش هشدار (ثانیه):"), 0, 0)
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(10, 600)
        self.timeout_spin.setObjectName("alert_timeout")
        time_layout.addWidget(self.timeout_spin, 0, 1)
        
        time_layout.addWidget(QLabel("فاصله بین هشدارهای تکراری (ثانیه):"), 1, 0)
        self.cooldown_spin = QSpinBox()
        self.cooldown_spin.setRange(30, 1800)
        self.cooldown_spin.setObjectName("alert_cooldown")
        time_layout.addWidget(self.cooldown_spin, 1, 1)
        
        time_layout.addWidget(QLabel("فاصله بروزرسانی خودکار (ثانیه):"), 2, 0)
        self.refresh_spin = QSpinBox()
        self.refresh_spin.setRange(60, 900)
        self.refresh_spin.setObjectName("auto_refresh_interval")
        time_layout.addWidget(self.refresh_spin, 2, 1)
        
        layout.addWidget(time_group)
        
        # تنظیمات دیگر
        other_group = QGroupBox("🔧 تنظیمات دیگر")
        other_layout = QVBoxLayout(other_group)
        
        self.tooltip_check = QCheckBox("نمایش امتیازها در ToolTip")
        self.tooltip_check.setObjectName("show_score_in_tooltip")
        other_layout.addWidget(self.tooltip_check)
        
        self.volume_check = QCheckBox("بروزرسانی حجم در شروع برنامه")
        self.volume_check.setObjectName("volume_refresh_on_start")
        other_layout.addWidget(self.volume_check)
        
        layout.addWidget(other_group)
        layout.addStretch()
        
        return widget
    
    def create_claude_params_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        il = QVBoxLayout(inner)
        self.claude_widgets = {}
        
        # (کلید، برچسب، نوع: f=اعشاری i=صحیح b=تیک، حداقل، حداکثر، گام)
        groups = [
            ("💎 شرایط «ارزش منصفانه» (سیگنال 💎 و هشدار کلود)", [
                ("fair_max_bs", "حداکثر فاصله تا بلک‌شولز (٪)", "f", -50, 100, 0.5),
                ("fair_max_bubble", "حداکثر حباب خرید (٪)", "f", -50, 100, 0.5),
                ("fair_max_spread", "حداکثر اسپرد (٪)", "f", 0, 100, 0.5),
                ("fair_min_volume", "حداقل حجم", "i", 0, 1000000, 1),
                ("alert_require_fair_value", "هشدار فقط وقتی «ارزش منصفانه» برقرار باشد", "b", 0, 1, 1),
            ]),
            ("⛔ فیلترهای رد (هر کدام برقرار باشد، سقف امتیاز ۳۰)", [
                ("gate_min_days", "حداقل روز تا سررسید", "i", 0, 365, 1),
                ("gate_min_volume", "حداقل حجم", "i", 0, 1000000, 1),
                ("gate_max_spread", "حداکثر اسپرد (٪)", "f", 0, 100, 1),
                ("gate_max_bubble", "حداکثر حباب خرید (٪)", "f", 0, 200, 1),
                ("gate_max_bs", "حداکثر فاصله بالای بلک‌شولز (٪)", "f", 0, 500, 1),
                ("gate_min_delta", "حداقل دلتا", "f", 0, 1, 0.01),
            ]),
            ("📉 سقف امتیاز قرارداد گران", [
                ("expensive_below", "اگر امتیاز ارزش‌گذاری (از ۳۰) کمتر از این بود", "i", 0, 30, 1),
                ("expensive_cap", "سقف امتیاز کل", "i", 0, 100, 1),
            ]),
            ("🚦 آستانه‌های سیگنال", [
                ("t_good", "خوب / ارزش مناسب از", "i", 0, 100, 1),
                ("t_watch", "قابل بررسی از", "i", 0, 100, 1),
                ("t_weak", "ضعیف از (پایین‌تر = نخر)", "i", 0, 100, 1),
            ]),
        ]
        for title, items in groups:
            g = QGroupBox(title)
            gl = QGridLayout(g)
            for i, (key, label, kind, mn, mx, step) in enumerate(items):
                gl.addWidget(QLabel(label), i, 0)
                if kind == "b":
                    w = QCheckBox("فعال")
                elif kind == "i":
                    w = QSpinBox()
                    w.setRange(int(mn), int(mx))
                else:
                    w = QDoubleSpinBox()
                    w.setRange(mn, mx)
                    w.setSingleStep(step)
                    w.setDecimals(2)
                gl.addWidget(w, i, 1)
                self.claude_widgets[key] = (kind, w)
            il.addWidget(g)
        
        reset_btn = QPushButton("↩️ بازگشت به مقادیر پیش‌فرض کلود")
        reset_btn.clicked.connect(self.reset_claude_params)
        il.addWidget(reset_btn)
        il.addStretch()
        scroll.setWidget(inner)
        layout.addWidget(scroll)
        return widget
    
    def create_paper_params_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        note = QLabel("این مقادیر فرضی و قابل تغییرند (کارمزد را مطابق کارگزاری خودت تنظیم کن). "
                      "هر پوزیشن همان لحظه‌ی ورود مقدارهای فعلی را با خودش ذخیره می‌کند.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #757575; font-size: 11px;")
        layout.addWidget(note)
        self.paper_widgets = {}
        groups = [
            ("💸 هزینه‌ها", [
                ("commission_pct", "کارمزد هر طرف معامله (٪)", "f", 0, 5, 0.05),
            ]),
            ("🚪 قوانین خروج خودکار", [
                ("stop_pct", "حد ضرر (٪)", "f", 1, 100, 1),
                ("target_pct", "هدف سود (٪)", "f", 1, 1000, 5),
                ("max_days", "حداکثر روز نگهداری", "i", 1, 90, 1),
                ("exit_before_expiry_days", "خروج وقتی روز مانده به سررسید ≤", "i", 0, 30, 1),
            ]),
            ("🤖 ثبت خودکار برای مقایسه‌ی سیستم‌ها", [
                ("auto_signals", "با هر هشدار (هر سیستم) یک خرید فرضی ثبت شود", "b", 0, 1, 1),
                ("baseline_enabled", "گروه کنترل تصادفی (برای سنجیدن اینکه سیستم‌ها از شانس بهترند)", "b", 0, 1, 1),
                ("baseline_per_scan", "تعداد قرارداد کنترل در هر اسکن", "i", 0, 20, 1),
                ("max_open_per_source", "سقف پوزیشن باز برای هر منبع", "i", 1, 500, 1),
                ("reentry_days", "حداقل روز تا ورود دوباره‌ی همان نماد/منبع", "i", 0, 30, 1),
            ]),
        ]
        for title, items in groups:
            g = QGroupBox(title)
            gl = QGridLayout(g)
            for i, (key, label, kind, mn, mx, step) in enumerate(items):
                gl.addWidget(QLabel(label), i, 0)
                if kind == "b":
                    w = QCheckBox("فعال")
                elif kind == "i":
                    w = QSpinBox()
                    w.setRange(int(mn), int(mx))
                else:
                    w = QDoubleSpinBox()
                    w.setRange(mn, mx)
                    w.setSingleStep(step)
                    w.setDecimals(2)
                gl.addWidget(w, i, 1)
                self.paper_widgets[key] = (kind, w)
            layout.addWidget(g)
        reset_btn = QPushButton("↩️ بازگشت به مقادیر پیش‌فرض")
        reset_btn.clicked.connect(lambda: self._apply_paper_params_to_widgets(PAPER_DEFAULT_PARAMS))
        layout.addWidget(reset_btn)
        layout.addStretch()
        return widget
    
    def _apply_paper_params_to_widgets(self, params):
        for key, (kind, w) in self.paper_widgets.items():
            val = params.get(key, PAPER_DEFAULT_PARAMS[key])
            if kind == "b":
                w.setChecked(bool(val))
            elif kind == "i":
                w.setValue(int(val))
            else:
                w.setValue(float(val))
    
    def _apply_claude_params_to_widgets(self, params):
        for key, (kind, w) in self.claude_widgets.items():
            val = params.get(key, CLAUDE_DEFAULT_PARAMS[key])
            if kind == "b":
                w.setChecked(bool(val))
            elif kind == "i":
                w.setValue(int(val))
            else:
                w.setValue(float(val))
    
    def reset_claude_params(self):
        self._apply_claude_params_to_widgets(CLAUDE_DEFAULT_PARAMS)
    
    def create_buttons_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        group = QGroupBox("🔘 دکمه‌های نمایش داده شده در هشدار")
        group_layout = QVBoxLayout(group)
        
        self.button_checks = {}
        buttons = [
            ("show_buy_quick", "🛒 خرید سریع"),
            ("show_paper_buy", "🧪 خرید فرضی (پرتفوی)"),
            ("show_dismiss_forever", "🚫 بستن برای همیشه"),
            ("show_close", "✕ بستن")
        ]
        
        for btn_name, label in buttons:
            check = QCheckBox(label)
            check.setObjectName(btn_name)
            group_layout.addWidget(check)
            self.button_checks[btn_name] = check
        
        layout.addWidget(group)
        layout.addStretch()
        
        return widget
    
    def load_settings(self):
        settings = self.settings.settings
        
        # تم
        theme = settings.get("theme", "light")
        self.theme_combo.setCurrentIndex(0 if theme == "light" else 1)
        
        # قوانین هشدار
        rules = settings.get("alert_rules", {})
        for rule_name, rule_data in rules.items():
            if rule_name in self.rule_widgets:
                widgets = self.rule_widgets[rule_name]
                widgets["enabled"].setChecked(rule_data.get("enabled", True))
                
                if rule_name == "combined":
                    widgets["ds_min"].setValue(rule_data.get("deepseek_min", 80))
                    widgets["grok_min"].setValue(rule_data.get("grok_min", 50))
                    widgets["pgpt_min"].setValue(rule_data.get("pgpt_min", 70))
                    widgets["claude_min"].setValue(rule_data.get("claude_min", 0))
                else:
                    if "min_score" in widgets:
                        widgets["min_score"].setValue(rule_data.get("min_score", 70))
        
        # صداها
        sounds = settings.get("alert_sounds", {})
        for rule_name, check in self.sound_checks.items():
            check.setChecked(sounds.get(rule_name, True))
        
        # زمان‌ها
        self.timeout_spin.setValue(settings.get("alert_timeout", 120))
        self.cooldown_spin.setValue(settings.get("alert_cooldown", 300))
        self.refresh_spin.setValue(settings.get("auto_refresh_interval", 300))
        
        # تنظیمات دیگر
        self.tooltip_check.setChecked(settings.get("show_score_in_tooltip", True))
        self.volume_check.setChecked(settings.get("volume_refresh_on_start", True))
        
        # پارامترهای کلود
        cp = dict(CLAUDE_DEFAULT_PARAMS)
        cp.update(settings.get("claude_params", {}) or {})
        self._apply_claude_params_to_widgets(cp)
        pp = dict(PAPER_DEFAULT_PARAMS)
        pp.update(settings.get("paper_params", {}) or {})
        self._apply_paper_params_to_widgets(pp)
        
        # دکمه‌ها
        buttons = settings.get("alert_dismiss_buttons", {})
        for btn_name, check in self.button_checks.items():
            check.setChecked(buttons.get(btn_name, True))
    
    def save_settings(self):
        settings = self.settings
        
        # تم
        theme = "light" if self.theme_combo.currentIndex() == 0 else "dark"
        settings.set("theme", theme)
        
        # قوانین هشدار
        rules = settings.get("alert_rules", {})
        for rule_name, widgets in self.rule_widgets.items():
            if rule_name not in rules:
                rules[rule_name] = {}
            
            rules[rule_name]["enabled"] = widgets["enabled"].isChecked()
            
            if rule_name == "combined":
                rules[rule_name]["deepseek_min"] = widgets["ds_min"].value()
                rules[rule_name]["grok_min"] = widgets["grok_min"].value()
                rules[rule_name]["pgpt_min"] = widgets["pgpt_min"].value()
                rules[rule_name]["claude_min"] = widgets["claude_min"].value()
            else:
                rules[rule_name]["min_score"] = widgets["min_score"].value()
        
        settings.set("alert_rules", rules)
        
        # صداها
        sounds = {}
        for rule_name, check in self.sound_checks.items():
            sounds[rule_name] = check.isChecked()
        settings.set("alert_sounds", sounds)
        
        # زمان‌ها
        settings.set("alert_timeout", self.timeout_spin.value())
        settings.set("alert_cooldown", self.cooldown_spin.value())
        settings.set("auto_refresh_interval", self.refresh_spin.value())
        
        # تنظیمات دیگر
        settings.set("show_score_in_tooltip", self.tooltip_check.isChecked())
        settings.set("volume_refresh_on_start", self.volume_check.isChecked())
        
        # دکمه‌ها
        buttons = {}
        for btn_name, check in self.button_checks.items():
            buttons[btn_name] = check.isChecked()
        settings.set("alert_dismiss_buttons", buttons)
        
        # پارامترهای خرید فرضی
        pp = {}
        for key, (kind, w) in self.paper_widgets.items():
            pp[key] = w.isChecked() if kind == "b" else w.value()
        settings.set("paper_params", pp)
        PaperPortfolio.reload_params()
        
        # پارامترهای کلود
        cp = {}
        for key, (kind, w) in self.claude_widgets.items():
            cp[key] = w.isChecked() if kind == "b" else w.value()
        settings.set("claude_params", cp)
        ClaudeScorer.reload_params()
        if self.parent_window and hasattr(self.parent_window, "rescore_claude"):
            self.parent_window.rescore_claude()
        
        # اعمال تغییرات
        if self.parent_window:
            self.parent_window.apply_settings()
        
        QMessageBox.information(self, "موفق", "✅ تنظیمات با موفقیت ذخیره شد!")
        self.accept()


# ===================================================================
# دیالوگ هشدار فوری با تنظیمات
# ===================================================================
class ConfigurableAlertDialog(QDialog):
    def __init__(self, symbol, score, signal, summary, alert_type="normal", 
                 rule_name="", parent=None, pgpt_details=None):
        super().__init__(parent)
        self.symbol = symbol
        self.parent_window = parent
        self.alert_type = alert_type
        self.rule_name = rule_name
        self.pgpt_details = pgpt_details or {}
        self.settings = SettingsManager()
        
        # دریافت تنظیمات
        self.alert_timeout = self.settings.get("alert_timeout", 120)
        button_settings = self.settings.get("alert_dismiss_buttons", {})
        self.show_buy_quick = button_settings.get("show_buy_quick", True)
        self.show_paper_buy = button_settings.get("show_paper_buy", True)
        self.show_dismiss_forever = button_settings.get("show_dismiss_forever", True)
        self.show_close = button_settings.get("show_close", True)
        
        # تنظیم عنوان و اندازه بر اساس نوع
        title_map = {
            "early_buy": "🔥 سیگنال EARLY BUY!",
            "starting": "⚡ سیگنال STARTING!",
            "combined": "🔀 سیگنال ترکیبی!",
            "deepseek": "🤖 سیگنال دیپ سیک!",
            "grok": "🟣 سیگنال گروک!",
            "pgpt": "🧠 سیگنال پن جی بی تی!",
            "claude": "💎 سیگنال کلود!",
            "normal": "🚨 سیگنال خرید!"
        }
        
        self.setWindowTitle(title_map.get(alert_type, "🚨 سیگنال"))
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setModal(False)
        
        # اندازه بر اساس نوع
        if alert_type in ["early_buy", "starting", "combined"]:
            self.setGeometry(100, 100, 700, 550)
        else:
            self.setGeometry(100, 100, 580, 420)
        
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())
        
        # رنگ‌بندی بر اساس قانون
        self.color_scheme = self._get_color_scheme(alert_type)
        
        self.initUI(symbol, score, signal, summary, alert_type)
        
        # فلاش
        self.flash_timer = QTimer()
        self.flash_timer.timeout.connect(self.flash_window)
        self.flash_timer.start(500)
        self.flash_count = 0
        
        # تایمر بستن خودکار
        self.auto_close_timer = QTimer()
        self.auto_close_timer.setSingleShot(True)
        self.auto_close_timer.timeout.connect(self.close)
        self.auto_close_timer.start(self.alert_timeout * 1000)
    
    def _get_color_scheme(self, alert_type):
        schemes = {
            "early_buy": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E8F5E9,stop:0.5 #66BB6A,stop:1 #A5D6A7)",
                "border": "#00E676",
                "title": "#1B5E20",
                "score": "#0D47A1",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #C8E6C9,stop:0.5 #4CAF50,stop:1 #81C784)",
                "flash_border": "#00E676"
            },
            "starting": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFF8E1,stop:0.5 #FFD54F,stop:1 #FFE082)",
                "border": "#FFD600",
                "title": "#E65100",
                "score": "#BF360C",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFECB3,stop:0.5 #FFC107,stop:1 #FFD54F)",
                "flash_border": "#FFD600"
            },
            "combined": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFF8E1,stop:0.5 #FFD700,stop:1 #FFE082)",
                "border": "#FFD700",
                "title": "#B8860B",
                "score": "#8B6914",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFECB3,stop:0.5 #FFD700,stop:1 #FFC107)",
                "flash_border": "#FFD700"
            },
            "deepseek": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E3F2FD,stop:0.5 #64B5F6,stop:1 #BBDEFB)",
                "border": "#1565C0",
                "title": "#0D47A1",
                "score": "#0D47A1",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #BBDEFB,stop:0.5 #42A5F5,stop:1 #90CAF9)",
                "flash_border": "#1565C0"
            },
            "grok": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3E5F5,stop:0.5 #AB47BC,stop:1 #CE93D8)",
                "border": "#7B1FA2",
                "title": "#4A148C",
                "score": "#4A148C",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #CE93D8,stop:0.5 #9C27B0,stop:1 #BA68C8)",
                "flash_border": "#7B1FA2"
            },
            "pgpt": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E8F5E9,stop:0.5 #66BB6A,stop:1 #A5D6A7)",
                "border": "#2E7D32",
                "title": "#1B5E20",
                "score": "#0D47A1",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #C8E6C9,stop:0.5 #4CAF50,stop:1 #81C784)",
                "flash_border": "#2E7D32"
            },
            "claude": {
                "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E0F2F1,stop:0.5 #4DB6AC,stop:1 #B2DFDB)",
                "border": "#00897B",
                "title": "#004D40",
                "score": "#004D40",
                "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #B2DFDB,stop:0.5 #26A69A,stop:1 #80CBC4)",
                "flash_border": "#00897B"
            }
        }
        return schemes.get(alert_type, schemes.get("normal", {
            "bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E8F5E9,stop:1 #C8E6C9)",
            "border": "#2E7D32",
            "title": "#1B5E20",
            "score": "#1565C0",
            "flash_bg": "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFF9C4,stop:1 #FFF176)",
            "flash_border": "#F57F17"
        }))
    
    def initUI(self, symbol, score, signal, summary, alert_type):
        # استایل داینامیک
        self.setStyleSheet(f"""
            QDialog {{
                background: {self.color_scheme["bg"]};
                border: 5px solid {self.color_scheme["border"]};
                border-radius: 20px;
            }}
            QLabel {{
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }}
            QPushButton {{
                color: white;
                border: none;
                border-radius: 12px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{ opacity: 0.85; }}
            QPushButton#buy_btn {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #1B5E20, stop:1 #2E7D32);
            }}
            QPushButton#buy_btn:hover {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #0D47A1, stop:1 #1565C0);
            }}
            QPushButton#watch_btn {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #E65100, stop:1 #FF6F00);
            }}
            QPushButton#watch_btn:hover {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #BF360C, stop:1 #E65100);
            }}
            QPushButton#dismiss_btn {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #B71C1C, stop:1 #C62828);
            }}
            QPushButton#dismiss_btn:hover {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #880E4F, stop:1 #B71C1C);
            }}
            QPushButton#close_btn {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #424242, stop:1 #616161);
            }}
            QPushButton#close_btn:hover {{ 
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #212121, stop:1 #424242);
            }}
            QFrame#info_frame {{
                background: rgba(255,255,255,0.7);
                border-radius: 15px;
                padding: 15px;
            }}
            QLabel#title_label {{
                font-size: 26px;
                font-weight: bold;
                color: {self.color_scheme["title"]};
            }}
            QLabel#score_label {{
                font-size: 20px;
                font-weight: bold;
                color: {self.color_scheme["score"]};
            }}
            QLabel#signal_label {{
                font-size: 16px;
                font-weight: bold;
                color: {self.color_scheme["title"]};
            }}
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(25, 20, 25, 20)
        
        # هدر
        header_layout = QHBoxLayout()
        
        icon_map = {
            "early_buy": "🔥",
            "starting": "⚡",
            "combined": "🔀",
            "deepseek": "🤖",
            "grok": "🟣",
            "pgpt": "🧠",
            "claude": "💎"
        }
        icon = icon_map.get(alert_type, "🚨")
        
        icon_label = QLabel(icon)
        icon_label.setStyleSheet("font-size: 48px;")
        header_layout.addWidget(icon_label)
        
        title_text = {
            "early_buy": "سیگنال EARLY BUY!",
            "starting": "شروع حرکت!",
            "combined": "سیگنال ترکیبی!",
            "deepseek": "سیگنال دیپ سیک!",
            "grok": "سیگنال گروک!",
            "pgpt": "سیگنال پن جی بی تی!",
            "claude": "سیگنال کلود (ارزش مناسب)!"
        }.get(alert_type, "سیگنال خرید!")
        
        title_label = QLabel(title_text)
        title_label.setObjectName("title_label")
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        layout.addLayout(header_layout)
        
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet(f"background-color: {self.color_scheme['border']}; border-radius: 2px; max-height: 3px;")
        layout.addWidget(line)
        
        # فریم اطلاعات
        info_frame = QFrame()
        info_frame.setObjectName("info_frame")
        info_layout = QVBoxLayout(info_frame)
        
        # نماد و امتیاز
        symbol_score_layout = QHBoxLayout()
        
        symbol_label = QLabel(f"📊 {symbol}")
        symbol_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #0D47A1;")
        symbol_score_layout.addWidget(symbol_label)
        
        symbol_score_layout.addStretch()
        
        score_label = QLabel(f"امتیاز: {score:.0f}/100")
        score_label.setObjectName("score_label")
        symbol_score_layout.addWidget(score_label)
        
        info_layout.addLayout(symbol_score_layout)
        
        # سیگنال
        signal_label = QLabel(signal)
        signal_label.setObjectName("signal_label")
        info_layout.addWidget(signal_label)
        
        # خلاصه
        summary_label = QLabel(f"📝 {summary}")
        summary_label.setStyleSheet("""
            font-size: 13px;
            color: #424242;
            background: rgba(255,255,255,0.5);
            border-radius: 10px;
            padding: 10px;
        """)
        summary_label.setWordWrap(True)
        info_layout.addWidget(summary_label)
        
        # جزئیات PGPT
        if self.pgpt_details and alert_type in ["early_buy", "starting"]:
            detail_text = self._format_pgpt_details()
            detail_label = QLabel(detail_text)
            detail_label.setStyleSheet("""
                font-size: 11px;
                color: #424242;
                background: rgba(255,255,255,0.3);
                border-radius: 8px;
                padding: 8px;
            """)
            detail_label.setWordWrap(True)
            info_layout.addWidget(detail_label)
        
        layout.addWidget(info_frame)
        
        # دکمه‌ها - با توجه به تنظیمات
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)
        
        if self.show_buy_quick:
            buy_btn = QPushButton("🛒 خرید سریع")
            buy_btn.setObjectName("buy_btn")
            buy_btn.clicked.connect(self.buy_quick)
            btn_layout.addWidget(buy_btn)
        
        if self.show_paper_buy:
            watch_btn = QPushButton("🧪 خرید فرضی")
            watch_btn.setObjectName("watch_btn")
            watch_btn.clicked.connect(self.paper_buy)
            btn_layout.addWidget(watch_btn)
        
        if self.show_dismiss_forever:
            dismiss_btn = QPushButton("🚫 بستن برای همیشه")
            dismiss_btn.setObjectName("dismiss_btn")
            dismiss_btn.clicked.connect(self.dismiss_forever)
            btn_layout.addWidget(dismiss_btn)
        
        if self.show_close:
            close_btn = QPushButton("✕ بستن")
            close_btn.setObjectName("close_btn")
            close_btn.clicked.connect(self.close)
            btn_layout.addWidget(close_btn)
        
        layout.addLayout(btn_layout)
        
        # کلیک روی نماد برای رفتن به جزئیات
        symbol_label.mousePressEvent = lambda e: self.go_to_details()
        
        note = QLabel("💡 کلیک روی نماد → مشاهده جزئیات کامل")
        note.setStyleSheet("font-size: 10px; color: #616161; background: rgba(255,255,255,0.5); border-radius: 8px; padding: 5px;")
        note.setAlignment(Qt.AlignCenter)
        layout.addWidget(note)
    
    def _format_pgpt_details(self):
        lines = []
        key_scores = {
            "حرکت سهم پایه": "حرکت سهم",
            "رشد آپشن": "رشد آپشن",
            "حجم": "حجم",
            "قدرت خرید": "قدرت خرید",
            "ساختار آپشن": "ساختار"
        }
        
        score_parts = []
        for key, label in key_scores.items():
            if key in self.pgpt_details:
                info = self.pgpt_details[key]
                score = info.get("score", 0)
                max_score = info.get("max", 100)
                if max_score > 0:
                    pct = (score / max_score) * 100
                    emoji = "✅" if pct >= 70 else "⚠️" if pct >= 50 else "❌"
                    score_parts.append(f"{emoji} {label}: {score:.0f}/{max_score}")
        
        if score_parts:
            return "📊 " + " | ".join(score_parts[:4])
        return ""
    
    def flash_window(self):
        self.flash_count += 1
        
        if self.flash_count % 2 == 0:
            self.setStyleSheet(f"""
                QDialog {{
                    background: {self.color_scheme["flash_bg"]};
                    border: 6px solid {self.color_scheme["flash_border"]};
                    border-radius: 20px;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QDialog {{
                    background: {self.color_scheme["bg"]};
                    border: 5px solid {self.color_scheme["border"]};
                    border-radius: 20px;
                }}
            """)
        
        if self.flash_count > 12:
            self.flash_timer.stop()
    
    def go_to_details(self):
        """رفتن به جزئیات نماد"""
        if self.parent_window:
            for data in self.parent_window.options_data:
                if data.get("نماد") == self.symbol:
                    scoring = self.parent_window.scoring_results.get(self.symbol, {})
                    stats = self.parent_window.volume_stats.get(self.symbol, {})
                    dialog = OptionDetailDialog(data, scoring, stats, self.parent_window)
                    dialog.exec_()
                    break
    
    def buy_quick(self):
        import webbrowser
        webbrowser.open("https://tradersarena.ir/options/watch")
        QMessageBox.information(self, "🛒 خرید سریع", 
            f"صفحه معاملات باز شد.\nلطفاً سفارش خرید {self.symbol} را ثبت کنید.")
        self.close()
    
    def paper_buy(self):
        ok, msg = False, "پنجره‌ی اصلی در دسترس نیست"
        if self.parent_window and hasattr(self.parent_window, "paper_buy_symbol"):
            ok, msg = self.parent_window.paper_buy_symbol(self.symbol, trigger=self.alert_type)
        QMessageBox.information(self, "🧪 خرید فرضی", msg)
        if ok:
            self.close()
    
    def dismiss_forever(self):
        alert_manager = AlertStateManager()
        alert_manager.dismiss_alert(self.symbol)
        
        QMessageBox.information(self, "✅ هشدار بسته شد", 
            f"هشدار {self.symbol} برای همیشه بسته شد.")
        self.close()
    
    def closeEvent(self, event):
        if hasattr(self, 'flash_timer') and self.flash_timer.isActive():
            self.flash_timer.stop()
        if hasattr(self, 'auto_close_timer') and self.auto_close_timer.isActive():
            self.auto_close_timer.stop()
        event.accept()


# ===================================================================
# سیستم هشدار پیشرفته
# ===================================================================
class AdvancedAlertSystem:
    @classmethod
    def collect_signals(cls, symbol, parent):
        """لیست سیگنال‌های فعال یک نماد (بدون نمایش دیالوگ) - هم برای هشدار و هم برای خرید فرضی"""
        settings = SettingsManager()
        rules = settings.get("alert_rules", {})
        
        # دریافت امتیازها
        ds_result = parent.scoring_results.get(symbol, {})
        grok_result = parent.grok_results.get(symbol, {})
        pgpt_result = parent.pgpt_results.get(symbol, {})
        claude_result = parent.claude_results.get(symbol, {})
        claude_score = claude_result.get("total_score", 0)
        
        ds_score = ds_result.get("total_score", 0)
        grok_score = grok_result.get("total_score", 0)
        pgpt_score = pgpt_result.get("total_score", 0)
        pgpt_signal = pgpt_result.get("signal", "")
        
        # لیست هشدارهای فعال
        alerts_to_show = []
        
        # 1. EARLY BUY (بالاترین اولویت)
        if rules.get("early_buy", {}).get("enabled", True):
            min_score = rules["early_buy"].get("min_score", 80)
            if "EARLY BUY" in pgpt_signal and pgpt_score >= min_score:
                alerts_to_show.append({
                    "type": "early_buy",
                    "rule": "early_buy",
                    "score": pgpt_score,
                    "result": pgpt_result,
                    "priority": 1
                })
        
        # 2. STARTING
        if rules.get("starting", {}).get("enabled", True):
            min_score = rules["starting"].get("min_score", 65)
            if "STARTING" in pgpt_signal and pgpt_score >= min_score:
                alerts_to_show.append({
                    "type": "starting",
                    "rule": "starting",
                    "score": pgpt_score,
                    "result": pgpt_result,
                    "priority": 2
                })
        
        # 3. ترکیبی
        if rules.get("combined", {}).get("enabled", True):
            combined = rules["combined"]
            ds_min = combined.get("deepseek_min", 80)
            grok_min = combined.get("grok_min", 50)
            pgpt_min = combined.get("pgpt_min", 70)
            claude_min = combined.get("claude_min", 0)
            claude_ok = claude_min <= 0 or claude_score >= claude_min
            
            if ds_score >= ds_min and grok_score >= grok_min and pgpt_score >= pgpt_min and claude_ok:
                # امتیاز ترکیبی = میانگین سه امتیاز (چهار امتیاز اگر کلود فعال باشد)
                if claude_min > 0:
                    combined_score = (ds_score + grok_score + pgpt_score + claude_score) / 4
                    claude_part = f" | کلود: {claude_score:.0f}"
                else:
                    combined_score = (ds_score + grok_score + pgpt_score) / 3
                    claude_part = ""
                alerts_to_show.append({
                    "type": "combined",
                    "rule": "combined",
                    "score": combined_score,
                    "result": {
                        "total_score": combined_score,
                        "signal": "🔀 سیگنال ترکیبی",
                        "summary": f"✅ هر سه سیستم تأیید کردند! | دیپ سیک: {ds_score:.0f} | گروک: {grok_score:.0f} | پن جی بی تی: {pgpt_score:.0f}{claude_part}",
                        "color": "gold"
                    },
                    "priority": 3
                })
        
        # 4. دیپ سیک
        if rules.get("deepseek", {}).get("enabled", True):
            min_score = rules["deepseek"].get("min_score", 70)
            if ds_score >= min_score:
                alerts_to_show.append({
                    "type": "deepseek",
                    "rule": "deepseek",
                    "score": ds_score,
                    "result": ds_result,
                    "priority": 4
                })
        
        # 5. گروک
        if rules.get("grok", {}).get("enabled", True):
            min_score = rules["grok"].get("min_score", 70)
            if grok_score >= min_score:
                alerts_to_show.append({
                    "type": "grok",
                    "rule": "grok",
                    "score": grok_score,
                    "result": grok_result,
                    "priority": 5
                })
        
        # 6. پن جی بی تی
        if rules.get("pgpt", {}).get("enabled", True):
            min_score = rules["pgpt"].get("min_score", 70)
            if pgpt_score >= min_score:
                alerts_to_show.append({
                    "type": "pgpt",
                    "rule": "pgpt",
                    "score": pgpt_score,
                    "result": pgpt_result,
                    "priority": 6
                })
        
        # 7. کلود (ارزش منصفانه) - فقط وقتی شرط fair_value برقرار باشد
        if rules.get("claude", {}).get("enabled", True):
            min_score = rules["claude"].get("min_score", 75)
            if claude_score >= min_score and (claude_result.get("fair_value", False) or not ClaudeScorer.params().get("alert_require_fair_value", True)):
                alerts_to_show.append({
                    "type": "claude",
                    "rule": "claude",
                    "score": claude_score,
                    "result": claude_result,
                    "priority": 3.5
                })
        
        return alerts_to_show

    @classmethod
    def check_and_show_alerts(cls, symbol, parent=None):
        """بررسی و نمایش هشدارها بر اساس تنظیمات"""
        settings = SettingsManager()
        alerts_to_show = cls.collect_signals(symbol, parent)
        
        # مرتب‌سازی بر اساس اولویت
        alerts_to_show.sort(key=lambda x: x["priority"])
        
        # نمایش اولین هشدار معتبر
        for alert in alerts_to_show:
            alert_type = alert["type"]
            result = alert["result"]
            score = alert["score"]
            
            # بررسی cooldown
            alert_manager = AlertStateManager()
            if not alert_manager.should_alert(symbol, score, result.get("color", "gray"), alert_type):
                continue
            
            # بررسی صدا
            sounds = settings.get("alert_sounds", {})
            play_sound = sounds.get(alert_type, True)
            
            # نمایش هشدار
            dialog = ConfigurableAlertDialog(
                symbol=symbol,
                score=score,
                signal=result.get("signal", ""),
                summary=result.get("summary", ""),
                alert_type=alert_type,
                rule_name=alert["rule"],
                parent=parent,
                pgpt_details=result.get("pgpt_details", {})
            )
            dialog.show()
            
            # پخش صدا
            if play_sound:
                cls._play_alert_sound(alert_type)
            
            # ثبت هشدار
            alert_manager.alert_shown(symbol, score, result.get("color", "gray"), alert_type)
            
            return True
        
        return False
    
    @classmethod
    def _play_alert_sound(cls, alert_type):
        try:
            import winsound
            sound_map = {
                "early_buy": [(1200, 300), (1500, 300), (1800, 400), (2000, 500)],
                "starting": [(1000, 400), (1300, 400)],
                "combined": [(900, 400), (1100, 400), (1300, 400)],
                "deepseek": [(1000, 500), (1200, 500)],
                "grok": [(800, 500), (1000, 500), (1200, 500)],
                "pgpt": [(900, 500), (1100, 500), (1300, 500)],
                "claude": [(800, 300), (1000, 300), (1400, 400)]
            }
            
            sounds = sound_map.get(alert_type, [(1000, 500), (1200, 500), (1500, 500)])
            for freq, duration in sounds:
                winsound.Beep(freq, duration)
        except:
            pass


# ===================================================================
# دیالوگ فیلتر پیشرفته
# ===================================================================
class AdvancedFilterDialog(QDialog):
    def __init__(self, current_filters=None, parent=None):
        super().__init__(parent)
        self.current_filters = current_filters or {}
        self.filter_widgets = {}
        self.saved_filters = {}
        self.all_filter_widgets = {}
        self.text_filter = ""
        self.setWindowTitle("🔍 فیلتر پیشرفته - همه ستون‌ها")
        self.setGeometry(100, 100, 950, 750)
        self.setStyleSheet("""
            QDialog { background-color: #f5f7fa; }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #1565C0;
                border-radius: 10px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 10px 0 10px;
                color: #1565C0;
            }
            QLineEdit, QComboBox, QTextEdit {
                padding: 5px 8px;
                border: 1px solid #90CAF9;
                border-radius: 6px;
                background: white;
            }
            QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
                border: 2px solid #1565C0;
            }
            QPushButton {
                background-color: #1565C0;
                color: white;
                padding: 8px 16px;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #0d47a1; }
            QPushButton#clear_btn { background-color: #c62828; }
            QPushButton#clear_btn:hover { background-color: #b71c1c; }
            QPushButton#apply_btn { background-color: #2e7d32; }
            QPushButton#apply_btn:hover { background-color: #1b5e20; }
            QPushButton#save_btn { background-color: #FF6B35; }
            QPushButton#save_btn:hover { background-color: #e65100; }
            QPushButton#parse_btn { background-color: #7B1FA2; }
            QPushButton#parse_btn:hover { background-color: #4A148C; }
            QScrollArea { border: none; background: transparent; }
            QCheckBox { font-weight: bold; color: #1565C0; }
            QTabWidget::pane { border: 1px solid #90CAF9; border-radius: 8px; }
            QTabBar::tab { background: #e3f2fd; padding: 8px 16px; border-radius: 6px 6px 0 0; }
            QTabBar::tab:selected { background: #1565C0; color: white; }
            QTextEdit#code_edit {
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 12px;
                background: #1e1e1e;
                color: #d4d4d4;
                border: 2px solid #1565C0;
                border-radius: 10px;
                padding: 10px;
                min-height: 200px;
            }
        """)
        
        self.initUI()
        self.load_saved_filters()
    
    def initUI(self):
        layout = QVBoxLayout(self)

        header_label = QLabel("🔍 فیلتر پیشرفته - همه ستون‌ها")
        header_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #0d47a1;")
        layout.addWidget(header_label)

        desc_label = QLabel("می‌توانید از تب 'کد متنی' برای نوشتن سریع فیلترها استفاده کنید یا از تب 'ستون‌ها' برای تنظیم دستی.")
        desc_label.setStyleSheet("color: #616161; font-size: 12px;")
        layout.addWidget(desc_label)

        tabs = QTabWidget()
        
        code_tab = QWidget()
        code_layout = QVBoxLayout(code_tab)
        
        code_desc = QLabel("📝 کد فیلتر را بنویسید. هر خط یک شرط:")
        code_desc.setStyleSheet("font-size: 11px; color: #424242;")
        code_layout.addWidget(code_desc)
        
        self.code_edit = QTextEdit()
        self.code_edit.setObjectName("code_edit")
        self.code_edit.setPlaceholderText("""
دلتا >= 0.50
دلتا <= 0.70
اهرم >= 4
اهرم <= 8
فاصله تا سررسید >= 45
فاصله تا سررسید <= 100
درصد سر به سری <= 15
حجم >= 1000
موقعیت های باز >= 2000
ارزش >= 10000000000
حباب خرید بر پایه بهترین عرضه <= 0
فاصله تا بلک شولز >= 0
نوسان پذیری ضمنی / نوسان پذیری <= 1.20
تقاضا > 0
عرضه > 0
        """.strip())
        code_layout.addWidget(self.code_edit)
        
        code_btn_layout = QHBoxLayout()
        
        parse_btn = QPushButton("🔄 اعمال کد به فیلترها")
        parse_btn.setObjectName("parse_btn")
        parse_btn.clicked.connect(self.parse_code_to_filters)
        code_btn_layout.addWidget(parse_btn)
        
        code_btn_layout.addStretch()
        
        copy_example_btn = QPushButton("📋 مثال آماده")
        copy_example_btn.clicked.connect(self.insert_example)
        code_btn_layout.addWidget(copy_example_btn)
        
        code_layout.addLayout(code_btn_layout)
        
        tabs.addTab(code_tab, "📝 کد متنی")
        
        columns_tab = QWidget()
        columns_layout = QVBoxLayout(columns_tab)
        
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel("🔎 جستجوی ستون:"))
        self.search_box = QLineEdit()
        self.search_box.setObjectName("search_box")
        self.search_box.setPlaceholderText("نام ستون را وارد کنید...")
        self.search_box.textChanged.connect(self.filter_columns)
        search_layout.addWidget(self.search_box)
        columns_layout.addLayout(search_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        
        sorted_columns = sorted(ALL_COLUMNS)
        
        for col in sorted_columns:
            group = self.create_filter_group(col)
            scroll_layout.addWidget(group)
            self.all_filter_widgets[col] = group
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        columns_layout.addWidget(scroll)
        
        tabs.addTab(columns_tab, "📋 ستون‌ها")
        
        layout.addWidget(tabs)

        btn_layout = QHBoxLayout()
        
        self.save_filter_btn = QPushButton("💾 ذخیره فیلتر")
        self.save_filter_btn.setObjectName("save_btn")
        self.save_filter_btn.clicked.connect(self.save_filter)
        btn_layout.addWidget(self.save_filter_btn)
        
        self.saved_filter_combo = QComboBox()
        self.saved_filter_combo.addItem("📂 انتخاب فیلتر ذخیره شده...")
        self.saved_filter_combo.currentIndexChanged.connect(self.load_saved_filter)
        btn_layout.addWidget(self.saved_filter_combo)
        
        btn_layout.addStretch()
        
        clear_btn = QPushButton("🗑️ پاک کردن همه")
        clear_btn.setObjectName("clear_btn")
        clear_btn.clicked.connect(self.clear_all_filters)
        btn_layout.addWidget(clear_btn)
        
        apply_btn = QPushButton("✅ اعمال فیلترها")
        apply_btn.setObjectName("apply_btn")
        apply_btn.clicked.connect(self.apply_filters)
        btn_layout.addWidget(apply_btn)
        
        cancel_btn = QPushButton("❌ لغو")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)
        
        self.load_filters_to_code()

    def load_filters_to_code(self):
        if self.current_filters:
            self.text_filter = TextFilterParser.filters_to_text(self.current_filters)
            self.code_edit.setText(self.text_filter)

    def parse_code_to_filters(self):
        text = self.code_edit.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "هشدار", "هیچ کدی وارد نشده است!")
            return
        
        parsed_filters = TextFilterParser.parse(text)
        
        if not parsed_filters:
            QMessageBox.warning(self, "هشدار", "هیچ فیلتر معتبری در کد یافت نشد!")
            return
        
        for col, filter_data in parsed_filters.items():
            if col in self.filter_widgets:
                widgets = self.filter_widgets[col]
                widgets["enable"].setChecked(True)
                widgets["condition"].setCurrentText(filter_data.get("condition", "="))
                widgets["value1"].setText(str(filter_data.get("value1", "")))
                if filter_data.get("value2"):
                    widgets["value2"].setText(str(filter_data["value2"]))
                    widgets["value2"].setVisible(True)
                else:
                    widgets["value2"].setVisible(False)
        
        self.text_filter = text
        
        QMessageBox.information(self, "موفق", f"✅ {len(parsed_filters)} فیلتر از کد اعمال شد!")
    
    def insert_example(self):
        example = """
دلتا >= 0.50
دلتا <= 0.70
اهرم >= 4
اهرم <= 8
فاصله تا سررسید >= 45
فاصله تا سررسید <= 100
درصد سر به سری <= 15
حجم >= 1000
موقعیت های باز >= 2000
ارزش >= 10000000000
حباب خرید بر پایه بهترین عرضه <= 0
فاصله تا بلک شولز >= 0
نوسان پذیری ضمنی / نوسان پذیری <= 1.20
تقاضا > 0
عرضه > 0
        """.strip()
        self.code_edit.setText(example)

    def filter_columns(self, text):
        text = text.strip().lower()
        for col, group in self.all_filter_widgets.items():
            if text and text not in col.lower():
                group.setVisible(False)
            else:
                group.setVisible(True)

    def create_filter_group(self, col_name):
        group = QGroupBox(col_name)
        group_layout = QGridLayout(group)
        
        enable_check = QCheckBox("فعال")
        enable_check.setChecked(col_name in self.current_filters)
        group_layout.addWidget(enable_check, 0, 0, 1, 4)
        
        group_layout.addWidget(QLabel("شرط:"), 1, 0)
        condition_combo = QComboBox()
        
        is_numeric = col_name in [
            "دلتا", "گاما", "تتا", "وگا", "حباب پریمیوم", "فاصله تا سررسید",
            "نوسان پذیری ضمنی", "نوسان پذیری", "فاصله تا بلک شولز",
            "% تغییر قیمت سهم پایه", "قدرت خرید", "حجم", "موقعیت های باز",
            "درصد سر به سری", "نسبت به میانگین 3 روزه", "نسبت به میانگین 5 روزه",
            "نسبت به میانگین 7 روزه", "ارزش", "قیمت اعمال", "قیمت سهم پایه",
            "%آخرین", "اهرم", "ارزش ذاتی", "ارزش زمانی", "بتای سهم پایه",
            "ضریب همبستگی", "میانگین حجم 3 روزه", "میانگین حجم 5 روزه", 
            "میانگین حجم 7 روزه", "نوسان", "قیمت سر به سری"
        ]
        
        if is_numeric:
            condition_combo.addItems([">", ">=", "=", "<=", "<", "بازه"])
        else:
            condition_combo.addItems(["شامل", "برابر", "شروع با", "پایان با"])
        
        group_layout.addWidget(condition_combo, 1, 1)
        
        value1 = QLineEdit()
        value1.setPlaceholderText("مقدار از")
        group_layout.addWidget(value1, 1, 2)
        
        value2 = QLineEdit()
        value2.setPlaceholderText("مقدار تا")
        value2.setVisible(False)
        group_layout.addWidget(value2, 1, 3)
        
        def on_condition_change(text, v1=value1, v2=value2):
            if text == "بازه":
                v2.setVisible(True)
                v1.setPlaceholderText("مقدار از")
            else:
                v2.setVisible(False)
                v1.setPlaceholderText("مقدار")
        
        condition_combo.currentTextChanged.connect(
            lambda text, v1=value1, v2=value2: on_condition_change(text, v1, v2)
        )
        
        if col_name in self.current_filters:
            filter_data = self.current_filters[col_name]
            condition_combo.setCurrentText(filter_data.get("condition", "="))
            value1.setText(str(filter_data.get("value1", "")))
            if "value2" in filter_data and filter_data["value2"]:
                value2.setText(str(filter_data["value2"]))
                value2.setVisible(True)
        
        self.filter_widgets[col_name] = {
            "condition": condition_combo,
            "value1": value1,
            "value2": value2,
            "group": group,
            "enable": enable_check
        }
        
        return group

    def load_saved_filters(self):
        try:
            if os.path.exists(FILTERS_FILE):
                with open(FILTERS_FILE, 'r', encoding='utf-8') as f:
                    self.saved_filters = json.load(f)
                    self.saved_filter_combo.clear()
                    self.saved_filter_combo.addItem("📂 انتخاب فیلتر ذخیره شده...")
                    for name in self.saved_filters.keys():
                        self.saved_filter_combo.addItem(name)
        except:
            pass
    
    def save_filter(self):
        name, ok = QInputDialog.getText(self, "💾 ذخیره فیلتر", 
            "نام فیلتر را وارد کنید:", QLineEdit.Normal, "")
        
        if not ok or not name:
            return
        
        filters = {}
        for col, widgets in self.filter_widgets.items():
            if not widgets["enable"].isChecked():
                continue
            
            condition = widgets["condition"].currentText()
            value1 = widgets["value1"].text().strip()
            value2 = widgets["value2"].text().strip()
            
            if value1:
                filters[col] = {
                    "condition": condition,
                    "value1": value1,
                    "value2": value2 if value2 else None
                }
        
        if not filters:
            text = self.code_edit.toPlainText().strip()
            if text:
                filters = TextFilterParser.parse(text)
        
        if not filters:
            QMessageBox.warning(self, "هشدار", "هیچ فیلتری فعال نیست و کد معتبری وارد نشده!")
            return
        
        self.saved_filters[name] = filters
        try:
            with open(FILTERS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.saved_filters, f, ensure_ascii=False, indent=2)
            
            self.saved_filter_combo.addItem(name)
            self.saved_filter_combo.setCurrentText(name)
            
            QMessageBox.information(self, "موفق", f"✅ فیلتر '{name}' ذخیره شد!")
        except Exception as e:
            QMessageBox.warning(self, "خطا", f"خطا در ذخیره: {e}")
    
    def load_saved_filter(self, index):
        if index <= 0:
            return
        
        name = self.saved_filter_combo.currentText()
        if name not in self.saved_filters:
            return
        
        filters = self.saved_filters[name]
        
        for col, filter_data in filters.items():
            if col in self.filter_widgets:
                widgets = self.filter_widgets[col]
                widgets["enable"].setChecked(True)
                widgets["condition"].setCurrentText(filter_data.get("condition", "="))
                widgets["value1"].setText(str(filter_data.get("value1", "")))
                if "value2" in filter_data and filter_data["value2"]:
                    widgets["value2"].setText(str(filter_data["value2"]))
                    widgets["value2"].setVisible(True)
                else:
                    widgets["value2"].setVisible(False)
        
        self.code_edit.setText(TextFilterParser.filters_to_text(filters))
        
        QMessageBox.information(self, "موفق", f"✅ فیلتر '{name}' بارگذاری شد!")

    def clear_all_filters(self):
        for col, widgets in self.filter_widgets.items():
            widgets["value1"].clear()
            widgets["value2"].clear()
            widgets["value2"].setVisible(False)
            widgets["condition"].setCurrentIndex(0)
            widgets["enable"].setChecked(False)
        self.code_edit.clear()

    def apply_filters(self):
        text = self.code_edit.toPlainText().strip()
        if text:
            parsed = TextFilterParser.parse(text)
            if parsed:
                self.current_filters = parsed
                self.accept()
                return
        
        self.current_filters = {}
        for col, widgets in self.filter_widgets.items():
            if not widgets["enable"].isChecked():
                continue
            
            condition = widgets["condition"].currentText()
            value1 = widgets["value1"].text().strip()
            value2 = widgets["value2"].text().strip()
            
            if value1:
                self.current_filters[col] = {
                    "condition": condition,
                    "value1": value1,
                    "value2": value2 if value2 else None
                }
        
        self.accept()

    def get_filters(self):
        return self.current_filters


# ===================================================================
# کلاس Thread برای بروزرسانی حجم
# ===================================================================
class VolumeUpdateThread(QThread):
    progress_update = pyqtSignal(str)
    finished = pyqtSignal(bool, str)
    
    def __init__(self):
        super().__init__()
        self.process = None
        self.running = True
    
    def run(self):
        try:
            self.progress_update.emit("🔄 در حال بروزرسانی حجم‌ها...")
            
            python_exe = sys.executable
            volapp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "volapp.py")
            
            if not os.path.exists(volapp_path):
                volapp_path = "volapp.py"
            
            self.progress_update.emit(f"📂 اجرا: {volapp_path}")
            
            try:
                self.process = subprocess.Popen(
                    [python_exe, volapp_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                )
            except:
                self.process = subprocess.Popen(
                    [python_exe, volapp_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
            
            while self.running:
                line = self.process.stdout.readline()
                if not line:
                    break
                if line.strip():
                    self.progress_update.emit(f"📊 {line.strip()}")
            
            return_code = self.process.wait()
            
            if return_code == 0:
                self.finished.emit(True, "✅ بروزرسانی حجم با موفقیت انجام شد!")
            else:
                error = self.process.stderr.read()
                self.finished.emit(False, f"❌ خطا: {error[:200]}")
                
        except Exception as e:
            self.finished.emit(False, f"❌ خطا: {str(e)}")
    
    def stop(self):
        self.running = False
        if self.process:
            try:
                self.process.terminate()
            except:
                pass


# ===================================================================
# سیستم امتیازدهی دیپ سیک (DeepSeek) - مختصر شده برای فشردگی
# ===================================================================
class DeepSeekScorer:
    WEIGHTS = {
        "مومنتوم": 25,
        "یونانی‌ها": 25,
        "قیمت‌گذاری": 20,
        "نقدشوندگی": 15,
        "زمان‌بندی": 15,
    }
    
    @classmethod
    def score_momentum(cls, row):
        score = 0
        reasons = []

        chg = safe_float(row.get("% تغییر قیمت سهم پایه", 0))
        if 0.5 <= chg <= 4.0:
            score += 40
            reasons.append(f"✅ سهم پایه {chg:.1f}% رشد داره - مومنتوم خوب")
        elif 4.0 < chg <= 7.0:
            score += 20
            reasons.append(f"⚠️ سهم پایه {chg:.1f}% رشد داره - کمی دیر برای ورود")
        elif chg > 7.0:
            score += 5
            reasons.append(f"❌ سهم پایه {chg:.1f}% - احتمالاً دیر شده، ریسک اصلاح")
        elif chg < 0:
            score += 0
            reasons.append(f"❌ سهم پایه {chg:.1f}% - مخالف جهت، ریسک بالا")
        else:
            reasons.append(f"➖ سهم پایه {chg:.1f}% - بدون حرکت خاص")

        pct_last = safe_float(row.get("%آخرین", 0))
        if pct_last > 5:
            score += 35
            reasons.append(f"✅ آپشن {pct_last:.1f}% رشد قیمتی داشته - قدرت خرید بالا")
        elif pct_last > 0:
            score += 20
            reasons.append(f"⚠️ آپشن {pct_last:.1f}% افزایش داشته - رشد ملایم")
        elif pct_last < -10:
            score += 0
            reasons.append(f"❌ آپشن {pct_last:.1f}% افت شدید داشته - خطرناک")
        else:
            reasons.append(f"➖ آپشن {pct_last:.1f}% - بدون تغییر قابل توجه")

        buying_power = safe_float(row.get("قدرت خرید", 0))
        if buying_power > 1.5:
            score += 25
            reasons.append(f"✅ قدرت خرید {buying_power:.1f} - تقاضا قوی")
        elif buying_power > 1.0:
            score += 15
            reasons.append(f"⚠️ قدرت خرید {buying_power:.1f} - تقاضا متعادل")
        else:
            reasons.append(f"❌ قدرت خرید {buying_power:.1f} - تقاضا ضعیف")

        return min(score, 100), " | ".join(reasons)

    @classmethod
    def score_greeks(cls, row):
        score = 0
        reasons = []

        delta = safe_float(row.get("دلتا", 0))
        if 0.40 <= delta <= 0.65:
            score += 40
            reasons.append(f"✅ دلتا={delta:.2f} ✓ (ایده‌آل - تعادل ریسک/بازده)")
        elif 0.30 <= delta < 0.40:
            score += 25
            reasons.append(f"⚠️ دلتا={delta:.2f} (کمی OTM - ریسک کمتر، بازده کمتر)")
        elif 0.65 < delta <= 0.80:
            score += 20
            reasons.append(f"⚠️ دلتا={delta:.2f} (کمی ITM - بازده بیشتر، ریسک بیشتر)")
        elif delta < 0.30:
            score += 5
            reasons.append(f"❌ دلتا={delta:.2f} ✗ (خیلی OTM - شانس موفقیت کم)")
        else:
            reasons.append(f"❌ دلتا={delta:.2f} ✗ (نامناسب)")

        gamma = safe_float(row.get("گاما", 0))
        if gamma > 0.05:
            score += 30
            reasons.append(f"✅ گاما={gamma:.3f} ✓ (بالا - واکنش سریع به تغییرات)")
        elif gamma > 0.02:
            score += 20
            reasons.append(f"⚠️ گاما={gamma:.3f} (متوسط - واکنش قابل قبول)")
        else:
            score += 5
            reasons.append(f"❌ گاما={gamma:.3f} (پایین - واکنش کند)")

        last_price = safe_float(row.get("آخرین", 1))
        theta = safe_float(row.get("تتا", 0))
        if last_price > 0 and theta != 0:
            theta_pct = abs(theta) / last_price * 100
            if theta_pct < 2:
                score += 20
                reasons.append(f"✅ تتا روزانه {theta_pct:.1f}% ✓ (فرسایش زمانی کم - ایده‌آل)")
            elif theta_pct < 4:
                score += 10
                reasons.append(f"⚠️ تتا روزانه {theta_pct:.1f}% (متوسط - قابل قبول)")
            else:
                reasons.append(f"❌ تتا روزانه {theta_pct:.1f}% ✗ (فرسایش بالا - خطرناک)")

        vega = safe_float(row.get("وگا", 0))
        if 0 < vega < 50:
            score += 10
            reasons.append(f"✅ وگا={vega:.1f} (مناسب - حساسیت متعادل به نوسان)")
        elif vega >= 50:
            score += 5
            reasons.append(f"⚠️ وگا={vega:.1f} (زیاد - حساس به تغییرات نوسان پذیری)")

        return min(score, 100), " | ".join(reasons)

    @classmethod
    def score_mispricing(cls, row):
        score = 0
        reasons = []

        bs_dist = safe_float(row.get("فاصله تا بلک شولز", 0))
        if bs_dist < -10:
            score += 50
            reasons.append(f"✅ قیمت {abs(bs_dist):.1f}% زیر بلک‌شولز ✓ (ارزون - فرصت خرید عالی)")
        elif -10 <= bs_dist < 0:
            score += 35
            reasons.append(f"✅ قیمت {abs(bs_dist):.1f}% زیر بلک‌شولز (فرصت خرید مناسب)")
        elif 0 <= bs_dist <= 10:
            score += 20
            reasons.append(f"⚠️ قیمت نزدیک بلک‌شولز (منصفانه - نه ارزون نه گران)")
        elif bs_dist > 10:
            score += 5
            reasons.append(f"❌ قیمت {bs_dist:.1f}% بالای بلک‌شولز ✗ (گران - ریسک اصلاح)")

        bubble_buy = safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0))
        if bubble_buy < 0:
            score += 30
            reasons.append(f"✅ حباب خرید منفی ({bubble_buy:.1f}%) ✓ (ارزون‌تر از ارزش واقعی)")
        elif bubble_buy <= 10:
            score += 20
            reasons.append(f"⚠️ حباب خرید {bubble_buy:.1f}% (قابل قبول - کمی گران)")
        elif bubble_buy <= 25:
            score += 10
            reasons.append(f"⚠️ حباب خرید {bubble_buy:.1f}% (کمی گران - ریسک دارد)")
        else:
            reasons.append(f"❌ حباب خرید {bubble_buy:.1f}% ✗ (خیلی گران - ریسک بالا)")

        iv = safe_float(row.get("نوسان پذیری ضمنی", 0))
        hv = safe_float(row.get("نوسان پذیری", 0))
        if iv > 0 and hv > 0:
            iv_hv_ratio = iv / hv
            if iv_hv_ratio < 0.9:
                score += 20
                reasons.append(f"✅ IV/HV={iv_hv_ratio:.2f} ✓ (IV ارزون - انتظار نوسان کمتر از بازار)")
            elif iv_hv_ratio < 1.2:
                score += 10
                reasons.append(f"⚠️ IV/HV={iv_hv_ratio:.2f} (نرمال - انتظار نوسان متعادل)")
            else:
                reasons.append(f"❌ IV/HV={iv_hv_ratio:.2f} ✗ (IV گران - انتظار نوسان بالا)")

        return min(score, 100), " | ".join(reasons)

    @classmethod
    def score_liquidity(cls, row):
        score = 0
        reasons = []

        volume = safe_float(row.get("حجم", 0))
        if volume > 1000:
            score += 35
            reasons.append(f"✅ حجم {int(volume):,} ✓ (نقدشوندگی بسیار بالا)")
        elif volume > 300:
            score += 25
            reasons.append(f"⚠️ حجم {int(volume):,} (نقدشوندگی مناسب)")
        elif volume > 100:
            score += 15
            reasons.append(f"⚠️ حجم {int(volume):,} (نقدشوندگی کم)")
        else:
            reasons.append(f"❌ حجم {int(volume):,} ✗ (نقدشوندگی خیلی کم - خطر عدم نقدشوندگی)")

        oi = safe_float(row.get("موقعیت های باز", 0))
        if oi > 5000:
            score += 30
            reasons.append(f"✅ OI={int(oi):,} ✓ (عمق بازار عالی - نقدشوندگی بالا)")
        elif oi > 1000:
            score += 20
            reasons.append(f"⚠️ OI={int(oi):,} (عمق بازار متوسط)")
        elif oi > 200:
            score += 10
            reasons.append(f"⚠️ OI={int(oi):,} (عمق بازار کم)")
        else:
            reasons.append(f"❌ OI={int(oi):,} ✗ (عمق بازار خیلی کم)")

        bid = safe_float(row.get("تقاضا", 0))
        ask = safe_float(row.get("عرضه", 0))
        if bid > 0 and ask > 0:
            spread_pct = (ask - bid) / ask * 100
            if spread_pct < 5:
                score += 35
                reasons.append(f"✅ اسپرد {spread_pct:.1f}% ✓ (اسپرد کم - هزینه معامله پایین)")
            elif spread_pct < 15:
                score += 20
                reasons.append(f"⚠️ اسپرد {spread_pct:.1f}% (اسپرد قابل قبول)")
            elif spread_pct < 30:
                score += 5
                reasons.append(f"⚠️ اسپرد {spread_pct:.1f}% (اسپرد زیاد - هزینه معامله بالا)")
            else:
                reasons.append(f"❌ اسپرد {spread_pct:.1f}% ✗ (اسپرد خیلی زیاد)")

        return min(score, 100), " | ".join(reasons)

    @classmethod
    def score_timing(cls, row):
        score = 0
        reasons = []

        days_to_exp = safe_float(row.get("فاصله تا سررسید", 0))
        if 15 <= days_to_exp <= 30:
            score += 60
            reasons.append(f"✅ {int(days_to_exp)} روز تا سررسید ✓ (ایده‌آل - تعادل زمان و تتا)")
        elif 31 <= days_to_exp <= 45:
            score += 45
            reasons.append(f"⚠️ {int(days_to_exp)} روز تا سررسید (خوب - زمان کافی)")
        elif 8 <= days_to_exp < 15:
            score += 25
            reasons.append(f"⚠️ {int(days_to_exp)} روز تا سررسید ⚠ (فشار تتا - زمان کم)")
        elif days_to_exp < 8:
            score += 0
            reasons.append(f"❌ {int(days_to_exp)} روز تا سررسید ✗ (خطرناک - تتا بالا)")
        elif days_to_exp > 45:
            score += 20
            reasons.append(f"⚠️ {int(days_to_exp)} روز تا سررسید (زیاد - نقدشوندگی کمتر)")

        breakeven_pct = safe_float(row.get("درصد سر به سری", 0))
        if breakeven_pct < 5:
            score += 40
            reasons.append(f"✅ سر به سری {breakeven_pct:.1f}% ✓ (نزدیک - رسیدن به سود آسان‌تر)")
        elif breakeven_pct < 10:
            score += 25
            reasons.append(f"⚠️ سر به سری {breakeven_pct:.1f}% (متوسط - نیاز به حرکت قابل توجه)")
        elif breakeven_pct < 20:
            score += 10
            reasons.append(f"⚠️ سر به سری {breakeven_pct:.1f}% (دور - نیاز به حرکت زیاد)")
        else:
            reasons.append(f"❌ سر به سری {breakeven_pct:.1f}% ✗ (خیلی دور - شانس موفقیت کم)")

        return min(score, 100), " | ".join(reasons)

    @classmethod
    def score_volume_bonus(cls, row, volume_stats):
        if not volume_stats:
            return 0, "📊 حجم: داده‌ای برای محاسبه وجود ندارد"
        
        current_volume = safe_float(row.get("حجم", 0))
        avg_3d = volume_stats.get('avg_3d', 0)
        avg_5d = volume_stats.get('avg_5d', 0)
        avg_7d = volume_stats.get('avg_7d', 0)
        
        bonus = 0
        details = []
        
        if avg_3d > 0:
            ratio = current_volume / avg_3d
            if ratio > 1.5:
                bonus += 10
                details.append(f"✅ حجم امروز {ratio:.1f}x میانگین 3 روزه → +10")
            elif ratio > 1.2:
                bonus += 5
                details.append(f"⚠️ حجم امروز {ratio:.1f}x میانگین 3 روزه → +5")
        
        if avg_5d > 0 and current_volume > avg_5d:
            bonus += 3
            details.append(f"✅ حجم بیشتر از میانگین 5 روزه → +3")
        
        if avg_7d > 0 and current_volume > avg_7d:
            bonus += 2
            details.append(f"✅ حجم بیشتر از میانگین 7 روزه → +2")
        
        return min(bonus, 15), " | ".join(details)

    @classmethod
    def score_option(cls, row, volume_stats=None):
        contract_type = str(row.get("نوع قرارداد", "")).strip()
        if "فروش" in contract_type or "put" in contract_type.lower():
            return {
                "total_score": 0,
                "signal": "⬛ نامربوط",
                "summary": "این قرارداد Put است، فیلتر شد",
                "details": {},
                "color": "gray"
            }

        scores = {}
        details = {}

        s, r = cls.score_momentum(row)
        scores["مومنتوم"] = s
        details["مومنتوم"] = {"score": s, "reason": r}

        s, r = cls.score_greeks(row)
        scores["یونانی‌ها"] = s
        details["یونانی‌ها"] = {"score": s, "reason": r}

        s, r = cls.score_mispricing(row)
        scores["قیمت‌گذاری"] = s
        details["قیمت‌گذاری"] = {"score": s, "reason": r}

        s, r = cls.score_liquidity(row)
        scores["نقدشوندگی"] = s
        details["نقدشوندگی"] = {"score": s, "reason": r}

        s, r = cls.score_timing(row)
        scores["زمان‌بندی"] = s
        details["زمان‌بندی"] = {"score": s, "reason": r}

        volume_bonus, volume_reason = cls.score_volume_bonus(row, volume_stats)
        scores["بونوس حجم"] = volume_bonus
        details["بونوس حجم"] = {"score": volume_bonus, "reason": volume_reason}

        total = 0
        for key, weight in cls.WEIGHTS.items():
            total += scores.get(key, 0) * weight / 100
        
        total = round(total, 1)
        total = min(total + volume_bonus, 100)

        days = safe_float(row.get("فاصله تا سررسید", 0))
        disqualifiers = []
        
        if days < 8:
            disqualifiers.append("⛔ کمتر از ۸ روز تا سررسید")
        if safe_float(row.get("حجم", 0)) < 50:
            disqualifiers.append("⛔ حجم زیر ۵۰ - خطر عدم نقدشوندگی")
        if safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0)) > 50:
            disqualifiers.append("⛔ حباب خرید بیش از ۵۰٪ - خیلی گران")
        if safe_float(row.get("دلتا", 0.5)) < 0.20:
            disqualifiers.append("⛔ دلتا زیر ۰.۲۰ - شانس خیلی کم")

        if disqualifiers:
            signal = "🔴 رد شد"
            summary = " | ".join(disqualifiers)
            total = min(total, 30)
            color = "red"
        else:
            if total >= 72:
                signal = "🟢 بخر"
                if days <= 30:
                    hold_until = f"نگه دار تا {int(days * 0.6)} روز دیگه یا تا ۵۰٪ سود"
                else:
                    hold_until = f"نگه دار تا {int(days * 0.5)} روز دیگه یا تا ۵۰٪ سود"
                summary = f"✅ قرارداد مناسب | {hold_until} | حد ضرر: ۳۰٪"
                color = "green"
            elif total >= 55:
                signal = "🟡 مراقب باش"
                summary = f"⚠️ قرارداد متوسط | صبر کن یا با سایز کم بخر | حد ضرر: ۲۵٪"
                color = "yellow"
            elif total >= 40:
                signal = "🟠 ضعیف"
                summary = "❌ فعلاً نخر"
                color = "orange"
            else:
                signal = "🔴 بفروش / نخر"
                summary = "🚫 این قرارداد رو نخر"
                color = "red"

        return {
            "total_score": total,
            "signal": signal,
            "summary": summary,
            "details": details,
            "color": color
        }


# ===================================================================
# سیستم امتیازدهی گروک (GROK) - مختصر شده
# ===================================================================
class GrokScorer:
    @classmethod
    def score_valuation(cls, row):
        score = 0
        reasons = []
        
        bs_dist = safe_float(row.get("فاصله تا بلک شولز", 0))
        if bs_dist <= -8:
            score += 12
            reasons.append(f"✅ BS {bs_dist:.1f}% ≤ -8% → +12")
        elif bs_dist <= 0:
            score += 9
            reasons.append(f"✅ BS {bs_dist:.1f}% بین -8% تا 0% → +9")
        elif bs_dist <= 6:
            score += 5
            reasons.append(f"⚠️ BS {bs_dist:.1f}% بین 0% تا 6% → +5")
        elif bs_dist <= 12:
            score += 2
            reasons.append(f"⚠️ BS {bs_dist:.1f}% بین 6% تا 12% → +2")
        else:
            reasons.append(f"❌ BS {bs_dist:.1f}% > 12% → +0")
        
        bubble = safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0))
        if bubble <= 0:
            score += 8
            reasons.append(f"✅ حباب {bubble:.1f}% ≤ 0% → +8")
        elif bubble <= 5:
            score += 5
            reasons.append(f"⚠️ حباب {bubble:.1f}% بین 0% تا 5% → +5")
        elif bubble <= 12:
            score += 2
            reasons.append(f"⚠️ حباب {bubble:.1f}% بین 5% تا 12% → +2")
        else:
            reasons.append(f"❌ حباب {bubble:.1f}% > 12% → +0")
        
        iv = safe_float(row.get("نوسان پذیری ضمنی", 0))
        hv = safe_float(row.get("نوسان پذیری", 0))
        if iv > 0 and hv > 0:
            ratio = iv / hv
            if ratio <= 1.15:
                score += 12
                reasons.append(f"✅ IV/HV={ratio:.2f} ≤ 1.15 → +12")
            elif ratio <= 1.40:
                score += 7
                reasons.append(f"⚠️ IV/HV={ratio:.2f} بین 1.15 تا 1.40 → +7")
            elif ratio <= 1.80:
                score += 3
                reasons.append(f"⚠️ IV/HV={ratio:.2f} بین 1.40 تا 1.80 → +3")
            else:
                reasons.append(f"❌ IV/HV={ratio:.2f} > 1.80 → +0")
        
        return min(score, 32), " | ".join(reasons) if reasons else "اطلاعات کافی نیست"

    @classmethod
    def score_momentum_early(cls, row, volume_stats):
        score = 0
        reasons = []
        
        chg = safe_float(row.get("% تغییر قیمت سهم پایه", 0))
        if 0.7 <= chg <= 2.8:
            score += 9
            reasons.append(f"✅ تغییر سهم {chg:.1f}% بین 0.7%-2.8% → +9")
        elif 2.8 < chg <= 4.5:
            score += 5
            reasons.append(f"⚠️ تغییر سهم {chg:.1f}% بین 2.8%-4.5% → +5")
        elif chg > 4.5:
            score += 2
            reasons.append(f"⚠️ تغییر سهم {chg:.1f}% > 4.5% → +2")
        elif chg < 0:
            score += 0
            reasons.append(f"❌ تغییر سهم {chg:.1f}% منفی → +0")
        else:
            reasons.append(f"➖ تغییر سهم {chg:.1f}% → +0")
        
        pct_last = safe_float(row.get("%آخرین", 0))
        if 0 <= pct_last <= 12:
            score += 6
            reasons.append(f"✅ رشد آپشن {pct_last:.1f}% بین 0%-12% → +6")
        elif 12 < pct_last <= 20:
            score += 3
            reasons.append(f"⚠️ رشد آپشن {pct_last:.1f}% بین 12%-20% → +3")
        elif pct_last > 20:
            score += 1
            reasons.append(f"❌ رشد آپشن {pct_last:.1f}% > 20% → +1")
        else:
            reasons.append(f"➖ رشد آپشن {pct_last:.1f}% → +0")
        
        buying_power = safe_float(row.get("قدرت خرید", 0))
        if buying_power >= 1.6:
            score += 5
            reasons.append(f"✅ قدرت خرید {buying_power:.1f} ≥ 1.6 → +5")
        elif buying_power >= 1.3:
            score += 3
            reasons.append(f"⚠️ قدرت خرید {buying_power:.1f} بین 1.3-1.6 → +3")
        else:
            reasons.append(f"❌ قدرت خرید {buying_power:.1f} < 1.3 → +0")
        
        if volume_stats:
            ratio_3d = volume_stats.get('ratio_3d', 0)
            if ratio_3d >= 1.8:
                score += 6
                reasons.append(f"✅ نسبت حجم 3 روزه {ratio_3d:.1f}x → +6")
            elif ratio_3d >= 1.4:
                score += 4
                reasons.append(f"⚠️ نسبت حجم 3 روزه {ratio_3d:.1f}x → +4")
            else:
                reasons.append(f"❌ نسبت حجم 3 روزه {ratio_3d:.1f}x → +0")
        
        return min(score, 26), " | ".join(reasons)

    @classmethod
    def score_contract_structure(cls, row):
        score = 0
        reasons = []
        
        delta = safe_float(row.get("دلتا", 0))
        if 0.45 <= delta <= 0.75:
            score += 7
            reasons.append(f"✅ دلتا={delta:.2f} بین 0.45-0.75 → +7")
        elif 0.75 < delta <= 0.88:
            score += 5
            reasons.append(f"⚠️ دلتا={delta:.2f} بین 0.75-0.88 → +5")
        elif 0.88 < delta <= 0.95:
            score += 3
            reasons.append(f"⚠️ دلتا={delta:.2f} بین 0.88-0.95 → +3")
        else:
            score += 1
            reasons.append(f"❌ دلتا={delta:.2f} خارج از محدوده → +1")
        
        last_price = safe_float(row.get("آخرین", 1))
        theta = safe_float(row.get("تتا", 0))
        if last_price > 0 and theta != 0:
            theta_pct = abs(theta) / last_price * 100
            if theta_pct <= 0.6:
                score += 4
                reasons.append(f"✅ تتا {theta_pct:.1f}% ≤ 0.6% → +4")
            elif theta_pct <= 0.9:
                score += 2
                reasons.append(f"⚠️ تتا {theta_pct:.1f}% بین 0.6%-0.9% → +2")
            else:
                reasons.append(f"❌ تتا {theta_pct:.1f}% > 0.9% → +0")
        
        leverage = safe_float(row.get("اهرم", 0))
        if 4 <= leverage <= 9:
            score += 4
            reasons.append(f"✅ اهرم={leverage:.1f} بین 4-9 → +4")
        elif 9 < leverage <= 14:
            score += 2
            reasons.append(f"⚠️ اهرم={leverage:.1f} بین 9-14 → +2")
        else:
            reasons.append(f"❌ اهرم={leverage:.1f} خارج از محدوده → +0")
        
        gamma = safe_float(row.get("گاما", 0))
        vega = safe_float(row.get("وگا", 0))
        extra = 0
        if gamma > 0.04:
            extra += 1.5
        if 20 < vega < 60:
            extra += 1.5
        if extra > 0:
            score += int(extra)
            reasons.append(f"✅ گاما/وگا مطلوب → +{int(extra)}")
        
        return min(score, 18), " | ".join(reasons)

    @classmethod
    def score_liquidity_grok(cls, row):
        score = 0
        reasons = []
        
        volume = safe_float(row.get("حجم", 0))
        oi = safe_float(row.get("موقعیت های باز", 0))
        
        if volume > 500:
            score += 3
            reasons.append(f"✅ حجم {int(volume):,} > 500 → +3")
        elif volume > 200:
            score += 2
            reasons.append(f"⚠️ حجم {int(volume):,} > 200 → +2")
        elif volume > 100:
            score += 1
            reasons.append(f"⚠️ حجم {int(volume):,} > 100 → +1")
        else:
            reasons.append(f"❌ حجم {int(volume):,} < 100 → +0")
        
        if oi > 2000:
            score += 3
            reasons.append(f"✅ OI {int(oi):,} > 2000 → +3")
        elif oi > 1000:
            score += 2
            reasons.append(f"⚠️ OI {int(oi):,} > 1000 → +2")
        elif oi > 500:
            score += 1
            reasons.append(f"⚠️ OI {int(oi):,} > 500 → +1")
        else:
            reasons.append(f"❌ OI {int(oi):,} < 500 → +0")
        
        bid = safe_float(row.get("تقاضا", 0))
        ask = safe_float(row.get("عرضه", 0))
        if bid > 0 and ask > 0:
            spread = (ask - bid) / ask * 100
            if spread <= 4:
                score += 5
                reasons.append(f"✅ اسپرد {spread:.1f}% ≤ 4% → +5")
            elif spread <= 7:
                score += 3
                reasons.append(f"⚠️ اسپرد {spread:.1f}% بین 4%-7% → +3")
            else:
                reasons.append(f"❌ اسپرد {spread:.1f}% > 7% → +0")
        
        if bid > 0 and ask > 0:
            demand_ratio = bid / ask if ask > 0 else 0
            if demand_ratio > 1.5:
                score += 3
                reasons.append(f"✅ نسبت تقاضا/عرضه {demand_ratio:.1f} > 1.5 → +3")
            elif demand_ratio > 1.2:
                score += 1
                reasons.append(f"⚠️ نسبت تقاضا/عرضه {demand_ratio:.1f} > 1.2 → +1")
        
        return min(score, 14), " | ".join(reasons)

    @classmethod
    def score_timing_grok(cls, row):
        score = 0
        reasons = []
        
        days = safe_float(row.get("فاصله تا سررسید", 0))
        if 22 <= days <= 38:
            score += 5
            reasons.append(f"✅ {int(days)} روز تا سررسید بین 22-38 → +5")
        elif 18 <= days < 22 or 38 < days <= 45:
            score += 3
            reasons.append(f"⚠️ {int(days)} روز تا سررسید بین 18-22 یا 38-45 → +3")
        else:
            reasons.append(f"❌ {int(days)} روز تا سررسید خارج از محدوده → +0")
        
        breakeven = safe_float(row.get("درصد سر به سری", 0))
        if breakeven <= 3.5:
            score += 5
            reasons.append(f"✅ سر به سری {breakeven:.1f}% ≤ 3.5% → +5")
        elif breakeven <= 6:
            score += 3
            reasons.append(f"⚠️ سر به سری {breakeven:.1f}% بین 3.5%-6% → +3")
        else:
            reasons.append(f"❌ سر به سری {breakeven:.1f}% > 6% → +0")
        
        return min(score, 10), " | ".join(reasons)

    @classmethod
    def score_option(cls, row, volume_stats=None):
        contract_type = str(row.get("نوع قرارداد", "")).strip()
        if "فروش" in contract_type or "put" in contract_type.lower():
            return {
                "total_score": 0,
                "signal": "⬛ نامربوط",
                "summary": "این قرارداد Put است، فیلتر شد",
                "details": {},
                "color": "gray",
                "grok_details": {}
            }

        scores = {}
        details = {}
        grok_details = {}

        s, r = cls.score_valuation(row)
        scores["ارزش‌گذاری"] = s
        details["ارزش‌گذاری"] = {"score": s, "max_score": 32, "reason": r}
        grok_details["ارزش‌گذاری"] = {"score": s, "max": 32, "reason": r}

        s, r = cls.score_momentum_early(row, volume_stats)
        scores["مومنتوم اولیه"] = s
        details["مومنتوم اولیه"] = {"score": s, "max_score": 26, "reason": r}
        grok_details["مومنتوم اولیه"] = {"score": s, "max": 26, "reason": r}

        s, r = cls.score_contract_structure(row)
        scores["ساختار قرارداد"] = s
        details["ساختار قرارداد"] = {"score": s, "max_score": 18, "reason": r}
        grok_details["ساختار قرارداد"] = {"score": s, "max": 18, "reason": r}

        s, r = cls.score_liquidity_grok(row)
        scores["نقدشوندگی"] = s
        details["نقدشوندگی"] = {"score": s, "max_score": 14, "reason": r}
        grok_details["نقدشوندگی"] = {"score": s, "max": 14, "reason": r}

        s, r = cls.score_timing_grok(row)
        scores["زمان‌بندی"] = s
        details["زمان‌بندی"] = {"score": s, "max_score": 10, "reason": r}
        grok_details["زمان‌بندی"] = {"score": s, "max": 10, "reason": r}

        total = sum(scores.values())
        total = min(total, 100)

        valuation_score = scores.get("ارزش‌گذاری", 0)
        
        if valuation_score < 20:
            total = min(total, 75)

        if total >= 92:
            signal = "🟢 خرید قوی و زودهنگام"
            summary = "با اطمینان بالا وارد شو | قبل از حرکت اصلی ۲۰٪+ پتانسیل"
            color = "green"
        elif total >= 84:
            signal = "🟢 خرید خوب"
            summary = "وارد شو | پتانسیل سود مناسب"
            color = "green"
        elif total >= 75:
            if valuation_score >= 24:
                signal = "🟡 متوسط رو به بالا"
                summary = f"فقط اگر ارزش‌گذاری ≥ ۲۴ باشد (فعلی: {valuation_score})"
                color = "yellow"
            else:
                signal = "🟡 متوسط"
                summary = "ارزش‌گذاری پایین است، با احتیاط"
                color = "yellow"
        else:
            signal = "🔴 نادیده بگیر"
            summary = "زیر ۷۵ - معمولاً نادیده بگیر"
            color = "red"

        return {
            "total_score": total,
            "signal": signal,
            "summary": summary,
            "details": details,
            "color": color,
            "grok_details": grok_details
        }


# ===================================================================
# سیستم امتیازدهی پن جی بی تی (PGPT) - مختصر شده
# ===================================================================
class PGPTScorer:
    @classmethod
    def score_underlying_movement(cls, row, contract_type):
        score = 0
        reasons = []
        
        chg = safe_float(row.get("% تغییر قیمت سهم پایه", 0))
        is_call = "خرید" in contract_type or "call" in contract_type.lower()
        
        if not is_call:
            return 0, "❌ قرارداد Put - فیلتر شد"
        
        if chg < 0:
            score = 0
            reasons.append(f"❌ تغییر سهم {chg:.1f}% منفی → 0")
        elif 0 <= chg < 1:
            score = 2
            reasons.append(f"➖ تغییر سهم {chg:.1f}% بین 0-1% → 2")
        elif 1 <= chg < 2:
            score = 6
            reasons.append(f"✅ تغییر سهم {chg:.1f}% بین 1-2% → 6")
        elif 2 <= chg < 3:
            score = 10
            reasons.append(f"✅ تغییر سهم {chg:.1f}% بین 2-3% → 10")
        elif 3 <= chg < 4:
            score = 14
            reasons.append(f"✅ تغییر سهم {chg:.1f}% بین 3-4% → 14")
        elif 4 <= chg < 5:
            score = 16
            reasons.append(f"✅ تغییر سهم {chg:.1f}% بین 4-5% → 16")
        elif 5 <= chg < 6:
            score = 14
            reasons.append(f"⚠️ تغییر سهم {chg:.1f}% بین 5-6% → 14")
        else:
            score = 8
            reasons.append(f"❌ تغییر سهم {chg:.1f}% > 6% → 8")
        
        return score, " | ".join(reasons)
    
    @classmethod
    def score_last_to_close_diff(cls, row):
        diff = safe_float(row.get("% اختلاف آخرین و پایانی سهم پایه", 0))
        
        if diff < 0:
            return 0, f"❌ اختلاف {diff:.1f}% منفی → 0"
        elif 0 <= diff < 0.5:
            return 2, f"➖ اختلاف {diff:.1f}% بین 0-0.5% → 2"
        elif 0.5 <= diff < 1:
            return 3, f"✅ اختلاف {diff:.1f}% بین 0.5-1% → 3"
        elif 1 <= diff < 2:
            return 4, f"✅ اختلاف {diff:.1f}% بین 1-2% → 4"
        else:
            return 5, f"✅ اختلاف {diff:.1f}% ≥ 2% → 5"
    
    @classmethod
    def score_option_growth(cls, row):
        pct = safe_float(row.get("%آخرین", 0))
        
        if pct < 0:
            return 0, f"❌ رشد آپشن {pct:.1f}% منفی → 0"
        elif 0 <= pct < 3:
            return 3, f"➖ رشد آپشن {pct:.1f}% بین 0-3% → 3"
        elif 3 <= pct < 6:
            return 8, f"✅ رشد آپشن {pct:.1f}% بین 3-6% → 8"
        elif 6 <= pct < 10:
            return 12, f"✅ رشد آپشن {pct:.1f}% بین 6-10% → 12"
        elif 10 <= pct < 15:
            return 10, f"⚠️ رشد آپشن {pct:.1f}% بین 10-15% → 10"
        elif 15 <= pct < 20:
            return 5, f"⚠️ رشد آپشن {pct:.1f}% بین 15-20% → 5"
        else:
            return 0, f"❌ رشد آپشن {pct:.1f}% > 20% → 0"
    
    @classmethod
    def score_volume_early(cls, row, volume_stats):
        if not volume_stats:
            return 0, "📊 حجم: داده‌ای برای محاسبه وجود ندارد"
        
        ratio_3d = volume_stats.get('ratio_3d', 0)
        current_volume = safe_float(row.get("حجم", 0))
        avg_3d = volume_stats.get('avg_3d', 0)
        
        if ratio_3d < 1:
            score = 0
            reason = f"❌ نسبت حجم {ratio_3d:.1f}x < 1 → 0"
        elif 1 <= ratio_3d < 1.3:
            score = 3
            reason = f"➖ نسبت حجم {ratio_3d:.1f}x بین 1-1.3 → 3"
        elif 1.3 <= ratio_3d < 1.7:
            score = 6
            reason = f"✅ نسبت حجم {ratio_3d:.1f}x بین 1.3-1.7 → 6"
        elif 1.7 <= ratio_3d < 2.5:
            score = 9
            reason = f"✅ نسبت حجم {ratio_3d:.1f}x بین 1.7-2.5 → 9"
        elif 2.5 <= ratio_3d < 4:
            score = 7
            reason = f"⚠️ نسبت حجم {ratio_3d:.1f}x بین 2.5-4 → 7"
        else:
            score = 4
            reason = f"⚠️ نسبت حجم {ratio_3d:.1f}x > 4 → 4"
        
        return score, f"📊 {reason} | حجم امروز: {current_volume:,.0f} | میانگین 3 روزه: {avg_3d:,.0f}"
    
    @classmethod
    def score_buying_power_early(cls, row):
        bp = safe_float(row.get("قدرت خرید", 0))
        
        if bp < 1:
            return 0, f"❌ قدرت خرید {bp:.1f} < 1 → 0"
        elif 1 <= bp < 1.2:
            return 2, f"➖ قدرت خرید {bp:.1f} بین 1-1.2 → 2"
        elif 1.2 <= bp < 1.5:
            return 4, f"✅ قدرت خرید {bp:.1f} بین 1.2-1.5 → 4"
        elif 1.5 <= bp < 1.8:
            return 6, f"✅ قدرت خرید {bp:.1f} بین 1.5-1.8 → 6"
        elif 1.8 <= bp < 2.2:
            return 8, f"✅ قدرت خرید {bp:.1f} بین 1.8-2.2 → 8"
        else:
            return 10, f"✅ قدرت خرید {bp:.1f} ≥ 2.2 → 10"
    
    @classmethod
    def score_contract_structure_early(cls, row):
        score = 0
        reasons = []
        
        delta = safe_float(row.get("دلتا", 0))
        if 0.40 <= delta < 0.50:
            score += 3
            reasons.append(f"دلتا={delta:.2f} بین 0.40-0.50 → +3")
        elif 0.50 <= delta < 0.60:
            score += 4
            reasons.append(f"دلتا={delta:.2f} بین 0.50-0.60 → +4")
        elif 0.60 <= delta < 0.70:
            score += 4
            reasons.append(f"دلتا={delta:.2f} بین 0.60-0.70 → +4")
        elif 0.70 <= delta < 0.80:
            score += 3
            reasons.append(f"دلتا={delta:.2f} بین 0.70-0.80 → +3")
        elif 0.80 <= delta <= 0.90:
            score += 2
            reasons.append(f"دلتا={delta:.2f} بین 0.80-0.90 → +2")
        else:
            reasons.append(f"دلتا={delta:.2f} خارج از محدوده → +0")
        
        gamma = safe_float(row.get("گاما", 0))
        if gamma > 0.06:
            score += 4
            reasons.append(f"گاما={gamma:.3f} > 0.06 → +4")
        elif 0.04 <= gamma <= 0.06:
            score += 3
            reasons.append(f"گاما={gamma:.3f} بین 0.04-0.06 → +3")
        elif 0.02 <= gamma < 0.04:
            score += 2
            reasons.append(f"گاما={gamma:.3f} بین 0.02-0.04 → +2")
        else:
            reasons.append(f"گاما={gamma:.3f} < 0.02 → +0")
        
        return min(score, 8), " | ".join(reasons)
    
    @classmethod
    def score_valuation_early(cls, row):
        score = 0
        reasons = []
        
        bs_dist = safe_float(row.get("فاصله تا بلک شولز", 0))
        if 0 <= bs_dist < 3:
            score += 5
            reasons.append(f"BS {bs_dist:.1f}% بین 0-3% → +5")
        elif 3 <= bs_dist < 6:
            score += 4
            reasons.append(f"BS {bs_dist:.1f}% بین 3-6% → +4")
        elif 6 <= bs_dist < 10:
            score += 2
            reasons.append(f"BS {bs_dist:.1f}% بین 6-10% → +2")
        elif 10 <= bs_dist < 15:
            score += 1
            reasons.append(f"BS {bs_dist:.1f}% بین 10-15% → +1")
        elif bs_dist >= 15:
            score += 0
            reasons.append(f"BS {bs_dist:.1f}% ≥ 15% → +0")
        else:
            score += 3
            reasons.append(f"BS {bs_dist:.1f}% منفی → +3")
        
        bubble = safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0))
        if bubble <= 0:
            score += 5
            reasons.append(f"حباب {bubble:.1f}% ≤ 0% → +5")
        elif 0 < bubble <= 3:
            score += 4
            reasons.append(f"حباب {bubble:.1f}% بین 0-3% → +4")
        elif 3 < bubble <= 6:
            score += 3
            reasons.append(f"حباب {bubble:.1f}% بین 3-6% → +3")
        elif 6 < bubble <= 8:
            score += 1
            reasons.append(f"حباب {bubble:.1f}% بین 6-8% → +1")
        else:
            score += 0
            reasons.append(f"حباب {bubble:.1f}% > 8% → +0")
        
        return min(score, 10), " | ".join(reasons)
    
    @classmethod
    def score_iv_hv_early(cls, row):
        iv = safe_float(row.get("نوسان پذیری ضمنی", 0))
        hv = safe_float(row.get("نوسان پذیری", 0))
        
        if iv <= 0 or hv <= 0:
            return 2, "⚠️ IV یا HV موجود نیست → +2"
        
        ratio = iv / hv
        
        if ratio <= 1.2:
            return 5, f"✅ IV/HV={ratio:.2f} ≤ 1.2 → +5"
        elif 1.2 < ratio <= 1.4:
            return 4, f"✅ IV/HV={ratio:.2f} بین 1.2-1.4 → +4"
        elif 1.4 < ratio <= 1.6:
            return 3, f"⚠️ IV/HV={ratio:.2f} بین 1.4-1.6 → +3"
        elif 1.6 < ratio <= 1.8:
            return 2, f"⚠️ IV/HV={ratio:.2f} بین 1.6-1.8 → +2"
        elif 1.8 < ratio <= 2.0:
            return 1, f"⚠️ IV/HV={ratio:.2f} بین 1.8-2.0 → +1"
        else:
            return 0, f"❌ IV/HV={ratio:.2f} > 2.0 → +0"
    
    @classmethod
    def score_liquidity_early(cls, row):
        score = 0
        reasons = []
        
        volume = safe_float(row.get("حجم", 0))
        oi = safe_float(row.get("موقعیت های باز", 0))
        
        if volume > 1000:
            score += 4
            reasons.append(f"حجم {int(volume):,} > 1000 → +4")
        elif volume > 300:
            score += 3
            reasons.append(f"حجم {int(volume):,} > 300 → +3")
        elif volume > 100:
            score += 2
            reasons.append(f"حجم {int(volume):,} > 100 → +2")
        else:
            reasons.append(f"حجم {int(volume):,} < 100 → +0")
        
        if oi > 5000:
            score += 3
            reasons.append(f"OI {int(oi):,} > 5000 → +3")
        elif oi > 2000:
            score += 2
            reasons.append(f"OI {int(oi):,} > 2000 → +2")
        elif oi > 500:
            score += 1
            reasons.append(f"OI {int(oi):,} > 500 → +1")
        else:
            reasons.append(f"OI {int(oi):,} < 500 → +0")
        
        bid = safe_float(row.get("تقاضا", 0))
        ask = safe_float(row.get("عرضه", 0))
        if bid > 0 and ask > 0:
            spread = (ask - bid) / ask * 100
            if spread < 5:
                score += 3
                reasons.append(f"اسپرد {spread:.1f}% < 5% → +3")
            elif spread < 15:
                score += 2
                reasons.append(f"اسپرد {spread:.1f}% < 15% → +2")
            else:
                reasons.append(f"اسپرد {spread:.1f}% > 15% → +0")
        
        return min(score, 10), " | ".join(reasons)
    
    @classmethod
    def check_early_penalties(cls, row):
        penalties = []
        total_penalty = 0
        
        pct_last = safe_float(row.get("%آخرین", 0))
        if pct_last > 20:
            penalties.append(f"رشد آپشن {pct_last:.1f}% > 20% → -20")
            total_penalty -= 20
        elif pct_last > 15:
            penalties.append(f"رشد آپشن {pct_last:.1f}% > 15% → -10")
            total_penalty -= 10
        
        bubble = safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0))
        if bubble > 15:
            penalties.append(f"حباب {bubble:.1f}% > 15% → -20")
            total_penalty -= 20
        elif bubble > 10:
            penalties.append(f"حباب {bubble:.1f}% > 10% → -10")
            total_penalty -= 10
        
        bs_dist = safe_float(row.get("فاصله تا بلک شولز", 0))
        if bs_dist > 15:
            penalties.append(f"BS {bs_dist:.1f}% > 15% → -10")
            total_penalty -= 10
        
        chg = safe_float(row.get("% تغییر قیمت سهم پایه", 0))
        if chg > 6:
            penalties.append(f"تغییر سهم {chg:.1f}% > 6% → -5")
            total_penalty -= 5
        
        return total_penalty, " | ".join(penalties)
    
    @classmethod
    def score_option(cls, row, volume_stats=None):
        contract_type = str(row.get("نوع قرارداد", "")).strip()
        if "فروش" in contract_type or "put" in contract_type.lower():
            return {
                "total_score": 0,
                "signal": "⬛ نامربوط",
                "summary": "این قرارداد Put است، فیلتر شد",
                "details": {},
                "color": "gray",
                "pgpt_details": {},
                "exit_conditions": None
            }
        
        scores = {}
        details = {}
        pgpt_details = {}
        
        s, r = cls.score_underlying_movement(row, contract_type)
        scores["حرکت سهم پایه"] = s
        details["حرکت سهم پایه"] = {"score": s, "max_score": 20, "reason": r}
        pgpt_details["حرکت سهم پایه"] = {"score": s, "max": 20, "reason": r}
        
        s, r = cls.score_last_to_close_diff(row)
        scores["اختلاف آخرین/پایانی"] = s
        details["اختلاف آخرین/پایانی"] = {"score": s, "max_score": 5, "reason": r}
        pgpt_details["اختلاف آخرین/پایانی"] = {"score": s, "max": 5, "reason": r}
        
        s, r = cls.score_option_growth(row)
        scores["رشد آپشن"] = s
        details["رشد آپشن"] = {"score": s, "max_score": 12, "reason": r}
        pgpt_details["رشد آپشن"] = {"score": s, "max": 12, "reason": r}
        
        s, r = cls.score_volume_early(row, volume_stats)
        scores["حجم"] = s
        details["حجم"] = {"score": s, "max_score": 9, "reason": r}
        pgpt_details["حجم"] = {"score": s, "max": 9, "reason": r}
        
        s, r = cls.score_buying_power_early(row)
        scores["قدرت خرید"] = s
        details["قدرت خرید"] = {"score": s, "max_score": 10, "reason": r}
        pgpt_details["قدرت خرید"] = {"score": s, "max": 10, "reason": r}
        
        s, r = cls.score_contract_structure_early(row)
        scores["ساختار آپشن"] = s
        details["ساختار آپشن"] = {"score": s, "max_score": 8, "reason": r}
        pgpt_details["ساختار آپشن"] = {"score": s, "max": 8, "reason": r}
        
        s, r = cls.score_valuation_early(row)
        scores["ارزش‌گذاری"] = s
        details["ارزش‌گذاری"] = {"score": s, "max_score": 10, "reason": r}
        pgpt_details["ارزش‌گذاری"] = {"score": s, "max": 10, "reason": r}
        
        s, r = cls.score_iv_hv_early(row)
        scores["IV/HV"] = s
        details["IV/HV"] = {"score": s, "max_score": 5, "reason": r}
        pgpt_details["IV/HV"] = {"score": s, "max": 5, "reason": r}
        
        s, r = cls.score_liquidity_early(row)
        scores["نقدشوندگی"] = s
        details["نقدشوندگی"] = {"score": s, "max_score": 10, "reason": r}
        pgpt_details["نقدشوندگی"] = {"score": s, "max": 10, "reason": r}
        
        total = sum(scores.values())
        
        penalty, penalty_reason = cls.check_early_penalties(row)
        total += penalty
        scores["جریمه‌ها"] = penalty
        details["جریمه‌ها"] = {"score": penalty, "max_score": 0, "reason": penalty_reason}
        pgpt_details["جریمه‌ها"] = {"score": penalty, "max": 0, "reason": penalty_reason}
        
        total = max(0, min(total, 100))
        
        if total >= 80:
            signal = "🔥 EARLY BUY"
            summary = "قرارداد در مراحل اولیه حرکت - زمان ایده‌آل برای ورود"
            color = "green"
        elif total >= 65:
            signal = "⚡ STARTING"
            summary = "حرکت شروع شده اما هنوز جا دارد - با احتیاط وارد شو"
            color = "yellow"
        elif total >= 50:
            signal = "🟠 UNDER OBSERVATION"
            summary = "قرارداد متوسط - صبر برای تأیید بیشتر"
            color = "orange"
        elif total >= 35:
            signal = "⚠️ LATE MOMENTUM"
            summary = "حرکت دیر شده - ریسک بالا"
            color = "red"
        else:
            signal = "🔴 AVOID"
            summary = "شرایط نامناسب - خرید نکن"
            color = "red"
        
        exit_conditions = [
            "1. مومنتوم سهم پایه ضعیف شود (< 2%)",
            "2. رشد آپشن به بالای 20% برسد",
            "3. حجم به شدت کاهش یابد (< میانگین 3 روزه)",
            "4. قیمت به زیر حد ضرر (15%) برسد",
            "5. حباب به بالای 15% برسد"
        ]
        
        return {
            "total_score": total,
            "signal": signal,
            "summary": summary,
            "details": details,
            "color": color,
            "pgpt_details": pgpt_details,
            "exit_conditions": exit_conditions
        }


# ===================================================================
# سیستم امتیازدهی کلود (CLAUDE) - تمرکز: «قرارداد با ارزش منصفانه»
# ===================================================================
CLAUDE_DEFAULT_PARAMS = {
    # شرایط «ارزش منصفانه» (برای سیگنال 💎 و هشدار)
    "fair_max_bs": 3.0,          # حداکثر فاصله تا بلک‌شولز (٪)
    "fair_max_bubble": 5.0,      # حداکثر حباب خرید (٪)
    "fair_max_spread": 10.0,     # حداکثر اسپرد (٪)
    "fair_min_volume": 100,      # حداقل حجم
    "alert_require_fair_value": True,
    # فیلترهای رد (هر کدام برقرار باشد → سقف امتیاز ۳۰)
    "gate_min_days": 8,
    "gate_min_volume": 50,
    "gate_max_spread": 35.0,
    "gate_max_bubble": 40.0,
    "gate_max_bs": 20.0,
    "gate_min_delta": 0.20,
    # سقف امتیاز قرارداد گران
    "expensive_below": 15,       # اگر امتیاز ارزش‌گذاری (از ۳۰) کمتر از این بود
    "expensive_cap": 69,         # سقف امتیاز کل
    # آستانه‌های سیگنال
    "t_good": 75,
    "t_watch": 60,
    "t_weak": 45,
}


class ClaudeScorer:
    """
    فلسفه: اول ارزان/منصف بودن قیمت (نسبت به بلک‌شولز، حباب و IV/HV)،
    بعد هزینه‌ی واقعی معامله (اسپرد و نقدشوندگی)، بعد واقع‌بینانه بودن
    نقطه سر به سری نسبت به حرکت مورد انتظار، و در آخر تأیید مومنتوم
    (نه تعقیب قیمت). امتیازها پیوسته‌اند (بدون پرش‌های ناگهانی).
    مجموع: ارزش 30 + هزینه/نقدشوندگی 25 + ساختار 20 + مومنتوم 15 + زمان 10
    """

    MAX = {"ارزش‌گذاری": 30, "هزینه و نقدشوندگی": 25, "ساختار": 20,
           "تأیید مومنتوم": 15, "زمان‌بندی": 10}
    _params = None

    # ---------- پارامترها (از تنظیمات برنامه) ----------
    @classmethod
    def reload_params(cls):
        cls._params = None

    @classmethod
    def params(cls):
        if cls._params is None:
            p = dict(CLAUDE_DEFAULT_PARAMS)
            try:
                saved = SettingsManager().get("claude_params", {}) or {}
                for k, v in saved.items():
                    if k in p:
                        p[k] = v
            except Exception:
                pass
            cls._params = p
        return cls._params

    @staticmethod
    def _lin(x, x0, x1, y0, y1):
        """درون‌یابی خطی بین (x0,y0) و (x1,y1) با محدود کردن دو سر"""
        if x0 == x1:
            return y1
        t = (x - x0) / (x1 - x0)
        t = max(0.0, min(1.0, t))
        return y0 + t * (y1 - y0)

    @staticmethod
    def _vol_pct(x):
        """نوسان‌پذیری را به درصد تبدیل می‌کند (0.3 → 30 ، 23.99 همان 23.99)"""
        return x if x > 1.5 else x * 100

    # ---------- بخش‌ها ----------
    @classmethod
    def score_valuation(cls, row):
        reasons, score = [], 0.0
        bs = safe_float(row.get("فاصله تا بلک شولز", 0))
        s = cls._lin(bs, -10, 15, 12, 0)
        score += s
        reasons.append(f"BS {bs:+.1f}% → {s:.1f}/12")

        bubble = safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0))
        s = cls._lin(bubble, 0, 25, 10, 0)
        score += s
        reasons.append(f"حباب {bubble:.1f}% → {s:.1f}/10")

        iv = safe_float(row.get("نوسان پذیری ضمنی", 0))
        hv = safe_float(row.get("نوسان پذیری", 0))
        if iv > 0 and hv > 0:
            r = cls._vol_pct(iv) / cls._vol_pct(hv)
            s = cls._lin(r, 0.9, 1.8, 8, 0)
            reasons.append(f"IV/HV={r:.2f} → {s:.1f}/8")
        else:
            s = 3
            reasons.append("IV/HV نامشخص → 3/8")
        score += s
        return round(min(score, 30), 1), " | ".join(reasons)

    @classmethod
    def score_cost_liquidity(cls, row):
        reasons, score = [], 0.0
        bid = safe_float(row.get("تقاضا", 0))
        ask = safe_float(row.get("عرضه", 0))
        if bid > 0 and ask > 0:
            spread = (ask - bid) / ask * 100
            s = cls._lin(spread, 3, 25, 11, 0)
            reasons.append(f"اسپرد {spread:.1f}% → {s:.1f}/11")
        else:
            s = 0
            reasons.append("صف خرید/فروش یک‌طرفه → 0/11")
        score += s

        vol = safe_float(row.get("حجم", 0))
        s = cls._lin(vol, 50, 1000, 0, 7)
        score += s
        reasons.append(f"حجم {int(vol):,} → {s:.1f}/7")

        oi = safe_float(row.get("موقعیت های باز", 0))
        s = cls._lin(oi, 200, 3000, 0, 7)
        score += s
        reasons.append(f"OI {int(oi):,} → {s:.1f}/7")
        return round(min(score, 25), 1), " | ".join(reasons)

    @classmethod
    def score_structure(cls, row):
        reasons, score = [], 0.0
        delta = safe_float(row.get("دلتا", 0))
        if 0.45 <= delta <= 0.70:
            s = 7
        elif delta < 0.45:
            s = cls._lin(delta, 0.20, 0.45, 0, 7)
        else:
            s = cls._lin(delta, 0.70, 0.95, 7, 2)
        score += s
        reasons.append(f"دلتا {delta:.2f} → {s:.1f}/7")

        be = safe_float(row.get("درصد سر به سری", 0))
        hv = safe_float(row.get("نوسان پذیری", 0))
        days = safe_float(row.get("فاصله تا سررسید", 0))
        if hv > 0 and days > 0:
            expected = cls._vol_pct(hv) * math.sqrt(days / 365.0)
            ratio = be / expected if expected > 0 else 9
            s = cls._lin(ratio, 0.4, 1.2, 8, 0)
            reasons.append(f"سر به سری {be:.1f}% در برابر حرکت مورد انتظار {expected:.1f}% → {s:.1f}/8")
        else:
            s = cls._lin(be, 3, 15, 8, 0)
            reasons.append(f"سر به سری {be:.1f}% → {s:.1f}/8")
        score += s

        last = safe_float(row.get("آخرین", 0))
        theta = safe_float(row.get("تتا", 0))
        if last > 0 and theta != 0:
            th = abs(theta) / last * 100
            s = cls._lin(th, 0.5, 4, 5, 0)
            reasons.append(f"تتا روزانه {th:.2f}% → {s:.1f}/5")
        else:
            s = 2
            reasons.append("تتا نامشخص → 2/5")
        score += s
        return round(min(score, 20), 1), " | ".join(reasons)

    @classmethod
    def score_momentum_confirm(cls, row, volume_stats):
        reasons, score = [], 0.0
        chg = safe_float(row.get("% تغییر قیمت سهم پایه", 0))
        if chg < 0:
            s = 0
        elif chg <= 3:
            s = cls._lin(chg, 0, 1, 0, 6)
        else:
            s = cls._lin(chg, 3, 6.5, 6, 1)
        score += s
        reasons.append(f"سهم پایه {chg:+.1f}% → {s:.1f}/6")

        pct = safe_float(row.get("%آخرین", 0))
        if pct < 0:
            s = cls._lin(pct, -10, 0, 0, 2)
        elif pct <= 10:
            s = 4
        else:
            s = cls._lin(pct, 10, 25, 4, 0)
        score += s
        reasons.append(f"آپشن {pct:+.1f}% → {s:.1f}/4")

        if volume_stats and volume_stats.get("avg_3d", 0) > 0:
            r = volume_stats.get("ratio_3d", 0)
            s = cls._lin(r, 0.8, 1.6, 0, 3)
            reasons.append(f"حجم {r:.1f}x میانگین 3 روزه → {s:.1f}/3")
        else:
            s = 1
            reasons.append("سابقه حجم نیست → 1/3")
        score += s

        bp = safe_float(row.get("قدرت خرید", 0))
        s = cls._lin(bp, 1.0, 1.6, 0, 2)
        score += s
        reasons.append(f"قدرت خرید {bp:.1f} → {s:.1f}/2")
        return round(min(score, 15), 1), " | ".join(reasons)

    @classmethod
    def score_timing(cls, row):
        days = safe_float(row.get("فاصله تا سررسید", 0))
        if 20 <= days <= 40:
            s = 10
        elif days < 20:
            s = cls._lin(days, 8, 20, 0, 10)
        else:
            s = cls._lin(days, 40, 90, 10, 3)
        return round(s, 1), f"{int(days)} روز تا سررسید → {s:.1f}/10"

    # ---------- امتیاز نهایی ----------
    @classmethod
    def score_option(cls, row, volume_stats=None):
        P = cls.params()
        ctype = str(row.get("نوع قرارداد", "")).strip()
        if "فروش" in ctype or "put" in ctype.lower():
            return {"total_score": 0, "signal": "⬛ نامربوط",
                    "summary": "این قرارداد Put است، فیلتر شد",
                    "details": {}, "color": "gray", "claude_details": {},
                    "fair_value": False, "gates": []}

        parts = {
            "ارزش‌گذاری": cls.score_valuation(row),
            "هزینه و نقدشوندگی": cls.score_cost_liquidity(row),
            "ساختار": cls.score_structure(row),
            "تأیید مومنتوم": cls.score_momentum_confirm(row, volume_stats),
            "زمان‌بندی": cls.score_timing(row),
        }
        details, total = {}, 0.0
        for name, (s, r) in parts.items():
            total += s
            details[name] = {"score": s, "max_score": cls.MAX[name], "reason": r}
        total = round(min(total, 100), 1)

        days = safe_float(row.get("فاصله تا سررسید", 0))
        vol = safe_float(row.get("حجم", 0))
        bid = safe_float(row.get("تقاضا", 0))
        ask = safe_float(row.get("عرضه", 0))
        spread = (ask - bid) / ask * 100 if bid > 0 and ask > 0 else 100
        bubble = safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0))
        bs = safe_float(row.get("فاصله تا بلک شولز", 0))
        delta = safe_float(row.get("دلتا", 0.5))

        gates = []
        if days < P["gate_min_days"]:
            gates.append(f"کمتر از {P['gate_min_days']} روز تا سررسید ({int(days)} روز)")
        if vol < P["gate_min_volume"]:
            gates.append(f"حجم زیر {P['gate_min_volume']}")
        if spread > P["gate_max_spread"]:
            gates.append(f"اسپرد بیش از {P['gate_max_spread']:.0f}٪ یا نبود صف خرید/فروش")
        if bubble > P["gate_max_bubble"]:
            gates.append(f"حباب بیش از {P['gate_max_bubble']:.0f}٪")
        if bs > P["gate_max_bs"]:
            gates.append(f"قیمت بیش از {P['gate_max_bs']:.0f}٪ بالاتر از بلک‌شولز ({bs:+.0f}٪)")
        if delta < P["gate_min_delta"]:
            gates.append(f"دلتا زیر {P['gate_min_delta']:.2f} ({delta:.2f})")

        val_score = parts["ارزش‌گذاری"][0]
        fair = (bs <= P["fair_max_bs"] and bubble <= P["fair_max_bubble"]
                and spread <= P["fair_max_spread"] and vol >= P["fair_min_volume"])

        if gates:
            total = min(total, 30)
            signal, color = "🔴 رد شد", "red"
            summary = "⛔ " + " | ".join(gates)
        else:
            if val_score < P["expensive_below"]:
                total = min(total, P["expensive_cap"])
            if total >= P["t_good"] and fair:
                signal, color = "💎 ارزش مناسب - خرید", "green"
                summary = "قیمت منصفانه/ارزان + اسپرد کم + سر به سری واقع‌بینانه"
            elif total >= P["t_good"]:
                signal, color = "🟢 خوب", "green"
                summary = "امتیاز بالا، ولی یکی از شروط ارزش منصفانه کامل نیست"
            elif total >= P["t_watch"]:
                signal, color = "🟡 قابل بررسی", "yellow"
                summary = "نیمه‌خوب؛ با سایز کم یا منتظر اصلاح قیمت/اسپرد"
            elif total >= P["t_weak"]:
                signal, color = "🟠 ضعیف", "orange"
                summary = "ارزش یا هزینه معامله مناسب نیست"
            else:
                signal, color = "🔴 نخر", "red"
                summary = "ریسک/بازده نامناسب"

        return {"total_score": total, "signal": signal, "summary": summary,
                "details": details, "color": color, "fair_value": fair,
                "gates": gates,
                "claude_details": {k: {"score": v["score"], "max": v["max_score"],
                                       "reason": v["reason"]} for k, v in details.items()}}


# ===================================================================
# خرید فرضی (Paper Trading) و تحلیل پرتفوی
# ===================================================================
PORTFOLIO_FILE = "portfolio.json"

PAPER_DEFAULT_PARAMS = {
    "commission_pct": 0.3,        # کارمزد هر طرف معامله (٪) - مقدار تقریبی، خودت دقیقش کن
    "stop_pct": 25.0,             # حد ضرر (٪)
    "target_pct": 40.0,           # هدف سود (٪)
    "max_days": 10,               # حداکثر روز نگهداری
    "exit_before_expiry_days": 3, # خروج وقتی این‌قدر یا کمتر به سررسید مانده
    "auto_signals": True,         # ثبت خودکار خرید فرضی هنگام هر هشدار (برای مقایسه‌ی سیستم‌ها)
    "baseline_enabled": True,     # گروه کنترل تصادفی
    "baseline_per_scan": 3,       # تعداد قرارداد کنترل در هر اسکن
    "max_open_per_source": 30,    # سقف پوزیشن باز برای هر منبع
    "reentry_days": 2,            # فاصله‌ی حداقل برای ورود دوباره‌ی همان نماد و منبع
}

PAPER_SOURCE_LABELS = {
    "manual": "دستی", "deepseek": "دیپ‌سیک", "grok": "گروک", "pgpt": "پن‌جی‌پی‌تی",
    "claude": "کلود", "combined": "ترکیبی", "early_buy": "EARLY BUY",
    "starting": "STARTING", "baseline": "کنترل (تصادفی)", "unified": "امتیاز واحد",
}
SCORE_SYSTEMS = [("deepseek", "دیپ‌سیک"), ("grok", "گروک"),
                 ("pgpt", "پن‌جی‌پی‌تی"), ("claude", "کلود")]
MIN_SAMPLE = 30   # زیر این تعداد معامله‌ی بسته‌شده، نتیجه قابل اتکا نیست

_TS = "%Y-%m-%d %H:%M:%S"


def _ts(dt):
    return dt.strftime(_TS)


def _parse_ts(s):
    return datetime.strptime(s, _TS)


def paper_category(delta):
    if delta >= 0.75:
        return "جایگزین سهم"
    if delta >= 0.35:
        return "جهت‌دار"
    return "لاتاری"


class PaperPortfolio:
    _instance = None
    _params = None

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reload_params(cls):
        cls._params = None

    @classmethod
    def params(cls):
        if cls._params is None:
            p = dict(PAPER_DEFAULT_PARAMS)
            try:
                saved = SettingsManager().get("paper_params", {}) or {}
                for k, v in saved.items():
                    if k in p:
                        p[k] = v
            except Exception:
                pass
            cls._params = p
        return cls._params

    def __init__(self, path=None):
        self.path = path or PORTFOLIO_FILE
        self.positions = []
        self.next_id = 1
        self.load()

    # ---------- ذخیره/بازیابی ----------
    def load(self):
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.positions = data.get("positions", [])
                self.next_id = data.get("next_id", len(self.positions) + 1)
        except Exception:
            self.positions = []
            self.next_id = 1

    def save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"next_id": self.next_id, "positions": self.positions},
                          f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass

    # ---------- کمکی ----------
    @staticmethod
    def _spread_pct(row):
        bid = safe_float(row.get("تقاضا", 0))
        ask = safe_float(row.get("عرضه", 0))
        return (ask - bid) / ask * 100 if bid > 0 and ask > 0 else 100.0

    @staticmethod
    def _pnl(pos, bid):
        c = pos["commission_pct"] / 100.0
        return (bid * (1 - c) / pos["entry_cost"] - 1) * 100.0

    def open_count(self, source):
        return sum(1 for p in self.positions if p["source"] == source and p["status"] == "open")

    def can_open(self, symbol, source, now=None):
        """آیا می‌شود برای این نماد/منبع پوزیشن جدید ثبت کرد؟ (برگشت: ok, دلیل)"""
        P = self.params()
        now = now or datetime.now()
        if source != "manual" and self.open_count(source) >= P["max_open_per_source"]:
            return False, "سقف پوزیشن باز این منبع پر است"
        for p in self.positions:
            if p["symbol"] != symbol or p["source"] != source:
                continue
            if p["status"] == "open":
                return False, "برای این نماد/منبع پوزیشن باز وجود دارد"
            if source != "manual":
                age = (now - _parse_ts(p["entry_time"])).total_seconds() / 86400
                if age < P["reentry_days"]:
                    return False, "ورود دوباره‌ی زودهنگام"
        return True, ""

    def open_position(self, row, source, scores, trigger="", now=None):
        """ثبت خرید فرضی. ورود به قیمت عرضه (Ask)؛ بدون عرضه یا تقاضا ثبت نمی‌شود."""
        P = self.params()
        now = now or datetime.now()
        symbol = row.get("نماد", "")
        ok, why = self.can_open(symbol, source, now)
        if not ok:
            return None, why
        ask = safe_float(row.get("عرضه", 0))
        bid = safe_float(row.get("تقاضا", 0))
        if ask <= 0:
            return None, "صف فروش (عرضه) خالی است؛ خرید ممکن نیست"
        if bid <= 0:
            return None, "صف خرید (تقاضا) خالی است؛ خروج ممکن نیست"
        c = P["commission_pct"]
        delta = safe_float(row.get("دلتا", 0))
        pos = {
            "id": self.next_id, "source": source, "trigger": trigger,
            "symbol": symbol, "underlying": row.get("سهم پایه", ""),
            "category": paper_category(delta),
            "entry_time": _ts(now), "entry_ask": ask, "entry_bid": bid,
            "entry_last": safe_float(row.get("آخرین", 0)),
            "commission_pct": c, "entry_cost": ask * (1 + c / 100.0),
            "entry_scores": {k: round(float(scores.get(k, 0)), 1) for k, _ in SCORE_SYSTEMS},
            "fair_value": bool(scores.get("fair_value", False)),
            "features": {
                "delta": delta,
                "days": safe_float(row.get("فاصله تا سررسید", 0)),
                "spread": round(self._spread_pct(row), 2),
                "bs_gap": safe_float(row.get("فاصله تا بلک شولز", 0)),
                "bubble": safe_float(row.get("حباب خرید بر پایه بهترین عرضه", 0)),
                "volume": safe_float(row.get("حجم", 0)),
                "oi": safe_float(row.get("موقعیت های باز", 0)),
                "vol_ratio_3d": round(float(scores.get("vol_ratio_3d", 0)), 2),
                "opt_chg": safe_float(row.get("%آخرین", 0)),
                "und_chg": safe_float(row.get("% تغییر قیمت سهم پایه", 0)),
            },
            "stop_pct": P["stop_pct"], "target_pct": P["target_pct"],
            "max_days": P["max_days"], "exit_before_expiry_days": P["exit_before_expiry_days"],
            "status": "open", "mark_bid": bid, "mark_time": _ts(now),
            "pnl_pct": round(self._pnl({"commission_pct": c, "entry_cost": ask * (1 + c / 100.0)}, bid), 2),
            "max_pnl": None, "min_pnl": None,
            "days_to_expiry": safe_float(row.get("فاصله تا سررسید", 0)), "miss": 0,
            "exit_time": None, "exit_bid": None, "exit_reason": "",
            "marks": {"1": None, "3": None, "5": None},
        }
        pos["max_pnl"] = pos["min_pnl"] = pos["pnl_pct"]
        self.next_id += 1
        self.positions.append(pos)
        return pos, ""

    def _close(self, pos, bid, reason, now):
        pos["status"] = "closed"
        pos["exit_time"] = _ts(now)
        pos["exit_bid"] = bid
        pos["exit_reason"] = reason
        pos["pnl_pct"] = round(self._pnl(pos, bid), 2) if bid > 0 else -100.0

    def close_manual(self, pos_id, row, now=None):
        now = now or datetime.now()
        for p in self.positions:
            if p["id"] == pos_id and p["status"] == "open":
                bid = safe_float((row or {}).get("تقاضا", 0))
                if bid <= 0:
                    return False, "الان صف خرید (تقاضا) نیست؛ فروش فرضی ممکن نیست"
                self._close(p, bid, "فروش دستی", now)
                return True, ""
        return False, "پوزیشن باز پیدا نشد"

    def update(self, rows_by_symbol, now=None):
        """به‌روزرسانی قیمت‌ها، بررسی خروج‌ها و ثبت قیمت‌های پیگیری (+۱/+۳/+۵ روز).
        برمی‌گرداند: تعداد پوزیشن‌هایی که الان بسته شدند."""
        now = now or datetime.now()
        closed_now = 0
        for pos in self.positions:
            elapsed = (now - _parse_ts(pos["entry_time"])).total_seconds() / 86400
            row = rows_by_symbol.get(pos["symbol"])
            bid = safe_float(row.get("تقاضا", 0)) if row is not None else 0.0
            pnl = self._pnl(pos, bid) if bid > 0 else None

            if row is not None:
                pos["days_to_expiry"] = safe_float(row.get("فاصله تا سررسید", pos["days_to_expiry"]))
                pos["miss"] = 0

            if pos["status"] == "open":
                if row is None:
                    pos["miss"] += 1
                    if pos["miss"] >= 3:
                        self._close(pos, pos["mark_bid"], "حذف از داده/سررسید", now)
                        closed_now += 1
                    continue
                if pnl is not None:
                    pos["mark_bid"] = bid
                    pos["mark_time"] = _ts(now)
                    pos["pnl_pct"] = round(pnl, 2)
                    pos["max_pnl"] = max(pos["max_pnl"], pos["pnl_pct"])
                    pos["min_pnl"] = min(pos["min_pnl"], pos["pnl_pct"])
                    reason = None
                    if pnl <= -pos["stop_pct"]:
                        reason = "حد ضرر"
                    elif pnl >= pos["target_pct"]:
                        reason = "هدف سود"
                    elif pos["days_to_expiry"] <= pos["exit_before_expiry_days"]:
                        reason = "نزدیک سررسید"
                    elif elapsed >= pos["max_days"]:
                        reason = "حداکثر زمان نگهداری"
                    if reason:
                        self._close(pos, bid, reason, now)
                        closed_now += 1

            # قیمت پیگیری: «اگر نگه می‌داشتیم» (برای باز و بسته)
            if pnl is not None:
                for k in ("1", "3", "5"):
                    kd = int(k)
                    if pos["marks"].get(k) is None and kd <= elapsed < kd + 1.5:
                        pos["marks"][k] = round(pnl, 2)
        return closed_now

    def delete(self, pos_id):
        self.positions = [p for p in self.positions if p["id"] != pos_id]

    def delete_closed(self):
        self.positions = [p for p in self.positions if p["status"] == "open"]


# ===================================================================
# تحلیل پرتفوی
# ===================================================================
class PaperAnalyzer:
    @staticmethod
    def _avg(v):
        return sum(v) / len(v) if v else None

    @staticmethod
    def _med(v):
        if not v:
            return None
        s = sorted(v)
        n = len(s)
        return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2

    @staticmethod
    def _f(x, nd=1, suffix=""):
        return "—" if x is None else f"{x:.{nd}f}{suffix}"

    @classmethod
    def stats(cls, items):
        closed = [p for p in items if p["status"] == "closed"]
        wins = [p["pnl_pct"] for p in closed if p["pnl_pct"] > 0]
        losses = [p["pnl_pct"] for p in closed if p["pnl_pct"] <= 0]
        cp = [p["pnl_pct"] for p in closed]
        days = []
        for p in closed:
            try:
                days.append((_parse_ts(p["exit_time"]) - _parse_ts(p["entry_time"])).total_seconds() / 86400)
            except Exception:
                pass
        return {
            "n": len(items), "closed": len(closed), "open": len(items) - len(closed),
            "win_rate": (len(wins) / len(closed) * 100) if closed else None,
            "avg_closed": cls._avg(cp), "med_closed": cls._med(cp),
            "avg_win": cls._avg(wins), "avg_loss": cls._avg(losses),
            "avg_all": cls._avg([p["pnl_pct"] for p in items]),
            "avg_days": cls._avg(days),
            "mfe": cls._avg([p["max_pnl"] for p in items if p.get("max_pnl") is not None]),
            "mae": cls._avg([p["min_pnl"] for p in items if p.get("min_pnl") is not None]),
            "m1": cls._avg([p["marks"]["1"] for p in items if p["marks"].get("1") is not None]),
            "m3": cls._avg([p["marks"]["3"] for p in items if p["marks"].get("3") is not None]),
            "m5": cls._avg([p["marks"]["5"] for p in items if p["marks"].get("5") is not None]),
        }

    @classmethod
    def losing_streak(cls, closed):
        """بیشترین تعداد باخت متوالی (بر اساس زمان خروج)"""
        seq = sorted(closed, key=lambda p: p["exit_time"] or "")
        best = cur = 0
        for p in seq:
            cur = cur + 1 if p["pnl_pct"] <= 0 else 0
            best = max(best, cur)
        return best

    @classmethod
    def build_report(cls, positions, params=None):
        params = params or PaperPortfolio.params()
        f = cls._f
        L = []
        L.append("=== گزارش تحلیل پرتفوی خرید فرضی - OPTION SENTINEL ===")
        L.append(f"تاریخ گزارش: {_ts(datetime.now())}")
        L.append(f"فرضیات: ورود=قیمت عرضه، خروج=قیمت تقاضا، کارمزد هر طرف {params['commission_pct']}٪، "
                 f"حد ضرر {params['stop_pct']}٪، هدف {params['target_pct']}٪، حداکثر {params['max_days']} روز، "
                 f"خروج در {params['exit_before_expiry_days']} روز مانده به سررسید. "
                 f"عمق دفتر سفارش در نظر گرفته نشده (فقط بهترین عرضه/تقاضا).")
        if not positions:
            L.append("\nهنوز معامله‌ای ثبت نشده است.")
            return "\n".join(L)

        s = cls.stats(positions)
        closed = [p for p in positions if p["status"] == "closed"]
        L.append("\n--- کل ---")
        L.append(f"معاملات: {s['n']} (بسته {s['closed']} | باز {s['open']})")
        L.append(f"درصد برد (بسته‌ها): {f(s['win_rate'], 0, '٪')} | میانگین نتیجه‌ی بسته‌ها: {f(s['avg_closed'], 1, '٪')} | "
                 f"میانه: {f(s['med_closed'], 1, '٪')}")
        L.append(f"میانگین سود برنده‌ها: {f(s['avg_win'], 1, '٪')} | میانگین ضرر بازنده‌ها: {f(s['avg_loss'], 1, '٪')}")
        worst = min((p["pnl_pct"] for p in closed), default=None)
        L.append(f"بدترین معامله: {f(worst, 1, '٪')} | بیشترین باخت متوالی: {cls.losing_streak(closed)} | "
                 f"میانگین روز نگهداری: {f(s['avg_days'], 1)}")
        L.append(f"بیشترین سود لحظه‌ای (MFE) میانگین: {f(s['mfe'], 1, '٪')} | بیشترین ضرر لحظه‌ای (MAE) میانگین: {f(s['mae'], 1, '٪')}")
        if s["closed"] < MIN_SAMPLE:
            L.append(f"⚠️ فقط {s['closed']} معامله‌ی بسته‌شده؛ زیر {MIN_SAMPLE} تا نتیجه‌ها می‌تواند تصادفی باشد.")

        # --- بر اساس منبع (سیستم هشدار)
        L.append("\n--- به تفکیک منبع (کدام سیستم/هشدار؟) ---")
        L.append("منبع | کل | بسته | برد٪ | میانگین بسته | میانگین همه | +1روز | +3روز | +5روز | هشدار")
        base = cls.stats([p for p in positions if p["source"] == "baseline"])
        src_order = [k for k in PAPER_SOURCE_LABELS if any(p["source"] == k for p in positions)]
        for src in src_order:
            items = [p for p in positions if p["source"] == src]
            t = cls.stats(items)
            note = ""
            if t["closed"] < MIN_SAMPLE:
                note = f"نمونه کم({t['closed']})"
            L.append(f"{PAPER_SOURCE_LABELS[src]} | {t['n']} | {t['closed']} | {f(t['win_rate'], 0)} | "
                     f"{f(t['avg_closed'])} | {f(t['avg_all'])} | {f(t['m1'])} | {f(t['m3'])} | {f(t['m5'])} | {note}")

        L.append("\n--- مقایسه با گروه کنترل (قرارداد تصادفی که فیلتر پایه را رد کرده) ---")
        if base["closed"] < MIN_SAMPLE:
            L.append(f"گروه کنترل هنوز {base['closed']} معامله‌ی بسته دارد؛ برای قضاوت حداقل {MIN_SAMPLE} لازم است.")
        for src in src_order:
            if src in ("baseline", "manual"):
                continue
            t = cls.stats([p for p in positions if p["source"] == src])
            if t["closed"] >= MIN_SAMPLE and base["closed"] >= MIN_SAMPLE:
                d = t["avg_closed"] - base["avg_closed"]
                verdict = "بهتر از کنترل" if d > 0 else "بدتر یا برابر با کنترل"
                L.append(f"{PAPER_SOURCE_LABELS[src]}: {d:+.1f} واحد درصد نسبت به کنترل → {verdict} (احتمال شانس همچنان هست)")
            else:
                L.append(f"{PAPER_SOURCE_LABELS[src]}: نمونه‌ی کافی نیست (بسته={t['closed']})")

        # --- بر اساس بازه‌ی امتیاز هر سیستم (روی همه‌ی معاملات)
        L.append("\n--- بر اساس بازه‌ی امتیاز هر سیستم در لحظه‌ی ورود (همه‌ی منبع‌ها) ---")
        L.append("سیستم | بازه | تعداد | بسته | برد٪ | میانگین نتیجه(بسته+باز)")
        for key, label in SCORE_SYSTEMS:
            for lo, hi, name in [(80, 101, "80+"), (65, 80, "65-80"), (0, 65, "زیر65")]:
                items = [p for p in positions if lo <= p["entry_scores"].get(key, 0) < hi]
                if not items:
                    continue
                t = cls.stats(items)
                L.append(f"{label} | {name} | {t['n']} | {t['closed']} | {f(t['win_rate'], 0)} | {f(t['avg_all'])}")

        # --- دسته‌بندی قرارداد
        L.append("\n--- به تفکیک نوع قرارداد ---")
        for cat in ("جایگزین سهم", "جهت‌دار", "لاتاری"):
            items = [p for p in positions if p["category"] == cat]
            if items:
                t = cls.stats(items)
                L.append(f"{cat} | کل {t['n']} | بسته {t['closed']} | برد {f(t['win_rate'], 0)}٪ | میانگین {f(t['avg_all'])}٪")

        # --- دلیل خروج
        L.append("\n--- دلیل خروج ---")
        reasons = {}
        for p in closed:
            reasons.setdefault(p["exit_reason"] or "—", []).append(p["pnl_pct"])
        for r, v in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
            L.append(f"{r}: {len(v)} بار | میانگین {sum(v) / len(v):.1f}٪")

        # --- داده‌ی خام
        L.append("\n--- معاملات (آخرین ۱۵۰ مورد) ---")
        L.append("id,source,trigger,symbol,category,entry_time,entry_ask,ds,grok,pgpt,claude,fair,delta,days,spread,bs_gap,bubble,vol3d,status,exit_reason,pnl,mfe,mae,m1,m3,m5")
        for p in positions[-150:]:
            sc, ft = p["entry_scores"], p["features"]
            m = p["marks"]
            L.append(",".join(str(x) for x in [
                p["id"], p["source"], p.get("trigger", ""), p["symbol"], p["category"], p["entry_time"],
                p["entry_ask"], sc.get("deepseek"), sc.get("grok"), sc.get("pgpt"), sc.get("claude"),
                int(p.get("fair_value", False)), ft.get("delta"), ft.get("days"), ft.get("spread"),
                ft.get("bs_gap"), ft.get("bubble"), ft.get("vol_ratio_3d"), p["status"], p["exit_reason"],
                p["pnl_pct"], p.get("max_pnl"), p.get("min_pnl"), m.get("1"), m.get("3"), m.get("5")]))
        return "\n".join(L)

    @classmethod
    def csv_rows(cls, positions):
        header = ["id", "source", "trigger", "symbol", "category", "entry_time", "entry_ask", "deepseek", "grok",
                  "pgpt", "claude", "fair_value", "delta", "days", "spread", "bs_gap", "bubble", "vol_ratio_3d",
                  "status", "exit_time", "exit_reason", "pnl_pct", "max_pnl", "min_pnl", "m1", "m3", "m5"]
        rows = [header]
        for p in positions:
            sc, ft, m = p["entry_scores"], p["features"], p["marks"]
            rows.append([p["id"], p["source"], p.get("trigger", ""), p["symbol"], p["category"], p["entry_time"],
                         p["entry_ask"], sc.get("deepseek"), sc.get("grok"), sc.get("pgpt"), sc.get("claude"),
                         int(p.get("fair_value", False)), ft.get("delta"), ft.get("days"), ft.get("spread"),
                         ft.get("bs_gap"), ft.get("bubble"), ft.get("vol_ratio_3d"), p["status"], p["exit_time"],
                         p["exit_reason"], p["pnl_pct"], p.get("max_pnl"), p.get("min_pnl"),
                         m.get("1"), m.get("3"), m.get("5")])
        return rows


# ===================================================================
# Data Cache
# ===================================================================
class DataCache:
    @staticmethod
    def load():
        if not os.path.exists(CACHE_FILE):
            return None
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                timestamp = datetime.fromisoformat(data['timestamp'])
                if datetime.now() - timestamp < timedelta(minutes=CACHE_DURATION_MINUTES):
                    return data['data']
        except:
            pass
        return None

    @staticmethod
    def save(data):
        try:
            with open(CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump({
                    'timestamp': datetime.now().isoformat(),
                    'data': data
                }, f, ensure_ascii=False, indent=2)
        except:
            pass


# ===================================================================
# پیدا کردن chromedriver.exe محلی (بدون نیاز به اینترنت/VPN)
# ===================================================================
def find_chromedriver():
    """chromedriver.exe را کنار برنامه یا در مسیرهای رایج پیدا می‌کند"""
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))

    candidates = [
        os.path.join(base_dir, "chromedriver.exe"),
        os.path.join(base_dir, "chromedriver-win64", "chromedriver.exe"),
        os.path.join(os.getcwd(), "chromedriver.exe"),
        os.path.join(os.getcwd(), "chromedriver-win64", "chromedriver.exe"),
        r"C:\drivers\chromedriver.exe",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path

    raise FileNotFoundError(
        "فایل chromedriver.exe پیدا نشد.\n"
        "آن را (هم‌نسخه با Chrome نصب‌شده) در این پوشه قرار دهید:\n"
        f"{base_dir}"
    )


# ===================================================================
# Options Data Fetcher (اصلاح شده برای رفع مشکل ChromeDriver)
# ===================================================================
class OptionsDataFetcher(QThread):
    """دریافت داده از BrsApi (بدون سلنیوم و کروم‌درایور). نیازمند option_data.py کنار برنامه."""
    data_ready = pyqtSignal(list, list)
    status_update = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, force_refresh=False):
        super().__init__()
        self.running = True
        self.force_refresh = force_refresh

    def run(self):
        if not self.force_refresh:
            cached_data = DataCache.load()
            if cached_data:
                self.status_update.emit(f"✅ داده از کش ({len(cached_data)} ردیف)")
                self.data_ready.emit(cached_data, OPTIONS_COLUMNS)
                return

        self.status_update.emit("🚀 در حال دریافت داده از BrsApi...")
        try:
            # پوشه‌ی برنامه را صراحتاً به مسیر جستجو اضافه می‌کنیم
            _base = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) \
                else os.path.dirname(os.path.abspath(__file__))
            for _p in (_base, os.getcwd()):
                if _p not in sys.path:
                    sys.path.insert(0, _p)
            option_data = _import_local("option_data")
            rows, clean, report = option_data.load_options()
            if not rows:
                raise RuntimeError("هیچ قرارداد معتبری دریافت نشد")
            DataCache.save(rows)
            msg = f"✅ {report['ok']} قرارداد خوانده شد"
            if report["rejected"]:
                msg += f" | {len(report['rejected'])} ردیف ناقص نادیده گرفته شد"
            if report["with_flags"]:
                msg += f" | {report['with_flags']} مورد دارای هشدار کیفیت داده"
            self.status_update.emit(msg)
            self.data_ready.emit(rows, OPTIONS_COLUMNS)
        except Exception as e:
            self.error_occurred.emit(str(e))

    def stop(self):
        self.running = False


# ===================================================================
# کلاس OptionDetailDialog - مختصر شده
# ===================================================================
class OptionDetailDialog(QDialog):
    _score_cache = {}
    
    def __init__(self, option_data, scoring_result=None, volume_stats=None, parent=None):
        super().__init__(parent)
        self.option_data = option_data
        self.scoring_result = scoring_result
        self.volume_stats = volume_stats
        
        symbol = option_data.get("نماد", "")
        cache_key = f"{symbol}_{hash(str(option_data))}_{hash(str(volume_stats))}"
        
        if cache_key in self._score_cache:
            self.grok_result = self._score_cache[cache_key]["grok"]
            self.pgpt_result = self._score_cache[cache_key]["pgpt"]
            self.claude_result = self._score_cache[cache_key]["claude"]
        else:
            self.grok_result = GrokScorer.score_option(option_data, volume_stats) if option_data else None
            self.pgpt_result = PGPTScorer.score_option(option_data, volume_stats) if option_data else None
            self.claude_result = ClaudeScorer.score_option(option_data, volume_stats) if option_data else None
            self._score_cache[cache_key] = {
                "grok": self.grok_result,
                "pgpt": self.pgpt_result,
                "claude": self.claude_result
            }
            if len(self._score_cache) > 100:
                oldest_key = next(iter(self._score_cache))
                del self._score_cache[oldest_key]
        
        self.setWindowTitle(f"📊 تحلیل دقیق - {option_data.get('نماد', '')}")
        self.setGeometry(100, 100, 1100, 850)
        
        # استفاده از تم
        settings = SettingsManager()
        theme = settings.get_theme()
        self.apply_theme(theme)
        
        self.initUI()
    
    def apply_theme(self, theme):
        if theme == "dark":
            self.setStyleSheet("""
                QDialog { background-color: #1e1e1e; }
                QLabel { color: #e0e0e0; }
                QGroupBox { 
                    color: #e0e0e0; 
                    border: 2px solid #333;
                }
                QTableWidget { 
                    background: #2d2d2d; 
                    color: #e0e0e0;
                    border: 1px solid #444;
                }
                QHeaderView::section { 
                    background: #333; 
                    color: #e0e0e0; 
                }
                QTabWidget::pane { background: #2d2d2d; border: 1px solid #444; }
                QTabBar::tab { 
                    background: #333; 
                    color: #e0e0e0; 
                }
                QTabBar::tab:selected { background: #444; }
                QTextEdit { 
                    background: #1e1e1e; 
                    color: #d4d4d4; 
                    border: 1px solid #444;
                }
                QPushButton {
                    background-color: #333;
                    color: #e0e0e0;
                    border: 1px solid #555;
                }
                QPushButton:hover { background-color: #444; }
                QScrollArea { background: transparent; }
                QFrame#score_frame { background-color: #2d2d2d; }
                QFrame#grok_frame { background-color: #2d1e2d; border: 2px solid #7B1FA2; }
                QFrame#pgpt_frame { background-color: #1e2d1e; border: 2px solid #2E7D32; }
            """)
        else:
            self.setStyleSheet("""
                QDialog { background-color: #f5f7fa; }
                QLabel { font-size: 12px; }
                .title { font-size: 20px; font-weight: bold; color: #1565C0; }
                .section { font-size: 14px; font-weight: bold; color: #0d47a1; 
                          background-color: #e3f2fd; padding: 6px; border-radius: 5px; }
                .value { font-weight: bold; color: #1e88e5; }
                .good { color: #2e7d32; font-weight: bold; }
                .warning { color: #f57c00; font-weight: bold; }
                .danger { color: #c62828; font-weight: bold; }
                QPushButton {
                    background-color: #1565C0;
                    color: white;
                    padding: 8px 16px;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QPushButton:hover { background-color: #0d47a1; }
                QPushButton#copy_btn { background-color: #FF6B35; }
                QPushButton#copy_btn:hover { background-color: #e65100; }
                QPushButton#close_btn { background-color: #757575; }
                QPushButton#close_btn:hover { background-color: #616161; }
                QFrame#score_frame { background-color: #e3f2fd; border-radius: 10px; padding: 10px; }
                QFrame#grok_frame { background-color: #f3e5f5; border: 2px solid #7B1FA2; border-radius: 10px; padding: 10px; }
                QFrame#pgpt_frame { background-color: #e8f5e9; border: 2px solid #2E7D32; border-radius: 10px; padding: 10px; }
                QTabWidget::pane { border: 1px solid #90CAF9; border-radius: 8px; background: white; }
                QTabBar::tab { background: #e3f2fd; padding: 8px 16px; border-radius: 6px 6px 0 0; font-weight: bold; }
                QTabBar::tab:selected { background: #1565C0; color: white; }
                QScrollArea { border: none; background: transparent; }
                QTableWidget { border: 1px solid #d0d7de; border-radius: 5px; background: white; }
                QTableWidget::item { padding: 5px; }
                QHeaderView::section { background: #1565C0; color: white; padding: 5px; border: none; }
                QTextEdit { background: #1e1e1e; color: #d4d4d4; border: 2px solid #1565C0; border-radius: 10px; padding: 10px; font-family: 'Consolas', 'Courier New', monospace; font-size: 11px; }
            """)
    
    def initUI(self):
        main_layout = QVBoxLayout(self)
        
        header_widget = QWidget()
        header_layout = QHBoxLayout(header_widget)
        
        title = QLabel(f"📊 {self.option_data.get('نماد', '')} - {self.option_data.get('سهم پایه', '')}")
        title.setProperty("class", "title")
        header_layout.addWidget(title)
        header_layout.addStretch()
        
        copy_btn = QPushButton("📋 کپی تحلیل")
        copy_btn.setObjectName("copy_btn")
        copy_btn.clicked.connect(self.copy_analysis)
        header_layout.addWidget(copy_btn)
        
        close_btn = QPushButton("❌ بستن")
        close_btn.setObjectName("close_btn")
        close_btn.clicked.connect(self.close)
        header_layout.addWidget(close_btn)
        
        main_layout.addWidget(header_widget)
        
        # سه نوار امتیاز
        deepseek_frame = QFrame()
        deepseek_frame.setObjectName("score_frame")
        deepseek_layout = QHBoxLayout(deepseek_frame)
        
        deepseek_label = QLabel("🤖 دیپ سیک:")
        deepseek_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        deepseek_layout.addWidget(deepseek_label)
        
        if self.scoring_result:
            total = self.scoring_result.get("total_score", 0)
            signal = self.scoring_result.get("signal", "")
            color = "#2e7d32" if total >= 72 else "#f57f17" if total >= 55 else "#c62828"
            
            score_label = QLabel(f"امتیاز: {total:.0f}/100")
            score_label.setStyleSheet(f"font-weight: bold; font-size: 14px; color: {color};")
            deepseek_layout.addWidget(score_label)
            
            signal_label = QLabel(f"{signal}")
            signal_label.setStyleSheet(f"font-weight: bold; font-size: 14px; color: {color};")
            deepseek_layout.addWidget(signal_label)
        
        deepseek_layout.addStretch()
        main_layout.addWidget(deepseek_frame)
        
        grok_frame = QFrame()
        grok_frame.setObjectName("grok_frame")
        grok_layout = QHBoxLayout(grok_frame)
        
        grok_label = QLabel("🟣 گروک:")
        grok_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        grok_layout.addWidget(grok_label)
        
        if self.grok_result:
            total = self.grok_result.get("total_score", 0)
            signal = self.grok_result.get("signal", "")
            color = "#2e7d32" if total >= 84 else "#f57f17" if total >= 75 else "#c62828"
            
            score_label = QLabel(f"امتیاز: {total:.0f}/100")
            score_label.setStyleSheet(f"font-weight: bold; font-size: 14px; color: {color};")
            grok_layout.addWidget(score_label)
            
            signal_label = QLabel(f"{signal}")
            signal_label.setStyleSheet(f"font-weight: bold; font-size: 14px; color: {color};")
            grok_layout.addWidget(signal_label)
        
        grok_layout.addStretch()
        main_layout.addWidget(grok_frame)
        
        pgpt_frame = QFrame()
        pgpt_frame.setObjectName("pgpt_frame")
        pgpt_layout = QHBoxLayout(pgpt_frame)
        
        pgpt_label = QLabel("🧠 پن جی بی تی:")
        pgpt_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        pgpt_layout.addWidget(pgpt_label)
        
        if self.pgpt_result:
            total = self.pgpt_result.get("total_score", 0)
            signal = self.pgpt_result.get("signal", "")
            color = "#2e7d32" if total >= 80 else "#f57f17" if total >= 65 else "#c62828"
            
            score_label = QLabel(f"امتیاز: {total:.0f}/100")
            score_label.setStyleSheet(f"font-weight: bold; font-size: 14px; color: {color};")
            pgpt_layout.addWidget(score_label)
            
            signal_label = QLabel(f"{signal}")
            signal_label.setStyleSheet(f"font-weight: bold; font-size: 14px; color: {color};")
            pgpt_layout.addWidget(signal_label)
            
            summary = self.pgpt_result.get("summary", "")
            if summary:
                summary_label = QLabel(f"📝 {summary[:40]}..." if len(summary) > 40 else f"📝 {summary}")
                summary_label.setWordWrap(True)
                summary_label.setStyleSheet("font-size: 11px;")
                pgpt_layout.addWidget(summary_label)
        
        pgpt_layout.addStretch()
        main_layout.addWidget(pgpt_frame)
        
        self.tab_widget = QTabWidget()
        
        tab_deepseek = self.create_deepseek_tab()
        self.tab_widget.addTab(tab_deepseek, "🤖 دیپ سیک")
        
        tab_grok = self.create_grok_tab()
        self.tab_widget.addTab(tab_grok, "🟣 گروک")
        
        tab_pgpt = self.create_pgpt_tab()
        self.tab_widget.addTab(tab_pgpt, "🧠 پن جی بی تی")
        
        tab_claude = self.create_claude_tab()
        self.tab_widget.addTab(tab_claude, "💎 کلود")
        
        tab_contract = self.create_contract_tab()
        self.tab_widget.addTab(tab_contract, "📋 اطلاعات")
        
        tab_full = self.create_full_analysis_tab()
        self.tab_widget.addTab(tab_full, "📝 تحلیل کامل")
        
        main_layout.addWidget(self.tab_widget)
    
    def create_deepseek_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        if self.scoring_result and self.scoring_result.get("details"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll_widget = QWidget()
            scroll_layout = QVBoxLayout(scroll_widget)
            
            details = self.scoring_result["details"]
            for category, info in details.items():
                group = QGroupBox(f"{category} - {info.get('score', 0):.0f}/100")
                group_layout = QVBoxLayout(group)
                
                progress = QProgressBar()
                progress.setRange(0, 100)
                progress.setValue(int(info.get('score', 0)))
                progress.setFormat(f"{info.get('score', 0):.0f}%")
                progress.setStyleSheet("""
                    QProgressBar {
                        border: 1px solid #d0d7de;
                        border-radius: 5px;
                        height: 20px;
                        text-align: center;
                    }
                    QProgressBar::chunk {
                        background-color: #1565C0;
                        border-radius: 5px;
                    }
                """)
                group_layout.addWidget(progress)
                
                if info.get("reason"):
                    reason_label = QLabel(f"📌 {info.get('reason', '')}")
                    reason_label.setWordWrap(True)
                    reason_label.setStyleSheet("font-size: 11px; padding: 5px; background: #f8f9fa; border-radius: 5px;")
                    group_layout.addWidget(reason_label)
                
                scroll_layout.addWidget(group)
            
            scroll_layout.addStretch()
            scroll.setWidget(scroll_widget)
            layout.addWidget(scroll)
        else:
            layout.addWidget(QLabel("اطلاعات دیپ سیک موجود نیست"))
        
        return widget
    
    def create_grok_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        if self.grok_result and self.grok_result.get("grok_details"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll_widget = QWidget()
            scroll_layout = QVBoxLayout(scroll_widget)
            
            details = self.grok_result.get("grok_details", {})
            for category, info in details.items():
                score = info.get('score', 0)
                max_score = info.get('max', 100)
                reason = info.get('reason', '')
                
                group = QGroupBox(f"{category} - {score:.0f}/{max_score}")
                group_layout = QVBoxLayout(group)
                
                progress = QProgressBar()
                progress.setRange(0, max_score)
                progress.setValue(int(score))
                progress.setFormat(f"{score:.0f}/{max_score}")
                progress.setStyleSheet("""
                    QProgressBar {
                        border: 1px solid #d0d7de;
                        border-radius: 5px;
                        height: 20px;
                        text-align: center;
                    }
                    QProgressBar::chunk {
                        background-color: #7B1FA2;
                        border-radius: 5px;
                    }
                """)
                group_layout.addWidget(progress)
                
                if reason:
                    reason_label = QLabel(f"📌 {reason}")
                    reason_label.setWordWrap(True)
                    reason_label.setStyleSheet("font-size: 11px; padding: 5px; background: #f8f9fa; border-radius: 5px;")
                    group_layout.addWidget(reason_label)
                
                scroll_layout.addWidget(group)
            
            total = self.grok_result.get("total_score", 0)
            signal = self.grok_result.get("signal", "")
            summary = self.grok_result.get("summary", "")
            
            summary_group = QGroupBox("📊 نتیجه نهایی گروک")
            summary_layout = QVBoxLayout(summary_group)
            summary_layout.addWidget(QLabel(f"امتیاز کل: {total:.0f}/100"))
            summary_layout.addWidget(QLabel(f"سیگنال: {signal}"))
            summary_layout.addWidget(QLabel(f"خلاصه: {summary}"))
            scroll_layout.addWidget(summary_group)
            
            scroll_layout.addStretch()
            scroll.setWidget(scroll_widget)
            layout.addWidget(scroll)
        else:
            layout.addWidget(QLabel("اطلاعات گروک موجود نیست"))
        
        return widget
    
    def create_claude_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        res = self.claude_result
        if res and res.get("claude_details"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QWidget()
            inner_layout = QVBoxLayout(inner)
            for category, info in res["claude_details"].items():
                score = info.get("score", 0)
                mx = int(info.get("max", 100))
                group = QGroupBox(f"{category} - {score:.1f}/{mx}")
                gl = QVBoxLayout(group)
                bar = QProgressBar()
                bar.setRange(0, mx)
                bar.setValue(int(score))
                bar.setFormat(f"{score:.1f}/{mx}")
                gl.addWidget(bar)
                reason = QLabel(f"📌 {info.get('reason', '')}")
                reason.setWordWrap(True)
                reason.setStyleSheet("font-size: 11px; padding: 5px;")
                gl.addWidget(reason)
                inner_layout.addWidget(group)
            fair = "✅ بله" if res.get("fair_value") else "❌ خیر"
            sg = QGroupBox("📊 نتیجه نهایی کلود")
            sl = QVBoxLayout(sg)
            sl.addWidget(QLabel(f"امتیاز کل: {res.get('total_score', 0):.1f}/100"))
            sl.addWidget(QLabel(f"سیگنال: {res.get('signal', '')}"))
            sl.addWidget(QLabel(f"ارزش منصفانه: {fair}"))
            sl.addWidget(QLabel(f"خلاصه: {res.get('summary', '')}"))
            inner_layout.addWidget(sg)
            inner_layout.addStretch()
            scroll.setWidget(inner)
            layout.addWidget(scroll)
        else:
            layout.addWidget(QLabel("اطلاعات کلود موجود نیست"))
        return widget
    
    def create_pgpt_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        if self.pgpt_result and self.pgpt_result.get("pgpt_details"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll_widget = QWidget()
            scroll_layout = QVBoxLayout(scroll_widget)
            
            details = self.pgpt_result.get("pgpt_details", {})
            for category, info in details.items():
                score = info.get('score', 0)
                max_score = info.get('max', 100)
                reason = info.get('reason', '')
                
                group = QGroupBox(f"{category} - {score:.0f}/{max_score}")
                group_layout = QVBoxLayout(group)
                
                progress = QProgressBar()
                progress.setRange(0, max_score)
                progress.setValue(int(score))
                progress.setFormat(f"{score:.0f}/{max_score}")
                progress.setStyleSheet("""
                    QProgressBar {
                        border: 1px solid #d0d7de;
                        border-radius: 5px;
                        height: 20px;
                        text-align: center;
                    }
                    QProgressBar::chunk {
                        background-color: #2E7D32;
                        border-radius: 5px;
                    }
                """)
                group_layout.addWidget(progress)
                
                if reason:
                    reason_label = QLabel(f"📌 {reason}")
                    reason_label.setWordWrap(True)
                    reason_label.setStyleSheet("font-size: 11px; padding: 5px; background: #f8f9fa; border-radius: 5px;")
                    group_layout.addWidget(reason_label)
                
                scroll_layout.addWidget(group)
            
            total = self.pgpt_result.get("total_score", 0)
            signal = self.pgpt_result.get("signal", "")
            summary = self.pgpt_result.get("summary", "")
            
            result_group = QGroupBox("📊 نتیجه نهایی پن جی بی تی (Early Momentum)")
            result_layout = QVBoxLayout(result_group)
            result_layout.addWidget(QLabel(f"امتیاز کل: {total:.0f}/100"))
            result_layout.addWidget(QLabel(f"سیگنال: {signal}"))
            result_layout.addWidget(QLabel(f"خلاصه: {summary}"))
            scroll_layout.addWidget(result_group)
            
            exit_conditions = self.pgpt_result.get("exit_conditions", [])
            if exit_conditions:
                exit_group = QGroupBox("🚪 شرایط خروج")
                exit_layout = QVBoxLayout(exit_group)
                for condition in exit_conditions:
                    exit_layout.addWidget(QLabel(f"• {condition}"))
                scroll_layout.addWidget(exit_group)
            
            scroll_layout.addStretch()
            scroll.setWidget(scroll_widget)
            layout.addWidget(scroll)
        else:
            layout.addWidget(QLabel("اطلاعات پن جی بی تی موجود نیست"))
        
        return widget
    
    def create_contract_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        
        info_data = [
            ("نماد", self.option_data.get("نماد", "-")),
            ("نوع قرارداد", self.option_data.get("نوع قرارداد", "-")),
            ("سهم پایه", self.option_data.get("سهم پایه", "-")),
            ("وضعیت قرارداد", self.option_data.get("وضعیت قرارداد", "-")),
            ("قیمت اعمال", self.option_data.get("قیمت اعمال", "-")),
            ("قیمت سهم پایه", self.option_data.get("قیمت سهم پایه", "-")),
            ("آخرین قیمت", self.option_data.get("آخرین", "-")),
            ("بیشترین", self.option_data.get("بیشترین", "-")),
            ("کمترین", self.option_data.get("کمترین", "-")),
            ("فاصله تا سررسید", self.option_data.get("فاصله تا سررسید", "-")),
            ("سررسید", self.option_data.get("سررسید", "-")),
            ("حجم امروز", self.option_data.get("حجم", "-")),
            ("ارزش", self.option_data.get("ارزش", "-")),
            ("اندازه قرارداد", self.option_data.get("اندازه قرارداد", "-")),
            ("موقعیت های باز", self.option_data.get("موقعیت های باز", "-")),
            ("دلتا", self.option_data.get("دلتا", "-")),
            ("گاما", self.option_data.get("گاما", "-")),
            ("تتا", self.option_data.get("تتا", "-")),
            ("وگا", self.option_data.get("وگا", "-")),
            ("نوسان پذیری ضمنی", self.option_data.get("نوسان پذیری ضمنی", "-")),
            ("نوسان پذیری", self.option_data.get("نوسان پذیری", "-")),
            ("اهرم", self.option_data.get("اهرم", "-")),
            ("قدرت خرید", self.option_data.get("قدرت خرید", "-")),
        ]
        
        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["فیلد", "مقدار"])
        table.setRowCount(len(info_data))
        
        for i, (name, value) in enumerate(info_data):
            table.setItem(i, 0, QTableWidgetItem(name))
            table.setItem(i, 1, QTableWidgetItem(str(value)))
        
        table.resizeColumnsToContents()
        table.setAlternatingRowColors(True)
        scroll_layout.addWidget(table)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        return widget
    
    def create_full_analysis_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        self.analysis_edit = QTextEdit()
        self.analysis_edit.setReadOnly(True)
        self.analysis_edit.setText(self.generate_full_analysis())
        layout.addWidget(self.analysis_edit)
        
        return widget
    
    def generate_full_analysis(self):
        lines = []
        lines.append("=" * 70)
        lines.append(f"📊 تحلیل کامل قرارداد: {self.option_data.get('نماد', 'N/A')}")
        lines.append("=" * 70)
        lines.append("")
        
        lines.append("🤖 **تحلیل دیپ سیک (DeepSeek)**")
        lines.append("-" * 50)
        if self.scoring_result:
            total = self.scoring_result.get('total_score', 0)
            signal = self.scoring_result.get('signal', '')
            lines.append(f"امتیاز کل: {total:.0f}/100")
            lines.append(f"سیگنال: {signal}")
            if self.scoring_result.get('details'):
                for category, info in self.scoring_result['details'].items():
                    score = info.get('score', 0)
                    reason = info.get('reason', '')
                    lines.append(f"  {category}: {score:.0f}/100")
                    if reason:
                        lines.append(f"     {reason[:80]}...")
            lines.append("")
        
        lines.append("🟣 **تحلیل گروک (GROK)**")
        lines.append("-" * 50)
        if self.grok_result:
            total = self.grok_result.get('total_score', 0)
            signal = self.grok_result.get('signal', '')
            lines.append(f"امتیاز کل: {total:.0f}/100")
            lines.append(f"سیگنال: {signal}")
            if self.grok_result.get('grok_details'):
                for category, info in self.grok_result['grok_details'].items():
                    score = info.get('score', 0)
                    max_score = info.get('max', 100)
                    reason = info.get('reason', '')
                    lines.append(f"  {category}: {score:.0f}/{max_score}")
                    if reason:
                        lines.append(f"     {reason[:80]}...")
            lines.append("")
        
        lines.append("🧠 **تحلیل پن جی بی تی (PGPT) - Early Momentum**")
        lines.append("-" * 50)
        if self.pgpt_result:
            total = self.pgpt_result.get('total_score', 0)
            signal = self.pgpt_result.get('signal', '')
            summary = self.pgpt_result.get('summary', '')
            lines.append(f"امتیاز کل: {total:.0f}/100")
            lines.append(f"سیگنال: {signal}")
            lines.append(f"خلاصه: {summary}")
            
            if self.pgpt_result.get('pgpt_details'):
                lines.append("")
                lines.append("📊 **جزئیات امتیازدهی Early Momentum:**")
                for category, info in self.pgpt_result['pgpt_details'].items():
                    score = info.get('score', 0)
                    max_score = info.get('max', 100)
                    reason = info.get('reason', '')
                    if max_score > 0:
                        lines.append(f"  {category}: {score:.0f}/{max_score}")
                    else:
                        lines.append(f"  {category}: {score:.0f}")
                    if reason:
                        lines.append(f"     {reason}")
            
            exit_conditions = self.pgpt_result.get('exit_conditions', [])
            if exit_conditions:
                lines.append("")
                lines.append("🚪 **شرایط خروج:**")
                for condition in exit_conditions:
                    lines.append(f"  {condition}")
            
            lines.append("")
        
        lines.append("💎 **تحلیل کلود (CLAUDE) - ارزش منصفانه**")
        lines.append("-" * 50)
        if self.claude_result and self.claude_result.get('claude_details'):
            total = self.claude_result.get('total_score', 0)
            lines.append(f"امتیاز کل: {total:.1f}/100")
            lines.append(f"سیگنال: {self.claude_result.get('signal', '')}")
            lines.append(f"ارزش منصفانه: {'✅ بله' if self.claude_result.get('fair_value') else '❌ خیر'}")
            lines.append(f"خلاصه: {self.claude_result.get('summary', '')}")
            lines.append("")
            lines.append("📊 **جزئیات امتیازدهی کلود:**")
            for category, info in self.claude_result['claude_details'].items():
                lines.append(f"  {category}: {info.get('score', 0):.1f}/{int(info.get('max', 100))}")
                if info.get('reason'):
                    lines.append(f"     {info.get('reason')}")
            gates = self.claude_result.get('gates') or []
            if gates:
                lines.append("")
                lines.append("⛔ **فیلترهای ردکننده:**")
                for g in gates:
                    lines.append(f"  - {g}")
            lines.append("")
        else:
            lines.append("اطلاعات کلود موجود نیست")
            lines.append("")

        lines.append("=" * 70)
        lines.append("📌 **جمع‌بندی نهایی**")
        lines.append("-" * 50)
        
        ds_score = self.scoring_result.get('total_score', 0) if self.scoring_result else 0
        grok_score = self.grok_result.get('total_score', 0) if self.grok_result else 0
        pgpt_score = self.pgpt_result.get('total_score', 0) if self.pgpt_result else 0
        claude_ok = bool(self.claude_result and self.claude_result.get('total_score', 0) >= ClaudeScorer.params()['t_good']
                         and not self.claude_result.get('gates'))
        if claude_ok:
            lines.append("💎 کلود: امتیاز بالا و بدون فیلتر رد" + (" + ارزش منصفانه" if self.claude_result.get('fair_value') else ""))
        elif self.claude_result and self.claude_result.get('gates'):
            lines.append("⛔ کلود: قرارداد فیلتر رد شده است")
        
        if ds_score >= 72 and grok_score >= 84 and pgpt_score >= 80:
            lines.append("✅ هر سه سیستم تأیید کردند - سیگنال خرید قوی")
        elif ds_score >= 55 and grok_score >= 75 and pgpt_score >= 65:
            lines.append("⚠️ هر سه سیستم متوسط - با احتیاط")
        elif ds_score >= 72 and pgpt_score >= 80:
            lines.append("✅ دیپ سیک و پن جی بی تی تأیید کردند - خوب")
        elif grok_score >= 84 and pgpt_score >= 80:
            lines.append("✅ گروک و پن جی بی تی تأیید کردند - خوب")
        elif ds_score >= 72:
            lines.append("⚠️ فقط دیپ سیک تأیید کرد - بررسی بیشتر")
        elif grok_score >= 84:
            lines.append("⚠️ فقط گروک تأیید کرد - بررسی بیشتر")
        elif pgpt_score >= 80:
            lines.append("⚠️ فقط پن جی بی تی تأیید کرد - بررسی بیشتر")
        else:
            lines.append("❌ هر سه سیستم ضعیف هستند - خرید نکنید")
        
        lines.append("")
        lines.append("=" * 70)
        lines.append(f"📅 زمان تحلیل: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 70)
        
        return "\n".join(lines)
    
    def copy_analysis(self):
        if hasattr(self, 'analysis_edit'):
            text = self.analysis_edit.toPlainText()
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            QMessageBox.information(self, "✅ کپی شد", "تحلیل به کلیپ‌بورد کپی شد!")


# ===================================================================
# Main Window
# ===================================================================
class PortfolioDialog(QDialog):
    COLS = ["#", "منبع", "نماد", "دسته", "زمان ورود", "قیمت ورود (Ask)", "قیمت فعلی (Bid)",
            "سود/زیان ٪", "روز نگهداری", "روز تا سررسید", "وضعیت", "دلیل خروج",
            "کلود", "دیپ‌سیک", "گروک", "پن‌جی‌پی‌تی"]
    NUMERIC = {0, 5, 6, 7, 8, 9, 12, 13, 14, 15}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.setWindowTitle("🧪 پرتفوی خرید فرضی")
        self.setGeometry(100, 100, 1250, 720)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.tabs.addTab(self._build_positions_tab(), "📂 پوزیشن‌ها")
        self.tabs.addTab(self._build_report_tab(), "📊 گزارش تحلیل")
        self.refresh()

    # ---------- تب پوزیشن‌ها ----------
    def _build_positions_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(QLabel("منبع:"))
        self.src_combo = QComboBox()
        self.src_combo.addItem("همه", "")
        for k, v in PAPER_SOURCE_LABELS.items():
            self.src_combo.addItem(v, k)
        self.src_combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.src_combo)
        top.addWidget(QLabel("وضعیت:"))
        self.status_combo = QComboBox()
        for t, v in [("همه", ""), ("باز", "open"), ("بسته", "closed")]:
            self.status_combo.addItem(t, v)
        self.status_combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.status_combo)
        sell_btn = QPushButton("💰 فروش فرضی انتخاب‌شده")
        sell_btn.clicked.connect(self.sell_selected)
        top.addWidget(sell_btn)
        del_btn = QPushButton("🗑️ حذف انتخاب‌شده")
        del_btn.clicked.connect(self.delete_selected)
        top.addWidget(del_btn)
        del_closed = QPushButton("🧹 حذف همه‌ی بسته‌شده‌ها")
        del_closed.clicked.connect(self.delete_closed)
        top.addWidget(del_closed)
        top.addStretch()
        lay.addLayout(top)
        self.summary_label = QLabel("")
        self.summary_label.setStyleSheet("font-weight: bold; padding: 4px;")
        lay.addWidget(self.summary_label)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table)
        return w

    def refresh(self):
        pf = PaperPortfolio.instance()
        src = self.src_combo.currentData()
        st = self.status_combo.currentData()
        items = [p for p in pf.positions
                 if (not src or p["source"] == src) and (not st or p["status"] == st)]
        items.reverse()
        now = datetime.now()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(items))
        for r, p in enumerate(items):
            try:
                end = _parse_ts(p["exit_time"]) if p["exit_time"] else now
                held = (end - _parse_ts(p["entry_time"])).total_seconds() / 86400
            except Exception:
                held = 0
            sc = p["entry_scores"]
            cur = p["mark_bid"] if p["status"] == "open" else (p["exit_bid"] or 0)
            vals = [p["id"], PAPER_SOURCE_LABELS.get(p["source"], p["source"]), p["symbol"], p["category"],
                    p["entry_time"][5:16], round(p["entry_ask"], 2), round(cur, 2), round(p["pnl_pct"], 2),
                    round(held, 1), p["days_to_expiry"], "باز" if p["status"] == "open" else "بسته",
                    p["exit_reason"], sc.get("claude", 0), sc.get("deepseek", 0), sc.get("grok", 0), sc.get("pgpt", 0)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem()
                if c in self.NUMERIC:
                    it.setData(Qt.DisplayRole, v)
                else:
                    it.setText(str(v))
                it.setTextAlignment(Qt.AlignCenter)
                if c == 7:
                    it.setForeground(QColor("#2e7d32") if p["pnl_pct"] > 0 else QColor("#c62828"))
                self.table.setItem(r, c, it)
            self.table.item(r, 0).setData(Qt.UserRole, p["id"])
        self.table.setSortingEnabled(True)
        o = [p for p in items if p["status"] == "open"]
        c = [p for p in items if p["status"] == "closed"]
        wins = sum(1 for p in c if p["pnl_pct"] > 0)
        avg_open = sum(p["pnl_pct"] for p in o) / len(o) if o else 0
        self.summary_label.setText(
            f"نمایش {len(items)} مورد | باز: {len(o)} (میانگین سود/زیان لحظه‌ای {avg_open:+.1f}٪) | "
            f"بسته: {len(c)} (برد {wins})")

    def _selected_id(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.warning(self, "هشدار", "لطفاً یک ردیف را انتخاب کنید.")
            return None
        return self.table.item(rows[0].row(), 0).data(Qt.UserRole)

    def _after_change(self):
        PaperPortfolio.instance().save()
        self.refresh()
        if self.parent_window is not None and hasattr(self.parent_window, "update_portfolio_label"):
            self.parent_window.update_portfolio_label()

    def sell_selected(self):
        pid = self._selected_id()
        if pid is None:
            return
        pf = PaperPortfolio.instance()
        pos = next((p for p in pf.positions if p["id"] == pid), None)
        if pos is None or pos["status"] != "open":
            QMessageBox.information(self, "پرتفوی", "این پوزیشن باز نیست.")
            return
        row = None
        if self.parent_window is not None:
            row = next((r for r in self.parent_window.options_data if r.get("نماد") == pos["symbol"]), None)
        ok, msg = pf.close_manual(pid, row)
        if not ok:
            QMessageBox.warning(self, "فروش فرضی", msg)
            return
        self._after_change()

    def delete_selected(self):
        pid = self._selected_id()
        if pid is None:
            return
        if QMessageBox.question(self, "حذف", "این مورد از پرتفوی حذف شود؟") == QMessageBox.Yes:
            PaperPortfolio.instance().delete(pid)
            self._after_change()

    def delete_closed(self):
        if QMessageBox.question(self, "حذف", "همه‌ی پوزیشن‌های بسته‌شده حذف شوند؟\n(آمار تحلیل هم از بین می‌رود)") == QMessageBox.Yes:
            PaperPortfolio.instance().delete_closed()
            self._after_change()

    # ---------- تب گزارش ----------
    def _build_report_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        b1 = QPushButton("🔄 ساخت گزارش")
        b1.clicked.connect(self.build_report)
        top.addWidget(b1)
        b2 = QPushButton("📋 کپی گزارش (برای پیست در چت)")
        b2.clicked.connect(self.copy_report)
        top.addWidget(b2)
        b3 = QPushButton("💾 ذخیره CSV")
        b3.clicked.connect(self.save_csv)
        top.addWidget(b3)
        top.addStretch()
        lay.addLayout(top)
        self.report_edit = QPlainTextEdit()
        self.report_edit.setReadOnly(True)
        self.report_edit.setFont(QFont("Consolas", 10))
        lay.addWidget(self.report_edit)
        return w

    def build_report(self):
        self.report_edit.setPlainText(PaperAnalyzer.build_report(PaperPortfolio.instance().positions))

    def copy_report(self):
        if not self.report_edit.toPlainText().strip():
            self.build_report()
        QApplication.clipboard().setText(self.report_edit.toPlainText())
        QMessageBox.information(self, "کپی شد", "گزارش کپی شد؛ همان را در چت پیست کن.")

    def save_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره CSV", "portfolio_report.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerows(PaperAnalyzer.csv_rows(PaperPortfolio.instance().positions))
            QMessageBox.information(self, "ذخیره شد", f"✅ ذخیره شد:\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "خطا", str(e))

    def showEvent(self, event):
        super().showEvent(event)
        self.build_report()


def modern_qss(theme="light"):
    """ظاهر مدرن برای کل برنامه (پنجره‌ی اصلی و پنجره‌های فرزند)"""
    d = (theme == "dark")
    bg = "#0f172a" if d else "#f3f5f9"
    panel = "#1e293b" if d else "#ffffff"
    border = "#334155" if d else "#dbe2ea"
    text = "#e5e7eb" if d else "#1e293b"
    sub = "#94a3b8" if d else "#64748b"
    accent = "#3b82f6" if d else "#2563eb"
    accent2 = "#2563eb" if d else "#1d4ed8"
    head = "#273449" if d else "#eef2f7"
    alt = "#172033" if d else "#f8fafc"
    sel = "#1d4ed8" if d else "#dbeafe"
    sel_t = "#ffffff" if d else "#1e3a8a"
    return f"""
        QMainWindow, QDialog {{ background: {bg}; }}
        QLabel {{ color: {text}; }}
        QToolBar {{ background: {panel}; border-bottom: 1px solid {border}; spacing: 6px; padding: 6px; }}
        QToolButton {{ background: transparent; color: {text}; border: 1px solid transparent;
                      border-radius: 9px; padding: 7px 14px; font-weight: bold; }}
        QToolButton:hover {{ background: {head}; border: 1px solid {border}; }}
        QPushButton {{ background: {accent}; color: white; border: none; border-radius: 9px;
                      padding: 8px 16px; font-weight: bold; }}
        QPushButton:hover {{ background: {accent2}; }}
        QPushButton:disabled {{ background: {border}; color: {sub}; }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {panel}; color: {text};
                      border: 1px solid {border}; border-radius: 8px; padding: 6px 10px; }}
        QLineEdit:focus, QComboBox:focus {{ border: 1px solid {accent}; }}
        QComboBox QAbstractItemView {{ background: {panel}; color: {text};
                      selection-background-color: {sel}; selection-color: {sel_t}; }}
        QTableView, QTableWidget {{ background: {panel}; alternate-background-color: {alt}; color: {text};
                      gridline-color: {border}; border: 1px solid {border}; border-radius: 10px;
                      selection-background-color: {sel}; selection-color: {sel_t}; }}
        QHeaderView::section {{ background: {head}; color: {text}; padding: 8px; border: none;
                      border-bottom: 1px solid {border}; font-weight: bold; }}
        QFrame#info_bar {{ background: {panel}; border: 1px solid {border}; border-radius: 12px; padding: 6px; }}
        QStatusBar {{ background: {panel}; color: {sub}; }}
        QMenuBar {{ background: {panel}; color: {text}; }}
        QMenuBar::item:selected {{ background: {head}; }}
        QMenu {{ background: {panel}; color: {text}; border: 1px solid {border}; }}
        QMenu::item:selected {{ background: {sel}; color: {sel_t}; }}
        QTabWidget::pane {{ border: 1px solid {border}; border-radius: 10px; background: {panel}; }}
        QTabBar::tab {{ background: {head}; color: {sub}; padding: 9px 18px; margin: 2px;
                      border-top-left-radius: 9px; border-top-right-radius: 9px; font-weight: bold; }}
        QTabBar::tab:selected {{ background: {panel}; color: {accent}; }}
        QTextEdit {{ background: {panel}; color: {text}; border: 1px solid {border};
                      border-radius: 10px; padding: 8px; }}
        QFrame#pick {{ background: {panel}; border: 1px solid {border}; border-radius: 14px; }}
        QFrame#pick:hover {{ border: 1px solid {accent}; }}
        QLabel#pickTitle {{ color: {sub}; font-size: 12px; font-weight: bold; }}
        QLabel#pickBase {{ color: {text}; font-size: 20px; font-weight: bold; }}
        QLabel#pickScore {{ color: {accent}; font-size: 32px; font-weight: bold; }}
        QLabel#pickLine {{ color: {sub}; font-size: 11px; }}
        QLabel#dashTitle {{ color: {text}; font-size: 20px; font-weight: bold; }}
        QLabel#dashInfo {{ color: {sub}; font-size: 12px; }}
    """


class AIWorker(QThread):
    """فراخوانی هوش مصنوعی در ترد جدا تا رابط قفل نشود"""
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, prompt):
        super().__init__()
        self.prompt = prompt

    def run(self):
        try:
            self.done.emit(_import_local("ai_analyst").ask(self.prompt))
        except Exception as e:
            self.failed.emit(str(e))


class PickCard(QFrame):
    """کارت «بهترین انتخاب» (کلی یا هر دسته). با کلیک، کارت معامله‌اش باز می‌شود."""
    clicked = pyqtSignal(str, str)

    def __init__(self, title, horizon):
        super().__init__()
        self.setObjectName("pick")
        self.horizon = horizon
        self.base = None
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(150)
        lay = QVBoxLayout(self)
        lay.setSpacing(3)
        self.t = QLabel(title)
        self.t.setObjectName("pickTitle")
        top = QHBoxLayout()
        self.b = QLabel("—")
        self.b.setObjectName("pickBase")
        self.sc = QLabel("")
        self.sc.setObjectName("pickScore")
        top.addWidget(self.b)
        top.addStretch(1)
        top.addWidget(self.sc)
        self.v = QLabel("")
        self.l1 = QLabel("")
        self.l1.setObjectName("pickLine")
        self.l2 = QLabel("")
        self.l2.setObjectName("pickLine")
        self.l1.setWordWrap(True)
        self.l2.setWordWrap(True)
        lay.addWidget(self.t)
        lay.addLayout(top)
        lay.addWidget(self.v)
        lay.addWidget(self.l1)
        lay.addWidget(self.l2)
        lay.addStretch(1)

    def set_pick(self, res):
        if not res or not res.get("best"):
            self.base = None
            self.b.setText("—")
            self.sc.setText("")
            self.v.setText("فرصتی نیست")
            self.v.setStyleSheet("font-size:12px; font-weight:bold; color:#94a3b8;")
            self.l1.setText("در این دسته قرارداد قابل‌معامله‌ای پیدا نشد.")
            self.l2.setText("")
            return
        c, cd = res["best"]["contract"], res["best"]["card"]
        self.base = res["base"]
        self.b.setText(res["base"])
        self.sc.setText(f"{res['score']:.0f}")
        self.v.setText(res["verdict"])
        color = "#16a34a" if res["verdict"].startswith("🟢") else "#d97706" if res["verdict"].startswith("🟡") else "#94a3b8"
        self.v.setStyleSheet(f"font-size:12px; font-weight:bold; color:{color};")
        self.l1.setText(f"{c['symbol']}  |  اعمال {c['strike']:,.0f}  |  {c['days']:.0f} روز")
        self.l2.setText(f"ورود ≤ {cd['entry_max']:,.0f}   هدف {cd['target_price']:,.0f}   ضرر {cd['stop_price']:,.0f}")

    def mousePressEvent(self, e):
        if self.base:
            self.clicked.emit(self.base, self.horizon)
        super().mousePressEvent(e)


PLAYBOOK_HTML = """
<div dir="rtl" style="font-size:13px; line-height:1.9;">
<h3>چطور از بازار آپشن بیشترین سود ممکن را بگیریم؟</h3>
<p><b>اول یک واقعیت:</b> هیچ سیستمی سود تضمین نمی‌کند. هدف این است که <b>هزینه‌ها را کم کنیم، ضررها را کوچک نگه داریم
و فقط وقتی وارد شویم که ساختار قرارداد به نفع ماست.</b></p>

<h4>۱) انتخاب قرارداد</h4>
<ul>
<li><b>کوتاه‌مدت (۱ تا ۵ روز):</b> فقط وقتی سهم پایه جریان خرید و مومنتوم دارد. دلتا بین ۰٫۴ تا ۰٫۷؛ هزینه (اسپرد) باید کم باشد، چون زمان برای جبران ندارید.</li>
<li><b>میان‌مدت (۱ تا ۳ هفته):</b> بهترین تعادل هزینه و زمان. سررسید ۲۰ تا ۴۵ روز.</li>
<li><b>بلندمدت (۱ تا ۳ ماه):</b> دلتای بالا (۰٫۵ به بالا) یعنی جایگزین کم‌هزینه‌ی خرید خود سهم؛ ارزش‌گذاری و فرسایش زمانی مهم‌ترند.</li>
<li>از «بلیت بخت‌آزمایی» (کال خیلی خارج از اعمال و ارزان) دوری کنید؛ احتمال سودش پایین است.</li>
</ul>

<h4>۲) ورود</h4>
<ul>
<li>همیشه سفارش <b>محدود (Limit)</b>، با سقفی که برنامه نشان می‌دهد؛ هرگز بازار را «بخرید هر قیمتی» نکنید.</li>
<li>اگر صف خرید یا فروش خالی است یا اسپرد بالای ۵٪ است، وارد نشوید یا خیلی کوچک وارد شوید.</li>
<li>قبل از ورود اطلاعیه‌های کدال (تقسیم سود، افزایش سرمایه، مجمع) و وضعیت کلی بازار را نگاه کنید؛ برنامه این‌ها را نمی‌بیند.</li>
</ul>

<h4>۳) اندازه‌ی معامله</h4>
<ul>
<li>ضرر هر معامله تا حد ضرر: ۱ تا ۲٪ سرمایه. جمع پریمیوم‌های باز: حداکثر ۱۵ تا ۲۰٪ سرمایه.</li>
<li>بیشترین ضرر ممکن در خرید آپشن، کل پریمیوم است؛ پس از اول با همین عدد حساب کنید.</li>
</ul>

<h4>۴) خروج</h4>
<ul>
<li>هدف و حد ضرر را <b>قبل از ورود</b> بنویسید (کارت معامله می‌دهد) و به آن پایبند بمانید.</li>
<li>نیمی از پوزیشن را حدود ۳۰ تا ۴۰٪ سود ببندید و بقیه را با حد ضرر متحرک نگه دارید.</li>
<li>چند روز مانده به سررسید خارج شوید، مگر قصد اعمال داشته باشید. تا جایی که می‌دانم اعمال فقط در سررسید ممکن است و معمولاً با تحویل فیزیکی همراه است؛ پس سود را قبلش با فروش خود آپشن نقد کنید.</li>
</ul>

<h4>۵) اگر سهم پایه را دارید</h4>
<ul>
<li><b>کاورد کال:</b> فروش کال خارج از اعمال؛ درآمد پریمیوم، ولی سقف سود محدود می‌شود (نیازمند وجه تضمین).</li>
<li><b>پوت محافظ / کالر:</b> کف ضرر مشخص برای سهم؛ هزینه‌اش را باید بپردازید.</li>
</ul>

<h4>۶) قبل از پول واقعی</h4>
<ul>
<li>با دکمه‌ی «خرید فرضی» حداقل ۳۰ معامله‌ی بسته‌شده جمع کنید و نتیجه را با گروه کنترل (تصادفی) مقایسه کنید. فقط اگر واقعاً بهتر از شانس بود، امتیاز را جدی بگیرید.</li>
<li>این برنامه رتبه‌بندی ساختاری می‌دهد و مشاوره‌ی مالی نیست؛ تصمیم و مسئولیت نهایی با خود شماست.</li>
</ul>
</div>
"""


class DashboardDialog(QDialog):
    """🏆 داشبورد: یک امتیاز واحد برای هر سهم پایه در سه دسته‌ی کوتاه‌مدت/میان‌مدت/بلندمدت"""
    HEADERS = ["#", "سهم پایه", "امتیاز کل", "کوتاه‌مدت", "میان‌مدت", "بلندمدت", "توصیه",
               "بهترین دسته", "قرارداد", "سقف ورود", "ارزش‌گذاری"]
    HLABEL = {"short": "کوتاه‌مدت", "mid": "میان‌مدت", "long": "بلندمدت"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.A = None
        self.setWindowTitle("🏆 داشبورد پیشنهاد آپشن")
        self.resize(1320, 840)
        self.setLayoutDirection(Qt.RightToLeft)

        root = QVBoxLayout(self)
        head = QHBoxLayout()
        title = QLabel("🏆 داشبورد پیشنهاد آپشن")
        title.setObjectName("dashTitle")
        head.addWidget(title)
        head.addStretch(1)
        b1 = QPushButton("🔄 محاسبه‌ی مجدد")
        b1.clicked.connect(self.recalc)
        b2 = QPushButton("🧪 خرید فرضی")
        b2.clicked.connect(self.paper_buy)
        b3 = QPushButton("📋 کپی کارت")
        b3.clicked.connect(lambda: QApplication.clipboard().setText(self.card.toPlainText()))
        self.ai_btn = QPushButton("🤖 تحلیل هوشمند")
        self.ai_btn.clicked.connect(self.run_ai)
        for b in (b1, b2, b3, self.ai_btn):
            head.addWidget(b)
        root.addLayout(head)

        self.info = QLabel("")
        self.info.setObjectName("dashInfo")
        self.info.setWordWrap(True)
        root.addWidget(self.info)

        cards = QHBoxLayout()
        self.cards = {}
        for key, ttl in (("overall", "🏆 بهترین انتخاب کلی"), ("short", "⚡ کوتاه‌مدت"),
                         ("mid", "📆 میان‌مدت"), ("long", "🌱 بلندمدت")):
            pc = PickCard(ttl, key)
            pc.clicked.connect(self.on_pick_clicked)
            self.cards[key] = pc
            cards.addWidget(pc)
        root.addLayout(cards)

        self.tabs = QTabWidget()
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self.show_card)
        self.tabs.addTab(self.table, "📊 رتبه‌بندی سهم‌ها")

        card_page = QWidget()
        cl = QVBoxLayout(card_page)
        row = QHBoxLayout()
        row.addWidget(QLabel("دسته:"))
        self.hz = QComboBox()
        self.hz.addItems(["بهترین دسته (خودکار)", "کوتاه‌مدت", "میان‌مدت", "بلندمدت"])
        self.hz.currentIndexChanged.connect(self.show_card)
        row.addWidget(self.hz)
        row.addStretch(1)
        cl.addLayout(row)
        self.card = QTextEdit()
        self.card.setReadOnly(True)
        self.card.setLayoutDirection(Qt.RightToLeft)
        self.card.setFont(QFont("Tahoma", 10))
        cl.addWidget(self.card)
        self.tabs.addTab(card_page, "🎯 کارت معامله")

        guide = QTextEdit()
        guide.setReadOnly(True)
        guide.setLayoutDirection(Qt.RightToLeft)
        guide.setHtml(PLAYBOOK_HTML)
        self.tabs.addTab(guide, "💡 راهنمای کسب سود")
        self.ai_out = QTextEdit()
        self.ai_out.setReadOnly(True)
        self.ai_out.setLayoutDirection(Qt.RightToLeft)
        self.ai_out.setPlainText("یک سهم را از جدول انتخاب کن و روی «🤖 تحلیل هوشمند» بزن.\n\n"
                                 "این یک نظر مشورتی است: خروجی موتور را نقد می‌کند و چک‌لیست پیش از ورود می‌دهد.\n"
                                 "در امتیاز و توصیه اثری ندارد. تنظیمات در فایل ai_config.json است.")
        self.tabs.addTab(self.ai_out, "🤖 تحلیل هوشمند")
        root.addWidget(self.tabs, 1)

    def _modules(self):
        return _import_local("option_data"), _import_local("unified_engine")

    def recalc(self):
        try:
            od, ue = self._modules()
        except Exception as e:
            self.info.setText(f"❌ ماژول موتور بارگذاری نشد: {e}\nفایل‌های option_data.py و unified_engine.py باید کنار برنامه باشند.")
            return
        clean, ts = od.get_clean()
        if not clean:
            self.A = None
            self.table.setRowCount(0)
            self.card.setPlainText("")
            for pc in self.cards.values():
                pc.set_pick(None)
            self.info.setText("داده‌ای نیست. ابتدا «🔄 دریافت مجدد» را در نوار ابزار اصلی بزن.")
            return
        par = self.parent_window
        if par is not None and getattr(par, "unified_all", None) is not None and getattr(par, "unified_ts", None) == ts:
            self.A = par.unified_all
        else:
            self.A = ue.analyze_all(clean)
        age_min = (datetime.now() - ts).total_seconds() / 60 if ts else 0
        stale = od.market_is_open() and age_min > 10
        ov = self.A["overall"]
        n_buy = sum(1 for r in ov if r["verdict"].startswith("🟢"))
        n_watch = sum(1 for r in ov if r["verdict"].startswith("🟡"))
        txt = (f"📅 داده‌ی {age_min:.0f} دقیقه پیش  |  {len(clean)} قرارداد  |  {len(ov)} سهم پایه  |  "
               f"🟢 خرید: {n_buy}   🟡 نظارت: {n_watch}")
        if stale:
            txt += "   ⚠ بازار باز است و داده قدیمی است؛ دریافت مجدد بزن!"
        if n_buy == 0:
            txt += "\nالان هیچ سهمی شرایط «خرید» ندارد؛ نخریدن هم یک تصمیم درست است."
        txt += "\nامتیاز یک رتبه‌بندی شفاف است و هنوز با نتایج واقعی کالیبره نشده؛ با «خرید فرضی» اعتبارش را بسنج."
        self.info.setText(txt)
        for key, pc in self.cards.items():
            pc.set_pick(self.A["picks"].get(key))
        self._fill()

    def _fill(self):
        ov = self.A["overall"]
        self.table.setRowCount(len(ov))
        colors = {"🟢": QColor("#bbf7d0"), "🟡": QColor("#fef3c7"), "⚪": QColor("#e5e7eb"), "⛔": QColor("#fecaca")}
        for i, r in enumerate(ov):
            def hs(h):
                x = r["by_h"].get(h)
                return f"{x['score']:.0f}" if x and x.get("best") else "—"
            b = r.get("best")
            if b:
                c, cd = b["contract"], b["card"]
                val = "-" if cd.get("valuation_pct") is None else f"{cd['valuation_label']} ({cd['valuation_pct']:+.1f}٪)"
                vals = [r["rank"], r["base"], f"{r['score']:.1f}", hs("short"), hs("mid"), hs("long"), r["verdict"],
                        self.HLABEL.get(r["best_h"], ""), c["symbol"], f"{cd['entry_max']:,.0f}", val]
            else:
                vals = [r["rank"], r["base"], "0", "—", "—", "—", r["verdict"], "-", "-", "-", "-"]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setTextAlignment(Qt.AlignCenter)
                it.setBackground(colors.get(r["verdict"][:1], QColor("#ffffff")))
                it.setForeground(QColor("#111827"))
                self.table.setItem(i, j, it)
        if ov:
            self.table.selectRow(0)

    def _current(self):
        if not self.A:
            return None
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self.A["overall"]):
            return None
        return self.A["overall"][rows[0].row()]

    def _current_result(self):
        r = self._current()
        if r is None:
            return None
        idx = self.hz.currentIndex()
        if idx == 0:
            return r["res"]
        return r["by_h"].get(("short", "mid", "long")[idx - 1])

    def show_card(self):
        res = self._current_result()
        if res is None:
            return
        try:
            self.card.setPlainText(self._modules()[1].render_card(res))
        except Exception as e:
            self.card.setPlainText(f"خطا در ساخت کارت: {e}")

    def select(self, base, horizon=None):
        if not self.A:
            return
        for i, r in enumerate(self.A["overall"]):
            if r["base"] == base:
                self.table.selectRow(i)
                if horizon in ("short", "mid", "long"):
                    self.hz.setCurrentIndex(("short", "mid", "long").index(horizon) + 1)
                elif horizon == "overall":
                    self.hz.setCurrentIndex(0)
                self.show_card()
                return

    def on_pick_clicked(self, base, horizon):
        self.select(base, horizon)
        self.tabs.setCurrentIndex(1)

    def run_ai(self):
        res = self._current_result()
        if res is None or not res.get("best"):
            QMessageBox.information(self, "🤖 تحلیل هوشمند", "اول یک سهم دارای قرارداد قابل‌معامله را از جدول انتخاب کن.")
            return
        try:
            ai = _import_local("ai_analyst")
            prompt = ai.build_prompt(res, self._modules()[1].render_card(res))
        except Exception as e:
            QMessageBox.warning(self, "🤖 تحلیل هوشمند", str(e))
            return
        self._ai_base = res["base"]
        self.ai_btn.setEnabled(False)
        self.ai_btn.setText("⏳ در حال تحلیل...")
        self.tabs.setCurrentWidget(self.ai_out)
        self.ai_out.setPlainText("در حال ارسال به هوش مصنوعی… (مدل محلی ممکن است یک دقیقه طول بکشد)")
        self._ai_worker = AIWorker(prompt)
        self._ai_worker.done.connect(self._on_ai_done)
        self._ai_worker.failed.connect(self._on_ai_error)
        self._ai_worker.start()

    def _ai_finish(self):
        self.ai_btn.setEnabled(True)
        self.ai_btn.setText("🤖 تحلیل هوشمند")

    def _on_ai_done(self, text):
        self._ai_finish()
        self.ai_out.setPlainText(f"🤖 نظر مشورتی برای {getattr(self, '_ai_base', '')}  (در امتیاز اثری ندارد)\n\n{text}")

    def _on_ai_error(self, msg):
        self._ai_finish()
        self.ai_out.setPlainText(f"❌ تحلیل انجام نشد:\n\n{msg}\n\nتنظیمات: فایل ai_config.json و (در صورت نیاز) ai_key.txt کنار برنامه.")

    def paper_buy(self):
        res = self._current_result()
        if res is None or not res.get("best"):
            QMessageBox.information(self, "🧪 خرید فرضی", "برای این سهم/دسته قرارداد قابل‌معامله‌ای نیست.")
            return
        sym = res["best"]["contract"]["symbol"]
        ok, msg = self.parent_window.paper_buy_symbol(sym, trigger=f"unified_{res.get('horizon', 'mid')}")
        QMessageBox.information(self, "🧪 خرید فرضی", msg)


class OptionsAnalyzer(QMainWindow):
    def __init__(self, splash=None):
        super().__init__()
        self.splash = splash
        self.options_data = []
        self.filtered_options_data = []
        self.options_headers = ALL_COLUMNS
        self.fetcher = None
        self.scoring_results = {}
        self.grok_results = {}
        self.pgpt_results = {}
        self.claude_results = {}
        self.portfolio_dialog = None
        self.volume_stats = {}
        self.notifications = []
        self.previous_signals = {}
        self.advanced_filters = {}
        self.volume_thread = None
        self._last_early_alerts = {}
        self.settings = SettingsManager()
        
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setGeometry(80, 80, 1700, 900)
        self.setWindowIcon(self.get_app_icon())
        
        # اعمال تم
        self.apply_theme(self.settings.get_theme())
        
        self.initUI()
        
        if self.splash:
            self.splash.show_message("در حال بارگذاری داده‌ها...")
        self.load_data()
        
        # تایمر بررسی هشدار
        self.check_timer = QTimer()
        self.check_timer.timeout.connect(self.check_alerts)
        self.check_timer.start(30000)
        
        # تایمر بروزرسانی خودکار
        refresh_interval = self.settings.get("auto_refresh_interval", 300)
        self.reload_timer = QTimer()
        self.reload_timer.timeout.connect(self.load_data)
        self.reload_timer.start(refresh_interval * 1000)
        
        if self.splash:
            QTimer.singleShot(2000, self.splash.close)
    
    def apply_theme(self, theme):
        self.setStyleSheet(modern_qss(theme))
        for name in ("status_label", "count_label", "portfolio_label"):
            w = getattr(self, name, None)
            if w is not None:
                w.setStyleSheet("font-size:13px; font-weight:bold;")

    def get_app_icon(self):
        if os.path.exists(LOGO_FILE):
            pixmap = QPixmap(LOGO_FILE)
            if not pixmap.isNull():
                return QIcon(pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        
        pixmap = QPixmap(64, 64)
        pixmap.fill(QColor("#1565C0"))
        painter = QPainter(pixmap)
        painter.setPen(QColor("white"))
        painter.setFont(QFont("Arial", 10, QFont.Bold))
        painter.drawText(pixmap.rect(), Qt.AlignCenter, "OS")
        painter.end()
        return QIcon(pixmap)

    def initUI(self):
        self.createToolbar()
        self.createMenuBar()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        info_bar = self.createInfoBar()
        main_layout.addWidget(info_bar)

        filter_layout = self.createFilterBar()
        main_layout.addLayout(filter_layout)

        self.main_table = QTableView()
        self.main_table.setAlternatingRowColors(True)
        self.main_table.setSelectionBehavior(QTableView.SelectRows)
        self.main_table.setSortingEnabled(True)
        self.main_table.doubleClicked.connect(self.show_detail_dialog)
        self.main_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.main_table.customContextMenuRequested.connect(self.show_context_menu)
        
        self.main_table.setMouseTracking(True)
        
        self.tooltip_timer = QTimer()
        self.tooltip_timer.setSingleShot(True)
        self.tooltip_timer.timeout.connect(self.show_tooltip)
        self.tooltip_row = -1
        self.tooltip_index = None
        
        self.main_table.entered.connect(self.on_table_entered)
        self.main_table.viewport().leaveEvent = self.on_table_leave
        
        main_layout.addWidget(self.main_table)

        self.statusBar().showMessage("✅ برنامه آماده | آپشن هر ۵ دقیقه")
    
    def on_table_entered(self, index):
        if index.isValid():
            self.tooltip_index = index
            self.tooltip_row = index.row()
            self.tooltip_timer.start(500)
    
    def on_table_leave(self, event):
        self.tooltip_timer.stop()
        self.tooltip_row = -1
        self.tooltip_index = None
        QToolTip.hideText()
        event.accept()
    
    def show_tooltip(self):
        if self.tooltip_row < 0 or self.tooltip_index is None:
            return
        
        model = self.main_table.model()
        if not model or not self.tooltip_index.isValid():
            return
        
        row = self.tooltip_row
        if row >= len(model._data):
            return
        
        symbol = model._data[row].get("نماد", "")
        if not symbol:
            return
        
        if not self.settings.get("show_score_in_tooltip", True):
            return
        
        ds_score = self.scoring_results.get(symbol, {}).get("total_score", 0)
        grok_score = self.grok_results.get(symbol, {}).get("total_score", 0)
        pgpt_score = self.pgpt_results.get(symbol, {}).get("total_score", 0)
        pgpt_signal = self.pgpt_results.get(symbol, {}).get("signal", "")
        
        ds_color = "#2e7d32" if ds_score >= 72 else "#f57f17" if ds_score >= 55 else "#c62828"
        grok_color = "#2e7d32" if grok_score >= 84 else "#f57f17" if grok_score >= 75 else "#c62828"
        pgpt_color = "#2e7d32" if pgpt_score >= 80 else "#f57f17" if pgpt_score >= 65 else "#c62828"
        claude_res = self.claude_results.get(symbol, {})
        claude_score = claude_res.get("total_score", 0)
        _cp = ClaudeScorer.params()
        claude_color = "#2e7d32" if claude_score >= _cp["t_good"] else "#f57f17" if claude_score >= _cp["t_watch"] else "#c62828"
        claude_fair = " 💎" if claude_res.get("fair_value") and claude_score >= _cp["t_good"] else ""
        
        early_highlight = ""
        if "EARLY BUY" in pgpt_signal:
            early_highlight = """<br><span style="background:#00E676; color:#1B5E20; padding:2px 8px; border-radius:10px; font-weight:bold;">🔥 EARLY BUY</span>"""
        elif "STARTING" in pgpt_signal:
            early_highlight = """<br><span style="background:#FFD600; color:#E65100; padding:2px 8px; border-radius:10px; font-weight:bold;">⚡ STARTING</span>"""
        
        tooltip = f"""
        <div style="direction: rtl; text-align: right; font-size: 12px; padding: 10px; background: white; border: 2px solid #90CAF9; border-radius: 10px; max-width: 300px;">
            <b style="font-size: 16px;">📊 {symbol}</b>
            {early_highlight}
            <hr style="margin: 5px 0;">
            🤖 دیپ سیک: <span style="color:{ds_color}; font-weight: bold;">{ds_score:.0f}/100</span><br>
            🟣 گروک: <span style="color:{grok_color}; font-weight: bold;">{grok_score:.0f}/100</span><br>
            🧠 پن جی بی تی: <span style="color:{pgpt_color}; font-weight: bold;">{pgpt_score:.0f}/100</span><br>
            💎 کلود: <span style="color:{claude_color}; font-weight: bold;">{claude_score:.0f}/100{claude_fair}</span>
        </div>
        """
        
        rect = self.main_table.visualRect(self.tooltip_index)
        pos = self.main_table.viewport().mapToGlobal(rect.bottomLeft())
        pos.setY(pos.y() + 5)
        
        QToolTip.showText(pos, tooltip, self.main_table)

    def createToolbar(self):
        tb = self.addToolBar("ابزارها")
        tb.setMovable(False)

        for icon, label, slot in [
            ("🏆", "داشبورد", self.show_unified_dialog),
            ("🔄", "دریافت مجدد", self.load_data),
            ("📎", "خروجی Excel", self.exportToExcel),
            ("📊", "بروزرسانی حجم", self.update_volumes),
            ("🔍", "فیلتر پیشرفته", self.show_advanced_filter),
            ("🧪", "پرتفوی", self.show_portfolio_dialog),
            ("⚙️", "تنظیمات", self.show_settings),
            ("❓", "راهنما", self.showHelp),
        ]:
            act = QAction(f"{icon} {label}", self)
            act.triggered.connect(slot)
            tb.addAction(act)

    def createMenuBar(self):
        menubar = self.menuBar()
        
        top_menu = menubar.addMenu("🏆 داشبورد")
        top_act = QAction("🏆 داشبورد پیشنهاد (امتیاز واحد)", self)
        top_act.triggered.connect(lambda: self.show_unified_dialog())
        top_menu.addAction(top_act)
        top_menu.addSeparator()
        leg_act = QAction("🧰 نمایش سیستم‌های قدیمی (۴ هوش مصنوعی)", self)
        leg_act.setCheckable(True)
        leg_act.setChecked(self._legacy())
        leg_act.triggered.connect(self.toggle_legacy)
        top_menu.addAction(leg_act)

        pf_menu = menubar.addMenu("🧪 پرتفوی")
        buy_act = QAction("🧪 خرید فرضی نماد انتخاب‌شده", self)
        buy_act.triggered.connect(self.paper_buy_selected)
        pf_menu.addAction(buy_act)
        pf_menu.addSeparator()
        show_pf = QAction("📂 پرتفوی و گزارش تحلیل", self)
        show_pf.triggered.connect(self.show_portfolio_dialog)
        pf_menu.addAction(show_pf)
        
        filter_menu = menubar.addMenu("🔍 فیلترها")
        advanced_filter = QAction("🔍 فیلتر پیشرفته", self)
        advanced_filter.triggered.connect(self.show_advanced_filter)
        filter_menu.addAction(advanced_filter)
        filter_menu.addSeparator()
        clear_filter = QAction("🗑️ پاک کردن فیلترها", self)
        clear_filter.triggered.connect(self.clear_advanced_filter)
        filter_menu.addAction(clear_filter)
        
        settings_menu = menubar.addMenu("⚙️ تنظیمات")
        settings_action = QAction("تنظیمات پیشرفته", self)
        settings_action.triggered.connect(self.show_settings)
        settings_menu.addAction(settings_action)
        
        theme_menu = menubar.addMenu("🎨 تم")
        light_theme = QAction("☀️ روشن", self)
        light_theme.triggered.connect(lambda: self.change_theme("light"))
        theme_menu.addAction(light_theme)
        dark_theme = QAction("🌙 تاریک", self)
        dark_theme.triggered.connect(lambda: self.change_theme("dark"))
        theme_menu.addAction(dark_theme)
        
        about_menu = menubar.addMenu("ℹ️ درباره")
        about_action = QAction(f"درباره {APP_NAME}", self)
        about_action.triggered.connect(self.show_about)
        about_menu.addAction(about_action)
    
    def change_theme(self, theme):
        self.settings.set_theme(theme)
        self.apply_theme(theme)
        self.update()
        QMessageBox.information(self, "✅ تغییر تم", f"تم به { 'روشن' if theme == 'light' else 'تاریک' } تغییر کرد.")

    def createInfoBar(self):
        bar = QFrame()
        bar.setObjectName("info_bar")
        layout = QHBoxLayout(bar)

        if os.path.exists(LOGO_FILE):
            logo_pixmap = QPixmap(LOGO_FILE)
            if not logo_pixmap.isNull():
                logo_label = QLabel()
                logo_label.setPixmap(logo_pixmap.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                layout.addWidget(logo_label)

        self.status_label = QLabel("🟢 آماده")
        self.count_label = QLabel("📊 تعداد: 0")
        self.time_label = QLabel(f"🕐 {datetime.now().strftime('%H:%M:%S')}")
        self.cache_label = QLabel("📦 کش: -")
        self.volume_status_label = QLabel("📊 حجم: بارگذاری شد")
        self.portfolio_label = QLabel("🧪 پرتفوی: 0")
        self.filter_status_label = QLabel("🔍 فیلتر: غیرفعال")

        for w in [self.status_label, self.count_label, self.cache_label, 
                  self.time_label, self.volume_status_label, self.portfolio_label,
                  self.filter_status_label]:
            w.setStyleSheet("font-size:13px; font-weight:bold;")

        layout.addWidget(self.status_label)
        layout.addStretch()
        layout.addWidget(self.count_label)
        layout.addWidget(self.cache_label)
        layout.addWidget(self.time_label)
        layout.addWidget(self.volume_status_label)
        layout.addWidget(self.portfolio_label)
        layout.addWidget(self.filter_status_label)
        return bar

    def createFilterBar(self):
        layout = QHBoxLayout()
        
        layout.addWidget(QLabel("🔍:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("جستجوی نماد...")
        self.search_input.textChanged.connect(self.filter_data)
        layout.addWidget(self.search_input)
        
        layout.addWidget(QLabel("🤖 دیپ سیک:"))
        self.ds_sort = QComboBox()
        self.ds_sort.addItems(["هیچ", "صعودی", "نزولی"])
        self.ds_sort.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.ds_sort)
        
        layout.addWidget(QLabel("🟣 گروک:"))
        self.grok_sort = QComboBox()
        self.grok_sort.addItems(["هیچ", "صعودی", "نزولی"])
        self.grok_sort.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.grok_sort)
        
        layout.addWidget(QLabel("🧠 پن جی بی تی:"))
        self.pgpt_sort = QComboBox()
        self.pgpt_sort.addItems(["هیچ", "صعودی", "نزولی"])
        self.pgpt_sort.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.pgpt_sort)
        
        layout.addWidget(QLabel("💎 کلود:"))
        self.claude_sort = QComboBox()
        self.claude_sort.addItems(["هیچ", "صعودی", "نزولی"])
        self.claude_sort.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.claude_sort)
        if not self._legacy():
            for _i in range(layout.count()):
                _w = layout.itemAt(_i).widget()
                if isinstance(_w, QLabel) and any(k in _w.text() for k in ("دیپ سیک", "گروک", "پن جی بی تی", "کلود")):
                    _w.hide()
            for _cb in (self.ds_sort, self.grok_sort, self.pgpt_sort, self.claude_sort):
                _cb.hide()
        
        layout.addWidget(QLabel("دلتا:"))
        self.delta_min = QComboBox()
        self.delta_min.addItems(["0", "0.1", "0.2", "0.3", "0.4"])
        self.delta_min.setCurrentText("0")
        self.delta_min.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.delta_min)
        
        self.delta_max = QComboBox()
        self.delta_max.addItems(["0.5", "0.6", "0.7", "0.8", "1"])
        self.delta_max.setCurrentText("1")
        self.delta_max.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.delta_max)

        layout.addWidget(QLabel("روز:"))
        self.days_min = QComboBox()
        self.days_min.addItems(["0", "5", "10", "15"])
        self.days_min.setCurrentText("0")
        self.days_min.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.days_min)
        
        self.days_max = QComboBox()
        self.days_max.addItems(["20", "30", "45", "60", "90", "365"])
        self.days_max.setCurrentText("365")
        self.days_max.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.days_max)

        layout.addWidget(QLabel("نسبت حجم 3 روزه:"))
        self.volume_ratio_min = QComboBox()
        self.volume_ratio_min.addItems(["0", "0.5", "0.8", "1.0", "1.2", "1.5", "2.0"])
        self.volume_ratio_min.setCurrentText("0")
        self.volume_ratio_min.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.volume_ratio_min)
        
        self.volume_ratio_max = QComboBox()
        self.volume_ratio_max.addItems(["1.0", "1.5", "2.0", "3.0", "5.0", "10"])
        self.volume_ratio_max.setCurrentText("10")
        self.volume_ratio_max.currentTextChanged.connect(self.filter_data)
        layout.addWidget(self.volume_ratio_max)

        reset_btn = QPushButton("🔄 Reset")
        reset_btn.clicked.connect(self.reset_filters)
        reset_btn.setStyleSheet("background:#78909C; color:white; border-radius:8px; padding:5px 10px;")
        layout.addWidget(reset_btn)

        layout.addStretch()
        return layout

    def show_context_menu(self, position):
        menu = QMenu()
        
        add_action = QAction("🧪 خرید فرضی", self)
        add_action.triggered.connect(self.paper_buy_selected)
        menu.addAction(add_action)
        
        menu.addSeparator()
        
        detail_action = QAction("📊 نمایش جزئیات", self)
        detail_action.triggered.connect(self.show_detail_from_context)
        menu.addAction(detail_action)
        
        buy_action = QAction("🛒 خرید سریع", self)
        buy_action.triggered.connect(self.buy_quick_from_context)
        menu.addAction(buy_action)
        
        menu.exec_(self.main_table.viewport().mapToGlobal(position))

    # ---------- خرید فرضی / پرتفوی ----------
    def _scores_for(self, symbol):
        st = self.volume_stats.get(symbol, {})
        cl = self.claude_results.get(symbol, {})
        return {
            "deepseek": self.scoring_results.get(symbol, {}).get("total_score", 0),
            "grok": self.grok_results.get(symbol, {}).get("total_score", 0),
            "pgpt": self.pgpt_results.get(symbol, {}).get("total_score", 0),
            "claude": cl.get("total_score", 0),
            "fair_value": cl.get("fair_value", False),
            "vol_ratio_3d": st.get("ratio_3d", 0),
        }

    def update_portfolio_label(self):
        n_open = sum(1 for p in PaperPortfolio.instance().positions if p["status"] == "open")
        self.portfolio_label.setText(f"🧪 پرتفوی: {n_open} باز")

    def paper_buy_symbol(self, symbol, trigger="button"):
        row = next((r for r in self.options_data if r.get("نماد") == symbol), None)
        if row is None:
            return False, "این نماد در داده‌ی فعلی نیست."
        pf = PaperPortfolio.instance()
        pos, why = pf.open_position(row, "manual", self._scores_for(symbol), trigger=trigger)
        if pos is None:
            return False, f"ثبت نشد: {why}"
        pf.save()
        self.update_portfolio_label()
        if self.portfolio_dialog is not None and self.portfolio_dialog.isVisible():
            self.portfolio_dialog.refresh()
        return True, (f"✅ خرید فرضی {symbol} ثبت شد\n"
                      f"قیمت ورود (عرضه): {pos['entry_ask']:,.0f}\n"
                      f"حد ضرر {pos['stop_pct']}٪ | هدف {pos['target_pct']}٪ | حداکثر {pos['max_days']} روز")

    def paper_buy_selected(self):
        selected = self.main_table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.warning(self, "هشدار", "لطفاً یک نماد را انتخاب کنید!")
            return
        model = self.main_table.model()
        row = selected[0].row()
        if not model or row >= len(model._data):
            return
        symbol = model._data[row].get("نماد", "")
        ok, msg = self.paper_buy_symbol(symbol, trigger="table")
        QMessageBox.information(self, "🧪 خرید فرضی", msg)

    def _legacy(self):
        """نمایش سیستم‌های قدیمی (۴ هوش مصنوعی). پیش‌فرض خاموش."""
        try:
            return bool(self.settings.get("show_legacy_ai", False))
        except Exception:
            return False

    def toggle_legacy(self, checked):
        self.settings.set("show_legacy_ai", bool(checked))
        QMessageBox.information(self, "تنظیمات", "این تغییر بعد از اجرای مجدد برنامه اعمال می‌شود.")

    def compute_unified(self):
        """موتور امتیاز واحد (سه دسته‌ی زمانی). هرگز جریان اصلی را خراب نمی‌کند."""
        try:
            option_data = _import_local("option_data")
            unified_engine = _import_local("unified_engine")
            clean, ts = option_data.get_clean()
            if not clean:
                self.unified_all, self.unified_ts, self.unified_colors = None, None, {}
                return
            self.unified_all = unified_engine.analyze_all(clean)
            self.unified_ts = ts
            self.unified_colors = unified_engine.contract_colors(self.unified_all)
        except Exception as e:
            self.unified_all, self.unified_ts, self.unified_colors = None, None, {}
            self.statusBar().showMessage(f"⚠️ موتور امتیاز واحد: {e}")

    def _table_scoring(self):
        if self._legacy() or not getattr(self, "unified_colors", None):
            return self.scoring_results
        return {sym: {"color": col} for sym, col in self.unified_colors.items()}

    def unified_alerts(self):
        """هشدار فقط برای فرصت‌های «خرید» جدید در هر دسته؛ بدون تکرار."""
        A = getattr(self, "unified_all", None)
        if not A:
            return
        seen = getattr(self, "_seen_green", None)
        if seen is None:
            seen = self._seen_green = set()
        new = []
        for h, res in A["per"].items():
            for r in res:
                if r.get("best") and r["verdict"].startswith("🟢") and (r["base"], h) not in seen:
                    seen.add((r["base"], h))
                    new.append((r, h))
        if new:
            QApplication.beep()
            names = "، ".join(f"{r['base']} ({DashboardDialog.HLABEL[h]})" for r, h in new)
            self.statusBar().showMessage(f"🟢 فرصت خرید جدید: {names}", 20000)
            self.show_unified_dialog()

    def show_unified_dialog(self, base=None):
        try:
            if getattr(self, "unified_dialog", None) is None:
                self.unified_dialog = DashboardDialog(self)
            self.unified_dialog.recalc()
            if base:
                self.unified_dialog.select(base)
            self.unified_dialog.show()
            self.unified_dialog.raise_()
            self.unified_dialog.activateWindow()
        except Exception as e:
            QMessageBox.critical(self, "خطا", f"باز کردن داشبورد ناموفق بود:\n{e}")

    def show_portfolio_dialog(self):
        if self.portfolio_dialog is None:
            self.portfolio_dialog = PortfolioDialog(self)
        self.portfolio_dialog.refresh()
        self.portfolio_dialog.show()
        self.portfolio_dialog.raise_()
        self.portfolio_dialog.activateWindow()

    def paper_after_scan(self):
        """بعد از هر اسکن: به‌روزرسانی پوزیشن‌ها و ثبت خودکار سیگنال‌ها. هرگز جریان اصلی را خراب نمی‌کند."""
        try:
            pf = PaperPortfolio.instance()
            P = PaperPortfolio.params()
            rows = {r.get("نماد", ""): r for r in self.options_data}
            pf.update(rows)
            if P["auto_signals"]:
                if self._legacy():
                    for symbol, row in rows.items():
                        for sig in AdvancedAlertSystem.collect_signals(symbol, self):
                            pf.open_position(row, sig["type"], self._scores_for(symbol), trigger="signal")
                A = getattr(self, "unified_all", None)
                if A:
                    for h, res in A["per"].items():
                        for r in res:
                            if r.get("best") and r["verdict"].startswith("🟢"):
                                sym = r["best"]["contract"]["symbol"]
                                if sym in rows:
                                    pf.open_position(rows[sym], "unified", self._scores_for(sym), trigger=f"unified_{h}")
            if P["baseline_enabled"] and P["baseline_per_scan"] > 0:
                cands = []
                for r in self.options_data:
                    ctype = str(r.get("نوع قرارداد", ""))
                    if "فروش" in ctype or "put" in ctype.lower():
                        continue
                    if (safe_float(r.get("حجم", 0)) < 50 or safe_float(r.get("فاصله تا سررسید", 0)) < 8
                            or PaperPortfolio._spread_pct(r) > 35):
                        continue
                    cands.append(r)
                random.shuffle(cands)
                added = 0
                for r in cands:
                    if added >= P["baseline_per_scan"]:
                        break
                    pos, _ = pf.open_position(r, "baseline", self._scores_for(r.get("نماد", "")), trigger="control")
                    if pos is not None:
                        added += 1
            pf.save()
            self.update_portfolio_label()
            if self.portfolio_dialog is not None and self.portfolio_dialog.isVisible():
                self.portfolio_dialog.refresh()
        except Exception as e:
            self.statusBar().showMessage(f"⚠️ خطا در پرتفوی فرضی: {e}")

    def show_detail_from_context(self):
        selected = self.main_table.selectionModel().selectedRows()
        if not selected:
            return
        
        row = selected[0].row()
        model = self.main_table.model()
        if not model or row >= len(model._data):
            return
        
        option_data = model._data[row]
        if not self._legacy():
            self.show_unified_dialog(base=option_data.get("سهم پایه", ""))
            return
        symbol = option_data.get("نماد", "")
        scoring = self.scoring_results.get(symbol, {})
        stats = self.volume_stats.get(symbol, {})
        
        dialog = OptionDetailDialog(option_data, scoring, stats, self)
        dialog.exec_()

    def buy_quick_from_context(self):
        selected = self.main_table.selectionModel().selectedRows()
        if not selected:
            return
        
        row = selected[0].row()
        model = self.main_table.model()
        if not model or row >= len(model._data):
            return
        
        symbol = model._data[row].get("نماد", "")
        if not symbol:
            return
        
        import webbrowser
        webbrowser.open("https://tradersarena.ir/options/watch")
        QMessageBox.information(self, "🛒 خرید سریع", 
            f"صفحه معاملات باز شد.\nلطفاً سفارش خرید {symbol} را ثبت کنید.")

    def reset_filters(self):
        self.search_input.clear()
        self.ds_sort.setCurrentIndex(0)
        self.grok_sort.setCurrentIndex(0)
        self.pgpt_sort.setCurrentIndex(0)
        self.claude_sort.setCurrentIndex(0)
        self.delta_min.setCurrentText("0")
        self.delta_max.setCurrentText("1")
        self.days_min.setCurrentText("0")
        self.days_max.setCurrentText("365")
        self.volume_ratio_min.setCurrentText("0")
        self.volume_ratio_max.setCurrentText("10")
        self.clear_advanced_filter()
        self.filter_data()

    def show_settings(self):
        dialog = SettingsDialog(self)
        dialog.exec_()

    def apply_settings(self):
        """اعمال تنظیمات جدید"""
        # بروزرسانی تایمر بروزرسانی
        refresh_interval = self.settings.get("auto_refresh_interval", 300)
        self.reload_timer.stop()
        self.reload_timer.start(refresh_interval * 1000)
        
        # بروزرسانی تم
        self.apply_theme(self.settings.get_theme())
        
        # بروزرسانی تایمر هشدار
        self.check_timer.stop()
        self.check_timer.start(30000)

    def show_advanced_filter(self):
        dialog = AdvancedFilterDialog(self.advanced_filters, self)
        if dialog.exec_() == QDialog.Accepted:
            self.advanced_filters = dialog.get_filters()
            if self.advanced_filters:
                self.filter_status_label.setText(f"🔍 فیلتر: {len(self.advanced_filters)} ستون")
                self.filter_status_label.setStyleSheet("color: #7B1FA2; font-weight: bold; font-size:13px;")
            else:
                self.filter_status_label.setText("🔍 فیلتر: غیرفعال")
                self.filter_status_label.setStyleSheet("font-size:13px; font-weight:bold;")
            self.filter_data()

    def clear_advanced_filter(self):
        self.advanced_filters = {}
        self.filter_status_label.setText("🔍 فیلتر: غیرفعال")
        self.filter_status_label.setStyleSheet("font-size:13px; font-weight:bold;")
        self.filter_data()

    def apply_advanced_filters(self, data):
        if not self.advanced_filters:
            return data
        
        filtered = []
        for item in data:
            match = True
            for col, filter_data in self.advanced_filters.items():
                if col not in item:
                    match = False
                    break
                
                value_str = str(item.get(col, "")).strip()
                condition = filter_data["condition"]
                v1 = filter_data["value1"]
                v2 = filter_data["value2"]
                
                try:
                    num_val = safe_float(value_str)
                    num_v1 = safe_float(v1)
                    num_v2 = safe_float(v2) if v2 else None
                    
                    if condition == ">":
                        if not (num_val > num_v1):
                            match = False
                    elif condition == ">=":
                        if not (num_val >= num_v1):
                            match = False
                    elif condition == "=":
                        if not (abs(num_val - num_v1) < 0.0001):
                            match = False
                    elif condition == "<=":
                        if not (num_val <= num_v1):
                            match = False
                    elif condition == "<":
                        if not (num_val < num_v1):
                            match = False
                    elif condition == "بازه" and num_v2 is not None:
                        if not (num_v1 <= num_val <= num_v2):
                            match = False
                    else:
                        match = False
                except:
                    if condition == "شامل":
                        if v1.lower() not in value_str.lower():
                            match = False
                    elif condition == "برابر":
                        if v1.lower() != value_str.lower():
                            match = False
                    elif condition == "شروع با":
                        if not value_str.lower().startswith(v1.lower()):
                            match = False
                    elif condition == "پایان با":
                        if not value_str.lower().endswith(v1.lower()):
                            match = False
                    else:
                        match = False
                
                if not match:
                    break
            
            if match:
                filtered.append(item)
        
        return filtered

    def load_data(self):
        if self.fetcher and self.fetcher.isRunning():
            return

        self.status_label.setText("🔄 دریافت داده…")
        self.fetcher = OptionsDataFetcher(force_refresh=False)
        self.fetcher.data_ready.connect(self.on_data_ready)
        self.fetcher.status_update.connect(lambda m: self.statusBar().showMessage(m))
        self.fetcher.error_occurred.connect(lambda e: self.show_error(e))
        self.fetcher.start()

    def on_data_ready(self, data, headers):
        self.options_data = data
        self.options_headers = ALL_COLUMNS

        if DataCache.load():
            self.cache_label.setText("📦 کش: فعال")
        else:
            self.cache_label.setText("📦 کش: جدید")

        volume_mgr = VolumeDataManager()
        volume_mgr.reload()
        
        self.scoring_results = {}
        self.grok_results = {}
        self.pgpt_results = {}
        ClaudeScorer.reload_params()
        self.claude_results = {}
        self.notifications = []
        self.volume_stats = {}
        
        for item in data:
            symbol = item.get("نماد", "")
            current_volume = safe_float(item.get("حجم", 0))
            
            stats = volume_mgr.get_volume_stats(symbol, current_volume)
            self.volume_stats[symbol] = stats
            
            result = DeepSeekScorer.score_option(item, stats)
            self.scoring_results[symbol] = result
            
            grok_result = GrokScorer.score_option(item, stats)
            self.grok_results[symbol] = grok_result
            
            pgpt_result = PGPTScorer.score_option(item, stats)
            self.pgpt_results[symbol] = pgpt_result
            
            self.claude_results[symbol] = ClaudeScorer.score_option(item, stats)
            
            if symbol in self.previous_signals:
                old_color = self.previous_signals[symbol]
                new_color = result.get("color", "gray")
                if old_color in ["red", "orange"] and new_color in ["green", "yellow"]:
                    self.notifications.append({
                        "symbol": symbol,
                        "status": result.get("signal", ""),
                        "score": result.get("total_score", 0),
                        "color": new_color,
                        "type": "🟢 تغییر به خرید",
                        "description": f"وضعیت از {old_color} به {new_color} تغییر کرد! امتیاز: {result.get('total_score', 0):.0f}"
                    })
            
            self.previous_signals[symbol] = result.get("color", "gray")
        
        self.compute_unified()
        self.filter_data()
        self.status_label.setText("✅ بروز شد")
        self.count_label.setText(f"📊 تعداد: {len(self.filtered_options_data)}")
        self.update_portfolio_label()
        self.statusBar().showMessage(f"✅ {len(data)} ردیف آپشن دریافت شد")
        
        self.paper_after_scan()
        self.check_alerts()
        if getattr(self, "unified_dialog", None) is not None and self.unified_dialog.isVisible():
            self.unified_dialog.recalc()
        if not getattr(self, "_dash_shown_once", False) and getattr(self, "unified_all", None):
            self._dash_shown_once = True
            QTimer.singleShot(400, self.show_unified_dialog)

    def rescore_claude(self):
        """بازمحاسبه امتیاز کلود بعد از تغییر تنظیمات (بدون دانلود دوباره)"""
        ClaudeScorer.reload_params()
        self.claude_results = {}
        for item in self.options_data:
            sym = item.get("نماد", "")
            self.claude_results[sym] = ClaudeScorer.score_option(item, self.volume_stats.get(sym))
        self.filter_data()

    def check_alerts(self):
        """بررسی هشدارها: حالت پیش‌فرض = هشدار امتیاز واحد؛ سیستم‌های قدیمی فقط در حالت legacy"""
        if not self._legacy():
            self.unified_alerts()
            return
        for symbol in self.pgpt_results.keys():
            AdvancedAlertSystem.check_and_show_alerts(symbol, self)

    def filter_data(self):
        if not self.options_data:
            return

        search = self.search_input.text().strip().lower()
        ds_sort = self.ds_sort.currentText()
        grok_sort = self.grok_sort.currentText()
        pgpt_sort = self.pgpt_sort.currentText()
        claude_sort = self.claude_sort.currentText()
        
        delta_min = float(self.delta_min.currentText())
        delta_max = float(self.delta_max.currentText())
        days_min = int(self.days_min.currentText())
        days_max = int(self.days_max.currentText())
        
        vol_ratio_min = float(self.volume_ratio_min.currentText())
        vol_ratio_max = float(self.volume_ratio_max.currentText())

        filtered = []
        for item in self.options_data:
            symbol = item.get("نماد", "")
            
            if search and search not in symbol.lower():
                continue

            delta = safe_float(item.get("دلتا", 0))
            if delta < delta_min or delta > delta_max:
                continue

            days = safe_float(item.get("فاصله تا سررسید", 0))
            if days < days_min or days > days_max:
                continue

            stats = self.volume_stats.get(symbol, {})
            ratio_3d = stats.get('ratio_3d', 0)
            if ratio_3d < vol_ratio_min or ratio_3d > vol_ratio_max:
                continue

            filtered.append(item)

        filtered = self.apply_advanced_filters(filtered)
        
        if ds_sort != "هیچ" or grok_sort != "هیچ" or pgpt_sort != "هیچ" or claude_sort != "هیچ":
            scored_data = []
            for item in filtered:
                symbol = item.get("نماد", "")
                ds_score = self.scoring_results.get(symbol, {}).get("total_score", 0)
                grok_score = self.grok_results.get(symbol, {}).get("total_score", 0)
                pgpt_score = self.pgpt_results.get(symbol, {}).get("total_score", 0)
                claude_score = self.claude_results.get(symbol, {}).get("total_score", 0)
                
                combined_score = 0
                count = 0
                if ds_sort != "هیچ":
                    combined_score += ds_score
                    count += 1
                if grok_sort != "هیچ":
                    combined_score += grok_score
                    count += 1
                if pgpt_sort != "هیچ":
                    combined_score += pgpt_score
                    count += 1
                if claude_sort != "هیچ":
                    combined_score += claude_score
                    count += 1
                
                if count > 0:
                    avg_score = combined_score / count
                else:
                    avg_score = ds_score
                
                scored_data.append((avg_score, item))
            
            reverse = (ds_sort == "نزولی" or grok_sort == "نزولی"
                       or pgpt_sort == "نزولی" or claude_sort == "نزولی")
            scored_data.sort(key=lambda x: x[0], reverse=reverse)
            filtered = [item for _, item in scored_data]

        self.filtered_options_data = filtered
        self._set_model(self.main_table, filtered, self.options_headers)
        self.count_label.setText(f"📊 تعداد: {len(filtered)}")

    def _set_model(self, table, data, headers):
        model = OptionsTableModel(data, headers, self._table_scoring(), self.volume_stats)
        table.setModel(model)
        self._auto_col_widths(table, headers)

    def _auto_col_widths(self, table, headers):
        wide = {
            "نماد": 120, "سهم پایه": 100,
            "دلتا": 80, "گاما": 80, "تتا": 80, "وگا": 80,
            "حباب پریمیوم": 100, "فاصله تا سررسید": 100,
            "میانگین حجم 3 روزه": 130, "میانگین حجم 5 روزه": 130,
            "میانگین حجم 7 روزه": 130,
            "نسبت به میانگین 3 روزه": 150, "نسبت به میانگین 5 روزه": 150,
            "نسبت به میانگین 7 روزه": 150,
        }
        for i, h in enumerate(headers):
            if h in wide:
                table.setColumnWidth(i, wide[h])
            else:
                table.setColumnWidth(i, 90)

    def show_detail_dialog(self, index):
        table = self.sender()
        if not table:
            return

        model = table.model()
        if not model:
            return

        row = index.row()
        if row < 0 or row >= len(model._data):
            return

        option_data = model._data[row]
        if not self._legacy():
            self.show_unified_dialog(base=option_data.get("سهم پایه", ""))
            return
        symbol = option_data.get("نماد", "")
        scoring = self.scoring_results.get(symbol, {})
        stats = self.volume_stats.get(symbol, {})
        
        dialog = OptionDetailDialog(option_data, scoring, stats, self)
        dialog.exec_()

    def update_volumes(self):
        if self.volume_thread and self.volume_thread.isRunning():
            QMessageBox.information(self, "اطلاع", "🔄 در حال بروزرسانی حجم‌ها هستم، لطفاً صبر کنید...")
            return
        
        self.status_label.setText("🔄 در حال بروزرسانی حجم...")
        self.statusBar().showMessage("🔄 در حال بروزرسانی حجم‌ها...")
        
        self.volume_thread = VolumeUpdateThread()
        self.volume_thread.progress_update.connect(self.on_volume_progress)
        self.volume_thread.finished.connect(self.on_volume_finished)
        self.volume_thread.start()
        
        self.volume_progress_dialog = QProgressDialog("در حال بروزرسانی حجم‌ها...", "لغو", 0, 0, self)
        self.volume_progress_dialog.setWindowTitle("📊 بروزرسانی حجم")
        self.volume_progress_dialog.setWindowModality(Qt.WindowModal)
        self.volume_progress_dialog.setMinimumDuration(0)
        self.volume_progress_dialog.canceled.connect(self.cancel_volume_update)
        self.volume_progress_dialog.show()

    def on_volume_progress(self, message):
        self.statusBar().showMessage(message)
        if hasattr(self, 'volume_progress_dialog') and self.volume_progress_dialog:
            self.volume_progress_dialog.setLabelText(message)

    def on_volume_finished(self, success, message):
        if hasattr(self, 'volume_progress_dialog') and self.volume_progress_dialog:
            self.volume_progress_dialog.close()
            self.volume_progress_dialog = None
        
        if success:
            self.status_label.setText("✅ حجم بروزرسانی شد")
            self.statusBar().showMessage(message)
            QMessageBox.information(self, "موفق", message)
            self.load_data()
        else:
            self.status_label.setText("❌ خطا در بروزرسانی")
            self.statusBar().showMessage(message)
            QMessageBox.warning(self, "خطا", message)

    def cancel_volume_update(self):
        if self.volume_thread:
            self.volume_thread.stop()
            self.volume_thread = None
            self.status_label.setText("🟢 آماده")
            self.statusBar().showMessage("❌ بروزرسانی لغو شد")

    def show_error(self, error_msg):
        self.status_label.setText("❌ خطا")
        self.statusBar().showMessage(f"❌ خطا: {error_msg}")
        QMessageBox.warning(self, "خطا", f"خطا در دریافت داده:\n{error_msg}")

    def exportToExcel(self):
        if not self.filtered_options_data:
            QMessageBox.warning(self, "هشدار", "داده‌ای برای ذخیره وجود ندارد!")
            return

        fname = f"options_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        try:
            export_data = []
            for item in self.filtered_options_data:
                symbol = item.get("نماد", "")
                scoring = self.scoring_results.get(symbol, {})
                grok = self.grok_results.get(symbol, {})
                pgpt = self.pgpt_results.get(symbol, {})
                stats = self.volume_stats.get(symbol, {})
                
                row = dict(item)
                row["امتیاز_دیپ_سیک"] = scoring.get("total_score", 0)
                row["سیگنال_دیپ_سیک"] = scoring.get("signal", "")
                row["امتیاز_گروک"] = grok.get("total_score", 0)
                row["سیگنال_گروک"] = grok.get("signal", "")
                row["امتیاز_پن_جی_بی_تی"] = pgpt.get("total_score", 0)
                row["سیگنال_پن_جی_بی_تی"] = pgpt.get("signal", "")
                row["خلاصه"] = scoring.get("summary", "")
                row["میانگین حجم 3 روزه"] = stats.get("avg_3d", 0)
                row["میانگین حجم 5 روزه"] = stats.get("avg_5d", 0)
                row["میانگین حجم 7 روزه"] = stats.get("avg_7d", 0)
                row["نسبت به میانگین 3 روزه"] = f"{stats.get('ratio_3d_pct', 0):.1f}%"
                row["نسبت به میانگین 5 روزه"] = f"{stats.get('ratio_5d_pct', 0):.1f}%"
                row["نسبت به میانگین 7 روزه"] = f"{stats.get('ratio_7d_pct', 0):.1f}%"
                export_data.append(row)
            
            headers = list(export_data[0].keys())
            with open(fname, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(export_data)
            QMessageBox.information(self, "موفق", f"✅ فایل ذخیره شد:\n{fname}")
            self.statusBar().showMessage(f"📎 {fname}")
        except Exception as e:
            QMessageBox.warning(self, "خطا", f"خطا در ذخیره: {e}")

    def show_about(self):
        about_text = f"""
        <div style="text-align: center; direction: rtl;">
            <h2 style="color: #1565C0;">{APP_NAME}</h2>
            <p style="font-size: 14px;">نسخه {APP_VERSION}</p>
            <hr>
            <p style="text-align: right; font-size: 13px;">
                📊 تحلیلگر حرفه‌ای آپشن<br>
                🏆 یک امتیاز واحد برای هر سهم پایه در سه دسته: کوتاه‌مدت، میان‌مدت، بلندمدت<br>
                🎯 کارت معامله: ورود، هدف، حد ضرر، ارزش‌گذاری و استراتژی جایگزین<br>
                🔍 با قابلیت فیلترهای پیشرفته<br>
                🧪 خرید فرضی و تحلیل پرتفوی<br>
                🚨 سیستم هشدار پیشرفته با قابلیت تنظیم دقیق<br>
                🎨 تم روشن/تاریک قابل تغییر<br>
                📈 میانگین‌های حجمی 3، 5 و 7 روزه
            </p>
            <hr>
            <p style="font-size: 12px; color: #1565C0; font-weight: bold;">
                👨‍💻 برنامه نویس و خالق: {AUTHOR}
            </p>
            <p style="font-size: 11px; color: #757575;">
                Developed with ❤️ for Iranian Traders
            </p>
        </div>
        """
        QMessageBox.about(self, f"درباره {APP_NAME}", about_text)

    def showHelp(self):
        QMessageBox.information(self, "راهنما", """
📚 راهنمای OPTION SENTINEL

🏆 داشبورد (دکمه‌ی اول نوار ابزار):
- برای هر سهم پایه یک «امتیاز کل» می‌بینی و امتیاز او در سه دسته: کوتاه‌مدت، میان‌مدت، بلندمدت
- چهار کارت بالا بهترین انتخاب کلی و بهترین انتخاب هر دسته را نشان می‌دهند؛ روی هر کارت کلیک کن تا «کارت معامله» باز شود
- کارت معامله: سقف ورود، هدف، حد ضرر، ارزش‌گذاری، استراتژی جایگزین (اسپرد صعودی) و برای دارندگان سهم: کاورد کال/پوت محافظ
- تب «راهنمای کسب سود» قواعد ورود، اندازه‌ی معامله و خروج را دارد

🟢 خرید | 🟡 نظارت | ⚪ ضعیف | ⛔ غیرقابل معامله
- «نخریدن» هم تصمیم درست است؛ اگر چیزی 🟢 نیست، یعنی الان فرصت خوبی نیست

🧪 پرتفوی (خرید فرضی):
- دکمه‌ی «خرید فرضی» در داشبورد و منوی راست‌کلیک
- هر فرصت 🟢 به‌صورت خودکار ثبت می‌شود تا اعتبار امتیاز با داده‌ی واقعی سنجیده شود (حداقل ۳۰ معامله‌ی بسته‌شده)

🤖 تحلیل هوشمند: سهم را انتخاب کن و دکمه را بزن؛ هوش مصنوعی خروجی موتور را نقد می‌کند (نظر مشورتی، بدون اثر در امتیاز)

🧰 سیستم‌های قدیمی (دیپ‌سیک، گروک، پن‌جی‌پی‌تی، کلود):
- از منوی «🏆 داشبورد» قابل روشن‌شدن‌اند (نیازمند اجرای مجدد)

⚙️ تنظیمات در فایل app_settings.json ذخیره می‌شود. این برنامه مشاوره‌ی مالی نیست.
        """)

    def closeEvent(self, event):
        try:
            PaperPortfolio.instance().save()
        except Exception:
            pass
        if self.fetcher:
            self.fetcher.stop()
        if self.volume_thread:
            self.volume_thread.stop()
        event.accept()


# ===================================================================
# Table Model
# ===================================================================
class OptionsTableModel(QAbstractTableModel):
    def __init__(self, data=None, headers=None, scoring_results=None, volume_stats=None):
        super().__init__()
        self._data = data or []
        self._headers = headers or []
        self._scoring_results = scoring_results or {}
        self._volume_stats = volume_stats or {}

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self._headers)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if row >= len(self._data) or col >= len(self._headers):
            return None

        col_name = self._headers[col]
        
        if col_name in ["میانگین حجم 3 روزه", "میانگین حجم 5 روزه", "میانگین حجم 7 روزه",
                        "نسبت به میانگین 3 روزه", "نسبت به میانگین 5 روزه", "نسبت به میانگین 7 روزه"]:
            symbol = self._data[row].get("نماد", "")
            stats = self._volume_stats.get(symbol, {})
            
            if role == Qt.DisplayRole:
                if col_name == "میانگین حجم 3 روزه":
                    val = stats.get("avg_3d", 0)
                    return f"{val:,.0f}" if val > 0 else "-"
                elif col_name == "میانگین حجم 5 روزه":
                    val = stats.get("avg_5d", 0)
                    return f"{val:,.0f}" if val > 0 else "-"
                elif col_name == "میانگین حجم 7 روزه":
                    val = stats.get("avg_7d", 0)
                    return f"{val:,.0f}" if val > 0 else "-"
                elif col_name == "نسبت به میانگین 3 روزه":
                    val = stats.get("ratio_3d_pct", 0)
                    return f"{val:+.1f}%" if val != 0 else "-"
                elif col_name == "نسبت به میانگین 5 روزه":
                    val = stats.get("ratio_5d_pct", 0)
                    return f"{val:+.1f}%" if val != 0 else "-"
                elif col_name == "نسبت به میانگین 7 روزه":
                    val = stats.get("ratio_7d_pct", 0)
                    return f"{val:+.1f}%" if val != 0 else "-"
            
            if role == Qt.ForegroundRole:
                if "نسبت به" in col_name:
                    key = "ratio_3d_pct" if "3" in col_name else "ratio_5d_pct" if "5" in col_name else "ratio_7d_pct"
                    val = stats.get(key, 0)
                    if val > 20:
                        return QColor("#2e7d32")
                    elif val > 10:
                        return QColor("#43a047")
                    elif val > -10:
                        return QColor("#ffa000")
                    else:
                        return QColor("#c62828")
                return None
            
            if role == Qt.TextAlignmentRole:
                return Qt.AlignRight | Qt.AlignVCenter
            
            if role == Qt.ToolTipRole:
                avg_3d = stats.get("avg_3d", 0)
                avg_5d = stats.get("avg_5d", 0)
                avg_7d = stats.get("avg_7d", 0)
                return f"میانگین 3 روزه: {avg_3d:,.0f}\nمیانگین 5 روزه: {avg_5d:,.0f}\nمیانگین 7 روزه: {avg_7d:,.0f}"
            
            return None

        value = self._data[row].get(col_name, "-")

        if role == Qt.DisplayRole:
            if col_name == "نماد":
                symbol = str(value)
                scoring = self._scoring_results.get(symbol, {})
                color = scoring.get("color", "gray")
                emoji = {
                    "green": "🟢",
                    "yellow": "🟡", 
                    "orange": "🟠",
                    "red": "🔴",
                    "gray": "⚪"
                }.get(color, "⚪")
                return f"{emoji} {symbol}"
            if isinstance(value, float):
                return f"{value:.2f}" if value != int(value) else str(int(value))
            s = str(value)
            return s[:47] + "..." if len(s) > 50 else s

        if role == Qt.TextAlignmentRole:
            num_cols = {"حجم", "ارزش", "دلتا", "گاما", "تتا", "وگا", "حباب پریمیوم", 
                       "فاصله تا سررسید", "میانگین حجم 3 روزه", "میانگین حجم 5 روزه", 
                       "میانگین حجم 7 روزه"}
            if col_name in num_cols:
                return Qt.AlignRight | Qt.AlignVCenter
            return Qt.AlignCenter

        if role == Qt.ForegroundRole and col_name == "نماد":
            symbol = str(self._data[row].get("نماد", ""))
            scoring = self._scoring_results.get(symbol, {})
            color = scoring.get("color", "gray")
            color_map = {
                "green": QColor("#2e7d32"),
                "yellow": QColor("#f57f17"),
                "orange": QColor("#e65100"),
                "red": QColor("#c62828"),
                "gray": QColor("#757575")
            }
            return color_map.get(color, QColor("#757575"))

        if role == Qt.BackgroundRole and col_name == "نماد":
            symbol = str(self._data[row].get("نماد", ""))
            scoring = self._scoring_results.get(symbol, {})
            color = scoring.get("color", "gray")
            color_map = {
                "green": QColor(200, 230, 201, 80),
                "yellow": QColor(255, 249, 196, 80),
                "orange": QColor(255, 224, 178, 80),
                "red": QColor(255, 205, 210, 80),
                "gray": QColor(200, 200, 200, 80)
            }
            return color_map.get(color, QColor(200, 200, 200, 80))

        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and section < len(self._headers):
            names = {
                "نماد": "نماد",
                "دلتا": "Δ دلتا",
                "گاما": "Γ گاما",
                "تتا": "Θ تتا",
                "وگا": "V وگا",
                "رو": "ρ رو",
                "حباب پریمیوم": "حباب",
                "فاصله تا سررسید": "روز تا سررسید",
                "میانگین حجم 3 روزه": "میانگین 3 روزه",
                "میانگین حجم 5 روزه": "میانگین 5 روزه",
                "میانگین حجم 7 روزه": "میانگین 7 روزه",
                "نسبت به میانگین 3 روزه": "نسبت به 3 روزه",
                "نسبت به میانگین 5 روزه": "نسبت به 5 روزه",
                "نسبت به میانگین 7 روزه": "نسبت به 7 روزه",
            }
            return names.get(self._headers[section], self._headers[section])
        return None


# ===================================================================
# اجرای اصلی
# ===================================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    
    splash = SplashScreen()
    splash.show()
    splash.show_message("در حال راه‌اندازی OPTION SENTINEL...")
    
    app.processEvents()
    
    window = OptionsAnalyzer(splash)
    window.show()
    
    QTimer.singleShot(3000, splash.close)
    
    sys.exit(app.exec_())