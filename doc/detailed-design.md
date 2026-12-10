# Detailed design decisions: MTR Arrival Alarm

Resolves the open questions in [high-level-design.md](high-level-design.md) section 6. Facts are labelled
**Verified** (with source) or **Assumption**. Where this document differs from the proposal, the
high-level design takes precedence (strictly under two minutes; 20-second refetch).

## 1. API and line facts

| Topic | Decision | Status and source |
| --- | --- | --- |
| Endpoint and parameters | `GET https://rt.data.gov.hk/v1/transport/mtr/getSchedule.php?line=TML&sta=<CODE>&lang=EN`. `lang` is optional (`EN`/`TC`). | Verified: spec v1.6 p.4 and p.7; `API_testing.py` |
| TML stations and order | 27 stations, Wu Kai Sha (WKS) to Tuen Mun (TUM): WKS MOS HEO TSH SHM CIO STW CKT TAW HIK DIH KAT SUW TKW HOM HUH ETS AUS NAC MEF TWW KSR YUL LOP TIS SIH TUM. | Verified: spec p.4-5 (codes); MTR open data `mtr_lines_and_stations.csv` (order, sequence 1-27) |
| Direction | `UP` = towards TUM, `DOWN` = towards WKS. Terminals list one direction only (WKS: `UP`; TUM: `DOWN`). | Verified against the live API on 2026-12-10 (UP trains show `dest` TUM, DOWN show WKS). The spec itself does not define UP/DOWN for TML; the spec's TKL example is consistent with "UP = towards the last station in the spec table" |
| Response | `status` 1 with `data["TML-XXX"]` holding `curr_time`, `sys_time`, and `UP`/`DOWN` lists of `{seq, dest, plat, time, ttnt, valid, source}`. | Verified: spec p.7-9 and live responses |
| Time | `YYYY-MM-DD HH:MM:SS`, no zone; treated as Hong Kong time (UTC+8). Only differences between API times are used, so a local clock offset cannot distort remaining time. | Assumption (HKT) supported by live `curr_time` matching local Hong Kong time |
| Alerts | `status` 0 with `message` (and `url` for special service). Also used for "station is suspended". This is the only explicit out-of-service signal; the spec defines no flag. | Verified: spec p.8-9 |
| Data absence | `status` 1, `isdelay` `Y`, times `"-"`, no train lists. | Verified: spec p.8 |
| Train identifier | **None documented.** `seq` is only the list position at a station; `source` is `-` in all examples. | Verified: spec p.7-9. Hence `seq` is never used as identity |
| Inter-station times | Not documented; none are invented. | Verified absence |
| Request limits | HTTP 200, 429, 500 are documented. The app makes at most one routine request per 30 s. | Spec p.7; requirements |

### Usable data rules (client)

- Not HTTP 200, a network error or a timeout: explicit error (`HttpError`, `NetworkError`, `RequestTimeoutError`).
- `status` 0: `ServiceAlertError` (explicit alert/suspension). Any other status or non-JSON/shape: `MalformedResponseError`.
- Requested `TML-<station>` missing, station `curr_time` malformed, or direction value not a list: `MalformedResponseError`.
- `isdelay` `Y`, `curr_time` `"-"`, missing/empty direction list, or no usable entry: `DataUnavailableError`. **Assumption:** `isdelay` `Y` is treated as unavailable because the spec only shows it alongside absent data; this is fail-safe. An empty list never means "service ended".
- A train entry is usable only if `valid` is `Y`, `time` parses and is not before `curr_time`, and `dest` is present. Other entries are dropped individually. Entries are sorted by arrival time (not by `seq`).
- Remaining time is measured from `reference_time`, the later of `curr_time` and `sys_time` (live responses show `sys_time` up to about 8 s after `curr_time`), so remaining time is never overstated.

## 2. Plausible and suitable trains

A train entry is **suitable** if its destination code reaches or passes the passenger's destination in the direction of travel (a train terminating before the destination is ignored). Both the pre-boarding estimate and all matching use suitable entries only.

## 3. Matching and location (no identity, no travel times)

State: `last` = (station index, estimated arrival) where the inferred train was last placed; `matched` = (index, arrival) at the station currently being followed. Parameters (`MatchingConfig`): tolerance 90 s; sanity bounds on arrival at the next station of 60 s to 480 s after its arrival at the previous one. The bounds only exclude implausible entries and are **assumptions**, not estimates of travel time.

