"""
Toxicology calculation service.

Implements:
  - Blood Alcohol Concentration (Widmark 1932)
  - Drug half-life and concentration decay
  - Unit conversion (clinical toxicology units)
  - Toxicity interpretation / risk classification
"""

from __future__ import annotations
import math
from typing import Optional, List
import numpy as np

from app.schemas.schemas import (
    BACRequest, BACResult,
    HalfLifeRequest, HalfLifeResult,
    UnitConvertRequest, UnitConvertResult,
    ToxicityRequest, ToxicityResult,
)


# ─────────────────────────────────────────────
# BLOOD ALCOHOL CONCENTRATION
# Widmark EMP (1932) Die theoretischen Grundlagen
# BAC = A / (r × W) - β × t
# ─────────────────────────────────────────────

def calculate_bac(req: BACRequest) -> BACResult:
    """
    Widmark formula for Blood Alcohol Concentration.

    BAC(t) = [A / (r × W)] - (β × t)

    Where:
      A = alcohol in grams
      r = Widmark factor (male=0.68, female=0.55)
      W = body weight in grams
      β = elimination rate (g/100mL/h, default 0.015)
      t = time elapsed in hours
    """
    r_factor = 0.68 if req.gender == "male" else 0.55
    weight_grams = req.weight_kg * 1000

    # Peak BAC (at t=0)
    peak_bac = (req.alcohol_grams / (r_factor * weight_grams)) * 100  # g/100mL %

    # BAC at elapsed time (cannot go below 0)
    bac_percent = max(0.0, peak_bac - (req.elimination_rate * req.hours_elapsed))

    bac_mg_dl = bac_percent * 1000  # g/100mL → mg/dL (× 10 is wrong; × 1000 converts g/100mL to mg/100mL ≡ mg/dL)
    # Actually: 1 g/100mL = 1000 mg/100mL = 1000 mg/dL
    # Standard: 0.08 g/100mL = 80 mg/dL
    bac_mg_dl = bac_percent * 1000
    bac_mg_l = bac_mg_dl * 10  # mg/dL → mg/L

    # Time until sober
    if bac_percent > 0 and req.elimination_rate > 0:
        time_to_sober = (peak_bac / req.elimination_rate) - req.hours_elapsed
        time_to_sober = max(0.0, time_to_sober)
    else:
        time_to_sober = 0.0

    # Legal / risk interpretation
    legal_status, risk_level, interpretation = _interpret_bac(bac_percent)

    # Generate concentration curve (0 to peak + 6h extra, hourly)
    max_t = (peak_bac / req.elimination_rate) + 2 if req.elimination_rate > 0 else 10
    curve_times = np.linspace(0, min(max_t, 24), 200)
    concentration_curve = []
    for t in curve_times:
        bac_t = max(0.0, peak_bac - req.elimination_rate * t)
        concentration_curve.append({
            "time_hours": round(float(t), 3),
            "bac_percent": round(bac_t, 4),
            "bac_mg_dl": round(bac_t * 1000, 2),
        })

    return BACResult(
        bac_percent=round(bac_percent, 4),
        bac_mg_dl=round(bac_mg_dl, 2),
        bac_mg_l=round(bac_mg_l, 2),
        r_factor=r_factor,
        interpretation=interpretation,
        legal_status=legal_status,
        risk_level=risk_level,
        time_to_sober_hours=round(time_to_sober, 2),
        concentration_curve=concentration_curve,
    )


