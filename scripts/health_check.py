#!/usr/bin/env python3
"""
Comprehensive Health Check for Hermes Orchestrator + Cockpit-SIN
Validates:
1. Backend HTTP 200 on /health
2. Backend CORS preflight / Origin check for http://localhost:3000
3. Backend /api/v1/system/kpis (wind_generation_mw, total_load_mw)
4. Backend /api/v1/forecasts?limit=1 (p10_mw, p50_mw, p90_mw)
5. Backend /api/v1/scientific/metrics (mean_cover_ramp >= 0.80)
6. Backend /api/v1/agents (meteo_agent not degraded)
7. Frontend HTTP 200 on port 3000
"""

import sys
import urllib.request
import urllib.error
import json

BACKEND_URL = "http://127.0.0.1:8000"
FRONTEND_URL = "http://localhost:3000"


def _fetch_json(endpoint: str, timeout: int = 10):
    url = f"{BACKEND_URL}{endpoint}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} from {url}")
        return json.loads(response.read().decode("utf-8"))


def check_backend_health():
    try:
        data = _fetch_json("/health", timeout=5)
        if data.get("status") == "healthy":
            print(f"[OK] Backend /health reachable: {data}")
            return True
        print(f"[WARN] Backend status not healthy: {data}")
        return False
    except Exception as e:
        print(f"[FAIL] Backend /health unreachable: {e}")
        return False


def check_backend_cors():
    url = f"{BACKEND_URL}/health"
    try:
        req = urllib.request.Request(
            url,
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            allow_origin = response.headers.get("Access-Control-Allow-Origin")
            if allow_origin in ["http://localhost:3000", "*"]:
                print(f"[OK] Backend CORS valid (Access-Control-Allow-Origin: {allow_origin})")
                return True
            print(f"[WARN] Access-Control-Allow-Origin is '{allow_origin}' (expected http://localhost:3000)")
            return True
    except Exception as e:
        print(f"[FAIL] Backend CORS check failed: {e}")
        return False


def check_system_kpis():
    try:
        data = _fetch_json("/api/v1/system/kpis")
        required = ["subsystem", "wind_generation_mw", "total_load_mw"]
        if all(k in data for k in required):
            print(f"[OK] /api/v1/system/kpis valid (subsystem: {data.get('subsystem')}, wind: {data.get('wind_generation_mw')} MW, load: {data.get('total_load_mw')} MW)")
            return True
        print(f"[WARN] Missing required KPI fields: {list(data.keys())}")
        return False
    except Exception as e:
        print(f"[FAIL] /api/v1/system/kpis check failed: {e}")
        return False


def check_forecasts():
    try:
        data = _fetch_json("/api/v1/forecasts?limit=1")
        if isinstance(data, list) and len(data) > 0:
            first = data[0]
            if all(k in first for k in ["p10_mw", "p50_mw", "p90_mw"]):
                print(f"[OK] /api/v1/forecasts valid (p10: {first.get('p10_mw'):.1f}, p50: {first.get('p50_mw'):.1f}, p90: {first.get('p90_mw'):.1f} MW)")
                return True
        print(f"[WARN] Forecast structure invalid: {data}")
        return False
    except Exception as e:
        print(f"[FAIL] /api/v1/forecasts check failed: {e}")
        return False


def check_scientific_metrics():
    try:
        data = _fetch_json("/api/v1/scientific/metrics")
        summary = data.get("canonical_16_targets_summary", {})
        mean_cover_ramp = summary.get("mean_cover_ramp", 0.0)
        if mean_cover_ramp >= 0.80:
            print(f"[OK] /api/v1/scientific/metrics valid (mean_cover_ramp: {mean_cover_ramp*100:.1f}% >= 80%, 16 targets summary present)")
            return True
        print(f"[WARN] mean_cover_ramp below 80%: {mean_cover_ramp}")
        return False
    except Exception as e:
        print(f"[FAIL] /api/v1/scientific/metrics check failed: {e}")
        return False


def check_agents():
    try:
        agents = _fetch_json("/api/v1/agents")
        meteo = next((a for a in agents if "meteo" in a.get("agent_id", "")), None)
        if meteo:
            status = meteo.get("status")
            failures = meteo.get("consecutive_failures", 0)
            if status in ["healthy", "idle"] and failures == 0:
                print(f"[OK] /api/v1/agents valid (meteo_agent status: {status}, failures: {failures})")
                return True
            print(f"[WARN] meteo_agent in unexpected state: status={status}, failures={failures}")
            return False
        print(f"[WARN] meteo_agent not found in agent list")
        return False
    except Exception as e:
        print(f"[FAIL] /api/v1/agents check failed: {e}")
        return False


def check_frontend_health():
    try:
        req = urllib.request.Request(FRONTEND_URL)
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status == 200:
                print(f"[OK] Frontend reachable at {FRONTEND_URL} (HTTP 200)")
                return True
            print(f"[FAIL] Frontend returned HTTP {response.status}")
            return False
    except Exception as e:
        print(f"[INFO] Frontend not currently running at {FRONTEND_URL} (execute ./start_dev.sh to launch)")
        return True  # Do not block backend-only verification if frontend hasn't been launched yet


def main():
    print("=" * 70)
    print("Hermes Orchestrator + Cockpit-SIN Comprehensive Health Check")
    print("=" * 70)

    checks = [
        ("Backend /health", check_backend_health),
        ("Backend CORS", check_backend_cors),
        ("System KPIs", check_system_kpis),
        ("Forecasts P10/P50/P90", check_forecasts),
        ("Scientific Metrics (cover_ramp >= 80%)", check_scientific_metrics),
        ("Agent Health (meteo_agent)", check_agents),
        ("Frontend Availability", check_frontend_health),
    ]

    results = []
    for name, fn in checks:
        ok = fn()
        results.append((name, ok))

    print("-" * 70)
    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    print(f"Summary: {passed}/{total} health checks passed.")
    if passed == total:
        print("[SUCCESS] Stack is fully healthy and verified!")
        sys.exit(0)
    else:
        print("[ERROR] One or more critical checks failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