1. **Initial selection (after Enter).** One fresh request at the start station. The pre-boarding estimate `P` is the arrival of the next suitable train that was displayed.
   - Entries within 90 s of `P`: take the closest; flag uncertain if more than one is within 90 s.
   - Otherwise, if `P` is already in the past, the displayed train has arrived and left the list: anchor on `P`, not uncertain.
   - Otherwise take the earliest entry arriving within 90 s of now, flagged uncertain. If none, **no match**.
2. **Next-station advance.** Following the anchor at station *k* with arrival *a*, the next request is for station *k+1*. Candidates are suitable entries arriving between *a* + 60 s and *a* + 480 s. The earliest is followed (this excludes a train ahead that is merely close behind *a*). More than one candidate flags uncertainty, because a train ahead or behind cannot be excluded. No candidate: **no match**.
3. **Refresh at the same station.** Request the same station and take the suitable entry closest to the previous ETA within 90 s. Two entries within 90 s flag uncertainty; the uncertainty of the hop's selection is retained for the rest of that hop. None: **no match**.
4. **Progression.** When the followed arrival has passed on the (API-relative) clock, the train is considered to have reached that station and the next routine request goes to the following station. Location is only ever shown as "between *previous* and *next* station"; physical position and identity are never claimed.
5. **Destination.** Once the destination is the next station its arrival time is not displayed; only the warning and completion messages use it.

Known limits: the first entry is never assumed; but with no identifier, a train ahead whose arrival at the next station falls inside the candidate window can be followed by mistake. This is why advancing with several candidates is flagged as uncertain. Short headways relative to the 480 s bound make the flag common. Tracking stops (fail-safe) rather than guessing when nothing is plausible.

## 4. Which station is requested each cycle

The cycle's single routine request is for the station the tracker is following (the inferred train's next station; its following station once the followed arrival has passed). The start station is requested once before boarding and once after Enter. This gives one arrival estimate per cycle for the train's next station, which is sufficient for progression and the destination checks. The request is never made for the destination earlier than the train's next station is the destination.

### Worked example (TAW to HIK, UP; times are seconds after 16:00:00)

| Local time | Request | Observation | Result |
| --- | --- | --- | --- |
| 0 | TAW (pre-boarding) | arrivals 180, 550 | shows next train at 16:03:00 |
| 170 | TAW (after Enter) | 180, 550 | within 90 s of 180: boarded train inferred, anchor 180 |
| 200 | HIK (routine) | 330, 700 | window 240-660: only 330; estimate 130 s remaining, destination; refetch planned for 310 |
| 230 | HIK | 330, 700 | 100 s remaining: **warning** (once) |
| 260, 290 | HIK | 330, 700 | refetch still planned for 310 |
| 310 | HIK (exceptional) | 330 | completion scheduled for 330 |
| 320 | HIK (routine, still one per 30 s cycle) | 330 | completion stays 330 |
| 330 | none | | "Estimated arrival", polling stops |

If the refetch returns 355 instead, completion moves to 355; routine requests at 320 and 350 continue and each updates the pending time.

## 5. Warning, refetch and completion scheduling

All times below are on the local (injectable) clock: `arrival_local = received_at + (arrival - reference_time)`.

- **Warning:** on a fresh matched estimate whose next station is the destination and whose remaining time is **strictly less than 120 s**; once per journey (also checked on the refetch estimate).
- **Refetch:** on every routine estimate whose next station is the destination, `refetch_at = arrival_local - 20 s`, replacing any earlier plan (so changed ETAs reschedule it). If `refetch_at` is not in the future, the refetch is requested immediately in the same cycle. It is an additional request outside the routine cadence; routine requests stay on their 30 s grid (start-to-start). At most one refetch per journey.
- **Completion:** the refetch result (a fresh, matched destination estimate) sets `completion_at = arrival_local`. While waiting, routine refreshes continue; each fresh matched destination estimate replaces `completion_at` (newest data wins, still a single completion). Completion at a given time takes precedence over a routine request due at the same time, so no request is made after the estimated arrival. Completion announces *estimated* arrival, then polling stops.
- **Failure:** any request failure, invalid response, unavailable data or no match (routine, refetch or while waiting) cancels the refetch and completion, stops polling, shows the reason (and any last estimate labelled stale) and requires a new journey. Nothing resumes automatically.

## 6. Risks and blockers

- No train identifier or travel times exist, so matching is a heuristic; wrong matches are possible when several trains fall in the candidate window. This is disclosed through uncertainty flags and fail-safe stops, not hidden. It is a limitation, not a blocker for the prototype.
- UP/DOWN meaning for TML is verified from live data and the MTR open-data file, not from the PDF.
- `isdelay` semantics and the exact time zone are not documented (treated as stated above).
- The 90 s tolerance and 60-480 s bounds are tunable assumptions without MTR source data.
