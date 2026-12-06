"""Hand-written recursive-descent parser for PrivataPH's restricted regular language.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from dataclasses import dataclass

from privataph.automata.ast_nodes import (
    AlternationNode,
    ConcatNode,
    DigitClassNode,
    LiteralNode,
    ParsedExpression,
    RegexNode,
    RepeatNode,
    SourceSpan,
    collect_char_sets,
)
from privataph.automata.errors import ExpressionSyntaxError

MAX_REPETITION_BOUND = 256
MAX_EXPRESSION_LENGTH = 256

_IGNORED_WHITESPACE = frozenset((" ", "\t", "\r", "\n"))
_JSON_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def _is_ascii_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


@dataclass(frozen=True)
class _Token:
    kind: str  # DIGIT, LITERAL, PIPE, LPAREN, RPAREN, REPEAT, EOF
    value: object
    start: int
    end: int


class _Lexer:
    """Character-by-character scanner for the restricted expression syntax."""

    def __init__(
        self,
        source: str,
        *,
        pattern_id: str | None = None,
        variant_id: str | None = None,
    ) -> None:
        self.source = source
        self.length = len(source)
        self.pos = 0
        self.pattern_id = pattern_id
        self.variant_id = variant_id

    def _error(self, reason: str, hint: str, position: int) -> ExpressionSyntaxError:
        return ExpressionSyntaxError(
            reason,
            hint=hint,
            position=position,
            pattern_id=self.pattern_id,
            variant_id=self.variant_id,
        )

    def tokenize(self) -> list[_Token]:
        tokens: list[_Token] = []
        while self.pos < self.length:
            ch = self.source[self.pos]
            if ch in _IGNORED_WHITESPACE:
                self.pos += 1
                continue
            if ch == "D":
                tokens.append(_Token("DIGIT", "D", self.pos, self.pos + 1))
                self.pos += 1
                continue
            if ch == '"':
                tokens.append(self._scan_literal())
                continue
            if ch == "|":
                tokens.append(_Token("PIPE", "|", self.pos, self.pos + 1))
                self.pos += 1
                continue
            if ch == "(":
                if self.pos + 1 < self.length and self.source[self.pos + 1] == "?":
                    raise self._error(
                        "Unsupported regex group extension '(?'",
                        "Use plain grouping '(...)' without flags or lookaround.",
                        self.pos,
                    )
                tokens.append(_Token("LPAREN", "(", self.pos, self.pos + 1))
                self.pos += 1
                continue
            if ch == ")":
                tokens.append(_Token("RPAREN", ")", self.pos, self.pos + 1))
                self.pos += 1
                continue
            if ch == "{":
                tokens.append(self._scan_repeat())
                continue
            if ch in ("*", "+", "?"):
                raise self._error(
                    f"Unsupported quantifier '{ch}'",
                    "Use bounded repetition '{n}' or '{m,n}' instead of unbounded quantifiers.",
                    self.pos,
                )
            if ch in ("[", "]"):
                raise self._error(
                    f"Unsupported character class syntax '{ch}'",
                    "Use 'D' for ASCII digits [0-9] or double-quoted exact literals.",
                    self.pos,
                )
            if ch in (".", "^", "$"):
                raise self._error(
                    f"Unsupported regex metacharacter '{ch}'",
                    "Use 'D', quoted literals, and pattern boundary metadata instead.",
                    self.pos,
                )
            if ch == "\\":
                raise self._error(
                    "Unexpected backslash outside a double-quoted literal",
                    "Backslash escapes are allowed only inside double-quoted literals.",
                    self.pos,
                )
            if ch == "}":
                raise self._error(
                    "Unmatched closing brace '}'",
                    "Repetition braces must appear as '{n}' or '{m,n}' after an atom.",
                    self.pos,
                )
            raise self._error(
                f"Unexpected character '{ch}' outside a double-quoted literal",
                "Enclose exact literal characters in double quotes, e.g. \"-\".",
                self.pos,
            )

        tokens.append(_Token("EOF", None, self.length, self.length))
        return tokens

    def _scan_literal(self) -> _Token:
        start = self.pos
        self.pos += 1  # consume opening '"'
        chars: list[str] = []
        while self.pos < self.length:
            ch = self.source[self.pos]
            if ch == '"':
                end = self.pos + 1
                self.pos = end
                value = "".join(chars)
                if not value:
                    raise self._error(
                        "Empty quoted literal \"\" is not allowed",
                        "Provide at least one character inside double quotes.",
                        start,
                    )
                return _Token("LITERAL", value, start, end)
            if ord(ch) < 0x20:
                raise self._error(
                    "Unescaped control character inside quoted literal",
                    "Escape control characters using JSON escapes such as \\n or \\t.",
                    self.pos,
                )
            if ch == "\\":
                escape_pos = self.pos
                self.pos += 1
                if self.pos >= self.length:
                    raise self._error(
                        "Unterminated escape sequence inside quoted literal",
                        "Complete the escape sequence and close the literal with '\"'.",
                        escape_pos,
                    )
                esc = self.source[self.pos]
                if esc in _JSON_ESCAPES:
                    chars.append(_JSON_ESCAPES[esc])
                    self.pos += 1
                elif esc == "u":
                    self.pos += 1
                    if self.pos + 4 > self.length:
                        raise self._error(
                            "Incomplete \\uXXXX unicode escape inside quoted literal",
                            "Provide four hexadecimal digits after \\u.",
                            escape_pos,
                        )
                    hex_part = self.source[self.pos : self.pos + 4]
                    if not all(h in _HEX_DIGITS for h in hex_part):
                        raise self._error(
                            "Invalid hexadecimal digit in \\uXXXX escape",
                            "Use four valid hex digits 0-9 or A-F after \\u.",
                            escape_pos,
                        )
                    chars.append(chr(int(hex_part, 16)))
                    self.pos += 4
                else:
                    raise self._error(
                        f"Unsupported escape sequence '\\{esc}' inside quoted literal",
                        "Use JSON-style escapes (\\\", \\\\, \\/, \\b, \\f, \\n, \\r, \\t, \\uXXXX).",
                        escape_pos,
                    )
                continue
            chars.append(ch)
            self.pos += 1

        raise self._error(
            "Unterminated double-quoted literal",
            "Add a closing '\"' quote.",
            start,
        )

    def _scan_repeat(self) -> _Token:
        start = self.pos
        self.pos += 1  # consume '{'
        min_digits: list[str] = []
        while self.pos < self.length and _is_ascii_digit(self.source[self.pos]):
            min_digits.append(self.source[self.pos])
            self.pos += 1

        if not min_digits:
            raise self._error(
                "Missing lower bound in repetition quantifier",
                "Use '{n}' or '{m,n}' with ASCII digits.",
                start,
            )

        min_times = int("".join(min_digits))
        if self.pos < self.length and self.source[self.pos] == ",":
            self.pos += 1
            max_digits: list[str] = []
            while self.pos < self.length and _is_ascii_digit(self.source[self.pos]):
                max_digits.append(self.source[self.pos])
                self.pos += 1
            if not max_digits:
                raise self._error(
                    "Unbounded repetition '{m,}' is forbidden",
                    "Specify an explicit finite upper bound '{m,n}'.",
                    start,
                )
            max_times = int("".join(max_digits))
        else:
            max_times = min_times

        if self.pos >= self.length or self.source[self.pos] != "}":
            raise self._error(
                "Malformed or unterminated repetition quantifier",
                "Write repetition strictly as '{n}' or '{m,n}' with no spaces inside.",
                start,
            )
        end = self.pos + 1
        self.pos = end

        if max_times == 0:
            raise self._error(
                "Repetition upper bound must be at least 1",
                "Empty-string repetitions '{0}' or '{0,0}' are not permitted.",
                start,
            )
        if min_times > max_times:
            raise self._error(
                f"Invalid repetition range '{{{min_times},{max_times}}}'",
                "Ensure the minimum count does not exceed the maximum count.",
                start,
            )
        if max_times > MAX_REPETITION_BOUND:
            raise self._error(
                f"Repetition upper bound {max_times} exceeds maximum {MAX_REPETITION_BOUND}",
                f"Keep bounded repetition counts <= {MAX_REPETITION_BOUND}.",
                start,
            )
        return _Token("REPEAT", (min_times, max_times), start, end)


class _Parser:
    """Recursive-descent parser: repetition > concatenation > alternation."""

    def __init__(
        self,
        tokens: list[_Token],
        *,
        pattern_id: str | None = None,
        variant_id: str | None = None,
    ) -> None:
        self.tokens = tokens
        self.idx = 0
        self.pattern_id = pattern_id
        self.variant_id = variant_id

    @property
    def current(self) -> _Token:
        return self.tokens[self.idx]

    def _error(self, reason: str, hint: str, position: int) -> ExpressionSyntaxError:
        return ExpressionSyntaxError(
            reason,
            hint=hint,
            position=position,
            pattern_id=self.pattern_id,
            variant_id=self.variant_id,
        )

    def parse(self) -> RegexNode:
        node = self._parse_alternation()
        if self.current.kind != "EOF":
            tok = self.current
            raise self._error(
                f"Unexpected token '{tok.value}'",
                "Check for unmatched ')' or malformed expression syntax.",
                tok.start,
            )
        return node

    def _parse_alternation(self) -> RegexNode:
        branches: list[RegexNode] = [self._parse_concat()]
        while self.current.kind == "PIPE":
            pipe_tok = self.current
            self.idx += 1
            if self.current.kind in ("PIPE", "RPAREN", "EOF"):
                raise self._error(
                    "Empty branch in alternation",
                    "Provide an expression on both sides of '|'.",
                    pipe_tok.start,
                )
            branches.append(self._parse_concat())
        if len(branches) == 1:
            return branches[0]
        span = SourceSpan(branches[0].span.start, branches[-1].span.end)
        return AlternationNode(branches=tuple(branches), span=span)

    def _parse_concat(self) -> RegexNode:
        items: list[RegexNode] = []
        while self.current.kind in ("DIGIT", "LITERAL", "LPAREN"):
            items.append(self._parse_repeat())

        if not items:
            tok = self.current
            if tok.kind == "REPEAT":
                raise self._error(
                    "Repetition quantifier has no target expression",
                    "Place '{n}' or '{m,n}' immediately after D, a quoted literal, or '(...)'.",
                    tok.start,
                )
            raise self._error(
                "Expected expression atom (D, quoted literal, or '(')",
                "Empty expressions and empty alternatives are not allowed.",
                tok.start,
            )

        if len(items) == 1:
            return items[0]
        span = SourceSpan(items[0].span.start, items[-1].span.end)
        return ConcatNode(items=tuple(items), span=span)

    def _parse_repeat(self) -> RegexNode:
        atom = self._parse_atom()
        if self.current.kind == "REPEAT":
            rep_tok = self.current
            self.idx += 1
            min_times, max_times = rep_tok.value  # type: ignore[misc]
            node = RepeatNode(
                child=atom,
                min_times=min_times,
                max_times=max_times,
                span=SourceSpan(atom.span.start, rep_tok.end),
            )
            if self.current.kind == "REPEAT":
                raise self._error(
                    "Chained repetition quantifiers are not allowed",
                    "Wrap the quantified expression in parentheses '(...)' before repeating again.",
                    self.current.start,
                )
            return node
        return atom

    def _parse_atom(self) -> RegexNode:
        tok = self.current
        if tok.kind == "DIGIT":
            self.idx += 1
            return DigitClassNode(span=SourceSpan(tok.start, tok.end))
        if tok.kind == "LITERAL":
            self.idx += 1
            return LiteralNode(
                value=str(tok.value),
                span=SourceSpan(tok.start, tok.end),
            )
        if tok.kind == "LPAREN":
            self.idx += 1
            if self.current.kind == "RPAREN":
                raise self._error(
                    "Empty group '()' is not allowed",
                    "Place a valid expression inside parentheses.",
                    tok.start,
                )
            inner = self._parse_alternation()
            if self.current.kind != "RPAREN":
                raise self._error(
                    "Unclosed '(' parenthesis",
                    "Add a matching ')' to close the group.",
                    tok.start,
                )
            close_tok = self.current
            self.idx += 1
            # Re-wrap span to include parentheses for accurate source mapping?
            # Keeping inner node untouched preserves AST simplicity; span checks use outer bounds when needed.
            if isinstance(inner, DigitClassNode):
                return DigitClassNode(span=SourceSpan(tok.start, close_tok.end))
            if isinstance(inner, LiteralNode):
                return LiteralNode(
                    value=inner.value, span=SourceSpan(tok.start, close_tok.end)
                )
            if isinstance(inner, ConcatNode):
                return ConcatNode(
                    items=inner.items, span=SourceSpan(tok.start, close_tok.end)
                )
            if isinstance(inner, AlternationNode):
                return AlternationNode(
                    branches=inner.branches, span=SourceSpan(tok.start, close_tok.end)
                )
            return RepeatNode(
                child=inner.child,
                min_times=inner.min_times,
                max_times=inner.max_times,
                span=SourceSpan(tok.start, close_tok.end),
            )
        raise self._error(
            f"Unexpected token '{tok.value}'",
            "Expected D, a quoted literal, or '('.",
            tok.start,
        )


def parse_expression(
    expression: str,
    *,
    pattern_id: str | None = None,
    variant_id: str | None = None,
) -> ParsedExpression:
    """Parse and finite-length validate a restricted regular-language expression."""
    if not isinstance(expression, str):
        raise ExpressionSyntaxError(
            "Expression must be a string",
            hint="Supply a non-empty pattern expression string.",
            position=0,
            pattern_id=pattern_id,
            variant_id=variant_id,
        )
    if not expression.strip():
        raise ExpressionSyntaxError(
            "Expression cannot be empty or whitespace-only",
            hint="Provide a non-empty restricted regular expression.",
            position=0,
            pattern_id=pattern_id,
            variant_id=variant_id,
        )

    tokens = _Lexer(
        expression, pattern_id=pattern_id, variant_id=variant_id
    ).tokenize()
    root = _Parser(tokens, pattern_id=pattern_id, variant_id=variant_id).parse()

    min_len = root.min_length
    max_len = root.max_length
    if min_len < 1:
        raise ExpressionSyntaxError(
            "Expression can match the empty string",
            hint="Ensure every alternative has minimum length >= 1.",
            position=root.span.start,
            pattern_id=pattern_id,
            variant_id=variant_id,
        )
    if max_len > MAX_EXPRESSION_LENGTH:
        raise ExpressionSyntaxError(
            f"Maximum expression length {max_len} exceeds limit {MAX_EXPRESSION_LENGTH}",
            hint=f"Keep maximum accepted display length <= {MAX_EXPRESSION_LENGTH}.",
            position=root.span.start,
            pattern_id=pattern_id,
            variant_id=variant_id,
        )

    return ParsedExpression(
        expression=expression,
        root=root,
        min_length=min_len,
        max_length=max_len,
        referenced_char_sets=collect_char_sets(root),
    )
