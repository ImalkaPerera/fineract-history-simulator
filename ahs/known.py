"""Failures already found. By default the search steers around them so that new problems are not hidden
behind the same old ones. Run with --include-known to see them all again."""
from .model import CREDITS, is_type, money, to_date

# What each known failure is, and where it is tracked.
KNOWN = {
    "write-off on a cumulative loan after a payment": "FINERACT-3595",
    "interest waiver on a progressive loan": "FINERACT-3596",
    "disbursement on a progressive loan on or before the day the charged-back installment is due": "FINERACT-3597",
    "adjusting or undoing a payment after a chargeback and a credit balance refund (progressive)": "FINERACT-3597",
    "repayment of the remaining principal after a re-amortize (progressive with interest recalculation)": "FINERACT-3614",
    "disbursement on an overpaid or closed loan": "reproduced on progressive loans, no ticket yet",
    "charge added after a re-age": "not confirmed yet, no ticket",
    "undo of a back-dated payment after an interest waiver (cumulative)": "not confirmed yet, no ticket",
}


def skip(op, kind, snapshot, today, amount):
    """True if this step would run into a known failure."""
    active = snapshot.active()
    if kind == "progressive" and op == "disburse" and _chargeback_not_due(snapshot, active, today):
        return True
    if kind == "progressive" and op in ("adjust", "undo", "undo_previous") \
            and any(is_type(t, "chargeback") for t in active) and any(is_type(t, "creditBalanceRefund") for t in active):
        return True
    if kind == "progressive_recalc" and op == "repay" and any(is_type(t, "reAmortize") for t in active) \
            and money(amount) >= money(snapshot.summary.get("principalOutstanding")):
        return True
    if op == "disburse" and (snapshot.overpaid or snapshot.status.startswith("Closed")):
        return True
    if op == "waive_interest" and kind != "cumulative":
        return True
    if op == "writeoff" and kind == "cumulative" and any(is_type(t, *CREDITS) for t in active):
        return True
    if op in ("fee", "penalty") and any(is_type(t, "reAge") for t in active):
        return True
    if op == "reAge" and snapshot.charges:
        return True
    return False


def _chargeback_not_due(snapshot, active, today):
    """A chargeback goes on the first installment due after it. FINERACT-3597 needs a disbursement up to that due date."""
    due_dates = sorted(to_date(p["dueDate"]) for p in snapshot.periods)
    for t in active:
        if is_type(t, "chargeback"):
            due = next((d for d in due_dates if d > to_date(t["date"])), None)
            if due and today <= due:
                return True
    return False


def undo_restore_exception(kind, active):
    """On cumulative loans with an interest waiver, undoing a payment does not restore the earlier balances."""
    return kind == "cumulative" and any(is_type(t, "waiveInterest") for t in active)
