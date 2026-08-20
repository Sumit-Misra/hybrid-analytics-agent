"""Synthetic payments transaction generator.

Everything here is deterministic from SEED, including transaction IDs, so
regenerating produces byte-identical data and the golden evaluation set
stays valid.

Two incidents are deliberately planted so that trend questions have a
verifiable answer. Their measured statistics are written to
eval/planted_anomalies.json, which is committed; the CSV is not.
"""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20260821
START_DATE = date(2025, 8, 1)
END_DATE = date(2026, 7, 31)
N_ROWS = 250_000

# India has no daylight saving, so a fixed offset is exactly correct and
# avoids depending on the system timezone database.
IST = timezone(timedelta(hours=5, minutes=30))

RAILS = ["UPI", "CARD", "IMPS", "NEFT", "RTGS"]
RAIL_WEIGHTS = [0.62, 0.20, 0.10, 0.06, 0.02]

BASE_FAILURE_RATE = {
    "UPI": 0.055,
    "CARD": 0.085,
    "IMPS": 0.070,
    "NEFT": 0.030,
    "RTGS": 0.015,
}

# Relative weights, normalised at runtime.
FAILURE_CODE_WEIGHTS = {
    "UPI": {
        "Z9": 0.28, "U30": 0.14, "ZM": 0.14, "ZA": 0.12, "U69": 0.09,
        "U54": 0.07, "XH": 0.05, "U28": 0.05, "B3": 0.03, "U16": 0.02,
        "X6": 0.006, "ZI": 0.004,
    },
    "CARD": {
        "51": 0.30, "05": 0.22, "14": 0.10, "54": 0.09, "57": 0.07,
        "61": 0.06, "91": 0.05, "96": 0.04, "12": 0.03, "13": 0.02,
        "65": 0.015, "62": 0.008, "41": 0.005, "43": 0.002,
    },
    "IMPS": {"51": 0.34, "92": 0.24, "91": 0.20, "96": 0.13, "B1": 0.09},
    "NEFT": {"N01": 0.45, "N03": 0.35, "N02": 0.20},
    "RTGS": {"R03": 0.45, "R01": 0.30, "R02": 0.25},
}

# PENDING outcomes use timeout or technical codes, since a pending
# transaction is one the scheme has not yet resolved.
PENDING_CODES = {
    "UPI": ["U69", "U54"],
    "CARD": ["91", "96"],
    "IMPS": ["91", "96"],
    "NEFT": ["N02"],
    "RTGS": ["R02"],
}
PENDING_RATE = 0.008
REVERSED_RATE = 0.004

CATEGORY_WEIGHTS_BY_RAIL = {
    "UPI": {
        "P2P_TRANSFER": 0.30, "GROCERY": 0.16, "RESTAURANT": 0.12,
        "FUEL": 0.10, "ECOMMERCE": 0.10, "UTILITIES": 0.08,
        "ENTERTAINMENT": 0.06, "TRAVEL": 0.04, "HEALTHCARE": 0.03,
        "EDUCATION": 0.01,
    },
    "CARD": {
        "ECOMMERCE": 0.30, "RESTAURANT": 0.16, "TRAVEL": 0.14,
        "GROCERY": 0.13, "FUEL": 0.10, "ENTERTAINMENT": 0.08,
        "HEALTHCARE": 0.05, "UTILITIES": 0.03, "EDUCATION": 0.01,
    },
    "IMPS": {
        "P2P_TRANSFER": 0.55, "UTILITIES": 0.14, "ECOMMERCE": 0.10,
        "EDUCATION": 0.08, "HEALTHCARE": 0.07, "TRAVEL": 0.06,
    },
    "NEFT": {
        "UTILITIES": 0.30, "EDUCATION": 0.22, "HEALTHCARE": 0.18,
        "P2P_TRANSFER": 0.15, "TRAVEL": 0.09, "ECOMMERCE": 0.06,
    },
    "RTGS": {
        "UTILITIES": 0.30, "EDUCATION": 0.22, "HEALTHCARE": 0.20,
        "TRAVEL": 0.18, "ECOMMERCE": 0.10,
    },
}

