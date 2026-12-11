"""A small, strict YAML-subset parser (standard library only).

Why it exists: the validator must run from a clean clone with zero installed packages, and Hive
documents (contracts, receipts, frontmatter) only need a small, predictable slice of YAML.
Anything outside the slice is rejected with a line-numbered error instead of being guessed at.

Supported
  - block mappings and block lists, nested by indentation (spaces only, any consistent width)
  - flow maps {a: 1, b: [x, y]} and flow lists [a, b], nested
  - plain, 'single-quoted' and "double-quoted" scalars
  - null (empty, ~, null), booleans (true/false), integers, floats (.nan, .inf), timestamps
  - full-line and trailing comments (# preceded by whitespace, outside quotes)
  - a block list at the same indentation as its parent key

Timestamps: an unquoted ISO date (2026-06-30) becomes datetime.date; an unquoted ISO date-time
becomes datetime.datetime (timezone-aware when an offset or Z is present, naive otherwise).
Quoted values always stay strings.

Rejected (YamlError): tabs for indentation, duplicate keys, anchors/aliases/tags, block scalars
(| and >), multi-line plain scalars, multiple documents.
"""

from __future__ import annotations

import datetime as _dt
import math
import re
from typing import Any, List, Optional, Tuple

__all__ = ["YamlError", "loads", "split_frontmatter", "parse_timestamp"]


