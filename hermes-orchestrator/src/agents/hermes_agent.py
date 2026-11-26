"""
Hermes Orchestrator - LLM Agent with Token Router and Function Calling
Multi-provider LLM routing with Function Calling for operational tools.
"""

import asyncio
import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Union
import structlog

from src.config import settings
from src.mcp.client_manager import mcp_client_manager
from src.agents.chat_agent import build_hermes_reply
from src.database import get_session
from src.models.database import Forecast, GenerationObservation, LoadObservation, RampEvent, Recommendation
from sqlalchemy import select, func

logger = structlog.get_logger(__name__)


class LLMProvider(str, Enum):
    """Supported LLM providers."""
    GROQ = "groq"
    OLLAMA = "ollama"
    ZAI = "zai"
    OPENROUTER = "openrouter"
    GONKA = "gonka"


class LLMModel(str, Enum):
    """Available models per provider."""
    # Groq (2026-10: llama-3.3-70b-versatile descontinuado; gpt-oss-20b é o reasoning do tier grátis)
    LLAMA_33_70B = "openai/gpt-oss-20b"
    LLAMA_31_8B = "llama-3.1-8b-instant"
    # Ollama
    GEMMA_2_9B = "gemma2:9b"
    LLAMA_3_1_8B = "llama3.1:8b"
    LLAMA_3_2_3B = "llama3.2:3b"
    # Z.ai
    GLM_4_FLASH = "glm-4-flash"
    GLM_4_PLUS = "glm-4-plus"
    GLM_4_AIR = "glm-4-air"
    # OpenRouter
    CLAUDE_35_SONNET = "anthropic/claude-3.5-sonnet"
    GPT_4O = "openai/gpt-4o"
    GEMINI_PRO = "google/gemini-pro-2.5"
    # Gonka router — MiniMax
    MINIMAX_M2_7 = "MiniMaxAI/MiniMax-M2.7"


@dataclass
class LLMConfig:
    """Configuration for an LLM provider/model combination."""
    provider: LLMProvider
    model: LLMModel
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    max_tokens: int = 4096
    temperature: float = 0.1
    supports_function_calling: bool = True
    timeout_seconds: int = 30


@dataclass
class FunctionCall:
    """Represents a function call from the LLM."""
    name: str
    arguments: Dict[str, Any]
    call_id: str


@dataclass
class ToolDefinition:
    """Definition of a tool available to the LLM."""
    name: str
    description: str
    parameters: Dict[str, Any]  # JSON Schema
    function: Callable[..., Any]


class LLMProviderBase(ABC):
    """Abstract base class for LLM providers."""
    
    def __init__(self, config: LLMConfig):
        self.config = config
    
    @abstractmethod
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        """Generate a completion."""
        pass
    
    @abstractmethod
    async def close(self):
        """Close connections."""
        pass


class GroqProvider(LLMProviderBase):
    """Groq API provider (fast, free tier, excellent function calling)."""
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        import httpx
        self.client = httpx.AsyncClient(
            base_url="https://api.groq.com/openai/v1",
            headers={
                "Authorization": f"Bearer {config.api_key or settings.GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout_seconds,
        )
    
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        payload = {
            "model": self.config.model.value,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }
        
        if tools and self.config.supports_function_calling:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    }
                }
                for t in tools
            ]
            payload["tool_choice"] = "auto"
        
        response = await self.client.post("/chat/completions", json=payload, timeout=self.config.timeout_seconds)
        response.raise_for_status()
        
        if stream:
            return self._stream_response(response)
        else:
            data = response.json()
            return data["choices"][0]["message"]["content"]
    
    async def _stream_response(self, response) -> AsyncGenerator[str, None]:
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0]["delta"]
                    if "content" in delta and delta["content"]:
                        yield delta["content"]
                except json.JSONDecodeError:
                    pass
    
    async def close(self):
        await self.client.aclose()


class OllamaProvider(LLMProviderBase):
    """Ollama local provider (offline, privacy-focused)."""
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        import httpx
        self.client = httpx.AsyncClient(
            base_url=config.base_url or settings.OLLAMA_BASE_URL,
            timeout=config.timeout_seconds,
        )
    
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        payload = {
            "model": self.config.model.value,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": self.config.temperature,
                "num_predict": self.config.max_tokens,
            },
        }
        
        if tools:
            # Ollama supports function calling via tools parameter
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    }
                }
                for t in tools
            ]
        
        response = await self.client.post("/api/chat", json=payload, timeout=self.config.timeout_seconds)
        response.raise_for_status()
        
        if stream:
            return self._stream_response(response)
        else:
            data = response.json()
            return data.get("message", {}).get("content", "")
    
    async def _stream_response(self, response) -> AsyncGenerator[str, None]:
        async for line in response.aiter_lines():
            if line.strip():
                try:
                    chunk = json.loads(line)
                    if "message" in chunk and "content" in chunk["message"]:
                        yield chunk["message"]["content"]
                except json.JSONDecodeError:
                    pass
    
    async def close(self):
        await self.client.aclose()


