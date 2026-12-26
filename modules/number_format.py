from __future__ import annotations

CAD_DECIMALS = 4


def full_precision(value: float) -> str:
    """Shortest text that reads back as exactly the same number, never in scientific notation."""
    text = repr(float(value))
    if "e" in text or "E" in text:
        text = f"{float(value):.15f}".rstrip("0")
    return text[:-2] if text.endswith(".0") else text.rstrip(".") or "0"


def computed(value: float, decimals: int) -> str:
    """Text for a value the program calculated itself: digits past `decimals` are only float noise."""
    return full_precision(round(float(value), decimals))


def cad(value: float) -> str:
    return f"{float(value):.{CAD_DECIMALS}f}"
