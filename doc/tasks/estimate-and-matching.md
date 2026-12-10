# Estimate and matching

All tasks are complete. The matching strategy (in `doc/detailed-design.md`) is a heuristic with tunable thresholds, not a confirmed train-tracking method; with headways shorter than the maximum hop time it frequently reports uncertainty.

- [x] Specify how boarding-time observations produce an initial candidate, how candidates remain plausible across stations and refreshes, how ETA proximity is compared, and when multiple matches are uncertain or no match is usable; account for the lack of documented train identifiers and inter-station journey times.
- [x] Specify how current location and next station are inferred, including how the next station advances without claiming physical location.
- [x] Specify which station to request each cycle and how sufficient information is obtained with at most one routine API request per 30-second cycle; resolve this together with [Journey controller](journey-controller.md).
- [x] Implement initial selection from validated observations after boarding confirmation, using the agreed plausibility rules.
- [x] Implement refreshed candidate matching and next-station/location estimates, returning the closest plausible match, uncertainty, or an explicit no-match result.
- [x] Test multiple plausible trains, a non-first matching entry, uncertainty, station progression, and no plausible match using controlled observations.

Depends on verified [line data](line-and-station-data.md) and [API observations](next-train-api-client.md). Do not use a sequence number as a confirmed train identity.
