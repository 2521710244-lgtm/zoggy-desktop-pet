"""透明 PNG 序列播放器，按每帧的毫秒数和统一时间轴推进。"""

from bisect import bisect_right
from itertools import accumulate
import json
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap


class SpritePlayer(QObject):
    progressed = Signal(float)
    finished = Signal()

    def __init__(self, label, asset_dir, size, parent=None):
        super().__init__(parent)
        self.label = label
        self.clips = {}
        manifest = json.loads((asset_dir / "animations.json").read_text(encoding="utf-8"))
        for name, clip in manifest.items():
            frames = []
            for filename in clip["frames"]:
                frame = QPixmap(str(asset_dir / filename))
                if frame.isNull():
                    raise RuntimeError(f"无法读取动画帧：{filename}")
                frames.append(frame.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
            ends = list(accumulate(clip["durations_ms"]))
            if len(frames) != len(ends) or not ends or ends[-1] <= 0:
                raise RuntimeError(f"动画时长配置无效：{name}")
            self.clips[name] = (frames, ends)

        self.current_clip = None
        self.current_frame = -1
        self.looping = False
        self.started_at = 0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)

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
            self.label.setPixmap(self.clips[self.current_clip][0][index])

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
