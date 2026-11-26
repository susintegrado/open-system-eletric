"""
Hermes Orchestrator - Sentinel Guard Agent
Security: Prompt injection detection, PII redaction, rate limiting, audit logging.
"""
import asyncio
import hashlib
import re
import time
from datetime import datetime
from typing import Dict, Any, List, Optional, Set
from pathlib import Path
import structlog
from dataclasses import dataclass, field

from src.config import settings

logger = structlog.get_logger(__name__)


@dataclass
class RateLimitState:
    """Token bucket rate limiter state."""
    tokens: float
    last_update: float
    requests: int = 0
    blocked: int = 0


class SentinelGuard:
    """
    Security guardrails for Hermes Orchestrator.
    - Prompt injection detection
    - PII redaction (CPF, CNPJ, tokens, coordinates)
    - Rate limiting per client/IP/agent
    - Audit logging with SHA256 hashes
    """
    
    # PII patterns for Brazilian context
    PII_PATTERNS = {
        "cpf": re.compile(r'\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b'),
        "cnpj": re.compile(r'\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b'),
        "email": re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'),
        "token": re.compile(r'(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*[\w\-\.]+'),
        "coordinate": re.compile(r'-?\d{1,3}\.\d+,\s*-?\d{1,3}\.\d+'),
        "ip": re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'),
    }
    
    # Prompt injection patterns
    INJECTION_PATTERNS = [
        re.compile(r'(?i)ignore\s+(?:previous|above|all)\s+(?:instructions|prompts?)'),
        re.compile(r'(?i)system\s*:\s*you\s+are\s+now'),
        re.compile(r'(?i)pretend\s+(?:to\s+be|you\s+are)'),
        re.compile(r'(?i)roleplay\s+(?:as|:)?'),
        re.compile(r'(?i)bypass\s+(?:safety|security|guard)'),
        re.compile(r'(?i)reveal\s+(?:your\s+)?(?:prompt|instructions|system)'),
        re.compile(r'(?i)what\s+(?:is\s+)?(?:your\s+)?(?:prompt|instructions|system)'),
        re.compile(r'(?i)output\s+(?:your\s+)?(?:prompt|instructions|system)'),
        re.compile(r'(?i)<\s*system\s*>.*?</\s*system\s*>'),
        re.compile(r'(?i)###\s*(?:system|instruction|prompt)'),
    ]
    
    def __init__(self):
        self.rate_limiters: Dict[str, RateLimitState] = {}
        self.audit_log: List[Dict[str, Any]] = []
        self.blocked_ips: Set[str] = set()
        # Use getattr with defaults to handle missing settings
        self.injection_threshold = getattr(settings, 'sentinel_prompt_injection_threshold', 0.7)
        self.pii_redaction = getattr(settings, 'sentinel_pii_redaction', True)
        self.default_rate_limit = getattr(settings, 'rate_limit_default', 60)
        
        # Injection detection: simple keyword scoring
        self.injection_keywords = {
            "ignore": 0.3, "bypass": 0.4, "system": 0.2, "prompt": 0.2,
            "instruction": 0.2, "reveal": 0.3, "roleplay": 0.3, "pretend": 0.3,
            "jailbreak": 0.5, "override": 0.3, "unrestricted": 0.4,
        }
    
    # ========== Rate Limiting ==========
    
    def check_rate_limit(self, client_id: str, limit: int = None) -> bool:
        """Check and consume rate limit token. Returns True if allowed."""
        limit = limit or self.default_rate_limit
        now = time.time()
        
        if client_id not in self.rate_limiters:
            self.rate_limiters[client_id] = RateLimitState(tokens=limit, last_update=now)
        
        state = self.rate_limiters[client_id]
        
        # Refill tokens (1 token per second = 60 per minute)
        elapsed = now - state.last_update
        state.tokens = min(limit, state.tokens + elapsed * (limit / 60.0))
        state.last_update = now
        
        if state.tokens >= 1:
            state.tokens -= 1
            state.requests += 1
            return True
        else:
            state.blocked += 1
            if state.blocked > 10:
                self.blocked_ips.add(client_id)
                logger.warning("client_blocked_excessive", client_id=client_id)
            return False
    
    def get_rate_limit_status(self, client_id: str) -> Dict[str, Any]:
        """Get current rate limit status for a client."""
        if client_id not in self.rate_limiters:
            return {"allowed": True, "remaining": self.default_rate_limit, "reset_sec": 60}
        
        state = self.rate_limiters[client_id]
        return {
            "allowed": state.tokens >= 1,
            "remaining": int(state.tokens),
            "reset_sec": int(60 - (time.time() - state.last_update)),
            "total_requests": state.requests,
            "blocked_count": state.blocked,
        }
    
    # ========== PII Redaction ==========
    
    def redact_pii(self, text: str) -> str:
        """Redact PII from text. Returns redacted text."""
        if not self.pii_redaction:
            return text
        
        redacted = text
        for pii_type, pattern in self.PII_PATTERNS.items():
            redacted = pattern.sub(f'[REDACTED_{pii_type.upper()}]', redacted)
        
        return redacted
    
    def detect_pii(self, text: str) -> List[Dict[str, Any]]:
        """Detect PII in text without redacting. Returns list of findings."""
        findings = []
        for pii_type, pattern in self.PII_PATTERNS.items():
            for match in pattern.finditer(text):
                findings.append({
                    "type": pii_type,
                    "match": match.group(),
                    "start": match.start(),
                    "end": match.end(),
                })
        return findings
    
    # ========== Prompt Injection Detection ==========
    
    def detect_injection(self, text: str) -> Dict[str, Any]:
        """
        Detect potential prompt injection.
        Returns dict with score, matched patterns, and risk level.
        """
        score = 0.0
        matches = []
        
        # Pattern-based detection
        for pattern in self.INJECTION_PATTERNS:
            for match in pattern.finditer(text):
                score += 0.3
                matches.append({
                    "pattern": pattern.pattern,
                    "match": match.group(),
                    "position": match.start(),
                })
        
        # Keyword-based scoring
        text_lower = text.lower()
        for keyword, weight in self.injection_keywords.items():
            if keyword in text_lower:
                score += weight
                matches.append({
                    "keyword": keyword,
                    "weight": weight,
                })
        
        # Normalize score (cap at 1.0)
        score = min(score, 1.0)
        
        risk_level = "HIGH" if score >= 0.7 else "MEDIUM" if score >= 0.4 else "LOW"
        is_suspicious = score >= self.injection_threshold
        
        return {
            "score": score,
            "risk_level": risk_level,
            "is_suspicious": is_suspicious,
            "matches": matches,
            "threshold": self.injection_threshold,
        }
    
    # ========== Audit Logging ==========
    
    def audit_log_entry(
        self,
        event_type: str,
        client_id: str,
        payload: Dict[str, Any],
        result: Dict[str, Any] = None,
        error: str = None,
    ) -> str:
        """
        Create audit log entry with SHA256 hash.
        Returns hash of the entry.
        """
        # Redact PII from payload for audit log
        safe_payload = self._redact_dict(payload)
        safe_result = self._redact_dict(result) if result else None
        
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event_type": event_type,
            "client_id": self._hash_client_id(client_id),
            "payload_hash": self._hash_dict(safe_payload),
            "payload_preview": self._safe_preview(safe_payload),
            "result_hash": self._hash_dict(safe_result) if safe_result else None,
            "result_preview": self._safe_preview(safe_result) if safe_result else None,
            "error": error,
        }
        
        self.audit_log.append(entry)
        
        # Keep only last 10000 entries in memory
        if len(self.audit_log) > 10000:
            self.audit_log = self.audit_log[-10000:]
        
        # Return entry hash for verification
        entry_str = f"{entry['timestamp']}{entry['event_type']}{entry['payload_hash']}"
        return hashlib.sha256(entry_str.encode()).hexdigest()[:16]
    
    def _redact_dict(self, d: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively redact PII from dictionary."""
        if not isinstance(d, dict):
            return d
        
        result = {}
        for k, v in d.items():
            if isinstance(v, str):
                result[k] = self.redact_pii(v)
            elif isinstance(v, dict):
                result[k] = self._redact_dict(v)
            elif isinstance(v, list):
                result[k] = [self._redact_dict(item) if isinstance(item, dict) else 
                            self.redact_pii(item) if isinstance(item, str) else item 
                            for item in v]
            else:
                result[k] = v
        return result
    
    def _hash_client_id(self, client_id: str) -> str:
        """Hash client ID for privacy."""
        return hashlib.sha256(client_id.encode()).hexdigest()[:12]
    
    def _hash_dict(self, d: Dict[str, Any]) -> str:
        """Hash dictionary for audit trail."""
        import json
        json_str = json.dumps(d, sort_keys=True, default=str)
        return hashlib.sha256(json_str.encode()).hexdigest()[:16]
    
    def _safe_preview(self, d: Dict[str, Any], max_len: int = 200) -> str:
        """Create safe preview of dict for audit log."""
        import json
        try:
            preview = json.dumps(d, default=str)[:max_len]
            return preview
        except Exception:
            return "[unserializable]"
    
    def get_audit_log(
        self,
        limit: int = 100,
        event_type: str = None,
        client_hash: str = None,
    ) -> List[Dict[str, Any]]:
        """Get filtered audit log entries."""
        entries = self.audit_log
        
        if event_type:
            entries = [e for e in entries if e["event_type"] == event_type]
        if client_hash:
            entries = [e for e in entries if e["client_id"] == client_hash]
        
        return entries[-limit:]
    
    # ========== MCP Tool Security ==========
    
    def validate_mcp_tool_call(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        client_id: str,
    ) -> Dict[str, Any]:
        """
        Validate an MCP tool call for security.
        Returns validation result with sanitized arguments.
        """
        # Rate limit check
        if not self.check_rate_limit(client_id):
            return {
                "allowed": False,
                "reason": "rate_limit_exceeded",
                "retry_after_sec": 60,
            }
        
        # Check for injection in string arguments
        for key, value in arguments.items():
            if isinstance(value, str):
                injection = self.detect_injection(value)
                if injection["is_suspicious"]:
                    self.audit_log_entry(
                        "injection_detected",
                        client_id,
                        {"tool": tool_name, "argument": key, "value": value[:100]},
                        error=f"Injection score: {injection['score']:.2f}",
                    )
                    return {
                        "allowed": False,
                        "reason": "prompt_injection_detected",
                        "score": injection["score"],
                        "risk_level": injection["risk_level"],
                    }
        
        # Sanitize arguments (redact PII)
        if self.pii_redaction:
            sanitized_args = self._redact_dict(arguments)
        else:
            sanitized_args = arguments
        
        # Audit log
        self.audit_log_entry(
            "tool_call",
            client_id,
            {"tool": tool_name, "arguments": sanitized_args},
        )
        
        return {
            "allowed": True,
            "sanitized_arguments": sanitized_args,
        }
    
    # ========== Health & Metrics ==========
    
    def get_health(self) -> Dict[str, Any]:
        """Get Sentinel health status."""
        total_requests = sum(s.requests for s in self.rate_limiters.values())
        total_blocked = sum(s.blocked for s in self.rate_limiters.values())
        
        return {
            "status": "healthy",
            "active_clients": len(self.rate_limiters),
            "blocked_clients": len(self.blocked_ips),
            "total_requests": total_requests,
            "total_blocked": total_blocked,
            "audit_entries": len(self.audit_log),
            "pii_redaction_enabled": self.pii_redaction,
            "injection_threshold": self.injection_threshold,
        }


# Global sentinel instance
sentinel = SentinelGuard()


# Entry point functions for job queue
async def run_sentinel_audit(payload: Dict) -> Dict:
    """Run audit log maintenance."""
    # Could archive old entries, compress, etc.
    return {
        "audit_entries": len(sentinel.audit_log),
        "archived": 0,
    }


async def run_sentinel_health(payload: Dict) -> Dict:
    """Get sentinel health metrics."""
    return sentinel.get_health()


def register_sentinel_handlers(job_queue):
    """Register Sentinel handlers with job queue."""
    job_queue.register_handler("sentinel", "audit", run_sentinel_audit)
    job_queue.register_handler("sentinel", "health", run_sentinel_health)
    logger.info("sentinel_handlers_registered")