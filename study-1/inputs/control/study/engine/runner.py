"""Run orchestration: base runs, stress clones, sensitivities.

The engine core is the single code path; runs differ only in params, overlay,
initial state, and time range (DESIGN §12).
"""
import json
import os

import numpy as np

from . import constants as C
from . import core
from . import rules as R

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PROC = os.path.join(ROOT, "data", "processed")


class RunResult:
    __slots__ = ["status", "state_f", "state_i", "streams", "params", "t_start",
                 "t_end", "nav0", "ovl", "final_f", "final_i"]

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)

    def final_nav(self):
        return self.final_f[C.S_NAV] + self.final_f[C.S_NAVC]


def load_processed():
    panel = np.load(os.path.join(PROC, "panel.npy"))
    slip_e = np.load(os.path.join(PROC, "slip_e.npy"))
    slip_b = np.load(os.path.join(PROC, "slip_b.npy"))
    with open(os.path.join(PROC, "index.json")) as f:
        index = json.load(f)
    return panel, slip_e, slip_b, index


def identity_overlay(T):
    ovl = np.zeros((T, C.NOVERLAY), dtype=np.float64)
    ovl[:, C.O_PXMULT_E] = 1.0
    ovl[:, C.O_PXMULT_B] = 1.0
    ovl[:, C.O_LATENCY] = -1.0
    ovl[:, C.O_USDC_PX] = 1.0
    ovl[:, C.O_FLOOR_MULT] = 1.0
    ovl[:, C.O_COST_MULT] = 1.0
    return ovl


def fresh_state(nav0):
    sf = np.zeros(C.NSF, dtype=np.float64)
    si = np.zeros(C.NSI, dtype=np.int64)
    sf[C.S_NAV] = nav0
    sf[C.S_RESERVE] = nav0
    sf[C.S_HWM] = nav0
    for j in range(4):
        si[C.SI_PENDH0 + j] = -1
    return sf, si


def run(panel, slip_e, slip_b, params, ovl=None, state_f=None, state_i=None,
        t_start=0, t_end=None, fresh_init=1, record=1):
    T = panel.shape[0]
    if t_end is None:
        t_end = T
    if ovl is None:
        ovl = identity_overlay(T)
    if state_f is None:
        state_f, state_i = fresh_state(params[C.PR_NAV0])
    out_streams = np.zeros((T, C.NSTREAM), dtype=np.float64)
    out_sf = np.zeros((T, C.NSF), dtype=np.float64)
    out_si = np.zeros((T, C.NSI), dtype=np.int64)
    status = core.run_engine(panel, ovl, slip_e, slip_b, params,
                             state_f, state_i, t_start, t_end, fresh_init,
                             out_streams, out_sf, out_si, record)
    return RunResult(status=int(status), state_f=out_sf, state_i=out_si,
                     streams=out_streams, params=params, t_start=t_start,
                     t_end=t_end, nav0=params[C.PR_NAV0], ovl=ovl,
                     final_f=state_f, final_i=state_i)


def run_base(nav0, latency_hours=None, panel=None, slip_e=None, slip_b=None,
             rules=None, overrides=None):
    if panel is None:
        panel, slip_e, slip_b, _ = load_processed()
    if rules is None:
        rules = R.load_rules()
    params = R.params_vector(rules, nav0, latency_hours)
    if overrides:
        for idx, val in overrides.items():
            params[idx] = val
    return run(panel, slip_e, slip_b, params)


def clone_state(base: RunResult, h):
    """Snapshot end-of-hour-h state for a stress run starting at h+1."""
    return base.state_f[h].copy(), base.state_i[h].copy()


def run_stress(base: RunResult, panel, slip_e, slip_b, h0, ovl, t_end=None,
               latency_hours=None, rules=None, overrides=None):
    """Re-run from cloned state at h0 with a scenario overlay."""
    if rules is None:
        rules = R.load_rules()
    params = R.params_vector(rules, base.nav0, latency_hours)
    if overrides:
        for idx, val in overrides.items():
            params[idx] = val
    sf, si = clone_state(base, h0)
    return run(panel, slip_e, slip_b, params, ovl=ovl, state_f=sf, state_i=si,
               t_start=h0 + 1, t_end=t_end, fresh_init=0, record=1)
