"""Select one base-case date per active listing and stress-test that decision."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext

from app.models.inventory import Currency, Record
from app.repositories.inventory import InventoryRepository
from app.services.exit_costs import Breakdown, Charges, ZERO, best, evaluate
from app.services.forecast import LEVELS, Support, forecast
from app.services.hazards import Fit


class Comparison(Record):
    immediate: Breakdown
    recommended: Breakdown
    delayed: Breakdown
    scenario_best_date: date
    gain_vs_immediate: Decimal
    gain_vs_delayed: Decimal
    cash_saving_vs_immediate: Decimal


class Decision(Record):
    sku: str
    currency: Currency
    reference_date: date
    proposed_end: date
    horizon: int
    status: str
    explanation: str
    evidence: Support
    warnings: tuple[str, ...]
    policy: tuple[str, ...] = (
        "Existing non-stranded stock is held unchanged through exit. Its terminal value is excluded.",
        "Receipts by exit realize condition-weighted resale. Later units and existing stranded stock use removal with liquidation or supplied disposal.",
        "Net recovery is conditional on these routes. Acquisition exposure is not a cash expense.",
    )
    recommended_date: date | None = None
    resale_source: str | None = None
    resale_per_unit: Decimal | None = None
    comparisons: dict[str, Comparison] | None = None
    closed_exposure: dict[str, Breakdown] | None = None


class Totals(Record):
    immediate_net: Decimal
    recommended_net: Decimal
    delayed_net: Decimal
    net_gain: Decimal
    cash_saving: Decimal
    late_units: Decimal


class Portfolio(Record):
    dataset_id: str
    currency: Currency
    reference_date: date
    horizon: int
    optimized: int
    excluded: dict[str, str]
    totals: dict[str, Totals] | None
    decisions: list[Decision]


class Optimizer:
    def __init__(self, repo: InventoryRepository, horizon: int = 90, charges: Charges = Charges()):
        self.repo = repo
        self.day = repo.metadata.reference_date
        if not 1 <= horizon <= min(180, (date.max - self.day).days):
            raise ValueError("expected 1 to 180 representable future days")
        self.fit = Fit(repo, self.day)
        self.horizon = horizon
        self.charges = charges
        self.conditions = defaultdict(Counter)
        for p in repo.products():
            for r in repo.returns(p.sku):
                if r.received and r.received <= self.day and r.condition:
                    for key in self.fit.keys[p.sku]:
                        self.conditions[key][r.condition] += r.quantity

    def decide(self, sku: str) -> Decision:
        with localcontext() as ctx:
            ctx.prec = 60
            return self._decide(sku)

    def _decide(self, sku: str) -> Decision:
        product = self.repo.product(sku)
        cost = self.repo.cost(sku)
        observations = self.repo.snapshots(sku)
        projection = forecast(self.fit, self.horizon, sku)
        support = projection.evidence[sku]
        closed = product.listing_status == "closed"
        warnings = []
        common = dict(sku=sku, currency=product.currency, reference_date=self.day,
                      proposed_end=product.proposed_end, horizon=self.horizon,
                      evidence=support, warnings=warnings)

        def skip(reason: str) -> Decision:
            return Decision(**common, status="unavailable", explanation=reason)

        for name, pool in (("request", support.requests), ("receipt", support.receipts)):
            if pool.source != "sku" or pool.quality != "moderate":
                warnings.append(f"{name} evidence {pool.source} ({pool.quality})")
        if self.charges.disposal is None:
            warnings.append("Disposal rate missing. Only removal with liquidation evaluated.")
        if self.charges.extra_holding is None:
            warnings.append("Holding includes storage only.")
        if product.listing_status == "paused":
            return skip("Paused listing needs a reactivation decision.")
        if cost is None or not observations:
            return skip("Missing cost profile or inventory snapshot.")
        stock = observations[-1]
        if stock.reserved is None and not closed:
            return skip("Reserved stock is untracked.")
        if stock.snapshot_date < self.day:
            warnings.append(f"Stock last observed on {stock.snapshot_date}.")
        if stock.stranded:
            warnings.append("Existing stranded units handled immediately.")
        if projection.status != "estimated":
            return skip("Insufficient evidence for physical receipts.")

        resale = ZERO
        if not closed and projection.scenarios["high"].total_receipts.expected:
            for key in self.fit.keys[sku]:
                mix = self.conditions[key]
                if mix.total() >= 10:
                    resale = sum(getattr(cost, "resale_" + k) * n for k, n in mix.items()) / mix.total()
                    common.update(resale_source=key[0], resale_per_unit=resale)
                    if key[0] != "sku":
                        warnings.append(f"Resale condition mix pooled at {key[0]} level.")
                    break
            else:
                return skip("Fewer than ten received units with known condition.")

        paths = {level: evaluate(self.day, stock, cost, product.acquisition_cost, resale,
                                 projection.pending_receipts, scenario.new_receipts,
                                 self.charges, closed=closed)
                 for level, scenario in projection.scenarios.items()}
        if closed:
            return Decision(**common, status="closed", explanation="Already closed. No new closure fee.",
                            closed_exposure={k: rows[0] for k, rows in paths.items()})

        choice = best(paths["base"])
        offset = (choice.exit_date - self.day).days
        comparisons = {}
        for level, rows in paths.items():
            now, selected, delayed = rows[0], rows[offset], rows[-1]
            comparisons[level] = Comparison(
                immediate=now, recommended=selected, delayed=delayed,
                scenario_best_date=best(rows).exit_date,
                gain_vs_immediate=selected.net_recovery - now.net_recovery,
                gain_vs_delayed=selected.net_recovery - delayed.net_recovery,
                cash_saving_vs_immediate=now.cash_cost - selected.cash_cost)
        if any(c.scenario_best_date != choice.exit_date for c in comparisons.values()):
            warnings.append("Best date changes across scenarios.")
        if offset == self.horizon:
            warnings.append("Optimum is at the search boundary.")
        if choice.late_units:
            warnings.append("Expected receipts remain after closure.")
        if offset:
            gain = comparisons["base"].gain_vs_immediate
            reason = (f"Wait {offset} days. The best modeled recovery after handling and holding "
                      f"improves net by {gain:.2f} {product.currency} versus immediate exit.")
        else:
            reason = "Exit now. No tested delay improves base net recovery."
        return Decision(**common, status="recommended", recommended_date=choice.exit_date,
                        explanation=reason, comparisons=comparisons)

    def portfolio(self) -> Portfolio:
        decisions = [self.decide(p.sku) for p in self.repo.products()]
        included = [d for d in decisions if d.comparisons]
        totals = {}
        with localcontext() as ctx:
            ctx.prec = 60
            for level in LEVELS:
                rows = [d.comparisons[level] for d in included]
                totals[level] = Totals(
                    immediate_net=sum(r.immediate.net_recovery for r in rows),
                    recommended_net=sum(r.recommended.net_recovery for r in rows),
                    delayed_net=sum(r.delayed.net_recovery for r in rows),
                    net_gain=sum(r.gain_vs_immediate for r in rows),
                    cash_saving=sum(r.cash_saving_vs_immediate for r in rows),
                    late_units=sum(r.recommended.late_units for r in rows))
        return Portfolio(dataset_id=self.fit.dataset_id, currency=decisions[0].currency,
                         reference_date=self.day, horizon=self.horizon, optimized=len(included),
                         excluded={d.sku: d.status for d in decisions if not d.comparisons},
                         totals=totals if included else None, decisions=decisions)
