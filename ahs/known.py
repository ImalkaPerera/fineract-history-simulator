"""Failures already found. By default the search steers around them so that new problems are not hidden
behind the same old ones. Run with --include-known to see them all again."""
from .model import CREDITS, is_type

# What each known failure is, and where it is tracked.
KNOWN = {
    "write-off on a cumulative loan after a payment": "FINERACT-3595",
    "interest waiver on a progressive loan": "FINERACT-3596",
    "disbursement on an overpaid or closed loan": "not yet reported",
    "charge added after a re-age": "not yet reported",
    "undo of a back-dated payment after an interest waiver (cumulative)": "not yet reported",
}


def skip(op, kind, snapshot):
    """True if this step would run into a known failure."""
    active = snapshot.active()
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


def undo_restore_exception(kind, active):
    """On cumulative loans with an interest waiver, undoing a payment does not restore the earlier balances."""
    return kind == "cumulative" and any(is_type(t, "waiveInterest") for t in active)