class YamlError(ValueError):
    """Raised for input outside the supported subset. Carries a 1-based line number."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.message = message


_INT_RE = re.compile(r"^[-+]?[0-9]+$")
_FLOAT_RE = re.compile(r"^[-+]?(\.[0-9]+|[0-9]+\.[0-9]*|[0-9]+)([eE][-+]?[0-9]+)?$")
_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DATETIME_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[Tt ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?"
    r"(?:\s*([Zz]|[-+]\d{2}(?::?\d{2})?))?$"
)


def parse_timestamp(text: str) -> Optional[Any]:
    """Parse an ISO 8601 date or date-time string; None when it is not one.

    Returns datetime.date for date-only text and datetime.datetime for date-time text
    (timezone-aware when the text carries an offset or Z).
    """
    m = _DATE_RE.match(text)
    if m:
        try:
            return _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = _DATETIME_RE.match(text)
    if not m:
        return None
    y, mo, d, h, mi = (int(m.group(i)) for i in range(1, 6))
    s = int(m.group(6) or 0)
    frac = m.group(7) or ""
    micro = int((frac + "000000")[:6]) if frac else 0
    tz_text = m.group(8)
    tz = None
    if tz_text:
        if tz_text in ("Z", "z"):
            tz = _dt.timezone.utc
        else:
            sign = -1 if tz_text[0] == "-" else 1
            digits = tz_text[1:].replace(":", "")
            hh = int(digits[:2])
            mm = int(digits[2:4]) if len(digits) >= 4 else 0
            if hh > 23 or mm > 59:
                return None
            tz = _dt.timezone(sign * _dt.timedelta(hours=hh, minutes=mm))
    try:
        return _dt.datetime(y, mo, d, h, mi, s, micro, tzinfo=tz)
    except ValueError:
        return None


def _resolve_plain(text: str) -> Any:
    if text in ("", "~", "null", "Null", "NULL"):
        return None
    if text in ("true", "True", "TRUE"):
        return True
    if text in ("false", "False", "FALSE"):
        return False
    if _INT_RE.match(text):
        return int(text)
    if text in (".nan", ".NaN", ".NAN"):
        return math.nan
    if text in (".inf", ".Inf", ".INF", "+.inf"):
        return math.inf
    if text in ("-.inf", "-.Inf", "-.INF"):
        return -math.inf
    if _FLOAT_RE.match(text):
        return float(text)
    ts = parse_timestamp(text)
    if ts is not None:
        return ts
    return text


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "/": "/", "0": "\0"}


def _parse_double_quoted(text: str, pos: int, line: int) -> Tuple[str, int]:
    out: List[str] = []
    i = pos + 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 1
            if i >= len(text):
                break
            e = text[i]
            if e in _ESCAPES:
                out.append(_ESCAPES[e])
            elif e == "u" and i + 4 < len(text) and re.match(r"^[0-9a-fA-F]{4}$", text[i + 1:i + 5]):
                out.append(chr(int(text[i + 1:i + 5], 16)))
                i += 4
            else:
                raise YamlError(line, f"unsupported escape sequence \\{e}")
        elif c == '"':
            return "".join(out), i + 1
        else:
            out.append(c)
        i += 1
    raise YamlError(line, "unterminated double-quoted string")


def _parse_single_quoted(text: str, pos: int, line: int) -> Tuple[str, int]:
    out: List[str] = []
    i = pos + 1
    while i < len(text):
        c = text[i]
        if c == "'":
            if i + 1 < len(text) and text[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), i + 1
        out.append(c)
        i += 1
    raise YamlError(line, "unterminated single-quoted string")


def _parse_quoted(text: str, pos: int, line: int) -> Tuple[str, int]:
    if text[pos] == '"':
        return _parse_double_quoted(text, pos, line)
    return _parse_single_quoted(text, pos, line)


class _Flow:
    """Parser for one inline value: scalar, flow map or flow list."""

    def __init__(self, text: str, line: int) -> None:
        self.text = text
        self.pos = 0
        self.line = line

    def _ws(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos] in " \t":
            self.pos += 1

    def parse_all(self) -> Any:
        self._ws()
        value = self._value(in_flow=False)
        self._ws()
        if self.pos != len(self.text):
            raise YamlError(self.line, f"unexpected text after value: {self.text[self.pos:]!r}")
        return value

    def _value(self, in_flow: bool) -> Any:
        self._ws()
        if self.pos >= len(self.text):
            return None
        c = self.text[self.pos]
        if c == "{":
            return self._map()
        if c == "[":
            return self._list()
        if c in "\"'":
            value, self.pos = _parse_quoted(self.text, self.pos, self.line)
            return value
        if c in "&*!":
            raise YamlError(self.line, f"anchors, aliases and tags are not supported ({c})")
        if c in "|>" and not in_flow:
            raise YamlError(self.line, "block scalars (| and >) are not supported; use a quoted string")
        return self._plain(in_flow)

    def _plain(self, in_flow: bool) -> Any:
        start = self.pos
        stops = ",]}" if in_flow else ""
        while self.pos < len(self.text) and self.text[self.pos] not in stops:
            if in_flow and self.text[self.pos] == ":" and (
                self.pos + 1 >= len(self.text) or self.text[self.pos + 1] in " ,]}"
            ):
                break
            self.pos += 1
        raw = self.text[start:self.pos].strip()
        if not in_flow and raw.startswith(("[", "{")):
            raise YamlError(self.line, f"malformed flow value: {raw!r}")
        return _resolve_plain(raw)

    def _key(self) -> str:
        self._ws()
        if self.pos < len(self.text) and self.text[self.pos] in "\"'":
            key, self.pos = _parse_quoted(self.text, self.pos, self.line)
            return key
        start = self.pos
        while self.pos < len(self.text) and not (
            self.text[self.pos] == ":" and (self.pos + 1 >= len(self.text) or self.text[self.pos + 1] in " ,]}")
        ) and self.text[self.pos] not in ",]}":
            self.pos += 1
        key = self.text[start:self.pos].strip()
        if not key:
            raise YamlError(self.line, "empty key in flow mapping")
        return key

    def _map(self) -> dict:
        self.pos += 1  # {
        result: dict = {}
        self._ws()
        if self.pos < len(self.text) and self.text[self.pos] == "}":
            self.pos += 1
            return result
        while True:
            key = self._key()
            self._ws()
            if self.pos >= len(self.text) or self.text[self.pos] != ":":
                raise YamlError(self.line, f"expected ':' after key {key!r} in flow mapping")
            self.pos += 1
            if key in result:
                raise YamlError(self.line, f"duplicate key {key!r}")
            result[key] = self._value(in_flow=True)
            self._ws()
            if self.pos >= len(self.text):
                raise YamlError(self.line, "unterminated flow mapping")
            c = self.text[self.pos]
            self.pos += 1
            if c == "}":
                return result
            if c != ",":
                raise YamlError(self.line, f"expected ',' or '}}' in flow mapping, got {c!r}")
            self._ws()

    def _list(self) -> list:
        self.pos += 1  # [
        result: list = []
        self._ws()
        if self.pos < len(self.text) and self.text[self.pos] == "]":
            self.pos += 1
            return result
        while True:
            result.append(self._value(in_flow=True))
            self._ws()
            if self.pos >= len(self.text):
                raise YamlError(self.line, "unterminated flow list")
            c = self.text[self.pos]
            self.pos += 1
            if c == "]":
                return result
            if c != ",":
                raise YamlError(self.line, f"expected ',' or ']' in flow list, got {c!r}")
            self._ws()


def _strip_comment(text: str) -> str:
    quote = ""
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if quote:
            if quote == '"' and c == "\\":
                i += 2
                continue
            if c == quote:
                if quote == "'" and i + 1 < n and text[i + 1] == "'":
                    i += 2
                    continue
                quote = ""
            i += 1
            continue
        prev = text[i - 1] if i > 0 else " "
        if c in "\"'" and prev in " \t[{,:":
            quote = c
        elif c == "#" and prev in " \t":
            return text[:i].rstrip()
        i += 1
    return text.rstrip()

_Line = Tuple[int, str, int]  # indent, text, line number


def _logical_lines(text: str, first_line: int) -> List[_Line]:
    lines: List[_Line] = []
    for offset, raw in enumerate(text.splitlines()):
        lineno = first_line + offset
        if raw.startswith("\ufeff") and offset == 0:
            raw = raw[1:]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent_text = raw[: len(raw) - len(raw.lstrip(" \t"))]
        if "\t" in indent_text:
            raise YamlError(lineno, "tabs are not allowed for indentation")
        content = _strip_comment(raw.strip())
        if content in ("---", "...") or content.startswith("--- "):
            raise YamlError(lineno, "document markers are not supported inside a document")
        lines.append((len(indent_text), content, lineno))
    return lines


def _find_key_colon(text: str) -> int:
    """Index of the ':' that ends a mapping key, or -1 when the text is not a 'key: value' entry."""
    if not text or text[0] in "{[":
        return -1
    i = 0
    if text[0] in "\"'":
        try:
            _, i = _parse_quoted(text, 0, 0)
        except YamlError:
            return -1
        if i < len(text) and text[i] == ":" and (i + 1 >= len(text) or text[i + 1] == " "):
            return i
        return -1
    while i < len(text):
        if text[i] == ":" and (i + 1 >= len(text) or text[i + 1] == " "):
            return i
        i += 1
    return -1


def _parse_key(text: str, colon: int, line: int) -> str:
    raw = text[:colon].strip()
    if not raw:
        raise YamlError(line, "empty mapping key")
    if raw[0] in "\"'":
        key, _ = _parse_quoted(raw, 0, line)
        return key
    if raw[0] in "&*!|>":
        raise YamlError(line, f"unsupported key syntax: {raw!r}")
    return raw


class _Parser:
    def __init__(self, lines: List[_Line]) -> None:
        self.lines = lines
        self.i = 0

    def parse(self) -> Any:
        if not self.lines:
            return None
        indent, text, lineno = self.lines[0]
        if indent != 0:
            raise YamlError(lineno, "top-level content must start at column 0")
        value = self._block(0)
        if self.i < len(self.lines):
            raise YamlError(self.lines[self.i][2], "unexpected indentation or trailing content")
        return value

    def _block(self, indent: int) -> Any:
        _, text, lineno = self.lines[self.i]
        if text == "-" or text.startswith("- "):
            return self._list(indent)
        if _find_key_colon(text) >= 0:
            return self._map(indent)
        raise YamlError(lineno, f"expected a 'key: value' entry or a '- ' list item, got {text!r}")

    def _child(self, parent_indent: int, allow_same_indent_list: bool) -> Any:
        """Value of a key whose inline part is empty."""
        if self.i >= len(self.lines):
            return None
        indent, text, _ = self.lines[self.i]
        if indent > parent_indent:
            return self._block(indent)
        if allow_same_indent_list and indent == parent_indent and (text == "-" or text.startswith("- ")):
            return self._list(indent)
        return None

    def _map(self, indent: int) -> dict:
        result: dict = {}
        while self.i < len(self.lines):
            cur_indent, text, lineno = self.lines[self.i]
            if cur_indent < indent:
                break
            if cur_indent > indent:
                raise YamlError(lineno, "unexpected indentation")
            if text == "-" or text.startswith("- "):
                break
            colon = _find_key_colon(text)
            if colon < 0:
                raise YamlError(lineno, f"expected 'key: value', got {text!r}")
            key = _parse_key(text, colon, lineno)
            if key in result:
                raise YamlError(lineno, f"duplicate key {key!r}")
            rest = text[colon + 1:].strip()
            self.i += 1
            if rest == "":
                result[key] = self._child(indent, allow_same_indent_list=True)
            else:
                result[key] = _Flow(rest, lineno).parse_all()
        return result

    def _list(self, indent: int) -> list:
        result: list = []
        while self.i < len(self.lines):
            cur_indent, text, lineno = self.lines[self.i]
            if cur_indent < indent:
                break
            if cur_indent > indent:
                raise YamlError(lineno, "unexpected indentation")
            if not (text == "-" or text.startswith("- ")):
                break
            after = text[1:]
            spaces = len(after) - len(after.lstrip(" "))
            item = after.strip()
            if item == "":
                self.i += 1
                result.append(self._child(indent, allow_same_indent_list=False))
                continue
            item_indent = indent + 1 + spaces
            if _find_key_colon(item) >= 0:
                # "- key: value" starts a mapping whose keys align with the text after the dash.
                self.lines[self.i] = (item_indent, item, lineno)
                result.append(self._map(item_indent))
            else:
                self.i += 1
                result.append(_Flow(item, lineno).parse_all())
        return result


def loads(text: str, first_line: int = 1) -> Any:
    """Parse a YAML-subset document. Returns None for an empty document."""
    return _Parser(_logical_lines(text, first_line)).parse()


def split_frontmatter(text: str) -> Tuple[Optional[dict], str, int]:
    """Split Markdown with optional YAML frontmatter.

    Returns (meta, body, body_first_line). meta is None when the text has no frontmatter block;
    an empty block gives {}. Raises YamlError for an unterminated block, a non-mapping block,
    or unsupported YAML (error line numbers refer to the whole file).
    """
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, 1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            block = "\n".join(lines[1:idx])
            meta = loads(block, first_line=2)
            if meta is None:
                meta = {}
            if not isinstance(meta, dict):
                raise YamlError(2, "frontmatter must be a mapping")
            body = "\n".join(lines[idx + 1:])
            return meta, body, idx + 2
    raise YamlError(1, "unterminated frontmatter block (no closing '---')")
