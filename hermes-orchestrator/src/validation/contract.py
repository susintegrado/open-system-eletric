"""Unified multi-source validation contract (Fase 1 do plano ecossistema).

Formaliza em código o padrão de qualidade que validou a eólica NE, tornando-o
reutilizável para qualquer fonte (solar, hidráulica, carga). Cada execução é
persistida em ``validation_runs`` para auditoria e baseline comparativo.

Checks implementados (datasheet: docs/VALIDACAO_PADRAO.md):
  1. provenance   - todos os arquivos-fonte referenciados têm sha256 e load_status='loaded'
  2. timezone     - nenhum arquivo-fonte referenciado com source_time_basis == 'unconfirmed'
  3. completeness - calendário horário íntegro por (subsystem, technology, aggregation_level)
  4. quality      - quality_status ∈ {complete, incomplete}; flags são lista; coerência básica
  5. no_fabricate - complete ⇒ value não-nulo; incomplete ⇒ value NULL; sem negativos gravados
  6. idempotency  - sem duplicatas pela chave única; sem arquivos parcialmente carregados
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Sequence, Type

import pandas as pd
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session
from ulid import ULID

from src.config import settings
from src.models.database import DataSourceFile, GenerationObservation, LoadObservation, ValidationRun

CONTRACT_VERSION = "contract-v1"


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"check": self.name, "passed": self.passed, "detail": self.detail}


class ValidationContract:
    """Runs every data-layer check over a scoped set of observations."""

    def __init__(
        self,
        engine: Engine,
        dataset_key: str,
        observation_type: Type = GenerationObservation,
        technologies: Sequence[str] | None = None,
        subsystems: Sequence[str] | None = None,
        transform_versions: Sequence[str] | None = None,
    ) -> None:
        self.engine = engine
        self.dataset_key = dataset_key
        self.observation_type = observation_type
        self.technologies = list(technologies) if technologies else None
        self.subsystems = list(subsystems) if subsystems else None
        self.transform_versions = list(transform_versions) if transform_versions else None

    # ------------------------------------------------------------------ scoping
    def _observation_scope(self, session: Session) -> list:
        stmt = select(self.observation_type).join(
            DataSourceFile,
            self.observation_type.source_file_id == DataSourceFile.id,
        ).where(DataSourceFile.dataset_key == self.dataset_key)
        if self.technologies and hasattr(self.observation_type, 'technology'):
            stmt = stmt.where(self.observation_type.technology.in_(self.technologies))
        if self.subsystems:
            stmt = stmt.where(self.observation_type.subsystem.in_(self.subsystems))
        if self.transform_versions:
            stmt = stmt.where(self.observation_type.transform_version.in_(self.transform_versions))
        return list(session.scalars(stmt))

    def _referenced_source_files(
        self, session: Session, observations: list
    ) -> list[DataSourceFile]:
        ids = {obs.source_file_id for obs in observations}
        if not ids:
            return []
        return list(session.scalars(select(DataSourceFile).where(DataSourceFile.id.in_(ids))))

    # ------------------------------------------------------------------- checks
    def check_provenance(self, observations, source_files) -> CheckResult:
        missing_sha = [f.id for f in source_files if not f.sha256]
        not_loaded = [f.id for f in source_files if f.load_status not in ("loaded", "validated")]
        return CheckResult(
            "provenance",
            not missing_sha and not not_loaded,
            {"source_files": len(source_files), "missing_sha": missing_sha, "not_loaded": not_loaded},
        )

    def check_timezone(self, source_files) -> CheckResult:
        unconfirmed = sorted({f.id for f in source_files if f.source_time_basis == "unconfirmed"})
        return CheckResult(
            "timezone",
            not unconfirmed,
            {
                "unconfirmed_file_ids": unconfirmed,
                "basis": sorted({f.source_time_basis for f in source_files}),
            },
        )

    def check_completeness(self, observations) -> CheckResult:
        if not observations:
            return CheckResult("completeness", False, {"error": "no observations in scope"})
        # Build grouping keys based on observation type
        if hasattr(observations[0], 'technology'):
            group_keys = ["subsystem", "technology", "aggregation_level"]
        else:
            group_keys = ["subsystem", "voltage_level", "consumer_class", "aggregation_level"]
        
        df = pd.DataFrame({
            "source_timestamp": [pd.Timestamp(o.source_timestamp) for o in observations],
        })
        for key in group_keys:
            df[key] = [getattr(o, key) for o in observations]
        
        gaps: dict[str, int] = {}
        for _, group in df.groupby(group_keys, observed=True):
            ts = pd.DatetimeIndex(pd.to_datetime(group["source_timestamp"]))
            expected = pd.date_range(ts.min(), ts.max(), freq="h")
            missing = len(expected.difference(ts.unique()))
            key_str = "/".join(str(group.iloc[0][k]) for k in group_keys)
            gaps[key_str] = missing
        with_gaps = {k: v for k, v in gaps.items() if v}
        return CheckResult("completeness", not with_gaps, {"gaps_per_series": gaps})

    def check_quality(self, observations) -> CheckResult:
        if not observations:
            return CheckResult("quality", False, {"error": "no observations in scope"})
        statuses = {o.quality_status for o in observations}
        valid = statuses.issubset({"complete", "incomplete"})
        bad_flags = sum(
            1
            for o in observations
            if not isinstance(o.quality_flags, (list, tuple))
            or any(not isinstance(f, str) for f in (o.quality_flags or []))
        )
        return CheckResult(
            "quality",
            valid and bad_flags == 0,
            {
                "statuses": sorted(statuses),
                "incomplete": sum(1 for o in observations if o.quality_status == "incomplete"),
                "bad_flags": bad_flags,
            },
        )

    def check_no_fabricate(self, observations) -> CheckResult:
        negatives = [o.id for o in observations if o.value_mwmed is not None and o.value_mwmed < 0]
        complete_null = [
            o.id for o in observations if o.quality_status == "complete" and o.value_mwmed is None
        ]
        incomplete_with_value = [
            o.id
            for o in observations
            if o.quality_status == "incomplete" and o.value_mwmed is not None
        ]
        return CheckResult(
            "no_fabricate",
            not negatives and not complete_null and not incomplete_with_value,
            {
                "negative_values": negatives,
                "complete_but_null": complete_null,
                "incomplete_with_value": incomplete_with_value,
            },
        )

    def check_idempotency(self, observations, source_files) -> CheckResult:
        # Build unique key based on observation type
        if hasattr(observations[0], 'technology'):
            rows = [
                (
                    o.source_file_id,
                    o.source_timestamp,
                    o.subsystem,
                    o.technology,
                    o.aggregation_level,
                    o.transform_version,
                )
                for o in observations
            ]
        else:
            rows = [
                (
                    o.source_file_id,
                    o.source_timestamp,
                    o.subsystem,
                    o.voltage_level,
                    o.consumer_class,
                    o.aggregation_level,
                    o.transform_version,
                )
                for o in observations
            ]
        duplicates = len(rows) - len(set(rows))
        partial = [f.id for f in source_files if f.load_status not in ("loaded", "validated")]
        return CheckResult(
            "idempotency",
            duplicates == 0 and not partial,
            {"duplicate_rows": duplicates, "partial_files": partial},
        )

    # -------------------------------------------------------------------- run
    def run(self, persist: bool = True) -> dict[str, Any]:
        started = datetime.now(timezone.utc)
        with Session(self.engine) as session:
            observations = self._observation_scope(session)
            source_files = self._referenced_source_files(session, observations)
            checks = [
                self.check_provenance(observations, source_files),
                self.check_timezone(source_files),
                self.check_completeness(observations),
                self.check_quality(observations),
                self.check_no_fabricate(observations),
                self.check_idempotency(observations, source_files),
            ]
            passed = bool(observations) and all(c.passed for c in checks)
            run_id = str(ULID())
            run = ValidationRun(
                id=run_id,
                dataset_key=self.dataset_key,
                contract_version=CONTRACT_VERSION,
                started_at=started,
                finished_at=datetime.now(timezone.utc),
                checks_json={
                    "checks": [c.to_dict() for c in checks],
                    "scope": {
                        "technologies": self.technologies,
                        "subsystems": self.subsystems,
                        "transform_versions": self.transform_versions,
                    },
                },
                passed=passed,
            )
            if persist:
                session.add(run)
                session.commit()
            else:
                session.rollback()
            return {
                "validation_run_id": run_id,
                "contract_version": CONTRACT_VERSION,
                "dataset_key": self.dataset_key,
                "passed": passed,
                "observations_in_scope": len(observations),
                "checks": [c.to_dict() for c in checks],
                "persisted": persist,
            }


def _sync_database_url(database_url: str) -> str:
    url = create_engine(database_url).url
    if url.drivername.startswith("sqlite"):
        return str(url.set(drivername="sqlite"))
    raise ValueError("contract CLI currently supports SQLite databases only")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="ons:geracao-usina-2")
    parser.add_argument("--type", choices=["generation", "load"], default="generation")
    parser.add_argument("--technologies", nargs="*", default=None)
    parser.add_argument("--subsystems", nargs="*", default=None)
    parser.add_argument("--transform-versions", nargs="*", default=None)
    parser.add_argument("--dry-run", action="store_true", help="run checks but do not persist")
    parser.add_argument("--database-url", default=settings.DATABASE_URL)
    args = parser.parse_args()

    obs_type = GenerationObservation if args.type == "generation" else LoadObservation

    engine = create_engine(_sync_database_url(args.database_url))
    try:
        contract = ValidationContract(
            engine,
            dataset_key=args.dataset,
            observation_type=obs_type,
            technologies=args.technologies,
            subsystems=args.subsystems,
            transform_versions=args.transform_versions,
        )
        result = contract.run(persist=not args.dry_run)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        if not result["passed"]:
            raise SystemExit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()