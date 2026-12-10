# Implementation prompt: MTR Arrival Alarm

Implement the complete Python terminal prototype described in:

- `doc/proposal.md` — product requirements.
- `doc/high-level-design.md` — design, precedence rules, and open detailed-design questions.
- All module checklists and `doc/tasks/progress.md` in `doc/tasks`.
- `doc/Next_Train_API_Spec_v1.6.pdf` — authoritative API specification.
- `API_testing.py` — existing API request and response example.

Read these inputs and inspect the existing project before designing or changing code. The high-level design and task checklists take precedence over the proposal where they explicitly differ. In particular, use a **strictly less than two minutes** warning threshold and the exceptional **20-second destination refetch** described in the design. Do not expand the product scope.

## Autonomous operating model

There will be no human intervention. Do not ask for decisions or wait for approval as part of the implementation workflow. The main agent owns the overall plan, environment, dependencies, integration, quality gates, and progress tracking. It must spawn sub-agents to implement each of the six modules in `doc/tasks` and to complete testing. Use the detailed assignments below. Each module and the testing work must have an explicit owner; an agent may own more than one closely related assignment if necessary, but must receive every relevant brief.

The main agent should:

1. Inspect the inputs and existing environment, identify dependencies and independent work, and maintain an actionable plan.
2. Prepare and verify the development virtual environment as described below. Own project-wide dependency and tool configuration; do not let sub-agents independently modify shared configuration.
3. Assign the prerequisite research/design brief and resolve the open questions before affected implementation. Record sources, assumptions, interfaces, failure conditions, and limitations; do not present guesses as verified facts.
4. Assign the six module briefs and the independent testing brief below. Give each sub-agent the actual agreed interfaces, relevant prerequisite results, explicit file ownership, dependencies, and test commands. Parallelize independent work; coordinate shared files and interfaces to prevent conflicting edits. Integrate and verify all results rather than assuming a sub-agent's report is sufficient.
5. Address failures and incompatibilities until all required checks pass. Update the relevant checklists and `doc/tasks/progress.md` only after the tasks are actually complete and their relevant tests pass. Do not mark unresolved work complete.
6. Finish with a concise report of changes, commands and results, documented assumptions and limitations, and any genuine blockers.

Use the available sub-agent mechanism. If it is unavailable, or a required fact or behavior cannot be established or implemented safely within the stated constraints, stop the affected work and report the blocker honestly; do not fabricate results, claim completion, silently relax requirements, or wait for human intervention.

## Main agent: development environment

The current workspace is on Windows and already contains `.venv`; do not assume that it is healthy, that its recorded base interpreter still exists, or that its packages are correct. Preserve existing files and user changes. Do not delete, overwrite, or recreate an existing environment to repair it without first identifying a safe, non-destructive alternative.

