"""Truncation invariance: building the panel from raw data truncated at T'
and running the engine must reproduce the full run's first T' hours
bit-for-bit. Catches any as-of join that peeks forward (DESIGN §12).

Requires the real raw data (present in the committed repo) and a built panel.
"""
import os

import numpy as np
import pytest

from util import params
from engine import constants as C
from engine import panel as PB
from engine import data_io as D
from engine import runner as RUN

PROC = os.path.join(os.path.dirname(__file__), "..", "..", "data", "processed")

pytestmark = pytest.mark.skipif(
    not os.path.exists(os.path.join(PROC, "panel.npy")),
    reason="processed panel not built yet",
)


def _truncate_loaders(monkeypatch, cut_s):
    """Monkeypatch data_io so every loader only sees evidence dated < cut_s."""
    orig = {
        "load_funding": D.load_funding,
        "load_coinbase": D.load_coinbase,
        "load_hl_candles": D.load_hl_candles,
        "load_liquidity": D.load_liquidity,
        "load_oi": D.load_oi,
        "load_defillama": D.load_defillama,
        "load_fred_dtb3": D.load_fred_dtb3,
    }
    monkeypatch.setattr(PB.D, "load_funding",
                        lambda c: orig["load_funding"](c).query(f"hour_s < {cut_s}").reset_index(drop=True))
    monkeypatch.setattr(PB.D, "load_coinbase",
                        lambda c: orig["load_coinbase"](c).query(f"start_s < {cut_s}").reset_index(drop=True))
    monkeypatch.setattr(PB.D, "load_hl_candles",
                        lambda c: orig["load_hl_candles"](c).query(f"start_s < {cut_s}").reset_index(drop=True))
    monkeypatch.setattr(PB.D, "load_liquidity",
                        lambda c: orig["load_liquidity"](c).query(f"day_s < {cut_s}").reset_index(drop=True))

    def _oi():
        out = {}
        for k, v in orig["load_oi"]().items():
            out[k] = v.query(f"day_s < {cut_s}").reset_index(drop=True)
        return out

    monkeypatch.setattr(PB.D, "load_oi", _oi)
    monkeypatch.setattr(PB.D, "load_defillama",
                        lambda n: orig["load_defillama"](n).query(f"ts_s < {cut_s}").reset_index(drop=True))
    monkeypatch.setattr(PB.D, "load_fred_dtb3",
                        lambda: orig["load_fred_dtb3"]().query(f"day_s < {cut_s}").reset_index(drop=True))


@pytest.mark.parametrize("cut_hours", [4000, 12000, 20000])
def test_truncation_invariance(monkeypatch, tmp_path, cut_hours):
    full_panel = np.load(os.path.join(PROC, "panel.npy"))
    if cut_hours + 48 >= full_panel.shape[0]:
        pytest.skip("window shorter than cut")
    cut_s = PB.WINDOW_START_S + cut_hours * 3600
    _truncate_loaders(monkeypatch, cut_s)
    monkeypatch.setattr(PB, "PROC", str(tmp_path))
    trunc_panel, idx = PB.build_panel(verbose=False)
    Tt = trunc_panel.shape[0]
    assert Tt <= cut_hours
    # panel prefix bit-identical
    assert np.array_equal(trunc_panel, full_panel[:Tt]), \
        "panel build used information beyond the truncation point"
    # engine prefix bit-identical
    se_f = np.load(os.path.join(PROC, "slip_e.npy"))
    sb_f = np.load(os.path.join(PROC, "slip_b.npy"))
    se_t = np.load(os.path.join(str(tmp_path), "slip_e.npy"))
    sb_t = np.load(os.path.join(str(tmp_path), "slip_b.npy"))
    p = params()
    r_full = RUN.run(full_panel, se_f, sb_f, p, t_end=Tt)
    r_trunc = RUN.run(trunc_panel, se_t, sb_t, p)
    assert np.array_equal(r_full.streams[:Tt], r_trunc.streams[:Tt])
    assert np.array_equal(r_full.state_f[:Tt], r_trunc.state_f[:Tt])
