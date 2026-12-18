"""S2 core guarantees: 1e-8 reconciliation, bit determinism, state cloning,
Neumaier guard, module independence, no legacy RNG.
"""
import hashlib
import os
import re
import subprocess
import sys

import numpy as np

from util import synth_panel, params
from engine import constants as C
from engine import runner as RUN
from engine import accounting as ACC

ENGINE_DIR = os.path.join(os.path.dirname(__file__), "..", "engine")


def _volatile_run(T=3000, seed=7, latency=None, nav0=2e6):
    panel, se, sb = synth_panel(T, seed=seed, vol=0.01, fund=2e-5)
    p = params(nav0=nav0, latency=latency)
    res = RUN.run(panel, se, sb, p)
    return res, panel


def test_reconciliation_below_1e8_synthetic():
    res, panel = _volatile_run()
    resid, rv, lg = ACC.reconcile(panel, res.ovl, res.state_f, res.streams,
                                  res.nav0, res.t_start, res.t_end)
    assert res.status == 0
    assert resid <= 1e-8, f"reconciliation residual {resid:.3e} exceeds 1e-8"
    # engine's internal Neumaier ledger agrees with the offline ledger
    eng_nav = res.state_f[-1, C.S_NAV] + res.state_f[-1, C.S_NAVC]
    assert abs(eng_nav - lg[-1]) <= 1e-8


def test_determinism_bitwise_rerun():
    r1, _ = _volatile_run()
    r2, _ = _volatile_run()
    for a, b in ((r1.streams, r2.streams), (r1.state_f, r2.state_f)):
        assert hashlib.sha256(a.tobytes()).hexdigest() == hashlib.sha256(b.tobytes()).hexdigest()


def test_numba_on_off_bit_identical():
    """The core has no transcendentals, so pure-python == numba bit-for-bit."""
    code = (
        "import sys, hashlib; sys.path.insert(0, r'%s');\n"
        "from util import synth_panel, params\n"
        "from engine import runner as RUN\n"
        "panel, se, sb = synth_panel(500, seed=3, vol=0.012, fund=2e-5)\n"
        "res = RUN.run(panel, se, sb, params())\n"
        "print(hashlib.sha256(res.streams.tobytes()).hexdigest(),\n"
        "      hashlib.sha256(res.state_f.tobytes()).hexdigest())\n"
    ) % os.path.dirname(__file__)
    out = {}
    for flag in ("0", "1"):
        env = dict(os.environ, STUDY_NO_NUMBA=flag, PYTHONHASHSEED="0")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                           text=True, env=env,
                           cwd=os.path.join(os.path.dirname(__file__), ".."))
        assert r.returncode == 0, r.stderr[-2000:]
        out[flag] = r.stdout.strip()
    assert out["0"] == out["1"], f"numba-on {out['0']} != numba-off {out['1']}"


def test_state_clone_tail_identical():
    """Clone at h with zero overlay must reproduce the base tail bit-for-bit
    (proves state arrays capture ALL state, incl. in-flight top-ups)."""
    res, panel = _volatile_run(T=2000, latency=2)
    _, se, sb = synth_panel(10)
    h = 1000
    sf, si = RUN.clone_state(res, h)
    out_streams = np.zeros_like(res.streams)
    out_sf = np.zeros_like(res.state_f)
    out_si = np.zeros_like(res.state_i)
    from engine import core
    st = core.run_engine(panel, res.ovl, se, sb, res.params, sf, si,
                         h + 1, res.t_end, 0, out_streams, out_sf, out_si, 1)
    assert st == 0
    assert np.array_equal(out_streams[h + 1:], res.streams[h + 1:])
    assert np.array_equal(out_sf[h + 1:], res.state_f[h + 1:])
    assert np.array_equal(out_si[h + 1:], res.state_i[h + 1:])


def test_neumaier_guard_cancellation():
    """The offline ledger must survive catastrophic cancellation (fails under
    any fastmath-style reassociation)."""
    streams = np.zeros((3, C.NSTREAM))
    streams[0, 0] = 1e16
    streams[1, 0] = 1.0
    streams[2, 0] = -1e16
    nav = ACC.ledger_nav(streams, 0.0, 0, 3)
    assert nav[-1] == 1.0


def test_accounting_independent_of_core():
    """accounting.py must not IMPORT core (docstrings may mention it)."""
    import_pat = re.compile(r"^\s*(from\s+\.?\S*\s+import\s+.*\bcore\b|import\s+.*\bcore\b)",
                            re.MULTILINE)
    src = open(os.path.join(ENGINE_DIR, "accounting.py")).read()
    assert not import_pat.search(src), "accounting.py imports core.py"


def test_no_legacy_global_rng():
    pat = re.compile(r"np\.random\.(seed|rand|randn|randint|choice|shuffle|normal|uniform)\b")
    for fn in os.listdir(ENGINE_DIR):
        if fn.endswith(".py"):
            src = open(os.path.join(ENGINE_DIR, fn)).read()
            assert not pat.search(src), f"legacy global RNG use in {fn}"
