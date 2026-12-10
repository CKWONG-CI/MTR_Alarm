# Module progress

Mark a module complete only when every task in its checklist is complete and its relevant tests pass.

- [x] [Line and station data](line-and-station-data.md)
- [x] [Next Train API client](next-train-api-client.md)
- [x] [Estimate and matching](estimate-and-matching.md)
- [x] [Warning and completion](warning-and-completion.md)
- [x] [Terminal interaction](terminal-interaction.md)
- [x] [Journey controller](journey-controller.md)

Verified: 141 pytest tests pass (unit plus controlled-clock integration), mypy strict, ruff check and ruff format are clean. Not covered by automated tests: the live API (only smoke-checked manually) and a real-time run on a train. The matching heuristics are documented in [detailed-design.md](../detailed-design.md) and remain tunable assumptions.

The high-level design left matching, request-station selection, arrival scheduling, and API semantics open; they are resolved in `doc/detailed-design.md`. The design's strict less-than-two-minute warning and exceptional 20-second refetch take precedence over the proposal where they differ.