CATEGORY_FAILURE_MULTIPLIER = {
    "ECOMMERCE": 1.35,
    "TRAVEL": 1.20,
    "ENTERTAINMENT": 1.10,
    "RESTAURANT": 1.05,
    "GROCERY": 1.00,
    "FUEL": 1.00,
    "HEALTHCARE": 0.95,
    "UTILITIES": 0.90,
    "EDUCATION": 0.90,
    "P2P_TRANSFER": 0.85,
}

AMOUNT_MEDIAN_RUPEES = {
    "UPI": 420.0,
    "CARD": 1600.0,
    "IMPS": 7500.0,
    "NEFT": 22000.0,
    "RTGS": 450000.0,
}
AMOUNT_SIGMA = {"UPI": 1.10, "CARD": 1.20, "IMPS": 1.00, "NEFT": 0.90, "RTGS": 0.60}

# Relative transaction volume by hour of day (IST).
HOUR_WEIGHTS = np.array([
    0.6, 0.4, 0.3, 0.3, 0.4, 0.7, 1.2, 1.8, 2.4, 3.0, 3.4, 3.6,
    3.5, 3.2, 3.0, 3.1, 3.4, 3.8, 4.2, 4.0, 3.4, 2.6, 1.8, 1.1,
])

# Deliberately planted anomalies. extra_failure_rate is additive: within
# the window, each transaction on that rail has this extra chance of
# failing with this specific code.
INCIDENTS = [
    {
        "name": "upi_u30_july_2026_spike",
        "rail": "UPI",
        "code": "U30",
        "start": date(2026, 7, 8),
        "end": date(2026, 7, 14),
        "extra_failure_rate": 0.090,
        "description": (
            "Simulated remitter-bank outage: UPI debit failures (U30) rise "
            "sharply for one week in July 2026."
        ),
    },
    {
        "name": "card_91_june_2026_elevated",
        "rail": "CARD",
        "code": "91",
        "start": date(2026, 6, 3),
        "end": date(2026, 6, 9),
        "extra_failure_rate": 0.150,
        "description": (
            "Simulated issuer or switch outage: card response code 91 is "
            "sharply elevated for one week in June 2026."
        ),
    },
]

OUTPUT_CSV = Path("data/generated/transactions.csv")
OUTPUT_GROUND_TRUTH = Path("eval/planted_anomalies.json")


def _normalised(weights: dict[str, float]) -> tuple[list[str], np.ndarray]:
    keys = list(weights)
    values = np.asarray([weights[k] for k in keys], dtype=float)
    return keys, values / values.sum()


def _all_days() -> list[date]:
    span = (END_DATE - START_DATE).days + 1
    return [START_DATE + timedelta(days=i) for i in range(span)]


def _daily_volume_weights(days: list[date]) -> np.ndarray:
    """Weekend dip, month-start bump, and slow month-over-month growth."""
    weights = np.ones(len(days), dtype=float)
    for i, day in enumerate(days):
        weekday = day.weekday()
        if weekday == 5:
            weights[i] *= 0.85
        elif weekday == 6:
            weights[i] *= 0.70
        if day.day <= 3:
            weights[i] *= 1.25
        months = (day.year - START_DATE.year) * 12 + (day.month - START_DATE.month)
        weights[i] *= 1.015**months
    return weights / weights.sum()


def _deterministic_uuids(rng: np.random.Generator, count: int) -> list[str]:
    """UUIDs drawn from the seeded generator, so IDs are reproducible."""
    raw = rng.integers(0, 256, size=(count, 16), dtype=np.uint8)
    return [str(uuid.UUID(bytes=bytes(row), version=4)) for row in raw]