def _interpret_bac(bac_percent: float) -> tuple[str, str, str]:
    """Return (legal_status, risk_level, interpretation) for a BAC %."""
    if bac_percent == 0:
        return "Sober", "safe", "No measurable blood alcohol. Individual is sober."
    elif bac_percent < 0.02:
        return "Legal (trace)", "safe", (
            f"BAC {bac_percent:.3f}% – Trace amount. Minor impairment possible in some individuals."
        )
    elif bac_percent < 0.05:
        return "Legal", "low",  (
            f"BAC {bac_percent:.3f}% – Mild euphoria, relaxation. Reaction time slightly impaired."
        )
    elif bac_percent < 0.08:
        return "Legal (caution)", "moderate", (
            f"BAC {bac_percent:.3f}% – Reduced coordination and judgment. Legal in most jurisdictions "
            f"but driving is inadvisable."
        )
    elif bac_percent < 0.15:
        return "Over Legal Limit (0.08%)", "high", (
            f"BAC {bac_percent:.3f}% – Significantly impaired. Above legal driving limit in most countries. "
            f"Slurred speech, unsteady gait."
        )
    elif bac_percent < 0.25:
        return "Illegal / Severely Impaired", "toxic", (
            f"BAC {bac_percent:.3f}% – Severely impaired. Vomiting risk, confusion, stupor. "
            f"Medical attention may be required."
        )
    elif bac_percent < 0.40:
        return "Illegal / Medical Emergency", "critical", (
            f"BAC {bac_percent:.3f}% – Life-threatening. Loss of consciousness, respiratory depression. "
            f"MEDICAL EMERGENCY."
        )
    else:
        return "Potentially Lethal", "lethal", (
            f"BAC {bac_percent:.3f}% – Potentially lethal range. Respiratory arrest risk. "
            f"CALL EMERGENCY SERVICES IMMEDIATELY."
        )


# ─────────────────────────────────────────────
# DRUG HALF-LIFE & CONCENTRATION
# Single dose: C(t) = C₀ × 0.5^(t/t½)
# Multiple dose: accumulation to steady state
# ─────────────────────────────────────────────

def calculate_half_life(req: HalfLifeRequest) -> HalfLifeResult:
    """
    Pharmacokinetic half-life concentration modeling.

    Single dose:
      C(t) = C₀ × 0.5^(t / t½)  [exponential decay]

    Multiple dose (at steady state after many doses):
      C_ss_max = C₀ / (1 - 0.5^(τ/t½))
    where τ is the dosing interval.

    Doses to reach 95% steady state ≈ 4.32 half-lives / τ
    """
    ke = math.log(2) / req.half_life_hours  # elimination rate constant (1/h)

    # Single-dose concentration at elapsed time
    current_concentration = req.initial_concentration * math.exp(-ke * req.elapsed_time_hours)
    percent_remaining = (current_concentration / req.initial_concentration) * 100

    # Multiple dose steady state
    steady_state_concentration = None
    doses_to_steady_state = None

    if req.dose_interval_hours and req.dose_interval_hours > 0:
        accumulation_factor = 1 / (1 - math.exp(-ke * req.dose_interval_hours))
        steady_state_concentration = req.initial_concentration * accumulation_factor

        # Number of doses to reach >95% steady state: ln(0.05) / ln(e^(-ke*τ))
        # ≈ 4.32 half-lives worth of dose intervals
        halflives_to_ss = 4.32
        doses_to_steady_state = math.ceil(
            (halflives_to_ss * req.half_life_hours) / req.dose_interval_hours
        )

    # Time calculations
    time_to_therapeutic_min = None
    if req.therapeutic_min and req.initial_concentration > req.therapeutic_min:
        # t = -t½/ln(2) × ln(C_target/C₀)
        time_to_therapeutic_min = (-req.half_life_hours / math.log(2)) * math.log(
            req.therapeutic_min / req.initial_concentration
        )
        time_to_therapeutic_min = max(0.0, time_to_therapeutic_min)

    time_to_below_toxic = None
    if req.toxic_threshold and req.initial_concentration > req.toxic_threshold:
        time_to_below_toxic = (-req.half_life_hours / math.log(2)) * math.log(
            req.toxic_threshold / req.initial_concentration
        )
        time_to_below_toxic = max(0.0, time_to_below_toxic)

    # Generate curve
    max_t = max(req.elapsed_time_hours * 1.5, req.half_life_hours * 5)
    max_t = min(max_t, req.half_life_hours * 10)
    curve_times = np.linspace(0, max_t, 300)

    if req.dose_interval_hours and req.num_doses and req.num_doses > 1:
        # Multiple dose simulation
        concentration_curve = _simulate_multiple_dose(
            req.initial_concentration, ke, req.dose_interval_hours,
            req.num_doses, max_t
        )
    else:
        concentration_curve = []
        for t in curve_times:
            c = req.initial_concentration * math.exp(-ke * t)
            concentration_curve.append({
                "time_hours": round(float(t), 3),
                "concentration_mg_l": round(c, 6),
            })

    # Interpretation
    interp = _interpret_halflife(
        current_concentration, percent_remaining,
        req.therapeutic_min, req.therapeutic_max, req.toxic_threshold
    )

    return HalfLifeResult(
        current_concentration=round(current_concentration, 6),
        percent_remaining=round(percent_remaining, 2),
        doses_to_steady_state=doses_to_steady_state,
        steady_state_concentration=(
            round(steady_state_concentration, 4) if steady_state_concentration else None
        ),
        time_to_therapeutic_min=(
            round(time_to_therapeutic_min, 2) if time_to_therapeutic_min is not None else None
        ),
        time_to_below_toxic=(
            round(time_to_below_toxic, 2) if time_to_below_toxic is not None else None
        ),
        concentration_curve=concentration_curve,
        interpretation=interp,
    )


