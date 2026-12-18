"""Compare policies against the untouched P5 decision for the same horizon."""
from datetime import date
from decimal import Decimal, localcontext

from pydantic import Field

from app.models.inventory import Currency, Day, Record
from app.repositories.inventory import InventoryRepository
from app.services.exit_costs import Breakdown
from app.services.forecast import LEVELS
from app.services.optimization import Adjustments, Decision, Optimizer, Plan


class SimulationInput(Record):
    exit_date: Day
    horizon: int = Field(default=90, ge=1, le=180, strict=True)
    changes: Adjustments = Adjustments()


class Impact(Record):
    input: str
    reason: str
    date_in_isolation: date
    shift_days: int
    net_change: Decimal


class Outcome(Record):
    breakdown: Breakdown
    net_change: Decimal
    expense_change: Decimal
    late_units_change: Decimal
    net_vs_simulated_immediate: Decimal


class Comparison(Record):
    baseline: Breakdown
    immediate: Outcome
    recommended: Outcome
    selected: Outcome
    scenario_best_date: date


class Simulation(Record):
    dataset_id: str
    synthetic: bool
    currency: Currency
    sku: str
    reference_date: date
    inputs: SimulationInput
    status: str
    explanation: str
    policy: tuple[str, ...]
    warnings: tuple[str, ...]
    baseline_date: date | None
    recommended_date: date | None
    impacts: list[Impact]
    scenarios: dict[str, Comparison] | None = None
    closed_exposure: dict[str, Breakdown] | None = None


class Aggregate(Record):
    net_recovery: Decimal
    cash_cost: Decimal
    late_units: Decimal
    net_change: Decimal
    expense_change: Decimal
    late_units_change: Decimal


class PortfolioSimulation(Record):
    dataset_id: str
    synthetic: bool
    currency: Currency
    inputs: SimulationInput
    included: int
    excluded: dict[str, str]
    totals: dict[str, dict[str, Aggregate]] | None
    decisions: list[Simulation]


REASONS = {
    "storage": "The profile storage rate changes the cost of each day held.",
    "extra_holding": "The daily surcharge applies to non-stranded stock until exit.",
    "recovery_rate": "The retained fraction changes resale proceeds on receipts by exit.",
    "liquidation": "Liquidation changes proceeds on existing stranded and late units.",
    "exposure_multiplier": "Only additional request probabilities change, capped at one.",
}


def compare(row: Breakdown, baseline: Breakdown, now: Breakdown) -> Outcome:
    return Outcome(breakdown=row, net_change=row.net_recovery - baseline.net_recovery,
                   expense_change=row.cash_cost - baseline.cash_cost,
                   late_units_change=row.late_units - baseline.late_units,
                   net_vs_simulated_immediate=row.net_recovery - now.net_recovery)


class Simulator:
    def __init__(self, repo: InventoryRepository, inputs: SimulationInput):
        self.inputs = inputs
        self.offset = (inputs.exit_date - repo.metadata.reference_date).days
        if not 0 <= self.offset <= inputs.horizon:
            raise ValueError("exit_date must be between reference date and horizon inclusive")
        self.engine = Optimizer(repo, inputs.horizon)
        self.meta = repo.metadata

    def run(self, sku: str) -> Simulation:
        return self.compare_with_baseline(sku)[1]

    def compare_with_baseline(self, sku: str) -> tuple[Decision, Simulation]:
        with localcontext() as context:
            context.prec = 60
            original = self.engine.plan(sku)
            return original.decision, self._run(sku, original)

    def _run(self, sku: str, original: Plan) -> Simulation:
        changes = self.inputs.changes
        baseline = original.decision
        fields = changes.model_dump(exclude_defaults=True)
        plan = self.engine.plan(sku, changes) if fields else original
        decision = plan.decision
        warnings = list(dict.fromkeys((*baseline.warnings, *decision.warnings)))
        impacts = []
        info = dict(dataset_id=self.meta.dataset_id, synthetic=self.meta.synthetic,
                    sku=sku, currency=baseline.currency, reference_date=self.meta.reference_date,
                    inputs=self.inputs, policy=decision.policy, warnings=warnings, impacts=impacts,
                    baseline_date=baseline.recommended_date, recommended_date=decision.recommended_date)
        if not baseline.comparisons or not decision.comparisons:
            skipped = baseline if not baseline.comparisons else decision
            return Simulation(**info, status=skipped.status, explanation=skipped.explanation,
                              closed_exposure=decision.closed_exposure)

        for field, value in fields.items():
            single = (decision if len(fields) == 1 else
                      self.engine.plan(sku, Adjustments(**{field: value})).decision)
            if single.comparisons:
                impacts.append(Impact(
                    input=field, reason=REASONS[field], date_in_isolation=single.recommended_date,
                    shift_days=(single.recommended_date - baseline.recommended_date).days,
                    net_change=single.comparisons["base"].recommended.net_recovery
                    - baseline.comparisons["base"].recommended.net_recovery))
        scenarios = {}
        for level in LEVELS:
            reference = baseline.comparisons[level].recommended
            case = decision.comparisons[level]
            chosen = plan.paths[level][self.offset]
            scenarios[level] = Comparison(
                baseline=reference, immediate=compare(case.immediate, reference, case.immediate),
                recommended=compare(case.recommended, reference, case.immediate),
                selected=compare(chosen, reference, case.immediate),
                scenario_best_date=case.scenario_best_date)
        if scenarios["base"].selected.breakdown.late_units:
            warnings.append("Selected date leaves expected physical receipts after closure.")
        return Simulation(**info, status="estimated", scenarios=scenarios,
                          explanation=decision.explanation + " The selected date is comparison-only.")

    def portfolio(self) -> PortfolioSimulation:
        rows = [self.run(p.sku) for p in self.engine.repo.products()]
        return self.summarize(rows)

    def summarize(self, rows: list[Simulation]) -> PortfolioSimulation:
        included = [r for r in rows if r.scenarios]
        totals = {}
        with localcontext() as context:
            context.prec = 60
            if included:
                for level in LEVELS:
                    totals[level] = {}
                    for strategy in ("immediate", "recommended", "selected"):
                        outcomes = [getattr(r.scenarios[level], strategy) for r in included]
                        totals[level][strategy] = Aggregate(
                            net_recovery=sum(o.breakdown.net_recovery for o in outcomes),
                            cash_cost=sum(o.breakdown.cash_cost for o in outcomes),
                            late_units=sum(o.breakdown.late_units for o in outcomes),
                            net_change=sum(o.net_change for o in outcomes),
                            expense_change=sum(o.expense_change for o in outcomes),
                            late_units_change=sum(o.late_units_change for o in outcomes))
        return PortfolioSimulation(dataset_id=self.meta.dataset_id, synthetic=self.meta.synthetic,
                                   currency=rows[0].currency, inputs=self.inputs, decisions=rows,
                                   included=len(included), totals=totals or None,
                                   excluded={r.sku: r.status for r in rows if not r.scenarios})
