"""QLBenchmark — Performance, latency and low-torque fidelity benchmark suite for MaroFFB.

Measures:
- Force computation throughput (Hz)
- Physics loop latency (microseconds) and jitter
- Low-torque boost fidelity on 1.6-1.8 Nm targets
- Highway stability (< 800 force on straight) vs cornering force (> 1500 force in turns)
"""

from __future__ import annotations

import time
import math
import statistics
from typing import Dict, Any, List


class QLBenchmark:
    """Benchmarking suite for FFB engine and QL profiles."""

    def __init__(self, engine=None):
        if engine is None:
            from ffbEngine.core import FFBPhysicsEngine
            self.engine = FFBPhysicsEngine()
        else:
            self.engine = engine

    def run_throughput_test(self, iterations: int = 10000) -> Dict[str, Any]:
        """Runs iterations of full FFB compute and measures throughput and execution time."""
        telemetry_samples = [
            {"speed": 12.0, "rpm": 1400.0, "slip": 0.05, "steer": 0.15, "dt": 0.001},
            {"speed": 28.0, "rpm": 1900.0, "slip": 0.18, "steer": -0.35, "dt": 0.001},
            {"speed": 45.0, "rpm": 2200.0, "slip": 0.01, "steer": 0.0, "dt": 0.001},
            {"speed": 5.0, "rpm": 900.0, "slip": 0.35, "steer": 0.80, "dt": 0.001},
        ]

        times_us = []
        forces = []

        start_total = time.perf_counter()
        for i in range(iterations):
            telem = telemetry_samples[i % len(telemetry_samples)]
            t0 = time.perf_counter_ns()
            f = self.engine.compute(telem, dt=telem["dt"])
            t1 = time.perf_counter_ns()
            times_us.append((t1 - t0) / 1000.0)
            forces.append(f)
        total_time_s = time.perf_counter() - start_total

        avg_latency_us = statistics.mean(times_us)
        median_latency_us = statistics.median(times_us)
        stdev_latency_us = statistics.stdev(times_us) if len(times_us) > 1 else 0.0
        p99_latency_us = sorted(times_us)[int(len(times_us) * 0.99)]
        hz = iterations / total_time_s if total_time_s > 0 else 0.0

        return {
            "iterations": iterations,
            "total_time_seconds": round(total_time_s, 4),
            "throughput_hz": round(hz, 1),
            "avg_latency_us": round(avg_latency_us, 2),
            "median_latency_us": round(median_latency_us, 2),
            "p99_latency_us": round(p99_latency_us, 2),
            "jitter_stdev_us": round(stdev_latency_us, 2),
            "realtime_headroom_factor": round(1000.0 / avg_latency_us, 1) if avg_latency_us > 0 else 0.0,
        }

    def run_low_torque_fidelity_test(self) -> Dict[str, Any]:
        """Tests 1.6-1.8 Nm low-torque booster fidelity."""
        # 1. Straight line highway test
        telem_straight = {"speed": 45.0, "rpm": 1800.0, "slip": 0.0, "steer": 0.0}
        f_straight = self.engine.compute(telem_straight, dt=0.02)

        # 2. Gentle curve (small detail test)
        telem_gentle = {"speed": 35.0, "rpm": 1900.0, "slip": 0.04, "steer": 0.08}
        f_gentle = self.engine.compute(telem_gentle, dt=0.02)

        # 3. Hard turn under slip (high load test)
        telem_hard = {"speed": 22.0, "rpm": 2200.0, "slip": 0.28, "steer": 0.65}
        f_hard = self.engine.compute(telem_hard, dt=0.02)

        # 4. Low-torque booster disabled comparison
        orig_boost = self.engine.config.low_torque_boost_enabled
        self.engine.config.low_torque_boost_enabled = False
        f_gentle_raw = self.engine.compute(telem_gentle, dt=0.02)
        f_hard_raw = self.engine.compute(telem_hard, dt=0.02)
        self.engine.config.low_torque_boost_enabled = orig_boost

        boost_ratio_gentle = (abs(f_gentle) / abs(f_gentle_raw)) if abs(f_gentle_raw) > 1 else 1.0

        return {
            "highway_straight_force": round(f_straight, 1),
            "highway_stable": abs(f_straight) < 800.0,
            "gentle_curve_boosted_force": round(f_gentle, 1),
            "gentle_curve_raw_force": round(f_gentle_raw, 1),
            "low_torque_lift_ratio": round(boost_ratio_gentle, 2),
            "hard_turn_peak_force": round(f_hard, 1),
            "hard_turn_clipped": abs(f_hard) >= 32767.0,
            "overall_fidelity_score": "EXCELLENT" if abs(f_straight) < 800 and boost_ratio_gentle >= 1.25 else "GOOD",
        }


def main():
    bench = QLBenchmark()
    print("=== MaroFFB QL & Physics Benchmark ===")
    tp = bench.run_throughput_test(iterations=10000)
    print(f"Throughput: {tp['throughput_hz']:,.0f} Hz (Avg: {tp['avg_latency_us']} us, P99: {tp['p99_latency_us']} us)")
    print(f"Realtime 1kHz Headroom: {tp['realtime_headroom_factor']}x")

    lt = bench.run_low_torque_fidelity_test()
    print("\n=== 1.6 - 1.8 Nm Wheel Fidelity Test ===")
    print(f"Highway Straight Force: {lt['highway_straight_force']} (Stable: {lt['highway_stable']})")
    print(f"Gentle Curve Lift: {lt['gentle_curve_boosted_force']} vs Raw: {lt['gentle_curve_raw_force']} (Lift: {lt['low_torque_lift_ratio']}x)")
    print(f"Hard Turn Peak Force: {lt['hard_turn_peak_force']} (Fidelity Score: {lt['overall_fidelity_score']})")


if __name__ == "__main__":
    main()
