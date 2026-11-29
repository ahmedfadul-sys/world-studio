import pytest
from pydantic import ValidationError

from bimgame.schema import CityPlan, PlotLine, PlotSpec, Project


def test_city_plan_roundtrip():
    plan = CityPlan(lines=[PlotLine(id="gx0", axis="x", pos=25, kind="street", width_m=8)], plots={"0_0_25_20": PlotSpec(mode="auto", floors=3, columns=True, roof="gable")})
    p = Project(id="prj_t", name="t", city_plan=plan)
    again = Project.model_validate(p.model_dump())
    assert again.city_plan.plots["0_0_25_20"].floors == 3
    assert again.city_plan.lines[0].kind == "street"


def test_city_plan_default_none():
    assert Project(id="prj_t", name="t").city_plan is None


def test_city_plan_rejects_bad_axis():
    with pytest.raises(ValidationError):
        PlotLine(id="a", axis="z", pos=1)
