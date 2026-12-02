"""The calculation rules, in one place.

Source: Ignite FDE challenge, Track B ("simplified 2026 rules", used for every claim year).
Changing a rule means changing a value here and its test, nothing else.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Rules:
    version: str = "2026-simplified"
    contractor_share: Decimal = Decimal("0.70")       # share of contractor costs that counts
    annual_cap: Decimal = Decimal("12000000")         # max eligible costs per year, EUR
    rate_standard: Decimal = Decimal("0.25")
    rate_sme: Decimal = Decimal("0.35")
    sme_employees_below: int = 250                    # SME if employees < 250 ...
    sme_revenue_max: Decimal = Decimal("50000000")    # ... and revenue <= EUR 50m
    max_retro_years: int = 4                          # current year plus 4 earlier years
    overhead_uplift_from_year: int = 2026             # projects started then get +20%: not modelled
    near_threshold_pct: Decimal = Decimal("0.10")     # "close to the SME limit" band
    # Heuristic only: a sanity band for personnel cost per full-time equivalent, EUR per year.
    fte_cost_low: Decimal = Decimal("35000")
    fte_cost_high: Decimal = Decimal("180000")


RULES = Rules()
