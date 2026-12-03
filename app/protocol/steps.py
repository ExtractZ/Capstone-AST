"""Hardware-independent liquid-handling steps.

A step says where liquid goes ("take 50 uL from A, dispense into B"), never
how the hardware does it. The robot layer (app/robot/) turns each step into
Klipper macros; nothing in this file knows about motors, coordinates or G-code.

The head has 8 channels on a 9 mm pitch, so one step always acts on a whole
plate column (rows A-H) or on all 8 lanes of a reservoir at once.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

# Deck labware names. Positions live in app/config/deck_layout.yaml.
PLATE = "plate"
LB_TROUGH = "lb_trough"
DRUG_RESERVOIR = "drug_reservoir"
LIQUID_WASTE = "liquid_waste"
TIP_WASTE = "tip_waste"

PLATE_COLUMNS = 12
ROWS = "ABCDEFGH"


@dataclass(frozen=True)
class Location:
    """A place the 8-channel head can reach.

    column is 1-12 for the plate. Troughs and reservoirs have no column:
    the 8 tips enter the trough, or the 8 lanes of the drug reservoir, together.
    """

    labware: str
    column: int | None = None

    def __post_init__(self) -> None:
        if self.labware == PLATE:
            if self.column is None or not 1 <= self.column <= PLATE_COLUMNS:
                raise ValueError(f"plate column must be 1-{PLATE_COLUMNS}, got {self.column}")
        elif self.column is not None:
            raise ValueError(f"{self.labware} has no columns")

    def __str__(self) -> str:
        return f"{self.labware}[{self.column}]" if self.column else self.labware


def plate(column: int) -> Location:
    return Location(PLATE, column)


@dataclass(frozen=True)
class PickTips:
    rack: str | None
    column: int | None


@dataclass(frozen=True)
class Aspirate:
    source: Location
    volume_ul: float


@dataclass(frozen=True)
class Dispense:
    dest: Location
    volume_ul: float


@dataclass(frozen=True)
class Mix:
    """Aspirate and dispense volume_ul in the same place, cycles times."""

    location: Location
    volume_ul: float
    cycles: int


@dataclass(frozen=True)
class EjectTips:
    pass


Step = Union[PickTips, Aspirate, Dispense, Mix, EjectTips]


def describe(step: Step) -> str:
    """One-line description for logs and the run screen."""
    if isinstance(step, PickTips):
        where = f" from {step.rack} column {step.column}" if step.rack else ""
        return f"Pick up tips{where}"
    if isinstance(step, Aspirate):
        return f"Aspirate {step.volume_ul:g} uL from {step.source}"
    if isinstance(step, Dispense):
        return f"Dispense {step.volume_ul:g} uL into {step.dest}"
    if isinstance(step, Mix):
        return f"Mix {step.volume_ul:g} uL x{step.cycles} in {step.location}"
    return "Eject tips"
