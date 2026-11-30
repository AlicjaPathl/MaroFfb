"""QLShaderVM — High-performance Virtual Machine and execution environment for QL Shader Scripts.

Multi-channel output architecture:
  - out_force          : @0x80 primary steering torque channel (-32767..32767)
  - out_centering      : self-alignment torque override channel
  - out_engine_vibe    : engine vibration channel (mixed in additively)
  - out_terrain_rumble : surface texture channel (mixed in additively)
  - out_damper         : damping channel
  - out_event          : transient event-impulse channel (bumps, shifts, kerbs)

All out_* variables are written to output_channels dict after each execute_update() call.
FFBPhysicsEngine reads output_channels and merges them into the final force signal.
"""

from __future__ import annotations

import math
from typing import Dict, Any, List, Optional, Tuple, Callable
from .shader_ast import (
    Program, Declaration, FunctionDef, Statement, Assignment,
    VarDeclaration, IfStatement, ReturnStatement, Expression,
    NumberLiteral, Identifier, BinaryOp, UnaryOp, FunctionCall,
    IndexAccess, MemoryAccess
)
from .shader_parser import QLShaderLexer, QLShaderParser

# Default output channels defined by the QL spec.
# A script may declare any out float <name>; to create additional channels.
_DEFAULT_OUTPUT_CHANNELS = {
    "out_force": 0.0,
    "out_centering": 0.0,
    "out_engine_vibe": 0.0,
    "out_terrain_rumble": 0.0,
    "out_damper": 0.0,
    "out_event": 0.0,
}


