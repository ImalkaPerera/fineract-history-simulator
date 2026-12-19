"""One-time setup on a test tenant: GL accounts, charges and the three loan products under test."""
import json
import uuid

from .client import LOCALE

# Short GL account names used in rules and reports, grouped by GL account type
# (1 asset, 2 liability, 4 income, 5 expense).
GL_ACCOUNTS = {
    1: ["cash", "loan_portfolio", "interest_receivable", "fee_receivable", "penalty_receivable", "suspense"],
    2: ["overpayment"],
    4: ["interest_income", "fee_income", "penalty_income", "recovery_income",
        "goodwill_interest_income", "goodwill_fee_income", "goodwill_penalty_income",
        "chargeoff_interest_income", "chargeoff_fee_income", "chargeoff_penalty_income"],
    5: ["writeoff_expense", "goodwill_expense", "chargeoff_expense", "chargeoff_fraud_expense"],
}

# Progressive loans allocate payments in this order.
ALLOCATION_ORDER = [
    "PAST_DUE_PENALTY", "PAST_DUE_FEE", "PAST_DUE_PRINCIPAL", "PAST_DUE_INTEREST",
    "DUE_PENALTY", "DUE_FEE", "DUE_PRINCIPAL", "DUE_INTEREST",
    "IN_ADVANCE_PENALTY", "IN_ADVANCE_FEE", "IN_ADVANCE_PRINCIPAL", "IN_ADVANCE_INTEREST",
]

# The loan kinds a history can run on.
KINDS = ("cumulative", "progressive", "progressive_recalc")


def _unique(prefix):
    return prefix + uuid.uuid4().hex[:8]


def _product(kind, gl):
    """Loan product request: 1000 principal, 4 monthly repayments, 2% a month, 30/360, multi-disbursement,
    periodic accrual accounting. Progressive products use advanced payment allocation."""
    progressive = kind != "cumulative"
    body = dict(
        LOCALE,
        name=_unique(kind[:4]), shortName=uuid.uuid4().hex[:4], currencyCode="USD", digitsAfterDecimal=2, inMultiplesOf=0,
        principal=1000, minPrincipal=1, maxPrincipal=100000, numberOfRepayments=4, repaymentEvery=1, repaymentFrequencyType=2,
        interestRatePerPeriod=2, interestRateFrequencyType=2, amortizationType=1, interestType=0, interestCalculationPeriodType=0,
        daysInYearType=360, daysInMonthType=30, isInterestRecalculationEnabled=False,
        multiDisburseLoan=True, maxTrancheCount=10, outstandingLoanBalance=100000, disallowExpectedDisbursements=True,
        allowApprovedDisbursedAmountsOverApplied=True, overAppliedCalculationType="percentage", overAppliedNumber=100,
        loanScheduleType="PROGRESSIVE" if progressive else "CUMULATIVE",
        transactionProcessingStrategyCode="advanced-payment-allocation-strategy" if progressive else "mifos-standard-strategy",
        accountingRule=3,  # accrual (periodic)
        fundSourceAccountId=gl["cash"], loanPortfolioAccountId=gl["loan_portfolio"], transfersInSuspenseAccountId=gl["suspense"],
        interestOnLoanAccountId=gl["interest_income"], incomeFromFeeAccountId=gl["fee_income"],
        incomeFromPenaltyAccountId=gl["penalty_income"], incomeFromRecoveryAccountId=gl["recovery_income"],
        writeOffAccountId=gl["writeoff_expense"], overpaymentLiabilityAccountId=gl["overpayment"],
        receivableInterestAccountId=gl["interest_receivable"], receivableFeeAccountId=gl["fee_receivable"],
        receivablePenaltyAccountId=gl["penalty_receivable"],
        goodwillCreditAccountId=gl["goodwill_expense"], chargeOffExpenseAccountId=gl["chargeoff_expense"],
        chargeOffFraudExpenseAccountId=gl["chargeoff_fraud_expense"],
        incomeFromGoodwillCreditInterestAccountId=gl["goodwill_interest_income"],
        incomeFromGoodwillCreditFeesAccountId=gl["goodwill_fee_income"],
        incomeFromGoodwillCreditPenaltyAccountId=gl["goodwill_penalty_income"],
        incomeFromChargeOffInterestAccountId=gl["chargeoff_interest_income"],
        incomeFromChargeOffFeesAccountId=gl["chargeoff_fee_income"],
        incomeFromChargeOffPenaltyAccountId=gl["chargeoff_penalty_income"],
    )
    if progressive:
        body["loanScheduleProcessingType"] = "HORIZONTAL"
        body["paymentAllocation"] = [{
            "transactionType": "DEFAULT", "futureInstallmentAllocationRule": "NEXT_INSTALLMENT",
            "paymentAllocationOrder": [{"paymentAllocationRule": r, "order": i + 1} for i, r in enumerate(ALLOCATION_ORDER)],
        }]
    if kind == "progressive_recalc":
        body.update(isInterestRecalculationEnabled=True, interestRecalculationCompoundingMethod=0, rescheduleStrategyMethod=4,
                    recalculationRestFrequencyType=2, recalculationRestFrequencyInterval=1, preClosureInterestCalculationStrategy=1)
    return body


def create(fineract):
    """Create everything a run needs and return it as a plain dict (it can be cached as JSON)."""
    fineract.ok("PUT", "/configurations/name/enable-business-date", {"enabled": True})
    fineract.set_business_date("2026-03-01")
    gl = {}
    for gl_type, names in GL_ACCOUNTS.items():
        for name in names:
            gl[name] = fineract.ok("POST", "/glaccounts", {
                "name": _unique(name[:20] + "-"), "glCode": uuid.uuid4().hex[:10],
                "manualEntriesAllowed": True, "type": gl_type, "usage": 1})["resourceId"]
    charge = dict(LOCALE, currencyCode="USD", chargeAppliesTo=1, chargeTimeType=2, chargeCalculationType=1,
                  chargePaymentMode=0, active=True, monthDayFormat="dd MMM")
    fee = fineract.ok("POST", "/charges", dict(charge, name=_unique("fee"), amount=10, penalty=False))["resourceId"]
    penalty = fineract.ok("POST", "/charges", dict(charge, name=_unique("pen"), amount=7, penalty=True))["resourceId"]
    products = {}
    for kind in KINDS:
        body = _product(kind, gl)
        products[kind] = {"id": fineract.ok("POST", "/loanproducts", body)["resourceId"], "request": body}
    return {"gl": gl, "fee_charge": fee, "penalty_charge": penalty, "products": products}


def still_exists(fineract, env):
    """False if the database was reset since the setup was saved. Ids are reused in a new database, so compare
    the products' unique names too."""
    for product in env["products"].values():
        status, found = fineract.request("GET", f"/loanproducts/{product['id']}")
        if status == 404:
            return False
        if status >= 300:  # wrong password, server starting, ...: says nothing about the setup
            raise RuntimeError(f"could not check the saved setup: GET /loanproducts/{product['id']} -> {status}")
        if found.get("name") != product["request"]["name"]:
            return False
    return True


def load_or_create(fineract, cache_file):
    """Reuse the setup from an earlier run if this server still has it, or create it."""
    try:
        with open(cache_file) as f:
            env = json.load(f)
        if still_exists(fineract, env):
            return env
        print(f"{cache_file} is from another database, creating a new setup")
    except FileNotFoundError:
        pass
    env = create(fineract)
    with open(cache_file, "w") as f:
        json.dump(env, f, indent=1)
    return env
