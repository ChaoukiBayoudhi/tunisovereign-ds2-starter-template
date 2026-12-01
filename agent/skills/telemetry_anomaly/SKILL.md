---
name: telemetry-anomaly
description: Classify one sensor reading (soil moisture, temperature, water flow) as LOW, MEDIUM or CRITICAL using fixed thresholds.
---

# TelemetryAnomalySkill

Code: `agent/skills/tunisovereign_skills.py` — second node of the agent (`telemetry_anomaly`).

## When to use
To decide how urgent a reading is before asking the MCP server for an allocation.

## Input
`execute(moisture_pct: float, temp_c: float, flow_l_min: float)`

## Output (dict)
| Key | Meaning |
|---|---|
| `skill` | `"TelemetryAnomalySkill"` |
| `is_anomaly` | True if at least one threshold is crossed |
| `severity` | `LOW`, `MEDIUM` or `CRITICAL` |
| `anomaly_confidence` | Heuristic score 0.05–0.99 (not a probability) |
| `diagnosis` | Text such as `Detected: low soil moisture, high temperature` |

## Rules
- Anomaly if moisture < 35 %, temperature > 35 °C, or flow > 175 L/min.
- `CRITICAL` if moisture < 30 % or flow > 190 L/min; otherwise `MEDIUM` when anomalous; else `LOW`.
- `TypeError` for non-numeric values, `ValueError` for non-finite values, moisture outside 0–100, or negative flow.

## Limitations
Fixed thresholds only. The IsolationForest model lives in `backend/tunisovereign_core/ml_anomaly.py`.
