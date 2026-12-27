import ctypes
from collections import deque
import math
import random
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QActionGroup, QCursor, QIcon
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QLabel, QMenu, QMessageBox, QSystemTrayIcon, QWidget

from drag_motion import DragMotion
from info_panel import InfoPanel
from reminders import ReminderManager
from sprite_animation import SpritePlayer
from pet_themes import ThemeCatalog, ThemeDialog
from work_mode import WorkMode
from window_mode import foreground_mode

ASSET_DIR = Path(__file__).resolve().parent / "assets" / "local" / "zhegou"
PET_SIZE = 160
MIN_PET_SIZE = 80
MAX_PET_SIZE = 320
MINI_MAX_WIDTH = 108
MINI_MODES = {"auto": "自动切换", "on": "始终迷你", "off": "关闭迷你"}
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
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.state = None
        self.player = SpritePlayer(self.label, ASSET_DIR, PET_SIZE, self)
        self.theme_catalog = ThemeCatalog(ASSET_DIR, self.player.source_clips)
        self.theme_id = "classic"
        self.player.progressed.connect(self.update_movement)
        self.player.finished.connect(self.play_idle)
        self.move_easing = QEasingCurve(QEasingCurve.Type.InOutSine)
        self.drag_motion = DragMotion(self)
        self.drag_motion.finished.connect(self.finish_drag)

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
        self.normal_size = PET_SIZE
        self.mini_active = False
        self.mini_mode = "auto"
        self.last_foreground_mode = "normal"
        self.auto_hidden = False
        self.reveal_override = False
        self.normal_position = None
        self.mini_position = None

        self.play_idle()
        self.info_panel = InfoPanel(self)
        self.info_panel.update_weather()
        self.reminders = ReminderManager(self, self.info_panel.settings, system_idle_seconds)
        self.work = WorkMode(self, self.info_panel.settings)
        self.work.check()
        self.restore_appearance()
        self.position_save_timer = QTimer(self)
        self.position_save_timer.setSingleShot(True)
        self.position_save_timer.setInterval(600)
        self.position_save_timer.timeout.connect(self.save_appearance)
        self.display_timer = QTimer(self)
        self.display_timer.setInterval(500)
        self.display_timer.timeout.connect(self.check_display_mode)
        self.display_timer.start()
        self.setup_tray()
        self.refresh_mini_mode()
        self.behavior_timer.start()

    def screen_for_position(self, position, size):
        """选择目标中心所在屏幕；拔掉屏幕时回到最近的可用屏幕。"""
        center = position + QPoint(size.width() // 2, size.height() // 2)
        screen = QApplication.screenAt(center)
        if screen is not None:
            return screen
        return min(QApplication.screens(),
                   key=lambda item: (item.availableGeometry().center() - center).manhattanLength())

    def clamp_position(self, position, size):
        area = self.screen_for_position(position, size).availableGeometry()
        return QPoint(
            max(area.left(), min(position.x(), area.right() - size.width() + 1)),
            max(area.top(), min(position.y(), area.bottom() - size.height() + 1)),
        )

    def default_position(self, size):
        area = QApplication.primaryScreen().availableGeometry()
        return self.clamp_position(
            QPoint(area.right() - size.width() - 23, area.bottom() - size.height() - 23), size
        )

    def display_size(self):
        if self.mini_active:
            width = min(MINI_MAX_WIDTH, max(44, round(self.normal_size * 0.65)))
            return QSize(width, round(width * 225 / 320))
        return QSize(self.normal_size, self.normal_size)

    def resize_pet(self):
        size = self.display_size()
        self.setFixedSize(size)
        self.label.setGeometry(self.rect())
        self.player.set_size(size.width(), size.height())
        self.info_panel.update_position()
        self.reminders.update_position()

    def restore_appearance(self):
        settings = self.info_panel.settings
        saved_theme = settings.value("appearance/theme", "classic", type=str)
        if not self.set_theme(saved_theme, notify=False):
            settings.setValue("appearance/theme", self.theme_id)
            settings.sync()
        size = settings.value("appearance/size", PET_SIZE, type=int)
        self.normal_size = max(MIN_PET_SIZE, min(MAX_PET_SIZE, size))
        mode = settings.value("appearance/mini_mode", "auto", type=str)
        self.mini_mode = mode if mode in MINI_MODES else "auto"
        normal_size = QSize(self.normal_size, self.normal_size)
        saved_position = settings.value("appearance/normal_position")
        self.normal_position = (
            self.clamp_position(saved_position, normal_size)
            if isinstance(saved_position, QPoint) else self.default_position(normal_size)
        )
        saved_mini = settings.value("appearance/mini_position")
        if isinstance(saved_mini, QPoint):
            self.mini_position = saved_mini
        self.resize_pet()
        self.move(self.normal_position)

    def save_appearance(self):
        settings = self.info_panel.settings
        settings.setValue("appearance/theme", self.theme_id)
        settings.setValue("appearance/size", self.normal_size)
        settings.setValue("appearance/mini_mode", self.mini_mode)
        if self.normal_position is not None:
            settings.setValue("appearance/normal_position", self.normal_position)
        if self.mini_position is not None:
            settings.setValue("appearance/mini_position", self.mini_position)
        settings.sync()

    def set_theme(self, theme_id, notify=True):
        if theme_id == self.theme_id:
            return True
        try:
            clips = self.theme_catalog.load(theme_id)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            if notify:
                QMessageBox.warning(self, "换装失败", "这套服装的资源不可用，已保留当前形象。")
            return False
        self.player.replace_clips(clips)
        self.theme_id = theme_id
        if getattr(self, "tray", None) is not None:
            self.tray.setIcon(QIcon(clips["idle"][0][0]))
        self.info_panel.settings.setValue("appearance/theme", theme_id)
        self.info_panel.settings.sync()
        return True

    def choose_theme(self):
        dialog = ThemeDialog(self.theme_catalog, self.theme_id, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_theme(dialog.selected_theme())

    def choose_size(self):
        size, accepted = QInputDialog.getInt(
            self, "桌宠大小", "普通模式大小（像素）",
            self.normal_size, MIN_PET_SIZE, MAX_PET_SIZE, 10
        )
        if accepted:
            self.set_pet_size(size)

    def set_pet_size(self, size):
        self.normal_size = max(MIN_PET_SIZE, min(MAX_PET_SIZE, size))
        self.resize_pet()
        position = self.clamp_position(self.pos(), self.size())
        self.move(position)
        if self.mini_active:
            self.mini_position = position
        else:
            self.normal_position = position
        self.save_appearance()

    def add_appearance_actions(self, menu):
        appearance = QMenu("桌宠外观", menu)
        menu.addMenu(appearance)
        appearance.addAction(f"调整大小…（{self.normal_size} px）", self.choose_size)
        appearance.addAction(f"小狗形象…（{self.theme_catalog.themes[self.theme_id].name}）", self.choose_theme)
        mini_menu = QMenu("迷你模式", appearance)
        appearance.addMenu(mini_menu)
        group = QActionGroup(mini_menu)
        group.setExclusive(True)
        for mode, name in MINI_MODES.items():
            action = mini_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(mode == self.mini_mode)
            group.addAction(action)
            action.triggered.connect(lambda checked, value=mode: self.set_mini_mode(value))

    def set_mini_mode(self, mode):
        self.mini_mode = mode
        self.reveal_override = False
        self.refresh_mini_mode()
        self.save_appearance()

    def check_display_mode(self):
        if (self.menu_open or self.press_position is not None or self.drag_motion.active
                or (not self.isVisible() and not self.auto_hidden)):
            return
        self.refresh_mini_mode()

    def refresh_mini_mode(self):
        mode = foreground_mode()
        if mode is not None and mode != self.last_foreground_mode:
            self.last_foreground_mode = mode
            self.reveal_override = False
        automatic = self.mini_mode == "auto"
        fullscreen = self.last_foreground_mode == "fullscreen"
        if automatic and fullscreen and self.tray is not None and not self.reveal_override:
            if self.isVisible():
                self.hide_pet(automatic=True)
            return
        active = self.mini_mode == "on" or (
            automatic and self.last_foreground_mode == "video"
        )
        self.set_mini_active(active)
        if self.auto_hidden:
            self.show_pet(automatic=True)

    def set_mini_active(self, active):
        if self.mini_active == active:
            return
        if active:
            self.normal_position = self.pos()
            normal_size = QSize(self.normal_size, self.normal_size)
            screen = self.screen_for_position(self.normal_position, normal_size)
            area = screen.availableGeometry()
            self.mini_active = True
            self.resize_pet()
            # 默认贴近原来所在屏幕的左/右下角。若用户拖动过迷你宠物，恢复其位置。
            position = self.mini_position
            if position is None or not area.contains(position):
                left_side = self.normal_position.x() + self.normal_size // 2 < area.center().x()
                x = area.left() + 12 if left_side else area.right() - self.width() - 11
                position = QPoint(x, area.bottom() - self.height() - 11)
            self.mini_position = self.clamp_position(position, self.size())
            self.move(self.mini_position)
        else:
            position = self.normal_position
            self.mini_active = False
            self.resize_pet()
            self.normal_position = self.clamp_position(position, self.size())
            self.move(self.normal_position)
        self.cursor_near = self.cursor_is_near(QCursor.pos())
        self.approach_times.clear()
        self.play_idle()
        self.info_panel.update_visibility()
        self.reminders.update_position()
        self.save_appearance()

    def update_movement(self, fraction):
        if self.state == "moving":
            progress = self.move_easing.valueForProgress(fraction)
            distance = self.wander_target - self.wander_start
            self.move(self.wander_start + distance * progress)

    def set_state(self, state):
        if self.mini_active:
            state = "mini"
        previous = self.state
        self.state = state
        clip = state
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
            self.mini_active
            or self.drag_motion.active
            or not self.isVisible()
            or self.press_position is not None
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
        if (self.press_position is not None or self.menu_open or self.reminders.active is not None
                or self.drag_motion.active or not self.isVisible()):
            return

        if self.mini_active or self.state == "happy":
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
            if self.drag_motion.active:
                self.drag_motion.cancel()
                self.play_idle()
            if self.state in ("moving", "sleep"):
                self.play_idle()
            self.press_position = event.globalPosition().toPoint()
            self.drag_offset = self.press_position - self.pos()
            self.is_dragging = False
            self.drag_motion.begin(self.press_position)
            event.accept()

    def mouseMoveEvent(self, event):
        if self.press_position is None:
            return

        position = event.globalPosition().toPoint()
        distance = (position - self.press_position).manhattanLength()
        if self.is_dragging or distance >= QApplication.startDragDistance():
            if not self.is_dragging:
                self.set_state("dragging")
                if self.theme_id == "winter" and not self.mini_active:
                    self.drag_offset = self.player.drag_pivot()
                    self.player.pivot_enabled = True
            self.is_dragging = True
            self.drag_motion.track(position, position - self.drag_offset)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.press_position is not None:
            self.last_local_activity = time.monotonic()
            dragging = self.is_dragging
            self.press_position = None
            self.is_dragging = False
            if dragging:
                self.drag_motion.release()
            else:
                self.drag_motion.cancel()
                self.play_happy()
        event.accept()

    def finish_drag(self):
        self.save_appearance()
        self.play_idle()
        self.check_display_mode()

    def setup_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = QIcon(self.player.source_clips["idle"][0][0])
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("这狗桌宠 · 点击显示或隐藏")
        self.tray_menu = QMenu(self)
        self.tray_toggle_action = self.tray_menu.addAction("隐藏桌宠", self.toggle_hidden)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction("退出桌宠", self.close)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.show()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_hidden()

    def toggle_hidden(self):
        if self.isVisible():
            self.hide_pet()
        else:
            self.show_pet()

    def hide_pet(self, automatic=False):
        if not self.isVisible():
            return
        self.auto_hidden = automatic
        self.drag_motion.cancel()
        self.press_position = None
        self.is_dragging = False
        self.move(self.clamp_position(self.pos(), self.size()))
        self.save_appearance()
        self.position_save_timer.stop()
        self.behavior_timer.stop()
        if not automatic:
            self.display_timer.stop()
        # 暂时隐藏提醒，保留原到期时间，恢复显示时重新检查。
        self.reminders.close_popup(restore=False)
        self.play_idle()
        self.player.stop()
        self.hide()

    def show_pet(self, automatic=False):
        if self.isVisible():
            return
        self.auto_hidden = False
        if not automatic:
            current_mode = foreground_mode()
            if current_mode is not None:
                self.last_foreground_mode = current_mode
            self.reveal_override = self.last_foreground_mode == "fullscreen"
        self.refresh_mini_mode()
        self.show()
        self.play_idle()
        self.cursor_near = self.cursor_is_near(QCursor.pos())
        self.last_local_activity = time.monotonic()
        self.behavior_timer.start()
        self.display_timer.start()
        self.reminders.check()

    def contextMenuEvent(self, event):
        self.menu_open = True
        if self.drag_motion.active:
            self.drag_motion.cancel()
            self.play_idle()
        if self.state == "moving":
            self.play_idle()
        menu = QMenu(self)
        self.add_appearance_actions(menu)
        self.info_panel.add_menu_actions(menu)
        menu.addSeparator()
        self.reminders.add_menu_actions(menu)
        menu.addSeparator()
        self.work.add_menu_actions(menu)
        menu.addSeparator()
        if self.tray is not None:
            menu.addAction("隐藏桌宠", self.hide_pet)
        menu.addAction("退出桌宠", self.close)
        menu.exec(event.globalPos())
        self.menu_open = False
        if self.isVisible():
            self.refresh_work_state()
            self.check_display_mode()

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, "position_save_timer"):
            if self.mini_active:
                self.mini_position = self.pos()
            else:
                self.normal_position = self.pos()
            # 拖拽或逐帧移动时合并频繁写入，停稳再保存。
            self.position_save_timer.start()
        if hasattr(self, "info_panel"):
            self.info_panel.update_position()
        if hasattr(self, "reminders"):
            self.reminders.update_position()

    def showEvent(self, event):
        super().showEvent(event)
        if getattr(self, "tray", None) is not None:
            self.tray_toggle_action.setText("隐藏桌宠")
        if hasattr(self, "info_panel"):
            self.info_panel.update_visibility()

    def hideEvent(self, event):
        super().hideEvent(event)
        if getattr(self, "tray", None) is not None:
            self.tray_toggle_action.setText("显示桌宠")
        if hasattr(self, "info_panel"):
            self.info_panel.info_timer.stop()
            self.info_panel.hide()

    def closeEvent(self, event):
        self.behavior_timer.stop()
        self.display_timer.stop()
        self.position_save_timer.stop()
        self.drag_motion.cancel()
        if self.tray is not None:
            self.tray.hide()
        if self.mini_active:
            self.mini_position = self.pos()
        else:
            self.normal_position = self.pos()
        self.save_appearance()
        self.player.stop()
        self.work.shutdown()
        self.reminders.shutdown()
        self.info_panel.shutdown()
        super().closeEvent(event)
        QApplication.instance().quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    pet = DesktopPet()
    pet.show()
    pet.check_display_mode()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