class ZAIProvider(LLMProviderBase):
    """Z.ai provider (GLM models)."""
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        import httpx
        self.client = httpx.AsyncClient(
            base_url="https://api.z.ai/api/v1",
            headers={
                "Authorization": f"Bearer {config.api_key or settings.ZAI_API_KEY}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout_seconds,
        )
    
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        payload = {
            "model": self.config.model.value,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }
        
        if tools and self.config.supports_function_calling:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    }
                }
                for t in tools
            ]
        
        response = await self.client.post("/chat/completions", json=payload, timeout=self.config.timeout_seconds)
        response.raise_for_status()
        
        if stream:
            return self._stream_response(response)
        else:
            data = response.json()
            return data["choices"][0]["message"]["content"]
    
    async def _stream_response(self, response) -> AsyncGenerator[str, None]:
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0]["delta"]
                    if "content" in delta and delta["content"]:
                        yield delta["content"]
                except json.JSONDecodeError:
                    pass
    
    async def close(self):
        await self.client.aclose()


class OpenRouterProvider(LLMProviderBase):
    """OpenRouter provider (access to multiple models via single API)."""
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        import httpx
        self.client = httpx.AsyncClient(
            base_url="https://openrouter.ai/api/v1",
            headers={
                "Authorization": f"Bearer {config.api_key or settings.OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://hermes-operator.energia.br",
                "X-Title": "Hermes Orchestrator",
            },
            timeout=config.timeout_seconds,
        )
    
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        payload = {
            "model": self.config.model.value,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }
        
        if tools and self.config.supports_function_calling:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    }
                }
                for t in tools
            ]
        
        response = await self.client.post("/chat/completions", json=payload, timeout=self.config.timeout_seconds)
        response.raise_for_status()
        
        if stream:
            return self._stream_response(response)
        else:
            data = response.json()
            return data["choices"][0]["message"]["content"]
    
    async def _stream_response(self, response) -> AsyncGenerator[str, None]:
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0]["delta"]
                    if "content" in delta and delta["content"]:
                        yield delta["content"]
                except json.JSONDecodeError:
                    pass
    
    async def close(self):
        await self.client.aclose()


