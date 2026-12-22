"""Ring 1 Pure Excel Formula Tokenizer, Bounded Pratt JSON AST & Commercial Taint Fence (`Q-DS-01`, `Q-DS-03`, `Q-S1P-07`).

Pure Python stdlib symbolic parser (`0` SDK imports, `0` floats, `0` `math`, `0` `eval`/`exec`,
`0` tenant/brand nouns). Enforces strict recursion/node bounds (`depth <= 32`, `nodes <= 512`),
`_xlfn.`/`_xlws.` normalization, `@` implicit-intersection recording, external/dynamic function
quarantine, and coordinate-level commercial taint set intersection.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Literal

MAX_FORMULA_CHARS: int = 4096
MAX_AST_DEPTH: int = 32
MAX_AST_NODES: int = 512

PURE_SYMBOLIC_FUNCTIONS: frozenset[str] = frozenset(
    {
        "ABS",
        "AND",
        "AVERAGE",
        "AVERAGEIF",
        "AVERAGEIFS",
        "CEILING",
        "CEILING.MATH",
        "CHOOSE",
        "CONCAT",
        "CONCATENATE",
        "COUNT",
        "COUNTA",
        "COUNTIF",
        "COUNTIFS",
        "EXACT",
        "EXP",
        "FALSE",
        "FIND",
        "FLOOR",
        "FLOOR.MATH",
        "HLOOKUP",
        "IF",
        "IFERROR",
        "IFNA",
        "IFS",
        "INDEX",
        "INT",
        "ISBLANK",
        "ISERR",
        "ISERROR",
        "ISLOGICAL",
        "ISNA",
        "ISNUMBER",
        "ISTEXT",
        "LARGE",
        "LEFT",
        "LEN",
        "LN",
        "LOG",
        "LOG10",
        "LOOKUP",
        "LOWER",
        "MATCH",
        "MAX",
        "MAXA",
        "MAXIFS",
        "MEDIAN",
        "MID",
        "MIN",
        "MINA",
        "MINIFS",
        "MOD",
        "MROUND",
        "NOT",
        "OR",
        "PI",
        "POWER",
        "PRODUCT",
        "RANK",
        "REPLACE",
        "REPT",
        "RIGHT",
        "ROUND",
        "ROUNDDOWN",
        "ROUNDUP",
        "SEARCH",
        "SIGN",
        "SMALL",
        "SQRT",
        "SUBSTITUTE",
        "SUM",
        "SUMIF",
        "SUMIFS",
        "SUMPRODUCT",
        "SWITCH",
        "TEXT",
        "TEXTJOIN",
        "TRIM",
        "TRUE",
        "UPPER",
        "VALUE",
        "VLOOKUP",
        "XLOOKUP",
        "XOR",
    }
)

DYNAMIC_REF_FUNCTIONS: frozenset[str] = frozenset(
    {
        "ADDRESS",
        "INDIRECT",
        "OFFSET",
    }
)

EXTERNAL_BLOCKED_FUNCTIONS: frozenset[str] = frozenset(
    {
        "CALL",
        "CELL",
        "CMD",
        "INFO",
        "NOW",
        "RAND",
        "RANDBETWEEN",
        "REGISTER.ID",
        "RTD",
        "TODAY",
        "WEBSERVICE",
    }
)

FormulaPurity = Literal[
    "PURE_SYMBOLIC",
    "DYNAMIC_REF_QUARANTINE",
    "COMMERCIAL_TAINTED_QUARANTINE",
    "EXTERNAL_BLOCKED",
]

_CELL_COORD_RE = re.compile(r"\A(\$?)([A-Za-z]{1,3})(\$?)([1-9][0-9]{0,6})\Z", re.ASCII)
_ERROR_LITERAL_RE = re.compile(r"\A#[A-Z0-9/]+[!?\u003f]?", re.ASCII)
_IDENT_CHAR_RE = re.compile(r"[A-Za-z0-9_.]", re.ASCII)
_PURITY_RANK: dict[str, int] = {
    "PURE_SYMBOLIC": 0,
    "DYNAMIC_REF_QUARANTINE": 1,
    "COMMERCIAL_TAINTED_QUARANTINE": 2,
    "EXTERNAL_BLOCKED": 3,
}


def _merge_purity(current: FormulaPurity, candidate: FormulaPurity) -> FormulaPurity:
    return candidate if _PURITY_RANK[candidate] > _PURITY_RANK[current] else current


def _col_letters_to_index(col: str) -> int:
    acc = 0
    for ch in col.upper():
        if not ("A" <= ch <= "Z"):
            raise ValueError(f"INVALID_COLUMN_LETTERS:{col!r}")
        acc = acc * 26 + (ord(ch) - ord("A") + 1)
    return acc


def _format_sheet_prefix(sheet: str) -> str:
    clean = sheet.strip()
    if not clean:
        return ""
    if any(ch in clean for ch in (" ", "!", "'", "-", "+", "(", ")", "[", "]")):
        escaped = clean.replace("'", "''")
        return f"'{escaped}'!"
    return f"{clean}!"


def _normalize_sheet_name(sheet: str) -> str:
    s = sheet.strip()
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        s = s[1:-1].replace("''", "'")
    return s.strip().upper()


def _strip_xl_prefixes(func_name: str) -> str:
    clean = func_name.strip().upper()
    changed = True
    while changed:
        changed = False
        for prefix in ("_XLFN.", "_XLWS.", "_XLPM."):
            if clean.startswith(prefix):
                clean = clean[len(prefix) :]
                changed = True
    return clean


@dataclass(frozen=True, slots=True)
class NumLiteral:
    """Exact base-10 numeric literal stored as a verified finite Decimal string."""

    val_dec_str: str

    def __post_init__(self) -> None:
        if not isinstance(self.val_dec_str, str) or not self.val_dec_str.strip():
            raise ValueError("FORMULA_NUM_LITERAL_EMPTY")
        try:
            parsed = Decimal(self.val_dec_str.strip())
        except InvalidOperation as exc:
            raise ValueError(f"FORMULA_NUM_LITERAL_INVALID:{self.val_dec_str!r}") from exc
        if not parsed.is_finite():
            raise ValueError(f"FORMULA_NUM_LITERAL_NON_FINITE:{self.val_dec_str!r}")
        object.__setattr__(self, "val_dec_str", self.val_dec_str.strip())


@dataclass(frozen=True, slots=True)
class StrLiteral:
    """Immutable string literal node."""

    val: str


@dataclass(frozen=True, slots=True)
class BoolLiteral:
    """Immutable boolean literal node."""

    val: bool


@dataclass(frozen=True, slots=True)
class CellRefNode:
    """Immutable single-cell coordinate reference node."""

    sheet: str
    col: str
    row: int
    abs_col: bool
    abs_row: bool

    def __post_init__(self) -> None:
        if not isinstance(self.col, str) or not self.col.strip() or not self.col.strip().isascii():
            raise ValueError(f"INVALID_CELL_REF_COL:{self.col!r}")
        col_up = self.col.strip().upper()
        if not col_up.isalpha() or len(col_up) > 3:
            raise ValueError(f"INVALID_CELL_REF_COL:{self.col!r}")
        if isinstance(self.row, bool) or not isinstance(self.row, int) or self.row < 1:
            raise ValueError(f"INVALID_CELL_REF_ROW:{self.row!r}")
        object.__setattr__(self, "col", col_up)


@dataclass(frozen=True, slots=True)
class RangeRefNode:
    """Immutable rectangular range reference node."""

    sheet: str
    start_coord: str
    end_coord: str


@dataclass(frozen=True, slots=True)
class NamedRefNode:
    """Immutable workbook defined-name reference node."""

    name: str
    resolved_target: str | None


@dataclass(frozen=True, slots=True)
class UnaryOpNode:
    """Immutable unary prefix (`+`, `-`) or postfix (`%`) operator node."""

    op: Literal["+", "-", "%"]
    operand: FormulaAstNode


@dataclass(frozen=True, slots=True)
class BinOpNode:
    """Immutable binary infix operator node."""

    op: Literal["+", "-", "*", "/", "^", "&", "=", "<>", "<", "<=", ">", ">="]
    left: FormulaAstNode
    right: FormulaAstNode


@dataclass(frozen=True, slots=True)
class FuncCallNode:
    """Immutable canonicalized function-call AST node."""

    name: str
    args: tuple[FormulaAstNode, ...]
    implicit_intersection: bool = False


FormulaAstNode = (
    NumLiteral
    | StrLiteral
    | BoolLiteral
    | CellRefNode
    | RangeRefNode
    | NamedRefNode
    | UnaryOpNode
    | BinOpNode
    | FuncCallNode
)


@dataclass(frozen=True, slots=True)
class FormulaAstEnvelope:
    """Inert, side-effect-free formula AST envelope with purity classification."""

    schema_ver: int
    purity: FormulaPurity
    referenced_ranges: tuple[str, ...]
    root: FormulaAstNode

    def __post_init__(self) -> None:
        if isinstance(self.schema_ver, bool) or not isinstance(self.schema_ver, int) or self.schema_ver < 1:
            raise ValueError(f"INVALID_FORMULA_AST_SCHEMA_VER:{self.schema_ver!r}")


@dataclass(frozen=True, slots=True)
class _Token:
    kind: str
    value: str
    sheet: str = ""
    external_ref: bool = False


def _tokenize_formula(raw_body: str) -> tuple[tuple[_Token, ...], bool]:
    tokens: list[_Token] = []
    n = len(raw_body)
    i = 0
    saw_external = False

    while i < n:
        ch = raw_body[i]
        if ch.isspace():
            i += 1
            continue

        if ch == '"':
            j = i + 1
            buf: list[str] = []
            closed = False
            while j < n:
                if raw_body[j] == '"':
                    if j + 1 < n and raw_body[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    closed = True
                    j += 1
                    break
                buf.append(raw_body[j])
                j += 1
            if not closed:
                raise ValueError("FORMULA_UNTERMINATED_STRING_LITERAL")
            tokens.append(_Token("STR", "".join(buf)))
            i = j
            continue

        if ch == "|":
            saw_external = True
            tokens.append(_Token("EXTERNAL_PIPE", "|", external_ref=True))
            i += 1
            continue

        if ch == "[":
            saw_external = True
            j = raw_body.find("]", i + 1)
            if j < 0:
                tokens.append(_Token("EXTERNAL_BRACKET", raw_body[i:], external_ref=True))
                break
            k = j + 1
            while k < n and raw_body[k] not in ("!", ",", ")", "+", "-", "*", "/", "^", "&", "=", "<", ">"):
                k += 1
            if k < n and raw_body[k] == "!":
                sheet_lbl = raw_body[i:k]
                tokens.append(_Token("SHEET_PREFIX", sheet_lbl, sheet=sheet_lbl, external_ref=True))
                i = k + 1
            else:
                tokens.append(_Token("EXTERNAL_BRACKET", raw_body[i : j + 1], external_ref=True))
                i = j + 1
            continue

        if ch == "'":
            j = i + 1
            sbuf: list[str] = []
            closed = False
            while j < n:
                if raw_body[j] == "'":
                    if j + 1 < n and raw_body[j + 1] == "'":
                        sbuf.append("'")
                        j += 2
                        continue
                    closed = True
                    j += 1
                    break
                sbuf.append(raw_body[j])
                j += 1
            if not closed:
                raise ValueError("FORMULA_UNTERMINATED_QUOTED_SHEET")
            sheet_name = "".join(sbuf)
            is_ext = "[" in sheet_name or "]" in sheet_name
            if is_ext:
                saw_external = True
            if j < n and raw_body[j] == "!":
                tokens.append(_Token("SHEET_PREFIX", sheet_name, sheet=sheet_name, external_ref=is_ext))
                i = j + 1
            else:
                tokens.append(_Token("STR", sheet_name, external_ref=is_ext))
                i = j
            continue

        if ch == "#":
            m = _ERROR_LITERAL_RE.match(raw_body[i:])
            if m:
                tokens.append(_Token("ERR", m.group(0)))
                i += len(m.group(0))
                continue

        if ch.isdigit() or (ch == "." and i + 1 < n and raw_body[i + 1].isdigit()):
            j = i
            has_dot = False
            while j < n and (raw_body[j].isdigit() or (raw_body[j] == "." and not has_dot)):
                if raw_body[j] == ".":
                    has_dot = True
                j += 1
            if j < n and raw_body[j] in ("e", "E"):
                k = j + 1
                if k < n and raw_body[k] in ("+", "-"):
                    k += 1
                if k < n and raw_body[k].isdigit():
                    while k < n and raw_body[k].isdigit():
                        k += 1
                    j = k
            tokens.append(_Token("NUM", raw_body[i:j]))
            i = j
            continue

        if i + 1 < n and raw_body[i : i + 2] in ("<=", ">=", "<>"):
            tokens.append(_Token("OP", raw_body[i : i + 2]))
            i += 2
            continue

        if ch in ("+", "-", "*", "/", "^", "&", "=", "<", ">", "%", ":", ",", "(", ")", "@"):
            kind_map = {
                "(": "LPAREN",
                ")": "RPAREN",
                ",": "COMMA",
                ":": "COLON",
                "@": "AT",
            }
            tokens.append(_Token(kind_map.get(ch, "OP"), ch))
            i += 1
            continue

        if ch == "$" or ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (raw_body[j] == "$" or _IDENT_CHAR_RE.match(raw_body[j])):
                j += 1
            lexeme = raw_body[i:j]
            if j < n and raw_body[j] == "!":
                tokens.append(_Token("SHEET_PREFIX", lexeme, sheet=lexeme))
                i = j + 1
                continue
            if j < n and raw_body[j] == "(":
                tokens.append(_Token("FUNC", lexeme))
                i = j
                continue
            if _CELL_COORD_RE.fullmatch(lexeme):
                tokens.append(_Token("CELL", lexeme))
                i = j
                continue
            up = lexeme.upper()
            if up in ("TRUE", "FALSE"):
                tokens.append(_Token("BOOL", up))
                i = j
                continue
            tokens.append(_Token("IDENT", lexeme))
            i = j
            continue

        raise ValueError(f"FORMULA_UNEXPECTED_TOKEN:{ch!r}")

    return tuple(tokens), saw_external


_INFIX_BP: dict[str, int] = {
    "=": 10,
    "<>": 10,
    "<": 10,
    "<=": 10,
    ">": 10,
    ">=": 10,
    "&": 20,
    "+": 30,
    "-": 30,
    "*": 40,
    "/": 40,
    "^": 50,
}

_PREFIX_BP: int = 60
_POSTFIX_BP: int = 70
_RANGE_BP: int = 80


class _BoundedPrattParser:
    __slots__ = (
        "_tokens",
        "_pos",
        "_default_sheet",
        "_defined_names",
        "_node_count",
        "purity",
    )

    def __init__(
        self,
        tokens: tuple[_Token, ...],
        *,
        default_sheet: str,
        defined_names: dict[str, str],
        initial_purity: FormulaPurity,
    ) -> None:
        self._tokens = tokens
        self._pos = 0
        self._default_sheet = default_sheet.strip()
        self._defined_names = defined_names
        self._node_count = 0
        self.purity: FormulaPurity = initial_purity

    def _bump_node(self, depth: int) -> None:
        if depth > MAX_AST_DEPTH:
            raise ValueError("FORMULA_AST_LIMIT_EXCEEDED")
        self._node_count += 1
        if self._node_count > MAX_AST_NODES:
            raise ValueError("FORMULA_AST_LIMIT_EXCEEDED")

    def _peek(self) -> _Token | None:
        if self._pos >= len(self._tokens):
            return None
        return self._tokens[self._pos]

    def _consume(self) -> _Token:
        tok = self._tokens[self._pos]
        self._pos += 1
        return tok

    def parse(self) -> FormulaAstNode:
        if not self._tokens:
            raise ValueError("FORMULA_EMPTY_EXPRESSION")
        node = self._parse_expr(0, depth=1)
        if self._pos < len(self._tokens):
            raise ValueError(f"FORMULA_TRAILING_TOKEN:{self._tokens[self._pos].value!r}")
        return node

    def _build_cell_ref(self, lexeme: str, sheet: str) -> CellRefNode:
        m = _CELL_COORD_RE.fullmatch(lexeme)
        if m is None:
            raise ValueError(f"INVALID_CELL_COORDINATE:{lexeme!r}")
        return CellRefNode(
            sheet=sheet,
            col=m.group(2).upper(),
            row=int(m.group(4)),
            abs_col=bool(m.group(1)),
            abs_row=bool(m.group(3)),
        )

    def _parse_func_call(self, raw_name: str, *, implicit_intersection: bool, depth: int) -> FuncCallNode:
        canon_name = _strip_xl_prefixes(raw_name)
        if canon_name in EXTERNAL_BLOCKED_FUNCTIONS:
            self.purity = _merge_purity(self.purity, "EXTERNAL_BLOCKED")
        elif canon_name in DYNAMIC_REF_FUNCTIONS:
            self.purity = _merge_purity(self.purity, "DYNAMIC_REF_QUARANTINE")
        elif canon_name not in PURE_SYMBOLIC_FUNCTIONS:
            self.purity = _merge_purity(self.purity, "EXTERNAL_BLOCKED")

        lparen = self._peek()
        if lparen is None or lparen.kind != "LPAREN":
            raise ValueError(f"FORMULA_EXPECTED_LPAREN:{raw_name!r}")
        self._consume()

        args: list[FormulaAstNode] = []
        nxt = self._peek()
        if nxt is not None and nxt.kind == "RPAREN":
            self._consume()
        else:
            while True:
                cur = self._peek()
                if cur is None:
                    raise ValueError("FORMULA_UNCLOSED_FUNCTION_CALL")
                if cur.kind == "COMMA":
                    self._bump_node(depth + 1)
                    args.append(StrLiteral(val=""))
                    self._consume()
                    continue
                if cur.kind == "RPAREN":
                    self._bump_node(depth + 1)
                    args.append(StrLiteral(val=""))
                    self._consume()
                    break
                args.append(self._parse_expr(0, depth=depth + 1))
                sep = self._peek()
                if sep is None:
                    raise ValueError("FORMULA_UNCLOSED_FUNCTION_CALL")
                if sep.kind == "COMMA":
                    self._consume()
                    continue
                if sep.kind == "RPAREN":
                    self._consume()
                    break
                raise ValueError(f"FORMULA_EXPECTED_COMMA_OR_RPAREN:{sep.value!r}")

        self._bump_node(depth)
        return FuncCallNode(
            name=canon_name,
            args=tuple(args),
            implicit_intersection=implicit_intersection,
        )

    def _parse_nud(self, depth: int) -> FormulaAstNode:
        tok = self._peek()
        if tok is None:
            raise ValueError("FORMULA_UNEXPECTED_EOF")
        self._consume()

        if tok.kind == "NUM":
            self._bump_node(depth)
            return NumLiteral(val_dec_str=tok.value)

        if tok.kind == "STR":
            self._bump_node(depth)
            return StrLiteral(val=tok.value)

        if tok.kind == "ERR":
            self._bump_node(depth)
            return StrLiteral(val=tok.value)

        if tok.kind == "BOOL":
            self._bump_node(depth)
            return BoolLiteral(val=(tok.value == "TRUE"))

        if tok.kind == "AT":
            nxt = self._peek()
            if nxt is not None and nxt.kind == "FUNC":
                self._consume()
                return self._parse_func_call(nxt.value, implicit_intersection=True, depth=depth)
            return self._parse_expr(_PREFIX_BP, depth=depth + 1)

        if tok.kind == "OP" and tok.value in ("+", "-"):
            operand = self._parse_expr(_PREFIX_BP, depth=depth + 1)
            self._bump_node(depth)
            op_lit: Literal["+", "-"] = "+" if tok.value == "+" else "-"
            return UnaryOpNode(op=op_lit, operand=operand)

        if tok.kind == "LPAREN":
            inner = self._parse_expr(0, depth=depth + 1)
            closing = self._peek()
            if closing is None or closing.kind != "RPAREN":
                raise ValueError("FORMULA_UNCLOSED_PAREN")
            self._consume()
            return inner

        if tok.kind == "SHEET_PREFIX":
            if tok.external_ref:
                self.purity = _merge_purity(self.purity, "EXTERNAL_BLOCKED")
            nxt = self._peek()
            if nxt is None:
                raise ValueError("FORMULA_DANGLING_SHEET_PREFIX")
            self._consume()
            if nxt.kind == "CELL":
                self._bump_node(depth)
                return self._build_cell_ref(nxt.value, tok.sheet)
            if nxt.kind == "IDENT":
                self._bump_node(depth)
                resolved = self._defined_names.get(nxt.value.upper())
                return NamedRefNode(name=f"{tok.sheet}!{nxt.value}", resolved_target=resolved)
            raise ValueError(f"FORMULA_INVALID_TARGET_AFTER_SHEET:{nxt.value!r}")

        if tok.kind == "CELL":
            self._bump_node(depth)
            return self._build_cell_ref(tok.value, self._default_sheet)

        if tok.kind == "FUNC":
            return self._parse_func_call(tok.value, implicit_intersection=False, depth=depth)

        if tok.kind == "IDENT":
            self._bump_node(depth)
            clean_name = tok.value.strip()
            resolved = self._defined_names.get(clean_name.upper())
            return NamedRefNode(name=clean_name, resolved_target=resolved)

        raise ValueError(f"FORMULA_UNEXPECTED_PRIMARY_TOKEN:{tok.kind}:{tok.value!r}")

    def _parse_expr(self, min_bp: int, *, depth: int) -> FormulaAstNode:
        if depth > MAX_AST_DEPTH:
            raise ValueError("FORMULA_AST_LIMIT_EXCEEDED")
        lhs = self._parse_nud(depth)

        while True:
            tok = self._peek()
            if tok is None:
                break

            if tok.kind == "OP" and tok.value == "%":
                if _POSTFIX_BP < min_bp:
                    break
                self._consume()
                self._bump_node(depth)
                lhs = UnaryOpNode(op="%", operand=lhs)
                continue

            if tok.kind == "COLON":
                if _RANGE_BP < min_bp:
                    break
                self._consume()
                rhs = self._parse_expr(_RANGE_BP + 1, depth=depth + 1)
                if not isinstance(lhs, CellRefNode) or not isinstance(rhs, CellRefNode):
                    raise ValueError("FORMULA_RANGE_REQUIRES_CELL_ENDPOINTS")
                sheet = lhs.sheet or rhs.sheet or self._default_sheet
                start_str = f"{'$' if lhs.abs_col else ''}{lhs.col}{'$' if lhs.abs_row else ''}{lhs.row}"
                end_str = f"{'$' if rhs.abs_col else ''}{rhs.col}{'$' if rhs.abs_row else ''}{rhs.row}"
                self._bump_node(depth)
                lhs = RangeRefNode(sheet=sheet, start_coord=start_str, end_coord=end_str)
                continue

            if tok.kind == "OP" and tok.value in _INFIX_BP:
                bp = _INFIX_BP[tok.value]
                if bp < min_bp:
                    break
                self._consume()
                rhs = self._parse_expr(bp + 1, depth=depth + 1)
                self._bump_node(depth)
                op_val: Literal["+", "-", "*", "/", "^", "&", "=", "<>", "<", "<=", ">", ">="] = tok.value  # type: ignore[assignment]
                lhs = BinOpNode(op=op_val, left=lhs, right=rhs)
                continue

            break

        return lhs


def _parse_rect(ref_str: str) -> tuple[str, int, int, int, int] | None:
    clean = ref_str.strip()
    if not clean:
        return None
    if clean.startswith("="):
        clean = clean[1:].strip()
    sheet = ""
    coord_part = clean
    if "!" in clean:
        bang_idx = clean.rfind("!")
        sheet = _normalize_sheet_name(clean[:bang_idx])
        coord_part = clean[bang_idx + 1 :].strip()

    if ":" in coord_part:
        parts = coord_part.split(":", 1)
        m1 = _CELL_COORD_RE.fullmatch(parts[0].strip())
        m2 = _CELL_COORD_RE.fullmatch(parts[1].strip())
        if m1 is None or m2 is None:
            return None
        c1, r1 = _col_letters_to_index(m1.group(2)), int(m1.group(4))
        c2, r2 = _col_letters_to_index(m2.group(2)), int(m2.group(4))
        return (sheet, min(c1, c2), min(r1, r2), max(c1, c2), max(r1, r2))

    m = _CELL_COORD_RE.fullmatch(coord_part)
    if m is None:
        return None
    c = _col_letters_to_index(m.group(2))
    r = int(m.group(4))
    return (sheet, c, r, c, r)


def _rects_intersect(a: tuple[str, int, int, int, int], b: tuple[str, int, int, int, int]) -> bool:
    if a[0] and b[0] and a[0] != b[0]:
        return False
    return a[1] <= b[3] and b[1] <= a[3] and a[2] <= b[4] and b[2] <= a[4]


def _collect_referenced_ranges(root: FormulaAstNode) -> tuple[str, ...]:
    refs: set[str] = set()
    stack: list[FormulaAstNode] = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, CellRefNode):
            prefix = _format_sheet_prefix(node.sheet)
            refs.add(f"{prefix}{node.col}{node.row}")
        elif isinstance(node, RangeRefNode):
            prefix = _format_sheet_prefix(node.sheet)
            s_clean = node.start_coord.replace("$", "").upper()
            e_clean = node.end_coord.replace("$", "").upper()
            refs.add(f"{prefix}{s_clean}:{e_clean}")
        elif isinstance(node, NamedRefNode):
            if node.resolved_target:
                refs.add(node.resolved_target.strip().lstrip("="))
        elif isinstance(node, UnaryOpNode):
            stack.append(node.operand)
        elif isinstance(node, BinOpNode):
            stack.append(node.left)
            stack.append(node.right)
        elif isinstance(node, FuncCallNode):
            stack.extend(node.args)
    return tuple(sorted(refs))


def detect_commercial_formula_taint(
    envelope: FormulaAstEnvelope,
    *,
    vaulted_commercial_coords: frozenset[str],
) -> FormulaAstEnvelope:
    """Computes AST-reference vs. vaulted-commercial-coordinate intersection and quarantines tainted formulas."""
    if not vaulted_commercial_coords or envelope.purity == "EXTERNAL_BLOCKED":
        return envelope

    vaulted_rects: list[tuple[str, int, int, int, int]] = []
    vaulted_exact_upper: set[str] = set()
    for raw_coord in vaulted_commercial_coords:
        cleaned = raw_coord.strip()
        if not cleaned:
            continue
        vaulted_exact_upper.add(cleaned.replace("$", "").upper())
        rect = _parse_rect(cleaned)
        if rect is not None:
            vaulted_rects.append(rect)

    tainted = False
    for ref_str in envelope.referenced_ranges:
        if ref_str.replace("$", "").upper() in vaulted_exact_upper:
            tainted = True
            break
        ref_rect = _parse_rect(ref_str)
        if ref_rect is not None and any(_rects_intersect(ref_rect, v_rect) for v_rect in vaulted_rects):
            tainted = True
            break

    if not tainted:
        return envelope
    return FormulaAstEnvelope(
        schema_ver=envelope.schema_ver,
        purity=_merge_purity(envelope.purity, "COMMERCIAL_TAINTED_QUARANTINE"),
        referenced_ranges=envelope.referenced_ranges,
        root=envelope.root,
    )


def parse_excel_formula_ast(
    raw_formula: str,
    *,
    default_sheet: str = "",
    defined_names: tuple[tuple[str, str], ...] = (),
    vaulted_commercial_coords: frozenset[str] = frozenset(),
) -> FormulaAstEnvelope:
    """Parses an Excel formula string into a bounded, side-effect-free JSON AST with purity classification."""
    if not isinstance(raw_formula, str):
        raise ValueError("FORMULA_MUST_BE_STRING")
    stripped = raw_formula.strip()
    if len(stripped) > MAX_FORMULA_CHARS:
        raise ValueError("FORMULA_AST_LIMIT_EXCEEDED")
    if stripped.startswith("{") and stripped.endswith("}"):
        stripped = stripped[1:-1].strip()
    if stripped.startswith("="):
        stripped = stripped[1:].strip()
    if not stripped:
        raise ValueError("FORMULA_EMPTY_EXPRESSION")

    tokens, saw_external = _tokenize_formula(stripped)
    if saw_external and any(t.kind in ("EXTERNAL_PIPE", "EXTERNAL_BRACKET") for t in tokens):
        return FormulaAstEnvelope(
            schema_ver=1,
            purity="EXTERNAL_BLOCKED",
            referenced_ranges=(),
            root=StrLiteral(val=stripped),
        )

    defined_map: dict[str, str] = {
        k.strip().upper(): v.strip()
        for k, v in defined_names
        if k.strip() and v.strip()
    }
    initial_purity: FormulaPurity = "EXTERNAL_BLOCKED" if saw_external else "PURE_SYMBOLIC"
    parser = _BoundedPrattParser(
        tokens,
        default_sheet=default_sheet,
        defined_names=defined_map,
        initial_purity=initial_purity,
    )
    root = parser.parse()
    referenced_ranges = _collect_referenced_ranges(root)
    envelope = FormulaAstEnvelope(
        schema_ver=1,
        purity=parser.purity,
        referenced_ranges=referenced_ranges,
        root=root,
    )
    return detect_commercial_formula_taint(
        envelope,
        vaulted_commercial_coords=vaulted_commercial_coords,
    )


__all__: tuple[str, ...] = (
    "BinOpNode",
    "BoolLiteral",
    "CellRefNode",
    "DYNAMIC_REF_FUNCTIONS",
    "EXTERNAL_BLOCKED_FUNCTIONS",
    "FormulaAstEnvelope",
    "FormulaAstNode",
    "FormulaPurity",
    "FuncCallNode",
    "MAX_AST_DEPTH",
    "MAX_AST_NODES",
    "MAX_FORMULA_CHARS",
    "NamedRefNode",
    "NumLiteral",
    "PURE_SYMBOLIC_FUNCTIONS",
    "RangeRefNode",
    "StrLiteral",
    "UnaryOpNode",
    "detect_commercial_formula_taint",
    "parse_excel_formula_ast",
)
