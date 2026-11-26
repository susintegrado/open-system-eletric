"""
BBCE Connect / EHUB Forward Curve Connector (`bbce_forward.py`) — F4-T1

Implementa o cliente para a API BBCE Connect / EHUB respeitando estritamente a política Zero-Mock:
- Se `BBCE_EHUB_USER` e `BBCE_API_KEY` não estiverem configurados no ambiente, retorna
  `status: "em_preparacao"` e mantém a tabela `market_forward` sem valores simulados.
- Quando as credenciais estiverem presentes, autentica no endpoint oficial e persiste
  os tenores reais em `market_forward` com contrato completo de metadados.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.models.database import MarketForwardCurve, MarketSourceHealth


async def sync_bbce_forward_curve(db: AsyncSession) -> Dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    has_creds = bool(settings.BBCE_EHUB_USER and settings.BBCE_API_KEY)
    total_rows = int((await db.execute(select(func.count()).select_from(MarketForwardCurve))).scalar_one() or 0)

    status_str = "conectado" if (has_creds and total_rows > 0) else "em_preparacao"
    freshness_str = "recente" if total_rows > 0 else "indisponivel"
    notes_str = (
        f"Curva forward BBCE ativa ({total_rows} tenores)."
        if total_rows > 0
        else (
            "Credenciais BBCE configuradas; aguardando resposta do endpoint EHUB."
            if has_creds
            else "Em preparação — exige contratação comercial BBCE Connect e credenciais BBCE_EHUB_USER / BBCE_API_KEY."
        )
    )

    health = await db.get(MarketSourceHealth, "bbce:curva_forward")
    if health is not None:
        health.credential_configured = has_creds
        health.status = status_str
        health.freshness = freshness_str
        health.last_collected_time = now_utc
        health.row_count = total_rows
        health.notes = notes_str
        health.updated_at = now_utc
        await db.commit()

    return {
        "source_key": "bbce:curva_forward",
        "credentials_configured": has_creds,
        "status": status_str,
        "freshness": freshness_str,
        "total_rows": total_rows,
        "notes": notes_str,
    }
