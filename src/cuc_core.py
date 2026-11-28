#!/usr/bin/env python3
"""Canonical CUC v0.2 Core Dynamical and Diagnostic Engine.

Implements the formal primitives, multiscale coherence observables,
Fource interaction functionals, Darkness diagnostics, persistence metrics,
and Orbital Coherence Principle (OCP) gates specified in CHARTER.md
(v0.2.0-draft.1, G01-T003 / FR-003).
"""

from __future__ import annotations

import cmath
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. Phase & Fource Layer (FOU-1 through FOU-11)
# =============================================================================


def wrapped_phase_diff(theta_i: float, theta_j: float) -> float:
    """Signed wrapped phase difference in (-pi, pi]. [FOU-1]"""
    return math.atan2(math.sin(theta_i - theta_j), math.cos(theta_i - theta_j))


def pairwise_fource_abs(
    amp_i: float,
    amp_j: float,
    theta_i: float,
    theta_j: float,
    eps_theta: float = 0.05,
) -> float:
    """Regularized absolute-error pairwise Fource functional. [FOU-2]"""
    if eps_theta <= 0.0:
        raise ValueError("eps_theta must be strictly positive.")
    dtheta = abs(wrapped_phase_diff(theta_i, theta_j))
    return (amp_i * amp_j) / (dtheta + eps_theta)


def pairwise_fource_quad(
    amp_i: float,
    amp_j: float,
    theta_i: float,
    theta_j: float,
    eps_theta: float = 0.05,
    amp_ref: float = 1.0,
) -> float:
    """Dimensionless smooth quadratic-error Fource functional. [FOU-3, FOU-4]"""
    if eps_theta <= 0.0 or amp_ref <= 0.0:
        raise ValueError("eps_theta and amp_ref must be strictly positive.")
    dtheta = wrapped_phase_diff(theta_i, theta_j)
    norm_amp = (amp_i / amp_ref) * (amp_j / amp_ref)
    return norm_amp / (dtheta * dtheta + eps_theta)


def bound_fource(z: float) -> float:
    """Smooth bounded transformation g(z) = z / (1 + z) in [0, 1). [FOU-9]"""
    z_pos = max(0.0, z)
    return z_pos / (1.0 + z_pos)


def aggregate_fource(
    amplitudes: Sequence[float],
    thetas: Sequence[float],
    weights: Sequence[Sequence[float]],
    eps_theta: float = 0.05,
    amp_ref: float = 1.0,
) -> float:
    """Weighted aggregate Fource over undirected pairs i < j. [FOU-5]"""
    n = len(thetas)
    num = 0.0
    den = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            w_ij = weights[i][j]
            if w_ij > 0.0:
                phi_ij = pairwise_fource_quad(
                    amplitudes[i], amplitudes[j], thetas[i], thetas[j], eps_theta, amp_ref
                )
                num += w_ij * phi_ij
                den += w_ij
    return (num / den) if den > 0.0 else 0.0


def reduced_coherence_closure(
    phi_bar: float, sigma_omega: float, eta: float
) -> Tuple[float, bool]:
    """Reduced coherence closure r_hat and > 0.5 threshold check. [FOU-10, FOU-11]"""
    denom = phi_bar + sigma_omega + eta
    r_hat = (phi_bar / denom) if denom > 0.0 else 0.0
    above_half = phi_bar > (sigma_omega + eta)
    return r_hat, above_half
# =============================================================================
# 2. Multiscale Coherence & Interface Metrics (CUC-16 through CUC-21, CUC-37-39)
# =============================================================================


def global_phase_coherence(thetas: Sequence[float]) -> float:
    """Standard global phase-order parameter r_G in. [CUC-16]"""
    n = len(thetas)
    if n == 0:
        return 0.0
    z_sum = sum(cmath.exp(1j * th) for th in thetas)
    return abs(z_sum) / n


