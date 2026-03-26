"""
Forensic Medicine calculation service.

Implements:
  - Algor mortis (Newton's Law of Cooling + Henssge nomogram approximation)
    Reference: Henssge C (1988) Death time estimation in case work.
               Forensic Sci Int 36:69–92
  - Rigor mortis PMI staging (rule-based heuristic)
  - Body metrics: BMI, BSA (Mosteller), IBW, LBW
"""

from __future__ import annotations
import math
from typing import Optional, List
import numpy as np

from app.schemas.schemas import (
    AlgorMortisRequest, AlgorMortisResult,
    RigorMortisRequest, RigorMortisResult,
    BodyMetricsRequest, BodyMetricsResult,
)


# ─────────────────────────────────────────────
# ALGOR MORTIS: Time Since Death
# ─────────────────────────────────────────────

# Henssge corrective factors for body weight
# Source: Henssge C (1988) Table 1
# These multiply the cooling constant k based on body mass
HENSSGE_WEIGHT_FACTORS = [
    (15, 1.25),
    (20, 1.20),
    (25, 1.15),
    (30, 1.10),
    (40, 1.05),
    (50, 1.00),  # Reference 50 kg
    (60, 0.97),
    (70, 0.95),
    (80, 0.93),
    (90, 0.91),
    (100, 0.88),
    (110, 0.86),
    (120, 0.84),
    (150, 0.80),
]

# Clothing corrective factors (approximate, Henssge 1988)
CLOTHING_FACTORS = {
    "naked": 1.15,      # Faster cooling
    "light": 1.05,
    "normal": 1.00,     # Reference
    "heavy": 0.90,      # Slower cooling
    "very_heavy": 0.80,
}

# Air movement factor
AIR_MOVEMENT_FACTORS = {
    "still": 1.00,
    "moving": 1.20,  # Air movement accelerates cooling
}

# Standard cooling constant k (1/h) — empirically derived median value
# In still air, for a 70kg body at room temp
BASE_COOLING_CONSTANT_K = 0.1

# Initial plateau: body temperature stays near 37°C for 1–3h after death
# due to ongoing cellular metabolism
INITIAL_PLATEAU_HOURS = 1.5


