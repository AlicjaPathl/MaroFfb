"""Gear shift mechanical impulse kick."""

from .base import BaseEffect


class GearShiftEffect(BaseEffect):
    """Generates transmission engagement kick when shifting gears under speed."""

    def __init__(self, gain: float = 1.0, duration: float = 0.14):
        super().__init__(gain=gain)
        self.duration = duration
        self.timer: float = 0.0
        self.sign: float = 1.0
        self.prev_gear: int = 0

    def reset(self):
        self.timer = 0.0
        self.sign = 1.0
        self.prev_gear = 0

    def update_gear(self, gear: int, speed: float):
        if gear != self.prev_gear and gear > 0 and self.prev_gear > 0 and speed > 1.5:
            self.timer = self.duration
            self.sign = 1.0 if gear > self.prev_gear else -1.0
        self.prev_gear = gear

    def calculate(self, dt: float) -> float:
        if self.timer <= 0.0:
            return 0.0

        self.timer = max(0.0, self.timer - dt)
        envelope = self.timer / self.duration
        return self.sign * 2200.0 * envelope * self.gain