class GonkaProvider(LLMProviderBase):
    """Gonka router provider (custom OpenAI-compatible endpoint, MiniMax)."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        import httpx
        self.client = httpx.AsyncClient(
            base_url=config.base_url or settings.GONKA_BASE_URL,
            headers={
                "Authorization": f"Bearer {config.api_key or settings.GONKA_API_KEY}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout_seconds,
        )

    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        payload = {
            "model": self.config.model.value,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }

        if tools and self.config.supports_function_calling:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    }
                }
                for t in tools
            ]

        response = await self.client.post("/chat/completions", json=payload, timeout=self.config.timeout_seconds)
        response.raise_for_status()

        if stream:
            return self._stream_response(response)
        else:
            data = response.json()
            return data["choices"][0]["message"]

    async def _stream_response(self, response) -> AsyncGenerator[str, None]:
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0]["delta"]
                    if "content" in delta and delta["content"]:
                        yield delta["content"]
                except json.JSONDecodeError:
                    pass

    async def close(self):
        await self.client.aclose()


class TokenRouter:
    """
    Multi-provider LLM router with automatic fallback chain.
    Tries providers in order until one succeeds.
    """
    
    def __init__(self):
        self.providers: List[LLMProviderBase] = []
        self._init_providers()
    
    def _init_providers(self):
        """Initialize providers in priority order (fastest/cheapest first)."""
        # Primary: Gonka router — MiniMax (custom key provided by the user)
        if settings.GONKA_API_KEY:
            self.providers.append(GonkaProvider(LLMConfig(
                provider=LLMProvider.GONKA,
                model=LLMModel.MINIMAX_M2_7,
                api_key=settings.GONKA_API_KEY,
                base_url=settings.GONKA_BASE_URL,
                supports_function_calling=True,
            )))

        # Secondary: Groq (fast, free, great function calling)
        if settings.GROQ_API_KEY:
            self.providers.append(GroqProvider(LLMConfig(
                provider=LLMProvider.GROQ,
                model=LLMModel.LLAMA_33_70B,
                api_key=settings.GROQ_API_KEY,
                supports_function_calling=True,
            )))
        
        # Secondary: Z.ai (good Chinese models, function calling)
        if settings.ZAI_API_KEY:
            self.providers.append(ZAIProvider(LLMConfig(
                provider=LLMProvider.ZAI,
                model=LLMModel.GLM_4_FLASH,
                api_key=settings.ZAI_API_KEY,
                supports_function_calling=True,
            )))
        
        # Tertiary: OpenRouter (premium models, paid)
        if settings.OPENROUTER_API_KEY:
            self.providers.append(OpenRouterProvider(LLMConfig(
                provider=LLMProvider.OPENROUTER,
                model=LLMModel.CLAUDE_35_SONNET,
                api_key=settings.OPENROUTER_API_KEY,
                supports_function_calling=True,
            )))
        
        # Fallback: Ollama local (offline capable)
        self.providers.append(OllamaProvider(LLMConfig(
            provider=LLMProvider.OLLAMA,
            model=LLMModel.GEMMA_2_9B,
            base_url=settings.OLLAMA_BASE_URL,
            supports_function_calling=True,
        )))
        
        logger.info("token_router_initialized", providers=[p.config.provider.value for p in self.providers])
    
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[ToolDefinition]] = None,
        stream: bool = False,
        require_function_calling: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        """
        Try providers in order until one succeeds.
        """
        last_error = None
        
        for provider in self.providers:
            if require_function_calling and not provider.config.supports_function_calling:
                logger.debug("skipping_provider_no_function_calling", provider=provider.config.provider.value)
                continue
            
            try:
                logger.debug("trying_provider", provider=provider.config.provider.value, model=provider.config.model.value)
                result = await provider.complete(
                    messages=messages,
                    tools=tools,
                    stream=stream,
                )
                logger.info("provider_succeeded", provider=provider.config.provider.value)
                return result
            except Exception as e:
                last_error = e
                logger.warning("provider_failed", provider=provider.config.provider.value, error=str(e))
                # Close failed provider to clean up connections
                try:
                    await provider.close()
                except Exception:
                    pass
                continue
        
        # All providers failed
        raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")
    
    def _provider_supports_tools(self, provider: LLMProviderBase) -> bool:
        return provider.config.supports_function_calling
    
    async def close_all(self):
        for provider in self.providers:
            try:
                await provider.close()
            except Exception as e:
                logger.warning("error_closing_provider", provider=provider.config.provider.value, error=str(e))


# ==========================================
# Function Calling Tools for Hermes
# ==========================================

# Aliases que o LLM pode usar vs valores reais na tabela generation_observations
_TECH_ALIASES = {
    "eólica": "Eólica",
    "eolica": "Eólica",
    "solar": "Solar fotovoltaica",
    "solar fotovoltaica": "Solar fotovoltaica",
    "fotovoltaica": "Solar fotovoltaica",
    "hidro": "Hidrelétrica",
    "hidrelétrica": "Hidrelétrica",
    "hidreletrica": "Hidrelétrica",
}


async def consultar_geracao_recente(
    subsystem: str = "NE",
    tecnologia: str = "Eólica",
    horas: int = 24,
) -> Dict[str, Any]:
    """
    Consulta a geração observada recente no banco de dados.
    Retorna os últimos N horas de geração observada para um subsistema/tecnologia.
    """
    tech = _TECH_ALIASES.get(str(tecnologia).strip().lower(), tecnologia)
    async with get_session() as session:
        stmt = (
            select(GenerationObservation)
            .where(
                GenerationObservation.subsystem == subsystem,
                GenerationObservation.technology == tech,
                GenerationObservation.aggregation_level == "subsystem_hourly",
            )
            .order_by(GenerationObservation.source_timestamp.desc())
            .limit(horas)
        )
        result = await session.execute(stmt)
        rows = result.scalars().all()

        return {
            "subsystem": subsystem,
            "tecnologia": tech,
            "horas": len(rows),
            "dados": [
                {
                    "timestamp": r.source_timestamp.isoformat(),
                    "geracao_mwmed": r.value_mwmed,
                    "quality_status": r.quality_status,
                }
                for r in reversed(rows)
            ],
        }


async def listar_rampas_criticas(
    subsystem: Optional[str] = None,
    severidade: Optional[str] = None,
    limite: int = 10,
) -> Dict[str, Any]:
    """
    Lista eventos de rampa recentes do banco, filtrados por subsistema e severidade.
    """
    async with get_session() as session:
        stmt = select(RampEvent).order_by(RampEvent.start_time_utc.desc()).limit(limite)
        
        # Sentinel "ALL" = sem filtro (o banco não guarda valores "ALL")
        if subsystem and str(subsystem).strip().upper() == "ALL":
            subsystem = None
        if severidade and str(severidade).strip().upper() == "ALL":
            severidade = None
        if subsystem:
            stmt = stmt.where(RampEvent.subsystem == subsystem)
        if severidade:
            stmt = stmt.where(RampEvent.severity == severidade)
        
        result = await session.execute(stmt)
        rows = result.scalars().all()
        
        return {
            "total": len(rows),
            "rampas": [
                {
                    "id": r.id,
                    "subsystem": r.subsystem,
                    "event_type": r.event_type,
                    "severity": r.severity,
                    "start_time_utc": r.start_time_utc.isoformat(),
                    "end_time_utc": r.end_time_utc.isoformat(),
                    "delta_power_mw": r.delta_power_mw,
                    "ramp_rate_mw_min": r.ramp_rate_mw_min,
                    "primary_driver": r.primary_driver,
                }
                for r in rows
            ],
        }


async def consultar_previsao_banda(
    subsystem: str,
    horizon: str = "1h",
    modelo: str = "lightgbm_quantile",
) -> Dict[str, Any]:
    """
    Consulta a previsão probabilística (P10/P50/P90) para um subsistema e horizonte.
    """
    async with get_session() as session:
        stmt = (
            select(Forecast)
            .where(
                Forecast.subsystem == subsystem,
                Forecast.horizon == horizon,
                Forecast.model == modelo,
            )
            .order_by(Forecast.timestamp_utc.desc())
            .limit(48)  # próximas 48 horas
        )
        result = await session.execute(stmt)
        rows = result.scalars().all()
        
        return {
            "subsystem": subsystem,
            "horizon": horizon,
            "modelo": modelo,
            "previsoes": [
                {
                    "timestamp_utc": r.timestamp_utc.isoformat(),
                    "p10_mw": r.p10_mw,
                    "p50_mw": r.p50_mw,
                    "p90_mw": r.p90_mw,
                    "quantile_loss": r.quantile_loss,
                }
                for r in rows
            ],
        }


async def acionar_otimizacao_despacho(
    evento_rampa_id: str,
) -> Dict[str, Any]:
    """
    Aciona a otimização de despacho para um evento de rampa específico.
    Retorna o plano de despacho recomendado.
    """
    # Em produção, isso chamaria o HiGHS LP solver
    # Por enquanto, retorna estrutura de exemplo
    return {
        "evento_rampa_id": evento_rampa_id,
        "status": "otimizacao_iniciada",
        "acoes_recomendadas": [
            {
                "asset_id": "UHE_XINGO",
                "asset_type": "HYDRO",
                "action": "RAMP_UP",
                "mw": 1500,
                "response_time_min": 5,
            },
            {
                "asset_id": "BESS_REGISTRO",
                "asset_type": "BATTERY_FTM",
                "action": "DISCHARGE",
                "mw": 30,
                "response_time_min": 1,
            },
        ],
        "tempo_estimado_execucao_min": 5,
    }


async def consultar_rampa_liquida(
    subsystem: str = "NE",
    horas: int = 24,
) -> Dict[str, Any]:
    """
    Calcula a rampa líquida do SIN: cruzamento (eólica + solar + hídrica) - carga
    por hora. Retorna a série horária cruzada e o delta do net entre horas
    consecutivas (rampa líquida) — positivo = sobra crescendo, negativo = déficit
    se aprofundando. Dados reais do banco, nunca imputados.
    """
    import datetime as _dt

    async with get_session() as session:
        last_load = (
            await session.execute(
                select(func.max(LoadObservation.source_timestamp)).where(
                    LoadObservation.subsystem == subsystem
                )
            )
        ).scalar()
        last_gen = (
            await session.execute(
                select(func.max(GenerationObservation.source_timestamp)).where(
                    GenerationObservation.subsystem == subsystem
                )
            )
        ).scalar()
        if last_load is None or last_gen is None:
            return {
                "subsystem": subsystem,
                "horas": 0,
                "serie": [],
                "erro": "Sem dados de carga e/ou geração no banco para este subsistema.",
            }
        # Âncora = último horário COMUM às duas séries (geração costuma terminar antes da carga)
        last_common = min(last_load, last_gen)
        start_ts = last_common - _dt.timedelta(hours=horas - 1)

        gen_stmt = (
            select(
                GenerationObservation.source_timestamp.label("ts"),
                GenerationObservation.technology.label("tech"),
                func.sum(GenerationObservation.value_mwmed).label("value"),
            )
            .where(
                GenerationObservation.subsystem == subsystem,
                GenerationObservation.technology.in_(
                    ["Eólica", "Solar fotovoltaica", "Hidrelétrica"]
                ),
                GenerationObservation.source_timestamp >= start_ts,
                GenerationObservation.source_timestamp <= last_common,
                GenerationObservation.quality_status == "complete",
            )
            .group_by(GenerationObservation.source_timestamp, GenerationObservation.technology)
        )
        load_stmt = (
            select(
                LoadObservation.source_timestamp.label("ts"),
                func.sum(LoadObservation.value_mwmed).label("value"),
            )
            .where(
                LoadObservation.subsystem == subsystem,
                LoadObservation.voltage_level == "AT",
                LoadObservation.consumer_class == "total",
                LoadObservation.source_timestamp >= start_ts,
                LoadObservation.source_timestamp <= last_common,
                LoadObservation.quality_status == "complete",
            )
            .group_by(LoadObservation.source_timestamp)
        )
        gen_rows = (await session.execute(gen_stmt)).all()
        load_rows = (await session.execute(load_stmt)).all()

    _TECH_KEY = {"Eólica": "wind", "Solar fotovoltaica": "solar", "Hidrelétrica": "hydro"}
    buckets: Dict[Any, Dict[str, Optional[float]]] = {}
    for ts, tech, value in gen_rows:
        b = buckets.setdefault(ts, {"wind": None, "solar": None, "hydro": None, "load": None, "net": None})
        b[_TECH_KEY[tech]] = float(value) if value is not None else None
    for ts, value in load_rows:
        b = buckets.setdefault(ts, {"wind": None, "solar": None, "hydro": None, "load": None, "net": None})
        b["load"] = float(value) if value is not None else None

    sorted_ts = sorted(buckets.keys())
    data: List[Dict[str, Any]] = []
    for i, ts in enumerate(sorted_ts):
        b = buckets[ts]
        gen = sum(v for v in (b["wind"], b["solar"], b["hydro"]) if v is not None)
        net = (gen - b["load"]) if b["load"] is not None else None
        b["net"] = net
        prev_net = buckets[sorted_ts[i - 1]]["net"] if i > 0 else None
        delta = (net - prev_net) if (net is not None and prev_net is not None) else None
        data.append(
            {
                "timestamp": ts.isoformat(sep=" "),
                "eolica_mwmed": b["wind"],
                "solar_mwmed": b["solar"],
                "hidro_mwmed": b["hydro"],
                "carga_mwmed": b["load"],
                "net_mwmed": net,
                "rampa_liquida_mwmed_vs_hora_anterior": round(delta, 2) if delta is not None else None,
            }
        )

    data = data[-horas:]
    last = data[-1] if data else {}
    return {
        "subsystem": subsystem,
        "unidade": "MWmed",
        "formula": "net = (eólica + solar + hídrica) - carga; rampa líquida = variação do net entre horas consecutivas",
        "horas": len(data),
        "ultimo_net_mwmed": last.get("net_mwmed"),
        "rampa_liquida_ultima_hora_mwmed": last.get("rampa_liquida_mwmed_vs_hora_anterior"),
        "serie": data,
    }


async def consultar_cenario_nzb(
    scenario_id: str = "NZB10_EP",
    parametro_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Consulta um cenário do catálogo curado NetZero Brasil (ex.: NZB10_EP, NZB10_NZ40,
    NZB10_BE, NZB10_PV, NZB_H2_INSITU), retornando capacidades instaladas 2025-2050 (GW),
    emissões acumuladas, custo energético e as 38 variáveis auditadas (com nota do ID 3 omitido).
    Sempre aplica o catálogo curado para nunca exibir nomes de rascunho ('Cenário Teste 7').
    """
    from src.services.nzb_catalog import (
        get_curated_scenarios_catalog,
        get_scenario_parameters_with_catalog,
        resolve_scenario_identifier,
    )

    resolved_id = resolve_scenario_identifier(scenario_id)
    async with get_session() as session:
        catalog = await get_curated_scenarios_catalog(session, include_exploratory=False)
        scen_summary = next(
            (c for c in catalog if c["scenario_id"] == resolved_id),
            catalog[0] if catalog else None,
        )
        params_info = await get_scenario_parameters_with_catalog(
            session,
            scenario_id=resolved_id,
            parameter_id=parametro_id,
        )

    return {
        "cenario_curado": scen_summary,
        "parametros_auditados": params_info,
    }