def module_coherences(
    thetas: Sequence[float], modules: Sequence[Sequence[int]]
) -> Tuple[List[float], float]:
    """Per-module coherence r_a and weighted mean local coherence r_L. [CUC-17, CUC-18]"""
    n_total = len(thetas)
    if n_total == 0 or not modules:
        return [], 0.0
    r_mods: List[float] = []
    r_local = 0.0
    for mod in modules:
        if not mod:
            r_mods.append(0.0)
            continue
        z_sum = sum(cmath.exp(1j * thetas[idx]) for idx in mod)
        r_a = abs(z_sum) / len(mod)
        r_mods.append(r_a)
        r_local += (len(mod) / n_total) * r_a
    return r_mods, min(1.0, max(0.0, r_local))


def local_global_divergence(r_local: float, r_global: float) -> float:
    """Multiscale divergence Delta_LG = r_L - r_G. [CUC-19]"""
    return r_local - r_global


def interface_coherence(
    thetas: Sequence[float], interface_edges: Sequence[Tuple[int, int]]
) -> Tuple[float, float]:
    """Interface coherence r_I and normalized mismatch M_I = 1 - r_I. [CUC-20, CUC-21]"""
    if not interface_edges:
        return 1.0, 0.0
    z_sum = sum(cmath.exp(1j * (thetas[i] - thetas[j])) for i, j in interface_edges)
    r_i = abs(z_sum) / len(interface_edges)
    r_i = min(1.0, max(0.0, r_i))
    return r_i, 1.0 - r_i


def interface_bottleneck_scores(
    r_mods: Sequence[float], r_local: float, r_interface: float
) -> Tuple[float, float]:
    """Product Q_interface and minimum bottleneck Q_bottleneck. [CUC-37, CUC-38]"""
    q_interface = r_local * r_interface
    candidates = list(r_mods) + [r_interface]
    q_bottleneck = min(candidates) if candidates else 0.0
    return q_interface, q_bottleneck


def coherence_gradient(
    r_mods: Sequence[float], module_edges: Sequence[Tuple[int, int, float]]
) -> float:
    """Weighted cross-boundary coherence gradient G_R. [CUC-39]"""
    return sum(w * abs(r_mods[a] - r_mods[b]) for a, b, w in module_edges)


# =============================================================================
# 3. Constraint Fitness, Throughput Window & Darkness (CUC-10-13, DAR-1-4)
# =============================================================================


def constraint_fitness_ratio(
    admissible_count: int, org_preserving_admissible_count: int
) -> float:
    """Measure ratio chi_M = mu(A_M intersect G_O) / mu(A_M) in. [CUC-11]"""
    if admissible_count <= 0:
        return 0.0
    ratio = org_preserving_admissible_count / admissible_count
    return min(1.0, max(0.0, ratio))


def constraint_window_adequacy(
    m_val: float, m_star: float, s_m: float
) -> float:
    """Unimodal constraint-window adequacy psi_M(m) in. [CUC-42]"""
    if s_m <= 0.0:
        raise ValueError("s_m must be strictly positive.")
    return math.exp(-((m_val - m_star) ** 2) / (2.0 * s_m * s_m))


def throughput_adequacy(
    j_val: float,
    j_star: float,
    s_j: float,
    j_min: float = 0.0,
    j_max: float = float("inf"),
) -> float:
    """Gaussian operating-window throughput adequacy psi_J(t) in. [CUC-12, CUC-13]"""
    if s_j <= 0.0:
        raise ValueError("s_j must be strictly positive.")
    if j_val < j_min or j_val > j_max:
        return 0.0
    return math.exp(-((j_val - j_star) ** 2) / (2.0 * s_j * s_j))


def darkness_functional(
    r_global: float,
    noise_level: float,
    boundary_failure: float,
    interface_mismatch: float,
    weights: Tuple[float, float, float, float] = (0.25, 0.25, 0.25, 0.25),
) -> float:
    """Baseline nonnegative Darkness Functional D(t) >= 0. [DAR-1, DAR-2]"""
    alpha, beta, gamma, delta = weights
    if any(w < 0.0 for w in weights):
        raise ValueError("Darkness weights must be nonnegative.")
    d_val = (
        alpha * max(0.0, 1.0 - r_global)
        + beta * max(0.0, noise_level)
        + gamma * max(0.0, boundary_failure)
        + delta * max(0.0, interface_mismatch)
    )
    return max(0.0, d_val)


