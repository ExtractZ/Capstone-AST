"""Run settings chosen by the user, and the volumes derived from them (SW-01 to SW-03)."""

from __future__ import annotations

from dataclasses import dataclass

from .steps import ROWS

MAX_DRUGS = 4


@dataclass(frozen=True)
class RunConfig:
    """Settings for one plate-preparation run.

    Only these values are set by the user. Every other volume is derived from
    volume_ul so the twofold dilution cannot be broken by a bad setting.

    drugs: names shown on screen and in the run log, 1 to 4 of them.
    row_pairs: which drug goes in each row pair (A-B, C-D, E-F, G-H), as
        indexes into drugs. Defaults to repeating the drugs in order, so no
        row is left empty when there are fewer than 4 drugs.
    """

    drugs: tuple[str, ...] = ("Drug 1", "Drug 2", "Drug 3", "Drug 4")
    volume_ul: float = 50.0
    mix_cycles: int = 3
    mix_volume_ul: float | None = None
    top_concentration_ug_ml: float | None = None
    row_pairs: tuple[int, int, int, int] | None = None

    # Workflow choices still to confirm with the supervisor (see the SW
    # requirements doc, section 7). They are settings so changing them
    # does not change the code.
    lb_single_tip_set: bool = True
    drug_load_transfers: int = 2

    def __post_init__(self) -> None:
        if not 1 <= len(self.drugs) <= MAX_DRUGS:
            raise ValueError(f"number of drugs must be 1-{MAX_DRUGS}, got {len(self.drugs)}")
        if self.volume_ul <= 0:
            raise ValueError("volume_ul must be positive")
        if self.mix_cycles < 0:
            raise ValueError("mix_cycles cannot be negative")
        if self.mix_volume_ul is not None and self.mix_volume_ul <= 0:
            raise ValueError("mix_volume_ul must be positive")
        if self.drug_load_transfers < 1:
            raise ValueError("drug_load_transfers must be at least 1")
        if self.row_pairs is not None:
            if len(self.row_pairs) != 4:
                raise ValueError("row_pairs needs exactly 4 entries")
            if any(not 0 <= i < len(self.drugs) for i in self.row_pairs):
                raise ValueError("row_pairs refers to a drug that does not exist")

    # Derived volumes (SW-03)

    @property
    def lb_ul(self) -> float:
        return self.volume_ul

    @property
    def drug_load_ul(self) -> float:
        return 2 * self.volume_ul

    @property
    def transfer_ul(self) -> float:
        return self.volume_ul

    @property
    def discard_ul(self) -> float:
        return self.volume_ul

    @property
    def mix_ul(self) -> float:
        return self.mix_volume_ul if self.mix_volume_ul is not None else self.volume_ul

    # Row assignment (SW-02)

    def drug_for_rows(self) -> dict[str, str]:
        """Map each plate row (A-H) to the drug loaded in its reservoir lane."""
        pairs = self.row_pairs or tuple(i % len(self.drugs) for i in range(4))
        return {row: self.drugs[pairs[i // 2]] for i, row in enumerate(ROWS)}

    def column_concentrations(self) -> dict[int, float] | None:
        """Final drug concentration per column after the user adds cells.

        Column 12 ends at top_concentration_ug_ml and each column to the left
        is half of the one before; column 1 is the growth control (0).
        Used only to label the run log, never to drive the robot.
        """
        if self.top_concentration_ug_ml is None:
            return None
        concentrations = {1: 0.0}
        for column in range(2, 13):
            concentrations[column] = self.top_concentration_ug_ml / 2 ** (12 - column)
        return concentrations
