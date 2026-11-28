#!/usr/bin/env python3
"""CUC v0.2 Reference Modular Oscillator Benchmark Runner & Reproducibility Manifest.

Executes the matched-budget model comparisons and throughput-window sweep specified
in experiments/README.md and CHARTER.md Sections 82-90 (linked to claims CUC-H1
through CUC-H9). Generates a deterministic JSON manifest with SHA-256 input hashes.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.cuc_core import ModularNetworkConfig, ModularOscillatorBenchmark

COMPARISON_MODES: List[str] = [
    "uncoupled",
    "kuramoto",
    "amplitude_only",
    "phase_error_only",
    "fource_augmented",
]


def _get_git_commit() -> str:
    """Return current short git commit SHA or 'untracked' if run outside git."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL
        )
        return out.decode("utf-8").strip()
    except Exception:
        return "untracked"


def _sha256_payload(payload: Any) -> str:
    """Deterministic SHA-256 hash of a JSON-serializable object."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _mean(values: List[float]) -> float:
    return (sum(values) / len(values)) if values else 0.0


def run_model_comparison(
    seeds: List[int],
    base_params: Dict[str, Any],
) -> Dict[str, Dict[str, Any]]:
    """Run all 5 matched-budget coupling modes across seeds (Section 88)."""
    summary: Dict[str, Dict[str, Any]] = {}

    for mode in COMPARISON_MODES:
        r_g_list: List[float] = []
        r_l_list: List[float] = []
        r_i_list: List[float] = []
        d_list: List[float] = []
        q_list: List[float] = []
        surv_list: List[float] = []
        occ_list: List[float] = []
        ret_times: List[float] = []
        numerically_stable = True

        for seed in seeds:
            cfg = ModularNetworkConfig(coupling_mode=mode, seed=seed, **base_params)
            res = ModularOscillatorBenchmark(cfg).run(
                perturbation_step=80, perturbation_amp=1.4
            )
            p = res["persistence"]

            metrics = [
                float(res["final_r_G"]),
                float(res["final_r_L"]),
                float(res["final_r_I"]),
                float(res["final_D"]),
                float(res["final_Q_CUC"]),
            ]
            if any(not math.isfinite(v) for v in metrics):
                numerically_stable = False

            r_g_list.append(float(res["final_r_G"]))
            r_l_list.append(float(res["final_r_L"]))
            r_i_list.append(float(res["final_r_I"]))
            d_list.append(float(res["final_D"]))
            q_list.append(float(res["final_Q_CUC"]))
            surv_list.append(float(p["continuous_survival"] or 0.0))
            occ_list.append(float(p["occupancy_persistence"] or 0.0))
            if p["tau_return"] is not None:
                ret_times.append(float(p["tau_return"]))

        summary[mode] = {
            "n_seeds": len(seeds),
            "numerically_stable": numerically_stable,
            "mean_final_r_G": round(_mean(r_g_list), 4),
            "mean_final_r_L": round(_mean(r_l_list), 4),
            "mean_final_r_I": round(_mean(r_i_list), 4),
            "mean_final_D": round(_mean(d_list), 4),
            "mean_final_Q_CUC": round(_mean(q_list), 4),
            "continuous_survival_rate": round(_mean(surv_list), 4),
            "mean_occupancy_persistence": round(_mean(occ_list), 4),
            "return_fraction": round(len(ret_times) / len(seeds), 4),
            "mean_return_time": round(_mean(ret_times), 4) if ret_times else None,
        }

    return summary


def run_throughput_window_probe(
    seeds: List[int],
    base_params: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Test CUC-H4 non-monotonic operating window (starvation vs. target vs. overload)."""
    j_levels = [0.15, 0.55, 1.00, 1.45, 1.85]
    probe_results: List[Dict[str, Any]] = []

    for j_val in j_levels:
        occ_vals: List[float] = []
        d_vals: List[float] = []
        for seed in seeds:
            params = dict(base_params)
            params["throughput_j"] = j_val
            cfg = ModularNetworkConfig(
                coupling_mode="fource_augmented", seed=seed, **params
            )
            res = ModularOscillatorBenchmark(cfg).run(
                perturbation_step=80, perturbation_amp=1.4
            )
            occ_vals.append(float(res["persistence"]["occupancy_persistence"] or 0.0))
            d_vals.append(float(res["final_D"]))

        probe_results.append(
            {
                "throughput_j": j_val,
                "mean_occupancy_persistence": round(_mean(occ_vals), 4),
                "mean_final_D": round(_mean(d_vals), 4),
            }
        )

    return probe_results


