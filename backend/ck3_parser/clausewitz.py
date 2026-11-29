"""Fast Clausewitz / Jomini script tokenizer and AST parser for CK3."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class Node:
    """Represents a key-op-value assignment or bare value inside a Clausewitz block."""
    key: Optional[str] = None
    op: Optional[str] = None
    value: Any = None  # str | list[Node]
    start: int = 0
    end: int = 0

    @property
    def is_block(self) -> bool:
        return isinstance(self.value, list)

    @property
    def children(self) -> List[Node]:
        return self.value if isinstance(self.value, list) else []

    def get(self, key: str) -> Optional[Node]:
        for c in self.children:
            if c.key == key:
                return c
        return None

    def get_all(self, key: str) -> List[Node]:
        return [c for c in self.children if c.key == key]

    def get_str(self, key: str, default: Optional[str] = None) -> Optional[str]:
        n = self.get(key)
        if n is not None and isinstance(n.value, str):
            return n.value
        return default

    def raw_slice(self, source: str) -> str:
        return source[self.start:self.end]


# Token types
T_WORD = "W"
T_STRING = "S"
T_LBRACE = "{"
T_RBRACE = "}"
T_OP = "O"

OPERATORS = {"=", "!=", "<", ">", "<=", ">=", "?="}


def tokenize(text: str) -> List[Tuple[str, str, int, int]]:
    """Tokenize Clausewitz script into (type, value, start_idx, end_idx)."""
    tokens: List[Tuple[str, str, int, int]] = []
    n = len(text)
    i = 0
    # Strip UTF-8 BOM if present
    if n > 0 and text[0] == "\ufeff":
        i = 1

    while i < n:
        ch = text[i]

        # Whitespace
        if ch <= " ":
            i += 1
            continue

        # Comment
        if ch == "#":
            nl = text.find("\n", i + 1)
            if nl == -1:
                break
            i = nl + 1
            continue

        # Braces
        if ch == "{":
            tokens.append((T_LBRACE, "{", i, i + 1))
            i += 1
            continue
        if ch == "}":
            tokens.append((T_RBRACE, "}", i, i + 1))
            i += 1
            continue

        # Quoted string
        if ch == '"':
            start = i
            i += 1
            buf: List[str] = []
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "n":
                        buf.append("\n")
                    elif nxt == "t":
                        buf.append("\t")
                    else:
                        buf.append(nxt)
                    i += 2
                    continue
                if c == '"':
                    i += 1
                    break
                buf.append(c)
                i += 1
            tokens.append((T_STRING, "".join(buf), start, i))
            continue

        # Two-char operators
        if i + 1 < n:
            two = text[i:i + 2]
            if two in ("!=", "<=", ">=", "?="):
                tokens.append((T_OP, two, i, i + 2))
                i += 2
                continue

        # Single-char operators
        if ch in ("=", "<", ">"):
            tokens.append((T_OP, ch, i, i + 1))
            i += 1
            continue

        # Bracketed Clausewitz math expression: @[ ... ] (may contain spaces/operators)
        if ch == "@" and i + 1 < n and text[i + 1] == "[":
            start = i
            i += 2
            depth = 1
            while i < n and depth > 0:
                c = text[i]
                if c == "[":
                    depth += 1
                elif c == "]":
                    depth -= 1
                elif c == "\n":
                    break
                i += 1
            tokens.append((T_WORD, text[start:i], start, i))
            continue

        # Bare word / identifier / number / variable
        start = i
        while i < n:
            c = text[i]
            if c <= " " or c in ("{", "}", "#", '"', "=", "<", ">"):
                break
            if c in ("!", "?") and i + 1 < n and text[i + 1] == "=":
                break
            i += 1
        if i > start:
            tokens.append((T_WORD, text[start:i], start, i))
        else:
            # Skip unexpected single char safely
            i += 1

    return tokens


def _parse_block(
    tokens: List[Tuple[str, str, int, int]],
    pos: int,
    stop_on_rbrace: bool,
) -> Tuple[List[Node], int]:
    nodes: List[Node] = []
    n = len(tokens)

    while pos < n:
        ttype, tval, tstart, tend = tokens[pos]

        if ttype == T_RBRACE:
            if stop_on_rbrace:
                return nodes, pos + 1
            pos += 1
            continue

        # Handle anonymous block `{ ... }`
        if ttype == T_LBRACE:
            children, next_pos = _parse_block(tokens, pos + 1, stop_on_rbrace=True)
            end_idx = tokens[next_pos - 1][3] if next_pos > pos else tend
            nodes.append(Node(key=None, op=None, value=children, start=tstart, end=end_idx))
            pos = next_pos
            continue

        # Check for key OP value
        if pos + 2 < n and tokens[pos + 1][0] == T_OP:
            key = tval
            op = tokens[pos + 1][1]
            vtype, vval, vstart, vend = tokens[pos + 2]

            # Special case: `hsv { ... }` or `rgb { ... }` or `list_item` color prefixes
            if vtype == T_WORD and vval in ("rgb", "hsv", "hsv360") and pos + 3 < n and tokens[pos + 3][0] == T_LBRACE:
                children, next_pos = _parse_block(tokens, pos + 4, stop_on_rbrace=True)
                end_idx = tokens[next_pos - 1][3] if next_pos > pos else vend
                nodes.append(Node(key=key, op=op, value=children, start=tstart, end=end_idx))
                pos = next_pos
                continue

            if vtype == T_LBRACE:
                children, next_pos = _parse_block(tokens, pos + 3, stop_on_rbrace=True)
                end_idx = tokens[next_pos - 1][3] if next_pos > pos else vend
                nodes.append(Node(key=key, op=op, value=children, start=tstart, end=end_idx))
                pos = next_pos
                continue

            nodes.append(Node(key=key, op=op, value=vval, start=tstart, end=vend))
            pos += 3
            continue

        # Bare item inside a list block (e.g. `gui_tags = { big_button }`)
        nodes.append(Node(key=None, op=None, value=tval, start=tstart, end=tend))
        pos += 1

    return nodes, pos


def parse_text(text: str) -> Node:
    """Parse Clausewitz text into a root Node whose children are top-level statements."""
    tokens = tokenize(text)
    children, _ = _parse_block(tokens, 0, stop_on_rbrace=False)
    return Node(key="__root__", op=None, value=children, start=0, end=len(text))


def resolve_local_vars(root: Node) -> dict[str, str]:
    """Extract top-level `@var = value` definitions from a parsed file."""
    local_vars: dict[str, str] = {}
    for child in root.children:
        if child.key and child.key.startswith("@") and isinstance(child.value, str):
            local_vars[child.key] = child.value
    return local_vars
