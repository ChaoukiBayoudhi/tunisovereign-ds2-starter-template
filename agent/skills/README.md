# Member 3 — Agent Skills

This directory contains the three modular skills assigned to Member 3.

## Skills

### 1. DarjaDialectParserSkill

Converts a Tunisian Darja / Arabizi / French request into a structured intent:
- detected governorate (or the supplied default);
- routine or urgent intent;
- requested units;
- a short raw-text excerpt.

The current implementation uses a small deterministic keyword/rule set. It is a baseline parser, not a trained NLP model.

### 2. TelemetryAnomalySkill

Evaluates soil moisture, temperature, and water-flow measurements using the project's initial rule thresholds:
- soil moisture below 35%;
- temperature above 35 °C;
- water flow above 175 L/min.

It returns an anomaly flag, severity, heuristic score, and diagnosis. The score is **not a calibrated probability** and this skill is not the IsolationForest engine in `backend/tunisovereign_core/ml_anomaly.py`.

### 3. ZKContractSettlementSkill

Creates deterministic SHA-256 commitment and transaction-reference hashes after validating quota bounds. This is a project simulation/helper, **not a cryptographic zero-knowledge proof and not an on-chain transaction**. The actual Web3/contract interaction is handled separately by the workflow's contract client.

## Run unit tests

From the repository root:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -v agent/skills/tests/test_tunisovereign_skills.py
```

The GitHub Actions workflow at `.github/workflows/skills-tests.yml` runs this focused test suite on the Member 3 branch and relevant pull requests.

## Compatibility

The skills preserve their existing class names, `execute()` method signatures, and output keys so the LangGraph nodes can continue consuming them.
