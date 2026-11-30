import pytest

from agent.skills.tunisovereign_skills import (
    DarjaDialectParserSkill,
    TelemetryAnomalySkill,
    ZKContractSettlementSkill,
)


def test_darja_parser_detects_routine_request_and_default_governorate():
    result = DarjaDialectParserSkill().execute("Nheb naaref etat mta3 el ma")

    assert result["skill"] == "DarjaDialectParserSkill"
    assert result["governorate"] == "Kasserine"
    assert result["intent_type"] == "ROUTINE_STATUS_QUERY"
    assert result["requested_units"] == 1800.0
    assert result["detected_dialect"] == "ar-TN (Tunisian Darja)"


def test_darja_parser_detects_urgent_request_and_governorate():
    result = DarjaDialectParserSkill().execute(
        "Ya khouya fi Sidi Bouzid el sonda habtet, urgent!"
    )

    assert result["governorate"] == "Sidi_Bouzid"
    assert result["intent_type"] == "URGENT_QUOTA_AND_ANOMALY_CHECK"
    assert result["requested_units"] == 3200.0


def test_darja_parser_does_not_match_urgent_keyword_inside_another_word():
    result = DarjaDialectParserSkill().execute(
        "The word aksomething is not a water emergency"
    )

    assert result["intent_type"] == "ROUTINE_STATUS_QUERY"


def test_darja_parser_limits_raw_excerpt_to_120_characters():
    result = DarjaDialectParserSkill().execute("x" * 150)

    assert len(result["raw_excerpt"]) == 120


def test_darja_parser_rejects_non_string_input():
    with pytest.raises(TypeError, match="raw_darja_text"):
        DarjaDialectParserSkill().execute(None)


def test_telemetry_skill_classifies_normal_measurement():
    result = TelemetryAnomalySkill().execute(
        moisture_pct=58.0, temp_c=27.0, flow_l_min=120.0
    )

    assert result["is_anomaly"] is False
    assert result["severity"] == "LOW"
    assert result["diagnosis"] == "Normal operating envelope"
    assert result["anomaly_confidence"] == 0.05


@pytest.mark.parametrize(
    ("measurement", "expected_severity", "diagnosis_fragment"),
    [
        (
            {"moisture_pct": 32.0, "temp_c": 28.0, "flow_l_min": 120.0},
            "MEDIUM",
            "low soil moisture",
        ),
        (
            {"moisture_pct": 55.0, "temp_c": 38.0, "flow_l_min": 120.0},
            "MEDIUM",
            "high temperature",
        ),
        (
            {"moisture_pct": 55.0, "temp_c": 28.0, "flow_l_min": 180.0},
            "MEDIUM",
            "abnormally high water flow",
        ),
        (
            {"moisture_pct": 25.0, "temp_c": 28.0, "flow_l_min": 120.0},
            "CRITICAL",
            "low soil moisture",
        ),
        (
            {"moisture_pct": 55.0, "temp_c": 28.0, "flow_l_min": 200.0},
            "CRITICAL",
            "abnormally high water flow",
        ),
    ],
)
def test_telemetry_skill_detects_each_anomaly_signal(
    measurement, expected_severity, diagnosis_fragment
):
    result = TelemetryAnomalySkill().execute(**measurement)

    assert result["is_anomaly"] is True
    assert result["severity"] == expected_severity
    assert diagnosis_fragment in result["diagnosis"]
    assert result["anomaly_confidence"] > 0.05


@pytest.mark.parametrize(
    "measurement",
    [
        {"moisture_pct": 101.0, "temp_c": 25.0, "flow_l_min": 100.0},
        {"moisture_pct": 50.0, "temp_c": 25.0, "flow_l_min": -1.0},
        {"moisture_pct": float("nan"), "temp_c": 25.0, "flow_l_min": 100.0},
        {"moisture_pct": 50.0, "temp_c": float("inf"), "flow_l_min": 100.0},
    ],
)
def test_telemetry_skill_rejects_invalid_measurements(measurement):
    with pytest.raises(ValueError):
        TelemetryAnomalySkill().execute(**measurement)


def test_zk_skill_creates_reproducible_commitment_for_valid_quota():
    skill = ZKContractSettlementSkill()
    arguments = {
        "node_code": "KAS-SBEITLA-PLOT-04",
        "governorate": "Kasserine",
        "approved_units": 3200.0,
        "max_quota": 4200.0,
        "thread_id": "ds2-test-001",
    }

    first = skill.execute(**arguments)
    second = skill.execute(**arguments)

    assert first == second
    assert first["skill"] == "ZKContractSettlementSkill"
    assert first["zk_commitment_hash"].startswith("0x")
    assert len(first["zk_commitment_hash"]) == 66
    assert first["public_inputs"]["quota_compliance_verified"] is True


def test_zk_skill_changes_transaction_reference_for_another_thread():
    skill = ZKContractSettlementSkill()
    common = {
        "node_code": "KAS-SBEITLA-PLOT-04",
        "governorate": "Kasserine",
        "approved_units": 3200.0,
        "max_quota": 4200.0,
    }

    first = skill.execute(**common, thread_id="thread-1")
    second = skill.execute(**common, thread_id="thread-2")

    assert first["zk_commitment_hash"] == second["zk_commitment_hash"]
    assert first["tx_hash"] != second["tx_hash"]


@pytest.mark.parametrize(
    ("approved_units", "max_quota"),
    [(4201.0, 4200.0), (-1.0, 4200.0), (100.0, 0.0)],
)
def test_zk_skill_rejects_invalid_quota(approved_units, max_quota):
    with pytest.raises(ValueError):
        ZKContractSettlementSkill().execute(
            node_code="KAS-SBEITLA-PLOT-04",
            governorate="Kasserine",
            approved_units=approved_units,
            max_quota=max_quota,
            thread_id="ds2-test-002",
        )


def test_zk_skill_rejects_non_finite_and_boolean_quota_values():
    skill = ZKContractSettlementSkill()
    common = {
        "node_code": "KAS-SBEITLA-PLOT-04",
        "governorate": "Kasserine",
        "max_quota": 4200.0,
        "thread_id": "ds2-test-003",
    }

    with pytest.raises(TypeError):
        skill.execute(**common, approved_units=True)
    with pytest.raises(ValueError):
        skill.execute(**common, approved_units=float("nan"))
