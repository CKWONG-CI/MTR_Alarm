# High-Level Design: MTR Arrival Alarm

**Status:** Prototype design; detailed-design questions remain open  
**Scope:** Python terminal application for direct Tuen Ma Line (TML) journeys

## 1. Purpose and scope

The application helps a passenger avoid missing their destination by estimating the location and next station of the train they boarded. It warns the passenger when the next station is their destination and the estimated arrival at that station is **less than two minutes** away.

The application uses MTR Next Train API station-level estimates, not physical location tracking. It cannot confirm which train the passenger boarded or where the passenger actually is. Other lines, interchange journeys, graphical interfaces, accounts, saved trips, and notifications outside the terminal are out of scope.

### Change from the product requirements

The application will **not display a destination ETA throughout the journey**, consistent with [the proposal](proposal.md). It will instead display the estimated current location and next station, and warn when the next station is the destination and its estimated arrival is less than two minutes away. This warning threshold supersedes the proposal's approximately-two-minutes-or-less wording. The user also specified a forced destination refetch when the estimated arrival is 20 seconds away, followed by waiting until the newly fetched arrival time before announcing estimated arrival.

## 2. System context

```mermaid
flowchart LR
    Passenger -->|station codes and boarding confirmation| App[Terminal application]
    App -->|route, estimates, warnings and errors| Passenger
    App -->|station schedule request| API[MTR Next Train API]
    API -->|station-level estimates or error| App
```

The application runs locally and communicates with the Next Train API over HTTPS. The API accepts a line and station per request. The supplied specification shows station-level directional train lists but does not document a stable per-train identifier or inter-station journey times. A sequence value must not be treated as a confirmed train identity.

## 3. Logical modules and relationships

These are responsibilities, not a required file or class layout.

```mermaid
flowchart TD
    UI[Terminal interaction] --> Journey[Journey controller]
    Journey --> Network[Line and station data]
    Journey --> Client[Next Train API client]
    Journey --> Tracker[Estimate and matching]
    Journey --> Alert[Warning and completion]
    Tracker --> Network
    Tracker --> Client
```

| Module | Responsibility | Main relationships |
| --- | --- | --- |
| Terminal interaction | Prompt for station codes and boarding confirmation; display the route, estimates, uncertainty, warnings, and errors. | Passes user input to the journey controller and presents its results. |
| Line and station data | Maintain TML station codes, ordering, and direction information separately from generic journey logic. Validate and describe direct routes. | Used by the journey controller and estimate module. Adding another line later should not require changing the user flow. |
| Next Train API client | Request a line/station schedule with a finite timeout; validate the response before exposing usable live observations. Report network, HTTP, API, malformed-response, and unavailable-data failures. | Called as directed by the controller and estimate strategy; encapsulates API details. |
| Estimate and matching | Infer a plausible boarded train, estimated current location, next station, and next-station arrival estimate from relevant live observations. Identify ambiguity and report when it cannot produce a usable estimate. | Uses line data and validated API observations; supplies estimates and uncertainty to the controller. The matching algorithm is TBD. |
| Warning and completion | Evaluate fresh estimates for the arrival warning and destination arrival check. Ensure the warning is emitted at most once per journey. | Receives fresh estimate results from the controller; uses the forced refetch to determine the estimated completion time; never acts on stale estimates. |
| Journey controller | Coordinate validation, pre-boarding lookup, boarding confirmation, refreshes, display, and termination. Maintain journey state and enforce fail-safe behavior. | Orchestrates the other modules and stops polling after termination. |

## 4. Journey flow

