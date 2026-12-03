"""MIC plate preparation: build the step list and check it before any motion.

Workflow (team requirements FR-07 to FR-09, lab MICs-workflow part A):
1. LB into columns 1-11 of all rows. Column 12 stays empty.
2. 2x drug stock into column 12 from the 8-lane drug reservoir.
3. Twofold serial dilution from column 12 down to column 2: transfer,
   mix, new tips every time.
4. Remove the extra volume from column 2 to the liquid waste, so column 1
   stays as the growth control.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .run_config import RunConfig
from .steps import (
    DRUG_RESERVOIR,
    LB_TROUGH,
    LIQUID_WASTE,
    Aspirate,
    Dispense,
    EjectTips,
    Location,
    Mix,
    PickTips,
    Step,
    plate,
)
from .tips import TipRackState
from .virtual_plate import CHANNELS, DeckCapacities, SimulationError, VirtualDeck

LB_COLUMNS = range(1, 12)
DRUG_COLUMN = 12
LAST_DILUTION_COLUMN = 2


def build_plate_prep(config: RunConfig) -> list[Step]:
    """Return the steps for one plate. Tip positions are left unassigned
    (PickTips(None, None)); plan_run fills them from the tip racks."""
    steps: list[Step] = []
    new_tips = PickTips(None, None)

    # 1. LB into columns 1-11
    for column in LB_COLUMNS:
        if column == LB_COLUMNS[0] or not config.lb_single_tip_set:
            steps.append(new_tips)
        steps += [Aspirate(Location(LB_TROUGH), config.lb_ul), Dispense(plate(column), config.lb_ul)]
        if column == LB_COLUMNS[-1] or not config.lb_single_tip_set:
            steps.append(EjectTips())

    # 2. Drug into column 12
    per_transfer = config.drug_load_ul / config.drug_load_transfers
    steps.append(new_tips)
    for _ in range(config.drug_load_transfers):
        steps += [Aspirate(Location(DRUG_RESERVOIR), per_transfer), Dispense(plate(DRUG_COLUMN), per_transfer)]
    steps.append(EjectTips())

    # 3. Serial dilution 12 -> 2, and 4. discard from column 2
    for source in range(DRUG_COLUMN, LAST_DILUTION_COLUMN, -1):
        dest = source - 1
        steps += [
            new_tips,
            Aspirate(plate(source), config.transfer_ul),
            Dispense(plate(dest), config.transfer_ul),
        ]
        if config.mix_cycles:
            steps.append(Mix(plate(dest), config.mix_ul, config.mix_cycles))
        if dest == LAST_DILUTION_COLUMN:
            steps += [Aspirate(plate(dest), config.discard_ul), Dispense(Location(LIQUID_WASTE), config.discard_ul)]
        steps.append(EjectTips())

    return steps


@dataclass
class LoadingNeeds:
    """What the user must load on the deck for this run (deck checklist)."""

    lb_ul: float
    drug_per_lane_ul: float
    tip_columns: int
    waste_ul: float


@dataclass
class RunPlan:
    steps: list[Step]
    needs: LoadingNeeds | None
    problems: list[str] = field(default_factory=list)
    deck: VirtualDeck | None = None

    @property
    def ok(self) -> bool:
        return not self.problems


def validate(
    steps: list[Step],
    tips_available: int,
    capacities: DeckCapacities | None = None,
) -> RunPlan:
    """Dry-run the steps on the virtual deck and list every reason the run
    must not start (SW-04, SW-09). An empty problems list means it may start."""
    capacities = capacities or DeckCapacities()
    problems: list[str] = []
    deck = VirtualDeck(capacities)
    try:
        deck.run(steps)
    except SimulationError as exc:
        return RunPlan(steps, None, [str(exc)], deck)

    needs = LoadingNeeds(
        lb_ul=deck.lb_used_ul,
        drug_per_lane_ul=deck.drug_used_per_lane_ul,
        tip_columns=deck.tips_used,
        waste_ul=deck.waste_ul,
    )
    if deck.has_tips:
        problems.append("the run ends with tips still on the head")
    if needs.tip_columns > tips_available:
        problems.append(f"needs {needs.tip_columns} tip columns, only {tips_available} loaded")
    if needs.lb_ul + capacities.lb_dead_ul > capacities.lb_trough_ul:
        problems.append(f"needs {needs.lb_ul / 1000:g} mL of LB, more than the trough holds")
    if needs.drug_per_lane_ul + capacities.drug_lane_dead_ul > capacities.drug_lane_ul:
        problems.append(f"needs {needs.drug_per_lane_ul:g} uL per drug lane, more than a lane holds")
    if needs.waste_ul > capacities.liquid_waste_ul:
        problems.append("liquid waste would overflow")
    if deck.drug_reached_column_1:
        problems.append("drug would reach column 1 (growth control)")
    return RunPlan(steps, needs, problems, deck)


def plan_run(
    config: RunConfig,
    tip_state: TipRackState,
    capacities: DeckCapacities | None = None,
) -> RunPlan:
    """Build, check and assign tips for a plate run. tip_state is not changed;
    the caller commits the used tips only after the run actually starts."""
    plan = validate(build_plate_prep(config), tip_state.available, capacities)
    if not plan.ok:
        return plan

    tips = tip_state.copy()
    assigned: list[Step] = []
    for step in plan.steps:
        if isinstance(step, PickTips):
            rack, column = tips.take()
            step = PickTips(rack, column)
        assigned.append(step)
    plan.steps = assigned
    return plan


def loading_summary(needs: LoadingNeeds) -> dict[str, str]:
    """Human-readable amounts for the deck checklist screen."""
    return {
        "LB trough": f"{needs.lb_ul / 1000:g} mL (plus dead volume)",
        "Drug reservoir": f"{needs.drug_per_lane_ul:g} uL per lane (plus dead volume)",
        "Tips": f"{needs.tip_columns} columns of {CHANNELS}",
    }