def generate() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    days = _all_days()
    day_probabilities = _daily_volume_weights(days)
    day_array = np.asarray(days, dtype="datetime64[D]")

    day_index = rng.choice(len(days), size=N_ROWS, p=day_probabilities)
    hour = rng.choice(24, size=N_ROWS, p=HOUR_WEIGHTS / HOUR_WEIGHTS.sum())
    minute = rng.integers(0, 60, size=N_ROWS)
    second = rng.integers(0, 60, size=N_ROWS)

    row_dates = day_array[day_index]
    seconds_into_day = (hour * 3600 + minute * 60 + second).astype("timedelta64[s]")
    naive = row_dates.astype("datetime64[s]") + seconds_into_day
    occurred_at = pd.to_datetime(naive).tz_localize(IST)

    rail = rng.choice(RAILS, size=N_ROWS, p=RAIL_WEIGHTS)

    category = np.empty(N_ROWS, dtype=object)
    amount_minor = np.zeros(N_ROWS, dtype=np.int64)
    for current_rail in RAILS:
        mask = np.flatnonzero(rail == current_rail)
        if mask.size == 0:
            continue

        names, probabilities = _normalised(CATEGORY_WEIGHTS_BY_RAIL[current_rail])
        category[mask] = rng.choice(names, size=mask.size, p=probabilities)

        rupees = AMOUNT_MEDIAN_RUPEES[current_rail] * np.exp(
            AMOUNT_SIGMA[current_rail] * rng.standard_normal(mask.size)
        )
        if current_rail == "RTGS":
            # RTGS carries a minimum ticket size of two lakh rupees.
            rupees = np.maximum(rupees, 200000.0)
        amount_minor[mask] = np.maximum(np.round(rupees * 100), 100).astype(np.int64)

    rail_rate = pd.Series(rail).map(BASE_FAILURE_RATE).to_numpy(dtype=float)
    category_multiplier = pd.Series(category).map(CATEGORY_FAILURE_MULTIPLIER)
    failure_probability = rail_rate * category_multiplier.to_numpy(dtype=float)

    failed = rng.random(N_ROWS) < failure_probability

    outcome_draw = rng.random(N_ROWS)
    pending = (~failed) & (outcome_draw < PENDING_RATE)
    reversed_ = (~failed) & (~pending) & (outcome_draw < PENDING_RATE + REVERSED_RATE)

    status = np.full(N_ROWS, "SUCCESS", dtype=object)
    status[failed] = "FAILED"
    status[pending] = "PENDING"
    status[reversed_] = "REVERSED"

    # REVERSED transactions authorised successfully before being reversed,
    # so they keep the success code.
    code = np.full(N_ROWS, "00", dtype=object)

    for current_rail in RAILS:
        on_rail = rail == current_rail

        failed_idx = np.flatnonzero(failed & on_rail)
        if failed_idx.size:
            names, probabilities = _normalised(FAILURE_CODE_WEIGHTS[current_rail])
            code[failed_idx] = rng.choice(names, size=failed_idx.size, p=probabilities)

        pending_idx = np.flatnonzero(pending & on_rail)
        if pending_idx.size:
            choices = PENDING_CODES[current_rail]
            code[pending_idx] = rng.choice(choices, size=pending_idx.size)

    for incident in INCIDENTS:
        window = (row_dates >= np.datetime64(incident["start"])) & (
            row_dates <= np.datetime64(incident["end"])
        )
        eligible = window & (rail == incident["rail"])
        hit = eligible & (rng.random(N_ROWS) < incident["extra_failure_rate"])
        status[hit] = "FAILED"
        code[hit] = incident["code"]

    # Keep the data internally consistent: RTGS code R01 means the amount
    # was below the scheme minimum, so those rows must actually be below it.
    below_minimum = np.flatnonzero((rail == "RTGS") & (code == "R01"))
    if below_minimum.size:
        amount_minor[below_minimum] = rng.integers(
            100_000, 19_999_900, size=below_minimum.size
        )

    return pd.DataFrame(
        {
            "transaction_id": _deterministic_uuids(rng, N_ROWS),
            "occurred_at": occurred_at,
            "rail": rail,
            "amount_minor": amount_minor,
            "currency": "INR",
            "status": status,
            "response_code": code,
            "merchant_category": category,
        }
    ).sort_values("occurred_at", ignore_index=True)