1. **Input:** Prompt for start and destination codes, normalize them to uppercase, and validate both against TML data. Explain unknown, identical, or unsupported direct-journey inputs and prompt again; do not substitute a route.
2. **Before boarding:** Show the route and the next suitable train estimate at the start station. Explain that the boarded train will be inferred, not identified with certainty. If the request fails, its response is invalid, or usable live data is unavailable, explain that the journey cannot start; do not offer a timetable fallback.
3. **Boarding:** Start tracking only when the passenger presses Enter to confirm boarding. Select the best plausible match using the matching strategy, which remains open for detailed design.
4. **Tracking:** Refresh journey data every 30 seconds, with no more than one routine API request per cycle. Display the latest estimated current location and next station, the relevant arrival estimate, and the last refresh time. If multiple matches are plausible, follow the closest plausible ETA match and visibly flag uncertainty. Do not imply confirmed train identity.
5. **Warning:** On a fresh usable estimate, if the next station is the destination and its estimated arrival is less than two minutes away, print a prominent warning once for the journey.
6. **Destination arrival check:** When the estimated destination arrival is 20 seconds away, force a new API request. This is an exceptional request, separate from the limit of one routine request per 30-second cycle. Use the newly fetched matching train's estimated arrival timestamp as the estimated arrival time, and wait until that time before announcing estimated arrival and ending the journey. Continue routine refreshes while waiting, subject to the failure rules below. This does not confirm physical arrival. If the threshold is already reached when a fresh estimate is processed, perform the check immediately.
7. **Loss of live data or match:** During tracking, immediately warn the passenger and end the active session if a request fails, a response is invalid, no train data is returned, or no train can be matched to the passenger's journey. Report a missing match as no matching train available; it does not prove that operating hours have ended. Stop polling and cancel any pending completion. Any last successful estimate shown for context must be labeled stale and must not trigger a warning or completion. Do not automatically resume; the passenger must start a new journey when live data is available.

An empty result does not by itself establish that service has ended. Refer the passenger to station signage or other official MTR information when tracking stops.

## 5. Data and API boundary

- **Route:** Line, normalized start and destination codes, ordered route stations, and travel direction, derived from line-specific data.
- **Observation:** A validated API response for one requested station, including the applicable direction's available train estimates and the response's time information.
- **Journey estimate:** Estimated current location, next station, next-station arrival estimate, last refresh time, and uncertainty. These are estimates, not confirmed train identity or location.
- **Journey state:** Pre-boarding, active, waiting for the refreshed estimated destination arrival time, stopped due to unavailable data or no match, or completed; also retain whether the warning has already been issued. A stopped or completed journey does not poll.

The client uses the endpoint and request parameters demonstrated in [API_testing.py](../API_testing.py). The supplied [API specification](Next_Train_API_Spec_v1.6.pdf) documents success, special-service and data-absence responses, plus HTTP errors. In particular, a successful status alone does not ensure train data is present. Validate the response shape, status, relevant station and direction data, and usable time values before passing observations to the estimate module. Surface failures rather than fabricating estimates.

Exact field interpretation, time-zone handling, direction semantics, station ordering, and the criteria for usable train entries must be verified for TML during detailed design and implementation. The specification examples alone do not establish all of these rules.

## 6. Open questions for detailed design

The following are intentionally unresolved; they must be settled before implementing the affected behavior:

1. **Matching and location:** How are the boarded train, its current estimated location, and its next station inferred without a documented stable train identifier or inter-station journey times? What makes a candidate plausible, how is its ETA compared with others, and how is uncertainty determined?
2. **Refresh station selection:** Which station is queried in each 30-second cycle, and how does the strategy obtain enough current information to update the estimate while respecting the one-request-per-cycle limit?
3. **Arrival scheduling:** How should the 20-second check be scheduled and adjusted when routine estimates change? If the forced refetch changes the arrival time substantially, how should subsequent routine refreshes affect the pending completion time?
4. **API semantics:** What are the verified TML direction mapping, route order, time interpretation, and train-entry validity rules? How should API delay and special-service indicators affect whether data is usable?

## 7. Verification approach

- Exercise valid and invalid TML journeys, including uppercase normalization and unsupported or identical endpoints.
- Verify that an estimate is shown before boarding, Enter is required to begin tracking, and unavailable pre-boarding data prevents the journey from starting.
- With controlled API observations, verify the agreed matching strategy, ambiguity warning, 30-second refresh cadence, and one-request-per-cycle limit.
- Verify that the warning occurs once when the next station is the destination and its fresh arrival estimate is strictly less than two minutes; test the boundary at exactly two minutes.
- Verify that the destination check forces a refetch at the 20-second threshold, uses the newly fetched matching arrival timestamp, waits until that time, communicates estimated rather than physical arrival, and stops polling. Verify that the forced request is separate from the routine refresh limit.
- Exercise network, HTTP, API, invalid-response, no-train-data, and no-matching-train cases during a journey, including during the destination check or wait. Verify immediate termination, cancellation of pending completion, stale labeling if an old estimate is displayed, no warning or completion based on stale data, and no further polling.