def darkness_attenuation(d_val: float) -> float:
    """Darkness attenuation factor a_D(t) = exp(-D(t)) in (0, 1]. [DAR-4]"""
    return math.exp(-max(0.0, d_val))
# =============================================================================
# 4. Persistence, Propensity & Orbital Coherence Principle (CUC-23-34, OCP-1-4)
# =============================================================================


def organization_survival_indicator(d_org: float, eps_org: float) -> int:
    """Indicator I_O(t) = 1{d_O <= eps_O}. [CUC-7, CUC-23]"""
    return 1 if d_org <= eps_org else 0


def joint_survival_indicator(i_org: int, i_viability: int) -> int:
    """Joint organizational-viability indicator I_S(t) = I_O(t) * I_V(t). [CUC-24]"""
    return 1 if (i_org == 1 and i_viability == 1) else 0


def reduced_cuc_propensity(
    capacity_k: float,
    coherence_est: float,
    chi_m: float,
    psi_j: float,
    darkness_d: float,
    lambda_bad: float,
) -> float:
    """Reduced dimensionless persistence-support propensity Q_CUC. [CUC-31]"""
    atten = darkness_attenuation(darkness_d)
    loss_denom = 1.0 + max(0.0, lambda_bad)
    return max(0.0, capacity_k) * coherence_est * chi_m * psi_j * (atten / loss_denom)


def evaluate_trajectory_persistence(
    i_s_series: Sequence[int],
    dt: float,
    d_org_series: Optional[Sequence[float]] = None,
    eps_return: float = 0.15,
    perturbation_end_step: Optional[int] = None,
) -> Dict[str, Optional[float]]:
    """Compute S(T), P_T^occ, failure time tau_fail, and return time tau_return. [CUC-25-28, OCP-1]"""
    n_steps = len(i_s_series)
    if n_steps == 0:
        return {
            "continuous_survival": 0.0,
            "occupancy_persistence": 0.0,
            "tau_fail": 0.0,
            "tau_return": None,
        }

    tau_fail: Optional[float] = None
    for idx, val in enumerate(i_s_series):
        if val == 0:
            tau_fail = idx * dt
            break

    continuous_survival = 1.0 if tau_fail is None else 0.0
    occupancy_persistence = sum(i_s_series) / n_steps

    tau_return: Optional[float] = None
    if d_org_series is not None and perturbation_end_step is not None:
        for idx in range(perturbation_end_step + 1, min(n_steps, len(d_org_series))):
            if i_s_series[idx] == 1 and d_org_series[idx] <= eps_return:
                tau_return = (idx - perturbation_end_step) * dt
                break

    return {
        "continuous_survival": continuous_survival,
        "occupancy_persistence": occupancy_persistence,
        "tau_fail": tau_fail,
        "tau_return": tau_return,
    }


def evaluate_ocp_gate(
    is_bounded: bool,
    has_returned: bool,
    has_phase_support: bool,
    survived_perturbation: bool,
    model_adequate: bool,
) -> bool:
    """Orbital Coherence Principle 5-part validation gate. [OCP-2]"""
    return (
        is_bounded
        and has_returned
        and has_phase_support
        and survived_perturbation
        and model_adequate
    )


# =============================================================================
# 5. Modular Oscillator Dynamics Engine (EXP-1, EXP-2)
# =============================================================================


@dataclass
class ModularNetworkConfig:
    """Configuration for the v0.2 Modular Oscillator Reference Benchmark. [EXP-1, EXP-2]"""

    n_oscillators: int = 12
    modules: List[List[int]] = field(
        default_factory=lambda: [list(range(0, 4)), list(range(4, 8)), list(range(8, 12))]
    )
    coupling_mode: str = "fource_augmented"
    coupling_gain: float = 1.2
    within_module_weight: float = 1.0
    between_module_weight: float = 0.25
    eps_theta: float = 0.05
    amp_ref: float = 1.0
    noise_sigma: float = 0.15
    throughput_j: float = 1.0
    throughput_star: float = 1.0
    throughput_width: float = 0.5
    constraint_fitness: float = 0.85
    eps_org: float = 0.35
    dt: float = 0.05
    steps: int = 200
    seed: int = 42
