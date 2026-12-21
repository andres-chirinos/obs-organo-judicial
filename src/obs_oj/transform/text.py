"""Global text hygiene, Unicode NFC normalization, HTML/IPI/formula sanitization, and parsers."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from bs4 import BeautifulSoup

# Zero-width / BOM (U+200B..U+200D, U+FEFF), BiDi controls (U+202A..U+202E, U+2066..U+2069),
# and Unicode Tags (U+E0000..U+E007F) rejected by odkn.domain.security.scan_ipi.
_IPI_CHAR_RE = re.compile(r"[\u200b-\u200d\ufeff\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")
_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_PURE_NEGATIVE_NUMBER_RE = re.compile(r"^-[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?$")
_SPANISH_DOT_THOUSANDS_RE = re.compile(r"^\d{1,3}(\.\d{3})+$")

# Known spam tokens from compromised WP pages/chrome (must NEVER appear in data/processed/).
SPAM_TOKENS: tuple[str, ...] = (
    "fontane",
    "aviamasters",
    "kmspico",
    "viperwin",
    "monster-win",
    "casino",
)
SPAM_REGEX = re.compile(
    r"fontane|aviamasters|kmspico|viperwin|monster-win|casino",
    re.IGNORECASE,
)


def strip_accents(text: str) -> str:
    """Return lowercase ASCII-folded version of text for accent-insensitive lookups."""
    nfkd = unicodedata.normalize("NFKD", text)
    folded = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(folded.lower().split())


def is_formula_prefix(text: str) -> bool:
    """Mirror odkn.domain.crosswalk_rules.is_formula_cell semantics."""
    if not text:
        return False
    first = text[0]
    if first in ("=", "+", "@", "\t", "\r"):
        return True
    if first == "-" and not _PURE_NEGATIVE_NUMBER_RE.match(text):
        return True
    return False


def _strip_html_comments_until_converged(text: str) -> tuple[str, int]:
    """Repeatedly remove HTML comments until no comment delimiters can reassemble."""
    total = 0
    while True:
        text, count = _HTML_COMMENT_RE.subn(" ", text)
        if count == 0:
            break
        total += count
    return text, total


def clean_text_with_stats(
    value: Any,
    *,
    strip_html: bool = False,
    prevent_formula: bool = True,
    collapse_whitespace: bool = True,
) -> tuple[str, int, int]:
    """Sanitize a text value and return (cleaned_text, ipi_chars_stripped, formula_sanitized)."""
    if value is None:
        return "", 0, 0
    text = str(value)
    if not text:
        return "", 0, 0

    # 1. Strip NUL bytes and invisible IPI characters BEFORE comment stripping so split
    #    delimiters like '<\u200b!-- ... -->' cannot evade comment removal and reassemble later.
    text = text.replace("\x00", "")
    text, ipi_count = _IPI_CHAR_RE.subn("", text)

    # 2. Strip HTML comments until convergence (blocks nested '<!<!--x-->-- ... -->').
    text, comment_count = _strip_html_comments_until_converged(text)

    # 3. Optionally strip HTML tags & unescape entities, then re-strip NUL, IPI & comments.
    if strip_html and ("<" in text or "&" in text):
        text = BeautifulSoup(text, "lxml").get_text(" ", strip=True)
        text = text.replace("\x00", "")
        text, extra_ipi = _IPI_CHAR_RE.subn("", text)
        ipi_count += extra_ipi
        text, extra_comments = _strip_html_comments_until_converged(text)
        comment_count += extra_comments

    # 4. Unicode NFC normalization, then final NUL + IPI + HTML-comment convergence pass.
    text = unicodedata.normalize("NFC", text).replace("\x00", "")
    text, post_ipi = _IPI_CHAR_RE.subn("", text)
    ipi_count += post_ipi
    text, post_comments = _strip_html_comments_until_converged(text)
    comment_count += post_comments
    ipi_total = ipi_count + comment_count

    # 5. Normalize non-breaking spaces and whitespace into single-line LF-safe text.
    text = text.replace("\xa0", " ")
    if collapse_whitespace:
        text = " ".join(text.split())
    else:
        text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ").strip()

    # 6. Neutralize spreadsheet formula triggers (=, +, @, non-numeric -).
    formula_sanitized = 0
    if prevent_formula and is_formula_prefix(text):
        formula_sanitized = 1
        if text.startswith("-"):
            # Replace leading ASCII hyphen with en-dash (or strip if followed by whitespace)
            rest = text.lstrip("-").lstrip()
            text = f"– {rest}" if rest else "–"
        else:
            text = text.lstrip("=+@\t\r").lstrip()
            if is_formula_prefix(text):
                text = f"– {text.lstrip('-').lstrip()}"

    return text, ipi_total, formula_sanitized


def clean_text(
    value: Any,
    *,
    strip_html: bool = False,
    prevent_formula: bool = True,
    collapse_whitespace: bool = True,
) -> str:
    """Clean a string value (NFC, no HTML/IPI/formula triggers, single-line whitespace)."""
    cleaned, _, _ = clean_text_with_stats(
        value,
        strip_html=strip_html,
        prevent_formula=prevent_formula,
        collapse_whitespace=collapse_whitespace,
    )
    return cleaned


def parse_spanish_int(value: Any) -> tuple[int, bool]:
    """Parse an integer or Spanish dot-thousands string (e.g. '1.178' -> (1178, True)).

    Returns (parsed_int, was_dot_thousands_repaired).
    Raises ValueError if the value cannot be parsed as an exact integer.
    """
    if isinstance(value, bool):
        raise ValueError(f"Boolean is not a valid count: {value!r}")
    if isinstance(value, int):
        return value, False
    if isinstance(value, float):
        if value.is_integer():
            return int(value), False
        raise ValueError(f"Non-integer float count requires explicit repair: {value!r}")
    if value is None:
        return 0, False

    raw = clean_text(value, prevent_formula=False)
    if raw == "":
        return 0, False
    if _SPANISH_DOT_THOUSANDS_RE.fullmatch(raw):
        return int(raw.replace(".", "")), True
    # Comma thousands like '1,234'
    if re.fullmatch(r"\d{1,3}(,\d{3})+", raw):
        return int(raw.replace(",", "")), True
    if re.fullmatch(r"-?\d+", raw):
        return int(raw), False
    raise ValueError(f"Cannot parse integer from {value!r}")


def find_spam_tokens(text: str) -> list[str]:
    """Return any known spam tokens present in text (case-insensitive)."""
    return sorted({m.group(0).lower() for m in SPAM_REGEX.finditer(text)})
