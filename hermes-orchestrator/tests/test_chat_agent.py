from src.agents.chat_agent import build_hermes_reply


SNAPSHOT = {
    "requested_subsystem": "NE",
    "horizon": "1h",
    "observation_count": 15312,
    "complete_count": 15278,
    "incomplete_count": 34,
    "missing_components": 562,
    "negative_components": 13,
    "first_timestamp": "2025-01-01 00:00:00",
    "last_timestamp": "2026-09-30 23:00:00",
    "latest_timestamp": "2026-09-30 23:00:00",
    "latest_value_mwmed": 19025.623,
    "latest_quality_status": "complete",
    "source_time_basis": "unconfirmed",
    "forecast_count": 0,
    "ramp_event_count": 0,
    "pending_recommendation_count": 0,
}


def test_forecast_question_does_not_claim_models_when_forecast_table_is_empty():
    answer = build_hermes_reply("Quais são as previsões do modelo?", SNAPSHOT)

    assert "não há previsões" in answer.lower()
    assert "15.312" in answer
    assert "PatchTST operacional" not in answer


def test_ramp_question_discloses_unclassified_events_and_missing_threshold():
    answer = build_hermes_reply("Há alguma rampa ativa?", SNAPSHOT)

    assert "não há eventos de rampa classificados" in answer.lower()
    assert "limiar" in answer.lower()
    assert "não posso afirmar" in answer.lower()


def test_generation_question_uses_current_observation_quality_and_timestamp():
    answer = build_hermes_reply("Qual a última geração eólica do NE?", SNAPSHOT)

    assert "19.025,6 MWmed" in answer
    assert "2026-09-30 23:00:00" in answer
    assert "15.278" in answer
    assert "34" in answer
    assert "sem fuso confirmado" in answer.lower()


def test_unavailable_subsystem_is_not_answered_with_ne_values():
    snapshot = {**SNAPSHOT, "requested_subsystem": "SE_CO"}
    answer = build_hermes_reply("Qual a geração atual?", snapshot)

    assert "não há série real carregada" in answer.lower()
    assert "NE eólica" in answer
    assert "19.025,6 MWmed" not in answer