class ModularOscillatorBenchmark:
    """Executes matched-budget SDE trajectories comparing baseline vs. Fource coupling."""

    def __init__(self, config: ModularNetworkConfig) -> None:
        self.cfg = config
        self.rng = random.Random(config.seed)
        self.n = config.n_oscillators
        self.module_of: Dict[int, int] = {}
        for m_idx, members in enumerate(config.modules):
            for node in members:
                self.module_of[node] = m_idx

        self.adj: List[List[float]] = [[0.0] * self.n for _ in range(self.n)]
        self.interface_edges: List[Tuple[int, int]] = []
        for i in range(self.n):
            for j in range(i + 1, self.n):
                same_mod = self.module_of.get(i) == self.module_of.get(j)
                w = (
                    config.within_module_weight
                    if same_mod
                    else config.between_module_weight
                )
                self.adj[i][j] = w
                self.adj[j][i] = w
                if not same_mod and w > 0.0:
                    self.interface_edges.append((i, j))

    def _effective_pair_weights(
        self, thetas: Sequence[float], amplitudes: Sequence[float]
    ) -> List[List[float]]:
        """Compute interaction weights normalized to an equal coupling budget."""
        mode = self.cfg.coupling_mode
        raw: List[List[float]] = [[0.0] * self.n for _ in range(self.n)]
        if mode == "uncoupled":
            return raw

        total_raw = 0.0
        total_adj = 0.0
        for i in range(self.n):
            for j in range(self.n):
                if i == j or self.adj[i][j] <= 0.0:
                    continue
                a_ij = self.adj[i][j]
                total_adj += a_ij
                if mode == "kuramoto":
                    val = a_ij
                elif mode == "amplitude_only":
                    val = (
                        a_ij
                        * (amplitudes[i] / self.cfg.amp_ref)
                        * (amplitudes[j] / self.cfg.amp_ref)
                    )
                elif mode == "phase_error_only":
                    phi_pe = pairwise_fource_quad(
                        self.cfg.amp_ref,
                        self.cfg.amp_ref,
                        thetas[i],
                        thetas[j],
                        self.cfg.eps_theta,
                        self.cfg.amp_ref,
                    )
                    val = a_ij * bound_fource(phi_pe)
                elif mode == "fource_augmented":
                    phi_ij = pairwise_fource_quad(
                        amplitudes[i],
                        amplitudes[j],
                        thetas[i],
                        thetas[j],
                        self.cfg.eps_theta,
                        self.cfg.amp_ref,
                    )
                    val = a_ij * bound_fource(phi_ij)
                else:
                    raise ValueError(f"Unknown coupling_mode: {mode}")
                raw[i][j] = val
                total_raw += val

        scale = (total_adj / total_raw) if total_raw > 0.0 else 0.0
        for i in range(self.n):
            for j in range(self.n):
                raw[i][j] *= scale * self.cfg.coupling_gain
        return raw

    def run(
        self,
        perturbation_step: Optional[int] = 80,
        perturbation_amp: float = 1.4,
    ) -> Dict[str, object]:
        """Integrate Euler-Maruyama trajectory and record canonical CUC diagnostics."""
        omegas = [self.rng.gauss(0.0, 0.25) for _ in range(self.n)]
        amplitudes = [max(0.2, self.rng.gauss(1.0, 0.2)) for _ in range(self.n)]
        thetas = [self.rng.uniform(-0.3, 0.3) for _ in range(self.n)]

        psi_j = throughput_adequacy(
            self.cfg.throughput_j, self.cfg.throughput_star, self.cfg.throughput_width
        )
        effective_sigma = self.cfg.noise_sigma * (1.0 + 1.5 * (1.0 - psi_j))
        sqrt_dt = math.sqrt(self.cfg.dt)

        history: List[Dict[str, float]] = []
        i_s_series: List[int] = []
        d_org_series: List[float] = []

        for step in range(self.cfg.steps):
            if perturbation_step is not None and step == perturbation_step:
                for idx in self.cfg.modules[0]:
                    thetas[idx] = wrapped_phase_diff(thetas[idx], -perturbation_amp)

            r_g = global_phase_coherence(thetas)
            r_mods, r_l = module_coherences(thetas, self.cfg.modules)
            r_i, m_i = interface_coherence(thetas, self.interface_edges)
            delta_lg = local_global_divergence(r_l, r_g)
            phi_bar = aggregate_fource(
                amplitudes, thetas, self.adj, self.cfg.eps_theta, self.cfg.amp_ref
            )

            d_org = (
                0.5 * (1.0 - r_l)
                + 0.3 * m_i
                + 0.2 * (1.0 - self.cfg.constraint_fitness)
            )
            i_org = organization_survival_indicator(d_org, self.cfg.eps_org)
            i_viab = 1 if (psi_j >= 0.25 and m_i <= 0.85) else 0
            i_surv = joint_survival_indicator(i_org, i_viab)

            d_dark = darkness_functional(
                r_global=r_g,
                noise_level=min(1.0, effective_sigma),
                boundary_failure=1.0 - self.cfg.constraint_fitness,
                interface_mismatch=m_i,
            )
            lambda_bad = (1.0 - psi_j) + 0.5 * m_i
            q_cuc = reduced_cuc_propensity(
                capacity_k=1.0,
                coherence_est=r_g,
                chi_m=self.cfg.constraint_fitness,
                psi_j=psi_j,
                darkness_d=d_dark,
                lambda_bad=lambda_bad,
            )

            i_s_series.append(i_surv)
            d_org_series.append(d_org)
            history.append(
                {
                    "step": float(step),
                    "t": step * self.cfg.dt,
                    "r_G": r_g,
                    "r_L": r_l,
                    "r_I": r_i,
                    "M_I": m_i,
                    "Delta_LG": delta_lg,
                    "phi_bar": phi_bar,
                    "d_O": d_org,
                    "D": d_dark,
                    "Q_CUC": q_cuc,
                    "I_S": float(i_surv),
                }
            )

            k_eff = self._effective_pair_weights(thetas, amplitudes)
            next_thetas = list(thetas)
            for i in range(self.n):
                interaction = 0.0
                for j in range(self.n):
                    if k_eff[i][j] != 0.0:
                        interaction += k_eff[i][j] * math.sin(thetas[j] - thetas[i])
                dw = self.rng.gauss(0.0, 1.0) * sqrt_dt
                next_thetas[i] = wrapped_phase_diff(
                    thetas[i] + (omegas[i] + interaction) * self.cfg.dt + effective_sigma * dw,
                    0.0,
                )
            thetas = next_thetas

        persistence = evaluate_trajectory_persistence(
            i_s_series=i_s_series,
            dt=self.cfg.dt,
            d_org_series=d_org_series,
            eps_return=self.cfg.eps_org,
            perturbation_end_step=perturbation_step,
        )
        return {
            "coupling_mode": self.cfg.coupling_mode,
            "final_r_G": history[-1]["r_G"],
            "final_r_L": history[-1]["r_L"],
            "final_r_I": history[-1]["r_I"],
            "final_D": history[-1]["D"],
            "final_Q_CUC": history[-1]["Q_CUC"],
            "persistence": persistence,
            "history": history,
        }


if __name__ == "__main__":
    print("=== CUC v0.2 Reference Benchmark Smoke Comparison ===")
    for mode in [
        "uncoupled",
        "kuramoto",
        "amplitude_only",
        "phase_error_only",
        "fource_augmented",
    ]:
        cfg = ModularNetworkConfig(coupling_mode=mode, seed=7)
        res = ModularOscillatorBenchmark(cfg).run()
        p = res["persistence"]
        print(
            f"{mode:18s} | r_G={res['final_r_G']:.3f} | r_I={res['final_r_I']:.3f} "
            f"| D={res['final_D']:.3f} | P_occ={p['occupancy_persistence']:.3f} "
            f"| tau_return={p['tau_return']}"
        )
