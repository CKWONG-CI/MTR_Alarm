# Next Train API client

All tasks are complete.

- [x] Verify the endpoint parameters, TML direction mapping, response status and alert behavior, train fields, timestamp format and time zone, and whether a stable train identifier is documented against the API specification and demo.
- [x] Decide and document which delays, special-service responses, missing fields, and train entries are usable, based on the verified API semantics.
- [x] Define a validated station observation containing response time and usable train estimates for the requested station and direction.
- [x] Request the line/station schedule with a finite timeout and expose network and HTTP failures explicitly.
- [x] Validate API status, response shape, requested station, direction, train entries, and timestamps; distinguish unavailable data from an explicit out-of-service condition.
- [x] Test valid observations and network, timeout, HTTP, API, malformed-response, unusable-time, and empty-data failures, including applicable special-service cases.

The client must not fabricate estimates or infer that service has ended from an empty response.
