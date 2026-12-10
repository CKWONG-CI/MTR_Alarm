# Terminal interaction

All tasks are complete.

- [x] Prompt for start and destination station codes; display validation errors and prompt again for invalid or unsupported journeys.
- [x] Show the selected route and next suitable start-station train estimate before boarding, explaining that train selection is inferred.
- [x] Require Enter as boarding confirmation before requesting the controller to start tracking.
- [x] Display the estimated current location, next station, next-station arrival time, and last refresh time; do not display a destination ETA throughout the journey.
- [x] Display uncertainty, the arrival warning, and estimated-arrival completion in plain language without claiming confirmed train identity or physical arrival.
- [x] Display pre-boarding unavailability and active tracking failures; label any previous estimate shown as stale and refer the passenger to official MTR information when tracking stops.
- [x] Test prompts and retry behavior, required boarding confirmation, estimate display, uncertainty, warnings, completion, and unavailable-data messages using controlled input and output.

Uses route validation and journey outcomes from the other modules.
