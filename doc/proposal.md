# Product Requirements Document: MTR Arrival Alarm (Terminal Prototype)

**Status:** Prototype proposal  
**Date:** 2026-12-10

## 1. Product summary

A simple Python terminal application that helps a passenger on the Tuen Ma Line (TML) avoid missing their destination. The passenger enters their starting and destination station codes, confirms when they board, and receives a prominent terminal warning about two minutes before the estimated destination arrival.

The prototype estimates which train the passenger boarded by comparing the Next Train API's station arrival estimates. It does not locate the passenger or train directly. Because the API data shown in the demo is station-level schedule information and does not show a stable identifier for an individual train, the selected train and arrival time are estimates.

## 2. Goals and non-goals

### Goals

- Provide a minimal, interactive command-line experience in Python.
- Support direct journeys on TML only.
- Use the passenger's boarding confirmation and API arrival estimates to estimate progress toward the destination.
- Refresh the application's view of the journey every 30 seconds.
- Warn the passenger when the estimated destination arrival is about two minutes away.
- Keep the design extensible so other MTR lines can be added later without changing the user flow.

### Non-goals for this prototype

- Supporting other MTR lines or interchange journeys.
- GPS, mobile-device location, or other physical train tracking.
- Guaranteeing that an estimated train is the train the passenger boarded.
- A graphical interface, accounts, saved trips, or notifications outside the terminal.

## 3. Target user and primary scenario

**Target user:** A passenger who can run a Python program in a terminal and knows the TML station codes for their journey.

**Primary scenario:** The passenger enters a start and destination station code, waits for the next suitable train, boards it, confirms boarding in the terminal, and keeps the application running until the estimated arrival warning and journey completion.

## 4. User experience

1. The application asks for the starting and destination station codes.
2. It validates that the codes are valid TML stations and that the destination is ahead on a direct TML journey. It explains invalid input and asks again.
3. It displays the selected route and the next suitable train estimate for the starting station.
4. The passenger boards and presses **Enter** to confirm. The application treats the best matching train estimate as the train boarded.
5. While the journey is active, the application refreshes journey estimates every 30 seconds and displays the estimated current location, next station, and that station's estimated arrival time. It does not display a destination ETA throughout the journey.
6. If the API is unavailable or returns no usable live train data during an active journey, the application warns the passenger immediately, stops tracking, and ends the session. It must not continue using an old estimate to trigger an arrival warning or completion message.
7. If the estimates could match more than one train, the application follows the closest plausible match and clearly warns that the tracking estimate is uncertain.
8. When the destination arrival estimate reaches approximately two minutes, the application prints a prominent text warning to prepare to get off.
9. When the API-based estimate indicates that the train has reached the destination, the application announces the estimated arrival and ends the journey.

The application must distinguish an **estimated arrival** from a confirmed physical arrival. Completion means the estimate says the train has arrived; the prototype cannot verify that the passenger or train has actually arrived.

If no usable live train data is available before a journey starts, the application explains that it cannot start a live-tracked journey and does not offer a timetable-based fallback.

## 5. Functional requirements

### FR-1: Journey input

- Accept a starting station code and destination station code.
- Normalize station codes to uppercase, consistent with the supplied demo.
- Reject unknown stations, identical start and destination stations, and journeys that are not supported as direct TML trips.
- Do not silently substitute a station or route.

### FR-2: Boarding confirmation

- Show the passenger the next suitable train estimate at the start station before boarding.
- Begin journey tracking only after the passenger presses Enter to confirm they are on board.
- Explain that the selected train is inferred from estimates and may not be identified exactly.

### FR-3: Estimate-based train matching

- Use the API's arrival estimates at relevant stations to maintain the best plausible match for the boarded train.
- Account for the possibility that multiple trains may be between the start and destination stations; do not assume that the first train listed at each station is always the boarded train.
- When more than one match is plausible, follow the closest ETA match and show an uncertainty warning rather than claiming exact live tracking.
- Do not present an unsupported match as a confirmed train identity.

### FR-4: Refresh and display

