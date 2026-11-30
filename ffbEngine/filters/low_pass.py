"""Low-pass filter for smoothing high frequency spikes and noise."""


class LowPassFilter:
    """Exponential Moving Average (EMA) low-pass filter."""

    def __init__(self, time_constant: float = 0.035, initial_value: float = 0.0):
        self.time_constant = max(0.001, time_constant)
        self.value = float(initial_value)

    def reset(self, value: float = 0.0):
        self.value = float(value)

    def apply(self, target: float, dt: float) -> float:
        """Apply filter step: alpha = dt / (time_constant)."""
        dt = max(0.0, float(dt))
        alpha = min(1.0, dt / self.time_constant) if self.time_constant > 0 else 1.0
        self.value += alpha * (target - self.value)
        return self.value
