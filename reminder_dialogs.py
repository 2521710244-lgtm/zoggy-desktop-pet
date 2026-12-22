from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


def minute_input(value, minimum=1):
    spin = QSpinBox()
    spin.setRange(minimum, 1440)
    spin.setSuffix(" 分钟")
    spin.setValue(value)
    return spin


def datetime_input(value):
    editor = QDateTimeEdit(value)
    editor.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
    editor.setCalendarPopup(True)
    return editor


def add_dialog_buttons(layout, dialog):
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)


class ReminderSettingsDialog(QDialog):
    def __init__(self, manager):
        super().__init__(manager.pet)
        self.setWindowTitle("提醒设置")
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)

        water_group = QGroupBox("喝水提醒")
        water_layout = QFormLayout(water_group)
        self.water_enabled = QCheckBox("启用喝水提醒")
        self.water_enabled.setChecked(manager.water_enabled)
        self.water_interval = minute_input(manager.water_minutes)
        self.water_next = datetime_input(QDateTime.fromSecsSinceEpoch(int(manager.water_next_at)))
        self.water_interval.valueChanged.connect(self.reset_water_next)
        water_layout.addRow(self.water_enabled)
        water_layout.addRow("提醒间隔", self.water_interval)
        water_layout.addRow("下次提醒时间", self.water_next)
        tip = QLabel("调整间隔后会重新计算下次时间，也可以手动修改。")
        tip.setWordWrap(True)
        water_layout.addRow(tip)
        layout.addWidget(water_group)

        rest_group = QGroupBox("久坐休息提醒")
        rest_layout = QFormLayout(rest_group)
        self.rest_enabled = QCheckBox("启用休息提醒")
        self.rest_enabled.setChecked(manager.rest_enabled)
        self.rest_interval = minute_input(manager.rest_minutes)
        rest_layout.addRow(self.rest_enabled)
        rest_layout.addRow("连续使用时长", self.rest_interval)
        description = QLabel("电脑闲置 1 分钟后暂停累计，闲置达到 5 分钟重新计时。")
        description.setWordWrap(True)
        rest_layout.addRow(description)
        reset_button = QPushButton("重新开始休息计时")
        reset_button.clicked.connect(self.reset_rest)
        rest_layout.addRow(reset_button)
        self.reset_rest_requested = False
        layout.addWidget(rest_group)

        snooze_layout = QFormLayout()
        self.snooze_interval = minute_input(manager.snooze_minutes)
        snooze_layout.addRow("稍后提醒间隔", self.snooze_interval)
        layout.addLayout(snooze_layout)
        add_dialog_buttons(layout, self)

    def reset_water_next(self, minutes):
        self.water_next.setDateTime(QDateTime.currentDateTime().addSecs(minutes * 60))

    def reset_rest(self):
        self.reset_rest_requested = True
        QMessageBox.information(self, "休息计时", "保存设置后会重新开始计时。")


class TodoEditor(QDialog):
    def __init__(self, parent, todo=None):
        super().__init__(parent)
        self.setWindowTitle("编辑待办" if todo else "新建待办")
        self.setMinimumWidth(355)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_input = QLineEdit(todo.title if todo else "")
        self.title_input.setMaxLength(160)
        self.title_input.setPlaceholderText("例如：提交作业")
        date = (
            QDateTime.fromSecsSinceEpoch(int(todo.due_at))
            if todo else QDateTime.currentDateTime().addSecs(5 * 60)
        )
        self.due_input = datetime_input(date)
        self.repeat_input = minute_input(todo.repeat_minutes if todo else 0, minimum=0)
        self.repeat_input.setSpecialValueText("仅一次")
        form.addRow("事项内容", self.title_input)
        form.addRow("提醒时间", self.due_input)
        form.addRow("重复间隔", self.repeat_input)
        layout.addLayout(form)
        add_dialog_buttons(layout, self)

    def accept(self):
        if not self.title_input.text().strip():
            QMessageBox.warning(self, "待办事项", "请输入事项内容。")
            return
        if not self.due_input.dateTime().isValid():
            QMessageBox.warning(self, "待办事项", "请选择有效的提醒时间。")
            return
        super().accept()

    def values(self):
        return (
            self.title_input.text().strip(),
            self.due_input.dateTime().toSecsSinceEpoch(),
            self.repeat_input.value(),
        )


class TodoListDialog(QDialog):
    def __init__(self, manager):
        super().__init__(manager.pet)
        self.manager = manager
        self.setWindowTitle("这狗的待办事项")
        self.resize(690, 360)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["事项", "提醒时间", "重复间隔", "状态"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(lambda _: self.edit_todo())
        self.table.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.table)

        buttons = QHBoxLayout()
        add = QPushButton("新建")
        add.clicked.connect(self.add_todo)
        self.edit = QPushButton("编辑")
        self.edit.clicked.connect(self.edit_todo)
        self.finish = QPushButton("标记完成")
        self.finish.clicked.connect(self.finish_todo)
        self.delete = QPushButton("删除")
        self.delete.clicked.connect(self.delete_todo)
        close = QPushButton("关闭")
        close.clicked.connect(self.accept)
        for button in (add, self.edit, self.finish, self.delete):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.refresh()

    def selected_todo(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        todo_id = item.data(Qt.ItemDataRole.UserRole)
        return self.manager.find_todo(todo_id)

    def refresh(self):
        todos = sorted(self.manager.todos, key=lambda todo: (todo.completed, todo.due_at))
        self.table.setRowCount(0)
        for todo in todos:
            row = self.table.rowCount()
            self.table.insertRow(row)
            due = QDateTime.fromSecsSinceEpoch(int(todo.due_at)).toString("yyyy-MM-dd HH:mm:ss")
            cells = (
                todo.title, due,
                f"每 {todo.repeat_minutes} 分钟" if todo.repeat_minutes else "仅一次",
                "已完成" if todo.completed else "待完成",
            )
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, todo.id)
                self.table.setItem(row, column, item)
        self.table.clearSelection()
        self.table.setCurrentItem(None)
        self.update_buttons()

    def update_buttons(self):
        todo = self.selected_todo()
        for button in (self.edit, self.finish, self.delete):
            button.setEnabled(todo is not None)
        self.finish.setText("恢复待办" if todo and todo.completed else "标记完成")

    def add_todo(self):
        editor = TodoEditor(self)
        if editor.exec():
            self.manager.add_todo(*editor.values())
            self.refresh()
        editor.deleteLater()

    def edit_todo(self):
        todo = self.selected_todo()
        if todo is None:
            return
        editor = TodoEditor(self, todo)
        if editor.exec():
            self.manager.update_todo(todo, *editor.values())
            self.refresh()
        editor.deleteLater()

    def finish_todo(self):
        todo = self.selected_todo()
        if todo is not None:
            self.manager.finish_todo(todo)
            self.refresh()

    def delete_todo(self):
        todo = self.selected_todo()
        if todo is not None and QMessageBox.question(
            self, "删除待办", f"确定删除「{todo.title}」吗？"
        ) == QMessageBox.StandardButton.Yes:
            self.manager.delete_todo(todo)
            self.refresh()
