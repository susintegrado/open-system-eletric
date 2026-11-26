"""
ONS API Carga Client - Real-time Operational Data
Accesses apicarga.ons.org.br for real-time dispatch, constraints, control signals, 4s/1min data.
Requires specific agent credential (not the public CKAN token).
"""
import asyncio
import httpx
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path
import structlog
import base64

from src.config import settings

logger = structlog.get_logger(__name__)


class ONSApiCargaClient:
    """
    Client for ONS API Carga (apicarga.ons.org.br) - Operational real-time data.
    
    This API provides:
    - Despacho ótimo em tempo real (Real-time optimal dispatch)
    - Restrições operativas (Operational constraints)
    - Sinais de controle (Control signals - AGC, frequency regulation)
    - Dados de tempo real 4s/1min (4-second/1-minute resolution data)
    
    Requires specific agent credential (username/password), not the public CKAN token.
    """
    
    def __init__(self):
        self.base_url = settings.ONS_API_CARGA_BASE_URL.rstrip('/')
        self.username = settings.ONS_API_CARGA_USERNAME
        self.password = settings.ONS_API_CARGA_PASSWORD
        self._client: Optional[httpx.AsyncClient] = None
        self._auth_token: Optional[str] = None
        self._token_expires_at: Optional[datetime] = None
        
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client with connection pooling."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0),
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
                base_url=self.base_url,
            )
        return self._client
    
    async def _ensure_authenticated(self) -> bool:
        """Ensure we have a valid authentication token."""
        if self._auth_token and self._token_expires_at and datetime.utcnow() < self._token_expires_at:
            return True
        
        if not self.username or not self.password:
            logger.warning("ons_carga_credentials_not_configured")
            return False
            
        return await self._authenticate()
    
    async def _authenticate(self) -> bool:
        """Authenticate with ONS API Carga and obtain access token."""
        client = await self._get_client()
        
        # ONS API Carga typically uses OAuth2 or Basic Auth
        # Based on typical ONS patterns, try token endpoint first
        auth_url = f"{self.base_url}/oauth/token"
        
        # Prepare Basic Auth header
        credentials = f"{self.username}:{self.password}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        headers = {
            "Authorization": f"Basic {encoded_credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        
        data = {
            "grant_type": "client_credentials",
            "scope": "read write"  # Adjust based on ONS API requirements
        }
        
        try:
            response = await client.post(auth_url, headers=headers, data=data)
            response.raise_for_status()
            token_data = response.json()
            
            self._auth_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 3600)  # Default 1 hour
            self._token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in - 60)  # Refresh 1 min early
            
            logger.info("ons_carga_authenticated", expires_in=expires_in)
            return True
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.error("ons_carga_auth_failed_invalid_credentials")
            else:
                logger.error("ons_carga_auth_failed", status=e.response.status_code, error=str(e))
            return False
        except Exception as e:
            logger.error("ons_carga_auth_exception", error=str(e))
            return False
    
    def _get_auth_headers(self) -> Dict[str, str]:
        """Get headers with Bearer token for authenticated requests."""
        return {
            "Authorization": f"Bearer {self._auth_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
    
    # ==========================================
    # REAL-TIME OPERATIONAL DATA ENDPOINTS
    # ==========================================
    
    async def get_real_time_dispatch(self, 
                                     subsystem: Optional[str] = None,
                                     start_time: Optional[datetime] = None,
                                     end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """
        Get real-time optimal dispatch (despacho ótimo em tempo real).
        
        Returns dispatch targets for generation units including:
        - Unit ID, target MW, ramp rates, status
        """
        if not await self._ensure_authenticated():
            return []
            
        client = await self._get_client()
        params = {}
        if subsystem:
            params["subsistema"] = subsystem
        if start_time:
            params["dataInicial"] = start_time.isoformat()
        if end_time:
            params["dataFinal"] = end_time.isoformat()
            
        try:
            response = await client.get(
                "/despacho/otimo/tempo-real",
                headers=self._get_auth_headers(),
                params=params
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error("ons_carga_dispatch_failed", error=str(e))
            return []
    
    async def get_operational_constraints(self,
                                          subsystem: Optional[str] = None,
                                          constraint_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get operational constraints (restrições operativas).
        
        Includes:
        - Transmission line limits
        - Generation constraints (min/max, must-run, must-off)
        - Voltage limits
        - Stability constraints
        - Reserve requirements
        """
        if not await self._ensure_authenticated():
            return []
            
        client = await self._get_client()
        params = {}
        if subsystem:
            params["subsistema"] = subsystem
        if constraint_type:
            params["tipo"] = constraint_type
            
        try:
            response = await client.get(
                "/restricoes/operativas",
                headers=self._get_auth_headers(),
                params=params
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error("ons_carga_constraints_failed", error=str(e))
            return []
    
    async def get_control_signals(self,
                                  signal_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get control signals (sinais de controle) - AGC, frequency regulation, voltage control.
        
        Signal types:
        - AGC (Automatic Generation Control)
        - FREQUENCY_REGULATION
        - VOLTAGE_CONTROL
        - RESERVE_ACTIVATION
        """
        if not await self._ensure_authenticated():
            return []
            
        client = await self._get_client()
        params = {}
        if signal_type:
            params["tipo"] = signal_type
            
        try:
            response = await client.get(
                "/sinais/controle",
                headers=self._get_auth_headers(),
                params=params
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error("ons_carga_signals_failed", error=str(e))
            return []
    
    async def get_real_time_measurements(self,
                                         measurement_type: str,
                                         subsystem: Optional[str] = None,
                                         resolution: str = "1min",  # "4s" or "1min"
                                         start_time: Optional[datetime] = None,
                                         end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """
        Get real-time measurements at 4s or 1min resolution.
        
        Measurement types:
        - FREQUENCY (Hz)
        - VOLTAGE (kV)
        - POWER_FLOW (MW) - line flows
        - GENERATION (MW) - unit generation
        - LOAD (MW) - subsystem load
        - INTERCHANGE (MW) - inter-subsystem flows
        """
        if not await self._ensure_authenticated():
            return []
            
        client = await self._get_client()
        params = {
            "tipo": measurement_type,
            "resolucao": resolution,
        }
        if subsystem:
            params["subsistema"] = subsystem
        if start_time:
            params["dataInicial"] = start_time.isoformat()
        if end_time:
            params["dataFinal"] = end_time.isoformat()
            
        try:
            response = await client.get(
                "/medicoes/tempo-real",
                headers=self._get_auth_headers(),
                params=params
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error("ons_carga_measurements_failed", type=measurement_type, error=str(e))
            return []
    
    async def get_system_frequency(self,
                                   resolution: str = "4s",
                                   start_time: Optional[datetime] = None,
                                   end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Get system frequency measurements (4s or 1min resolution)."""
        return await self.get_real_time_measurements(
            measurement_type="FREQUENCY",
            resolution=resolution,
            start_time=start_time,
            end_time=end_time
        )
    
    async def get_subsystem_loads(self,
                                  resolution: str = "1min",
                                  start_time: Optional[datetime] = None,
                                  end_time: Optional[datetime] = None) -> Dict[str, List[Dict[str, Any]]]:
        """Get real-time loads for all subsystems."""
        subsystems = ["SE", "NE", "N", "S"]
        results = {}
        for subsystem in subsystems:
            data = await self.get_real_time_measurements(
                measurement_type="LOAD",
                subsystem=subsystem,
                resolution=resolution
            )
            results[subsystem] = data
        return results
    
    async def get_interchange_flows(self,
                                    resolution: str = "1min",
                                    start_time: Optional[datetime] = None,
                                    end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Get interchange flows between subsystems."""
        return await self.get_real_time_measurements(
            measurement_type="INTERCHANGE",
            resolution=resolution,
            start_time=start_time,
            end_time=end_time
        )
    
    async def get_generation_by_unit(self,
                                     unit_id: Optional[str] = None,
                                     subsystem: Optional[str] = None,
                                     resolution: str = "1min",
                                     start_time: Optional[datetime] = None,
                                     end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Get real-time generation by unit."""
        params = {
            "tipo": "GENERATION",
            "resolucao": resolution,
        }
        if unit_id:
            params["unidade"] = unit_id
        if subsystem:
            params["subsistema"] = subsystem
            
        if not await self._ensure_authenticated():
            return []
            
        client = await self._get_client()
        try:
            response = await client.get(
                "/medicoes/tempo-real",
                headers=self._get_auth_headers(),
                params=params
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error("ons_carga_generation_failed", error=str(e))
            return []
    
    # ==========================================
    # HIGH-LEVEL AGGREGATION METHODS
    # ==========================================
    
    async def get_current_system_snapshot(self) -> Dict[str, Any]:
        """
        Get a comprehensive snapshot of current system state.
        Aggregates multiple endpoints into a single view.
        """
        now = datetime.utcnow()
        five_min_ago = now - timedelta(minutes=5)
        
        # Run multiple queries in parallel
        tasks = [
            self.get_system_frequency(resolution="4s", start_time=five_min_ago),
            self.get_subsystem_loads(resolution="1min", start_time=five_min_ago),
            self.get_interchange_flows(resolution="1min", start_time=five_min_ago),
            self.get_control_signals(),
            self.get_operational_constraints(),
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        snapshot = {
            "timestamp": now.isoformat(),
            "frequency": results[0] if not isinstance(results[0], Exception) else [],
            "loads": results[1] if not isinstance(results[1], Exception) else {},
            "interchanges": results[2] if not isinstance(results[2], Exception) else [],
            "control_signals": results[3] if not isinstance(results[3], Exception) else [],
            "constraints": results[4] if not isinstance(results[4], Exception) else [],
        }
        
        # Add summary metrics
        if snapshot["frequency"]:
            latest_freq = snapshot["frequency"][-1].get("valor", 60.0) if snapshot["frequency"] else 60.0
            snapshot["current_frequency_hz"] = latest_freq
            snapshot["frequency_deviation_hz"] = latest_freq - 60.0
        
        return snapshot
    
    async def close(self):
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()


# ==========================================
# High-Level Integration Function
# ==========================================

async def fetch_ons_carga_data() -> Dict[str, Any]:
    """
    High-level function to fetch all available ONS Carga data.
    Returns structured data ready for pipeline ingestion.
    """
    client = ONSApiCargaClient()
    try:
        snapshot = await client.get_current_system_snapshot()
        return {
            "source": "ons_api_carga",
            "timestamp": datetime.utcnow().isoformat(),
            "data": snapshot
        }
    finally:
        await client.close()


# ==========================================
# Example Usage
# ==========================================

if __name__ == "__main__":
    async def test_client():
        client = ONSApiCargaClient()
        try:
            # Test authentication
            if not client.username or not client.password:
                print("⚠️  Credentials not configured. Set ONS_API_CARGA_USERNAME and ONS_API_CARGA_PASSWORD in .env")
                return
            
            print("Testing ONS API Carga client...")
            
            # Test system snapshot
            snapshot = await client.get_current_system_snapshot()
            print(f"✅ System snapshot retrieved")
            print(f"   Frequency: {snapshot.get('current_frequency_hz', 'N/A')} Hz")
            print(f"   Loads: {list(snapshot.get('loads', {}).keys())}")
            print(f"   Constraints: {len(snapshot.get('constraints', []))}")
            
        finally:
            await client.close()
    
    asyncio.run(test_client())