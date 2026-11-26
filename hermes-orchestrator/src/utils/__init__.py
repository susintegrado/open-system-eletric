"""
Hermes Orchestrator - Utility Functions
"""
import asyncio
import hashlib
import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union
from pathlib import Path
import structlog

logger = structlog.get_logger(__name__)


def generate_id(prefix: str = "") -> str:
    """Generate ULID with optional prefix."""
    from ulid import ulid
    uid = str(ulid())
    return f"{prefix}{uid}" if prefix else uid


def compute_hash(data: Union[str, bytes, Dict, List]) -> str:
    """Compute SHA256 hash of data."""
    if isinstance(data, (dict, list)):
        data = json.dumps(data, sort_keys=True, default=str)
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def ensure_dir(path: Union[str, Path]) -> Path:
    """Ensure directory exists."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_date_partitions(base_path: Path, date: datetime = None) -> Path:
    """Get partitioned path for date."""
    date = date or datetime.utcnow()
    return base_path / date.strftime("%Y/%m/%d")


def parse_datetime_safe(value: Any, tz: str = "UTC") -> Optional[datetime]:
    """Safely parse datetime from various formats."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        # Assume unix timestamp
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str):
        try:
            # Try ISO format first
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
        # Try common formats
        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"]:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
    return None


def to_utc(dt: datetime) -> datetime:
    """Convert datetime to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_duration(seconds: float) -> str:
    """Format duration in human readable format."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        return f"{seconds/60:.1f}m"
    elif seconds < 86400:
        return f"{seconds/3600:.1f}h"
    else:
        return f"{seconds/86400:.1f}d"


def bytes_to_human(size_bytes: int) -> str:
    """Format bytes to human readable."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}PB"


async def run_in_executor(func, *args, **kwargs):
    """Run sync function in thread pool."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: func(*args, **kwargs))


class AsyncCache:
    """Simple async cache with TTL."""
    
    def __init__(self, default_ttl: int = 300):
        self._cache: Dict[str, tuple] = {}  # key -> (value, expiry)
        self.default_ttl = default_ttl
    
    async def get(self, key: str) -> Any:
        if key in self._cache:
            value, expiry = self._cache[key]
            if datetime.utcnow() < expiry:
                return value
            else:
                del self._cache[key]
        return None
    
    async def set(self, key: str, value: Any, ttl: int = None):
        ttl = ttl or self.default_ttl
        expiry = datetime.utcnow() + timedelta(seconds=ttl)
        self._cache[key] = (value, expiry)
    
    async def delete(self, key: str):
        if key in self._cache:
            del self._cache[key]
    
    async def clear(self):
        self._cache.clear()


class RateLimiter:
    """Token bucket rate limiter."""
    
    def __init__(self, rate: int, per: int = 60):
        self.rate = rate
        self.per = per
        self._tokens = rate
        self.last_update = datetime.utcnow()
    
    async def acquire(self, tokens: int = 1) -> bool:
        now = datetime.utcnow()
        elapsed = (now - self.last_update).total_seconds()
        
        # Refill tokens
        self._tokens = min(self.rate, self._tokens + elapsed * self.rate / self.per)
        self.last_update = now
        
        if self._tokens >= tokens:
            self._tokens -= tokens
            return True
        return False
    
    async def wait_for(self, tokens: int = 1):
        while not await self.acquire(tokens):
            await asyncio.sleep(0.1)


class CircuitBreaker:
    """Circuit breaker for external API calls."""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type = Exception,
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open
    
    async def call(self, func, *args, **kwargs):
        if self.state == "open":
            if self.last_failure_time and \
               (datetime.utcnow() - self.last_failure_time).total_seconds() > self.recovery_timeout:
                self.state = "half-open"
            else:
                raise Exception("Circuit breaker open")
        
        try:
            result = await func(*args, **kwargs)
            if self.state == "half-open":
                self.state = "closed"
                self.failure_count = 0
            return result
        except self.expected_exception as e:
            self.failure_count += 1
            self.last_failure_time = datetime.utcnow()
            if self.failure_count >= self.failure_threshold:
                self.state = "open"
            raise


def flatten_dict(d: Dict, parent_key: str = "", sep: str = ".") -> Dict:
    """Flatten nested dictionary."""
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)


def chunk_list(lst: List, chunk_size: int) -> List[List]:
    """Split list into chunks."""
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]


async def retry_async(
    func,
    *args,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    exceptions: tuple = (Exception,),
    **kwargs,
):
    """Retry async function with exponential backoff."""
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except exceptions as e:
            last_exception = e
            if attempt < max_retries:
                delay = min(base_delay * (exponential_base ** attempt), max_delay)
                logger.warning("retry_attempt", attempt=attempt + 1, delay=delay, error=str(e))
                await asyncio.sleep(delay)
            else:
                logger.error("max_retries_exceeded", error=str(last_exception))
                raise last_exception
    
    raise last_exception