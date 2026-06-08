"""Sanity tests for projection math + clock parsing."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("proj_total", Path(__file__).parent / "proj-total.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_okc_example():
    # x=151, t=39.75, r=8.25 -> T≈183.6, band≈±8.76
    T, lo, hi = mod.project(151, 39.75, 8.25)
    assert abs(T - 183.6) < 0.1, T
    band = (hi - lo) / 2
    assert abs(band - 8.76) < 0.05, band


def test_parse_clock():
    assert abs(mod.parse_clock("PT08M15.00S") - 8.25) < 1e-9
    assert mod.parse_clock("PT00M00.00S") == 0.0
    assert abs(mod.parse_clock("PT11M59.50S") - (11 + 59.5 / 60)) < 1e-9


def test_compute_t_r_regulation():
    # Q4, 8:15 left -> t=39.75, r=8.25
    t, r = mod.compute_t_r(4, 8.25)
    assert abs(t - 39.75) < 1e-9 and abs(r - 8.25) < 1e-9
    # Q1, 12:00 -> t=0, r=48
    t, r = mod.compute_t_r(1, 12.0)
    assert t == 0 and r == 48


def test_compute_t_r_ot():
    # OT1 with 3:00 left -> 2:00 of OT elapsed past regulation
    t, r = mod.compute_t_r(5, 3.0)
    assert abs(t - (48 + 2)) < 1e-9 and r == 3.0


if __name__ == "__main__":
    test_okc_example()
    test_parse_clock()
    test_compute_t_r_regulation()
    test_compute_t_r_ot()
    print("all tests passed")
