"""Personal finance scenarios with explicit user-entered assumptions."""

from math import ceil, isfinite, log1p

from src.utils.finance import annualized_return, future_value, loan_payment


def calculate_plan(kind, inputs):
    if any(not isfinite(value) or abs(value) > 1e12 for value in inputs.values()):
        raise ValueError("Use finite input values within the calculator limits")

    def number(key, minimum=0, maximum=1e12):
        value = inputs.get(key)
        if value is None or not minimum <= value <= maximum:
            raise ValueError(f"Enter a valid value for {key.replace('_', ' ')}")
        return value

    def rate(key="rate", minimum=0, maximum=100):
        return number(key, minimum, maximum) / 100

    money, percent, months = "money", "percent", "months"

    if kind == "budget":
        income = number("income")
        essential = number("essentials")
        remaining = income - essential - number("other") - number("debt")
        out = [("Monthly cash left", remaining, money),
               ("Emergency target", number("months", 1, 36) * essential, money)]
        if income:
            out.append(("Cash left as a share of income", remaining / income, percent))
    elif kind == "net-worth":
        assets = number("cash") + number("investments") + number("property")
        liabilities = number("loans") + number("other_debt")
        out = [("Net worth", assets - liabilities, money), ("Assets", assets, money),
               ("Liabilities", liabilities, money)]
    elif kind == "emergency":
        target = number("expenses") * number("months", 1, 36)
        saved = number("saved")
        out = [("Emergency target", target, money), ("Remaining gap", max(0, target - saved), money)]
    elif kind == "growth":
        principal, monthly = number("principal"), number("monthly")
        years = number("years", 1, 100)
        value = future_value(principal, monthly, rate(minimum=-99), years)
        invested = principal + monthly * 12 * years
        out = [("Projected value", value, money), ("Contributions", invested, money),
               ("Projected growth", value - invested, money)]
    elif kind == "deposit":
        principal, years, annual = number("principal"), number("years", 0.01, 100), rate()
        frequency = number("frequency", 1, 365)
        if frequency % 1:
            raise ValueError("Compounding frequency must be a whole number")
        balance = principal * (1 + annual / frequency) ** (frequency * years)
        out = [("Maturity value", balance, money), ("Compound interest", balance - principal, money),
               ("Simple-interest comparison", principal * annual * years, money)]
    elif kind == "goal":
        years, goal, current = number("years", 1, 100), number("goal"), number("saved")
        annual = rate(minimum=-99)
        gap = max(0, goal - future_value(current, 0, annual, years))
        factor = future_value(0, 1, annual, years)
        out = [("Required monthly savings", gap / factor, money), ("Remaining future gap", gap, money)]
    elif kind == "inflation":
        annual, inflation = rate(minimum=-99), rate("inflation", -99)
        years = number("years", 1, 100)
        value = number("amount")
        out = [("Real annual return", (1 + annual) / (1 + inflation) - 1, percent),
               ("Future cost of the same purchase", value * (1 + inflation) ** years, money)]
    elif kind == "retirement":
        expense, years = number("expenses"), number("years", 0, 80)
        spend = expense * 12 * (1 + rate("inflation", -50, 50)) ** years
        target = spend / rate("withdrawal", 0.1, 100)
        out = [("Annual spending at retirement", spend, money), ("Illustrative corpus target", target, money)]
    elif kind == "loan":
        amount, duration = number("principal"), number("months", 1, 600)
        payment = loan_payment(amount, rate(), duration)
        out = [("Monthly payment", payment, money), ("Total interest", payment * duration - amount, money),
               ("Total repaid", payment * duration, money)]
    elif kind == "affordability":
        income, debt = number("income", 0.01), number("debt")
        budget = max(0, income * rate("ceiling") - debt)
        payment_unit = loan_payment(1, rate(), number("months", 1, 600))
        out = [("Current debt-to-income", debt / income, percent), ("Room for new EMI", budget, money),
               ("Principal at that payment", budget / payment_unit, money)]
    elif kind == "debt-payoff":
        principal, payment = number("principal"), number("payment", 0.01)
        factor = rate() / 12
        if payment <= principal * factor:
            raise ValueError("The monthly payment must exceed the first month's interest")
        duration = -log1p(-principal * factor / payment) / log1p(factor) if factor else principal / payment
        out = [("Payments until payoff", ceil(duration), months)]
    elif kind == "cagr":
        start, end = number("principal", 0.01), number("end_value")
        out = [("Compound annual growth rate", annualized_return(start, end, number("years", 0.1, 100)), percent),
               ("Total return", end / start - 1, percent)]
    elif kind == "tax":
        base = max(0, number("income") - number("deductions"))
        due = base * rate()
        out = [("Income after entered deductions", base, money), ("Tax under entered assumptions", due, money),
               ("Tax less credits or withholding", due - number("withholding"), money)]
    elif kind == "capital-gains":
        gain = number("proceeds") - number("basis") - number("fees")
        due = max(0, gain - number("exemption")) * rate()
        out = [("Gain or loss before tax", gain, money), ("Illustrative tax", due, money),
               ("Gain or loss after estimated tax", gain - due, money)]
    elif kind == "gst":
        amount, annual = number("amount"), rate()
        out = [("Tax added to a before-tax price", amount * annual, money),
               ("Price including tax", amount * (1 + annual), money),
               ("Before-tax amount if price already includes tax", amount / (1 + annual), money)]
    elif kind == "insurance":
        needs = number("debt") + number("annual_needs") * number("years", 0, 100) + number("other")
        available = number("assets") + number("cover")
        out = [("Total entered needs", needs, money), ("Illustrative coverage gap", max(0, needs - available), money)]
    elif kind == "rental":
        annual_rent = number("rent") * 12
        net = annual_rent - number("expenses")
        price = number("price", 0.01)
        out = [("Gross rental yield", annual_rent / price, percent), ("Net rental yield before financing", net / price, percent),
               ("Annual rent after entered expenses", net, money)]
    else:
        raise ValueError("Unknown calculator")

    return [{"label": label, "value": value, "unit": unit} for label, value, unit in out]
