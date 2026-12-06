"""Service facade orchestrating simulation execution, counterfactual comparison, and output generation."""

import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import yaml

from episwarm.population.build import build_synthetic_population
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.engine.sim import run_simulation, SimulationResults
from episwarm.analysis.replicates import run_replicates, ReplicateSummary
from episwarm.service.models import (
    RunCreateRequest,
    RunCard,
    RunSummary,
    MetricsSummary,
    MetricBounds,
    TimeSeriesData,
    SpatialOutput,
    AreaSpatialPoint,
    CapacityOutput,
    CompareRequest,
    CompareResponse,
)
from episwarm.mocks.fixtures import (
    create_mock_run_summary,
    create_mock_timeseries,
    create_mock_spatial,
    create_mock_capacity,
)


class SimulationService:
    """Execution engine facade providing headless execution, what-if counterfactuals, and structured outputs."""

    def __init__(
        self,
        regions_dir: Optional[Path] = None,
        diseases_dir: Optional[Path] = None,
        scenarios_dir: Optional[Path] = None,
    ):
        self.regions_dir = Path(regions_dir or "regions")
        self.diseases_dir = Path(diseases_dir or "diseases")
        self.scenarios_dir = Path(scenarios_dir or "scenarios")

    def _resolve_paths(
        self, region_id: str, disease_id: str, scenario_id: str
    ) -> Tuple[Path, Path, Path]:
        """Resolve filesystem paths with graceful fallbacks."""
        r_dir = self.regions_dir / region_id
        if not r_dir.exists():
            r_dir = self.regions_dir / "example_synthetic"

        d_file = self.diseases_dir / f"{disease_id}.yaml"
        if not d_file.exists():
            d_file = self.diseases_dir / "respiratory_generic.yaml"

        s_file = self.scenarios_dir / f"{scenario_id}.yaml"
        if not s_file.exists():
            s_file = self.scenarios_dir / "targeted_containment.yaml"

        return r_dir, d_file, s_file

    def execute_run(
        self,
        req: RunCreateRequest,
        job_id: str,
        step_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
    ) -> Tuple[RunSummary, TimeSeriesData, SpatialOutput, CapacityOutput]:
        """Execute a full simulation run and package all output artifacts."""
        if req.use_mock:
            return (
                create_mock_run_summary(job_id=job_id),
                create_mock_timeseries(job_id=job_id, horizon_days=req.horizon_days or 60),
                create_mock_spatial(job_id=job_id),
                create_mock_capacity(job_id=job_id),
            )

        region_dir, disease_file, scenario_file = self._resolve_paths(
            req.region_id, req.disease_id, req.scenario_id
        )

        with open(disease_file, "r", encoding="utf-8") as f:
            d_pack = DiseasePack(**yaml.safe_load(f))

        with open(scenario_file, "r", encoding="utf-8") as f:
            s_pack = ScenarioPack(**yaml.safe_load(f))

        if req.horizon_days:
            s_pack.horizon_days = req.horizon_days
        s_pack.behavior_mode = req.behavior_mode
        s_pack.random_seed = req.random_seed

        pop = build_synthetic_population(
            region_dir=region_dir,
            scale_agents=req.scale_agents,
            random_seed=req.random_seed,
        )

        # Single primary replicate for fine-grained trajectory time series and spatial telemetry
        job_storage_dir = Path("runs") / job_id
        primary_results = run_simulation(
            pop=pop,
            disease_pack=d_pack,
            scenario_pack=s_pack,
            behavior_mode=req.behavior_mode,
            allow_degrade=req.allow_degrade,
            step_callback=step_callback,
            storage_dir=job_storage_dir,
            job_id=job_id,
        )

        if primary_results.checkpoint is not None:
            job_storage_dir.mkdir(parents=True, exist_ok=True)
            try:
                import pickle
                with open(job_storage_dir / "checkpoint.pkl", "wb") as f:
                    pickle.dump(primary_results.checkpoint, f)
                with open(job_storage_dir / "latest_checkpoint.pkl", "wb") as f:
                    pickle.dump(primary_results.checkpoint, f)
            except Exception:
                pass

        return self.package_results(primary_results, pop, d_pack, s_pack, region_dir, req, job_id)

    def package_results(
        self,
        primary_results: SimulationResults,
        pop: Any,
        d_pack: DiseasePack,
        s_pack: ScenarioPack,
        region_dir: Path,
        req: RunCreateRequest,
        job_id: str,
        region_loaded: Optional[str] = None,
        pack_status: Optional[str] = None,
        synthetic: Optional[bool] = None,
    ) -> Tuple[RunSummary, TimeSeriesData, SpatialOutput, CapacityOutput]:
        """Package SimulationResults into API summary, timeseries, spatial, and capacity DTOs."""
        pk_hosp_primary = float(np.max(primary_results.daily_hospital_demand))
        pk_icu_primary = float(np.max(primary_results.daily_icu_demand))
        inf_state_idx = primary_results.state_names.index("I_symp") if "I_symp" in primary_results.state_names else 0
        pk_day_primary = float(np.argmax(primary_results.daily_state_counts[:, inf_state_idx]))

        # Load unified region DataFrames so replicates use the exact same resource/area inputs as primary
        import pandas as pd
        res_df = pd.read_csv(region_dir / "resources.csv") if (region_dir / "resources.csv").exists() else None
        areas_df = pd.read_csv(region_dir / "areas.csv") if (region_dir / "areas.csv").exists() else None

        # Multi-replicate evaluation
        if req.n_replicates >= 30:
            rep_summary = run_replicates(
                pop=pop,
                disease_pack=d_pack,
                scenario_pack=s_pack,
                n_replicates=req.n_replicates,
                base_seed=req.random_seed,
                behavior_mode=req.behavior_mode,
                resources_df=res_df,
                areas_df=areas_df,
                allow_degrade=req.allow_degrade,
                enable_rumor=getattr(req, "enable_rumor", True),
            )
            # Replicates >= 30: Use true empirical bootstrap/asymptotic 95% confidence intervals
            def _build_bounded_metric(key: str, fallback_mean: float, default_std: float = 0.0) -> MetricBounds:
                m = float(rep_summary.means.get(key, fallback_mean))
                lo = rep_summary.ci_95_lower.get(key)
                hi = rep_summary.ci_95_upper.get(key)
                sd = rep_summary.stds.get(key, default_std)
                return MetricBounds(
                    mean=m,
                    ci_lower=float(lo) if lo is not None else None,
                    ci_upper=float(hi) if hi is not None else None,
                    std=float(sd) if sd is not None else None,
                )

            metrics = MetricsSummary(
                attack_rate=_build_bounded_metric("attack_rate", primary_results.attack_rate),
                peak_day=_build_bounded_metric("peak_day", pk_day_primary, 1.0),
                total_deaths=_build_bounded_metric("total_deaths", float(primary_results.total_deaths)),
                peak_hospital_demand=_build_bounded_metric("peak_hospital_demand", pk_hosp_primary),
                peak_icu_demand=_build_bounded_metric("peak_icu_demand", pk_icu_primary),
                overflow_deaths=_build_bounded_metric("overflow_deaths", float(primary_results.overflow_deaths)),
            )
        elif req.n_replicates > 1:
            # 1 < n_replicates < 30: Report empirical sample mean and sample std, but NO fabricated asymptotic CI
            rep_summary = run_replicates(
                pop=pop,
                disease_pack=d_pack,
                scenario_pack=s_pack,
                n_replicates=req.n_replicates,
                base_seed=req.random_seed,
                behavior_mode=req.behavior_mode,
                resources_df=res_df,
                areas_df=areas_df,
                allow_degrade=req.allow_degrade,
                enable_rumor=getattr(req, "enable_rumor", True),
            )
            def _build_small_n_metric(key: str, fallback_mean: float) -> MetricBounds:
                m = float(rep_summary.means.get(key, fallback_mean))
                sd = float(rep_summary.stds.get(key, 0.0))
                return MetricBounds(
                    mean=m,
                    ci_lower=None,
                    ci_upper=None,
                    std=sd,
                )

            metrics = MetricsSummary(
                attack_rate=_build_small_n_metric("attack_rate", primary_results.attack_rate),
                peak_day=_build_small_n_metric("peak_day", pk_day_primary),
                total_deaths=_build_small_n_metric("total_deaths", float(primary_results.total_deaths)),
                peak_hospital_demand=_build_small_n_metric("peak_hospital_demand", pk_hosp_primary),
                peak_icu_demand=_build_small_n_metric("peak_icu_demand", pk_icu_primary),
                overflow_deaths=_build_small_n_metric("overflow_deaths", float(primary_results.overflow_deaths)),
            )
        else:
            # Single stochastic run (n_replicates == 1): Exactly measured scalars without invented uncertainty bands
            metrics = MetricsSummary(
                attack_rate=MetricBounds(mean=float(primary_results.attack_rate), ci_lower=None, ci_upper=None, std=None),
                peak_day=MetricBounds(mean=pk_day_primary, ci_lower=None, ci_upper=None, std=None),
                total_deaths=MetricBounds(mean=float(primary_results.total_deaths), ci_lower=None, ci_upper=None, std=None),
                peak_hospital_demand=MetricBounds(mean=pk_hosp_primary, ci_lower=None, ci_upper=None, std=None),
                peak_icu_demand=MetricBounds(mean=pk_icu_primary, ci_lower=None, ci_upper=None, std=None),
                overflow_deaths=MetricBounds(mean=float(primary_results.overflow_deaths), ci_lower=None, ci_upper=None, std=None),
            )

        manifest = getattr(primary_results, "manifest", {}) or {}
        runtime_ms = float(manifest.get("runtime_sec", 0.0) * 1000.0)

        # Derive trust tier and validation status from verified validation card
        card_path = Path("docs/validation/VALIDATION_CARD.json")
        val_status = "UNCALIBRATED"
        trust_tier = "Tier 3: Uncalibrated"
        if card_path.exists():
            try:
                cdata = json.loads(card_path.read_text(encoding="utf-8"))
                c_stat = cdata.get("status", "UNCALIBRATED")
                val_status = c_stat
                if c_stat == "VALIDATED":
                    trust_tier = "Tier 1: Validated"
                elif c_stat == "PARTIALLY_VALIDATED":
                    trust_tier = "Tier 2: Partially Validated"
                elif c_stat == "UNVALIDATED":
                    trust_tier = "Tier 3: Unvalidated (Held-out Evaluation Failed)"
                elif c_stat == "COMPROMISED":
                    trust_tier = "Tier 4: Compromised"
                else:
                    trust_tier = "Tier 3: Uncalibrated"
            except Exception:
                pass

        from episwarm.packs.completeness import get_region_status
        default_status, default_syn = get_region_status(region_dir)
        resolved_region_loaded = region_loaded or region_dir.name
        resolved_pack_status = pack_status if pack_status is not None else default_status
        resolved_synthetic = bool(synthetic) if synthetic is not None else default_syn

        run_card = RunCard(
            run_id=job_id,
            requested_mode=req.behavior_mode,
            active_backend=manifest.get("policy_backend", req.behavior_mode),
            decision_counts=manifest.get("decision_counts", {
                "decision_model": 0,
                "cache_hit": 0,
                "student": 0,
                "rule": 0,
                "degraded": 0,
            }),
            cache_hits=manifest.get("cache_hits", 0),
            degraded_count=manifest.get("degraded_count", 0),
            allow_degrade=req.allow_degrade,
            estimated_cost_usd=0.0,
            estimated_latency_ms=runtime_ms,
            assumed_or_synthetic_inputs=[
                str(a.get("parameter", "")) if isinstance(a, dict) else str(a)
                for a in getattr(primary_results, "assumptions", [])
            ],
            replicate_count=req.n_replicates,
            trust_tier=trust_tier,
            region_loaded=resolved_region_loaded,
            region_requested=req.region_id,
            pack_status=resolved_pack_status,
            synthetic=resolved_synthetic,
        )

        summary = RunSummary(
            job_id=job_id,
            region_id=req.region_id,
            disease_id=d_pack.name,
            scenario_id=s_pack.name,
            behavior_mode=req.behavior_mode,
            scale_agents=req.scale_agents,
            n_replicates=req.n_replicates,
            metrics=metrics,
            validation_status=val_status,
            validation_card_url="/api/v1/validation/card",
            is_mock=False,
            banner="SYNTHETIC DATA" if resolved_synthetic else None,
            run_card=run_card,
            region_loaded=resolved_region_loaded,
            region_requested=req.region_id,
            pack_status=resolved_pack_status,
            synthetic=resolved_synthetic,
        )

        timeseries = self._build_timeseries(primary_results, job_id)
        spatial = self._build_spatial(primary_results, region_dir, job_id)
        capacity = self._build_capacity(primary_results, job_id, region_dir=region_dir)

        return summary, timeseries, spatial, capacity

    def _build_timeseries(self, results: SimulationResults, job_id: str) -> TimeSeriesData:
        """Extract multi-state daily trajectories from simulation telemetry."""
        n_days = results.horizon_days
        days = list(range(n_days))

        daily_states: Dict[str, List[float]] = {}
        for s_idx, s_name in enumerate(results.state_names):
            daily_states[s_name] = [
                float(results.daily_state_counts[d, s_idx]) for d in range(n_days)
            ]

        # Extract daily deaths
        death_idx = results.state_names.index("D") if "D" in results.state_names else -1
        daily_d = (
            [float(results.daily_state_counts[d, death_idx]) for d in range(n_days)]
            if death_idx >= 0
            else [0.0] * n_days
        )

        compliance = None
        if results.daily_mean_compliance is not None:
            compliance = [float(v) for v in results.daily_mean_compliance[:n_days]]

        rumors = None
        if results.daily_rumor_beliefs:
            rumors = {k: [float(v) for v in arr[:n_days]] for k, arr in results.daily_rumor_beliefs.items()}

        return TimeSeriesData(
            job_id=job_id,
            horizon_days=n_days,
            days=days,
            state_names=results.state_names,
            daily_states=daily_states,
            daily_hospital_demand=[float(v) for v in results.daily_hospital_demand[:n_days]],
            daily_icu_demand=[float(v) for v in results.daily_icu_demand[:n_days]],
            daily_deaths=daily_d,
            daily_mean_compliance=compliance,
            daily_rumor_beliefs=rumors,
            is_mock=False,
        )

    def _build_spatial(
        self, results: SimulationResults, region_dir: Path, job_id: str
    ) -> SpatialOutput:
        """Construct multi-layer isometric diorama spatial layout with borough infection rates."""
        areas_file = region_dir / "areas.csv"
        if not areas_file.exists():
            areas_file = self.regions_dir / "example_synthetic" / "areas.csv"

        df_areas = pd.read_csv(areas_file)
        n_areas = len(df_areas)
        cols = int(np.ceil(np.sqrt(n_areas)))

        areas: List[AreaSpatialPoint] = []
        n_days = results.horizon_days

        for idx, row in df_areas.iterrows():
            col_idx = idx % cols
            row_idx = idx // cols
            iso_x = float((col_idx - row_idx) * 90)
            iso_y = float((col_idx + row_idx) * 45)

            pop_val = int(row.get("population", 50000))
            density = float(row.get("density", 4500))

            if results.daily_area_infections is not None and idx < results.daily_area_infections.shape[1]:
                inc_arr = [float(results.daily_area_infections[d, idx]) for d in range(n_days)]
                tot_inf = int(np.sum(results.daily_area_infections[:, idx]))
                pk_d = int(np.argmax(results.daily_area_infections[:, idx]))
            else:
                inc_arr = [0.0] * n_days
                tot_inf = 0
                pk_d = 0

            ar = float(tot_inf / pop_val) if pop_val > 0 else 0.0

            areas.append(
                AreaSpatialPoint(
                    area_id=str(row.get("area_id", f"A{idx:02d}")),
                    name=str(row.get("name", row.get("area_id", f"Area {idx+1}"))),
                    population=pop_val,
                    density=density,
                    iso_x=iso_x,
                    iso_y=iso_y,
                    total_infections=tot_inf,
                    attack_rate=round(ar, 4),
                    daily_incident_infections=inc_arr,
                    peak_day=pk_d,
                )
            )

        layers = [
            {"id": "household", "name": "Households & Residential", "color": "#4a90e2", "altitude": 0},
            {"id": "school", "name": "Schools & Education", "color": "#f5a623", "altitude": 30},
            {"id": "workplace", "name": "Commercial & Workplaces", "color": "#7ed321", "altitude": 60},
            {"id": "healthcare", "name": "Clinics & Hospitals", "color": "#d0021b", "altitude": 90},
            {"id": "transit", "name": "Commute & Transit Network", "color": "#9013fe", "altitude": 15},
        ]

        return SpatialOutput(
            job_id=job_id,
            region_id=region_dir.name,
            n_areas=len(areas),
            areas=areas,
            layers=layers,
            is_mock=False,
        )

    def _build_capacity(self, results: SimulationResults, job_id: str, region_dir: Optional[Path] = None) -> CapacityOutput:
        """Calculate hospital bed and ICU capacity utilization from real regional capacity (None when unavailable)."""
        hosp_demand = [float(v) for v in results.daily_hospital_demand]
        icu_demand = [float(v) for v in results.daily_icu_demand]

        hosp_cap: Optional[float] = None
        icu_cap: Optional[float] = None
        if region_dir is not None:
            from episwarm.engine.resources import RegionalResourceSystem
            res_df = RegionalResourceSystem.compile_capacity_to_resources_df(region_dir)
            if res_df is not None and not res_df.empty:
                id_col = "resource_id" if "resource_id" in res_df.columns else ("resource_type" if "resource_type" in res_df.columns else None)
                val_col = "nominal" if "nominal" in res_df.columns else ("capacity" if "capacity" in res_df.columns else None)
                if id_col and val_col:
                    hosp_rows = res_df[res_df[id_col].astype(str).str.lower() == "res_bed"]
                    icu_rows = res_df[res_df[id_col].astype(str).str.lower() == "res_support"]
                    if not hosp_rows.empty:
                        hosp_cap = float(hosp_rows[val_col].sum())
                    if not icu_rows.empty:
                        icu_cap = float(icu_rows[val_col].sum())

        hosp_overflow = sum(1 for d in hosp_demand if d > hosp_cap) if hosp_cap is not None else None
        icu_overflow = sum(1 for d in icu_demand if d > icu_cap) if icu_cap is not None else None
        cap_status = "available" if (hosp_cap is not None or icu_cap is not None) else "unavailable"

        unmet = {}
        for k, v in results.daily_unmet_demand.items():
            if isinstance(v, (list, np.ndarray)):
                unmet[k] = [int(x) for x in v]
            else:
                unmet[k] = [int(v)]

        return CapacityOutput(
            job_id=job_id,
            hospital_capacity_beds=hosp_cap,
            icu_capacity_beds=icu_cap,
            capacity_status=cap_status,
            daily_hospital_demand=hosp_demand,
            daily_icu_demand=icu_demand,
            overflow_days_hospital=hosp_overflow,
            overflow_days_icu=icu_overflow,
            overflow_deaths=results.overflow_deaths,
            daily_unmet_demand=unmet,
            is_mock=False,
        )

    def execute_compare(self, req: CompareRequest) -> CompareResponse:
        """Run paired stochastic counterfactual evaluation between two intervention policies."""
        region_dir, disease_file, _ = self._resolve_paths(
            req.region_id, req.disease_id, req.scenario_a
        )

        with open(disease_file, "r", encoding="utf-8") as f:
            d_pack = DiseasePack(**yaml.safe_load(f))

        scen_a_file = self.scenarios_dir / f"{req.scenario_a}.yaml"
        if not scen_a_file.exists():
            scen_a_file = self.scenarios_dir / "baseline.yaml"
        with open(scen_a_file, "r", encoding="utf-8") as f:
            s_pack_a = ScenarioPack(**yaml.safe_load(f))

        scen_b_file = self.scenarios_dir / f"{req.scenario_b}.yaml"
        if not scen_b_file.exists():
            scen_b_file = self.scenarios_dir / "targeted_containment.yaml"
        with open(scen_b_file, "r", encoding="utf-8") as f:
            s_pack_b = ScenarioPack(**yaml.safe_load(f))

        pop = build_synthetic_population(
            region_dir=region_dir,
            scale_agents=req.scale_agents,
            random_seed=req.random_seed,
        )

        summary = run_replicates(
            pop=pop,
            disease_pack=d_pack,
            scenario_pack=s_pack_a,
            paired_scenario=s_pack_b,
            n_replicates=req.n_replicates,
            base_seed=req.random_seed,
            behavior_mode=req.behavior_mode,
        )

        return CompareResponse(
            scenario_a=req.scenario_a,
            scenario_b=req.scenario_b,
            n_replicates=req.n_replicates,
            means_a={k: float(v) for k, v in summary.means.items()},
            delta_means={k: float(v) for k, v in (summary.delta_means or {}).items()},
            delta_ci_95_lower={k: float(v) for k, v in (summary.delta_ci_95_lower or {}).items()},
            delta_ci_95_upper={k: float(v) for k, v in (summary.delta_ci_95_upper or {}).items()},
            comparison={
                "delta_attack_rate": float(summary.delta_means.get("attack_rate", 0.0)) if summary.delta_means else 0.0,
                "delta_deaths": float(summary.delta_means.get("total_deaths", 0.0)) if summary.delta_means else 0.0,
                "delta_peak_hospital": float(summary.delta_means.get("peak_hospital_demand", 0.0)) if summary.delta_means else 0.0,
            },
            validation_status="UNCALIBRATED",
        )
