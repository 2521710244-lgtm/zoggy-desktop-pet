"""桌宠拖拽反馈、惯性滑动与弹性回弹。"""

from collections import deque
import math
import time

from PySide6.QtCore import QObject, QPoint, QPointF, QTimer, Signal


class DragMotion(QObject):
    finished = Signal()

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.samples = deque()
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.phase = None
        self.angle = 0.0
        self.angular_velocity = 0.0
        self.pressure = (0.0, 0.0)
        self.anchor = (0, 0)

    @property
    def active(self):
        return self.phase is not None

    def begin(self, cursor):
        self.cancel()
        self.samples.append((time.monotonic(), QPointF(cursor)))
        self.area = self.pet.screen_for_position(self.pet.pos(), self.pet.size()).availableGeometry()

    def bounds(self):
        left, top = self.area.left(), self.area.top()
        return (left, top, max(left, self.area.right() - self.pet.width() + 1),
                max(top, self.area.bottom() - self.pet.height() + 1))

    def track(self, cursor, target):
        now = time.monotonic()
        self.samples.append((now, QPointF(cursor)))
        while len(self.samples) > 2 and now - self.samples[1][0] > 0.14:
            self.samples.popleft()
        left, top, right, bottom = self.bounds()
        position = QPoint(max(left, min(target.x(), right)),
                          max(top, min(target.y(), bottom)))
        excess = target - position
        # 真实窗口停在墙边；鼠标继续施力只改变角色的形变。
        self.pressure = (min(0.35, abs(excess.x()) / self.pet.width() * 0.65),
                         min(0.35, abs(excess.y()) / self.pet.height() * 0.65))
        self.anchor = ((excess.x() > 0) - (excess.x() < 0),
                       (excess.y() > 0) - (excess.y() < 0))
        self.pet.move(position)
        if self.phase != "held":
            self.phase = "held"
            self.last_tick = now
            self.timer.start()

    def velocity(self, now):
        if len(self.samples) < 2 or now - self.samples[-1][0] > 0.12:
            return QPointF()
        start_time, start = self.samples[0]
        end_time, end = self.samples[-1]
        elapsed = end_time - start_time
        if elapsed <= 0.001:
            return QPointF()
        velocity = (end - start) / elapsed
        speed = math.hypot(velocity.x(), velocity.y())
        return velocity * min(1.0, 1500 / speed) if speed else velocity

    def release(self):
        now = time.monotonic()
        self.position = QPointF(self.pet.pos())
        if self.anchor != (0, 0):
            # 松手时仍顶住边框：不产生位移，仅在原位置释放形变。
            self.phase = "edge_settle"
            self.settle_angle = self.angle
        else:
            self.phase = "glide"
            self.velocity_at_release = self.velocity(now) * 0.48
        self.phase_started = self.last_tick = now
        self.timer.start()

    def update_angle(self, target, elapsed):
        if self.pet.player.pivot_enabled:
            # 阻尼摆：鼠标转向时身体滞后，停下后自然回摆。
            self.angular_velocity += (145 * (target - self.angle) - 12 * self.angular_velocity) * elapsed
            self.angle = max(-13, min(13, self.angle + self.angular_velocity * elapsed))
            return
        self.angle += (target - self.angle) * (1 - math.exp(-13 * elapsed))

    def tick(self):
        now = time.monotonic()
        elapsed = min(now - self.last_tick, 0.05)
        self.last_tick = now
        if self.phase == "held":
            velocity = self.velocity(now)
            target = 0 if self.anchor != (0, 0) else max(-13, min(13, velocity.x() / 65))
            self.update_angle(target, elapsed)
            self.pet.player.set_pose(self.angle, 1 - self.pressure[0],
                                     1 - self.pressure[1], *self.anchor)
        elif self.phase == "glide":
            velocity = self.velocity_at_release
            decay = math.exp(-6.4 * elapsed)
            self.position += velocity * ((1 - decay) / 6.4)
            velocity *= decay

            min_x, min_y, max_x, max_y = self.bounds()
            if self.position.x() < min_x or self.position.x() > max_x:
                self.position.setX(max(min_x, min(max_x, self.position.x())))
                velocity.setX(-velocity.x() * 0.36)
            if self.position.y() < min_y or self.position.y() > max_y:
                self.position.setY(max(min_y, min(max_y, self.position.y())))
                velocity.setY(-velocity.y() * 0.36)
            self.velocity_at_release = velocity
            self.pet.move(self.position.toPoint())
            target = max(-13, min(13, velocity.x() / 50))
            self.update_angle(target, elapsed)
            self.pet.player.set_pose(self.angle)
            if math.hypot(velocity.x(), velocity.y()) < 18 or now - self.phase_started >= 0.7:
                self.phase = "settle"
                self.phase_started = now
                self.settle_angle = self.angle
        elif self.phase == "edge_settle":
            progress = min(1.0, (now - self.phase_started) / 0.42)
            response = math.cos(progress * 2 * math.pi) * (1 - progress) ** 2
            self.pet.player.set_pose(
                self.settle_angle * (1 - progress),
                1 - self.pressure[0] * response,
                1 - self.pressure[1] * response,
                *self.anchor
            )
            if progress >= 1:
                self.cancel()
                self.finished.emit()
        elif self.phase == "settle":
            progress = min(1.0, (now - self.phase_started) / 0.34)
            # 阻尼正弦曲线在松手落稳时产生一次挤压和回弹，然后恢复原形。
            bounce = math.sin(progress * 2 * math.pi) * (1 - progress)
            self.angle = self.settle_angle * (1 - progress)
            self.pet.player.set_pose(self.angle, 1 + 0.12 * bounce, 1 - 0.16 * bounce)
            if progress >= 1:
                self.cancel()
                self.finished.emit()

    def cancel(self):
        self.timer.stop()
        self.phase = None
        self.samples.clear()
        self.angle = 0.0
        self.angular_velocity = 0.0
        self.pet.player.pivot_enabled = False
        self.pressure = (0.0, 0.0)
        self.anchor = (0, 0)
        self.pet.player.set_pose(0)