- Refresh the application's journey data every 30 seconds while a journey is active.
- The MTR API data is expected to update every 10 seconds, as specified for this prototype; the application does not need to request it every 10 seconds.
- Display the most recent estimated current location, next station, and next-station arrival time, along with when the estimate was last refreshed. Do not display a destination ETA throughout the journey.
- Before a journey starts, if an API request fails, the response is invalid, or no usable live train data is available, show that live data is unavailable and do not start the journey.
- During an active journey, if an API request fails, the response is invalid, or no usable live train data is returned, immediately warn the passenger that tracking has stopped. End the active session and stop polling.
- The last successful estimate may be shown for context only if it is clearly marked **stale**. Never use it to trigger the two-minute warning or estimated-arrival completion.
- Do not automatically resume a stopped journey or claim a timetable-based fallback. The passenger must start a new journey when live data is available.

### FR-5: Arrival warning and completion

- Print a clear, prominent text warning when the estimated time to destination is approximately two minutes or less.
- Print the warning once per journey when the estimate first reaches the threshold.
- End the active journey when the API-based estimate indicates arrival at the destination, and print a completion message.
- Do not continue polling after the journey has ended.

## 6. API and data requirements

The supplied `API_testing.py` demonstrates a request to the MTR Next Train API endpoint:

`https://rt.data.gov.hk/v1/transport/mtr/getSchedule.php`

The demo sends a line code, station code, and language, and reads a response containing a status, current time, message, and station data. It also demonstrates train fields including sequence, destination, estimated time, and platform. The prototype should reuse this API and validate responses before using them.

Before implementation, verify the exact TML station codes, response fields, time formats, station-direction semantics, and error/alert behavior against `Next_Train_API_Spec_v1.6.pdf`. In particular, verify whether the API exposes any stable per-train identifier; the demo does not show one. Matching across stations must be treated as an estimate unless the specification confirms a reliable identifier.

## 7. Non-functional requirements

- **Simplicity:** Keep interaction and setup suitable for a small terminal prototype.
- **Clarity:** Use plain-language prompts, warnings, and errors; distinguish estimated information from confirmed facts.
- **Reliability:** Apply a finite request timeout, handle network/API errors visibly, and avoid using malformed or stale data as if it were current.
- **Fail-safe behavior:** Never represent unavailable live data as a current estimate. Stop the active journey on loss of usable data and prevent a new journey from starting without it.
- **Extensibility:** Keep TML station/line-specific data separate from journey and alert behavior so that further lines can be added later.
- **Polling:** During an active trip, the application makes no more than one routine API refresh per 30-second cycle.

## 8. Acceptance criteria

1. A user can enter valid TML start and destination codes and see the requested direct journey.
2. Invalid or unsupported station codes are explained and do not start a journey.
3. Estimates are shown before boarding, and pressing Enter is required to start tracking.
4. During a journey, the application refreshes on a 30-second cadence and shows the latest successful estimated current location, next station, and next-station arrival time, with the last refresh time. It does not display a destination ETA throughout the journey.
5. When multiple trains could match, the application uses the closest plausible ETA match and communicates uncertainty.
6. A visible text warning is produced at the approximately two-minute destination threshold, no more than once for the trip.
7. The journey ends when the API-based estimate indicates arrival; the terminal says that this is estimated arrival, not a physical-location confirmation.
8. If live data is unavailable before journey start, the application explains the issue and does not start a journey or substitute a timetable estimate.
9. If live data becomes unavailable during a journey, the application warns the passenger, labels any displayed last estimate as stale, ends tracking, and makes no further arrival or completion claim.
10. API/network errors are visible, and the application does not present fabricated estimates.

## 9. Risks and limitations

- Station arrival estimates are not equivalent to tracking the passenger's physical location.
- Without a stable train identifier or another reliable correlation field, estimates at different stations may not identify the same train, particularly when multiple trains are in transit.
- API delays, service disruption, or missing estimates can make the two-minute warning late, early, or unavailable.
- A 30-second application refresh can miss changes between refreshes; this is the requested prototype cadence.
- If live data disappears during a trip, the application stops tracking and cannot provide further destination warnings. The passenger should use station signage or other official MTR information.
- An empty or unavailable API result does not by itself prove that service has ended. The application should report that live data is unavailable unless the API explicitly identifies an out-of-service condition.

## 10. References

- `doc/Next_Train_API_Spec_v1.6.pdf` — supplied API reference; verify exact response and station details before implementation.
- `API_testing.py` — supplied example of requesting and reading Next Train API data.
