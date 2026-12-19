"""Fixed histories for reported problems, with plain controls. `python -m ahs replay` plays them and compares
the rule that fails with `expect` (None means the history must pass every rule)."""


def step(op, day=0, amount=100, back=0, pick=0):
    return {"op": op, "day": day, "amount": amount, "back": back, "pick": pick}


EXAMPLES = {
    "3595-writeoff-after-payment": {
        "ticket": "FINERACT-3595", "kind": "cumulative", "expect": "GL-PRINCIPAL",
        "steps": [step("repay", 31, 155), step("writeoff", 100)],
    },
    "3595-control-progressive": {
        "ticket": "FINERACT-3595", "kind": "progressive", "expect": None,
        "steps": [step("repay", 31, 155), step("writeoff", 100)],
    },
    "3596-waive-then-overpay": {
        "ticket": "FINERACT-3596", "kind": "progressive", "expect": "GL-OVERPAID",
        "steps": [step("waive_interest", 40, 250), step("repay", 45, 700)],
    },
    "3596-control-cumulative": {
        "ticket": "FINERACT-3596", "kind": "cumulative", "expect": None,
        "steps": [step("waive_interest", 40, 250), step("repay", 45, 700)],
    },
    "3597-chargeback-then-disburse": {
        "ticket": "FINERACT-3597", "kind": "progressive", "expect": "SCHEDULE-principalOutstanding",
        "steps": [step("repay", 31, 155), step("chargeback", 35, 155), step("disburse", 40)],
    },
    "3597-chargeback-refund-adjust": {
        "ticket": "FINERACT-3597", "kind": "progressive", "expect": "GL-PRINCIPAL",
        "steps": [step("repay", 31, 155), step("chargeback", 35, 155), step("repay", 40, 700),
                  step("creditBalanceRefund", 41, pick=1), step("adjust", 45, 100, pick=1)],
    },
    "3597-control-no-chargeback": {
        "ticket": "FINERACT-3597", "kind": "progressive", "expect": None,
        "steps": [step("repay", 31, 155), step("disburse", 40)],
    },
    "3614-reamortize-then-repay": {
        "ticket": "FINERACT-3614", "kind": "progressive_recalc", "expect": "SERVER-ERROR-repay",
        "steps": [step("repay", 42), step("reAmortize", 42), step("repay", 63, 700)],
    },
    "3614-control-no-reamortize": {
        "ticket": "FINERACT-3614", "kind": "progressive_recalc", "expect": None,
        "steps": [step("repay", 42), step("repay", 63, 700)],
    },
}