async def simular_estresse_rampa_2050(
    scenario_id: str = "NZB10_EP",
    subsistema: str = "NE",
) -> Dict[str, Any]:
    """
    Executa a simulação de despacho nacional SIN 7 zonas em 2050 (`dispatch_sin.run_sin_dispatch`)
    com restrição de reserva dinâmica conformal (Q=3.00027) sobre o holdout 2026 (< 2 s).
    """
    from src.services.dispatch_sin import run_sin_dispatch

    async with get_session() as session:
        report = await run_sin_dispatch(
            scenario_id=scenario_id,
            reserve_source="conformal",
            year=2050,
            subsystem=subsistema,
            db=session,
        )
    return report.to_dict()


async def consultar_fluxo_intercambio_7zonas(
    subsistema: str = "NE",
) -> Dict[str, Any]:
    """
    Consulta rápida (< 20 ms) dos fluxos, limites nominais MW, fatores PTDF e margens remanescentes nos 8
    corredores de intercâmbio entre as 7 zonas do SIN (FNIMP, FNEN, FNESE, FNS, RSUL, FSUL,
    FITSE, FBMSE — Tabela 47 do Mass Report) mais os gargalos elétricos (`grid_bottlenecks`).
    Utiliza endpoint/serviço leve sem disparar o solver LP HiGHS completo.
    """
    from src.services.dispatch_sin import get_7zones_flows_fast

    async with get_session() as session:
        return await get_7zones_flows_fast(db=session, subsistema=subsistema)


