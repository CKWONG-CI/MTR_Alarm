# Journey controller

All tasks are complete.

- [x] Define journey states for pre-boarding, active tracking, waiting for refreshed estimated arrival, stopped, and completed, including the warning-issued flag.
- [x] Resolve the per-cycle station selection with [Estimate and matching](estimate-and-matching.md) and the destination-check scheduling and rescheduling rules with [Warning and completion](warning-and-completion.md) before implementing those flows.
- [x] Validate the route, request and display a suitable start-station estimate, and prevent boarding or tracking when live data is unavailable or invalid.
- [x] Start tracking only after Enter confirms boarding; initialize the inferred match without representing it as a confirmed train.
- [x] Coordinate fresh observations, matching, and display on a 30-second cadence with no more than one routine API request per cycle.
- [x] Coordinate the exceptional destination refetch separately from routine requests and continue routine refreshes while awaiting the refreshed arrival time.
- [x] On any request failure, invalid response, unavailable train data, or no match, immediately notify the passenger, cancel pending completion, stop polling, and require a new journey; never use stale data for warnings or completion.
- [x] On estimated completion, terminate the journey and stop all further polling.
- [x] Test the end-to-end journey with a controlled clock and API: pre-boarding and confirmation, cadence and request limits, warning and exceptional refetch, refreshed-time completion, and no polling after termination.
- [x] Test failures before boarding, during tracking, during the forced refetch, and while waiting; verify no automatic resume or stale-data warning/completion.

Coordinates [terminal interaction](terminal-interaction.md), [line data](line-and-station-data.md), the [API client](next-train-api-client.md), [matching](estimate-and-matching.md), and [warning and completion](warning-and-completion.md).
