"""Lexer and recursive-descent parser for the QL Shader / C-Lua-Python hybrid scripting language."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict, Any
from .shader_ast import (
    Program, Declaration, FunctionDef, EventHandlerDef, Statement, Assignment,
    VarDeclaration, IfStatement, ReturnStatement, Expression,
    NumberLiteral, Identifier, BinaryOp, UnaryOp, FunctionCall,
    IndexAccess, MemoryAccess
)


class TokenType:
    KEYWORD = "KEYWORD"
    IDENTIFIER = "IDENTIFIER"
    NUMBER = "NUMBER"
    OPERATOR = "OPERATOR"
    DELIMITER = "DELIMITER"
    ADDRESS = "ADDRESS"
    EOF = "EOF"


@dataclass
class Token:
    type: str
    value: str
    line: int
    col: int


KEYWORDS = {
    "in", "out", "uniform", "var", "float", "int", "bool", "vec2", "vec4", "float2", "float4",
    "void", "if", "else", "return", "true", "false", "on",
}


class QLShaderLexer:
    """Tokenizes QL Shader / script source text."""

    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.length = len(source)

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        while self.pos < self.length:
            ch = self.source[self.pos]

            # Whitespace
            if ch in " \t\r":
                self.pos += 1
                self.col += 1
                continue

            if ch == "\n":
                self.pos += 1
                self.line += 1
                self.col = 1
                continue

            # Comments
            if ch == "#" or (ch == "/" and self.pos + 1 < self.length and self.source[self.pos + 1] == "/"):
                # Line comment
                while self.pos < self.length and self.source[self.pos] != "\n":
                    self.pos += 1
                continue

            if ch == "/" and self.pos + 1 < self.length and self.source[self.pos + 1] == "*":
                # Block comment
                self.pos += 2
                while self.pos + 1 < self.length and not (self.source[self.pos] == "*" and self.source[self.pos + 1] == "/"):
                    if self.source[self.pos] == "\n":
                        self.line += 1
                        self.col = 1
                    self.pos += 1
                self.pos += 2
                continue

            # Memory address syntax: @0x10 or @16
            if ch == "@":
                start_col = self.col
                self.pos += 1
                self.col += 1
                # Read hex or dec number
                num_match = re.match(r"(?:0x[0-9a-fA-F]+|[0-9]+)", self.source[self.pos:])
                if num_match:
                    addr_str = num_match.group(0)
                    self.pos += len(addr_str)
                    self.col += len(addr_str)
                    tokens.append(Token(TokenType.ADDRESS, addr_str, self.line, start_col))
                    continue
                else:
                    tokens.append(Token(TokenType.OPERATOR, "@", self.line, start_col))
                    continue

            # Numbers (hex or float/int)
            if ch.isdigit() or (ch == "." and self.pos + 1 < self.length and self.source[self.pos + 1].isdigit()):
                start_col = self.col
                num_match = re.match(r"(?:0x[0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?)", self.source[self.pos:])
                if num_match:
                    val = num_match.group(0)
                    self.pos += len(val)
                    self.col += len(val)
                    tokens.append(Token(TokenType.NUMBER, val, self.line, start_col))
                    continue

            # Identifiers and keywords
            if ch.isalpha() or ch == "_":
                start_col = self.col
                id_match = re.match(r"[a-zA-Z_][a-zA-Z0-9_]*", self.source[self.pos:])
                if id_match:
                    val = id_match.group(0)
                    self.pos += len(val)
                    self.col += len(val)
                    ttype = TokenType.KEYWORD if val in KEYWORDS else TokenType.IDENTIFIER
                    tokens.append(Token(ttype, val, self.line, start_col))
                    continue

            # Multi-character operators
            multi_ops = ["==", "!=", "<=", ">=", "&&", "||", "+=", "-=", "*=", "/="]
            matched_op = None
            for mop in multi_ops:
                if self.source.startswith(mop, self.pos):
                    matched_op = mop
                    break

            if matched_op:
                tokens.append(Token(TokenType.OPERATOR, matched_op, self.line, self.col))
                self.pos += len(matched_op)
                self.col += len(matched_op)
                continue

            # Single-character operators and delimiters
            if ch in "+-*/%<>=!":
                tokens.append(Token(TokenType.OPERATOR, ch, self.line, self.col))
                self.pos += 1
                self.col += 1
                continue

            if ch in "();{},[]:":
                tokens.append(Token(TokenType.DELIMITER, ch, self.line, self.col))
                self.pos += 1
                self.col += 1
                continue

            # Unknown character
            self.pos += 1
            self.col += 1

        tokens.append(Token(TokenType.EOF, "", self.line, self.col))
        return tokens


class QLShaderParser:
    """Parses token stream into a QL Shader Program AST."""

    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def match(self, val: str) -> bool:
        if self.peek().value == val:
            self.advance()
            return True
        return False

    def expect(self, val: str) -> Token:
        tok = self.peek()
        if tok.value != val:
            raise SyntaxError(f"Expected '{val}', got '{tok.value}' at line {tok.line}:{tok.col}")
        return self.advance()

    def parse(self) -> Program:
        prog = Program()
        while self.peek().type != TokenType.EOF:
            # Skip optional semicolons
            if self.match(";"):
                continue

            tok = self.peek()
            if tok.value == "on":
                prog.event_handlers.append(self.parse_event_handler())
            elif tok.value in ("in", "out", "uniform", "var"):
                prog.declarations.append(self.parse_declaration())
            elif tok.value in ("void", "float", "int", "vec2", "vec4", "float2", "float4"):
                # Could be a function or a global var
                if self.pos + 2 < len(self.tokens) and self.tokens[self.pos + 2].value == "(":
                    prog.functions.append(self.parse_function())
                else:
                    prog.declarations.append(self.parse_declaration(qualifier="uniform"))
            elif tok.type == TokenType.IDENTIFIER and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].value == "(":
                prog.functions.append(self.parse_function(ret_type="void"))
            else:
                self.advance()
        return prog

    def parse_declaration(self, qualifier: Optional[str] = None) -> Declaration:
        if qualifier is None:
            qualifier = self.advance().value  # in, out, uniform, var

        var_type = "float"
        if self.peek().value in ("float", "int", "vec2", "vec4", "float2", "float4"):
            var_type = self.advance().value

        name = self.expect_identifier()
        address = None

        # Optional address binding: : @0x10 or @0x10
        if self.match(":"):
            if self.peek().type == TokenType.ADDRESS:
                addr_token = self.advance()
                address = int(addr_token.value, 16 if "x" in addr_token.value.lower() else 10)
        elif self.peek().type == TokenType.ADDRESS:
            addr_token = self.advance()
            address = int(addr_token.value, 16 if "x" in addr_token.value.lower() else 10)

        default_val = None
        if self.match("="):
            default_val = self.parse_expression()

        self.match(";")
        return Declaration(qualifier, var_type, name, address, default_val)

    def parse_function(self, ret_type: Optional[str] = None) -> FunctionDef:
        if ret_type is None:
            ret_type = self.advance().value
        name = self.expect_identifier()
        self.expect("(")
        params: List[Tuple[str, str]] = []
        while not self.match(")"):
            p_type = self.advance().value
            p_name = self.expect_identifier()
            params.append((p_type, p_name))
            self.match(",")

        self.expect("{")
        body: List[Statement] = []
        while not self.match("}"):
            if self.match(";"):
                continue
            body.append(self.parse_statement())
        return FunctionDef(ret_type, name, params, body)

    def parse_event_handler(self) -> EventHandlerDef:
        self.expect("on")
        event_name = self.expect_identifier()
        self.expect("(")
        params: List[Tuple[str, str]] = []
        while not self.match(")"):
            p_type = self.advance().value
            p_name = self.expect_identifier()
            params.append((p_type, p_name))
            self.match(",")

        self.expect("{")
        body: List[Statement] = []
        while not self.match("}"):
            if self.match(";"):
                continue
            body.append(self.parse_statement())
        return EventHandlerDef(event_name, params, body)

    def parse_statement(self) -> Statement:
        tok = self.peek()
        if tok.value == "if":
            self.advance()
            self.expect("(")
            cond = self.parse_expression()
            self.expect(")")
            then_b = self.parse_block_or_statement()
            else_b = []
            if self.match("else"):
                else_b = self.parse_block_or_statement()
            return IfStatement(cond, then_b, else_b)

        if tok.value == "return":
            self.advance()
            val = None
            if not self.match(";"):
                val = self.parse_expression()
                self.match(";")
            return ReturnStatement(val)

        if tok.value in ("float", "int", "var", "vec2", "vec4", "float2", "float4"):
            v_type = self.advance().value
            v_name = self.expect_identifier()
            init_expr = None
            if self.match("="):
                init_expr = self.parse_expression()
            self.match(";")
            return VarDeclaration(v_type, v_name, init_expr)

        # Assignment
        expr = self.parse_expression()
        if self.match("="):
            rhs = self.parse_expression()
            self.match(";")
            return Assignment(expr, rhs)

        self.match(";")
        return expr  # Expression statement

    def parse_block_or_statement(self) -> List[Statement]:
        if self.match("{"):
            stmts = []
            while not self.match("}"):
                if self.match(";"):
                    continue
                stmts.append(self.parse_statement())
            return stmts
        else:
            return [self.parse_statement()]

    def parse_expression(self) -> Expression:
        return self.parse_binary_or()

    def parse_binary_or(self) -> Expression:
        left = self.parse_binary_and()
        while self.match("||"):
            right = self.parse_binary_and()
            left = BinaryOp(left, "||", right)
        return left

    def parse_binary_and(self) -> Expression:
        left = self.parse_equality()
        while self.match("&&"):
            right = self.parse_equality()
            left = BinaryOp(left, "&&", right)
        return left

    def parse_equality(self) -> Expression:
        left = self.parse_relational()
        while self.peek().value in ("==", "!="):
            op = self.advance().value
            right = self.parse_relational()
            left = BinaryOp(left, op, right)
        return left

    def parse_relational(self) -> Expression:
        left = self.parse_additive()
        while self.peek().value in ("<", ">", "<=", ">="):
            op = self.advance().value
            right = self.parse_additive()
            left = BinaryOp(left, op, right)
        return left

    def parse_additive(self) -> Expression:
        left = self.parse_multiplicative()
        while self.peek().value in ("+", "-"):
            op = self.advance().value
            right = self.parse_multiplicative()
            left = BinaryOp(left, op, right)
        return left

    def parse_multiplicative(self) -> Expression:
        left = self.parse_unary()
        while self.peek().value in ("*", "/", "%"):
            op = self.advance().value
            right = self.parse_unary()
            left = BinaryOp(left, op, right)
        return left

    def parse_unary(self) -> Expression:
        if self.peek().value in ("-", "!", "+"):
            op = self.advance().value
            return UnaryOp(op, self.parse_unary())
        return self.parse_primary()

    def parse_primary(self) -> Expression:
        tok = self.advance()
        expr: Expression

        if tok.type == TokenType.NUMBER:
            val = float(int(tok.value, 16) if "0x" in tok.value.lower() else float(tok.value))
            expr = NumberLiteral(val)
        elif tok.value in ("true", "false"):
            expr = NumberLiteral(1.0 if tok.value == "true" else 0.0)
        elif tok.type == TokenType.ADDRESS:
            addr = int(tok.value, 16 if "x" in tok.value.lower() else 10)
            expr = MemoryAccess(NumberLiteral(float(addr)))
        elif tok.type == TokenType.IDENTIFIER:
            # Check function call: name(...)
            if self.match("("):
                args = []
                while not self.match(")"):
                    args.append(self.parse_expression())
                    self.match(",")
                expr = FunctionCall(tok.value, args)
            else:
                expr = Identifier(tok.value)
        elif tok.value == "(":
            inner = self.parse_expression()
            self.expect(")")
            expr = inner
        else:
            raise SyntaxError(f"Unexpected token '{tok.value}' at line {tok.line}:{tok.col}")

        # Postfix array indexing: expr[idx] or swizzle expr.x, expr.y
        while self.peek().value in ("[", "."):
            if self.match("["):
                idx = self.parse_expression()
                self.expect("]")
                expr = IndexAccess(expr, idx)
            elif self.match("."):
                swizzle = self.expect_identifier()
                # Translate swizzle (.x -> 0, .y -> 1, .z -> 2, .w -> 3)
                mapping = {"x": 0, "y": 1, "z": 2, "w": 3, "r": 0, "g": 1, "b": 2, "a": 3}
                idx_num = mapping.get(swizzle.lower(), 0)
                expr = IndexAccess(expr, NumberLiteral(float(idx_num)))

        return expr

    def expect_identifier(self) -> str:
        tok = self.peek()
        if tok.type != TokenType.IDENTIFIER:
            raise SyntaxError(f"Expected identifier, got '{tok.value}' at line {tok.line}:{tok.col}")
        return self.advance().value
