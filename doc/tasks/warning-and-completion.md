# Warning and completion

All tasks are complete. Use only fresh, usable journey estimates.

- [x] Resolve and document scheduling of the 20-second destination refetch, including changes to the estimate, the pending completion time, and routine-refresh interactions; agree the behavior with [Journey controller](journey-controller.md).
- [x] Emit a prominent warning once per journey when the next station is the destination and its estimated arrival is strictly less than two minutes away.
- [x] Schedule an exceptional destination refetch when the estimated arrival is 20 seconds away; request it immediately if that threshold has already been reached.
- [x] Match the newly fetched observation and schedule estimated completion for its arrival timestamp; continue routine refreshes while waiting according to the agreed scheduling rules.
- [x] Cancel pending completion on unavailable data, an invalid response, or no match; never warn or complete from a stale estimate.
- [x] Announce estimated arrival, not confirmed physical arrival, and signal the controller to end the journey and stop polling.
- [x] Test exactly two minutes versus less than two minutes, warning once, the 20-second boundary and already-passed threshold, changed refetch times, and completion only at the refreshed timestamp.
- [x] Test failure and no match during the refetch or wait, including cancellation and absence of any later completion message.

Depends on fresh results from [Estimate and matching](estimate-and-matching.md) and scheduling coordinated by [Journey controller](journey-controller.md).
