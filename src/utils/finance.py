"""Calculations shared by the personal-finance tools."""

import math


def future_value(principal, monthly, annual_rate, years):
    """Use an effective annual rate and end-of-month contributions."""
    months = years * 12
    rate = math.expm1(math.log1p(annual_rate) / 12)
    growth = (1 + annual_rate) ** years
    annuity = math.expm1(months * math.log1p(rate)) / rate if rate else months
    return principal * growth + monthly * annuity


def loan_payment(amount, annual_rate, months):
    """Use a nominal annual rate and equal monthly repayments."""
    rate = annual_rate / 12
    if not rate:
        return amount / months
    return amount * rate / -math.expm1(-months * math.log1p(rate))


def annualized_return(start, end, years):
    return (end / start) ** (1 / years) - 1
