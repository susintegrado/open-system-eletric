"""
Hermes Orchestrator — Curated NetZero Brasil (NZB) Catalog & Audit Metadata (Fase 2 Sprint 1)

Provides:
1. Canonical scenario curation (`CURATED_NZB_SCENARIOS`): maps official NZB10 / H2 / Conference
   scenarios from `nzb_scenarios` to clean scientific labels, preventing raw draft names
   (e.g. "Cenário Teste 7", "Scenario 19") from leaking to the UI or LLM agent.
2. Official 38-parameter catalog (`NZB_PARAMETERS_CATALOG`): anchored in
   `User_Input_variables_NZBv1.0.xlsx` (sheet 'To platform', E002), documenting the
   omission of Parameter ID 3 ("Global warming level" in static UI `component_script.js`)
   and the unpacking of Parameter ID 2 into keys '40' (Energy/IPPU/Waste cap) and '41' (AFOLU cap).
3. Hydro basin zoning audit metadata (`HYDRO_BASINS_AUDIT_META`): documents E003 (16 basins in
   Manual v1.03 p. 5 & Mass Report Table 39 p. 125, which includes Paraguaçu) vs. E004 (15 basins
   implemented in MacroEnergy.jl, Mass Report p. 22 & Table 67 p. 275).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.database import (
    NZBScenario,
    NZBScenarioSelection,
    NZBOverview,
    NZBCapacitySeries,
)


# ==============================================================================
# 1. CURATED SCENARIOS CATALOG (10 Official NZB10 + H2 Green + Conference)
# ==============================================================================

CURATED_NZB_SCENARIOS: List[Dict[str, Any]] = [
    {
        "code": "NZB10_EP",
        "short_label": "NZB10 EP",
        "scenario_id": "641a38c2-6b6f-4cab-b37e-c2fb4eb282df",
        "canonical_name": "NZB10 EP — Energia Carrega o Piano",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Descarbonização profunda liderada pelo setor elétrico e energético (cap energético -500 MtCO2e, "
            "AFOLU +500 MtCO2e), exigindo máxima expansão solar (~303,2 GW), eólica (~104,8 GW) e BESS (~78,9 GW) em 2050."
        ),
    },
    {
        "code": "NZB10_NZ40",
        "short_label": "NZB10 NZ40",
        "scenario_id": "52d2c6b9-0ac2-4883-a593-038a330a6469",
        "canonical_name": "NZB10 NZ40 — Net Zero 2040, Ambição Máxima",
        "family": "NZB10",
        "net_zero_year": 2040,
        "is_flagship": True,
        "description": (
            "Antecipação da neutralidade climática para 2040 com emissões acumuladas fortemente negativas "
            "(-15,89 GtCO2e), combinando eletrificação acelerada, controle de desmatamento e expansão renovável."
        ),
    },
    {
        "code": "NZB10_BE",
        "short_label": "NZB10 BE",
        "scenario_id": "bd5f8e47-a658-4951-9c63-088bae38d7a5",
        "canonical_name": "NZB10 BE — Bioeconomia com BECCS",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Rota intensiva em bioenergia, restauração florestal e captura e armazenamento geológico de carbono "
            "(BECCS nas 10 bacias sedimentares), atingindo -10,34 GtCO2e acumulados."
        ),
    },
    {
        "code": "NZB10_PV",
        "short_label": "NZB10 PV",
        "scenario_id": "0c7cd36b-d911-45b5-b607-856689aa2201",
        "canonical_name": "NZB10 PV — Políticas Vigentes",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Cenário de referência (baseline regulatório) mantendo o ritmo atual de políticas climáticas e "
            "expansão planejada (PDE/PNE), resultando em emissões líquidas positivas (+1,75 GtCO2e)."
        ),
    },
    {
        "code": "NZB10_SU",
        "short_label": "NZB10 SU",
        "scenario_id": "6a31fa8f-e8e6-432e-ad06-648c47a43cd3",
        "canonical_name": "NZB10 SU — Suficiência",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Mitigação apoiada em mudanças comportamentais, eficiência energética máxima, mobilidade sustentável "
            "e economia circular, reduzindo a pressão por expansão de infraestrutura elétrica."
        ),
    },
    {
        "code": "NZB10_CP",
        "short_label": "NZB10 CP",
        "scenario_id": "4353d0a8-a100-47c4-8401-b28b13b04001",
        "canonical_name": "NZB10 CP — Crescimento com Petróleo",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Alto crescimento econômico (PIB Upper MME) mantendo expansão da produção de petróleo para "
            "exportação e compensando emissões domésticas via uso da terra e renováveis."
        ),
    },
    {
        "code": "NZB10_SD",
        "short_label": "NZB10 SD",
        "scenario_id": "e74c4fbd-bae0-43c2-bd2f-edf9c4336c29",
        "canonical_name": "NZB10 SD — Sem CCS, Demanda Enxuta",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Restrição total ao armazenamento geológico de CO2 (CCS proibido), exigindo eletrificação direta, "
            "demanda enxuta e remoções florestais (-10,01 GtCO2e acumulados)."
        ),
    },
    {
        "code": "NZB10_FP",
        "short_label": "NZB10 FP",
        "scenario_id": "00bd791a-57d5-4780-8fac-a8caf2f47856",
        "canonical_name": "NZB10 FP — Floresta Carrega o Piano",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Alocação prioritária do esforço de mitigação no setor AFOLU (desmatamento zero e restauração "
            "florestal em larga escala via MAgPIE/SEALS), aliviando o cap do setor energético."
        ),
    },
    {
        "code": "NZB10_OR",
        "short_label": "NZB10 OR",
        "scenario_id": "fff56efd-aae5-4f4e-bc3c-24b1b6327d2c",
        "canonical_name": "NZB10 OR — Oferta Restrita",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Cenário de estresse de oferta com restrições socioambientais severas à expansão de novas "
            "hidrelétricas e parques eólicos/solares em áreas sensíveis (solar 61,7 GW e eólica 75,7 GW em 2050)."
        ),
    },
    {
        "code": "NZB10_UP",
        "short_label": "NZB10 UP",
        "scenario_id": "43a07a18-1a12-418b-bb27-15b29d4b6d1f",
        "canonical_name": "NZB10 UP — Uso da Terra Carrega o Piano",
        "family": "NZB10",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "10º cenário da família principal: intensificação agropecuária (ABC+ / recuperação total de pastagens) "
            "e uso da terra absorvendo emissões residuais com forte expansão fotovoltaica (287,2 GW em 2050)."
        ),
    },
    {
        "code": "NZB_H2_INSITU",
        "short_label": "NZB H₂ Verde",
        "scenario_id": "4208999a-028b-4873-8c74-9fb6abb97c37",
        "canonical_name": "NZB H₂ — Hidrogênio Verde In Situ (Alta Renovável)",
        "family": "SPECIAL",
        "net_zero_year": 2050,
        "is_flagship": True,
        "description": (
            "Metodologia in situ para hidrogênio verde industrial com elevada expansão combinada em 2050: "
            "Solar 297,9 GW, Eólica 132,6 GW e BESS 65,8 GW (referência D10 do Plano v4.0)."
        ),
    },
    {
        "code": "NZB_CONF_07",
        "short_label": "NZB Conf. 07",
        "scenario_id": "42f52afc-79ca-460a-8651-13657e040b7a",
        "canonical_name": "NZB Conferência 07 — Alta Eólica (140,3 GW)",
        "family": "CONFERENCE",
        "net_zero_year": 2050,
        "is_flagship": False,
        "description": (
            "Cenário oficial de conferência com alta penetração eólica (140,3 GW) e solar (291,2 GW) em 2050 "
            "e restrição à expansão hidrelétrica (100,6 GW)."
        ),
    },
    {
        "code": "NZB_CONF_10",
        "short_label": "NZB Conf. 10",
        "scenario_id": "1e54cba3-4e44-4ec8-91af-24cb8f921993",
        "canonical_name": "NZB Conferência 10 — Remoção Líquida (-20,3 GtCO₂e)",
        "family": "CONFERENCE",
        "net_zero_year": 2040,
        "is_flagship": False,
        "description": (
            "Cenário oficial de conferência focado em emissões negativas profundas (-20,27 GtCO2e) "
            "com 264,6 GW solares, 97,8 GW eólicos e 53,9 GW de armazenamento em baterias."
        ),
    },
]

# Fast lookup maps
SCENARIO_BY_ID: Dict[str, Dict[str, Any]] = {
    item["scenario_id"]: item for item in CURATED_NZB_SCENARIOS
}

SCENARIO_BY_CODE: Dict[str, Dict[str, Any]] = {}
for _item in CURATED_NZB_SCENARIOS:
    SCENARIO_BY_CODE[_item["code"].upper()] = _item
    SCENARIO_BY_CODE[_item["short_label"].upper()] = _item
    # Short aliases: EP, BE, NZ40, PV, SU, CP, SD, FP, OR, UP, H2
    _suffix = _item["code"].replace("NZB10_", "").replace("NZB_", "")
    SCENARIO_BY_CODE[_suffix.upper()] = _item
SCENARIO_BY_CODE["H2"] = SCENARIO_BY_CODE["H2_INSITU"]

# Known draft duplicates in jobs.db mapped to their canonical counterpart
DRAFT_TO_CANONICAL_MAP: Dict[str, str] = {
    "dca35760-1522-4277-bbfe-7b0ea6d1838e": "42f52afc-79ca-460a-8651-13657e040b7a",  # Cenário Teste 7 -> Conf 7
    "1d8cf558-8201-4566-94d6-27e52310076c": "42f52afc-79ca-460a-8651-13657e040b7a",  # Scenario 7 -> Conf 7
    "87174455-8345-48e2-b461-a2cd38afe349": "1e54cba3-4e44-4ec8-91af-24cb8f921993",  # Scenario 10 -> Conf 10
    "6bcf5564-8ea7-4486-9bee-6504623fa8b8": "0fb3e0f5-5a76-494c-b75b-c04c4e567a84",  # Cenário Review 40 -> Scenario 40
    "5f2faf1a-939c-4e5d-9361-a274a4ebe140": "b6e09123-da59-4638-8d9d-1a345e92d9c1",  # Cenário Teste 32 -> Scenario 32
}

# Curated target scenarios for operational stress testing (replaces draft UUIDs in nzb_stress.py)
CURATED_TARGET_SCENARIO_IDS: List[str] = [
    s["scenario_id"] for s in CURATED_NZB_SCENARIOS if s["is_flagship"]
]


# ==============================================================================
# 2. OFFICIAL 38 PARAMETERS CATALOG (E002: User_Input_variables_NZBv1.0.xlsx)
# ==============================================================================

AUDIT_NOTE_ID3_OMITTED: Dict[str, Any] = {
    "parameter_id": "3",
    "status": "OMITTED_IN_MACRO_SPREADSHEET",
    "evidence_id": "E002",
    "static_site_title": "Nível de aquecimento global (1,5°C / 2°C / 3°C / 4°C)",
    "explanation": (
        "O site institucional anuncia '39 variáveis em 8 categorias' e exibe '03 — Nível de aquecimento global' "
        "no script estático (`component_script.js`), mas a planilha oficial da plataforma (`User_Input_variables_NZBv1.0.xlsx`, "
        "aba 'To platform') e o banco de otimização MACRO pulam do ID 2 direto para o ID 4, totalizando 38 variáveis efetivas. "
        "Além disso, na API `/api/scenarios`, a variável 2 (sliders de emissões) é desdobrada nas chaves extras '40' (cap Energia/IPPU/Waste) e '41' (cap AFOLU)."
    ),
}

NZB_PARAMETERS_CATALOG: Dict[str, Dict[str, Any]] = {
    "1": {
        "id": "1",
        "category": "General assumptions",
        "category_pt": "Premissas Gerais",
        "name": "NetZero year",
        "name_pt": "Ano NetZero",
        "options": {"A": "2040", "B": "2045", "C": "2050"},
    },
    "2": {
        "id": "2",
        "category": "General assumptions",
        "category_pt": "Premissas Gerais",
        "name": "Net emissions caps",
        "name_pt": "Teto líquido de emissões (AFOLU vs. Energia/IPPU/Resíduos)",
        "options": {"A": "Slider bidirecional (MtCO2e AFOLU / Energia+IPPU+Resíduos)"},
    },
    "3": {
        "id": "3",
        "category": "General assumptions",
        "category_pt": "Premissas Gerais",
        "name": "[OMITTED IN PLATFORM v1.0] Global warming level",
        "name_pt": "[OMITIDO NA PLATAFORMA v1.0] Nível de aquecimento global",
        "is_omitted": True,
        "audit_note": AUDIT_NOTE_ID3_OMITTED["explanation"],
        "options": {},
    },
    "4": {
        "id": "4",
        "category": "General assumptions",
        "category_pt": "Premissas Gerais",
        "name": "National economic growth",
        "name_pt": "Crescimento econômico nacional (PIB MME)",
        "options": {"A": "Lower (PDE/PNE inferior / SSP3)", "B": "Reference (PDE/PNE referência / SSP2)", "C": "Upper (PDE/PNE superior / SSP1)"},
    },
    "5": {
        "id": "5",
        "category": "Natural vegetation, protected areas and forestry",
        "category_pt": "Vegetação Nativa, Áreas Protegidas e Silvicultura",
        "name": "Natural vegetation",
        "name_pt": "Controle de desmatamento em vegetação nativa",
        "options": {"A": "No deforestation control", "B": "Forest Code implementation (zero illegal)", "C": "Additional reduction in deforestation"},
    },
    "6": {
        "id": "6",
        "category": "Natural vegetation, protected areas and forestry",
        "category_pt": "Vegetação Nativa, Áreas Protegidas e Silvicultura",
        "name": "Protected areas",
        "name_pt": "Expansão de áreas protegidas",
        "options": {"A": "No new protected areas from 2024 onwards", "B": "30% of all land and sea protected by 2030 (30x30)", "C": "50% of the Earth protected by 2050 (Half-Earth)"},
    },
    "7": {
        "id": "7",
        "category": "Natural vegetation, protected areas and forestry",
        "category_pt": "Vegetação Nativa, Áreas Protegidas e Silvicultura",
        "name": "Forestry",
        "name_pt": "Florestamento / Silvicultura comercial",
        "options": {"A": "No prescribed forestry afforestation", "B": "Moderate forestry afforestation", "C": "Ambitious forestry afforestation"},
    },
    "8": {
        "id": "8",
        "category": "Agriculture and livestock",
        "category_pt": "Agropecuária",
        "name": "Cropland management systems",
        "name_pt": "Sistemas de manejo de lavouras",
        "options": {"A": "Historical trend", "B": "Implementation of ABC+ and Brazil Climate Plan", "C": "High adoption of no-tillage (80% by 2035)", "D": "Constant"},
    },
    "9": {
        "id": "9",
        "category": "Agriculture and livestock",
        "category_pt": "Agropecuária",
        "name": "Nitrogen use efficiency (NUE)",
        "name_pt": "Eficiência no uso de nitrogênio (NUE)",
        "options": {"A": "Moderate improvement (+5 p.p.)", "B": "Accelerated improvement (+10 p.p.)", "C": "Full uptake of advanced nutrient management (+15 p.p.)"},
    },
    "10": {
        "id": "10",
        "category": "Agriculture and livestock",
        "category_pt": "Agropecuária",
        "name": "Dietary patterns",
        "name_pt": "Padrões alimentares",
        "options": {"A": "Middle-of-the-road (SSP2)", "B": "Sustainability-oriented (SSP1)", "C": "Sustainability-oriented + EAT-Lancet flexitarian diet"},
    },
    "11": {
        "id": "11",
        "category": "Agriculture and livestock",
        "category_pt": "Agropecuária",
        "name": "Pasture condition dynamics",
        "name_pt": "Dinâmica de qualidade de pastagens",
        "options": {"A": "Historical trend", "B": "ABC+ and Climate Plan (30 Mha restored by 2030)", "C": "100% well-managed pastures by 2035", "D": "Constant"},
    },
    "12": {
        "id": "12",
        "category": "Agriculture and livestock",
        "category_pt": "Agropecuária",
        "name": "Manure management systems",
        "name_pt": "Manejo de dejetos animais",
        "options": {"A": "Constant", "B": "Moderate transition", "C": "Accelerated transition (anaerobic digesters)"},
    },
    "13": {
        "id": "13",
        "category": "Agriculture and livestock",
        "category_pt": "Agropecuária",
        "name": "Agriculture exports",
        "name_pt": "Exportações agropecuárias",
        "options": {"A": "Flexible", "B": "Fixed at 2025 levels"},
    },
    "14": {
        "id": "14",
        "category": "Transport energy demand",
        "category_pt": "Demanda de Energia no Transporte",
        "name": "Urban mobility",
        "name_pt": "Mobilidade urbana",
        "options": {"A": "Business as usual (ITDP 2024)", "B": "Improved urban mobility / Mode shift"},
    },
    "15": {
        "id": "15",
        "category": "Transport energy demand",
        "category_pt": "Demanda de Energia no Transporte",
        "name": "Vehicle electrification",
        "name_pt": "Eletrificação da frota de veículos",
        "options": {"A": "Slow", "B": "Medium", "C": "Fast"},
    },
    "16": {
        "id": "16",
        "category": "Industry energy demand",
        "category_pt": "Demanda de Energia na Indústria",
        "name": "Industrial activity",
        "name_pt": "Nível de atividade industrial",
        "options": {"A": "Current trend", "B": "Increased (Nova Indústria Brasil - NIB)"},
    },
    "17": {
        "id": "17",
        "category": "Industry energy demand",
        "category_pt": "Demanda de Energia na Indústria",
        "name": "Industrial energy efficiency",
        "name_pt": "Eficiência energética industrial",
        "options": {"A": "Current trend", "B": "Increased (Nova Indústria Brasil - NIB)"},
    },
    "18": {
        "id": "18",
        "category": "Industry energy demand",
        "category_pt": "Demanda de Energia na Indústria",
        "name": "Industrial energy transition",
        "name_pt": "Transição energética industrial (H2 + CCUS)",
        "options": {"A": "Low", "B": "High"},
    },
    "19": {
        "id": "19",
        "category": "Buildings energy demand",
        "category_pt": "Demanda de Energia em Edificações",
        "name": "Sectoral energy-efficient equipment",
        "name_pt": "Eficiência de equipamentos em edificações",
        "options": {"A": "United for Efficiency (U4E) [lower]", "B": "United for Efficiency (U4E) [medium]", "C": "Best European Union [higher]"},
    },
    "20": {
        "id": "20",
        "category": "Buildings energy demand",
        "category_pt": "Demanda de Energia em Edificações",
        "name": "Buildings electrification",
        "name_pt": "Eletrificação térmica de edificações",
        "options": {"A": "25% electrification in heat processes", "B": "50% electrification in heat processes", "C": "Fuel ban in cooking and heat processes (100%)"},
    },
    "21": {
        "id": "21",
        "category": "Buildings energy demand",
        "category_pt": "Demanda de Energia em Edificações",
        "name": "Buildings efficiency & behavioral change",
        "name_pt": "Eficiência construtiva e mudança comportamental",
        "options": {"A": "Lower (-5% in 2050)", "B": "Medium (-10% in 2050)", "C": "Higher (-30% in 2050)"},
    },
    "22": {
        "id": "22",
        "category": "Buildings energy demand",
        "category_pt": "Demanda de Energia em Edificações",
        "name": "Data center electricity demand",
        "name_pt": "Demanda elétrica de Data Centers e IA",
        "options": {"A": "Reference (13.4 GW by 2038, PUE 1.4)", "B": "Rapid expansion"},
    },
    "23": {
        "id": "23",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Fossil fuel utilization",
        "name_pt": "Utilização de combustíveis fósseis",
        "options": {"A": "Continued fossil fuel use is allowed", "B": "Fossil gasoline and diesel eliminated by 2050"},
    },
    "24": {
        "id": "24",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Fossil fuel wholesale prices",
        "name_pt": "Preços de atacado de combustíveis fósseis",
        "options": {"A": "Lower", "B": "Middle range", "C": "Higher"},
    },
    "25": {
        "id": "25",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Energy supply technology innovation",
        "name_pt": "Ritmo de inovação e queda de CAPEX energético",
        "options": {"A": "Slower", "B": "Mid-range", "C": "Faster"},
    },
    "26": {
        "id": "26",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Biofuels",
        "name_pt": "Política de biocombustíveis",
        "options": {"A": "Fixed", "B": "Fuel of the Future Law (Lei do Combustível do Futuro)"},
    },
    "27": {
        "id": "27",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Hydropower plants",
        "name_pt": "Expansão de usinas hidrelétricas",
        "options": {"A": "New hydro construction allowed (fio d'água + reservatório)", "B": "No new hydro with reservoir allowed (apenas fio d'água)", "C": "No new hydro construction allowed"},
    },
    "28": {
        "id": "28",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Fossil thermal power plants",
        "name_pt": "Usinas termelétricas fósseis",
        "options": {"A": "All options unrestricted", "B": "Coal phase out", "C": "Natural gas expansion allowed, but capped", "D": "All options restricted"},
    },
    "29": {
        "id": "29",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Nuclear power plants",
        "name_pt": "Usinas nucleares",
        "options": {"A": "No life extensions or new capacity", "B": "Life extensions, but no new capacity", "C": "Life extension and new capacity allowed, but capped"},
    },
    "30": {
        "id": "30",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Solar and wind power",
        "name_pt": "Restrições territoriais à expansão Solar e Eólica",
        "options": {"A": "Less constrained (variable 6 option 'a')", "B": "More constrained (variable 6 options 'b' or 'c')"},
    },
    "31": {
        "id": "31",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Rooftop solar deployment",
        "name_pt": "Expansão de geração distribuída (Solar em telhados)",
        "options": {"A": "Reference", "B": "Medium", "C": "High"},
    },
    "32": {
        "id": "32",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Oil production",
        "name_pt": "Produção nacional de petróleo",
        "options": {"A": "Expansion", "B": "Current policies", "C": "Production for domestic market only"},
    },
    "33": {
        "id": "33",
        "category": "Energy supply system",
        "category_pt": "Sistema de Oferta de Energia",
        "name": "Underground CO2 storage",
        "name_pt": "Armazenamento geológico de CO2 (CCS/BECCS)",
        "options": {"A": "Not allowed", "B": "Allowed (standard annual potential)", "C": "Allowed, with higher estimated annual potential"},
    },
    "34": {
        "id": "34",
        "category": "Waste",
        "category_pt": "Resíduos e Saneamento",
        "name": "Waste generation and prevention",
        "name_pt": "Geração e prevenção de resíduos sólidos",
        "options": {"A": "Strong growth (global BAU)", "B": "Implementation of prevention measures", "C": "Constant", "D": "Circular economy"},
    },
    "35": {
        "id": "35",
        "category": "Waste",
        "category_pt": "Resíduos e Saneamento",
        "name": "Recycling",
        "name_pt": "Reciclagem de resíduos",
        "options": {"A": "Historical trend", "B": "Partial PLANARES implementation", "C": "PLANARES implementation", "D": "Circular economy"},
    },
    "36": {
        "id": "36",
        "category": "Waste",
        "category_pt": "Resíduos e Saneamento",
        "name": "Biological treatment",
        "name_pt": "Tratamento biológico de resíduos (PLANARO)",
        "options": {"A": "Historical trend", "B": "Partial PLANARES implementation", "C": "PLANARO implementation", "D": "Circular economy"},
    },
    "37": {
        "id": "37",
        "category": "Waste",
        "category_pt": "Resíduos e Saneamento",
        "name": "Landfill gas collection efficiency",
        "name_pt": "Eficiência de captação de biogás em aterros (LFG)",
        "options": {"A": "Low", "B": "Medium", "C": "High"},
    },
    "38": {
        "id": "38",
        "category": "Waste",
        "category_pt": "Resíduos e Saneamento",
        "name": "Thermal treatment",
        "name_pt": "Tratamento térmico / Incineração energética",
        "options": {"A": "Constrained", "B": "Constrained for organic waste", "C": "Unconstrained"},
    },
    "39": {
        "id": "39",
        "category": "Waste",
        "category_pt": "Resíduos e Saneamento",
        "name": "Wastewater treatment",
        "name_pt": "Tratamento de efluentes e universalização do saneamento",
        "options": {"A": "Constant", "B": "Universalization of basic sanitation services", "C": "Universalization with high investments"},
    },
}


# ==============================================================================
# 3. HYDRO BASINS AUDIT METADATA (E003 vs E004: 15 vs 16 Basins)
# ==============================================================================

HYDRO_BASINS_AUDIT_META: Dict[str, Any] = {
    "implemented_in_macro_count": 15,
    "documented_in_manual_count": 16,
    "evidence_ids": ["E003", "E004"],
    "discrepancy_summary": (
        "O Manual de Arquitetura Metodológica v1.03 (Seção 4.1, p. 5 — E003) e a Tabela 39 do Mass Report "
        "(p. 125, níveis mínimos de segurança operacional de reservatórios) listam 16 bacias hidrográficas, "
        "incluindo a Bacia do Paraguaçu (Nordeste, nível mínimo de 10%) e a Bacia do Rio Doce (Sudeste, sem "
        "reservatório de regularização `-`). Contudo, a implementação efetiva do modelo MacroEnergy.jl "
        "descrita na Seção 2.5 (p. 22 — E004) e na Tabela 67 (p. 275, limites de expansão por bacia) agrega "
        "o sistema hidrelétrico em 15 zonas de bacias (omitindo Paraguaçu como zona independente no MACRO)."
    ),
    "sixteenth_basin_record": {
        "id": "bacia_paraguacu",
        "display_name": "Bacia do Paraguaçu (16ª bacia documental — Tabela 39 Mass Report)",
        "subsystem": "NE",
        "security_level_pct": 10.0,
        "status_in_macro_table_67": "OMITTED_FROM_15_ZONES",
    },
}


# ==============================================================================
# 4. HELPER & QUERY FUNCTIONS
# ==============================================================================

def resolve_scenario_identifier(identifier: str) -> str:
    """
    Resolve a canonical code (e.g. 'NZB10_EP', 'EP', 'NZ40', 'BE', 'PV', 'H2'),
    a draft UUID, or a partial UUID to the canonical `scenario_id` in `nzb_scenarios`.
    """
    if not identifier:
        return CURATED_NZB_SCENARIOS[0]["scenario_id"]

    clean = identifier.strip()
    upper = clean.upper().replace("-", "_").replace(" ", "_")

    # 1. Exact code / alias match
    if upper in SCENARIO_BY_CODE:
        return SCENARIO_BY_CODE[upper]["scenario_id"]

    # 2. Draft duplicate redirect
    if clean in DRAFT_TO_CANONICAL_MAP:
        return DRAFT_TO_CANONICAL_MAP[clean]

    # 3. Exact or prefix match on curated scenario_id
    for item in CURATED_NZB_SCENARIOS:
        if item["scenario_id"] == clean or item["scenario_id"].startswith(clean):
            return item["scenario_id"]

    return clean


def format_scenario_metadata(scenario_id: str, raw_name: Optional[str] = None) -> Dict[str, Any]:
    """
    Return clean, audit-safe metadata for a scenario.
    Never exposes raw draft names ('Cenário Teste 7', 'Scenario 19') without canonical mapping.
    """
    if scenario_id in SCENARIO_BY_ID:
        meta = SCENARIO_BY_ID[scenario_id]
        return {
            "scenario_id": scenario_id,
            "code": meta["code"],
            "short_label": meta["short_label"],
            "canonical_name": meta["canonical_name"],
            "raw_database_name": raw_name or meta["canonical_name"],
            "family": meta["family"],
            "net_zero_year": meta["net_zero_year"],
            "is_flagship": meta["is_flagship"],
            "is_curated": True,
            "description": meta["description"],
        }

    if scenario_id in DRAFT_TO_CANONICAL_MAP:
        target_id = DRAFT_TO_CANONICAL_MAP[scenario_id]
        target_meta = SCENARIO_BY_ID.get(target_id)
        if target_meta:
            return {
                "scenario_id": scenario_id,
                "canonical_scenario_id": target_id,
                "code": f"{target_meta['code']}_DRAFT",
                "short_label": f"{target_meta['short_label']} (Replica)",
                "canonical_name": f"{target_meta['canonical_name']} [Réplica de Calibração]",
                "raw_database_name": raw_name,
                "family": "CALIBRATION_REPLICA",
                "net_zero_year": target_meta["net_zero_year"],
                "is_flagship": False,
                "is_curated": False,
                "description": f"Execução preliminar idêntica ao cenário {target_meta['canonical_name']}.",
            }

    return {
        "scenario_id": scenario_id,
        "code": f"NZB_EXP_{scenario_id[:8].upper()}",
        "short_label": f"Exploratório ({scenario_id[:6]})",
        "canonical_name": f"Execução Exploratória MACRO #{scenario_id[:8]}",
        "raw_database_name": raw_name,
        "family": "EXPLORATORY",
        "net_zero_year": 2050,
        "is_flagship": False,
        "is_curated": False,
        "description": "Rodada exploratória de sensibilidade paramétrica na Máquina NZB.",
    }


async def get_curated_scenarios_catalog(
    db: AsyncSession,
    include_exploratory: bool = False,
) -> List[Dict[str, Any]]:
    """
    Return the curated NZB scenarios enriched with real database metrics:
    - 2030, 2040, 2050 installed capacities (GW) from `nzb_capacity_series`
    - Accumulated emissions (GtCO2e), GDP growth, and energy cost ratio from `nzb_overview`
    """
    scen_rows = (await db.execute(select(NZBScenario))).scalars().all()
    scen_by_id = {r.scenario_id: r for r in scen_rows}

    target_ids = (
        [r.scenario_id for r in scen_rows]
        if include_exploratory
        else [item["scenario_id"] for item in CURATED_NZB_SCENARIOS if item["scenario_id"] in scen_by_id]
    )

    if not target_ids:
        return []

    cap_stmt = select(NZBCapacitySeries).where(
        NZBCapacitySeries.scenario_id.in_(target_ids),
        NZBCapacitySeries.year.in_([2025, 2030, 2035, 2040, 2050]),
    )
    cap_rows = (await db.execute(cap_stmt)).scalars().all()

    cap_map: Dict[str, Dict[int, Dict[str, float]]] = {}
    for c in cap_rows:
        val_gw = round((c.installed_capacity_mw or 0.0) / 1000.0, 2)
        cap_map.setdefault(c.scenario_id, {}).setdefault(c.year, {})[c.technology] = val_gw

    ov_stmt = select(NZBOverview).where(
        NZBOverview.scenario_id.in_(target_ids),
        NZBOverview.territory == "BR",
    )
    ov_rows = (await db.execute(ov_stmt)).scalars().all()
    ov_map = {o.scenario_id: o for o in ov_rows}

    catalog: List[Dict[str, Any]] = []
    for sid in target_ids:
        scen_obj = scen_by_id.get(sid)
        meta = format_scenario_metadata(sid, scen_obj.scenario_name if scen_obj else None)
        ov = ov_map.get(sid)
        caps_by_year = cap_map.get(sid, {})

        catalog.append(
            {
                **meta,
                "imported_at": scen_obj.imported_at.isoformat() if scen_obj and scen_obj.imported_at else None,
                "overview_br": {
                    "accumulated_emissions_gtco2e": round(ov.accumulated_emissions_h, 3)
                    if ov and ov.accumulated_emissions_h is not None
                    else None,
                    "gdp_growth_annual_pct": round((ov.gdp_growth or 0.0) * 100.0, 2)
                    if ov and ov.gdp_growth is not None
                    else None,
                    "energy_cost_ratio_pct_gdp": round(ov.energy_cost_ratio, 3)
                    if ov and ov.energy_cost_ratio is not None
                    else None,
                    "income_per_job": round(ov.income_per_job, 2)
                    if ov and ov.income_per_job is not None
                    else None,
                },
                "capacities_gw": {
                    str(yr): caps_by_year.get(yr, {})
                    for yr in [2025, 2030, 2035, 2040, 2050]
                    if yr in caps_by_year
                },
            }
        )

    return catalog


async def get_scenario_parameters_with_catalog(
    db: AsyncSession,
    scenario_id: str,
    parameter_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Return the 38 audited NZB parameters (plus explicit ID 3 omission record and unpacked sliders 40/41)
    for a given scenario.
    """
    resolved_id = resolve_scenario_identifier(scenario_id)
    scen_obj = (
        await db.execute(select(NZBScenario).where(NZBScenario.scenario_id == resolved_id))
    ).scalar_one_or_none()

    sel_rows = (
        await db.execute(
            select(NZBScenarioSelection).where(NZBScenarioSelection.scenario_id == resolved_id)
        )
    ).scalars().all()
    sel_by_pid = {s.parameter_id: s for s in sel_rows}

    parameters_out: List[Dict[str, Any]] = []
    for pid_int in range(1, 40):
        pid = str(pid_int)
        if parameter_id is not None and str(parameter_id) != pid:
            continue

        cat_entry = NZB_PARAMETERS_CATALOG[pid]
        if cat_entry.get("is_omitted"):
            parameters_out.append(
                {
                    "parameter_id": "3",
                    "category": cat_entry["category"],
                    "category_pt": cat_entry["category_pt"],
                    "name": cat_entry["name"],
                    "name_pt": cat_entry["name_pt"],
                    "is_omitted": True,
                    "selected_option_code": None,
                    "selected_option_label": "Omitido na planilha oficial To platform (E002)",
                    "audit_note": cat_entry["audit_note"],
                }
            )
            continue

        sel = sel_by_pid.get(pid)
        opt_code = (sel.option_code or "").strip().upper() if sel else None
        opt_label = cat_entry["options"].get(opt_code, sel.option_code if sel else None)

        # Special handling for parameter 2 (slider unpacked in keys 40 and 41)
        slider_breakdown = None
        if pid == "2":
            cap_energy = sel_by_pid.get("40")
            cap_afolu = sel_by_pid.get("41")
            slider_breakdown = {
                "energy_ippu_waste_cap_mtco2e": float(cap_energy.option_code)
                if cap_energy and cap_energy.option_code not in (None, "null")
                else None,
                "afolu_cap_mtco2e": float(cap_afolu.option_code)
                if cap_afolu and cap_afolu.option_code not in (None, "null")
                else None,
            }

        parameters_out.append(
            {
                "parameter_id": pid,
                "category": cat_entry["category"],
                "category_pt": cat_entry["category_pt"],
                "name": cat_entry["name"],
                "name_pt": cat_entry["name_pt"],
                "is_omitted": False,
                "selected_option_code": sel.option_code if sel else None,
                "selected_option_label": opt_label,
                "available_options": cat_entry["options"],
                "slider_breakdown": slider_breakdown,
            }
        )

    return {
        "scenario": format_scenario_metadata(resolved_id, scen_obj.scenario_name if scen_obj else None),
        "effective_parameters_count": 38,
        "announced_parameters_count": 39,
        "omitted_parameter_audit": AUDIT_NOTE_ID3_OMITTED,
        "hydro_basins_audit": HYDRO_BASINS_AUDIT_META,
        "parameters": parameters_out,
    }
