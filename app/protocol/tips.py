"""Tip rack tracking (SW-10).

The 8-channel head always takes a whole column of 8 tips, so the state of a
rack is which of its 12 columns are still full.
"""

from __future__ import annotations

from dataclasses import dataclass, field

RACK_COLUMNS = 12
DEFAULT_RACKS = ("tips_1", "tips_2")


class OutOfTips(Exception):
    pass


@dataclass
class TipRackState:
    """Full columns left in each rack, in the order they will be used."""

    full_columns: dict[str, list[int]] = field(
        default_factory=lambda: {rack: list(range(1, RACK_COLUMNS + 1)) for rack in DEFAULT_RACKS}
    )

    @property
    def available(self) -> int:
        return sum(len(columns) for columns in self.full_columns.values())

    def take(self) -> tuple[str, int]:
        """Use the next full column, rack by rack, left to right."""
        for rack, columns in self.full_columns.items():
            if columns:
                return rack, columns.pop(0)
        raise OutOfTips("no full tip columns left")

    def refill(self, rack: str) -> None:
        """Mark a rack as full again, after the user confirms it on screen."""
        if rack not in self.full_columns:
            raise KeyError(f"unknown rack {rack!r}")
        self.full_columns[rack] = list(range(1, RACK_COLUMNS + 1))

    def copy(self) -> TipRackState:
        return TipRackState({rack: list(columns) for rack, columns in self.full_columns.items()})

    def to_dict(self) -> dict[str, list[int]]:
        return {rack: list(columns) for rack, columns in self.full_columns.items()}

    @classmethod
    def from_dict(cls, data: dict[str, list[int]]) -> TipRackState:
        return cls({rack: list(columns) for rack, columns in data.items()})
