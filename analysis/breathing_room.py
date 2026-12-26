"""Breathing Room tab — can the household carry this car on one salary?

Maths lives in models/household.py; this file is inputs and rendering.
Prompted by @singaporeangoals_ (Instagram, 17 Dec 2026): a couple on $12,000
with $7,700 of commitments looks fine until one of them is retrenched.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import CAR_COSTS
from models.household import (
    HORIZON_MONTHS,
    OA_RATE_BY_AGE,
    REENTRY_12M,
    REENTRY_6M,
    REENTRY_PERIOD,
    RUNWAY_FRAGILE,
    RUNWAY_SOLID,
    Household,
    max_coe_for_runway,
    monthly_position,
    runway_label,
    runway_months,
    runway_status,
    savings_path,
    take_home,
)
from models.ratio_model import calculate_monthly_car_cost, latest_coe

DOWNPAYMENT_SHARE = 0.40  # matches the 60% loan in models/ratio_model.py

BUYING = "Buying the sidebar car"
OWN = "Already have a car"

# Salaries and the first four commitments are the post's own example. Living
# costs are DOS HES 2023 averages. Savings and OA balance are placeholders.
_DEFAULTS = {
    "hh_salary_1": 6_000,
    "hh_salary_2": 6_000,
    "hh_age_band": "Above 35 to 45",
    "hh_mortgage": 3_200,
    "hh_mortgage_from_cpf": True,
    "hh_parents": 1_000,
    "hh_childcare": 1_500,
    "hh_insurance": 800,
    "hh_living": 1_800,
    "hh_savings": 120_000,
    "hh_oa_balance": 20_000,
    "hh_lost": "Salary 2",
    "hh_car_mode": BUYING,
    "hh_own_car_cost": 1_200,
    "hh_in_verdict": False,
}
_STORE = "_hh_saved"

_BLUE, _ORANGE = "#257de0", "#f47230"


def seed_state() -> None:
    """Seed inputs. Streamlit drops widget state when you switch pages, so a
    plain copy is kept in the session and restored from there."""
    saved = st.session_state.setdefault(_STORE, {})
    for key, default in _DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = saved.get(key, default)
        saved[key] = st.session_state[key]


def _car(profile: dict, coe: float | None = None) -> dict:
    """Monthly cost and downpayment for the sidebar car under its stress scenario."""
    category = profile["vehicle_category"]
    if coe is None:
        coe = latest_coe(category) * profile["stress_coe_mult"]
    cost = calculate_monthly_car_cost(
        category,
        coe_override=coe,
        flat_rate_override=CAR_COSTS[category]["loan_flat_rate"] + profile["stress_rate_add"] / 100,
        vehicle_price=profile["vehicle_price"],
        tenure_years=profile["loan_tenure_years"],
    )
    return {
        "coe": coe,
        "monthly": cost["monthly_total"],
        "downpayment": cost["total_vehicle_cost"] * DOWNPAYMENT_SHARE,
    }


def _household(downpayment: float = 0.0) -> Household:
    s = st.session_state
    return Household(
        salary_1=s["hh_salary_1"],
        salary_2=s["hh_salary_2"],
        age_band=s["hh_age_band"],
        mortgage=s["hh_mortgage"],
        mortgage_from_cpf=s["hh_mortgage_from_cpf"],
        parents=s["hh_parents"],
        childcare=s["hh_childcare"],
        insurance=s["hh_insurance"],
        living=s["hh_living"],
        savings=s["hh_savings"] - downpayment,
        oa_balance=s["hh_oa_balance"],
    )


def _path_with_car(profile: dict, coe: float | None = None) -> tuple[list[float], dict]:
    if st.session_state["hh_car_mode"] == BUYING:
        car = _car(profile, coe)
    else:
        car = {"coe": None, "monthly": st.session_state["hh_own_car_cost"], "downpayment": 0.0}
    hh = _household(car["downpayment"])
    return savings_path(hh, car["monthly"], st.session_state["hh_lost"]), car


def verdict_inputs(profile: dict) -> dict:
    """Keyword args for compute_verdict: whether to use the runway, and its value."""
    if not st.session_state["hh_in_verdict"]:
        return {"use_runway": False, "runway": None}
    path, _ = _path_with_car(profile)
    return {"use_runway": True, "runway": runway_months(path)}


def _money(value: float) -> str:
    return f"-${abs(value):,.0f}" if round(value) < 0 else f"${value:,.0f}"


def _inputs() -> None:
    with st.expander("Household figures: tap to enter yours", expanded=False):
        st.caption(
            "These start as an example, not your numbers. Anything you type stays in this "
            "browser session and is not saved or sent to the repo."
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("**Income**")
            st.number_input("Salary 1 (gross, \\$/mo)", 0, 100_000, step=500, key="hh_salary_1",
                            help="Before your CPF is deducted. Leave out employer CPF.")
            st.number_input("Salary 2 (gross, \\$/mo)", 0, 100_000, step=500, key="hh_salary_2",
                            help="Set to 0 for a single-income household.")
            st.selectbox("Age band (for CPF)", list(OA_RATE_BY_AGE), key="hh_age_band")
        with c2:
            st.markdown("**Commitments**")
            st.number_input("Mortgage (\\$/mo)", 0, 50_000, step=100, key="hh_mortgage")
            st.toggle("Pay mortgage from CPF OA first", key="hh_mortgage_from_cpf")
            st.number_input("Parents' allowance (\\$/mo)", 0, 20_000, step=100, key="hh_parents")
            st.number_input("Childcare (\\$/mo)", 0, 20_000, step=100, key="hh_childcare")
            st.number_input("Insurance (\\$/mo)", 0, 20_000, step=50, key="hh_insurance")
            st.number_input("Food and everyday spending (\\$/mo)", 0, 50_000, step=100,
                            key="hh_living",
                            help="Default: DOS 2023 household averages for food, telecoms and "
                                 "clothing. Add utilities and anything else you spend on.")
        with c3:
            st.markdown("**Buffer and car**")
            st.number_input("Cash savings today (\\$)", 0, 10_000_000, step=5_000, key="hh_savings")
            st.number_input("CPF OA balance (\\$)", 0, 2_000_000, step=5_000, key="hh_oa_balance",
                            help="Used only for the mortgage once monthly OA contributions fall short.")
            st.radio("Car", [BUYING, OWN], key="hh_car_mode",
                     help="Buying takes the 40% downpayment out of savings on day one.")
            if st.session_state["hh_car_mode"] == OWN:
                st.number_input("Current car, all-in (\\$/mo)", 0, 20_000, step=50,
                                key="hh_own_car_cost")

    st.radio("Which salary stops?", ["Salary 1", "Salary 2", "Both"], key="hh_lost", horizontal=True)


def _runway_chart(with_car: list[float], without_car: list[float]) -> None:
    negative_from = [next((i for i, v in enumerate(p) if v < 0), None) for p in (with_car, without_car)]
    last = max((n for n in negative_from if n is not None), default=24)
    end = min(max(last + 3, 18), HORIZON_MONTHS)
    months = list(range(end + 1))

    fig = go.Figure()
    for name, path, color in (
        ("Without the car", without_car, _ORANGE),
        ("With the car", with_car, _BLUE),
    ):
        fig.add_trace(go.Scatter(
            x=months, y=[max(v, 0) for v in path[: end + 1]], name=name, mode="lines",
            line=dict(color=color, width=2),
            hovertemplate="$%{y:,.0f}",
        ))
    for month, share in ((6, REENTRY_6M), (12, REENTRY_12M)):
        fig.add_vline(x=month, line_width=1, line_dash="dot", line_color="rgba(127,127,127,0.8)",
                      annotation_text=f"{share:.0%}", annotation_position="top",
                      annotation_font_size=11)
    fig.update_layout(
        template="streamlit", height=360, hovermode="x unified",
        margin=dict(t=30, b=80, l=10, r=10),
        xaxis=dict(title="Months after the salary stops", dtick=6 if end > 12 else 3),
        yaxis=dict(title="Cash savings left", tickprefix="$", tickformat="~s", rangemode="tozero"),
        legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="left", x=0),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_breathing_room(profile: dict) -> None:
    st.markdown('<div class="section-header">Breathing Room: could you carry this car on one salary?</div>',
                unsafe_allow_html=True)
    st.caption(
        "A cost-to-income ratio can pass while a household is one retrenchment from trouble. "
        "This stops one salary, keeps every commitment, and counts how long savings last."
    )

    _inputs()

    s = st.session_state
    lost = s["hh_lost"]
    if all(s[key] == value for key, value in _DEFAULTS.items() if key not in ("hh_lost", "hh_in_verdict")):
        st.caption("⚠️ Showing example figures, not yours.")
    with_car, car = _path_with_car(profile)
    hh_now = _household()
    without_car = savings_path(hh_now, 0.0, lost)
    runway, runway_no_car = runway_months(with_car), runway_months(without_car)
    status = runway_status(runway)

    normal = monthly_position(hh_now, car["monthly"])
    after = monthly_position(hh_now, car["monthly"], lost)
    shortfall_at_purchase = with_car[0] < 0

    # ── Result ───────────────────────────────────────────────────────────────
    if shortfall_at_purchase:
        st.error(f"**Savings don't cover the downpayment.** It needs about "
                 f"\\${car['downpayment']:,.0f}; you are \\${abs(with_car[0]):,.0f} short.")
    else:
        stopped = "both salaries stop" if lost == "Both" else f"{lost.lower()} stops"
        box = {"Fragile": st.error, "Thin": st.warning, "Solid": st.success}[status]
        box(f"**{status}.** If {stopped}, savings last **{runway_label(runway)}** with the car "
            f"and **{runway_label(runway_no_car)}** without it.")

    m1, m2, m3 = st.columns(3)
    m1.metric("Left each month, normally", _money(normal["left"]))
    m1.caption(f"After \\${car['monthly']:,.0f} for the car")
    m2.metric("Left each month, after the loss", _money(after["left"]))
    m2.caption("Once the CPF OA balance is used up" if s["hh_mortgage_from_cpf"]
               else "Mortgage paid in cash")
    pay = normal["cash_in"]
    m3.metric("Car share of take-home pay", f"{car['monthly'] / pay:.0%}" if pay else "n/a")
    m3.caption("After CPF, before income tax")

    _runway_chart(with_car, without_car)
    st.caption(
        f"Dotted lines: share of retrenched residents back in work by 6 and 12 months "
        f"({REENTRY_6M:.1%} and {REENTRY_12M:.1%}, MOM, {REENTRY_PERIOD}). "
        + (f"The blue line starts lower because the \\${car['downpayment']:,.0f} downpayment "
           f"comes out of savings." if s["hh_car_mode"] == BUYING else "")
    )

    # ── COE ceiling ──────────────────────────────────────────────────────────
    if s["hh_car_mode"] == BUYING:
        label = "Cat A" if profile["vehicle_category"] == "cat_a" else "Cat B"
        st.markdown(f'<div class="section-header">The {label} COE your household can absorb</div>',
                    unsafe_allow_html=True)

        def _evaluate(coe: float) -> int | None:
            path, _ = _path_with_car(profile, coe)
            return -1 if path[0] < 0 else runway_months(path)

        def _ceiling(value: int | None) -> str:
            if value is None:
                return "None"
            return "$250,000+" if value >= 250_000 else f"${value:,.0f}"

        six = max_coe_for_runway(_evaluate, RUNWAY_FRAGILE)
        twelve = max_coe_for_runway(_evaluate, RUNWAY_SOLID)
        k1, k2, k3 = st.columns(3)
        k1.metric(f"Highest COE for {RUNWAY_FRAGILE} months' runway", _ceiling(six))
        k2.metric(f"Highest COE for {RUNWAY_SOLID} months' runway", _ceiling(twelve))
        k3.metric(f"Latest {label} COE", f"${latest_coe(profile['vehicle_category']):,.0f}")
        st.caption(
            "\"None\" means the target is missed even with a free COE, so the car's price or the "
            "household's buffer is the constraint, not the COE."
        )

    # ── Monthly budget ───────────────────────────────────────────────────────
    st.markdown('<div class="section-header">Monthly budget, before and after</div>',
                unsafe_allow_html=True)

    def _row(name: str, key: str, sign: int = 1) -> dict:
        return {"": name, "Normal month": _money(sign * normal[key]),
                "After the loss": _money(sign * after[key])}

    rows = [
        _row("Take-home pay", "cash_in"),
        _row("Mortgage, cash part", "mortgage_cash", -1),
        _row("Parents, childcare, insurance, everyday", "other", -1),
        _row("Car, all-in", "car", -1),
        _row("Left over", "left"),
        _row("Memo: mortgage paid by that month's CPF OA", "mortgage_cpf"),
    ]
    st.table(pd.DataFrame(rows).set_index("").replace(r"\$", r"\\$", regex=True))

    st.toggle("Count this in the Verdict at the top", key="hh_in_verdict",
              help=f"Under {RUNWAY_FRAGILE} months turns the Verdict to Wait. Under "
                   f"{RUNWAY_SOLID} months rules out Proceed. Turn on once the figures are yours.")

    with st.expander("How this works, and what is assumption"):
        gross = s["hh_salary_1"] + s["hh_salary_2"]
        st.markdown(
            f"""
