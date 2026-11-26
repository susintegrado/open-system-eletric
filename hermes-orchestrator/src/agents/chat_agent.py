"""Truthful, database-grounded response builder for the Hermes chat."""

from __future__ import annotations

from typing import Any


def _format_count(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def _format_mwmed(value: float) -> str:
    return f"{float(value):,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_hermes_reply(user_message: str, snapshot: dict[str, Any]) -> str:
    """Answer common operational questions only with values present in snapshot."""
    question = user_message.casefold()
    subsystem = str(snapshot.get("requested_subsystem", "NE"))
    horizon = str(snapshot.get("horizon", "1h"))
    available_subsystem = str(snapshot.get("available_subsystem", "NE"))

    if subsystem not in {available_subsystem, "ALL"}:
        return (
            f"Não há série real carregada para {subsystem}. "
            f"No momento só existe a série agregada de geração eólica do {available_subsystem} (NE eólica); "
            "não vou reutilizar os valores de outro subsistema."
        )

    forecast_terms = ("previs", "forecast", "modelo", "patchtst", "informer", "lightgbm", "p10", "p50", "p90")
    if any(term in question for term in forecast_terms):
        forecast_count = int(snapshot.get("forecast_count", 0))
        if forecast_count == 0:
            return (
                "Ainda não há previsões de modelo gravadas no banco. "
                f"Há {_format_count(snapshot.get('observation_count', 0))} horários de geração observada do NE "
                "para preparar e avaliar um modelo, mas não apresento P10/P50/P90 sem treino e backtest reais."
            )
        return f"O banco contém {_format_count(forecast_count)} registros de previsão. Consulte o painel de previsões para os valores e horizontes disponíveis."

    ramp_terms = ("rampa", "ramp", "eventos", "evento extremo")
    if any(term in question for term in ramp_terms):
        event_count = int(snapshot.get("ramp_event_count", 0))
        if event_count == 0:
            return (
                "Não há eventos de rampa classificados no banco. A série observada está disponível, "
                "mas o limiar de evento e a referência de capacidade ainda não foram definidos; "
                "por isso não posso afirmar que não existam rampas físicas nem calcular POD/FAR."
            )
        return f"Há {_format_count(event_count)} registros de eventos no banco. Verifique o período e a qualidade antes de interpretá-los como eventos operacionais."

    data_terms = ("geração", "geracao", "eólica", "eolica", "observa", "histórico", "historico", "qualidade", "lacuna", "dado")
    if any(term in question for term in data_terms):
        observation_count = int(snapshot.get("observation_count", 0))
        latest_value = snapshot.get("latest_value_mwmed")
        if observation_count == 0 or latest_value is None:
            return f"Não encontrei observações válidas para {available_subsystem} eólica no banco."
        return (
            f"A série contém {_format_count(observation_count)} horários entre "
            f"{snapshot.get('first_timestamp', '—')} e {snapshot.get('last_timestamp', '—')}. "
            f"A última leitura válida é {_format_mwmed(latest_value)} MWmed em "
            f"{snapshot.get('latest_timestamp', '—')}. "
            f"Qualidade: {_format_count(snapshot.get('complete_count', 0))} completos, "
            f"{_format_count(snapshot.get('incomplete_count', 0))} incompletos, "
            f"{_format_count(snapshot.get('missing_components', 0))} componentes ausentes e "
            f"{_format_count(snapshot.get('negative_components', 0))} componentes negativos sinalizados. "
            "O timestamp está sem fuso confirmado e permanece sem conversão."
        )

    return (
        f"Posso consultar os dados observados de geração eólica do {available_subsystem}. "
        f"Neste contexto ({subsystem}/{horizon}), há {_format_count(snapshot.get('observation_count', 0))} horários reais, "
        f"{_format_count(snapshot.get('forecast_count', 0))} previsões e "
        f"{_format_count(snapshot.get('ramp_event_count', 0))} eventos de rampa registrados. "
        "Pergunte sobre a última geração, a qualidade dos dados, previsões ou rampas; "
        "quando um resultado não existir no banco, vou dizê-lo explicitamente."
    )
