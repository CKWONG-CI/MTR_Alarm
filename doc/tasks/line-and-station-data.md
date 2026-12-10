# Line and station data

All tasks are complete. Keep line-specific information separate from generic journey logic.

- [x] Verify TML station codes, station order, and UP/DOWN direction semantics against the API specification and any authoritative TML reference needed to resolve gaps.
- [x] Define TML station data and direction mappings using the verified values.
- [x] Normalize station codes to uppercase and validate that each code belongs to TML.
- [x] Build a direct route containing the line, endpoints, ordered stations, and direction; reject identical endpoints and unsupported journeys without substitution.
- [x] Test normalization, unknown and identical endpoints, and routes in both directions, including terminal stations.

Depends on the verified API semantics used by [Next Train API client](next-train-api-client.md).
