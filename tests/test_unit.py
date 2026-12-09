"""Unit тесттер: сервер де, дерекқор да керек емес."""
from types import SimpleNamespace
import pytest
from app.schemas import strong
from app.services import decision, field_tools

ROWS = [dict(crop_id=1, name="A", raw=dict(soil=1, water=1, window=1, econ=100, res=10)),
        dict(crop_id=2, name="B", raw=dict(soil=0, water=0, window=0, econ=0, res=20))]
EQUAL = dict(soil=1, water=1, window=1, econ=1, res=1)


@pytest.mark.parametrize("method", [decision.wsm, decision.topsis])
def test_best_alternative_is_first(method):
    out = method([dict(r) for r in ROWS], EQUAL)
    assert [r["name"] for r in out] == ["A", "B"]
    assert (out[0]["score"], out[1]["score"]) == (100, 0)


def test_ahp_consistent_matrix():
    v = [5, 4, 3, 2, 1]
    r = decision.ahp([[a / b for b in v] for a in v])
    assert r["cr"] == pytest.approx(0, abs=1e-4)
    assert r["weights"][0] == pytest.approx(5 / 15, abs=1e-3)


def test_ahp_rejects_non_reciprocal():
    with pytest.raises(ValueError):
        decision.ahp([[2] * 5 for _ in range(5)])


@pytest.mark.parametrize("value", ["", "1234567", "abcdefgh", "12345678", "qwerty123"])
def test_weak_passwords(value):
    with pytest.raises(ValueError):
        strong(value)


def test_boundary_password_is_accepted():
    assert strong("abcd1234") == "abcd1234"


def test_soil_moisture_from_scales():
    assert field_tools.soil_assess({"scales_wet": 120, "scales_dry": 100})["moisture"]["est"] == 20.0


def test_soil_requires_a_test():
    with pytest.raises(ValueError):
        field_tools.soil_assess({})


def test_irrigation_not_needed_after_heavy_rain():
    p = SimpleNamespace(moisture=24, texture="loam", phase=.4, tavg=20, rain=[30] * 14)
    assert field_tools.irrigation(p)["events"] == []
