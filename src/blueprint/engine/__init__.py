"""The deterministic core: validation, simulation and analysis of specifications."""

from blueprint.engine.diff import SpecDiff, diff_specs
from blueprint.engine.export import to_mermaid
from blueprint.engine.scenarios import ScenarioSuite, generate_scenarios
from blueprint.engine.simulation import (
    SimulationInputError,
    SimulationResult,
    Step,
    available_events,
    simulate,
)
from blueprint.engine.validation import Issue, ValidationReport, validate_document, validate_spec

__all__ = [
    "Issue",
    "ScenarioSuite",
    "SimulationInputError",
    "SimulationResult",
    "SpecDiff",
    "Step",
    "ValidationReport",
    "available_events",
    "diff_specs",
    "generate_scenarios",
    "simulate",
    "to_mermaid",
    "validate_document",
    "validate_spec",
]