def calculate_algor_mortis(req: AlgorMortisRequest) -> AlgorMortisResult:
    """
    Estimate post-mortem interval (PMI) using algor mortis.

    Newton's Law of Cooling:
      T(t) = T_a + (T_0 - T_a) × exp(-k × t)

    Solving for t:
      t = -1/k × ln[(T_body - T_a) / (T_0 - T_a)]

    Henssge correction (1988):
      k is adjusted by:
        - Body weight factor
        - Clothing factor
        - Air movement factor

    The PMI includes an initial plateau correction of ~1.5h.
    """
    T_body = req.body_temp_c
    T_ambient = req.ambient_temp_c
    T_initial = req.initial_temp_c

    # Validate temperatures
    if T_body <= T_ambient:
        # Body has reached ambient — provide minimum estimate
        pmi = 24.0  # hours (conservative, body equilibrated)
        pmi_low = 20.0
        pmi_high = 72.0
        k = req.cooling_rate_k or BASE_COOLING_CONSTANT_K

        # Generate curve
        curve = _generate_cooling_curve(T_initial, T_ambient, k, max_t=30)

        return AlgorMortisResult(
            pmi_hours=round(pmi, 1),
            pmi_range_low=round(pmi_low, 1),
            pmi_range_high=round(pmi_high, 1),
            confidence_interval=f"{pmi_low:.1f}–{pmi_high:.1f} hours",
            method_used="Newton's Law of Cooling (temperature equilibrated)",
            cooling_constant_k=round(k, 4),
            henssge_corrective_factor=None,
            interpretation=(
                f"Body temperature ({T_body}°C) has reached or is below ambient temperature "
                f"({T_ambient}°C). The body has fully equilibrated. PMI is likely >20 hours. "
                "Other post-mortem changes should guide estimation."
            ),
            cooling_curve=curve,
        )

    # Determine cooling constant k
    if req.cooling_rate_k:
        k = req.cooling_rate_k
        method = "Newton's Law of Cooling (user-supplied k)"
        corrective_factor = None
    else:
        k = BASE_COOLING_CONSTANT_K
        corrective_factor = 1.0
        method = "Newton's Law of Cooling"

        if req.use_henssge and req.body_weight_kg:
            method = "Henssge Nomogram Approximation (1988)"
            # Apply weight factor
            weight_factor = _interpolate_weight_factor(req.body_weight_kg)
            corrective_factor = weight_factor

            # Apply clothing factor
            clothing_f = CLOTHING_FACTORS.get(req.clothing_factor, 1.0)
            corrective_factor *= clothing_f

            # Apply air movement factor
            air_f = AIR_MOVEMENT_FACTORS.get(req.air_movement, 1.0)
            corrective_factor *= air_f

            k = BASE_COOLING_CONSTANT_K * corrective_factor

    # Newton's Law: t = -1/k × ln[(T - T_a)/(T_0 - T_a)]
    temp_ratio = (T_body - T_ambient) / (T_initial - T_ambient)
    if temp_ratio <= 0 or temp_ratio > 1:
        temp_ratio = max(0.001, min(temp_ratio, 0.999))

    pmi_raw = (-1 / k) * math.log(temp_ratio)

    # Add initial plateau correction (body doesn't cool immediately at death)
    pmi = pmi_raw + INITIAL_PLATEAU_HOURS

    # Confidence interval: ±25% is typical for algor mortis alone
    # Henssge reported 95% CI of approximately ±2.8h for first 10h
    ci_factor = 0.25
    if pmi < 12:
        ci_abs = 2.5
    elif pmi < 24:
        ci_abs = pmi * ci_factor
    else:
        ci_abs = pmi * 0.35

    pmi_low = max(0.0, pmi - ci_abs)
    pmi_high = pmi + ci_abs

    # Generate cooling curve
    curve = _generate_cooling_curve(T_initial, T_ambient, k, max_t=max(pmi * 1.5, 24))

    interpretation = (
        f"Estimated PMI: {pmi:.1f} hours ({pmi_low:.1f}–{pmi_high:.1f}h 95% CI). "
        f"Body temp: {T_body}°C, Ambient: {T_ambient}°C, Cooling rate k={k:.4f}/h. "
        f"Method: {method}. "
        "Note: PMI via algor mortis has significant variability. Corroborate with other "
        "post-mortem findings (lividity, rigor, decomposition)."
    )

    return AlgorMortisResult(
        pmi_hours=round(pmi, 2),
        pmi_range_low=round(pmi_low, 2),
        pmi_range_high=round(pmi_high, 2),
        confidence_interval=f"{pmi_low:.1f}–{pmi_high:.1f} hours",
        method_used=method,
        cooling_constant_k=round(k, 4),
        henssge_corrective_factor=(
            round(corrective_factor, 4) if corrective_factor is not None else None
        ),
        interpretation=interpretation,
        cooling_curve=curve,
    )


def _interpolate_weight_factor(weight_kg: float) -> float:
    """Interpolate Henssge body weight corrective factor."""
    if weight_kg <= HENSSGE_WEIGHT_FACTORS[0][0]:
        return HENSSGE_WEIGHT_FACTORS[0][1]
    if weight_kg >= HENSSGE_WEIGHT_FACTORS[-1][0]:
        return HENSSGE_WEIGHT_FACTORS[-1][1]

    for i in range(len(HENSSGE_WEIGHT_FACTORS) - 1):
        w0, f0 = HENSSGE_WEIGHT_FACTORS[i]
        w1, f1 = HENSSGE_WEIGHT_FACTORS[i + 1]
        if w0 <= weight_kg <= w1:
            # Linear interpolation
            t = (weight_kg - w0) / (w1 - w0)
            return f0 + t * (f1 - f0)
    return 1.0


def _generate_cooling_curve(
    T_initial: float, T_ambient: float, k: float, max_t: float
) -> List[dict]:
    """Generate temperature vs time cooling curve data."""
    times = np.linspace(0, max_t, 200)
    curve = []
    for t in times:
        temp = T_ambient + (T_initial - T_ambient) * math.exp(-k * t)
        curve.append({
            "time_hours": round(float(t), 3),
            "temperature_c": round(temp, 3),
        })
    return curve