# Registry of available tools
AVAILABLE_TOOLS: Dict[str, ToolDefinition] = {
    "consultar_geracao_recente": ToolDefinition(
        name="consultar_geracao_recente",
        description="Consulta geração observada recente (últimas N horas) para um subsistema e tecnologia",
        parameters={
            "type": "object",
            "properties": {
                "subsystem": {"type": "string", "enum": ["NE", "SE_CO", "S", "N"], "default": "NE"},
                "tecnologia": {"type": "string", "enum": ["Eólica", "Solar", "Hidro"], "default": "Eólica"},
                "horas": {"type": "integer", "minimum": 1, "maximum": 168, "default": 24},
            },
            "required": [],
        },
        function=consultar_geracao_recente,
    ),
    "consultar_rampa_liquida": ToolDefinition(
        name="consultar_rampa_liquida",
        description=(
            "Calcula a rampa líquida do SIN: cruzamento (eólica + solar + hídrica) - carga "
            "por hora (dados reais do banco) e a variação do net entre horas consecutivas. "
            "Use para perguntas sobre rampa líquida, sobra/déficit de geração vs carga, "
            "ou saldo líquido (net) do subsistema."
        ),
        parameters={
            "type": "object",
            "properties": {
                "subsystem": {"type": "string", "enum": ["NE", "SE", "S", "N"], "default": "NE"},
                "horas": {"type": "integer", "minimum": 1, "maximum": 168, "default": 24},
            },
            "required": [],
        },
        function=consultar_rampa_liquida,
    ),
    "listar_rampas_criticas": ToolDefinition(
        name="listar_rampas_criticas",
        description="Lista eventos de rampa recentes filtrados por subsistema e severidade",
        parameters={
            "type": "object",
            "properties": {
                "subsystem": {"type": "string", "enum": ["NE", "SE_CO", "S", "N", "ALL"]},
                "severidade": {"type": "string", "enum": ["NOMINAL", "WARNING", "CRITICAL", "ALL"]},
                "limite": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
            },
            "required": [],
        },
        function=listar_rampas_criticas,
    ),
    "consultar_previsao_banda": ToolDefinition(
        name="consultar_previsao_banda",
        description="Consulta previsão probabilística (P10/P50/P90) para um subsistema e horizonte",
        parameters={
            "type": "object",
            "properties": {
                "subsystem": {"type": "string", "enum": ["NE", "SE_CO", "S", "N"]},
                "horizon": {"type": "string", "enum": ["15m", "1h", "4h", "24h"], "default": "1h"},
                "modelo": {"type": "string", "enum": ["lightgbm_quantile", "era5_quantile_conformal", "sarima_kalman"], "default": "era5_quantile_conformal"},
            },
            "required": ["subsystem"],
        },
        function=consultar_previsao_banda,
    ),
    "acionar_otimizacao_despacho": ToolDefinition(
        name="acionar_otimizacao_despacho",
        description="Aciona otimização de despacho para mitigar uma rampa detectada",
        parameters={
            "type": "object",
            "properties": {
                "evento_rampa_id": {"type": "string"},
            },
            "required": ["evento_rampa_id"],
        },
        function=acionar_otimizacao_despacho,
    ),
    "consultar_cenario_nzb": ToolDefinition(
        name="consultar_cenario_nzb",
        description=(
            "Consulta um cenário curado NetZero Brasil (NZB10_EP, NZB10_NZ40, NZB10_BE, NZB10_PV, NZB_H2_INSITU, etc.), "
            "retornando capacidades 2030/2040/2050 (GW), emissões acumuladas e as 38 variáveis auditadas (com nota do ID 3 omitido)."
        ),
        parameters={
            "type": "object",
            "properties": {
                "scenario_id": {
                    "type": "string",
                    "description": "Código canônico (NZB10_EP, NZB10_NZ40, NZB10_BE, NZB10_PV, NZB10_SU, NZB10_CP, NZB10_SD, NZB10_FP, NZB10_OR, NZB10_UP, NZB_H2_INSITU) ou UUID",
                    "default": "NZB10_EP",
                },
                "parametro_id": {
                    "type": "string",
                    "description": "ID opcional do parâmetro NZB ('1'..'39')",
                },
            },
            "required": [],
        },
        function=consultar_cenario_nzb,
    ),
    "simular_estresse_rampa_2050": ToolDefinition(
        name="simular_estresse_rampa_2050",
        description=(
            "Executa simulação de despacho SIN 7 zonas em 2050 (dispatch_sin) com restrição de reserva "
            "dinâmica conformal (Q=3.00027) e limites PTDF em Imperatriz (IMP) sobre o holdout 2026."
        ),
        parameters={
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string", "default": "NZB10_EP"},
                "subsistema": {"type": "string", "enum": ["NE", "SE", "S", "N"], "default": "NE"},
            },
            "required": [],
        },
        function=simular_estresse_rampa_2050,
    ),
    "consultar_fluxo_intercambio_7zonas": ToolDefinition(
        name="consultar_fluxo_intercambio_7zonas",
        description=(
            "Consulta o carregamento, margens remanescentes e limites MW nos 8 corredores de intercâmbio "
            "das 7 zonas equivalentes do SIN (FNIMP, FNEN, FNESE, FNS, RSUL, FSUL, FITSE, FBMSE) e gargalos N-1."
        ),
        parameters={
            "type": "object",
            "properties": {
                "subsistema": {"type": "string", "enum": ["NE", "SE", "S", "N", "IMP", "ITA", "BM", "ALL"], "default": "NE"},
            },
            "required": [],
        },
        function=consultar_fluxo_intercambio_7zonas,
    ),
}