def _simulate_multiple_dose(
    c0: float, ke: float, interval: float, num_doses: int, max_t: float
) -> List[dict]:
    """Simulate multiple dose pharmacokinetics."""
    times = np.linspace(0, max_t, 500)
    concentrations = np.zeros(len(times))

    for dose_num in range(num_doses):
        dose_time = dose_num * interval
        for i, t in enumerate(times):
            if t >= dose_time:
                concentrations[i] += c0 * math.exp(-ke * (t - dose_time))

    return [
        {"time_hours": round(float(t), 3), "concentration_mg_l": round(float(c), 6)}
        for t, c in zip(times, concentrations)
    ]


def _interpret_halflife(
    current: float,
    percent: float,
    t_min: Optional[float],
    t_max: Optional[float],
    toxic: Optional[float],
) -> str:
    parts = [f"Current concentration: {current:.4f} mg/L ({percent:.1f}% of initial)."]

    if toxic and current >= toxic:
        parts.append(f"⚠️ ABOVE TOXIC THRESHOLD ({toxic} mg/L) — monitor closely.")
    elif t_max and current > t_max:
        parts.append(f"Supratherapeutic: above therapeutic max ({t_max} mg/L).")
    elif t_min and t_max and t_min <= current <= t_max:
        parts.append(f"Within therapeutic range ({t_min}–{t_max} mg/L).")
    elif t_min and current < t_min:
        parts.append(f"Sub-therapeutic: below minimum therapeutic level ({t_min} mg/L).")

    return " ".join(parts)


# ─────────────────────────────────────────────
# UNIT CONVERSION
# Clinical toxicology concentration conversions
# ─────────────────────────────────────────────

# Pre-loaded MW for common substances (g/mol)
SUBSTANCE_MW = {
    "ethanol": 46.07,
    "alcohol": 46.07,
    "methanol": 32.04,
    "acetaminophen": 151.16,
    "paracetamol": 151.16,
    "aspirin": 180.16,
    "salicylate": 138.12,
    "ibuprofen": 206.28,
    "morphine": 285.34,
    "codeine": 299.36,
    "diazepam": 284.74,
    "lithium": 6.94,
    "digoxin": 780.94,
    "phenytoin": 252.27,
    "phenobarbital": 232.24,
    "glucose": 180.16,
    "urea": 60.06,
    "creatinine": 113.12,
    "caffeine": 194.19,
    "valproic acid": 144.21,
    "carbamazepine": 236.27,
}


def calculate_unit_conversion(req: UnitConvertRequest) -> UnitConvertResult:
    """
    Convert between clinical toxicology concentration units.

    Conversions:
      mg/dL ↔ mg/L   (× 10)
      mg/dL ↔ mmol/L (÷ MW × 10)
      μg/mL ↔ mg/L   (equal: 1 μg/mL = 1 mg/L)
      μg/mL ↔ nmol/L (÷ MW × 1000)
      mg/L  ↔ nmol/L (÷ MW × 1000)
    """
    mw = req.molecular_weight

    if mw is None and req.substance_name:
        mw = SUBSTANCE_MW.get(req.substance_name.lower().strip())

    # Convert everything to mg/L as intermediate
    mg_l = _to_mg_l(req.value, req.from_unit, mw)

    # Convert from mg/L to target
    converted = _from_mg_l(mg_l, req.to_unit, mw)

    # Calculate conversion factor
    factor = converted / req.value if req.value != 0 else 0.0

    return UnitConvertResult(
        original_value=req.value,
        original_unit=req.from_unit,
        converted_value=round(converted, 6),
        converted_unit=req.to_unit,
        conversion_factor=round(factor, 6),
        molecular_weight_used=mw,
    )


