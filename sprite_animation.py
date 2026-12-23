"""透明 PNG 序列播放器，按每帧的毫秒数和统一时间轴推进。"""

from bisect import bisect_right
from itertools import accumulate
import json
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap, QRegion, QTransform


class SpritePlayer(QObject):
    progressed = Signal(float)
    finished = Signal()

    def __init__(self, label, asset_dir, size, parent=None):
        super().__init__(parent)
        self.label = label
        self.source_clips = {}
        self.clips = {}
        self.size = None
        self.pose = (0.0, 1.0, 1.0)
        self.anchor = (0, 0)
        manifest = json.loads((asset_dir / "animations.json").read_text(encoding="utf-8"))
        for name, clip in manifest.items():
            frames = []
            for filename in clip["frames"]:
                frame = QPixmap(str(asset_dir / filename))
                if frame.isNull():
                    raise RuntimeError(f"无法读取动画帧：{filename}")
                frames.append(frame)
            ends = list(accumulate(clip["durations_ms"]))
            if len(frames) != len(ends) or not ends or ends[-1] <= 0:
                raise RuntimeError(f"动画时长配置无效：{name}")
            self.source_clips[name] = (frames, ends)

        self.current_clip = None
        self.current_frame = -1
        self.looping = False
        self.started_at = 0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.set_size(size, size)

    def set_size(self, width, height):
        """从原始帧重新缩放，避免多次缩放造成画质下降。"""
        if self.size == (width, height):
            return
        self.size = (width, height)
        self.clips = {
            name: ([frame.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
                    for frame in frames], ends)
            for name, (frames, ends) in self.source_clips.items()
        }
        if self.current_clip is not None and self.current_frame >= 0:
            self.render_current_frame()

    def play(self, name, looping):
        self.timer.stop()
        self.current_clip = name
        self.current_frame = -1
        self.looping = looping
        self.started_at = time.monotonic()
        self.display_frame(0)
        self.timer.start()

    def display_frame(self, index):
        if self.current_frame != index:
            self.current_frame = index
            self.render_current_frame()

    def set_pose(self, angle, scale_x=1.0, scale_y=1.0, anchor_x=0, anchor_y=0):
        """给当前帧附加拖拽倾斜、落地挤压等动态效果。"""
        pose = (round(angle, 1), round(scale_x, 3), round(scale_y, 3))
        anchor = (anchor_x, anchor_y)
        if pose != self.pose or anchor != self.anchor:
            self.pose = pose
            self.anchor = anchor
            if self.current_clip is not None and self.current_frame >= 0:
                self.render_current_frame()

    def render_current_frame(self):
        frame = self.clips[self.current_clip][0][self.current_frame]
        if self.pose != (0.0, 1.0, 1.0):
            angle, scale_x, scale_y = self.pose
            transform = QTransform().rotate(angle).scale(scale_x, scale_y)
            frame = frame.transformed(transform, Qt.TransformationMode.SmoothTransformation)
            if frame.width() > self.size[0] or frame.height() > self.size[1]:
                frame = frame.scaled(*self.size, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        if self.anchor != (0, 0):
            # 挤压时将可见轮廓贴住碰撞边，避免缩放后向窗口中心缩回。
            width, height = self.size
            bounds = QRegion(frame.mask()).boundingRect()
            x = (width - frame.width()) // 2
            y = (height - frame.height()) // 2
            if self.anchor[0]:
                x = -bounds.left() if self.anchor[0] < 0 else width - 1 - bounds.right()
            if self.anchor[1]:
                y = -bounds.top() if self.anchor[1] < 0 else height - 1 - bounds.bottom()
            canvas = QPixmap(width, height)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.drawPixmap(x, y, frame)
            painter.end()
            frame = canvas
        self.label.setPixmap(frame)

    def tick(self):
        _, ends = self.clips[self.current_clip]
        elapsed = int((time.monotonic() - self.started_at) * 1000)
        duration = ends[-1]
        if not self.looping and elapsed >= duration:
            self.display_frame(len(ends) - 1)
            self.timer.stop()
            self.progressed.emit(1.0)
            self.finished.emit()
            return
        frame_time = elapsed % duration
        self.display_frame(bisect_right(ends, frame_time))
        if not self.looping:
            self.progressed.emit(elapsed / duration)

    def stop(self):
        self.timer.stop()
