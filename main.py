import ctypes
from collections import deque
import math
import random
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QWidget

from info_panel import InfoPanel
from reminders import ReminderManager
from sprite_animation import SpritePlayer
from work_mode import WorkMode

ASSET_DIR = Path(__file__).resolve().parent / "assets" / "local" / "zhegou"
PET_SIZE = 160
SLEEP_AFTER_SECONDS = 60
WANDER_DELAY = (8, 15)
WANDER_RADIUS = 50
TIMED_STATES = {"happy", "approach", "flowers", "moving"}
WORK_STATES = {"working_first", "working_second"}
APPROACH_WINDOW = 60
REMINDER_STATES = {"water": "drink", "rest": "rest", "focus": "rest", "todo": "approach"}
NEAR_DISTANCE = 60
FAR_DISTANCE = 100


def system_idle_seconds():
    """读取 Windows 自上一次键盘或鼠标输入以来的时间。"""
    if sys.platform != "win32":
        return None

    class LastInputInfo(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LastInputInfo()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return None

    # GetTickCount 使用 32 位毫秒计数，取模兼容计数回绕。
    elapsed = (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
    return elapsed / 1000


class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("这狗桌宠")

        # 隐藏标题栏，保留透明背景，并让窗口始终位于普通窗口上方。
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(PET_SIZE, PET_SIZE)

        self.label = QLabel(self)
        self.label.setGeometry(self.rect())
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.state = None
        self.player = SpritePlayer(self.label, ASSET_DIR, PET_SIZE, self)
        self.player.progressed.connect(self.update_movement)
        self.player.finished.connect(self.play_idle)
        self.move_easing = QEasingCurve(QEasingCurve.Type.InOutSine)

        self.behavior_timer = QTimer(self)
        self.behavior_timer.setInterval(100)
        self.behavior_timer.timeout.connect(self.update_behavior)
        self.last_cursor_position = QCursor.pos()
        self.last_local_activity = time.monotonic()
        self.cursor_near = False
        self.approach_times = deque()
        self.menu_open = False
        self.next_wander_at = 0

        self.press_position = None
        self.drag_offset = QPoint()
        self.is_dragging = False
        self.work = None

        self.place_on_desktop()
        self.play_idle()
        self.info_panel = InfoPanel(self)
        self.info_panel.update_weather()
        self.reminders = ReminderManager(self, self.info_panel.settings, system_idle_seconds)
        self.work = WorkMode(self, self.info_panel.settings)
        self.work.check()
        self.behavior_timer.start()

    def place_on_desktop(self):
        # availableGeometry 会排除 Windows 任务栏占用的空间。
        area = QApplication.primaryScreen().availableGeometry()
        margin = 24
        self.move(
            area.right() - self.width() - margin + 1,
            area.bottom() - self.height() - margin + 1,
        )

    def update_movement(self, fraction):
        if self.state == "moving":
            progress = self.move_easing.valueForProgress(fraction)
            distance = self.wander_target - self.wander_start
            self.move(self.wander_start + distance * progress)

    def set_state(self, state):
        previous = self.state
        self.state = state
        clip = "idle" if state == "dragging" else state
        looping = state not in TIMED_STATES or state == self.active_reminder_state()
        if (previous != state or not looping or self.player.looping != looping
                or not self.player.timer.isActive()):
            self.player.play(clip, looping)

        if state == "idle":
            self.schedule_wander()

    def play_idle(self):
        reminder = self.active_reminder_state()
        if reminder:
            self.set_state(reminder)
        elif self.work is not None and self.work.focused:
            self.set_state(self.work.animation_state())
        else:
            self.set_state("idle")

    def active_reminder_state(self):
        reminders = getattr(self, "reminders", None)
        if reminders is not None and reminders.active is not None:
            return REMINDER_STATES[reminders.active[0]]
        return None

    def show_reminder_animation(self, kind):
        self.set_state(REMINDER_STATES[kind])

    def refresh_work_state(self):
        if (
            self.press_position is not None
            or self.menu_open
            or self.reminders.active is not None
            or self.state in ("happy", "approach", "flowers", "dragging")
        ):
            return
        if self.work.focused:
            state = self.work.animation_state()
            if self.state != state:
                self.set_state(state)
        elif self.state in WORK_STATES:
            self.set_state("idle")

    def play_happy(self):
        self.set_state("happy")

    def react_to_approach(self, now):
        # 滚动统计最近一分钟内从范围外进入范围内的次数。
        while self.approach_times and now - self.approach_times[0] >= APPROACH_WINDOW:
            self.approach_times.popleft()
        self.approach_times.append(now)
        self.set_state("flowers" if len(self.approach_times) >= 3 else "approach")

    def schedule_wander(self):
        self.next_wander_at = time.monotonic() + random.uniform(*WANDER_DELAY)

    def start_wandering(self):
        screen = QApplication.screenAt(self.geometry().center()) or self.screen()
        area = screen.availableGeometry()
        start = self.pos()
        target = QPoint(
            start.x() + random.randint(-WANDER_RADIUS, WANDER_RADIUS),
            start.y() + random.randint(-WANDER_RADIUS, WANDER_RADIUS),
        )
        # 限制目标在当前显示器的可用区域内，避免移出屏幕或压住任务栏。
        max_x = max(area.left(), area.right() - self.width() + 1)
        max_y = max(area.top(), area.bottom() - self.height() + 1)
        target.setX(max(area.left(), min(max_x, target.x())))
        target.setY(max(area.top(), min(max_y, target.y())))

        distance = math.hypot(target.x() - start.x(), target.y() - start.y())
        if distance < 10:
            self.schedule_wander()
            return

        self.wander_start = start
        self.wander_target = target
        self.set_state("moving")

    def cursor_is_near(self, cursor):
        # 接近和远离使用不同距离，减少鼠标处于边界时反复触发。
        distance = FAR_DISTANCE if self.cursor_near else NEAR_DISTANCE
        return self.geometry().adjusted(
            -distance, -distance, distance, distance
        ).contains(cursor)

    def update_behavior(self):
        now = time.monotonic()
        cursor = QCursor.pos()
        if cursor != self.last_cursor_position:
            self.last_local_activity = now
            self.last_cursor_position = cursor

        near = self.cursor_is_near(cursor)
        just_entered = near and not self.cursor_near
        self.cursor_near = near

        # 手动交互优先，拖拽和菜单打开期间暂停自主行为。
        if self.press_position is not None or self.menu_open or self.reminders.active is not None:
            return

        if self.state == "happy":
            return

        self.refresh_work_state()
        if self.work.focused:
            return

        if just_entered:
            self.react_to_approach(now)
            return
        if self.state in ("approach", "flowers"):
            return

        idle_seconds = now - self.last_local_activity
        windows_idle = system_idle_seconds()
        if windows_idle is not None:
            idle_seconds = min(idle_seconds, windows_idle)

        if idle_seconds >= SLEEP_AFTER_SECONDS:
            if self.state != "sleep":
                self.set_state("sleep")
            return

        if self.state == "sleep":
            self.set_state("idle")
            return

        if not near and self.state == "idle" and now >= self.next_wander_at:
            self.start_wandering()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.last_local_activity = time.monotonic()
            if self.state in ("moving", "sleep"):
                self.play_idle()
            self.press_position = event.globalPosition().toPoint()
            self.drag_offset = self.press_position - self.pos()
            self.is_dragging = False
            event.accept()

    def mouseMoveEvent(self, event):
        if self.press_position is None:
            return

        position = event.globalPosition().toPoint()
        distance = (position - self.press_position).manhattanLength()
        if self.is_dragging or distance >= QApplication.startDragDistance():
            if not self.is_dragging:
                self.set_state("dragging")
            self.is_dragging = True
            self.move(position - self.drag_offset)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.press_position is not None:
            self.last_local_activity = time.monotonic()
            if self.is_dragging:
                self.play_idle()
            else:
                self.play_happy()
        self.press_position = None
        self.is_dragging = False
        event.accept()

    def contextMenuEvent(self, event):
        self.menu_open = True
        if self.state == "moving":
            self.play_idle()
        menu = QMenu(self)
        self.info_panel.add_menu_actions(menu)
        menu.addSeparator()
        self.reminders.add_menu_actions(menu)
        menu.addSeparator()
        self.work.add_menu_actions(menu)
        menu.addSeparator()
        menu.addAction("退出桌宠", self.close)
        menu.exec(event.globalPos())
        self.menu_open = False
        if self.isVisible():
            self.refresh_work_state()

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, "info_panel"):
            self.info_panel.update_position()
        if hasattr(self, "reminders"):
            self.reminders.update_position()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "info_panel"):
            self.info_panel.update_visibility()

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "info_panel"):
            self.info_panel.hide()

    def closeEvent(self, event):
        self.behavior_timer.stop()
        self.player.stop()
        self.work.shutdown()
        self.reminders.shutdown()
        self.info_panel.shutdown()
        super().closeEvent(event)
        QApplication.instance().quit()


def main():
    app = QApplication(sys.argv)
    pet = DesktopPet()
    pet.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
