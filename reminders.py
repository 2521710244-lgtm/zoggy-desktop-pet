import json
import time
from dataclasses import asdict, dataclass
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from reminder_dialogs import ReminderSettingsDialog, TodoListDialog


IDLE_PAUSE_SECONDS = 60
BREAK_RESET_SECONDS = 5 * 60


@dataclass
class Todo:
    id: str
    title: str
    due_at: float
    repeat_minutes: int = 0
    completed: bool = False


class ReminderPopup(QDialog):
    def __init__(self, pet, message, button_text, snooze_minutes):
        super().__init__(pet, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("这狗提醒")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(300)
        self.setStyleSheet("""
            QDialog { background: #FFF3D5; }
            QLabel { color: #4A3521; font: 14px "Microsoft YaHei UI"; }
            QPushButton { padding: 7px; border: 1px solid #E4BB71;
                border-radius: 7px; background: #FFF9EA; color: #63401E; }
            QPushButton:hover { background: #FFE3A5; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        label = QLabel(message)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        buttons = QHBoxLayout()
        self.snooze_button = QPushButton(f"稍后 {snooze_minutes} 分钟")
        self.done_button = QPushButton(button_text)
        self.done_button.setStyleSheet("background: #F7CF75; font-weight: bold;")
        buttons.addWidget(self.snooze_button)
        buttons.addWidget(self.done_button)
        layout.addLayout(buttons)


class ReminderManager(QObject):
    def __init__(self, pet, settings, idle_seconds):
        super().__init__(pet)
        self.pet = pet
        self.settings = settings
        self.idle_seconds = idle_seconds
        self.water_enabled = settings.value("reminders/water_enabled", True, type=bool)
        self.water_minutes = settings.value("reminders/water_minutes", 60, type=int)
        # QSettings 的 type=float 在部分 Qt 版本会以单精度读取时间戳，
        # 先读取原始值，再由 Python 转换，避免重启时丢失秒数。
        default_due = time.time() + self.water_minutes * 60
        try:
            self.water_next_at = float(settings.value("reminders/water_next_at", default_due))
        except (TypeError, ValueError):
            self.water_next_at = default_due
        self.rest_enabled = settings.value("reminders/rest_enabled", True, type=bool)
        self.rest_minutes = settings.value("reminders/rest_minutes", 45, type=int)
        self.snooze_minutes = settings.value("reminders/snooze_minutes", 5, type=int)

        self.todos = self.load_todos()
        self.rest_elapsed = 0.0
        self.rest_snooze_until = 0.0
        self.focus_break_at = None
        self.last_check = time.monotonic()
        self.active = None
        self.popup = None
        self.editing = False

        self.save_settings()
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.check)
        self.timer.start()

    def save_settings(self):
        self.settings.setValue("reminders/water_enabled", self.water_enabled)
        self.settings.setValue("reminders/water_minutes", self.water_minutes)
        self.settings.setValue("reminders/water_next_at", self.water_next_at)
        self.settings.setValue("reminders/rest_enabled", self.rest_enabled)
        self.settings.setValue("reminders/rest_minutes", self.rest_minutes)
        self.settings.setValue("reminders/snooze_minutes", self.snooze_minutes)
        self.settings.sync()

    def load_todos(self):
        try:
            return [
                Todo(**item)
                for item in json.loads(self.settings.value("reminders/todos", "[]", type=str))
            ]
        except (ValueError, TypeError):
            return []

    def save_todos(self):
        self.settings.setValue(
            "reminders/todos",
            json.dumps([asdict(todo) for todo in self.todos], ensure_ascii=False),
        )
        self.settings.sync()

    def add_todo(self, title, due_at, repeat_minutes=0):
        todo = Todo(uuid4().hex, title, due_at, repeat_minutes)
        self.todos.append(todo)
        self.save_todos()
        return todo

    def find_todo(self, todo_id):
        return next((todo for todo in self.todos if todo.id == todo_id), None)

    def update_todo(self, todo, title, due_at, repeat_minutes):
        todo.title = title
        todo.due_at = due_at
        todo.repeat_minutes = repeat_minutes
        self.save_todos()

    def finish_todo(self, todo):
        todo.completed = not todo.completed
        self.save_todos()

    def delete_todo(self, todo):
        self.todos.remove(todo)
        self.save_todos()

    def add_menu_actions(self, menu):
        menu.addAction("提醒设置…", self.show_settings)
        menu.addAction("待办事项…", self.show_todos)

    def show_settings(self):
        self.close_popup()
        self.editing = True
        dialog = ReminderSettingsDialog(self)
        try:
            if dialog.exec():
                self.water_enabled = dialog.water_enabled.isChecked()
                self.water_minutes = dialog.water_interval.value()
                self.water_next_at = dialog.water_next.dateTime().toSecsSinceEpoch()
                rest_enabled = dialog.rest_enabled.isChecked()
                rest_minutes = dialog.rest_interval.value()
                if dialog.reset_rest_requested or (
                    rest_enabled, rest_minutes
                ) != (self.rest_enabled, self.rest_minutes):
                    self.rest_elapsed = 0
                    self.rest_snooze_until = 0
                self.rest_enabled = rest_enabled
                self.rest_minutes = rest_minutes
                self.snooze_minutes = dialog.snooze_interval.value()
                self.save_settings()
        finally:
            dialog.deleteLater()
            self.editing = False

    def show_todos(self):
        self.close_popup()
        self.editing = True
        dialog = TodoListDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.editing = False

    def update_rest_time(self):
        now = time.monotonic()
        elapsed = min(now - self.last_check, 5.0)
        self.last_check = now
        if not self.rest_enabled:
            return

        idle = self.idle_seconds()
        if idle is None:
            # 在无法检测系统闲置时间的环境中，按应用运行时间累计。
            idle = 0
        if idle >= BREAK_RESET_SECONDS:
            self.rest_elapsed = 0
            self.rest_snooze_until = 0
            if self.active == ("rest", None):
                self.close_popup()
        elif idle < IDLE_PAUSE_SECONDS and elapsed > 0:
            self.rest_elapsed += elapsed

    def check(self):
        self.update_rest_time()
        if (
            self.active is not None
            or self.editing
            or self.pet.menu_open
            or self.pet.press_position is not None
            or self.pet.drag_motion.active
            or self.pet.state in ("happy", "moving")
            or not self.pet.isVisible()
        ):
            return

        now = time.time()
        due_todos = [
            todo for todo in self.todos if not todo.completed and todo.due_at <= now
        ]
        if self.focus_break_at is not None and now >= self.focus_break_at:
            self.show_popup("focus")
        elif due_todos:
            todo = min(due_todos, key=lambda item: item.due_at)
            self.show_popup("todo", todo)
        elif self.water_enabled and now >= self.water_next_at:
            self.show_popup("water")
        elif (
            self.rest_enabled
            and not self.pet.work.focused
            and self.focus_break_at is None
            and self.rest_elapsed >= self.rest_minutes * 60
            and now >= self.rest_snooze_until
        ):
            self.show_popup("rest")

    def show_popup(self, kind, todo=None):
        title, button = {
            "water": ("该喝水啦！休息一下，记得补充水分。", "喝过啦"),
            "rest": ("工作辛苦啦！起来活动一下，看看远处吧。", "休息好了"),
            "focus": ("专注任务完成啦！起来活动一下，休息一会儿吧。", "休息好了"),
            "todo": (f"待办提醒\n{todo.title if todo else ''}", "完成本次"),
        }[kind]
        self.active = (kind, todo.id if todo else None)
        self.popup = ReminderPopup(self.pet, title, button, self.snooze_minutes)
        self.popup.done_button.clicked.connect(self.complete_active)
        self.popup.snooze_button.clicked.connect(self.snooze_active)
        # 关闭提示框等同于稍后提醒，避免误关后忘记事项。
        self.popup.rejected.connect(self.snooze_active)
        self.pet.show_reminder_animation(kind)
        self.popup.show()
        self.update_position()

    def request_focus_break(self):
        self.focus_break_at = time.time()
        self.check()

    def update_position(self):
        if self.popup is None:
            return
        rect = self.pet.geometry()
        screen = QApplication.screenAt(rect.center()) or self.pet.screen()
        area = screen.availableGeometry()
        x = rect.left() - self.popup.width() - 10
        if x < area.left():
            x = rect.right() + 11
        y = rect.center().y() - self.popup.height() // 2
        x = max(area.left(), min(x, area.right() - self.popup.width() + 1))
        y = max(area.top(), min(y, area.bottom() - self.popup.height() + 1))
        self.popup.move(x, y)

    def complete_active(self):
        self.resolve_active(snooze=False)

    def snooze_active(self):
        self.resolve_active(snooze=True)

    def resolve_active(self, snooze):
        if self.active is None:
            return
        kind, todo_id = self.active
        now = time.time()
        snooze_at = now + self.snooze_minutes * 60

        if kind == "water":
            self.water_next_at = snooze_at if snooze else now + self.water_minutes * 60
            self.save_settings()
        elif kind == "rest":
            if snooze:
                self.rest_snooze_until = snooze_at
            else:
                self.rest_elapsed = 0
                self.rest_snooze_until = 0
        elif kind == "focus":
            self.focus_break_at = snooze_at if snooze else None
            if not snooze:
                self.rest_elapsed = 0
                self.rest_snooze_until = 0
        else:
            todo = self.find_todo(todo_id)
            if todo is not None:
                if snooze:
                    todo.due_at = snooze_at
                elif todo.repeat_minutes:
                    todo.due_at = now + todo.repeat_minutes * 60
                else:
                    todo.completed = True
                self.save_todos()
        self.close_popup()

    def close_popup(self, restore=True):
        previous_state = self.pet.active_reminder_state()
        self.active = None
        if self.popup is not None:
            self.popup.hide()
            self.popup.deleteLater()
            self.popup = None
        if restore and previous_state is not None and self.pet.state == previous_state:
            self.pet.play_idle()

    def shutdown(self):
        self.timer.stop()
        self.close_popup(restore=False)
