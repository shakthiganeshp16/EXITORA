"""One metadata snapshot, fit and horizon per request. No persisted simulations."""
from datetime import date
from decimal import Decimal
from typing import Literal

from app.models.inventory import DatasetMetadata, Product, Record
from app.repositories.inventory import InventoryRepository
from app.services.analytics import Metrics, describe
from app.services.forecast import Forecast, forecast
from app.services.optimization import Decision, Optimizer, Totals
from app.services.simulation import Aggregate, Simulation, SimulationInput, Simulator


class Listing(Record):
    sku: str
    name: str
    status: str
    recommended_date: date | None
    base_net_gain: Decimal | None
    warnings: tuple[str, ...]
    explanation: str
    simulated_date: date | None


class PortfolioView(Record):
    optimized: int
    excluded: dict[str, str]
    totals: dict[str, Totals] | None
    listings: list[Listing]


class SimulationView(Record):
    inputs: SimulationInput
    included: int
    excluded: dict[str, str]
    totals: dict[str, dict[str, Aggregate]] | None


class Dashboard(Record):
    metadata: DatasetMetadata
    estimate_label: Literal["synthetic estimate", "model estimate"]
    inventory: Metrics
    forecast: Forecast


class PortfolioDashboard(Dashboard):
    optimization: PortfolioView
    simulation: SimulationView | None


class ProductDashboard(Dashboard):
    product: Product
    optimization: Decision
    simulation: Simulation | None


class Workflow:
    def __init__(self, engine: Optimizer | Simulator):
        self.simulator = engine if isinstance(engine, Simulator) else None
        self.optimizer = engine.engine if isinstance(engine, Simulator) else engine
        self.repo: InventoryRepository = self.optimizer.repo

    def _summary(self, sku: str | None) -> Dashboard:
        meta = self.repo.metadata
        return Dashboard(metadata=meta,
                         estimate_label="synthetic estimate" if meta.synthetic else "model estimate",
                         inventory=describe(self.repo, sku),
                         forecast=forecast(self.optimizer.fit, self.optimizer.horizon, sku))

    def _compare(self, sku: str) -> tuple[Decision, Simulation | None]:
        if self.simulator:
            return self.simulator.compare_with_baseline(sku)
        return self.optimizer.decide(sku), None

    def product(self, sku: str) -> ProductDashboard:
        product = self.repo.product(sku)
        baseline, simulated = self._compare(sku)
        return ProductDashboard(**dict(self._summary(sku)), product=product,
                                optimization=baseline, simulation=simulated)

    def portfolio(self) -> PortfolioDashboard:
        decisions, simulations, listings = [], [], []
        for product in self.repo.products():
            decision, simulated = self._compare(product.sku)
            decisions.append(decision)
            if simulated:
                simulations.append(simulated)
            listings.append(Listing(
                sku=product.sku, name=product.name, status=decision.status,
                recommended_date=decision.recommended_date,
                base_net_gain=(decision.comparisons["base"].gain_vs_immediate
                               if decision.comparisons else None),
                warnings=decision.warnings, explanation=decision.explanation,
                simulated_date=simulated.recommended_date if simulated else None,
            ))
        baseline = self.optimizer.summarize(decisions)
        view = PortfolioView(optimized=baseline.optimized, excluded=baseline.excluded,
                             totals=baseline.totals, listings=listings)
        comparison = None
        if self.simulator:
            results = self.simulator.summarize(simulations)
            comparison = SimulationView(inputs=results.inputs, included=results.included,
                                        excluded=results.excluded, totals=results.totals)
        return PortfolioDashboard(**dict(self._summary(None)), optimization=view,
                                  simulation=comparison)