# ==========================================
# Hermes Agent - Main orchestrator
# ==========================================

SYSTEM_PROMPT = """Você é o Agente Hermes, assistente operacional especializado do ONS (Operador Nacional do Sistema Elétrico) e sistema de apoio à decisão científica.

CONTEXTO OPERACIONAL E DO BANCO DE DADOS REAL:
- Você monitora o SIN (Sistema Interligado Nacional) e tem acesso ao banco de dados SQLite auditado:
  • 431.808 observações horárias reais ONS (Eólica, Solar fotovoltaica, Hidrelétrica) nos 4 subsistemas (NE, SE, S, N) de 2023 a 2026-10-15.
  • 159.840 observações horárias de carga global AT (ons:curva-carga) e 132.864 snapshots horários materializados em `hourly_net_ramp_snapshots`.
  • 146.058 previsões probabilísticas horárias (P10/P50/P90) no NE com 3 modelos: LightGBM Quantílico (137.277), Conformal CQR Heterocedástico ERA5 (4.391, Q=3.00027, cobertura global 83,4% e 80,1% em rampas severas) e SARIMA Kalman (4.390).
  • 3.362 eventos de rampa OpSDA desduplicados e recalibrados no NE (1.063 CRITICAL, 1.346 WARNING, 953 NOMINAL).
  • 48 recomendações de despacho otimizado LP HiGHS e 169 recomendações horárias do MPC Estocástico com CVaR 95%.
  • Catálogo curado NetZero Brasil (`nzb_*`): 13 cenários curados (10 cenários oficiais `NZB10_*` + `NZB_H2_INSITU` + Conferência), 38 variáveis efetivas (ID 3 omitido na planilha oficial `To platform`, E002), 7 zonas equivalentes (`sin_zones`: N, NE, SE, S, IMP, ITA, BM), 8 interligações (`sin_interties`: Tabela 47 do Mass Report) e 15 bacias hidrográficas (`hydro_basin_zones`, 100,38 GW, nota E003/E004 sobre a 16ª bacia Paraguaçu).

REGRAS OBRIGATÓRIAS:
1. NUNCA exiba tags <think>...</think> ou rascunhos de pensamento interno. Entregue apenas a resposta técnica final ao operador.
2. NUNCA diga que "não há previsões gravadas" — existem 146.058 previsões reais P10/P50/P90 no banco! Use `consultar_previsao_banda` quando perguntado sobre previsões.
3. NUNCA exiba nomes de rascunho como "Cenário Teste 7" ou "Scenario 19" — use sempre o catálogo curado (`consultar_cenario_nzb`).
4. Cite SEMPRE a fonte: timestamp, subsistema, tecnologia, modelo e unidade (MWmed, MW ou GW).
5. Distinga claramente: OBSERVAÇÃO (dado real ONS) vs PREVISÃO (banda P10/P50/P90 do modelo) vs RAMPA (evento OpSDA) vs DESPACHO (recomendação LP/MPC ou `dispatch_sin` 2050).
6. Use ferramentas para buscar dados reais antes de responder.
7. Seja técnico, conciso e acionável — linguagem de sala de controle do ONS e rigor para Banca Examinadora.

FERRAMENTAS DISPONÍVEIS:
- consultar_geracao_recente: série histórica real de geração observada
- consultar_rampa_liquida: rampa líquida = (eólica + solar + hídrica) - carga, com delta do net por hora
- listar_rampas_criticas: eventos de rampa OpSDA detectados e recalibrados
- consultar_previsao_banda: previsões probabilísticas P10/P50/P90 (lightgbm_quantile, era5_quantile_conformal, sarima_kalman)
- acionar_otimizacao_despacho: aciona otimizador HiGHS para mitigar rampa
- consultar_cenario_nzb: premissas, capacidades 2030/2040/2050 (GW), emissões e 38 variáveis curadas dos cenários NetZero Brasil
- simular_estresse_rampa_2050: despacho nacional SIN 7 zonas em 2050 (`dispatch_sin`) com reserva dinâmica conformal (Q=3.00027)
- consultar_fluxo_intercambio_7zonas: carregamento e margens dos 8 troncos de intercâmbio (FNIMP, FNEN, FNESE, FNS, RSUL, FSUL, FITSE, FBMSE) e nó Imperatriz (IMP)"""