# ─────────────────────────────────────────────
# RIGOR MORTIS STAGING
# Rule-based heuristic PMI estimation
# ─────────────────────────────────────────────

# Stage timings at reference temperature (18–20°C)
# Based on standard medicolegal textbook values
RIGOR_STAGES = {
    "absent": {
        "pmi_low": 0.0,
        "pmi_high": 3.0,
        "description": "No rigor mortis present. Muscles are flaccid.",
        "detail": (
            "Rigor mortis has not yet commenced or has fully resolved (in decomposed body). "
            "If early post-mortem, death likely occurred within 0–3 hours. "
            "If body is advanced in decomposition, rigor may have resolved (>48h)."
        ),
    },
    "developing": {
        "pmi_low": 2.0,
        "pmi_high": 8.0,
        "description": "Rigor mortis developing. Detectable stiffness beginning in jaw and neck.",
        "detail": (
            "Early rigor: ATP depletion triggers actin-myosin cross-bridging. "
            "Typically begins in small muscles (face, jaw) 2–6 hours post-mortem."
        ),
    },
    "partial": {
        "pmi_low": 4.0,
        "pmi_high": 12.0,
        "description": "Partial rigor. Stiffness established in upper body, progressing downward.",
        "detail": (
            "Progressive rigor: spreading from head → trunk → lower limbs. "
            "Typically involves upper body by 4–8 hours post-mortem."
        ),
    },
    "full": {
        "pmi_low": 6.0,
        "pmi_high": 18.0,
        "description": "Full rigor mortis. Complete stiffness of all muscle groups.",
        "detail": (
            "Maximum rigor: entire musculature stiff. "
            "This state typically lasts from 6–12 hours post-mortem "
            "and may persist until 24–36 hours, depending on temperature."
        ),
    },
    "resolving": {
        "pmi_low": 18.0,
        "pmi_high": 48.0,
        "description": "Rigor resolving. Muscles beginning to relax due to autolysis.",
        "detail": (
            "Resolution begins as proteolytic autolysis breaks the actin-myosin bonds. "
            "Starts in same order as onset (head first). "
            "Suggests PMI >18 hours at room temperature."
        ),
    },
    "resolved": {
        "pmi_low": 36.0,
        "pmi_high": 120.0,
        "description": "Rigor fully resolved. Complete muscular flaccidity due to decomposition.",
        "detail": (
            "Rigor has completely resolved. Decomposition and putrefaction are underway. "
            "PMI is likely >36–48 hours. Other decomposition signs should be assessed."
        ),
    },
}


def calculate_rigor_mortis(req: RigorMortisRequest) -> RigorMortisResult:
    """
    Rule-based PMI estimation from rigor mortis stage.

    Temperature corrections:
      Hot environment (>30°C): accelerates, multiply by 0.6
      Cold environment (<10°C): retards, multiply by 1.8
    """
    stage = RIGOR_STAGES[req.observed_state]
    pmi_low = stage["pmi_low"]
    pmi_high = stage["pmi_high"]

    temp_note = ""
    if req.is_hot_environment or req.ambient_temp_c > 30:
        pmi_low *= 0.6
        pmi_high *= 0.6
        temp_note = (
            f"HOT ENVIRONMENT ({req.ambient_temp_c}°C > 30°C): "
            "Rigor develops and resolves FASTER. PMI estimates compressed."
        )
    elif req.is_cold_environment or req.ambient_temp_c < 10:
        pmi_low *= 1.8
        pmi_high *= 1.8
        temp_note = (
            f"COLD ENVIRONMENT ({req.ambient_temp_c}°C < 10°C): "
            "Rigor develops and resolves SLOWER. PMI estimates extended."
        )
    else:
        temp_note = (
            f"Ambient temperature {req.ambient_temp_c}°C is within normal range. "
            "Standard timing estimates apply."
        )

    return RigorMortisResult(
        observed_state=req.observed_state,
        pmi_low_hours=round(pmi_low, 1),
        pmi_high_hours=round(pmi_high, 1),
        pmi_range_text=f"{pmi_low:.1f}–{pmi_high:.1f} hours",
        stage_description=stage["description"],
        temperature_note=temp_note,
        caution=(
            "CAUTION: Rigor mortis is highly variable and affected by temperature, "
            "physical activity before death, metabolic conditions, and body mass. "
            "These estimates are approximate; always combine with other post-mortem indicators."
        ),
    )


