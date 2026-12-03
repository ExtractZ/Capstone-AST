# app/protocol

The MIC plate-preparation workflow, independent of hardware. Nothing here knows about motors, coordinates or G-code; `app/robot/` turns each step into Klipper macros.

- `steps.py`: the step types (`PickTips`, `Aspirate`, `Dispense`, `Mix`, `EjectTips`) and deck labware names.
- `run_config.py`: what the user sets for a run (drugs, base volume, mix cycles) and every volume derived from it.
- `mic_protocol.py`: builds the step list (LB → drug → serial dilution 12→2 → discard from column 2), checks it before any motion, and assigns tips.
- `virtual_plate.py`: runs a step list on a software model of the deck and reports volumes and concentrations per column.
- `tips.py`: which tip columns are still full in each rack.
- `run_controller.py` (to do): run state machine: setup → running → paused → done / interrupted.

Dry-run one plate:

```
python -m app.protocol        # 50 uL
python -m app.protocol 25     # another base volume
```

Placeholder values to replace once the hardware is fixed: labware capacities in `DeckCapacities` (move to `app/config/deck_layout.yaml`). Workflow choices still to confirm with the supervisor are `RunConfig` settings: `lb_single_tip_set`, `drug_load_transfers`, `mix_cycles`, `mix_volume_ul`.
