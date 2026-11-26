"""
Hermes Orchestrator - ONS Data Sourcing Agent
Fetches data from ONS CKAN portal and apicarga with production-grade resilience.
"""
import asyncio
import httpx
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, AsyncGenerator
from pathlib import Path
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type

from src.config import settings
from src.utils import CircuitBreaker, RateLimiter

logger = structlog.get_logger(__name__)


# CKAN Dataset IDs (reais do portal dados.ons.org.br)
CKAN_DATASETS = {
    "carga": "curva-carga",                    # Curva de carga por subsistema (15min)
    "geracao": "geracao-usina-2",              # Geração por usina (15min)
    "ear_ena": "ear-ena",                      # EAR/ENA por subsistema
    "restricoes": "restricoes-operativas",     # Restrições operativas (constrained-off)
    "cmo_pld": "cmo-pld",                      # CMO/PLD horário
    "intercambio": "intercambio-subsistemas",  # Intercâmbio entre subsistemas
    "reservatorios": "reservatorios-equivalentes", # Reservatórios equivalentes
    "disponibilidade": "disponibilidade-usinas",   # Disponibilidade de usinas
}


class ONSAgent:
    """Agent for fetching data from ONS APIs with production-grade resilience."""

    def __init__(self):
        self.base_url = settings.ONS_CKAN_BASE_URL
        self.apicarga_url = settings.ONS_API_CARGA_BASE_URL
        self.ckan_token = settings.ONS_API_TOKEN
        self.apicarga_token = settings.ONS_API_TOKEN

        # Rate limiters (CKAN: 30 req/min, apicarga: 60 req/min)
        self.ckan_limiter = RateLimiter(rate=30, per=60)
        self.apicarga_limiter = RateLimiter(rate=60, per=60)

        # Circuit breakers
        self.ckan_breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)
        self.apicarga_breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)

        # HTTP client with connection pooling
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            headers={"User-Agent": "Hermes-Orchestrator/1.0"},
        )

    async def close(self):
        await self.client.aclose()

    # ========== CKAN Portal (dados históricos) ==========

    async def fetch_ckan_dataset(
        self,
        dataset_key: str,
        start_date: datetime = None,
        end_date: datetime = None,
        limit: int = 10000,
    ) -> List[Dict]:
        """
        Fetch data from CKAN datastore with pagination support.
        Handles automatic pagination for large datasets.
        """
        dataset_id = CKAN_DATASETS.get(dataset_key)
        if not dataset_id:
            raise ValueError(f"Unknown dataset key: {dataset_key}")

        await self.ckan_limiter.acquire()

        async def _fetch_page(offset: int) -> List[Dict]:
            await self.ckan_breaker.call(self._fetch_ckan_page, dataset_id, limit=10000, offset=offset)

        # First request to get total count
        first_page = await _fetch_page(0)
        if not first_page:
            return []

        total_records = len(first_page)
        all_records = list(first_page)

        # If we got less than page size, we're done
        if len(first_page) < 10000:
            return all_records

        # Fetch remaining pages
        offset = 10000
        while True:
            page = await _fetch_page(offset)
            if not page:
                break
            all_records.extend(page)
            if len(page) < 10000:
                break
            offset += 10000

        # Filter by date if provided
        if start_date or end_date:
            all_records = self._filter_by_date(all_records, start_date, end_date)

        logger.info("ckan_fetch_complete", dataset=dataset_key, records=len(all_records))
        return all_records

    async def _fetch_ckan_page(self, dataset_id: str, limit: int, offset: int) -> List[Dict]:
        """Fetch a single page from CKAN datastore."""
        url = f"{settings.ONS_CKAN_BASE_URL}/datastore_search"
        params = {
            "resource_id": dataset_id,
            "limit": limit,
            "offset": offset,
        }

        headers = {"User-Agent": "Hermes-Orchestrator/1.0"}
        if settings.ONS_API_TOKEN:
            headers["Authorization"] = f"Bearer {settings.ONS_API_TOKEN}"

        response = await self.client.get(url, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()

        if not data.get("success"):
            raise ValueError(f"CKAN API error: {data}")

        return data["result"]["records"]

    def _filter_by_date(self, records: List[Dict], start_date: datetime, end_date: datetime) -> List[Dict]:
        """Filter records by timestamp field."""
        if not records:
            return records

        # Find timestamp column (varies by dataset)
        timestamp_fields = ["timestamp", "data_hora", "data", "datetime", "hora"]
        ts_field = None
        for field in timestamp_fields:
            if field in records[0]:
                ts_field = field
                break

        if not ts_field:
            logger.warning("no_timestamp_field_found", sample_keys=list(records[0].keys()))
            return records

        filtered = []
        for record in records:
            try:
                ts = pd.to_datetime(record[ts_field])
                if ts.tz is None:
                    ts = ts.tz_localize("UTC")
                if start_date and ts < start_date:
                    continue
                if end_date and ts > end_date:
                    continue
                filtered.append(record)
            except Exception:
                continue

        return filtered

    # ========== API Carga (Real-time) ==========

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential_jitter(initial=1, max=30),
        retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.TimeoutException)),
    )
    async def _fetch_apicarga(self, endpoint: str, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
        """Fetch from apicarga.ons.org.br with retry and circuit breaker."""
        await self.apicarga_limiter.acquire()

        url = f"{settings.ONS_API_CARGA_BASE_URL}/{endpoint}"

        headers = {"User-Agent": "Hermes-Orchestrator/1.0"}
        if settings.ONS_API_TOKEN:
            headers["Authorization"] = f"Bearer {settings.ONS_API_TOKEN}"

        params = {}
        if start_date:
            params["data_inicio"] = start_date.strftime("%Y-%m-%d")
        if end_date:
            params["data_fim"] = end_date.strftime("%Y-%m-%d")

        try:
            response = await self.apicarga_breaker.call(
                self.client.get, url, params=params, headers=headers
            )

            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 60))
                logger.warning("apicarga_rate_limited", retry_after=retry_after)
                await asyncio.sleep(retry_after)
                raise httpx.HTTPStatusError("Rate limited", request=None, response=response)

            response.raise_for_status()
            data = response.json()

            # Handle different response formats
            if isinstance(data, dict) and "dados" in data:
                return data["dados"]
            elif isinstance(data, list):
                return data
            else:
                return [data] if data else []

        except httpx.HTTPStatusError as e:
            logger.error("apicarga_http_error", endpoint=endpoint, status=e.response.status_code)
            raise

    async def fetch_carga(self, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
        """Fetch curva de carga from apicarga (real-time) or CKAN (historical)."""
        # Try real-time API first
        try:
            return await self._fetch_apicarga("carga", start_date, end_date)
        except Exception as e:
            logger.warning("apicarga_failed_fallback_ckan", error=str(e))
            # Fallback to CKAN
            return await self.fetch_ckan_dataset("carga", start_date, end_date)

    async def fetch_geracao(self, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
        """Fetch geração por usina."""
        try:
            return await self._fetch_apicarga("geracao", start_date, end_date)
        except Exception as e:
            logger.warning("apicarga_failed_fallback_ckan", error=str(e))
            return await self.fetch_ckan_dataset("geracao", start_date, end_date)

    async def fetch_ear_ena(self, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
        """Fetch EAR/ENA."""
        return await self.fetch_ckan_dataset("ear_ena", start_date, end_date)

    async def fetch_restricoes(self, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
        """Fetch restrições operativas (constrained-off)."""
        try:
            return await self._fetch_apicarga("restricoes", start_date, end_date)
        except Exception as e:
            logger.warning("apicarga_failed_fallback_ckan", error=str(e))
            return await self.fetch_ckan_dataset("restricoes", start_date, end_date)

    async def fetch_all_realtime(self, date: datetime = None) -> Dict[str, List[Dict]]:
        """Fetch all real-time data for a given date."""
        date = date or datetime.utcnow()
        start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)

        results = {}
        tasks = [
            ("carga", self.fetch_carga(start, end)),
            ("geracao", self.fetch_geracao(start, end)),
            ("restricoes", self.fetch_restricoes(start, end)),
        ]

        for name, coro in tasks:
            try:
                results[name] = await coro
            except Exception as e:
                logger.error("realtime_fetch_failed", dataset=name, error=str(e))
                results[name] = []

        return results

    # ========== Storage ==========

    async def save_raw_data(self, source: str, data: List[Dict], date: datetime = None) -> str:
        """Save raw data to parquet partitioned by date."""
        if not data:
            return ""

        df = pd.DataFrame(data)
        df["_ingested_at"] = datetime.utcnow()
        df["_source"] = source

        date = date or datetime.utcnow()
        partition_path = Path(f"data/raw/ons/{source}/{date.strftime('%Y/%m/%d')}")
        partition_path.mkdir(parents=True, exist_ok=True)

        file_path = partition_path / f"{source}_{datetime.utcnow().strftime('%H%M%S')}.parquet"
        df.to_parquet(file_path, index=False, compression="snappy")

        logger.info("ons_data_saved", source=source, records=len(df), path=str(file_path))
        return str(file_path)


async def fetch_ons_data(ctx, payload: Dict) -> Dict:
    """Entry point for ONS fetch job."""
    import sys
    print(f"DEBUG fetch_ons_data ENTRY: ctx={type(ctx)}, payload={payload}, payload_type={type(payload)}", flush=True)
    sys.stdout.flush()
    print(f"DEBUG fetch_ons_data: payload keys={list(payload.keys()) if isinstance(payload, dict) else 'NOT A DICT'}", flush=True)
    sys.stdout.flush()
    dataset = payload.get("dataset", "carga") if isinstance(payload, dict) else "carga"
    print(f"DEBUG fetch_ons_data: dataset={dataset}, dataset_type={type(dataset)}", flush=True)
    sys.stdout.flush()
    agent = ONSAgent()
    try:
        if dataset == "all_realtime":
            data = await agent.fetch_all_realtime()
            saved = {}
            for src, records in data.items():
                if records:
                    path = await agent.save_raw_data(src, records)
                    saved[src] = path
            return {"sources": saved, "total_records": sum(len(v) for v in data.values())}

        if dataset in ["carga", "geracao", "ear_ena", "restricoes"]:
            date = payload.get("date")
            start = datetime.fromisoformat(payload["start_date"]) if payload.get("start_date") else None
            end = datetime.fromisoformat(payload["end_date"]) if payload.get("end_date") else None

            if dataset == "carga":
                data = await agent.fetch_carga(start, end)
            elif dataset == "geracao":
                data = await agent.fetch_geracao(start, end)
            elif dataset == "ear_ena":
                data = await agent.fetch_ear_ena(start, end)
            elif dataset == "restricoes":
                data = await agent.fetch_restricoes(start, end)
            else:
                raise ValueError(f"Unknown dataset: {dataset}")

            path = await agent.save_raw_data(dataset, data)
            return {"records": len(data), "path": path}

        raise ValueError(f"Unknown dataset: {dataset}")
    finally:
        await agent.close()


def register_ons_handlers(job_queue):
    """Register ONS agent handlers with job queue."""
    job_queue.register_handler("data_sourcing", "ons_agent", fetch_ons_data)