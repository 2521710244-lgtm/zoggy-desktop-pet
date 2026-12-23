import os
from pathlib import Path
import sys

import psutil
from PySide6.QtCore import QDateTime, QSettings, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QInputDialog, QLabel, QMenu, QVBoxLayout, QWidget

from weather import WeatherClient


WEATHER_INTERVAL_MS = 15 * 60 * 1000
PANEL_WIDTH = 196
PANEL_GAP = 6
FIELDS = {
    "time": "时间",
    "weather": "天气",
    "cpu": "CPU 占用",
    "memory": "内存占用",
}
if getattr(sys, "frozen", False):
    # 单文件 exe 会把程序资源解包到临时目录，设置必须保存在长期可写的位置。
    local_data = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    SETTINGS_PATH = local_data / "ZhegouDesktopPet" / "settings.ini"
else:
    SETTINGS_PATH = Path(__file__).resolve().parent / "settings.ini"


class InfoPanel(QWidget):
    def __init__(self, pet):
        super().__init__(
            pet,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.pet = pet
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(PANEL_WIDTH)

        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.settings = QSettings(str(SETTINGS_PATH), QSettings.Format.IniFormat)
        self.enabled = {
            key: self.settings.value(f"display/{key}", True, type=bool)
            for key in FIELDS
        }
        self.city = self.settings.value("weather/city", "", type=str)

        card = QFrame(self)
        card.setObjectName("infoCard")
        card.setStyleSheet("""
            QFrame#infoCard {
                background: #FFF3D5;
                color: #4A3521;
                border: 1px solid #E4BB71;
                border-radius: 12px;
            }
            QLabel {
                color: #4A3521;
                font-size: 12px;
                font-family: "Microsoft YaHei UI";
            }
            QLabel#clock {
                font-size: 22px;
                font-weight: bold;
                color: #63401E;
            }
            QLabel#source {
                font-size: 9px;
                color: #8A704D;
            }
            QLabel#workStatus {
                color: #805019;
                font-weight: bold;
            }
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(4)
        self.labels = {}
        for key in FIELDS:
            label = QLabel(card)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            if key == "time":
                label.setObjectName("clock")
            self.labels[key] = label
            layout.addWidget(label)
        self.source = QLabel("天气数据 · Open-Meteo", card)
        self.source.setObjectName("source")
        self.source.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.source)
        self.work_status = QLabel("", card)
        self.work_status.setObjectName("workStatus")
        self.work_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.work_status)

        self.weather = WeatherClient(self)
        self.weather.updated.connect(self.show_weather)
        self.weather_timer = QTimer(self)
        self.weather_timer.setInterval(WEATHER_INTERVAL_MS)
        self.weather_timer.timeout.connect(self.refresh_weather)
        self.info_timer = QTimer(self)
        self.info_timer.setInterval(1000)
        self.info_timer.timeout.connect(self.refresh_info)
        # cpu_percent 使用两次采样间的 CPU 时间差，先建立采样基准。
        psutil.cpu_percent(interval=None)
        self.labels["cpu"].setText("CPU · 采样中")
        self.labels["weather"].setText("请右键设置天气城市")
        self.refresh_info()
        self.update_visibility()

    def refresh_info(self):
        if self.enabled["time"]:
            self.labels["time"].setText(QDateTime.currentDateTime().toString("HH:mm:ss"))
        if self.enabled["cpu"]:
            cpu = psutil.cpu_percent(interval=None)
            self.labels["cpu"].setText(f"CPU  {cpu:.0f}%")
        if self.enabled["memory"]:
            memory = psutil.virtual_memory().percent
            self.labels["memory"].setText(f"内存  {memory:.0f}%")

    def show_weather(self, text):
        self.labels["weather"].setText(text)
        self.update_position()

    def refresh_weather(self):
        if self.enabled["weather"] and self.city:
            self.weather.fetch(self.city)

    def update_weather(self):
        self.weather_timer.stop()
        self.weather.cancel()
        if not self.enabled["weather"]:
            return
        if not self.city:
            self.show_weather("请右键设置天气城市")
            return
        self.show_weather(f"{self.city} · 读取天气中…")
        self.refresh_weather()
        self.weather_timer.start()

    def set_field(self, key, visible):
        self.enabled[key] = visible
        self.settings.setValue(f"display/{key}", visible)
        self.settings.sync()
        if key == "weather":
            self.update_weather()
        self.refresh_info()
        self.update_visibility()

    def choose_city(self):
        city, accepted = QInputDialog.getText(
            self.pet, "设置天气城市", "输入城市名称（例如上海或 Shanghai）", text=self.city
        )
        if accepted:
            self.city = city.strip()
            self.settings.setValue("weather/city", self.city)
            self.settings.sync()
            self.set_field("weather", True)

    def add_menu_actions(self, menu):
        display_menu = QMenu("显示与隐藏", menu)
        menu.addMenu(display_menu)
        for key, name in FIELDS.items():
            action = display_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(self.enabled[key])
            action.toggled.connect(lambda checked, field=key: self.set_field(field, checked))
        menu.addAction("设置天气城市…", self.choose_city)

    def update_visibility(self):
        for key, label in self.labels.items():
            label.setVisible(self.enabled[key])
        self.source.setVisible(self.enabled["weather"])
        has_work_status = bool(self.work_status.text())
        self.work_status.setVisible(has_work_status)
        if (self.pet.isVisible() and not self.pet.mini_active
                and any(self.enabled[key] for key in ("time", "cpu", "memory"))):
            if not self.info_timer.isActive():
                self.refresh_info()
                self.info_timer.start()
        else:
            self.info_timer.stop()
        self.setVisible(self.pet.isVisible() and not self.pet.mini_active
                        and (any(self.enabled.values()) or has_work_status))
        self.update_position()

    def set_work_status(self, text):
        if self.work_status.text() != text:
            self.work_status.setText(text)
            self.update_visibility()

    def update_position(self):
        if not self.isVisible():
            return
        self.layout().activate()
        self.adjustSize()
        rect = self.pet.geometry()
        screen = QApplication.screenAt(rect.center()) or self.pet.screen()
        area = screen.availableGeometry()
        # 优先放在这狗头顶，空间不足时跟随到下方。
        x = rect.center().x() - self.width() // 2
        y = rect.top() - self.height() - PANEL_GAP
        if y < area.top():
            y = rect.bottom() + PANEL_GAP + 1
        x = max(area.left(), min(x, area.right() - self.width() + 1))
        y = max(area.top(), min(y, area.bottom() - self.height() + 1))
        self.move(x, y)

    def shutdown(self):
        self.info_timer.stop()
        self.weather_timer.stop()
        self.weather.cancel()
        self.close()
