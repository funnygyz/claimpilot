"""三档分流的单测（纯函数）。"""
import pytest

from app.config import Settings
from app.graph.build import route_by_risk

S = Settings(auto_refund_limit=50, manual_refund_limit=500)


@pytest.mark.parametrize(
    ("amount", "route", "risk"),
    [
        (0.0, "auto", "low"),
        (49.99, "auto", "low"),
        (50.0, "suggest", "medium"),
        (499.99, "suggest", "medium"),
        (500.0, "manual", "high"),
        (9999.0, "manual", "high"),
    ],
)
def test_route_by_amount(amount, route, risk):
    out = route_by_risk(amount, settings=S)
    assert (out["route"], out["risk"]) == (route, risk)


def test_unknown_status_forces_manual():
    out = route_by_risk(1.0, status="unknown", settings=S)
    assert (out["route"], out["risk"]) == ("manual", "high")


def test_low_confidence_forces_manual():
    out = route_by_risk(1.0, status="eligible", confidence=0.3, settings=S)
    assert (out["route"], out["risk"]) == ("manual", "high")


def test_high_confidence_keeps_auto():
    out = route_by_risk(1.0, status="eligible", confidence=0.9, settings=S)
    assert (out["route"], out["risk"]) == ("auto", "low")