def _to_mg_l(value: float, unit: str, mw: Optional[float]) -> float:
    """Convert any supported unit to mg/L."""
    if unit == "mg_l":
        return value
    elif unit == "mg_dl":
        return value * 10  # 1 mg/dL = 10 mg/L
    elif unit == "ug_ml":
        return value  # 1 µg/mL = 1 mg/L
    elif unit == "ug_l":
        return value / 1000
    elif unit == "ng_ml":
        return value / 1000
    elif unit == "mmol_l":
        if mw is None:
            raise ValueError("Molecular weight required to convert from mmol/L")
        return value * mw  # mmol/L × g/mol = mg/L (÷ 1000 × 1000 cancel)
    elif unit == "nmol_l":
        if mw is None:
            raise ValueError("Molecular weight required to convert from nmol/L")
        # nmol/L ÷ 1e6 = mmol/L; × MW (g/mol) = mg/L
        return (value / 1e6) * mw  # nmol/L → mg/L
    raise ValueError(f"Unknown unit: {unit}")


def _from_mg_l(mg_l: float, unit: str, mw: Optional[float]) -> float:
    """Convert mg/L to any supported unit."""
    if unit == "mg_l":
        return mg_l
    elif unit == "mg_dl":
        return mg_l / 10
    elif unit == "ug_ml":
        return mg_l  # 1 mg/L = 1 µg/mL
    elif unit == "ug_l":
        return mg_l * 1000
    elif unit == "ng_ml":
        return mg_l * 1000
    elif unit == "mmol_l":
        if mw is None:
            raise ValueError("Molecular weight required to convert to mmol/L")
        return mg_l / mw
    elif unit == "nmol_l":
        if mw is None:
            raise ValueError("Molecular weight required to convert to nmol/L")
        # mg/L ÷ MW (g/mol) = mmol/L; × 1e6 = nmol/L
        return (mg_l / mw) * 1e6
    raise ValueError(f"Unknown unit: {unit}")


# ─────────────────────────────────────────────
# TOXICITY INTERPRETATION
# ─────────────────────────────────────────────

# Hardcoded reference data for substances not in DB
TOXICITY_REFERENCE = {
    "ethanol": {"therapeutic_min": None, "therapeutic_max": None, "toxic_min": 1000, "lethal_min": 3500},
    "acetaminophen": {"therapeutic_min": 10, "therapeutic_max": 20, "toxic_min": 150, "lethal_min": 300},
    "aspirin": {"therapeutic_min": 20, "therapeutic_max": 100, "toxic_min": 200, "lethal_min": 400},
    "diazepam": {"therapeutic_min": 0.1, "therapeutic_max": 1.0, "toxic_min": 3.0, "lethal_min": 10.0},
    "morphine": {"therapeutic_min": 0.01, "therapeutic_max": 0.08, "toxic_min": 0.2, "lethal_min": 0.5},
    "phenobarbital": {"therapeutic_min": 15, "therapeutic_max": 40, "toxic_min": 60, "lethal_min": 150},
    "phenytoin": {"therapeutic_min": 10, "therapeutic_max": 20, "toxic_min": 30, "lethal_min": 80},
    "digoxin": {"therapeutic_min": 0.0008, "therapeutic_max": 0.002, "toxic_min": 0.003, "lethal_min": 0.006},
    "lithium": {"therapeutic_min": 0.6, "therapeutic_max": 1.2, "toxic_min": 1.5, "lethal_min": 4.0},
    "caffeine": {"therapeutic_min": 2, "therapeutic_max": 10, "toxic_min": 50, "lethal_min": 80},
}