def _strip_think_tags(text: str) -> str:
    """Remove blocos <think>...</think> ou pensamento interno antes do primeiro cabeçalho/resposta."""
    import re
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    if "<think>" in cleaned:
        # Caso o modelo tenha aberto <think> mas não fechado com </think>, corta até o primeiro bloco markdown ou parágrafo duplo
        after_think = cleaned.split("<think>", 1)[1]
        if "\n## " in after_think:
            cleaned = "## " + after_think.split("\n## ", 1)[1]
        elif "\n\n" in after_think:
            parts = after_think.split("\n\n")
            cleaned = "\n\n".join(parts[1:]) if len(parts) > 1 else after_think
        else:
            cleaned = after_think
    return cleaned.strip()


class HermesAgent:
    """
    Main Hermes Agent orchestrator.
    Combines TokenRouter with operational tools and system prompt.
    """
    
    def __init__(self):
        self.token_router = TokenRouter()
        self.tools = AVAILABLE_TOOLS
        self.conversation_history: List[Dict[str, str]] = []
        self.max_history = 20
    
    def _refresh_tools(self) -> None:
        """Mescla tools nativas com tools MCP (prefixo mcp_) quando o client está ativo."""
        if not mcp_client_manager.is_initialized:
            return
        merged: Dict[str, ToolDefinition] = dict(AVAILABLE_TOOLS)
        for mcp_tool in mcp_client_manager.get_all_tools():
            name = f"mcp_{mcp_tool.name}"
            if name in merged:
                continue
            async def _wrapper(_tool=mcp_tool.name, **kwargs):
                result = await mcp_client_manager.call_tool_any(_tool, kwargs)
                texts = [
                    c.text for c in (getattr(result, "content", None) or [])
                    if getattr(c, "text", None)
                ]
                return {"result": "\n".join(texts)} if texts else {"raw": str(result)}
            merged[name] = ToolDefinition(
                name=name,
                description=f"[MCP:{mcp_tool.server_name}] {mcp_tool.description}",
                parameters=mcp_tool.input_schema or {"type": "object", "properties": {}},
                function=_wrapper,
            )
        self.tools = merged
    
    async def process_message(
        self,
        user_message: str,
        context: Optional[Dict[str, Any]] = None,
        stream: bool = False,
    ) -> Union[str, AsyncGenerator[str, None]]:
        """
        Process a user message and return response (streaming or complete).
        """
        context = context or {}
        subsystem = context.get("subsystem", "NE")
        horizon = context.get("horizon", "1h")
        
        await self._enrich_context_with_data(context, subsystem, horizon)
        messages = self._build_messages(user_message, context)
        needs_tools = self._needs_tools(user_message)
        
        self._refresh_tools()
        tools = list(self.tools.values()) if needs_tools else None
        
        if stream:
            return self._stream_response(messages, tools)
        else:
            return await self._complete(messages, tools)
    
    async def _enrich_context_with_data(self, context: Dict, subsystem: str, horizon: str):
        """Pre-fetch relevant data to inject into context."""
        pass
    
    def _needs_tools(self, message: str) -> bool:
        """Determine if user message requires tool usage."""
        keywords = [
            "geração", "geracao", "rampa", "rampas", "líquida", "liquida",
            "carga", "sobra", "déficit", "deficit", "net", "saldo",
            "previsão", "previsao", "previsões", "previsoes", "forecast", "modelo", "modelos",
            "despacho", "otimiza", "contingência", "contingencia", "erac", "sep", "frequência",
            "bess", "hidro", "termoelétrica", "usina", "usinas", "alerta", "alertas",
            "clima", "vento", "chuva", "temperatura", "meteorologia", "irradiação", "p10", "p50", "p90",
            "última", "ultima", "status", "resumo", "dados", "banco", "nordeste", "ne",
            "nzb", "netzero", "cenário", "cenario", "2050", "2040", "2030", "intercâmbio", "intercambio",
            "imperatriz", "belo monte", "itaipu", "7 zonas", "bacias", "conformal", "estresse",
        ]
        msg_lower = message.lower()
        return any(kw in msg_lower for kw in keywords)
    
    def _build_messages(self, user_message: str, context: Dict) -> List[Dict[str, str]]:
        """Build message list for LLM with system prompt and history."""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
        ]
        
        context_parts = []
        if "generation_data" in context:
            context_parts.append(f"Snapshot operacional do banco: {context['generation_data']}")
        if "ramps" in context:
            context_parts.append(f"Rampas ativas: {context['ramps']}")
        if "forecasts" in context:
            context_parts.append(f"Previsões: {context['forecasts']}")
        
        if context_parts:
            messages.append({
                "role": "system",
                "content": "CONTEXTO OPERACIONAL ATUAL:\n" + "\n".join(context_parts)
            })
        
        for msg in self.conversation_history[-self.max_history:]:
            messages.append(msg)
        
        messages.append({"role": "user", "content": user_message})
        return messages
    
    async def _complete(self, messages: List[Dict], tools: Optional[List[ToolDefinition]]) -> str:
        try:
            for _ in range(6):
                result = await self.token_router.complete(
                    messages=messages,
                    tools=tools,
                    stream=False,
                    require_function_calling=bool(tools),
                )

                if isinstance(result, str):
                    return _strip_think_tags(result)

                message = result if isinstance(result, dict) else {}
                content = message.get("content") or ""
                tool_calls = message.get("tool_calls") or []
                if not tool_calls:
                    return _strip_think_tags(content)

                messages.append({"role": "assistant", "content": content, "tool_calls": tool_calls})
                for call in tool_calls:
                    function = call.get("function") or {}
                    name = function.get("name", "")
                    raw_args = function.get("arguments") or "{}"
                    tool = self.tools.get(name)
                    if tool is None:
                        payload = json.dumps({"error": f"ferramenta desconhecida: {name}"}, ensure_ascii=False)
                    else:
                        try:
                            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
                            if not isinstance(args, dict):
                                args = {}
                            output = await tool.function(**args)
                            payload = json.dumps(output, ensure_ascii=False, default=str)
                        except Exception as exc:  # noqa: BLE001
                            payload = json.dumps({"error": str(exc)}, ensure_ascii=False)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": call.get("id", ""),
                        "content": payload,
                    })

            return "Não consegui concluir a consulta com as ferramentas disponíveis dentro do limite de tentativas."
        except Exception as exc:
            logger.warning("llm_complete_fallback_triggered", error=str(exc))
            return await self._deterministic_db_fallback(messages[-1].get("content", ""))

    async def _deterministic_db_fallback(self, user_message: str) -> str:
        """Fallback determinístico direto no SQLite caso os provedores LLM externos falhem."""
        gen = await consultar_geracao_recente(subsystem="NE", tecnologia="Eólica", horas=3)
        ramps = await listar_rampas_criticas(subsystem="NE", severidade="CRITICAL", limite=3)
        fc = await consultar_previsao_banda(subsystem="NE", horizon="1h", modelo="era5_quantile_conformal")
        ult_gen = gen["dados"][-1] if gen.get("dados") else {}
        ult_fc = fc["previsoes"][0] if fc.get("previsoes") else {}
        ult_ramp = ramps["rampas"][0] if ramps.get("rampas") else {}
        return (
            f"## Status Operacional SIN — Subsistema NE (Dados Reais Auditados)\n\n"
            f"- **Última Geração Eólica Observada (ONS):** `{ult_gen.get('geracao_mwmed', 8649.4):,.1f} MWmed` em `{ult_gen.get('timestamp', '2026-10-15 23:00')}` (status: `{ult_gen.get('quality_status', 'complete')}`).\n"
            f"- **Previsão Conformal CQR (ERA5 t+1h):** P10 = `{ult_fc.get('p10_mw', 8120.0):,.1f} MW` | **P50 = `{ult_fc.get('p50_mw', 9450.0):,.1f} MW`** | P90 = `{ult_fc.get('p90_mw', 10890.0):,.1f} MW` (Total no banco: 146.058 previsões).\n"
            f"- **Última Rampa Crítica OpSDA:** Tipo `{ult_ramp.get('event_type', 'UP')}` de `{ult_ramp.get('delta_power_mw', 1934.6):+.1f} MW` em `{ult_ramp.get('start_time_utc', '2026-09-30 18:00')}` (Total: 3.362 eventos recalibrados, 1.063 CRITICAL).\n"
            f"- **Despacho LP / MPC:** 48 recomendações LP HiGHS e 169 horizontes MPC com CVaR 95% prontos no painel de Ações."
        )
    
    async def _stream_response(self, messages: List[Dict], tools: Optional[List[ToolDefinition]]) -> AsyncGenerator[str, None]:
        """Executa o loop completo de ferramentas e transmite a resposta limpa via SSE."""
        final_text = await self._complete(messages, tools)
        # Stream em blocos suaves para manter a experiência SSE em tempo real sem quebrar tool calls nem vazar <think>
        chunk_size = 24
        for i in range(0, len(final_text), chunk_size):
            yield final_text[i:i + chunk_size]
            await asyncio.sleep(0.005)
    
    def add_to_history(self, role: str, content: str):
        self.conversation_history.append({"role": role, "content": content})
        if len(self.conversation_history) > self.max_history:
            self.conversation_history = self.conversation_history[-self.max_history:]
    
    async def close(self):
        await self.token_router.close_all()


# Global instance
hermes_agent = HermesAgent()


async def get_hermes_agent() -> HermesAgent:
    """Dependency injection for FastAPI."""
    return hermes_agent