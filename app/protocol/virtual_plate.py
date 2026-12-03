"""Software model of the deck that executes a step list without hardware.

It tracks the liquid volume and the relative drug concentration in every
plate column, what is used from each reservoir, and what is in the tips.
Running a step list through it shows whether the plan is physically possible
(no empty aspirations, no overflowing wells) and what the finished plate
looks like, so the protocol can be tested before the robot exists.

Assumptions:
- All 8 rows of a column behave the same; rows differ only in which drug they
  hold, so concentrations are tracked per column, relative to the 2x stock.
- Liquid mixes completely on dispense.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .steps import (
    DRUG_RESERVOIR,
    LB_TROUGH,
    LIQUID_WASTE,
    PLATE,
    PLATE_COLUMNS,
    Aspirate,
    Dispense,
    EjectTips,
    Location,
    Mix,
    PickTips,
    Step,
    describe,
)

CHANNELS = 8
TOLERANCE_UL = 1e-6

# Relative concentration of each source: 1.0 = the 2x drug stock.
SOURCE_CONCENTRATION = {LB_TROUGH: 0.0, DRUG_RESERVOIR: 1.0}


@dataclass(frozen=True)
class DeckCapacities:
    """Labware limits. Placeholder values until the labware part numbers are
    fixed; they will come from app/config/deck_layout.yaml."""

    tip_max_ul: float = 200.0
    well_max_ul: float = 300.0
    lb_trough_ul: float = 20_000.0
    lb_dead_ul: float = 1_000.0
    drug_lane_ul: float = 1_000.0
    drug_lane_dead_ul: float = 50.0
    liquid_waste_ul: float = 10_000.0


class SimulationError(Exception):
    def __init__(self, step_index: int, step: Step, message: str) -> None:
        super().__init__(f"step {step_index + 1} ({describe(step)}): {message}")
        self.step_index = step_index
        self.step = step


@dataclass
class Column:
    volume_ul: float = 0.0
    concentration: float = 0.0


@dataclass
class VirtualDeck:
    capacities: DeckCapacities = field(default_factory=DeckCapacities)
    columns: dict[int, Column] = field(
        default_factory=lambda: {c: Column() for c in range(1, PLATE_COLUMNS + 1)}
    )
    lb_used_ul: float = 0.0
    drug_used_per_lane_ul: float = 0.0
    waste_ul: float = 0.0
    tips_used: int = 0

    has_tips: bool = False
    tip_volume_ul: float = 0.0
    tip_concentration: float = 0.0
    tip_touched_drug: bool = False
    drug_reached_column_1: bool = False

    def run(self, steps: list[Step]) -> VirtualDeck:
        for index, step in enumerate(steps):
            try:
                self.apply(step)
            except ValueError as exc:
                raise SimulationError(index, step, str(exc)) from None
        return self

    def apply(self, step: Step) -> None:
        if isinstance(step, PickTips):
            if self.has_tips:
                raise ValueError("tips are already on the head")
            self.has_tips = True
            self.tips_used += 1
            self.tip_volume_ul = 0.0
            self.tip_concentration = 0.0
            self.tip_touched_drug = False
        elif isinstance(step, EjectTips):
            if not self.has_tips:
                raise ValueError("no tips to eject")
            if self.tip_volume_ul > TOLERANCE_UL:
                raise ValueError(f"ejecting tips that still hold {self.tip_volume_ul:g} uL")
            self.has_tips = False
        elif isinstance(step, Aspirate):
            self._require_tips()
            concentration = self._take(step.source, step.volume_ul)
            new_volume = self.tip_volume_ul + step.volume_ul
            if new_volume > self.capacities.tip_max_ul + TOLERANCE_UL:
                raise ValueError(f"tip would hold {new_volume:g} uL, max {self.capacities.tip_max_ul:g}")
            self.tip_concentration = (
                self.tip_concentration * self.tip_volume_ul + concentration * step.volume_ul
            ) / new_volume
            self.tip_volume_ul = new_volume
            if concentration > 0:
                self.tip_touched_drug = True
        elif isinstance(step, Dispense):
            self._require_tips()
            if step.volume_ul > self.tip_volume_ul + TOLERANCE_UL:
                raise ValueError(f"tip holds only {self.tip_volume_ul:g} uL")
            self._put(step.dest, step.volume_ul, self.tip_concentration)
            self.tip_volume_ul -= step.volume_ul
        elif isinstance(step, Mix):
            self._require_tips()
            if step.location.labware != PLATE:
                raise ValueError("mixing is only done in plate wells")
            column = self.columns[step.location.column]
            if step.volume_ul > column.volume_ul + TOLERANCE_UL:
                raise ValueError(f"mix volume {step.volume_ul:g} uL exceeds the {column.volume_ul:g} uL in the well")
            if step.volume_ul + self.tip_volume_ul > self.capacities.tip_max_ul + TOLERANCE_UL:
                raise ValueError("mix volume does not fit in the tip")
            if column.concentration > 0:
                self.tip_touched_drug = True
        else:
            raise ValueError(f"unknown step type {type(step).__name__}")

    def _require_tips(self) -> None:
        if not self.has_tips:
            raise ValueError("no tips on the head")

    def _take(self, source: Location, volume_ul: float) -> float:
        if volume_ul <= 0:
            raise ValueError("volume must be positive")
        if source.labware == PLATE:
            column = self.columns[source.column]
            if volume_ul > column.volume_ul + TOLERANCE_UL:
                raise ValueError(f"column {source.column} holds only {column.volume_ul:g} uL")
            column.volume_ul -= volume_ul
            return column.concentration
        if source.labware == LB_TROUGH:
            self.lb_used_ul += CHANNELS * volume_ul
            return SOURCE_CONCENTRATION[LB_TROUGH]
        if source.labware == DRUG_RESERVOIR:
            self.drug_used_per_lane_ul += volume_ul
            return SOURCE_CONCENTRATION[DRUG_RESERVOIR]
        raise ValueError(f"cannot aspirate from {source}")

    def _put(self, dest: Location, volume_ul: float, concentration: float) -> None:
        if volume_ul <= 0:
            raise ValueError("volume must be positive")
        if dest.labware == PLATE:
            column = self.columns[dest.column]
            new_volume = column.volume_ul + volume_ul
            if new_volume > self.capacities.well_max_ul + TOLERANCE_UL:
                raise ValueError(f"column {dest.column} would overflow ({new_volume:g} uL)")
            column.concentration = (
                column.concentration * column.volume_ul + concentration * volume_ul
            ) / new_volume
            column.volume_ul = new_volume
            if dest.column == 1 and self.tip_touched_drug:
                self.drug_reached_column_1 = True
        elif dest.labware == LIQUID_WASTE:
            self.waste_ul += CHANNELS * volume_ul
        else:
            raise ValueError(f"cannot dispense into {dest}")