def execute_benchmark(write_manifest: bool = True) -> Dict[str, Any]:
    """Execute the full v0.2 benchmark protocol and emit a reproducibility manifest."""
    seeds = list(range(7, 12))
    base_params = asdict(ModularNetworkConfig())
    base_params.pop("coupling_mode")
    base_params.pop("seed")

    config_payload = {
        "experiment_id": "EXP-001-MODULAR-OSCILLATOR-V02",
        "canon_version": "0.2.0-draft.1",
        "linked_claims": [
            "CUC-H1",
            "CUC-H2",
            "CUC-H3",
            "CUC-H4",
            "CUC-H5",
            "CUC-H6",
            "CUC-H7",
            "CUC-H8",
            "CUC-H9",
        ],
        "seed_policy": {"type": "fixed_list", "seeds": seeds},
        "base_parameters": base_params,
    }
    input_hash = _sha256_payload(config_payload)

    comparison = run_model_comparison(seeds, base_params)
    throughput_probe = run_throughput_window_probe(seeds, base_params)

    results_payload = {
        "model_comparison": comparison,
        "throughput_window_probe": throughput_probe,
    }
    output_hash = _sha256_payload(results_payload)

    manifest: Dict[str, Any] = {
        "artifact_id": "MANIFEST-EXP-001",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": _get_git_commit(),
        "entrypoint": "experiments/run_reference_benchmark.py",
        "input_hash_sha256": input_hash,
        "output_hash_sha256": output_hash,
        "configuration": config_payload,
        "results": results_payload,
        "review_status": "generated_e2_synthetic_baseline",
    }

    if write_manifest:
        out_dir = ROOT / "experiments" / "manifests"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "exp_001_v0_2_manifest.json"
        out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    return manifest


def main() -> int:
    manifest = execute_benchmark(write_manifest=True)
    comp = manifest["results"]["model_comparison"]
    probe = manifest["results"]["throughput_window_probe"]

    print("# CUC v0.2 Reference Benchmark Results (EXP-001)")
    print(f"Input SHA-256 : {manifest['input_hash_sha256']}")
    print(f"Output SHA-256: {manifest['output_hash_sha256']}\n")

    print("## 1. Matched-Budget Coupling Comparison (5 Seeds)")
    print("| Mode | Mean r_G | Mean r_I | Mean D(t) | Mean Q_CUC | Occupancy P_T | Return Frac |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for mode in COMPARISON_MODES:
        row = comp[mode]
        print(
            f"| {mode} | {row['mean_final_r_G']:.4f} | {row['mean_final_r_I']:.4f} "
            f"| {row['mean_final_D']:.4f} | {row['mean_final_Q_CUC']:.4f} "
            f"| {row['mean_occupancy_persistence']:.4f} | {row['return_fraction']:.2f} |"
        )

    print("\n## 2. Throughput Operating Window Probe (CUC-H4, Fource-Augmented)")
    print("| Throughput J | Mean Occupancy P_T | Mean Darkness D(t) |")
    print("|---:|---:|---:|")
    for item in probe:
        print(
            f"| {item['throughput_j']:.2f} | {item['mean_occupancy_persistence']:.4f} "
            f"| {item['mean_final_D']:.4f} |"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
