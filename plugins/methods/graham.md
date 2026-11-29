---
id: graham
version: 1.0.0
name: Graham number check
description: Compare the price with the Graham number and weigh the margin of safety (defensive-investor screen).
applies_to_agents: [valuation]
asset_types: [stock]
required_features: [graham_number]
---
Method: Graham number (defensive-investor screen)
1. Read graham_number.graham_number, graham_number.margin_of_safety_pct and graham_number.graham_label from the pre-computed features. Do not recompute them.
2. graham_label = below_graham with margin_of_safety_pct above +20 is strong support for "cheap"; above_graham with margin_of_safety_pct below −50 is strong support for "expensive". In between, treat it as one input among the multiples and dcf_sanity.
3. If graham_label = n/a (losses or no book value), say that the screen does not apply; do not change the score for it.
4. Add one key point quoting graham_number and margin_of_safety_pct, and put graham_number into extras.graham_fair_value.