# ─────────────────────────────────────────────
# BODY METRICS
# BMI, BSA (Mosteller), IBW (Devine/Robinson)
# ─────────────────────────────────────────────

def calculate_body_metrics(req: BodyMetricsRequest) -> BodyMetricsResult:
    """
    Calculate anthropometric body metrics.

    BMI = weight(kg) / height(m)²   [WHO classification]

    BSA (Mosteller 1987):
      BSA(m²) = √[height(cm) × weight(kg) / 3600]

    Ideal Body Weight (Devine 1974 for male; Robinson 1983 for female):
      Male:   IBW = 50 + 2.3 × (height_inches - 60)
      Female: IBW = 45.5 + 2.3 × (height_inches - 60)

    Lean Body Weight (Janmahasatian 2005):
      Male:   LBW = (9270 × weight) / (6680 + 216 × BMI)
      Female: LBW = (9270 × weight) / (8780 + 244 × BMI)
    """
    height_m = req.height_cm / 100
    bmi = req.weight_kg / (height_m ** 2)
    bmi_category = _classify_bmi(bmi)

    # BSA — Mosteller formula (1987)
    bsa = math.sqrt((req.height_cm * req.weight_kg) / 3600)

    # IBW — height must be > 152.4 cm (60 inches) for standard formula
    height_inches = req.height_cm / 2.54
    ibw = None
    if req.gender and height_inches >= 60:
        if req.gender == "male":
            ibw = 50 + 2.3 * (height_inches - 60)
        elif req.gender == "female":
            ibw = 45.5 + 2.3 * (height_inches - 60)
    elif height_inches < 60:
        # Simplified for short stature
        if req.gender == "male":
            ibw = 50 - 2.3 * (60 - height_inches)
        elif req.gender == "female":
            ibw = 45.5 - 2.3 * (60 - height_inches)

    if ibw:
        ibw = max(ibw, 0)

    # LBW — Janmahasatian (2005)
    lbw = None
    if req.gender:
        if req.gender == "male":
            lbw = (9270 * req.weight_kg) / (6680 + 216 * bmi)
        elif req.gender == "female":
            lbw = (9270 * req.weight_kg) / (8780 + 244 * bmi)

    # Interpretation
    interp_parts = [
        f"BMI: {bmi:.1f} kg/m² ({bmi_category}).",
        f"BSA: {bsa:.3f} m² (Mosteller 1987).",
    ]
    if ibw:
        interp_parts.append(f"Ideal Body Weight: {ibw:.1f} kg (Devine formula).")
    if lbw:
        interp_parts.append(f"Lean Body Weight: {lbw:.1f} kg (Janmahasatian 2005).")

    if bmi < 18.5:
        interp_parts.append("Underweight — increased medication distribution risks.")
    elif bmi < 25:
        interp_parts.append("Normal weight range.")
    elif bmi < 30:
        interp_parts.append("Overweight — consider actual vs ideal body weight for dosing.")
    else:
        interp_parts.append("Obese — use adjusted body weight for many drug dosing calculations.")

    return BodyMetricsResult(
        bmi=round(bmi, 2),
        bmi_category=bmi_category,
        bsa_m2=round(bsa, 4),
        bsa_method="Mosteller (1987)",
        ideal_body_weight_kg=round(ibw, 1) if ibw is not None else None,
        lean_body_weight_kg=round(lbw, 1) if lbw is not None else None,
        interpretation=" ".join(interp_parts),
    )


def _classify_bmi(bmi: float) -> str:
    """WHO BMI classification."""
    if bmi < 16.0:
        return "Severely underweight (Grade III)"
    elif bmi < 17.0:
        return "Moderately underweight (Grade II)"
    elif bmi < 18.5:
        return "Mildly underweight (Grade I)"
    elif bmi < 25.0:
        return "Normal weight"
    elif bmi < 30.0:
        return "Overweight (Pre-obese)"
    elif bmi < 35.0:
        return "Obese Class I"
    elif bmi < 40.0:
        return "Obese Class II"
    else:
        return "Obese Class III (Morbid)"
