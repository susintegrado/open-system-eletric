"""
Script to populate dispatch recommendations for critical ramp events.
Populates the 'recommendations' table with optimal dispatch actions from HiGHS LP solver.
"""

import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from src.models.database import RampEvent, Recommendation
from src.agents.decision_support.decision_agents import run_dispatch_recommender
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

DB_URL = "sqlite+aiosqlite:///./jobs.db"

DEFAULT_ASSETS = [
    {"asset_id": "UHE_XINGO", "name": "UHE Xingó", "asset_type": "HYDRO", "capacity_mw": 3162, "available_mw": 1500, "response_time_min": 5, "cost_per_mwh": 45.0},
    {"asset_id": "UHE_SOBRADINHO", "name": "UHE Sobradinho", "asset_type": "HYDRO", "capacity_mw": 1050, "available_mw": 600, "response_time_min": 10, "cost_per_mwh": 50.0},
    {"asset_id": "BESS_REGISTRO", "name": "BESS Registro", "asset_type": "BESS", "capacity_mw": 30, "available_mw": 30, "response_time_min": 1, "cost_per_mwh": 15.0},
    {"asset_id": "UTE_TERMOBAHIA", "name": "UTE Termobahia", "asset_type": "THERMAL", "capacity_mw": 190, "available_mw": 150, "response_time_min": 30, "cost_per_mwh": 280.0},
]

async def populate_dispatch_recommendations():
    """Generate dispatch recommendations for critical ramp events."""
    engine = create_async_engine("sqlite+aiosqlite:///./jobs.db")
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    
    async with session_factory() as session:
        # Get critical/warning ramp events from NE wind
        stmt = (
            select(RampEvent)
            .where(
                RampEvent.subsystem == "NE",
                RampEvent.severity.in_(["CRITICAL", "WARNING"]),
            )
            .order_by(RampEvent.start_time_utc.desc())
            .limit(20)  # Top 20 critical ramps
        )
        result = await session.execute(stmt)
        ramps = result.scalars().all()
        
        print(f"Found {len(ramps)} critical/warning ramp events")
        
        for ramp in ramps:
            # Check if recommendation already exists
            existing = await session.execute(
                select(Recommendation).where(Recommendation.ramp_event_id == ramp.id)
            )
            if existing.scalar_one_or_none():
                print(f"  Skipping ramp {ramp.id} - recommendation already exists")
                continue
            
            print(f"  Generating dispatch for ramp {ramp.id} ({ramp.event_type} {ramp.severity})...")
            
            try:
                # Call the dispatch recommender
                result = await run_dispatch_recommender(
                    payload={
                        "ramp_event": {
                            "id": ramp.id,
                            "delta_power_mw": ramp.delta_power_mw,
                            "ramp_rate_mw_min": ramp.ramp_rate_mw_min,
                            "event_type": ramp.event_type,
                            "subsystem": ramp.subsystem,
                            "asset_id": ramp.asset_id or "NE_WIND_AGGREGATED",
                        },
                        "available_assets": DEFAULT_ASSETS,
                        "horizon_minutes": 60,
                    }
                )
                
                # Save recommendations
                recs = result.get("recommendations", [])
                if recs:
                    import ulid
                    from datetime import datetime, timezone
                    for rec in recs:
                        recommendation = Recommendation(
                            id=str(ulid.ULID()),
                            ramp_event_id=ramp.id,
                            asset_id=rec.get("asset_id", ""),
                            asset_name=rec.get("name", rec.get("asset_name", "")),
                            asset_type=rec.get("type", rec.get("asset_type", "")),
                            action=rec.get("action", ""),
                            mw=float(rec.get("mw", 0.0)),
                            response_time_min=float(rec.get("response_time_min", 0.0)),
                            cost_estimate=float(rec.get("total_cost", rec.get("cost_estimate", 0.0))),
                            confidence=float(rec.get("confidence", 0.8)),
                            status="pending",
                            created_at=datetime.now(timezone.utc),
                        )
                        session.add(recommendation)
                    
                    await session.commit()
                    print(f"  [OK] Saved {len(recs)} recommendations for ramp {ramp.id}")
                else:
                    print(f"  [WARN] No recommendations generated for ramp {ramp.id}")
        
            except Exception as e:
                print(f"  Error on ramp {ramp.id}: {type(e).__name__}: {e}")
                import traceback
                traceback.print_exc()

if __name__ == "__main__":
    import asyncio
    asyncio.run(populate_dispatch_recommendations())