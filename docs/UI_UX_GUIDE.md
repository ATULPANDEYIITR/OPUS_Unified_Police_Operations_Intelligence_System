# OPUS user interface and accessibility guide

OPUS is a local-first synthetic-data demonstrator. Its interface is designed to
make current record state and human-controlled actions clear without ranking,
recommending, or automatically assigning operational resources.

## Visual system

- Deep navy and berry-gradient header establishes the application identity.
- Red, blue, green, and violet metric accents distinguish the four headline
  counts without encoding risk or priority.
- Status pills use descriptive text as well as color.
- Panels, tables, forms, and pagination keep consistent spacing and focus
  treatment across desktop and narrow screens.
- Motion is restrained and reduced when the operating system requests reduced
  motion.

## Light and dark themes

The theme control in the header switches between light and dark palettes.
The selection is stored locally in browser `localStorage` under
`opus-theme-preference`; no theme information is sent to the server. If browser
storage is unavailable, the switch still works for the current page session
and falls back to the light theme on reload.

The control is keyboard operable and exposes its current toggle state using
`aria-pressed`. It also updates its accessible label to describe the action
that will occur next.

## Unit roster filtering

The unit table can be filtered to show all units or only available, assigned,
or out-of-service units. The visible-result count updates with the selection.
Filtering is performed against the current unit list already returned by the
local API; the API caps that list at 500 records. The filter does not change
unit availability or affect the dispatch assignment checks.

## Live workspace summaries

The dashboard renders incident lifecycle, unit availability, and dispatch
lifecycle distributions from the current `GET /api/summary` response. Counts are aggregate database
values; the bars are proportional visual aids, not scores, rankings, or
predictions. Each bar exposes its current and maximum values through progress
bar accessibility attributes.

The header reports whether local API refreshes are syncing, connected, or
unavailable, together with the last successful refresh time. The dashboard
refreshes every 30 seconds while the tab is visible and refreshes when the
user returns to it. Hidden tabs are not polled. Overlapping forced refreshes
are coalesced into a single follow-up pass.

## Bounded text-entry fields

Incident category, location, description, unit identifier, and dispatch-note
fields show a live character count against the maximum accepted length. A
near-limit state is visually emphasized before the browser reaches the
`maxlength` boundary. The count is associated with its control through
`aria-describedby` and does not announce every keystroke. Form reset events
restore the count to zero.

## Accessibility

- Every form control has an associated visible label.
- Table headings use column scope.
- Pagination controls are grouped in named navigation landmarks.
- Status and message updates use polite live regions where appropriate.
- Keyboard focus is visible.
- The document includes a skip link and a main landmark.
- The layout collapses to a single-column arrangement on narrow screens.

The automated HTML contract tests verify labels, unique IDs, button names,
navigation names, theme-control semantics, and the dashboard's static
accessibility hooks. These static checks do not replace testing with real
assistive technologies and browsers.

## Data and safety boundary

The dashboard displays synthetic, non-identifying records only. It does not
perform face recognition, person-level scoring, risk prediction, automated
dispatch selection, or enforcement recommendations. The application must
remain bound to loopback and must not be used for real operational or personal
data.
