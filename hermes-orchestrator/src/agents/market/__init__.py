"""Market domain agents — ONS, CCEE Dados Abertos, ANEEL SIGA, BBCE Forward, Retail & Portfolios."""
from src.agents.market.ccee_market import ingest_ccee_pld_open_data, ingest_ccee_pld_historical
from src.agents.market.ons_market import sync_ons_market_summary, ingest_ons_curtailment_open_data, ingest_ons_hydrology_open_data
from src.agents.market.ons_pdo_dessem import ingest_ons_pdo_dessem
from src.agents.market.aneel_siga import ingest_aneel_siga_catalog
from src.agents.market.bbce_forward import sync_bbce_forward_curve
from src.agents.market.retail_market import (
    ensure_retail_tariffs_seeded,
    calculate_acl_migration_savings,
    OFFICIAL_DISTRIBUTOR_TARIFFS,
    BANDEIRAS_TARIFARIAS,
    CURRENT_BANDEIRA_DEFAULT,
)
from src.agents.market.portfolio_market import (
    ensure_default_portfolios_seeded,
    get_latest_plds_by_subsystem,
    calculate_portfolio_metrics,
    run_portfolio_stress_test,
)

__all__ = [
    "ingest_ccee_pld_open_data",
    "ingest_ccee_pld_historical",
    "sync_ons_market_summary",
    "ingest_ons_curtailment_open_data",
    "ingest_ons_hydrology_open_data",
    "ingest_ons_pdo_dessem",
    "ingest_aneel_siga_catalog",
    "sync_bbce_forward_curve",
    "ensure_retail_tariffs_seeded",
    "calculate_acl_migration_savings",
    "OFFICIAL_DISTRIBUTOR_TARIFFS",
    "BANDEIRAS_TARIFARIAS",
    "CURRENT_BANDEIRA_DEFAULT",
    "ensure_default_portfolios_seeded",
    "get_latest_plds_by_subsystem",
    "calculate_portfolio_metrics",
    "run_portfolio_stress_test",
]
