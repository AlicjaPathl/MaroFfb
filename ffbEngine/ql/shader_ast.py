"""AST nodes for the QL C-like / Shader / Lua-Python hybrid physics scripting language."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Union, Tuple


@dataclass
class ASTNode:
    pass


@dataclass
class Program(ASTNode):
    declarations: List[Declaration] = field(default_factory=list)
    functions: List[FunctionDef] = field(default_factory=list)
    event_handlers: List[EventHandlerDef] = field(default_factory=list)


@dataclass
class Declaration(ASTNode):
    qualifier: str  # "in", "out", "uniform", "var"
    var_type: str   # "float", "int", "bool", "void", "vec2", "vec4", "float4"
    name: str
    address: Optional[int] = None  # e.g. 0x10 from : @0x10
    default_value: Optional[Expression] = None


@dataclass
class FunctionDef(ASTNode):
    return_type: str
    name: str
    params: List[Tuple[str, str]] = field(default_factory=list)  # [(type, name)]
    body: List[Statement] = field(default_factory=list)


@dataclass
class EventHandlerDef(ASTNode):
    """Event-driven execution block: on <event_name>(<params>) { <body> }."""
    event_name: str
    params: List[Tuple[str, str]] = field(default_factory=list)  # [(type, name)]
    body: List[Statement] = field(default_factory=list)


@dataclass
class Statement(ASTNode):
    pass


@dataclass
class Assignment(Statement):
    target: Expression  # Identifier or IndexAccess or MemoryAccess
    value: Expression


@dataclass
class VarDeclaration(Statement):
    var_type: str
    name: str
    initializer: Optional[Expression] = None


@dataclass
class IfStatement(Statement):
    condition: Expression
    then_branch: List[Statement] = field(default_factory=list)
    else_branch: List[Statement] = field(default_factory=list)


@dataclass
class ReturnStatement(Statement):
    value: Optional[Expression] = None


@dataclass
class Expression(ASTNode):
    pass


@dataclass
class NumberLiteral(Expression):
    value: float


@dataclass
class Identifier(Expression):
    name: str


@dataclass
class BinaryOp(Expression):
    left: Expression
    operator: str  # "+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=", "&&", "||"
    right: Expression


@dataclass
class UnaryOp(Expression):
    operator: str  # "-", "!", "+"
    operand: Expression


@dataclass
class FunctionCall(Expression):
    func_name: str
    arguments: List[Expression] = field(default_factory=list)


@dataclass
class IndexAccess(Expression):
    target: Expression
    index: Expression


@dataclass
class MemoryAccess(Expression):
    """Direct pointer / register addressing: @(address) or @addr(0x10)."""
    address_expr: Expression
