"""Dry-run one plate on the virtual deck: python -m app.protocol [volume_ul]"""

import sys

from . import RunConfig, TipRackState, loading_summary, plan_run
from .steps import describe

volume = float(sys.argv[1]) if len(sys.argv) > 1 else 50.0
config = RunConfig(volume_ul=volume, top_concentration_ug_ml=128)
plan = plan_run(config, TipRackState())

for number, step in enumerate(plan.steps, 1):
    print(f"{number:3}  {describe(step)}")

print()
if not plan.ok:
    print("Run blocked:")
    for problem in plan.problems:
        print(f"  - {problem}")
    sys.exit(1)

print(f"{len(plan.steps)} steps")
for item, amount in loading_summary(plan.needs).items():
    print(f"{item}: {amount}")
print()
final = config.column_concentrations()
print("Column  Volume (uL)  Relative to 2x stock  After cells (ug/mL)")
for column, well in plan.deck.columns.items():
    print(f"{column:6}  {well.volume_ul:11g}  {well.concentration:20.6g}  {final[column]:g}")