1. Inspect the existing project configuration, Python support declarations, dependency manifests, and `.venv`. Check the available Python interpreters and the existing environment with commands appropriate to the shell, for example `py -0p` and `.\.venv\Scripts\python.exe --version` in PowerShell. A command unavailable on the machine is not proof that no Python interpreter exists; try an available alternative.
2. Select a working interpreter compatible with the project's declared requirements. If none are declared, select and document a suitable available Python 3 version and declare the supported version in the project configuration. Do not arbitrarily change an existing support range.
3. If `.venv` works and is compatible, reuse it. If `.venv` is absent, create it from the selected interpreter with `python -m venv .venv` (using that interpreter's actual executable). If an existing `.venv` is broken or incompatible, preserve it and create a clearly named separate project-local development environment instead; use its actual interpreter path consistently and document it. If no suitable interpreter or environment can be prepared, report the blocker.
4. Inspect existing dependency and tool configuration. Establish a reproducible manifest for application and development dependencies, including pytest, mypy, and ruff, without duplicating an existing dependency system. Prefer standard-library functionality when appropriate. Add or update the manifest before installing new packages; restore or install missing dependencies into the selected environment using the project's documented package-manager workflow. Never install into a global interpreter.
5. Invoke tools through the selected environment's interpreter, not an assumed activated shell. For the default Windows environment this is `.\.venv\Scripts\python.exe`; substitute the selected environment path if different. Verify the interpreter and tool availability, for example with `--version` and `-m pytest --version`, `-m mypy --version`, and `-m ruff --version`. Activation is optional and must not be relied on across separate shell sessions.
6. Configure mypy and ruff for the application's source and tests as appropriate without hiding errors in changed project code. Document exact setup, application launch, test, type-check, and lint commands, including how to install the declared development dependencies. Keep environment directories, caches, secrets, and generated files out of source control using the existing conventions.

The main agent owns the environment and shared configuration; tell sub-agents which interpreter and commands to use. Sub-agents must report a missing dependency or configuration need to the main agent rather than concurrently changing those shared files.

## Detailed-design prerequisites

Before implementing dependent behavior, settle and document:

- Verified TML station codes, ordering, direct-route and UP/DOWN semantics; API parameters, response and alert behavior, train fields, timestamp format and time zone, and whether a stable train identifier is actually documented.
- Which responses and train entries are usable, including delays, special-service responses, missing data and explicit out-of-service conditions. An empty result alone does not establish that service has ended.
- An evidence-based estimate and matching strategy: initial selection after boarding, candidate plausibility and ETA proximity, ambiguity, no-match handling, estimated location and station progression. Do not treat a sequence number as a confirmed identity or invent unsupported inter-station timings.
- Which station is queried each cycle and how the strategy obtains sufficient usable information while respecting the one-routine-request-per-30-second-cycle limit.
- Scheduling and rescheduling of the exceptional destination refetch at the 20-second threshold, the refreshed completion time, and interactions with subsequent routine refreshes. Define how failure cancels pending completion.

Keep the strategy honest about what station-level data can establish. If the requirements cannot be met with verified data and the request limit, document the incompatibility and report it rather than inventing train identity, location, or arrival estimates.

## Sub-agent execution protocol

Use the following briefs as actual sub-agent prompts, supplemented with the shared context, selected interpreter, resolved interfaces, and assigned paths. Each sub-agent must read the source documents relevant to its assignment and the current code in its owned scope. The main agent assigns non-overlapping implementation and test files and owns cross-module contracts, shared dependencies, project configuration, and progress files. If a necessary change belongs to another owner, communicate it to the main agent instead of editing that owner's files.

Every implementation sub-agent must implement its assigned work and focused pytest tests, run those tests using the selected environment, run applicable mypy and ruff checks on its owned code, fix failures, and report changed files, commands and results, assumptions, interface changes, and blockers. Tests should exercise observable behavior rather than duplicate implementation details. Use deterministic fixtures and mocks for external effects; no live service or real-time waits in automated tests. Do not change unrelated work or silently substitute fabricated data. The main agent verifies the integrated results.

### Agent 0: API facts and detailed design

**Assignment:** Resolve the prerequisite questions before dependent implementation; do not guess missing API facts.

**Prompt:** Read the proposal, high-level design, all task checklists, the supplied PDF, and `API_testing.py`. Extract and cite the specification sections or pages supporting endpoint parameters, TML station and direction details, response status/alerts, train fields, timestamp format/time zone, and identifier limitations. Where the specification is incomplete, consult an authoritative MTR source if available and distinguish verified facts from assumptions. Recommend explicit rules for usable data and failure cases, including special services, delays and empty lists. Work with the main agent to specify route and observation contracts, a defensible matching and station-selection strategy, uncertainty/no-match criteria, and the 20-second refetch and completion-rescheduling state transitions. Demonstrate using concrete example observations how the strategy meets the routine request limit without assuming known train identity or undocumented travel times. Identify any requirement that cannot be met with the available information and constraints; report it as a blocker, not as a fabricated solution.

**Validation and deliverable:** Cross-check the proposed rules against the source documents and requirements, including both directions, multiple trains, station transitions, missing observations, and a changing destination ETA. Return source citations, decisions, contracts, worked examples, unresolved risks, and blockers to the main agent. Do not mark implementation tasks complete. The main agent records the adopted decisions in the appropriate project documentation before dependent implementation.

### Agent 1: Line and station data

**Assignment:** Implement `doc/tasks/line-and-station-data.md` using the verified facts and agreed interfaces.

**Prompt:** Create the line-specific TML station data and direction mappings separately from generic route logic. Normalize station codes to uppercase; validate station membership; reject identical endpoints and unsupported journeys without substituting a route. Construct a direct route containing the line, endpoints, ordered route stations, and verified direction. Keep the data representation extensible to other lines without implementing other lines or changing the user flow. Surface invalid inputs through the agreed explicit error contract.

**Tests and validation:** Write focused tests for lowercase/mixed-case normalization, unknown and identical endpoints, direct routes in both directions, intermediate order and direction, and both terminal stations. Compare station codes and direction results with the verified source evidence. Run the module's pytest tests, mypy, and ruff as assigned.

### Agent 2: Next Train API client

**Assignment:** Implement `doc/tasks/next-train-api-client.md` using the verified API rules and observation contract.

**Prompt:** Implement a client for the supplied Next Train endpoint, with the verified line, station, and language parameters and a finite timeout. Validate HTTP/network outcomes, API status and alerts, response shape, requested station, applicable direction, train entries, response time, and arrival timestamps. Return typed, validated observations or explicit errors, distinguishing unavailable data from an explicit out-of-service result. Apply the documented rules for delays, special services and partially invalid entries. Do not infer the end of service from an empty response, expose unvalidated data as usable, or fabricate an estimate. Keep external requests injectable or otherwise deterministically mockable.

**Tests and validation:** Mock the transport and cover valid observations, correct request parameters and timeout, network error, timeout, HTTP error, API failure/alert, malformed or missing station/direction data, invalid timestamps, empty or unusable entries, and relevant special-service and delay cases. Assert distinct error outcomes where required and no fabricated data. Run the module's pytest tests, mypy, and ruff as assigned.

### Agent 3: Estimate and matching

**Assignment:** Implement `doc/tasks/estimate-and-matching.md` only after the main agent approves the evidence-based strategy and interfaces.

**Prompt:** Implement the agreed initial candidate selection after boarding, plausible-candidate filtering and ETA comparison, refreshed matching, ambiguity detection, explicit no-match results, estimated location and next-station progression, and next request-station selection. Use only validated observations and the documented evidence and assumptions. Never treat a sequence number as a confirmed identity, always choosing the first entry as the passenger's train, or inventing unsupported inter-station timings. Communicate uncertainty rather than claiming physical location or exact train identity. Keep request selection compatible with one routine request per 30-second cycle.

**Tests and validation:** Use controlled time-stamped observations to test initial selection, a closest plausible match that is not the first entry, multiple plausible trains and uncertainty, progression to a subsequent station, direction and route constraints, and no plausible match. Include cases showing how the chosen request station supports progression within the request limit. Verify outputs and uncertainty against the documented examples; report any information gap as a blocker. Run the module's pytest tests, mypy, and ruff as assigned.

### Agent 4: Warning and completion

**Assignment:** Implement `doc/tasks/warning-and-completion.md` after the scheduling rules and matching contract are agreed with the controller owner.

**Prompt:** Implement warning and completion decisions using fresh, usable estimates only. Emit one prominent warning per journey when the next station is the destination and its estimated arrival is strictly less than two minutes away. Schedule an exceptional destination refetch at the 20-second threshold, immediately if already reached; match its fresh result and use the refreshed arrival timestamp for estimated completion. Apply the agreed rescheduling rules as estimates change, while allowing routine refreshes during the wait. Cancel any pending completion on failure or no match. Signal estimated, not physically confirmed, arrival to the controller and never poll independently after termination. Make clock and scheduling behavior deterministic in tests.

**Tests and validation:** Test exactly two minutes and just under, repeated estimates and one warning, exactly 20 seconds and an already-passed threshold, changed refetch times and applicable subsequent routine changes, and completion only at the scheduled refreshed time. Test failures and no match during the refetch or wait, cancellation, and absence of stale or later completion. Run the module's pytest tests, mypy, and ruff as assigned.

### Agent 5: Terminal interaction

**Assignment:** Implement `doc/tasks/terminal-interaction.md` against the agreed controller and route interfaces.

**Prompt:** Implement terminal prompts for start and destination, explanatory validation errors and retry, display of the selected route and next suitable starting estimate, and boarding confirmation requiring Enter. Present the inferred nature of tracking. Display estimated current location, next station, that station's arrival time, refresh time, uncertainty, warnings, and estimated completion in plain language; do not present a destination ETA throughout the journey or claim confirmed identity or physical arrival. Show pre-boarding unavailability and active failure clearly; label any old estimate as stale and point to official MTR information when tracking stops. Use injectable or captured input/output so interactions can be tested without a real terminal.

**Tests and validation:** Test invalid input and retry, valid route display, estimate before confirmation, required Enter before starting, routine estimate fields, uncertainty, warning and estimated completion wording, no continuous destination ETA, and failure/stale messages. Ensure no tracking begins on invalid input or unavailable pre-boarding data. Run the module's pytest tests, mypy, and ruff as assigned.

### Agent 6: Journey controller

**Assignment:** Implement `doc/tasks/journey-controller.md` against the shared contracts and resolved matching and scheduling decisions.

**Prompt:** Coordinate route validation, the pre-boarding request and display, Enter confirmation, initial matching, active tracking, destination wait, stopped and completed states, and the warning-issued flag. Schedule routine refreshes on a 30-second cadence with no more than one routine API request per cycle; coordinate the exceptional destination request separately and continue routine refreshes while waiting. On request failure, invalid response, unavailable data, or no match, immediately notify the user, cancel pending completion, stop polling and require a new journey. Never use a stale estimate for warning or completion, and never automatically resume. Stop all polling on completion. Inject the clock, sleep/scheduler, API, matching, warning and output boundaries as needed for deterministic testing, without unnecessary abstraction.

**Tests and validation:** Test state transitions and orchestration with a fake clock and controlled collaborators: pre-boarding estimate and confirmation, no start without data, cadence and one-routine-request limit, warning and exceptional refetch, completion at the refreshed timestamp, and no polling after stopped/completed. Exercise failure before boarding, during tracking, during refetch and during the wait; assert cancellation, no automatic resume and no stale warning/completion. Run the module's pytest tests, mypy, and ruff as assigned.

### Agent 7: Integration and verification

**Assignment:** Own the integration test files and independently verify the assembled application once the interfaces and implementations are available. Coordinate any required production-code fixes with the responsible agent or main agent; do not edit another owner's files without coordination.

**Prompt:** Read all requirements, the detailed decisions, and the module checklists. Build deterministic end-to-end tests that drive the terminal/controller through actual project components with a fake API transport, controlled input/output, and fake time. Verify the valid journey and both directions, pre-boarding display and confirmation, multiple plausible trains including a non-first match, uncertainty, progression, 30-second routine cadence and request limits, strict warning boundary and once-only warning, exceptional 20-second refetch, changed refreshed timestamp, continued refresh while waiting, estimated completion and no later polling. Cover unavailable or invalid data before boarding and failures/no match during tracking, refetch, and waiting; verify that no stale warning/completion or automatic resume occurs. Check user-visible wording and the absence of a continuous destination ETA. Add missing focused tests only where behavior is not already covered.

**Tests and validation:** Run the integration tests and then the full pytest suite, followed by the configured project-wide mypy and ruff checks. Report exact commands and outputs, failures, coverage gaps in the requirements, and any blockers. Do not depend on network availability or elapsed wall-clock time, modify shared environment configuration independently, or report a passing check that did not actually run.

## Coordination and dependencies

1. The main agent prepares the environment and starts Agent 0. No implementation that depends on unverified facts or unresolved matching/scheduling decisions may assume an answer.
2. Once the prerequisites and shared contracts are settled, start the line-data and API-client assignments; start any other assignment only when its required interfaces and decisions are available. The terminal and warning assignments may proceed in parallel when their contracts are agreed. Matching depends on verified line data and API observations. The controller depends on the agreed contracts and coordinated scheduling rules.
3. Start integration test design when contracts are stable and execute it against the assembled implementation. The main agent owns integration of shared files and resolves contract disagreements. A failed test or incompatible interface returns to the responsible owner for correction; rerun affected tests and then all final gates.
4. Track each assignment as pending, active, blocked, or complete. Record exact blockers and do not mark a module complete until its checklist and relevant tests are satisfied. If a prerequisite is blocked, do not launch dependent implementation based on a guess; independent work may continue.
5. On completion, the main agent verifies the complete journey and all quality gates itself, updates task progress truthfully, and reports what was accomplished. No sub-agent's success report substitutes for the main agent's final checks.

## Required behavior

- Accept and normalize station codes; explain and retry unknown, identical, or unsupported direct TML journeys. Keep line-specific data separate from generic journey logic.
- Show the route and next suitable start-station estimate before boarding. Require Enter to confirm boarding before tracking, and explain that the selected train is inferred.
- Refresh every 30 seconds, using no more than one routine API request per cycle. Display estimated current location, next station, its arrival estimate, and last refresh time; do not display a destination ETA throughout the journey. Follow the closest plausible match and visibly flag ambiguity.
- Warn prominently, at most once, when a fresh estimate says the next station is the destination and its arrival is strictly less than two minutes away.
- At 20 seconds before estimated destination arrival, make the exceptional destination request immediately if the threshold has already been reached. Match the fresh response and use its arrival timestamp to schedule estimated completion. Continue routine refreshes while waiting, according to the documented scheduling rules. Announce estimated, not physically confirmed, arrival and stop polling.
- Use a finite network timeout and validate responses and usable live data. Before boarding, unavailable data prevents the journey from starting. During tracking, any request failure, invalid response, unavailable data, or no match must immediately stop tracking, cancel pending completion, and stop polling. Explain the failure and refer the passenger to official MTR information. If a last estimate is shown, mark it stale; never use it for warning or completion. Do not automatically resume or use a timetable fallback.

## Implementation and verification

- Follow existing project conventions where applicable; keep the design simple and maintainable. Add the configuration and dependencies needed to run the application and checks, and document setup and execution.
- Provide complete pytest unit tests for the implemented behavior and focused integration tests for the journey. Use controlled API responses, input/output, and a controllable clock; tests must not depend on live API access or real-time waits.
- Cover the checklist scenarios and boundaries, including both route directions, malformed and empty API responses, non-first and ambiguous matches, station progression and no match, exactly two minutes versus less, warning only once, the 20-second boundary and already-passed threshold, changed arrival timestamps, routine request limits, and failures before boarding, during tracking, during refetch, and while waiting. Verify no stale warning or completion and no polling after termination.
- Map each functional requirement and checklist test scenario to one or more tests; identify and close genuine gaps rather than treating a coverage percentage alone as proof of completeness. Do not skip, weaken, or delete failing tests to obtain a passing result.
- Run the full pytest suite, mypy, and ruff against the project using its configured commands. For example, with the default Windows environment, use `.\.venv\Scripts\python.exe -m pytest`, `.\.venv\Scripts\python.exe -m mypy <configured project targets>`, and `.\.venv\Scripts\python.exe -m ruff check <configured project targets>`; replace the placeholders with the actual source and test targets and use the selected environment if different. Fix failures and rerun the affected checks; report the actual commands and outcomes. Do not claim checks passed if they were not run successfully.
- Review the integrated behavior against the proposal, the design's precedence rules, and every module checklist before declaring the work complete.
