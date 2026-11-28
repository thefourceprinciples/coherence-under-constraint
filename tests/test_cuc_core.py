#!/usr/bin/env python3
"""Automated unit test suite for src/cuc_core.py per CHARTER.md Section 113."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.cuc_core import (
    ModularNetworkConfig,
    ModularOscillatorBenchmark,
    aggregate_fource,
    bound_fource,
    coherence_gradient,
    constraint_fitness_ratio,
    darkness_attenuation,
    darkness_functional,
    evaluate_ocp_gate,
    evaluate_trajectory_persistence,
    global_phase_coherence,
    interface_bottleneck_scores,
    interface_coherence,
    joint_survival_indicator,
    local_global_divergence,
    module_coherences,
    organization_survival_indicator,
    pairwise_fource_abs,
    pairwise_fource_quad,
    reduced_coherence_closure,
    reduced_cuc_propensity,
    throughput_adequacy,
    wrapped_phase_diff,
)


def test_wrapped_phase_diff_boundaries() -> None:
    """Section 113.1: Wrapped phase differences near -pi, 0, and pi [FOU-1]."""
    assert math.isclose(wrapped_phase_diff(0.5, 0.5), 0.0, abs_tol=1e-12)
    assert math.isclose(wrapped_phase_diff(math.pi, 0.0), math.pi, abs_tol=1e-12)
    assert math.isclose(wrapped_phase_diff(-math.pi + 1e-6, 0.0), -math.pi + 1e-6, abs_tol=1e-9)
    # Wrapping across 2*pi boundary
    assert math.isclose(wrapped_phase_diff(0.1, 2.0 * math.pi - 0.1), 0.2, abs_tol=1e-12)


def test_finite_fource_at_zero_phase_error() -> None:
    """Section 113.2: Finite Fource values at zero phase error [FOU-2, FOU-3, FOU-9]."""
    f_abs = pairwise_fource_abs(2.0, 3.0, 1.0, 1.0, eps_theta=0.05)
    f_quad = pairwise_fource_quad(2.0, 3.0, 1.0, 1.0, eps_theta=0.05, amp_ref=1.0)
    assert math.isfinite(f_abs) and math.isclose(f_abs, 120.0)
    assert math.isfinite(f_quad) and math.isclose(f_quad, 120.0)
    g_val = bound_fource(f_quad)
    assert 0.0 <= g_val < 1.0


def test_common_phase_rotation_invariance() -> None:
    """Section 113.3: Invariance under common phase rotation theta_i -> theta_i + delta."""
    thetas = [0.1, 0.7, -1.2, 2.3]
    amps = [1.0, 1.2, 0.8, 1.5]
    weights = [
        [0.0, 1.0, 0.5, 0.2],
        [1.0, 0.0, 0.5, 0.2],
        [0.5, 0.5, 0.0, 1.0],
        [0.2, 0.2, 1.0, 0.0],
    ]
    shift = 1.732
    rotated = [th + shift for th in thetas]

    assert math.isclose(
        global_phase_coherence(thetas),
        global_phase_coherence(rotated),
        abs_tol=1e-12,
    )
    assert math.isclose(
        aggregate_fource(amps, thetas, weights),
        aggregate_fource(amps, rotated, weights),
        abs_tol=1e-12,
    )
    r_i_orig, m_i_orig = interface_coherence(thetas, [(0, 2), (1, 3)])
    r_i_rot, m_i_rot = interface_coherence(rotated, [(0, 2), (1, 3)])
    assert math.isclose(r_i_orig, r_i_rot, abs_tol=1e-12)
    assert math.isclose(m_i_orig, m_i_rot, abs_tol=1e-12)


def test_aggregate_weight_normalization() -> None:
    """Section 113.4: Aggregate Fource is invariant to positive weight scaling [FOU-5]."""
    thetas = [0.0, 0.2, 0.5]
    amps = [1.0, 1.0, 1.0]
    w1 = [[0.0, 1.0, 2.0], [1.0, 0.0, 3.0], [2.0, 3.0, 0.0]]
    w2 = [[0.0, 10.0, 20.0], [10.0, 0.0, 30.0], [20.0, 30.0, 0.0]]
    assert math.isclose(
        aggregate_fource(amps, thetas, w1),
        aggregate_fource(amps, thetas, w2),
        abs_tol=1e-12,
    )


def test_reduced_closure_half_threshold() -> None:
    """Verify FOU-11 exact > 0.5 threshold equivalence."""
    r_low, flag_low = reduced_coherence_closure(phi_bar=0.4, sigma_omega=0.3, eta=0.2)
    r_high, flag_high = reduced_coherence_closure(phi_bar=0.8, sigma_omega=0.3, eta=0.2)
    assert r_low < 0.5 and not flag_low
    assert r_high > 0.5 and flag_high


def test_multiscale_coherence_bounds_and_bottleneck() -> None:
    """Section 113.5: Coherence bounds in and interface bottleneck detection [CUC-16..39]."""
    # Two internally coherent modules that are pi out of phase with each other
    thetas = [0.0, 0.0, math.pi, math.pi]
    modules = [[0, 1], [2, 3]]
    interface_edges = [(0, 2), (1, 3)]

    r_g = global_phase_coherence(thetas)
    r_mods, r_l = module_coherences(thetas, modules)
    r_i, m_i = interface_coherence(thetas, interface_edges)
    delta_lg = local_global_divergence(r_l, r_g)
    q_int, q_bot = interface_bottleneck_scores(r_mods, r_l, r_i)
    grad = coherence_gradient(r_mods, [(0, 1, 1.0)])

    assert math.isclose(r_l, 1.0, abs_tol=1e-12)
    assert math.isclose(r_g, 0.0, abs_tol=1e-12)
    assert math.isclose(r_i, 0.0, abs_tol=1e-12)
    assert math.isclose(m_i, 1.0, abs_tol=1e-12)
    assert math.isclose(delta_lg, 1.0, abs_tol=1e-12)
    assert math.isclose(q_int, 0.0, abs_tol=1e-12)
    assert math.isclose(q_bot, 0.0, abs_tol=1e-12)
    assert math.isclose(grad, 0.0, abs_tol=1e-12)
def test_throughput_operating_window() -> None:
    """Section 113.7: Throughput adequacy at low (starvation), target, and high (overload) [CUC-13]."""
    psi_low = throughput_adequacy(j_val=0.1, j_star=1.0, s_j=0.4)
    psi_star = throughput_adequacy(j_val=1.0, j_star=1.0, s_j=0.4)
    psi_high = throughput_adequacy(j_val=1.9, j_star=1.0, s_j=0.4)
    assert math.isclose(psi_star, 1.0, abs_tol=1e-12)
    assert psi_low < psi_star
    assert psi_high < psi_star
    assert math.isclose(psi_low, psi_high, abs_tol=1e-12)


def test_darkness_nonnegativity_and_attenuation() -> None:
    """Section 113.8: Darkness nonnegativity D(t) >= 0 and attenuation in (0, 1] [DAR-1..4]."""
    d_zero = darkness_functional(1.0, 0.0, 0.0, 0.0)
    d_high = darkness_functional(0.2, 0.6, 0.4, 0.8)
    assert math.isclose(d_zero, 0.0, abs_tol=1e-12)
    assert d_high > 0.0
    assert math.isclose(darkness_attenuation(d_zero), 1.0, abs_tol=1e-12)
    assert 0.0 < darkness_attenuation(d_high) < 1.0


def test_survival_indicators_and_propensity() -> None:
    """Section 113.6: Survival indicators, propensity bounds, and OCP gate [CUC-23..31, OCP-2]."""
    assert organization_survival_indicator(0.20, 0.35) == 1
    assert organization_survival_indicator(0.40, 0.35) == 0
    assert joint_survival_indicator(1, 1) == 1
    assert joint_survival_indicator(1, 0) == 0

    chi = constraint_fitness_ratio(admissible_count=10, org_preserving_admissible_count=8)
    assert math.isclose(chi, 0.8)

    q_val = reduced_cuc_propensity(1.0, 0.9, chi, 0.95, darkness_d=0.2, lambda_bad=0.1)
    assert q_val > 0.0

    perf = evaluate_trajectory_persistence(
        i_s_series=[1, 1, 0, 0, 1, 1],
        dt=0.1,
        d_org_series=[0.1, 0.1, 0.5, 0.4, 0.1, 0.1],
        eps_return=0.2,
        perturbation_end_step=2,
    )
    assert perf["continuous_survival"] == 0.0
    assert math.isclose(perf["occupancy_persistence"] or 0.0, 4.0 / 6.0, abs_tol=1e-12)
    assert math.isclose(perf["tau_fail"] or 0.0, 0.2, abs_tol=1e-12)
    assert math.isclose(perf["tau_return"] or 0.0, 0.2, abs_tol=1e-12)

    assert evaluate_ocp_gate(True, True, True, True, True) is True
    assert evaluate_ocp_gate(True, False, True, True, True) is False


def test_deterministic_seeded_trajectories_and_broken_boundary() -> None:
    """Section 113.9 & 113.10: Reproducible seeded runs and failure under broken boundary."""
    cfg_a = ModularNetworkConfig(coupling_mode="fource_augmented", steps=50, seed=123)
    cfg_b = ModularNetworkConfig(coupling_mode="fource_augmented", steps=50, seed=123)
    res_a = ModularOscillatorBenchmark(cfg_a).run()
    res_b = ModularOscillatorBenchmark(cfg_b).run()

    assert math.isclose(res_a["final_r_G"], res_b["final_r_G"], abs_tol=1e-12)
    assert math.isclose(res_a["final_D"], res_b["final_D"], abs_tol=1e-12)

    # Deliberately broken boundary (constraint_fitness=0.0, starvation throughput=0.05)
    broken_cfg = ModularNetworkConfig(
        coupling_mode="uncoupled",
        constraint_fitness=0.0,
        throughput_j=0.05,
        steps=50,
        seed=123,
    )
    broken_res = ModularOscillatorBenchmark(broken_cfg).run()
    assert broken_res["persistence"]["continuous_survival"] == 0.0
    assert broken_res["persistence"]["occupancy_persistence"] == 0.0