class QLShaderVM:
    """Virtual Machine that executes compiled QL physics shader scripts."""

    # Standard Register Memory Map (Telemetry Inputs)
    REG_SPEED_KMH    = 0x10
    REG_STEER_NORM   = 0x14
    REG_ENGINE_RPM   = 0x18
    REG_GEAR         = 0x1C
    REG_WHEEL_SLIP_FL = 0x20
    REG_WHEEL_SLIP_FR = 0x24
    REG_WHEEL_SLIP_RL = 0x28
    REG_WHEEL_SLIP_RR = 0x2C
    REG_ACCEL_LAT    = 0x30
    REG_ACCEL_LON    = 0x34
    REG_DELTA_TIME   = 0x38
    REG_SIM_TIME     = 0x3C
    REG_OUT_FORCE    = 0x80  # primary output register mirrors out_force channel

    def __init__(self, program: Optional[Program] = None):
        self.program = program
        self.memory: Dict[int, float] = {}
        self.uniforms: Dict[str, Any] = {}
        self.in_bindings: Dict[str, int] = {}
        self.out_channels: set = set(_DEFAULT_OUTPUT_CHANNELS.keys())  # declared out variables
        self.output_channels: Dict[str, float] = dict(_DEFAULT_OUTPUT_CHANNELS)  # live values
        self.functions: Dict[str, FunctionDef] = {}
        self.event_handlers: Dict[str, Any] = {}

        # Built-in shader intrinsics
        self.intrinsics: Dict[str, Callable[..., Any]] = {
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "atan": math.atan,
            "atan2": math.atan2,
            "exp": math.exp,
            "log": lambda x: math.log(max(1e-9, x)),
            "pow": lambda x, y: math.pow(x, y),
            "sqrt": lambda x: math.sqrt(max(0.0, x)),
            "abs": abs,
            "sign": lambda x: 1.0 if x > 0 else (-1.0 if x < 0 else 0.0),
            "min": min,
            "max": max,
            "clamp": lambda v, lo, hi: max(lo, min(hi, v)),
            "lerp": lambda a, b, t: a + t * (b - a),
            "tanh": math.tanh,
            "smoothstep": self._smoothstep,
            "float": float,
            "int": int,
            "bool": lambda x: 1.0 if x else 0.0,
            "get_dt": lambda: self.memory.get(self.REG_DELTA_TIME, 0.02),
            "get_time": lambda: self.memory.get(self.REG_SIM_TIME, 0.0),
        }

        if program:
            self._init_program(program)

    @staticmethod
    def _smoothstep(edge0: float, edge1: float, x: float) -> float:
        t = max(0.0, min(1.0, (x - edge0) / max(1e-9, (edge1 - edge0))))
        return t * t * (3.0 - 2.0 * t)

    def _init_program(self, program: Program):
        for decl in program.declarations:
            if decl.qualifier == "in":
                if decl.address is not None:
                    self.in_bindings[decl.name] = decl.address

            elif decl.qualifier == "out":
                # Register this name as a named output channel
                self.out_channels.add(decl.name)
                if decl.name not in self.output_channels:
                    self.output_channels[decl.name] = 0.0

            if decl.default_value is not None:
                val = self._eval_expr(decl.default_value, {})
                self.uniforms[decl.name] = val
            elif decl.qualifier == "uniform":
                self.uniforms[decl.name] = 0.0

        for f in program.functions:
            self.functions[f.name] = f

        for eh in program.event_handlers:
            self.event_handlers[eh.event_name] = eh

    @classmethod
    def from_source(cls, source_code: str) -> "QLShaderVM":
        """Compiles shader source code into a QLShaderVM instance."""
        lexer = QLShaderLexer(source_code)
        tokens = lexer.tokenize()
        parser = QLShaderParser(tokens)
        program = parser.parse()
        return cls(program)

    # ------------------------------------------------------------------ memory
    def write_memory(self, address: int, value: float):
        self.memory[address] = float(value)

    def read_memory(self, address: int) -> float:
        return self.memory.get(address, 0.0)

    def set_uniform(self, name: str, value: Any):
        self.uniforms[name] = value

    # ---------------------------------------------------------------- telemetry
    def load_telemetry(self, telemetry: Dict[str, Any], dt: float = 0.02, sim_time: float = 0.0):
        """Loads a normalized telemetry frame into memory registers."""
        self.write_memory(self.REG_SPEED_KMH,  float(telemetry.get("speed", 0.0)))
        self.write_memory(self.REG_STEER_NORM,  float(telemetry.get("steer", 0.0)))
        self.write_memory(self.REG_ENGINE_RPM,  float(telemetry.get("rpm", 800.0)))
        self.write_memory(self.REG_GEAR,        float(telemetry.get("gear", 1)))

        slips = telemetry.get("slips", [
            telemetry.get("slip_fl", telemetry.get("slip", 0.0)),
            telemetry.get("slip_fr", telemetry.get("slip", 0.0)),
            telemetry.get("slip_rl", 0.0),
            telemetry.get("slip_rr", 0.0),
        ])
        self.write_memory(self.REG_WHEEL_SLIP_FL, float(slips[0] if len(slips) > 0 else 0.0))
        self.write_memory(self.REG_WHEEL_SLIP_FR, float(slips[1] if len(slips) > 1 else 0.0))
        self.write_memory(self.REG_WHEEL_SLIP_RL, float(slips[2] if len(slips) > 2 else 0.0))
        self.write_memory(self.REG_WHEEL_SLIP_RR, float(slips[3] if len(slips) > 3 else 0.0))

        self.write_memory(self.REG_ACCEL_LAT, float(telemetry.get("accel_lat", 0.0)))
        self.write_memory(self.REG_ACCEL_LON, float(telemetry.get("accel", 0.0)))
        self.write_memory(self.REG_DELTA_TIME, float(dt))
        self.write_memory(self.REG_SIM_TIME, float(sim_time))

    # ---------------------------------------------------------------- execution
    def _make_base_scope(self, dt: float = 0.02) -> Dict[str, Any]:
        """Creates a fresh execution scope pre-populated with registers and output channels."""
        scope: Dict[str, Any] = {}
        # Input aliases
        scope["dt"]          = dt
        scope["speed_kmh"]   = self.read_memory(self.REG_SPEED_KMH)
        scope["steer_angle"] = self.read_memory(self.REG_STEER_NORM)
        scope["engine_rpm"]  = self.read_memory(self.REG_ENGINE_RPM)
        scope["gear"]        = self.read_memory(self.REG_GEAR)
        scope["wheel_slip"]  = [
            self.read_memory(self.REG_WHEEL_SLIP_FL),
            self.read_memory(self.REG_WHEEL_SLIP_FR),
            self.read_memory(self.REG_WHEEL_SLIP_RL),
            self.read_memory(self.REG_WHEEL_SLIP_RR),
        ]
        scope["accel_lat"] = self.read_memory(self.REG_ACCEL_LAT)
        scope["accel_lon"] = self.read_memory(self.REG_ACCEL_LON)

        # Named in_bindings
        for var_name, addr in self.in_bindings.items():
            scope[var_name] = self.read_memory(addr)

        # Uniforms
        scope.update(self.uniforms)

        # Output channels — initialized to current values so event results accumulate
        for ch in self.out_channels:
            scope[ch] = self.output_channels.get(ch, 0.0)

        return scope

    def _flush_output_channels(self, scope: Dict[str, Any]):
        """Copies all out_* variables from the finished scope back into output_channels."""
        for ch in self.out_channels:
            if ch in scope:
                self.output_channels[ch] = float(scope[ch])
        # Mirror primary channel into hardware register
        self.write_memory(self.REG_OUT_FORCE, self.output_channels.get("out_force", 0.0))

    def execute_main(self) -> float:
        """Executes void main() kernel; returns out_force."""
        if "main" not in self.functions:
            return 0.0
        scope = self._make_base_scope()
        self._execute_statements(self.functions["main"].body, scope)
        self._flush_output_channels(scope)
        return self.output_channels.get("out_force", 0.0)

    def execute_update(self, dt: float = 0.02) -> float:
        """Executes void update(float dt) or falls back to void main().
        Returns the primary out_force channel value.
        After this call output_channels contains all named channel results."""
        self.write_memory(self.REG_DELTA_TIME, dt)

        if "update" in self.functions:
            func = self.functions["update"]
            scope = self._make_base_scope(dt)
            if func.params:
                scope[func.params[0][1]] = dt
            self._execute_statements(func.body, scope)
            self._flush_output_channels(scope)
            return self.output_channels.get("out_force", 0.0)
        else:
            return self.execute_main()

    def dispatch_event(self, event_name: str, *args) -> None:
        """Executes on <event_name>(...) handler; accumulates into output_channels."""
        if event_name not in self.event_handlers:
            return
        eh = self.event_handlers[event_name]
        scope = self._make_base_scope()
        for (p_type, p_name), val in zip(eh.params, args):
            scope[p_name] = float(val) if isinstance(val, (int, float)) else val
        self._execute_statements(eh.body, scope)
        self._flush_output_channels(scope)

    # ---------------------------------------------------- statement interpreter
    def _execute_statements(self, stmts: List[Statement], scope: Dict[str, Any]) -> Optional[Any]:
        for s in stmts:
            if isinstance(s, VarDeclaration):
                val = self._eval_expr(s.initializer, scope) if s.initializer else (
                    1.0 if s.var_type == "bool" else 0.0
                )
                scope[s.name] = val
            elif isinstance(s, Assignment):
                val = self._eval_expr(s.value, scope)
                self._assign_target(s.target, val, scope)
            elif isinstance(s, IfStatement):
                cond = bool(self._eval_expr(s.condition, scope))
                branch = s.then_branch if cond else s.else_branch
                ret = self._execute_statements(branch, scope)
                if ret is not None:
                    return ret
            elif isinstance(s, ReturnStatement):
                return self._eval_expr(s.value, scope) if s.value else None
            elif isinstance(s, Expression):
                self._eval_expr(s, scope)
        return None

    def _assign_target(self, target: Expression, val: Any, scope: Dict[str, Any]):
        if isinstance(target, Identifier):
            scope[target.name] = val
            # Sync uniforms
            if target.name in self.uniforms:
                self.uniforms[target.name] = val
            # Sync named output channels
            if target.name in self.out_channels:
                self.output_channels[target.name] = float(val)
            # Mirror primary output register
            if target.name == "out_force":
                self.write_memory(self.REG_OUT_FORCE, float(val))
        elif isinstance(target, MemoryAccess):
            addr = int(self._eval_expr(target.address_expr, scope))
            self.write_memory(addr, float(val))
        elif isinstance(target, IndexAccess):
            arr = self._eval_expr(target.target, scope)
            idx = int(self._eval_expr(target.index, scope))
            if isinstance(arr, list) and 0 <= idx < len(arr):
                arr[idx] = val

    # -------------------------------------------------- expression evaluator
    def _eval_expr(self, expr: Expression, scope: Dict[str, Any]) -> Any:
        if isinstance(expr, NumberLiteral):
            return expr.value

        if isinstance(expr, Identifier):
            name = expr.name
            # bool literals
            if name == "true":  return 1.0
            if name == "false": return 0.0
            if name in scope:                  return scope[name]
            if name in self.uniforms:          return self.uniforms[name]
            if name in self.in_bindings:       return self.read_memory(self.in_bindings[name])
            if name in self.output_channels:   return self.output_channels[name]
            return 0.0

        if isinstance(expr, MemoryAccess):
            addr = int(self._eval_expr(expr.address_expr, scope))
            return self.read_memory(addr)

        if isinstance(expr, IndexAccess):
            target = self._eval_expr(expr.target, scope)
            idx = int(self._eval_expr(expr.index, scope))
            if isinstance(target, (list, tuple)) and 0 <= idx < len(target):
                return target[idx]
            return 0.0

        if isinstance(expr, UnaryOp):
            operand = self._eval_expr(expr.operand, scope)
            if expr.operator == "-":  return -float(operand)
            if expr.operator == "!":  return 0.0 if operand else 1.0
            return operand

        if isinstance(expr, BinaryOp):
            left  = self._eval_expr(expr.left,  scope)
            right = self._eval_expr(expr.right, scope)
            op    = expr.operator
            if op == "+":  return left + right
            if op == "-":  return left - right
            if op == "*":  return left * right
            if op == "/":  return left / right if abs(right) > 1e-9 else 0.0
            if op == "%":  return left % right if abs(right) > 1e-9 else 0.0
            if op == "==": return 1.0 if left == right else 0.0
            if op == "!=": return 1.0 if left != right else 0.0
            if op == "<":  return 1.0 if left <  right else 0.0
            if op == ">":  return 1.0 if left >  right else 0.0
            if op == "<=": return 1.0 if left <= right else 0.0
            if op == ">=": return 1.0 if left >= right else 0.0
            if op == "&&": return 1.0 if (left and right) else 0.0
            if op == "||": return 1.0 if (left or  right) else 0.0
            return 0.0

        if isinstance(expr, FunctionCall):
            fn   = expr.func_name
            args = [self._eval_expr(a, scope) for a in expr.arguments]
            # Built-in intrinsics
            if fn in self.intrinsics:
                return self.intrinsics[fn](*args)
            # User-defined functions (call recursively in a child scope)
            if fn in self.functions:
                func = self.functions[fn]
                child_scope = dict(scope)  # copy parent scope for closures
                for (p_type, p_name), val in zip(func.params, args):
                    child_scope[p_name] = val
                ret = self._execute_statements(func.body, child_scope)
                # Flush outputs from child back to parent
                for ch in self.out_channels:
                    if ch in child_scope:
                        scope[ch] = child_scope[ch]
                return ret if ret is not None else 0.0
            return 0.0

        return 0.0
