"""Unit tests for the scoring engine. No database needed: run with  pytest tests/test_scoring.py"""
import pytest

from app.services import scoring as sc

LV = {"beginner": 0.4, "intermediate": 0.7, "advanced": 1.0}
BASE = {"skill": 0.25, "gap": 0.25, "role": 0.15, "availability": 0.15, "interest": 0.10, "experience": 0.10}

# ids: skills 1 Python, 2 ML, 3 React, 4 JavaScript, 5 UI Design, 6 Public Speaking ; roles 1 ML/AI, 2 Frontend, 3 UI/UX, 4 Presenter
SKILL_NAMES = {1: "Python", 2: "Machine Learning", 3: "React", 4: "JavaScript", 5: "UI Design", 6: "Public Speaking"}
SKILL_ROLE = {1: 1, 2: 1, 3: 2, 4: 2, 5: 3, 6: 4}
ROLE_NAMES = {1: "ML/AI", 2: "Frontend", 3: "UI/UX", 4: "Presenter"}


def cand(cid, name, skills, roles=(), interests=(), weekdays=False, weekends=True, hours=8, projects=0, comps=0):
    return sc.Candidate(id=cid, name=name, college="Sample", skills=dict(skills),
                        proof={}, preferred_role_ids=set(roles), interests=set(interests),
                        weekdays=weekdays, weekends=weekends, hours_per_week=hours,
                        projects=projects, competitions=comps)


def ctx(needed, coverage=None, themes=(), weekends=True, weekdays=False, hours=10):
    required = {1: [1, 2], 2: [3, 4], 3: [5], 4: [6]}
    return sc.Context(needed_role_ids=needed,
                      required_by_role={r: required[r] for r in needed},
                      skill_names=SKILL_NAMES, skill_role=SKILL_ROLE, role_names=ROLE_NAMES,
                      event_themes=set(themes), team_coverage=coverage or {},
                      req_weekdays=weekdays, req_weekends=weekends, req_hours=hours)


def test_weights_add_up_to_one_for_every_priority():
    for priority in sc.PRIORITY_TARGETS:
        w = sc.weights_for(priority, BASE)
        sc.check_weights(w)
        assert sum(w.values()) == pytest.approx(1.0)
    assert sc.weights_for("skill_gaps_first", BASE)["gap"] == pytest.approx(0.35)
    assert sc.weights_for("weekend_availability", BASE)["availability"] == pytest.approx(0.30)


def test_bad_weights_rejected():
    with pytest.raises(ValueError):
        sc.check_weights({**BASE, "skill": 0.5})


def test_skill_percentage_hand_calculation():
    """Required: Python, React, UI Design, Public Speaking (4 skills)."""
    arjun = cand("a", "Arjun", {1: "advanced", 6: "beginner"})
    priya = cand("p", "Priya", {1: "beginner", 3: "advanced", 5: "intermediate"})
    report = sc.skill_match_report([arjun, priya], [1, 3, 5, 6], SKILL_NAMES, LV)
    by_name = {s["name"]: s["skill_percent"] for s in report["per_student"]}
    assert by_name["Arjun"] == 35.0          # (1.0 + 0 + 0 + 0.4) / 4
    assert by_name["Priya"] == 52.5          # (0.4 + 1.0 + 0.7 + 0) / 4
    g = report["group"]
    assert g["team_coverage_percent"] == 77.5   # (1.0 + 1.0 + 0.7 + 0.4) / 4
    assert g["overlap_percent"] == 25.0         # only Python is held by both
    assert g["complementarity_percent"] == 75.0
    assert g["weak_skills"] == ["Public Speaking"]   # intermediate counts as covered; beginner does not
    assert g["missing_skills"] == []


def test_missing_skill_shows_up():
    a = cand("a", "A", {1: "advanced"})
    report = sc.skill_match_report([a], [1, 3], SKILL_NAMES, LV)
    assert report["group"]["missing_skills"] == ["React"]
    assert report["per_student"][0]["skill_percent"] == 50.0