**From official sources**
- Employee CPF of 20% on wages up to \\$8,000 a month, and OA shares by age (CPF Board, 2026–27, aged 55 and below). Here, \\${gross:,.0f} gross is \\${take_home(s['hh_salary_1']) + take_home(s['hh_salary_2']):,.0f} take-home.
- Re-entry rates after retrenchment (MOM, {REENTRY_PERIOD}). They are averages across all retrenched residents, not odds for any one job.
- The everyday-spending default (DOS Household Expenditure Survey 2023).

**Judgement calls**
- Under {RUNWAY_FRAGILE} months is Fragile, {RUNWAY_FRAGILE}–{RUNWAY_SOLID - 1} is Thin, {RUNWAY_SOLID} or more is Solid.
- Nobody cuts spending or sells the car. Most households would do both, so this is a harsh case.

**From the Instagram post, unsourced**
- The \\$6,000 salaries, mortgage, parents' allowance, childcare and insurance. The post counts the mortgage against salary without mentioning CPF OA, which overstates the squeeze for anyone paying their home loan that way. It also leaves out food and employee CPF, which understates it.

**Left out:** income tax, bonuses, retrenchment benefits, government support and investment returns.
"""
        )
        st.caption("Heuristic only — not financial advice. Post: @singaporeangoals_, Instagram, 17 Dec 2026.")
