"""服装资源与预览选择。所有主题使用相同的桌宠状态名。"""

import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QListWidget,
                               QListWidgetItem, QVBoxLayout)

from sprite_animation import SpritePlayer


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    directory: Path
    description: str = ""


class ThemeCatalog:
    def __init__(self, asset_dir, classic_clips):
        self.classic_clips = classic_clips
        self.themes = {"classic": Theme("classic", "经典小狗", asset_dir, "经典形象 · 包含原有全部动作。©️这狗ZOGGY")}
        for directory in sorted((asset_dir / "themes").glob("*")):
            try:
                metadata = json.loads((directory / "theme.json").read_text(encoding="utf-8"))
                if (directory.name == "classic" or not isinstance(metadata["name"], str)
                        or not isinstance(metadata.get("description", ""), str)):
                    continue
                self.themes[directory.name] = Theme(directory.name, metadata["name"], directory,
                                                    metadata.get("description", ""))
            except (OSError, ValueError, TypeError, KeyError):
                continue

    def load(self, theme_id):
        if theme_id == "classic":
            return self.classic_clips
        theme = self.themes[theme_id]
        clips = SpritePlayer.load_clips(theme.directory, optional=True)
        # 待机是每套服装的最低要求。其他动作可复用同套服装已有的帧。
        idle = clips["idle"]
        alternatives = {"flowers": "approach", "happy": "approach", "working_second": "working_first",
                        "drink": "approach", "rest": "sleep"}
        resolved = {}
        for name, (_, original_ends) in self.classic_clips.items():
            frames, ends = clips.get(name, clips.get(alternatives.get(name), idle))
            if name in {"happy", "moving", "approach", "flowers"}:
                # 保留互动和随机移动的原始时长，复用帧也会正常结束。
                duration = original_ends[-1]
                ends = [end * duration / ends[-1] for end in ends]
            resolved[name] = (frames, ends)
        return resolved


class ThemeDialog(QDialog):
    def __init__(self, catalog, current_id, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择小狗形象")
        self.setMinimumSize(460, 340)
        self.setStyleSheet("""
            QDialog { background: #FFF9EE; font-family: 'Microsoft YaHei UI'; font-size: 13px; }
            QLabel { color: #594532; }
            QListWidget { background: #FFFCF6; color: #594532; border: 1px solid #E5D3B4; border-radius: 10px; padding: 6px; }
            QListWidget::item { border: 1px solid transparent; border-radius: 8px; padding: 4px; }
            QListWidget::item:selected { background: #FFF0CE; color: #594532; border: 1px solid #E6B563; }
            QPushButton { background: #FFF0CE; color: #594532; border: 1px solid #E6B563; border-radius: 6px; padding: 6px 18px; }
            QPushButton:hover { background: #FFE2A7; }
            QPushButton:disabled { color: #A59A86; border-color: #E5D3B4; }
        """)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("选择陪伴你的这狗服装"))
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setIconSize(QSize(112, 112))
        self.list.setGridSize(QSize(175, 155))
        self.list.setWordWrap(True)
        layout.addWidget(self.list)
        self.description = QLabel()
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("应用")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.list.currentItemChanged.connect(self.update_selection)
        for theme in catalog.themes.values():
            item = QListWidgetItem(theme.name)
            item.setData(Qt.ItemDataRole.UserRole, theme.id)
            item.setToolTip(theme.description)
            try:
                clips = catalog.load(theme.id)
                preview = clips["idle"][0][0]
                icon = QIcon(preview)
                icon.addPixmap(preview, QIcon.Mode.Selected)
                item.setIcon(icon)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                item.setText(f"{theme.name}（资源不可用）")
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.list.addItem(item)
            if theme.id == current_id and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None:
            self.list.setCurrentRow(0)

    def update_selection(self, item, previous):
        self.description.setText(item.toolTip() if item else "")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            bool(item and item.flags() & Qt.ItemFlag.ItemIsEnabled))

    def selected_theme(self):
        return self.list.currentItem().data(Qt.ItemDataRole.UserRole)