def test_second_ml_student_ranks_below_frontend_when_team_has_ml():
    """The key idea: skill gap fill rewards people who add what the team lacks."""
    coverage = {1: 1.0, 2: 1.0}                      # team already has strong ML
    context = ctx([1, 2], coverage)
    ml2 = cand("m", "Second ML", {1: "advanced", 2: "advanced"}, roles=[1])
    fe = cand("f", "Frontend", {3: "advanced", 4: "advanced"}, roles=[2])
    r_ml = sc.compute_match(ml2, context, BASE, LV, sc.assign_role(ml2, context, LV))
    r_fe = sc.compute_match(fe, context, BASE, LV, sc.assign_role(fe, context, LV))
    assert r_ml["breakdown"]["gap"]["score"] == 0.0
    assert r_fe["breakdown"]["gap"]["score"] == 1.0
    assert r_fe["match_score"] > r_ml["match_score"]
    assert any("already covers" in c for c in r_ml["cautions"])


def test_breakdown_adds_up_to_match_score():
    context = ctx([2], themes=["healthcare", "ai", "data"])
    fe = cand("f", "Frontend", {3: "advanced", 4: "beginner"}, roles=[2], interests=["ai"], projects=2, comps=1)
    r = sc.compute_match(fe, context, BASE, LV, 2)
    total = sum(c["contribution"] for c in r["breakdown"].values())
    assert r["match_score"] == pytest.approx(total * 100, abs=0.1)
    for c in r["breakdown"].values():
        assert 0.0 <= c["score"] <= 1.0


def test_hand_calculated_match_score():
    """Frontend candidate, nothing in team, weekends/10h requested.
    skill=(1.0+0.4)/2=0.7  gap=(1.0+0.4)/2=0.7  role=1.0  avail=0.6*1+0.4*(8/10)=0.92
    interest=1/3  experience=min(1,0.2*2+0.3*1)=0.7
    total = .25*.7 + .25*.7 + .15*1 + .15*.92 + .10*(1/3) + .10*.7 = 0.7... computed below
    """
    context = ctx([2], themes=["healthcare", "ai", "data"])
    fe = cand("f", "Frontend", {3: "advanced", 4: "beginner"}, roles=[2], interests=["ai"],
              weekends=True, hours=8, projects=2, comps=1)
    r = sc.compute_match(fe, context, BASE, LV, 2)
    expected = (0.25 * 0.7 + 0.25 * 0.7 + 0.15 * 1.0 + 0.15 * 0.92 + 0.10 * (1 / 3) + 0.10 * 0.7) * 100
    assert r["match_score"] == pytest.approx(expected, abs=0.1)


def test_availability_hard_filter():
    context = ctx([2], weekends=True, weekdays=False)
    weekday_only = cand("w", "Weekday", {3: "advanced"}, roles=[2], weekdays=True, weekends=False)
    weekend = cand("e", "Weekend", {3: "advanced"}, roles=[2], weekends=True)
    nobody = cand("n", "None", {3: "advanced"}, roles=[2], weekdays=False, weekends=False)
    assert not sc.has_availability_overlap(weekday_only, context)
    assert sc.has_availability_overlap(weekend, context)
    assert not sc.has_availability_overlap(nobody, ctx([2], weekends=False, weekdays=False))


def test_irrelevant_candidate_gets_no_role():
    context = ctx([4])                                # needs a presenter
    ml = cand("m", "ML only", {1: "advanced"}, roles=[1])
    assert sc.assign_role(ml, context, LV) is None


def test_reasons_only_use_real_data():
    context = ctx([2], themes=["ai"])
    fe = cand("f", "Priya", {3: "advanced", 4: "advanced"}, roles=[2], interests=["ai"], weekends=True, hours=8)
    r = sc.compute_match(fe, context, BASE, LV, 2)
    text = " ".join(r["reasons"])
    assert "React (Advanced)" in text and "weekends" in text and "ai" in text
    assert "Python" not in text                       # never mentions a skill she does not have


def test_cautions_flag_beginner_and_limited_time():
    context = ctx([3], hours=10)
    d = cand("d", "Anita", {5: "beginner"}, roles=[3], hours=4)
    r = sc.compute_match(d, context, BASE, LV, 3)
    assert any("Beginner level in: UI Design" in c for c in r["cautions"])
    assert any("Limited time" in c for c in r["cautions"])
