# Request correlation and operational logging

OPUS assigns a fresh 128-bit random correlation identifier to each parsed HTTP
request. The identifier is returned in the X-Request-ID response header for
both successful and error responses.

## Structured log event

The HTTP request logger emits a JSON object in the standard application log
message. The event includes:

- event: http_request.
- request_id: the response correlation identifier.
- method: the HTTP method.
- path: the URL path without query parameters.
- status: the HTTP response status.
- duration_ms: elapsed server-side request handling time.

Example structure:

    {"duration_ms":1.25,"event":"http_request","method":"GET","path":"/api/health","request_id":"<request-id>","status":200}

## Privacy boundaries

The logger deliberately excludes request bodies, query strings, record
descriptions, unit labels, client addresses, and authentication material.
Do not add sensitive data, case information, or record content to log messages.
The application remains synthetic-data-only and loopback-only.

A request ID is a troubleshooting correlation token, not an authentication
credential, user identity, audit signature, or evidence integrity mechanism.
Logs remain local application logs and are not remotely collected, protected
against file tampering, retained under an approved schedule, or monitored by
a security operations service.

## Troubleshooting

When reporting a failed request, retain the HTTP status and X-Request-ID
header value. The same identifier appears in the corresponding server log
entry. Do not share database files or sensitive operational records as part of
a troubleshooting report.