def build_ground_truth(frame: pd.DataFrame) -> dict:
    """Measure what was actually generated. Never trust the parameters."""
    month = frame["occurred_at"].dt.tz_convert(IST).dt.strftime("%Y-%m")
    working = frame.assign(month=month)
    all_failed = working[working["status"] == "FAILED"]

    incidents = []
    for incident in INCIDENTS:
        incident_month = incident["start"].strftime("%Y-%m")
        prior = incident["start"].replace(day=1) - timedelta(days=1)
        prior_month = prior.strftime("%Y-%m")

        rail_rows = working[working["rail"] == incident["rail"]]
        this_month = rail_rows[rail_rows["month"] == incident_month]
        last_month = rail_rows[rail_rows["month"] == prior_month]

        failed_this_month = this_month[this_month["status"] == "FAILED"]
        counts = failed_this_month["response_code"].value_counts()
        ranking = list(counts.index)

        # Rank across every rail too. A question phrased without a rail
        # ("which failure code spiked most last month?") is answered
        # globally, and code 91 exists on both CARD and IMPS.
        month_all_failed = all_failed[all_failed["month"] == incident_month]
        overall_ranking = list(
            month_all_failed.groupby(["rail", "response_code"])
            .size()
            .sort_values(ascending=False)
            .index
        )
        incident_key = (incident["rail"], incident["code"])

        incidents.append(
            {
                "name": incident["name"],
                "rail": incident["rail"],
                "response_code": incident["code"],
                "window_start": incident["start"].isoformat(),
                "window_end": incident["end"].isoformat(),
                "description": incident["description"],
                "incident_month": incident_month,
                "prior_month": prior_month,
                "count_in_incident_month": int(counts.get(incident["code"], 0)),
                "count_in_prior_month": int(
                    (
                        (last_month["status"] == "FAILED")
                        & (last_month["response_code"] == incident["code"])
                    ).sum()
                ),
                "rank_among_failure_codes_in_month": (
                    ranking.index(incident["code"]) + 1
                    if incident["code"] in ranking
                    else None
                ),
                "rank_among_all_rails_in_month": (
                    overall_ranking.index(incident_key) + 1
                    if incident_key in overall_ranking
                    else None
                ),
                "rail_failure_rate_incident_month": round(
                    float((this_month["status"] == "FAILED").mean()), 5
                ),
                "rail_failure_rate_prior_month": round(
                    float((last_month["status"] == "FAILED").mean()), 5
                ),
            }
        )

    by_rail_month = (
        working.assign(is_failed=working["status"].eq("FAILED"))
        .groupby(["month", "rail"], as_index=False)["is_failed"]
        .mean()
        .round(5)
    )

    return {
        "seed": SEED,
        "row_count": int(len(frame)),
        "date_range": {"start": START_DATE.isoformat(), "end": END_DATE.isoformat()},
        "timezone": "UTC+05:30",
        "overall_failure_rate": round(float(frame["status"].eq("FAILED").mean()), 5),
        "status_counts": {k: int(v) for k, v in frame["status"].value_counts().items()},
        "rail_counts": {k: int(v) for k, v in frame["rail"].value_counts().items()},
        "incidents": incidents,
        "monthly_failure_rate_by_rail": by_rail_month.to_dict(orient="records"),
    }


def main() -> None:
    frame = generate()
    ground_truth = build_ground_truth(frame)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_GROUND_TRUTH.parent.mkdir(parents=True, exist_ok=True)

    frame.to_csv(OUTPUT_CSV, index=False)
    OUTPUT_GROUND_TRUTH.write_text(json.dumps(ground_truth, indent=2) + "\n")

    print(f"rows written        : {len(frame):,}")
    print(f"csv                 : {OUTPUT_CSV}")
    print(f"ground truth        : {OUTPUT_GROUND_TRUTH}")
    print(f"overall failure rate: {ground_truth['overall_failure_rate']:.3%}")
    for incident in ground_truth["incidents"]:
        print(
            f"  {incident['name']}: {incident['response_code']} "
            f"{incident['count_in_prior_month']} -> "
            f"{incident['count_in_incident_month']} "
            f"(rank {incident['rank_among_failure_codes_in_month']} "
            f"in {incident['incident_month']})"
        )


if __name__ == "__main__":
    main()