def interpret_toxicity(req: ToxicityRequest) -> ToxicityResult:
    """Classify a drug concentration against known toxicological reference ranges."""
    # Convert to mg/L if needed
    conc_mg_l = req.concentration
    if req.concentration_unit == "mg_dl":
        conc_mg_l = req.concentration * 10
    elif req.concentration_unit == "ug_ml":
        conc_mg_l = req.concentration  # equal

    # Look up substance
    name_lower = req.substance_name.lower().strip()
    ref = TOXICITY_REFERENCE.get(name_lower)

    if ref is None:
        # Try partial match
        for key in TOXICITY_REFERENCE:
            if key in name_lower or name_lower in key:
                ref = TOXICITY_REFERENCE[key]
                break

    if ref is None:
        return ToxicityResult(
            substance=req.substance_name,
            concentration_mg_l=conc_mg_l,
            risk_level="unknown",
            interpretation=(
                f"No reference data found for '{req.substance_name}'. "
                "Please add this substance to the database."
            ),
            therapeutic_range=None,
            recommendations=["Consult poison control or reference literature."],
            ranges={},
        )

    risk_level, interpretation, recommendations = _classify_toxicity(conc_mg_l, ref)

    t_range = None
    if ref.get("therapeutic_min") and ref.get("therapeutic_max"):
        t_range = f"{ref['therapeutic_min']}–{ref['therapeutic_max']} mg/L"
    elif ref.get("therapeutic_max"):
        t_range = f"< {ref['therapeutic_max']} mg/L"

    return ToxicityResult(
        substance=req.substance_name,
        concentration_mg_l=round(conc_mg_l, 6),
        risk_level=risk_level,
        interpretation=interpretation,
        therapeutic_range=t_range,
        recommendations=recommendations,
        ranges={k: v for k, v in ref.items() if v is not None},
    )


def _classify_toxicity(
    conc: float, ref: dict
) -> tuple[str, str, List[str]]:
    t_min = ref.get("therapeutic_min")
    t_max = ref.get("therapeutic_max")
    tox_min = ref.get("toxic_min")
    lethal_min = ref.get("lethal_min")

    if lethal_min and conc >= lethal_min:
        return (
            "Lethal",
            f"Concentration {conc:.4f} mg/L is at or above the reported lethal threshold "
            f"({lethal_min} mg/L). This is a medical emergency.",
            [
                "CALL EMERGENCY SERVICES IMMEDIATELY (999/911/112)",
                "Initiate resuscitative measures",
                "Contact Poison Control Center",
                "Do NOT leave patient alone",
            ],
        )
    elif tox_min and conc >= tox_min:
        return (
            "Toxic",
            f"Concentration {conc:.4f} mg/L exceeds the toxic threshold ({tox_min} mg/L). "
            "Clinical toxicity is expected.",
            [
                "Urgent medical evaluation required",
                "Poison Control consultation",
                "Monitor vital signs closely",
                "Consider specific antidote or decontamination",
            ],
        )
    elif t_max and conc > t_max:
        return (
            "Supra-therapeutic",
            f"Concentration {conc:.4f} mg/L is above the therapeutic maximum ({t_max} mg/L). "
            "Toxic effects may develop.",
            [
                "Consider dose reduction or dose withholding",
                "Increase monitoring frequency",
                "Check for early toxicity signs",
            ],
        )
    elif t_min and t_max and t_min <= conc <= t_max:
        return (
            "Therapeutic",
            f"Concentration {conc:.4f} mg/L is within the therapeutic range "
            f"({t_min}–{t_max} mg/L). Expected clinical effect.",
            ["Continue current dosing regimen", "Monitor as per clinical protocol"],
        )
    elif t_min and conc < t_min:
        return (
            "Sub-therapeutic",
            f"Concentration {conc:.4f} mg/L is below the minimum therapeutic level "
            f"({t_min} mg/L). Clinical effect unlikely.",
            [
                "Consider dose increase",
                "Check compliance and absorption",
                "Review for drug interactions",
            ],
        )
    else:
        return (
            "Reference unavailable",
            f"Concentration {conc:.4f} mg/L – insufficient reference data for classification.",
            ["Consult clinical pharmacist or toxicologist"],
        )
