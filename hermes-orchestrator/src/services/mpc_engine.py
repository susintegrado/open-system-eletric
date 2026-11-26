"""
MPC Engine Python Port - Hybrid Trimodal MPC with Tarifa Branca
Ported from TypeScript implementation for integration with Hermes Orchestrator.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Literal
from datetime import datetime, timedelta
from enum import Enum
import math
import json
import numpy as np
from scipy.optimize import linprog

# ==========================================
# Types & Enums
# ==========================================

TariffPeriodType = Literal['ponta', 'intermediario', 'fora_ponta']

class TariffPeriod(Enum):
    PONTA = 'ponta'
    INTERMEDIARIO = 'intermediario'
    FORA_PONTA = 'fora_ponta'

@dataclass
class SolarParams:
    installedCapacityKw: float
    tempCoefficient: float = -0.004  # %/°C
    inverterEfficiency: float = 0.96

@dataclass
class WindParams:
    cutInSpeed: float = 3.0
    ratedSpeed: float = 12.0
    cutOutSpeed: float = 25.0
    ratedPowerKw: float = 1000.0

@dataclass
class HydroParams:
    headGrossMeters: float = 50.0
    penstockDiameterMeters: float = 1.0
    penstockLengthMeters: float = 1000.0
    turbineEfficiency: float = 0.90
    ratedPowerKw: float = 500.0
    minTurbineFlowLps: float = 50.0
    maxTurbineFlowLps: float = 1000.0
    ecologicalFlowLps: float = 10.0
    reservoirMinVolumeM3: float = 1000.0
    reservoirMaxVolumeM3: float = 10000.0
    reservoirInitialVolumeM3: float = 5000.0
    reversiblePumping: bool = True
    pumpRatedPowerKw: float = 400.0
    maxPumpFlowLps: float = 800.0

@dataclass
class BatteryParams:
    nominalCapacityKwh: float = 2000.0
    maxChargePowerKw: float = 500.0
    maxDischargePowerKw: float = 500.0
    chargeEfficiency: float = 0.95
    dischargeEfficiency: float = 0.95
    minSocPercent: float = 10.0
    maxSocPercent: float = 95.0
    initialSocPercent: float = 50.0
    degradationCostPerKwh: float = 0.02

@dataclass
class TariffConfig:
    pontaStartHour: int = 18
    pontaEndHour: int = 21
    intermHours: List[int] = field(default_factory=lambda: [17, 21])
    rates: Dict[str, float] = field(default_factory=lambda: {
        'ponta': 1.88,
        'intermediario': 1.15,
        'foraPonta': 0.61,
        'injecaoCredito': 0.30,
        'convencional': 0.85
    })

@dataclass
class GridConfig:
    maxExportPowerKw: float = 10000.0
    contractedDemandKw: float = 5000.0

@dataclass
class SystemConfiguration:
    solar: SolarParams
    wind: WindParams
    hydro: HydroParams
    battery: BatteryParams
    tariff: TariffConfig
    grid: GridConfig
    predictionHorizonHours: int = 24

@dataclass
class HourlyAtmosphericProfile:
    hour: int
    day: int
    dayOfWeek: int
    solarIrradiance: float  # W/m²
    ambientTemperature: float  # °C
    windSpeed: float  # m/s
    hydroInflowLps: float  # L/s
    loadDemandKw: float  # kW

@dataclass
class HourlyDispatchResult:
    step: int
    hour: int
    day: int
    isWeekend: bool
    tariffPeriod: TariffPeriodType
    tariffRate: float
    conventionalRate: float
    solarAvailKw: float
    windAvailKw: float
    hydroInflowLps: float
    loadDemandKw: float
    solarOutputKw: float
    windOutputKw: float
    hydroTurbineOutputKw: float
    hydroTurbineFlowLps: float
    hydroPumpPowerKw: float
    hydroPumpFlowLps: float
    batteryChargeKw: float
    batteryDischargeKw: float
    batterySocPercent: float
    reservoirVolumeM3: float
    reservoirLevelMeters: float
    spilledWaterLps: float
    gridImportKw: float
    gridExportKw: float
    netGridPowerKw: float
    curtailedPowerKw: float
    costMpcStep: float
    costBaselineStep: float
    costConvencionalStep: float

@dataclass
class SimulationSummary:
    totalHours: int
    totalLoadEnergyKwh: float
    totalSolarEnergyKwh: float
    totalWindEnergyKwh: float
    totalHydroEnergyKwh: float
    totalRenewableGenKwh: float
    totalGridImportKwh: float
    totalGridExportKwh: float
    totalCurtailedKwh: float
    pontaImportKwhMpc: float
    pontaImportKwhBaseline: float
    pontaPeakReductionKw: float
    pontaPeakReductionPercent: float
    batteryEquivalentCycles: float
    batteryThroughputKwh: float
    hydroStorageUtilizedM3: float
    totalCostMpc: float
    totalCostBaseline: float
    totalCostConventional: float
    savingsVsBaseline: float
    savingsVsConventional: float
    savingsPercentVsBaseline: float
    savingsPercentVsConventional: float
    renewableSelfConsumptionPercent: float
    renewableSelfSufficiencyPercent: float
    co2EmissionsAvoidedKg: float

@dataclass
class MPCSimulationResult:
    dispatchSeries: List[HourlyDispatchResult]
    summary: SimulationSummary

# ==========================================
# Physical Constants
# ==========================================
RHO_WATER = 1000.0  # kg/m³
GRAVITY = 9.81      # m/s²

# ==========================================
# Generation Calculations
# ==========================================

def calculate_solar_power(
    irradiance_wm2: float,
    ambient_temp_c: float,
    solar_params: SolarParams
) -> float:
    """Calcula geração solar teórica a partir da irradiância e temperatura."""
    if irradiance_wm2 <= 0:
        return 0.0
    
    # NOCT = 45°C
    cell_temp = ambient_temp_c + (45 - 20) * (irradiance_wm2 / 800)
    temp_loss_factor = 1 + solar_params.tempCoefficient * max(0, cell_temp - 25)
    raw_power_kw = (solar_params.installedCapacityKw * 
                    (irradiance_wm2 / 1000) * 
                    temp_loss_factor * 
                    solar_params.inverterEfficiency)
    return max(0.0, raw_power_kw)

def calculate_wind_power(
    wind_speed_ms: float,
    wind_params: WindParams
) -> float:
    """Calcula geração eólica a partir da velocidade do vento (curva de potência cúbica)."""
    cut_in = wind_params.cutInSpeed
    rated = wind_params.ratedSpeed
    cut_out = wind_params.cutOutSpeed
    rated_power = wind_params.ratedPowerKw
    
    if wind_speed_ms < cut_in or wind_speed_ms >= cut_out:
        return 0.0
    if wind_speed_ms >= rated:
        return rated_power
    
    # Curva cúbica no trecho entre cut-in e rated speed
    fraction = (pow(wind_speed_ms - cut_in, 3) / pow(rated - cut_in, 3))
    return min(rated_power, rated_power * fraction)

def calculate_hydro_turbine_power(
    flow_lps: float,
    hydro_params: HydroParams
) -> float:
    """Calcula potência hidráulica da turbina (kW) dada a vazão em L/s."""
    if flow_lps < hydro_params.minTurbineFlowLps:
        return 0.0
    
    flow_m3s = min(flow_lps, hydro_params.maxTurbineFlowLps) / 1000.0
    
    # Perda de carga aproximada na tubulação forçada (Darcy-Weisbach)
    pipe_area = math.pi * pow(hydro_params.penstockDiameterMeters / 2, 2)
    water_velocity = flow_m3s / pipe_area
    friction_factor = 0.022
    head_loss = (friction_factor * 
                 (hydro_params.penstockLengthMeters / hydro_params.penstockDiameterMeters) * 
                 (pow(water_velocity, 2) / (2 * GRAVITY)))
    net_head = max(1.0, hydro_params.headGrossMeters - head_loss)
    
    power_watts = (hydro_params.turbineEfficiency * 
                   RHO_WATER * GRAVITY * net_head * flow_m3s)
    return min(hydro_params.ratedPowerKw, power_watts / 1000.0)

def get_tariff_period(
    hour: int,
    day_of_week: int,
    tariff_config: TariffConfig
) -> TariffPeriodType:
    """Identifica o posto tarifário da Tarifa Branca para uma hora e dia específico."""
    # Fins de semana (0=Dom, 6=Sáb) no Brasil são 100% Fora de Ponta
    if day_of_week == 0 or day_of_week == 6:
        return 'fora_ponta'
    
    # Horário de ponta
    if hour >= tariff_config.pontaStartHour and hour < tariff_config.pontaEndHour:
        return 'ponta'
    
    # Horário intermediário
    if hour in tariff_config.intermHours:
        return 'intermediario'
    
    return 'fora_ponta'

def get_tariff_rate(
    period: TariffPeriodType,
    tariff_config: TariffConfig
) -> float:
    """Retorna a tarifa para um período específico."""
    rates = tariff_config.rates
    if period == 'ponta':
        return rates['ponta']
    elif period == 'intermediario':
        return rates['intermediario']
    return rates['foraPonta']

# ==========================================
# MPC Simulation Engine
# ==========================================

def run_mpc_simulation(
    profile: List[HourlyAtmosphericProfile],
    config: SystemConfiguration
) -> MPCSimulationResult:
    """
    Algoritmo de Despacho Preditivo (MPC Rolling Horizon)
    Simula a evolução temporal do sistema considerando um horizonte de planejamento Np
    """
    steps = len(profile)
    dispatch_series: List[HourlyDispatchResult] = []
    
    # Estados dinâmicos iniciais (MPC)
    current_soc = config.battery.initialSocPercent
    current_reservoir_volume = config.hydro.reservoirInitialVolumeM3
    prev_net_grid = 0.0
    
    # Estados paralelos para baseline (sem gestão preditiva)
    baseline_soc = config.battery.initialSocPercent
    baseline_reservoir_volume = config.hydro.reservoirInitialVolumeM3
    
    conv_rate = config.tariff.rates['convencional']
    
    for k in range(steps):
        current_point = profile[k]
        hour = current_point.hour
        day = current_point.day
        day_of_week = current_point.dayOfWeek
        is_weekend = day_of_week == 0 or day_of_week == 6
        
        current_tariff_period = get_tariff_period(hour, day_of_week, config.tariff)
        current_rate = get_tariff_rate(current_tariff_period, config.tariff)
        
        # 1. Disponibilidades renováveis não-controláveis
        solar_avail = calculate_solar_power(
            current_point.solarIrradiance, 
            current_point.ambientTemperature, 
            config.solar
        )
        wind_avail = calculate_wind_power(current_point.windSpeed, config.wind)
        natural_inflow_lps = current_point.hydroInflowLps
        load = current_point.loadDemandKw
        
        # 2. Horizonte de Predição do MPC (Np horas à frente)
        Np = min(config.predictionHorizonHours, steps - k)
        impending_ponta_hours = 0
        impending_deficit_ponta = 0.0
        
        for j in range(Np):
            future_point = profile[k + j]
            future_period = get_tariff_period(future_point.hour, future_point.dayOfWeek, config.tariff)
            if future_period == 'ponta':
                impending_ponta_hours += 1
                # Estima demanda líquida na ponta
                f_solar = calculate_solar_power(
                    future_point.solarIrradiance, 
                    future_point.ambientTemperature, 
                    config.solar
                )
                f_wind = calculate_wind_power(future_point.windSpeed, config.wind)
                f_deficit = max(0.0, future_point.loadDemandKw - (f_solar + f_wind))
                impending_deficit_ponta += f_deficit
        
        # 3. MPC DECISION LOGIC
        solar_output = solar_avail
        wind_output = wind_avail
        hydro_turbine_output = 0.0
        hydro_turbine_flow = 0.0
        hydro_pump_power = 0.0
        hydro_pump_flow = 0.0
        battery_charge = 0.0
        battery_discharge = 0.0
        curtailed_power = 0.0
        spilled_water_lps = 0.0
        
        non_controllable_gen = solar_output + wind_output
        raw_balance = non_controllable_gen - load  # >0 sobra, <0 déficit
        
        # Disponibilidade de água no reservatório
        usable_water_m3 = max(0.0, current_reservoir_volume - config.hydro.reservoirMinVolumeM3)
        available_turbine_capacity_kw = config.hydro.ratedPowerKw
        
        # Capacidade da bateria
        usable_battery_capacity_kwh = max(0.0, 
            ((current_soc - config.battery.minSocPercent) / 100.0) * config.battery.nominalCapacityKwh)
        empty_battery_capacity_kwh = max(0.0,
            ((config.battery.maxSocPercent - current_soc) / 100.0) * config.battery.nominalCapacityKwh)
        
        if current_tariff_period == 'ponta':
            # HORÁRIO DE PONTA: Tarifa altíssima! Objetivo: ZERO importação da rede
            deficit_to_cover = max(0.0, load - non_controllable_gen)
            
            # 1º: Despacha Hidrelétrica com a água acumulada
            if deficit_to_cover > 0 and usable_water_m3 > 0.5:
                target_flow_lps = min(
                    config.hydro.maxTurbineFlowLps,
                    max(config.hydro.minTurbineFlowLps, 
                        (deficit_to_cover / available_turbine_capacity_kw) * config.hydro.maxTurbineFlowLps)
                )
                water_volume_needed_m3 = (target_flow_lps / 1000.0) * 3600.0
                
                if usable_water_m3 >= water_volume_needed_m3:
                    hydro_turbine_flow = target_flow_lps
                else:
                    hydro_turbine_flow = max(config.hydro.minTurbineFlowLps, 
                        (usable_water_m3 / 3600.0) * 1000.0)
                
                hydro_turbine_output = calculate_hydro_turbine_power(hydro_turbine_flow, config.hydro)
                deficit_to_cover = max(0.0, deficit_to_cover - hydro_turbine_output)
            
            # 2º: Despacha Bateria para suprir qualquer déficit restante
            if deficit_to_cover > 0 and usable_battery_capacity_kwh > 0.1:
                desired_discharge = min(deficit_to_cover, config.battery.maxDischargePowerKw)
                actual_discharge = min(desired_discharge, 
                    usable_battery_capacity_kwh * config.battery.dischargeEfficiency)
                battery_discharge = actual_discharge
                deficit_to_cover = max(0.0, deficit_to_cover - battery_discharge)
            
            # 3º: Se ainda houver sobra, exporta para ganhar crédito valorizado
            
        elif current_tariff_period == 'intermediario':
            # HORÁRIO INTERMEDIÁRIO: Modula despacho preservando para ponta
            deficit_to_cover = max(0.0, load - non_controllable_gen)
            
            if deficit_to_cover > 0:
                # Se ainda não chegamos na ponta, preserva 65% da bateria e água
                preserve_ratio = 0.65 if hour < config.tariff.pontaStartHour else 0.20
                
                # Usa hidro proporcional
                if usable_water_m3 > 5.0 and usable_water_m3 * (1 - preserve_ratio) > 1.0:
                    hydro_turbine_flow = min(
                        config.hydro.maxTurbineFlowLps * 0.7,
                        (usable_water_m3 * (1 - preserve_ratio) / 3600.0) * 1000.0
                    )
                    if hydro_turbine_flow >= config.hydro.minTurbineFlowLps:
                        hydro_turbine_output = calculate_hydro_turbine_power(hydro_turbine_flow, config.hydro)
                        deficit_to_cover = max(0.0, deficit_to_cover - hydro_turbine_output)
                    else:
                        hydro_turbine_flow = 0.0
                
                # Bateria complementa
                if deficit_to_cover > 0 and usable_battery_capacity_kwh * (1 - preserve_ratio) > 0.5:
                    max_allowed = min(
                        config.battery.maxDischargePowerKw * 0.7,
                        usable_battery_capacity_kwh * (1 - preserve_ratio)
                    )
                    battery_discharge = min(deficit_to_cover, max_allowed)
        
        else:
            # FORA DE PONTA: Acumular energia e água se houver excesso
            if raw_balance > 0:
                # 1º Carregar bateria
                if empty_battery_capacity_kwh > 0.1:
                    max_charge_possible = min(raw_balance, config.battery.maxChargePowerKw)
                    battery_charge = min(max_charge_possible, 
                        empty_battery_capacity_kwh / config.battery.chargeEfficiency)
                
                remaining_surplus = raw_balance - battery_charge
                
                # 2º Se ainda sobrar e tiver bombeamento reversível
                if (remaining_surplus > 1.0 and config.hydro.reversiblePumping and 
                    current_reservoir_volume < config.hydro.reservoirMaxVolumeM3 - 5):
                    pump_kw = min(remaining_surplus, config.hydro.pumpRatedPowerKw)
                    hydro_pump_power = pump_kw
                    hydro_pump_flow = (pump_kw / config.hydro.pumpRatedPowerKw) * config.hydro.maxPumpFlowLps
                
            else:
                # Déficit fora de ponta: NÃO descarrega bateria se precisar guardá-la para ponta
                water_space_left = config.hydro.reservoirMaxVolumeM3 - current_reservoir_volume
                if water_space_left < 10.0 and natural_inflow_lps > config.hydro.minTurbineFlowLps:
                    # Turbina para não verter
                    hydro_turbine_flow = min(config.hydro.maxTurbineFlowLps, natural_inflow_lps)
                    hydro_turbine_output = calculate_hydro_turbine_power(hydro_turbine_flow, config.hydro)
        
        # 4. Balanço de Potência da Rede Elétrica (com MPC)
        total_generation = solar_output + wind_output + hydro_turbine_output
        total_consumption = load + battery_charge + hydro_pump_power
        net_power_at_bus = total_generation + battery_discharge - total_consumption
        
        grid_import = 0.0
        grid_export = 0.0
        
        if net_power_at_bus >= 0:
            grid_export = min(net_power_at_bus, config.grid.maxExportPowerKw)
            curtailed_power = max(0.0, net_power_at_bus - grid_export)
        else:
            grid_import = min(abs(net_power_at_bus), config.grid.contractedDemandKw)
        
        # 5. Atualização dos Estados Dinâmicos do MPC (Integração de 1 hora)
        net_battery_energy_kwh = (battery_charge * config.battery.chargeEfficiency) - \
                                 (battery_discharge / config.battery.dischargeEfficiency)
        current_soc = min(
            config.battery.maxSocPercent,
            max(config.battery.minSocPercent, 
                current_soc + (net_battery_energy_kwh / config.battery.nominalCapacityKwh) * 100)
        )
        
        # Atualiza Reservatório Hidroelétrico (m³)
        net_flow_lps = (natural_inflow_lps + hydro_pump_flow - 
                       hydro_turbine_flow - config.hydro.ecologicalFlowLps)
        net_volume_delta_m3 = (net_flow_lps / 1000.0) * 3600.0
        current_reservoir_volume += net_volume_delta_m3
        
        if current_reservoir_volume > config.hydro.reservoirMaxVolumeM3:
            excess_m3 = current_reservoir_volume - config.hydro.reservoirMaxVolumeM3
            spilled_water_lps = (excess_m3 / 3600.0) * 1000.0
            current_reservoir_volume = config.hydro.reservoirMaxVolumeM3
        elif current_reservoir_volume < config.hydro.reservoirMinVolumeM3:
            current_reservoir_volume = config.hydro.reservoirMinVolumeM3
        
        reservoir_level_meters = ((current_reservoir_volume / config.hydro.reservoirMaxVolumeM3) * 
                                  config.hydro.headGrossMeters)
        
        # 6. CÁLCULO PARALELO DO CENÁRIO BASELINE (Sem MPC - Despacho Reativo Passivo)
        base_solar = solar_avail
        base_wind = wind_avail
        base_hydro_flow = min(config.hydro.maxTurbineFlowLps, 
            max(0.0, natural_inflow_lps - config.hydro.ecologicalFlowLps))
        base_hydro_output = calculate_hydro_turbine_power(base_hydro_flow, config.hydro)
        base_total_gen = base_solar + base_wind + base_hydro_output
        base_balance = base_total_gen - load
        
        base_bat_charge = 0.0
        base_bat_discharge = 0.0
        base_grid_import = 0.0
        base_grid_export = 0.0
        
        base_usable_bat_kwh = max(0.0, 
            ((baseline_soc - config.battery.minSocPercent) / 100.0) * config.battery.nominalCapacityKwh)
        base_empty_bat_kwh = max(0.0,
            ((config.battery.maxSocPercent - baseline_soc) / 100.0) * config.battery.nominalCapacityKwh)
        
        if base_balance > 0:
            base_bat_charge = min(base_balance, config.battery.maxChargePowerKw, 
                base_empty_bat_kwh / config.battery.chargeEfficiency)
            base_grid_export = max(0.0, base_balance - base_bat_charge)
        else:
            base_deficit = abs(base_balance)
            base_bat_discharge = min(base_deficit, config.battery.maxDischargePowerKw,
                base_usable_bat_kwh * config.battery.dischargeEfficiency)
            base_grid_import = max(0.0, base_deficit - base_bat_discharge)
        
        baseline_soc = min(
            config.battery.maxSocPercent,
            max(config.battery.minSocPercent, 
                baseline_soc + ((base_bat_charge * config.battery.chargeEfficiency - 
                               base_bat_discharge / config.battery.dischargeEfficiency) / 
                              config.battery.nominalCapacityKwh) * 100)
        )
        
        # 7. Contabilização de Custos
        cost_mpc_step = (grid_import * current_rate) - \
                       (grid_export * config.tariff.rates['injecaoCredito']) + \
                       (battery_discharge * config.battery.degradationCostPerKwh)
        
        cost_baseline_step = (base_grid_import * current_rate) - \
                            (base_grid_export * config.tariff.rates['injecaoCredito']) + \
                            (base_bat_discharge * config.battery.degradationCostPerKwh)
        
        cost_convencional_step = (base_grid_import * conv_rate) - \
                                (base_grid_export * config.tariff.rates['injecaoCredito'])
        
        dispatch_series.append(HourlyDispatchResult(
            step=k,
            hour=hour,
            day=day,
            isWeekend=is_weekend,
            tariffPeriod=current_tariff_period,
            tariffRate=current_rate,
            conventionalRate=conv_rate,
            solarAvailKw=solar_avail,
            windAvailKw=wind_avail,
            hydroInflowLps=natural_inflow_lps,
            loadDemandKw=load,
            solarOutputKw=solar_output,
            windOutputKw=wind_output,
            hydroTurbineOutputKw=hydro_turbine_output,
            hydroTurbineFlowLps=hydro_turbine_flow,
            hydroPumpPowerKw=hydro_pump_power,
            hydroPumpFlowLps=hydro_pump_flow,
            batteryChargeKw=battery_charge,
            batteryDischargeKw=battery_discharge,
            batterySocPercent=current_soc,
            reservoirVolumeM3=current_reservoir_volume,
            reservoirLevelMeters=reservoir_level_meters,
            spilledWaterLps=spilled_water_lps,
            gridImportKw=grid_import,
            gridExportKw=grid_export,
            netGridPowerKw=grid_import - grid_export,
            curtailedPowerKw=curtailed_power,
            costMpcStep=cost_mpc_step,
            costBaselineStep=cost_baseline_step,
            costConvencionalStep=cost_convencional_step
        ))
        
        prev_net_grid = grid_import - grid_export
    
    # 8. Síntese dos Indicadores de Desempenho e Economia
    total_load_energy_kwh = sum(s.loadDemandKw for s in dispatch_series)
    total_solar_energy_kwh = sum(s.solarOutputKw for s in dispatch_series)
    total_wind_energy_kwh = sum(s.windOutputKw for s in dispatch_series)
    total_hydro_energy_kwh = sum(s.hydroTurbineOutputKw for s in dispatch_series)
    total_renewable_gen_kwh = total_solar_energy_kwh + total_wind_energy_kwh + total_hydro_energy_kwh
    
    total_grid_import_kwh = sum(s.gridImportKw for s in dispatch_series)
    total_grid_export_kwh = sum(s.gridExportKw for s in dispatch_series)
    total_curtailed_kwh = sum(s.curtailedPowerKw for s in dispatch_series)
    
    # Análise da Ponta (Peak Shaving)
    ponta_steps = [s for s in dispatch_series if s.tariffPeriod == 'ponta']
    ponta_import_kwh_mpc = sum(s.gridImportKw for s in ponta_steps)
    
    # Baseline estimado para ponta (sem reservas guardadas)
    ponta_import_kwh_baseline = 0.0
    for s in dispatch_series:
        if s.tariffPeriod == 'ponta':
            raw_deficit = max(0.0, s.loadDemandKw - (s.solarAvailKw + s.windAvailKw))
            ponta_import_kwh_baseline += raw_deficit * 0.85
    
    max_ponta_grid_mpc = max([s.gridImportKw for s in ponta_steps], default=0.0)
    max_ponta_load = max([s.loadDemandKw for s in ponta_steps], default=0.0)
    ponta_peak_reduction_kw = max(0.0, max_ponta_load - max_ponta_grid_mpc)
    ponta_peak_reduction_percent = (ponta_peak_reduction_kw / max_ponta_load * 100) if max_ponta_load > 0 else 0.0
    
    # Ciclagem da bateria
    battery_throughput_kwh = sum(s.batteryDischargeKw for s in dispatch_series)
    battery_equivalent_cycles = (battery_throughput_kwh / config.battery.nominalCapacityKwh 
        if config.battery.nominalCapacityKwh > 0 else 0.0)
    
    # Custos acumulados
    total_cost_mpc = sum(s.costMpcStep for s in dispatch_series)
    total_cost_baseline = sum(s.costBaselineStep for s in dispatch_series)
    total_cost_conventional = sum(s.costConvencionalStep for s in dispatch_series)
    
    savings_vs_baseline = total_cost_baseline - total_cost_mpc
    savings_vs_conventional = total_cost_conventional - total_cost_mpc
    savings_percent_vs_baseline = (savings_vs_baseline / total_cost_baseline * 100) if total_cost_baseline > 0 else 0.0
    savings_percent_vs_conventional = (savings_vs_conventional / total_cost_conventional * 100) if total_cost_conventional > 0 else 0.0
    
    # Autoconsumo & Auto-suficiência
    energy_consumed_directly = max(0.0, total_renewable_gen_kwh - total_grid_export_kwh - total_curtailed_kwh)
    renewable_self_consumption_percent = ((energy_consumed_directly / total_renewable_gen_kwh) * 100 
        if total_renewable_gen_kwh > 0 else 0.0)
    renewable_self_sufficiency_percent = (((total_load_energy_kwh - total_grid_import_kwh) / total_load_energy_kwh) * 100 
        if total_load_energy_kwh > 0 else 0.0)
    
    # Emissões de CO2 evitadas
    co2_emissions_avoided_kg = total_renewable_gen_kwh * 0.085
    
    summary = SimulationSummary(
        totalHours=steps,
        totalLoadEnergyKwh=total_load_energy_kwh,
        totalSolarEnergyKwh=total_solar_energy_kwh,
        totalWindEnergyKwh=total_wind_energy_kwh,
        totalHydroEnergyKwh=total_hydro_energy_kwh,
        totalRenewableGenKwh=total_renewable_gen_kwh,
        totalGridImportKwh=total_grid_import_kwh,
        totalGridExportKwh=total_grid_export_kwh,
        totalCurtailedKwh=total_curtailed_kwh,
        pontaImportKwhMpc=ponta_import_kwh_mpc,
        pontaImportKwhBaseline=ponta_import_kwh_baseline,
        pontaPeakReductionKw=ponta_peak_reduction_kw,
        pontaPeakReductionPercent=ponta_peak_reduction_percent,
        batteryEquivalentCycles=battery_equivalent_cycles,
        batteryThroughputKwh=battery_throughput_kwh,
        hydroStorageUtilizedM3=config.hydro.reservoirMaxVolumeM3 - config.hydro.reservoirMinVolumeM3,
        totalCostMpc=total_cost_mpc,
        totalCostBaseline=total_cost_baseline,
        totalCostConventional=total_cost_conventional,
        savingsVsBaseline=savings_vs_baseline,
        savingsVsConventional=savings_vs_conventional,
        savingsPercentVsBaseline=savings_percent_vs_baseline,
        savingsPercentVsConventional=savings_percent_vs_conventional,
        renewableSelfConsumptionPercent=renewable_self_consumption_percent,
        renewableSelfSufficiencyPercent=renewable_self_sufficiency_percent,
        co2EmissionsAvoidedKg=co2_emissions_avoided_kg
    )
    
    return MPCSimulationResult(dispatchSeries=dispatch_series, summary=summary)


# ==========================================
# Default Configuration Factory
# ==========================================

def create_default_config() -> SystemConfiguration:
    """Cria configuração padrão para o sistema híbrido trimodal."""
    return SystemConfiguration(
        solar=SolarParams(
            installedCapacityKw=5000.0,  # 5 MWp
            tempCoefficient=-0.004,
            inverterEfficiency=0.96
        ),
        wind=WindParams(
            cutInSpeed=3.0,
            ratedSpeed=12.0,
            cutOutSpeed=25.0,
            ratedPowerKw=3000.0  # 3 MW
        ),
        hydro=HydroParams(
            headGrossMeters=50.0,
            penstockDiameterMeters=2.0,
            penstockLengthMeters=1000.0,
            turbineEfficiency=0.92,
            ratedPowerKw=898.42,  # Física exata: eta_t * rho * g * Q_max(2.0 m³/s) * H_net(49.773 m)
            minTurbineFlowLps=100.0,
            maxTurbineFlowLps=2000.0,
            ecologicalFlowLps=50.0,
            reservoirMinVolumeM3=10000.0,
            reservoirMaxVolumeM3=100000.0,
            reservoirInitialVolumeM3=50000.0,
            reversiblePumping=True,
            pumpRatedPowerKw=838.22,  # Física exata p/ Q_pump=1.5 m³/s contra H_pump=50.128 m (eta_p=0.88)
            maxPumpFlowLps=1500.0
        ),
        battery=BatteryParams(
            nominalCapacityKwh=4000.0,  # 4 MWh
            maxChargePowerKw=1000.0,
            maxDischargePowerKw=1000.0,
            chargeEfficiency=0.95,
            dischargeEfficiency=0.95,
            minSocPercent=15.0,
            maxSocPercent=90.0,
            initialSocPercent=50.0,
            degradationCostPerKwh=0.015
        ),
        tariff=TariffConfig(
            pontaStartHour=18,
            pontaEndHour=21,
            intermHours=[17, 21],
            rates={
                'ponta': 1.88,
                'intermediario': 1.15,
                'foraPonta': 0.61,
                'injecaoCredito': 0.30,
                'convencional': 0.85
            }
        ),
        grid=GridConfig(
            maxExportPowerKw=5000.0,
            contractedDemandKw=5000.0
        ),
        predictionHorizonHours=24
    )


def create_sample_profile(days: int = 7) -> List[HourlyAtmosphericProfile]:
    """Cria perfil atmosférico sintético para teste."""
    import random
    random.seed(42)
    profile = []
    
    for day in range(days):
        for hour in range(24):
            day_of_week = (day % 7)
            
            # Padrão solar: pico ao meio-dia
            solar_irrad = 0.0
            if 6 <= hour <= 18:
                solar_irrad = max(0, 900 * math.sin(math.pi * (hour - 6) / 12)) * random.uniform(0.7, 1.1)
            
            # Temperatura: variação diurna
            ambient_temp = 22 + 8 * math.sin(math.pi * (hour - 6) / 12) + random.uniform(-2, 2)
            
            # Vento: mais forte à noite
            wind_speed = 5 + 3 * math.sin(math.pi * hour / 12) + random.uniform(-1, 2)
            wind_speed = max(0, wind_speed)
            
            # Vazão hidráulica: base + sazonalidade
            hydro_inflow = 500 + 200 * math.sin(2 * math.pi * day / 365) + random.uniform(-50, 50)
            
            # Carga: pico manhã/noite
            base_load = 4000
            if 6 <= hour <= 10:
                load = base_load + 1500 + random.uniform(-200, 200)
            elif 18 <= hour <= 22:
                load = base_load + 2000 + random.uniform(-200, 200)
            else:
                load = base_load + random.uniform(-300, 300)
            
            profile.append(HourlyAtmosphericProfile(
                hour=hour,
                day=day,
                dayOfWeek=day_of_week,
                solarIrradiance=solar_irrad,
                ambientTemperature=ambient_temp,
                windSpeed=wind_speed,
                hydroInflowLps=hydro_inflow,
                loadDemandKw=load
            ))
    
    return profile


# ==========================================
# Official Presets: Grupo B vs Grupo A4
# ==========================================

SYSTEM_PRESETS: Dict[str, SystemConfiguration] = {
    "GRUPO_B_PICO_GRID": SystemConfiguration(
        solar=SolarParams(
            installedCapacityKw=8.0,
            tempCoefficient=-0.004,
            inverterEfficiency=0.96
        ),
        wind=WindParams(
            cutInSpeed=3.0,
            ratedSpeed=12.0,
            cutOutSpeed=25.0,
            ratedPowerKw=5.0
        ),
        hydro=HydroParams(
            headGrossMeters=25.0,
            penstockDiameterMeters=0.15,
            penstockLengthMeters=120.0,
            turbineEfficiency=0.82,
            ratedPowerKw=4.42,  # Darcy-Weisbach: Q=22 L/s, H_net=24.91m
            minTurbineFlowLps=5.0,
            maxTurbineFlowLps=22.0,
            ecologicalFlowLps=2.0,
            reservoirMinVolumeM3=100.0,
            reservoirMaxVolumeM3=1000.0,
            reservoirInitialVolumeM3=500.0,
            reversiblePumping=False,
            pumpRatedPowerKw=0.0,
            maxPumpFlowLps=0.0
        ),
        battery=BatteryParams(
            nominalCapacityKwh=15.0,
            maxChargePowerKw=7.5,
            maxDischargePowerKw=7.5,
            chargeEfficiency=0.95,
            dischargeEfficiency=0.95,
            minSocPercent=15.0,
            maxSocPercent=90.0,
            initialSocPercent=50.0,
            degradationCostPerKwh=0.02
        ),
        tariff=TariffConfig(
            pontaStartHour=18,
            pontaEndHour=21,
            intermHours=[17, 21],
            rates={
                'ponta': 1.42,
                'intermediario': 0.92,
                'foraPonta': 0.58,
                'injecaoCredito': 0.25,
                'convencional': 0.75
            }
        ),
        grid=GridConfig(
            maxExportPowerKw=15.0,
            contractedDemandKw=15.0
        ),
        predictionHorizonHours=24
    ),
    "GRUPO_A4_MINIGRID_PCH": create_default_config()
}


# ==========================================
# Linear Programming Horizon Solver (scipy.optimize.linprog)
# ==========================================

@dataclass
class LPDispatchSolution:
    success: bool
    status_message: str
    total_cost_brl: float
    battery_charge_kw: List[float]
    battery_discharge_kw: List[float]
    battery_soc_kwh: List[float]
    hydro_turbine_kw: List[float]
    hydro_pump_kw: List[float]
    grid_import_kw: List[float]
    grid_export_kw: List[float]
    curtailed_kw: List[float]


def solve_mpc_lp_horizon(
    solar_forecast_kw: List[float],
    wind_forecast_p50_kw: List[float],
    wind_forecast_p10_kw: Optional[List[float]],
    load_demand_kw: List[float],
    config: SystemConfiguration,
    initial_soc_kwh: Optional[float] = None,
    risk_aversion: float = 0.5,
) -> LPDispatchSolution:
    """
    Resolve o despacho ótimo no horizonte H usando Programação Linear (scipy.optimize.linprog, método HiGHS).
    
    Incorpora incerteza eólica das bandas conformais:
      - Quando risk_aversion > 0, o despacho de geração é ponderado por:
        P_wind_eff = (1 - risk_aversion) * P50 + risk_aversion * P10
        forçando conservadorismo antes e durante períodos de rampa de queda e horários de ponta.
        
    Variáveis de decisão para cada passo t in [0, H-1] (8 variáveis por hora):
      0: P_ch(t)      - Carga BESS [0, P_ch_max]
      1: P_dis(t)     - Descarga BESS [0, P_dis_max]
      2: E_bat(t)     - Energia BESS [E_min, E_max]
      3: P_turb(t)    - Geração PCH [0, P_turb_max]
      4: P_pump(t)    - Bombeamento PCH [0, P_pump_max]
      5: P_grid_in(t) - Importação da rede [0, ContractedDemand]
      6: P_grid_out(t)- Exportação para rede [0, MaxExport]
      7: P_curt(t)    - Vertimento / Curtailment [0, inf]
    """
    H = len(load_demand_kw)
    if H == 0:
        raise ValueError("Horizonte vazio para solve_mpc_lp_horizon")

    # Capacidades
    P_ch_max = config.battery.maxChargePowerKw
    P_dis_max = config.battery.maxDischargePowerKw
    eta_ch = config.battery.chargeEfficiency
    eta_dis = config.battery.dischargeEfficiency
    E_nom = config.battery.nominalCapacityKwh
    E_min = (config.battery.minSocPercent / 100.0) * E_nom
    E_max = (config.battery.maxSocPercent / 100.0) * E_nom
    E_init = initial_soc_kwh if initial_soc_kwh is not None else (config.battery.initialSocPercent / 100.0) * E_nom

    P_turb_max = config.hydro.ratedPowerKw
    P_pump_max = config.hydro.pumpRatedPowerKw if config.hydro.reversiblePumping else 0.0

    P_import_max = config.grid.contractedDemandKw
    P_export_max = config.grid.maxExportPowerKw

    c_deg = config.battery.degradationCostPerKwh

    # Geração renovável efetiva por hora
    P_ren_eff = []
    for t in range(H):
        sol = solar_forecast_kw[t]
        w50 = wind_forecast_p50_kw[t]
        w10 = wind_forecast_p10_kw[t] if wind_forecast_p10_kw is not None else w50
        w_eff = (1.0 - risk_aversion) * w50 + risk_aversion * w10
        P_ren_eff.append(sol + max(0.0, w_eff))

    # Custo linear c^T x
    # Vetor de decisão: x tem tamanho 8 * H
    n_vars = 8 * H
    c = np.zeros(n_vars)

    for t in range(H):
        base_idx = 8 * t
        hour_of_day = t % 24
        
        # Tarifa do período
        if config.tariff.pontaStartHour <= hour_of_day < config.tariff.pontaEndHour:
            c_import = config.tariff.rates.get('ponta', 1.88)
        elif hour_of_day in config.tariff.intermHours:
            c_import = config.tariff.rates.get('intermediario', 1.15)
        else:
            c_import = config.tariff.rates.get('foraPonta', 0.61)

        c_export = config.tariff.rates.get('injecaoCredito', 0.30)

        # 0: P_ch, 1: P_dis, 2: E_bat, 3: P_turb, 4: P_pump, 5: P_grid_in, 6: P_grid_out, 7: P_curt
        c[base_idx + 0] = c_deg * 0.5                      # Custo desgaste carga
        c[base_idx + 1] = c_deg * 0.5                      # Custo desgaste descarga
        c[base_idx + 2] = -0.001 * (t / H)                 # Incentivo marginal suave a manter SOC alto no fim
        c[base_idx + 3] = 0.01                             # Custo operacional turbina
        c[base_idx + 4] = 0.02                             # Custo operacional bomba
        c[base_idx + 5] = c_import                         # Tarifa importação
        c[base_idx + 6] = -c_export                        # Crédito injeção
        c[base_idx + 7] = 0.05                             # Penalidade vertimento

    # Limites (bounds) de cada variável
    bounds = []
    for t in range(H):
        bounds.append((0.0, P_ch_max))         # P_ch
        bounds.append((0.0, P_dis_max))        # P_dis
        bounds.append((E_min, E_max))          # E_bat
        bounds.append((0.0, P_turb_max))       # P_turb
        bounds.append((0.0, P_pump_max))       # P_pump
        bounds.append((0.0, P_import_max))     # P_grid_in
        bounds.append((0.0, P_export_max))     # P_grid_out
        bounds.append((0.0, None))             # P_curt

    # Restrições de Igualdade: A_eq * x = b_eq
    # 1. Balanço de Potência na Hora t (H restrições):
    #    (P_ren_eff - P_curt) + P_dis + P_turb + P_grid_in - P_ch - P_pump - P_grid_out = Load(t)
    #    ==> -P_ch + P_dis + P_turb - P_pump + P_grid_in - P_grid_out - P_curt = Load(t) - P_ren_eff(t)
    # 2. Dinâmica de Energia da Bateria (H restrições):
    #    t=0: E_bat(0) - eta_ch*P_ch(0) + (1/eta_dis)*P_dis(0) = E_init
    #    t>0: E_bat(t) - E_bat(t-1) - eta_ch*P_ch(t) + (1/eta_dis)*P_dis(t) = 0
    n_eq = 2 * H
    A_eq = np.zeros((n_eq, n_vars))
    b_eq = np.zeros(n_eq)

    # Preencher Balanço de Potência (primeiras H linhas)
    for t in range(H):
        row = t
        b_idx = 8 * t
        A_eq[row, b_idx + 0] = -1.0                    # -P_ch
        A_eq[row, b_idx + 1] = 1.0                     # +P_dis
        A_eq[row, b_idx + 3] = 1.0                     # +P_turb
        A_eq[row, b_idx + 4] = -1.0                    # -P_pump
        A_eq[row, b_idx + 5] = 1.0                     # +P_grid_in
        A_eq[row, b_idx + 6] = -1.0                    # -P_grid_out
        A_eq[row, b_idx + 7] = -1.0                    # -P_curt
        b_eq[row] = load_demand_kw[t] - P_ren_eff[t]

    # Preencher Dinâmica da Bateria (próximas H linhas)
    inv_eta_dis = 1.0 / eta_dis if eta_dis > 0 else 1.0
    for t in range(H):
        row = H + t
        b_idx = 8 * t
        A_eq[row, b_idx + 2] = 1.0                     # E_bat(t)
        A_eq[row, b_idx + 0] = -eta_ch                 # -eta_ch * P_ch(t)
        A_eq[row, b_idx + 1] = inv_eta_dis             # +(1/eta_dis) * P_dis(t)
        if t == 0:
            b_eq[row] = E_init
        else:
            prev_b_idx = 8 * (t - 1)
            A_eq[row, prev_b_idx + 2] = -1.0           # -E_bat(t-1)
            b_eq[row] = 0.0

    # Resolver via scipy.optimize.linprog (solver highs)
    res = linprog(c, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs")

    if not res.success:
        return LPDispatchSolution(
            success=False,
            status_message=f"Falha na otimização linear: {res.message}",
            total_cost_brl=0.0,
            battery_charge_kw=[],
            battery_discharge_kw=[],
            battery_soc_kwh=[],
            hydro_turbine_kw=[],
            hydro_pump_kw=[],
            grid_import_kw=[],
            grid_export_kw=[],
            curtailed_kw=[],
        )

    # Extrair vetores de resultados
    x_opt = res.x
    sol = LPDispatchSolution(
        success=True,
        status_message="Otimização HiGHS convergiu com sucesso",
        total_cost_brl=float(res.fun),
        battery_charge_kw=[float(x_opt[8*t + 0]) for t in range(H)],
        battery_discharge_kw=[float(x_opt[8*t + 1]) for t in range(H)],
        battery_soc_kwh=[float(x_opt[8*t + 2]) for t in range(H)],
        hydro_turbine_kw=[float(x_opt[8*t + 3]) for t in range(H)],
        hydro_pump_kw=[float(x_opt[8*t + 4]) for t in range(H)],
        grid_import_kw=[float(x_opt[8*t + 5]) for t in range(H)],
        grid_export_kw=[float(x_opt[8*t + 6]) for t in range(H)],
        curtailed_kw=[float(x_opt[8*t + 7]) for t in range(H)],
    )

    return sol


# ==========================================
# Main Execution for Testing
# ==========================================

if __name__ == "__main__":
    print("=" * 60)
    print("MPC Engine Python - Hybrid Trimodal + Tarifa Branca")
    print("=" * 60)
    
    # Create configuration
    config = create_default_config()
    print(f"\nConfiguração:")
    print(f"  Solar: {config.solar.installedCapacityKw:.0f} kWp")
    print(f"  Eólica: {config.wind.ratedPowerKw:.0f} kW")
    print(f"  Hidro: {config.hydro.ratedPowerKw:.0f} kW")
    print(f"  Bateria: {config.battery.nominalCapacityKwh:.0f} kWh")
    print(f"  Horizonte MPC: {config.predictionHorizonHours}h")
    
    # Create sample profile (7 days)
    profile = create_sample_profile(days=7)
    print(f"\nPerfil: {len(profile)} horas ({len(profile)//24} dias)")
    
    # Run MPC simulation
    print("\nExecutando simulação MPC...")
    result = run_mpc_simulation(profile, config)
    
    # Print summary
    s = result.summary
    print("\n" + "=" * 60)
    print("RESULTADOS DA SIMULAÇÃO MPC")
    print("=" * 60)
    print(f"Horas simuladas: {s.totalHours}")
    print(f"\n--- Geração ---")
    print(f"  Solar:  {s.totalSolarEnergyKwh:,.0f} kWh")
    print(f"  Eólica: {s.totalWindEnergyKwh:,.0f} kWh")
    print(f"  Hidro:  {s.totalHydroEnergyKwh:,.0f} kWh")
    print(f"  Total Renovável: {s.totalRenewableGenKwh:,.0f} kWh")
    print(f"\n--- Rede ---")
    print(f"  Importação: {s.totalGridImportKwh:,.0f} kWh")
    print(f"  Exportação: {s.totalGridExportKwh:,.0f} kWh")
    print(f"  Curtailment: {s.totalCurtailedKwh:,.0f} kWh")
    print(f"\n--- Ponta (Peak Shaving) ---")
    print(f"  Importação MPC: {s.pontaImportKwhMpc:,.0f} kWh")
    print(f"  Importação Baseline: {s.pontaImportKwhBaseline:,.0f} kWh")
    print(f"  Redução Pico: {s.pontaPeakReductionKw:.1f} kW ({s.pontaPeakReductionPercent:.1f}%)")
    print(f"\n--- Bateria ---")
    print(f"  Throughput: {s.batteryThroughputKwh:,.0f} kWh")
    print(f"  Ciclos Equiv.: {s.batteryEquivalentCycles:.2f}")
    print(f"\n--- Econômico ---")
    print(f"  Custo MPC: R$ {s.totalCostMpc:,.2f}")
    print(f"  Custo Baseline: R$ {s.totalCostBaseline:,.2f}")
    print(f"  Custo Convencional: R$ {s.totalCostConventional:,.2f}")
    print(f"  Economia vs Baseline: R$ {s.savingsVsBaseline:,.2f} ({s.savingsPercentVsBaseline:.1f}%)")
    print(f"  Economia vs Convencional: R$ {s.savingsVsConventional:,.2f} ({s.savingsPercentVsConventional:.1f}%)")
    print(f"\n--- Métricas de Desempenho ---")
    print(f"  Autoconsumo: {s.renewableSelfConsumptionPercent:.1f}%")
    print(f"  Auto-suficiência: {s.renewableSelfSufficiencyPercent:.1f}%")
    print(f"  CO2 Evitado: {s.co2EmissionsAvoidedKg:,.0f} kg")
    
    print("\n[OK] Simulacao concluida com sucesso!")