"""Stable row-and-seat labels for the event's numbered seat map."""

import re


def row_label(row_index: int) -> str:
    label = ""
    while row_index >= 0:
        row_index, remainder = divmod(row_index, 26)
        label = chr(65 + remainder) + label
        row_index -= 1
    return label


def seat_label(seat_index: int) -> str:
    row, column = divmod(seat_index, 10)
    return f"{row_label(row)}{column + 1}"


def seat_index(label: str) -> int | None:
    match = re.fullmatch(r"([A-Z]+)(10|[1-9])", label)
    if not match:
        return None
    row = 0
    for character in match.group(1):
        row = row * 26 + (ord(character) - 64)
    row -= 1
    return row * 10 + int(match.group(2)) - 1
