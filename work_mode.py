import math
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QInputDialog, QMenu

class WorkMode(QObject):
    """维护手动专注计时。"""

    def __init__(self, pet, settings):
        super().__init__(pet)
        self.pet = pet
        self.settings = settings
        self.focus_minutes = settings.value("focus/minutes", 25, type=int)
        self.deadline = None
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.check)
        self.timer.start()

    @property
    def focused(self):
        return self.deadline is not None

    def animation_state(self):
        remaining = max(0, self.deadline - time.monotonic())
        return "working_first" if remaining > self.focus_minutes * 30 else "working_second"

    def remaining_text(self):
        if not self.focused:
            return ""
        remaining = max(0, math.ceil(self.deadline - time.monotonic()))
        minutes, seconds = divmod(remaining, 60)
        return f"{minutes:02d}:{seconds:02d}"

    def start_focus(self, minutes):
        self.focus_minutes = minutes
        self.settings.setValue("focus/minutes", minutes)
        self.settings.sync()
        self.deadline = time.monotonic() + minutes * 60
        self.refresh()

    def choose_duration(self):
        minutes, accepted = QInputDialog.getInt(
            self.pet, "开始专注", "专注时长（分钟）", self.focus_minutes, 1, 1440
        )
        if accepted:
            self.start_focus(minutes)

    def stop_focus(self):
        self.deadline = None
        self.refresh()

    def check(self):
        if self.focused and time.monotonic() >= self.deadline:
            self.deadline = None
            self.pet.reminders.request_focus_break()

        self.refresh()

    def refresh(self):
        status = f"专注剩余  {self.remaining_text()}" if self.focused else ""
        self.pet.info_panel.set_work_status(status)
        self.pet.refresh_work_state()

    def add_menu_actions(self, menu):
        submenu = QMenu("专注模式", menu)
        menu.addMenu(submenu)
        if self.focused:
            status = submenu.addAction(f"专注剩余 {self.remaining_text()}")
            status.setEnabled(False)
            submenu.addAction("结束专注", self.stop_focus)
        else:
            submenu.addAction("开始专注…", self.choose_duration)

    def shutdown(self):
        self.timer.stop()
