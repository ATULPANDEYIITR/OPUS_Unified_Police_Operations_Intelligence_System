# Dashboard interaction and refresh model

## Data sources

The overview panels use the existing local API response from `GET /api/summary`.
They display only aggregate counts for the known incident lifecycle states and
unit availability states:

- Incidents: reported, acknowledged, dispatched, resolved, and closed.
- Units: available, assigned, and out of service.
- Dispatches: assigned, en route, on scene, completed, and cancelled. These counts come from a grouped SQLite query, not the capped legacy dispatch-list endpoint.

The dashboard does not derive operational priority, risk scores, response
recommendations, or unit-selection suggestions from these counts. Bars are
proportional visual summaries only.

## Character counters

Bounded fields display the current character count and the configured maximum.
The counter is linked to the field with `aria-describedby`, does not use an
assertive live announcement, and is recalculated after the containing form is
reset. Browser `maxlength` and the server-side validation remain authoritative.

## Unit roster filter

The unit status selector filters the currently loaded roster by the exact
status value. The visible count is shown alongside the selector. The local
unit-list API returns at most 500 records, so the filter applies to that
bounded set; it does not imply that more than 500 records are loaded.

The filter is presentation-only. Assignment choices continue to use the
unfiltered available-unit data and server-side availability checks.

## Refresh behavior

- Initial page load triggers a complete workspace refresh.
- The refresh button and successful write actions request a forced refresh.
- A background refresh runs every 30 seconds while the document is visible.
- A visibility-change event refreshes the workspace when the user returns to
  the tab.
- Hidden tabs are not polled.
- Concurrent background requests are reused. If a user or write action forces
  a refresh during an active request, one follow-up refresh is queued after the
  current pass finishes.
- A successful refresh records a local browser time in the header.
- Failed requests set the connection indicator to unavailable and retain the
  last successful refresh time. A failed refresh never changes the timestamp
  to imply success.

## Privacy and deployment boundary

Refresh requests use the same local origin and existing loopback-only API.
There is no telemetry endpoint, analytics beacon, external monitoring
integration, third-party script, or remote data transport. The page must remain
a local-only synthetic-data demonstrator and must not be used for real
operational or personal information.
