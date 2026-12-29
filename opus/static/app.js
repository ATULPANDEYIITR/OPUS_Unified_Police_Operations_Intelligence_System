"use strict";
const byId = (id) => document.getElementById(id);
const messageBox = byId("app-message");
const THEME_STORAGE_KEY = "opus-theme-preference";

function readThemePreference() {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return stored === "dark" || stored === "light" ? stored : "light";
  } catch {
    return "light";
  }
}

function applyTheme(theme, persist = false) {
  const selected = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = selected;
  const toggle = byId("theme-toggle");
  const darkEnabled = selected === "dark";
  toggle.setAttribute("aria-pressed", String(darkEnabled));
  toggle.setAttribute("aria-label", darkEnabled ? "Switch to light theme" : "Switch to dark theme");
  toggle.textContent = darkEnabled ? "Use light theme" : "Use dark theme";
  if (persist) {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, selected);
    } catch {
      // Theme switching remains available when browser storage is restricted.
    }
  }
}

applyTheme(readThemePreference());
byId("theme-toggle").addEventListener("click", () => {
  const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(nextTheme, true);
});
const incidentPagination = { cursors: [null], nextCursor: null };
const dispatchPagination = { cursors: [null], nextCursor: null };
const auditPagination = { cursors: [null], nextCursor: null };
let currentUnits = [];

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...(options.headers || {}) },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || ("Request failed (" + response.status + ")."));
  return payload;
}
function showMessage(message, isError = false) {
  messageBox.textContent = message;
  messageBox.classList.toggle("error", isError);
  messageBox.hidden = false;
  window.clearTimeout(showMessage.timeout);
  showMessage.timeout = window.setTimeout(() => { messageBox.hidden = true; }, 5000);
}
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}
function pill(value) { return element("span", value.replaceAll("_", " "), "pill pill-" + value); }
function actionButton(label, action, id) {
  const button = element("button", label, "row-action");
  button.type = "button"; button.addEventListener("click", () => action(id)); return button;
}
function fillSelect(select, items, emptyLabel, labelFor) {
  select.replaceChildren(new Option(emptyLabel, ""));
  for (const item of items) select.add(new Option(labelFor(item), item.id));
}
function bindCharacterCounter(field, counter) {
  if (!field || !counter) return;
  const maximum = field.maxLength;
  const update = () => {
    const length = field.value.length;
    counter.textContent = String(length) + " / " + String(maximum) + " characters";
    counter.classList.toggle("near-limit", maximum - length <= Math.max(5, Math.ceil(maximum * 0.1)));
  };
  field.addEventListener("input", update);
  if (field.form) field.form.addEventListener("reset", () => window.setTimeout(update, 0));
  update();
}

[
  [byId("incident-form").elements.namedItem("kind"), byId("kind-counter")],
  [byId("incident-form").elements.namedItem("location"), byId("location-counter")],
  [byId("incident-form").elements.namedItem("description"), byId("description-counter")],
  [byId("unit-form").elements.namedItem("name"), byId("unit-name-counter")],
  [byId("dispatch-form").elements.namedItem("notes"), byId("dispatch-notes-counter")],
].forEach(([field, counter]) => bindCharacterCounter(field, counter));

function nextIncidentAction(status) {
  const next = { reported:"acknowledged", acknowledged:"resolved", dispatched:"resolved", resolved:"closed" };
  return next[status] || null;
}
function nextDispatchAction(status) {
  const next = { assigned:"en_route", en_route:"on_scene", on_scene:"completed" };
  return next[status] || null;
}
function renderIncidents(items, activeDispatchIncidentIds) {
  const body = byId("incident-rows"); body.replaceChildren();
  if (!items.length) {
    const row = body.insertRow(), cell = row.insertCell();
    cell.colSpan = 5; cell.className = "empty-state"; cell.textContent = "No incidents recorded."; return;
  }
  for (const incident of items) {
    const row = body.insertRow();
    row.insertCell().textContent = incident.kind; row.insertCell().textContent = incident.location;
    row.insertCell().append(pill(incident.severity)); row.insertCell().append(pill(incident.status));
    const cell = row.insertCell(), next = nextIncidentAction(incident.status);
    if (incident.status === "dispatched" && activeDispatchIncidentIds.has(incident.id)) {
      cell.append(element("span", "Complete or cancel dispatch first"));
    } else if (next) {
      cell.append(actionButton(next.replaceAll("_", " "), () => changeIncidentStatus(incident.id, next), incident.id));
      cell.append(document.createTextNode(" "));
    }
    cell.append(actionButton("History", showIncidentAudit, incident.id));
  }
}
function visibleUnits() {
  const status = byId("unit-status-filter").value;
  return status ? currentUnits.filter((unit) => unit.status === status) : currentUnits;
}

function renderUnits(items) {
  const body = byId("unit-rows"); body.replaceChildren();
  byId("unit-results").textContent = String(items.length) + " shown · up to 500 loaded";
  if (!items.length) {
    const row = body.insertRow(), cell = row.insertCell();
    cell.colSpan = 4; cell.className = "empty-state";
    cell.textContent = byId("unit-status-filter").value ? "No units match this status." : "No units registered.";
    return;
  }
  for (const unit of items) {
    const row = body.insertRow();
    row.insertCell().textContent = unit.name; row.insertCell().textContent = unit.unit_type;
    row.insertCell().append(pill(unit.status));
    const cell = row.insertCell();
    if (unit.status === "available") cell.append(actionButton("Out of service", () => changeUnitStatus(unit.id, "out_of_service"), unit.id));
    else if (unit.status === "out_of_service") cell.append(actionButton("Mark available", () => changeUnitStatus(unit.id, "available"), unit.id));
    else cell.textContent = "Assigned";
  }
}
function renderDispatches(items) {
  const body = byId("dispatch-rows"); body.replaceChildren();
  if (!items.length) {
    const row = body.insertRow(), cell = row.insertCell();
    cell.colSpan = 4; cell.className = "empty-state"; cell.textContent = "No dispatches recorded."; return;
  }
  for (const dispatch of items) {
    const row = body.insertRow();
    row.insertCell().textContent = dispatch.incident_kind; row.insertCell().textContent = dispatch.unit_name;
    row.insertCell().append(pill(dispatch.status));
    const cell = row.insertCell(), next = nextDispatchAction(dispatch.status);
    if (next) {
      cell.append(actionButton(next.replaceAll("_", " "), () => changeDispatchStatus(dispatch.id, next), dispatch.id));
      cell.append(document.createTextNode(" "));
      cell.append(actionButton("Cancel", () => changeDispatchStatus(dispatch.id, "cancelled"), dispatch.id));
    } else cell.textContent = dispatch.status === "cancelled" ? "Cancelled" : "Complete";
  }
}
function showIncidentAudit(identifier) {
  byId("audit-entity-type").value = "incident";
  byId("audit-entity-id").value = identifier;
  auditPagination.cursors = [null];
  byId("audit-panel").scrollIntoView({ behavior: "smooth", block: "start" });
  const AUTO_REFRESH_INTERVAL_MS = 30000;

window.setInterval(() => {
  if (!document.hidden) refresh(false).catch(() => {});
}, AUTO_REFRESH_INTERVAL_MS);

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh(false).catch(() => {});
});

refresh().catch((error) => showMessage(error.message, true));
}
function renderAudit(items) {
  const body = byId("audit-rows"); body.replaceChildren();
  if (!items.length) {
    const row = body.insertRow(), cell = row.insertCell();
    cell.colSpan = 4; cell.className = "empty-state"; cell.textContent = "No audit events."; return;
  }
  for (const event of items) {
    const row = body.insertRow();
    row.insertCell().textContent = event.created_at; row.insertCell().textContent = event.action;
    row.insertCell().textContent = event.entity_type; row.insertCell().textContent = event.entity_id;
  }
}
async function refreshIncidentPage(activeDispatchIncidentIds) {
  const parameters = new URLSearchParams({ limit: "25" });
  const status = byId("incident-status-filter").value;
  const severity = byId("incident-severity-filter").value;
  const cursor = incidentPagination.cursors[incidentPagination.cursors.length - 1];
  if (status) parameters.set("status", status);
  if (severity) parameters.set("severity", severity);
  if (cursor) parameters.set("cursor", cursor);

  const result = await request("/api/incidents/page?" + parameters.toString());
  renderIncidents(result.items, activeDispatchIncidentIds);
  incidentPagination.nextCursor = result.page.next_cursor;
  byId("incident-previous").disabled = incidentPagination.cursors.length === 1;
  byId("incident-next").disabled = !result.page.has_more;
  byId("incident-page-indicator").textContent =
    "Page " + String(incidentPagination.cursors.length);
}

async function refreshDispatchPage() {
  const parameters = new URLSearchParams({ limit: "25" });
  const status = byId("dispatch-status-filter").value;
  const cursor = dispatchPagination.cursors[dispatchPagination.cursors.length - 1];
  if (status) parameters.set("status", status);
  if (cursor) parameters.set("cursor", cursor);

  const result = await request("/api/dispatches/page?" + parameters.toString());
  renderDispatches(result.items);
  dispatchPagination.nextCursor = result.page.next_cursor;
  byId("dispatch-previous").disabled = dispatchPagination.cursors.length === 1;
  byId("dispatch-next").disabled = !result.page.has_more;
  byId("dispatch-page-indicator").textContent =
    "Page " + String(dispatchPagination.cursors.length);
}

async function refreshAuditPage() {
  const parameters = new URLSearchParams({ limit: "25" });
  const cursor = auditPagination.cursors[auditPagination.cursors.length - 1];
  const entityType = byId("audit-entity-type").value;
  const entityId = byId("audit-entity-id").value.trim();
  if (cursor) parameters.set("cursor", cursor);
  if (entityType) parameters.set("entity_type", entityType);
  if (entityId) parameters.set("entity_id", entityId);

  const result = await request("/api/audit/page?" + parameters.toString());
  renderAudit(result.items);
  auditPagination.nextCursor = result.page.next_cursor;
  byId("audit-previous").disabled = auditPagination.cursors.length === 1;
  byId("audit-next").disabled = !result.page.has_more;
  byId("audit-page-indicator").textContent =
    "Page " + String(auditPagination.cursors.length);
}

function setConnectionState(state, updateTimestamp = false) {
  const status = byId("connection-status");
  status.dataset.state = state;
  const labels = {
    syncing: "Syncing local workspace",
    online: "Local workspace connected",
    offline: "Workspace unavailable",
  };
  byId("connection-label").textContent = labels[state] || labels.offline;
  if (updateTimestamp) {
    byId("last-updated").textContent = "Updated " + new Date().toLocaleTimeString([], {
      hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
  }
}

function renderDistribution(prefix, values, totalId, noun) {
  const total = values.reduce((sum, item) => sum + item.count, 0);
  byId(totalId).textContent = String(total) + " " + noun;
  for (const item of values) {
    const row = byId(prefix + "-distribution-" + item.key);
    const bar = row.querySelector(".distribution-bar");
    const count = row.querySelector(".distribution-count");
    const percentage = total === 0 ? 0 : (item.count / total) * 100;
    count.textContent = String(item.count);
    bar.style.width = percentage.toFixed(1) + "%";
    bar.setAttribute("aria-valuenow", String(item.count));
    bar.setAttribute("aria-valuemax", String(total));
    bar.setAttribute("aria-valuetext", String(item.count) + " of " + String(total));
  }
}

async function refreshWorkspace() {
  setConnectionState("syncing");
  try {
    const [summary, incidents, units, dispatches] = await Promise.all([
      request("/api/summary"), request("/api/incidents"), request("/api/units"),
      request("/api/dispatches"),
    ]);
    byId("metric-open").textContent = String(summary.incidents.reported + summary.incidents.acknowledged);
    byId("metric-dispatched").textContent = String(summary.incidents.dispatched);
    byId("metric-available").textContent = String(summary.units.available);
    byId("metric-assigned").textContent = String(summary.units.assigned);
    renderDistribution("incident", [
      { key:"reported", count:summary.incidents.reported },
      { key:"acknowledged", count:summary.incidents.acknowledged },
      { key:"dispatched", count:summary.incidents.dispatched },
      { key:"resolved", count:summary.incidents.resolved },
      { key:"closed", count:summary.incidents.closed },
    ], "incident-total", "records");
    renderDistribution("unit", [
      { key:"available", count:summary.units.available },
      { key:"assigned", count:summary.units.assigned },
      { key:"out_of_service", count:summary.units.out_of_service },
    ], "unit-total", "units");
    renderDistribution("dispatch", [
      { key:"assigned", count:summary.dispatches.assigned },
      { key:"en_route", count:summary.dispatches.en_route },
      { key:"on_scene", count:summary.dispatches.on_scene },
      { key:"completed", count:summary.dispatches.completed },
      { key:"cancelled", count:summary.dispatches.cancelled },
    ], "dispatch-total", "dispatches");
    const activeDispatchIncidentIds = new Set(
      dispatches.items
        .filter((dispatch) => ["assigned", "en_route", "on_scene"].includes(dispatch.status))
        .map((dispatch) => dispatch.incident_id),
    );
    await refreshIncidentPage(activeDispatchIncidentIds);
    currentUnits = units.items;
    renderUnits(visibleUnits());
    await refreshDispatchPage();
    await refreshAuditPage();
    fillSelect(byId("dispatch-incident"), incidents.items.filter((item) => ["acknowledged", "dispatched"].includes(item.status)),
      "Select acknowledged incident", (item) => item.kind + " · " + item.location);
    fillSelect(byId("dispatch-unit"), units.items.filter((item) => item.status === "available"),
      "Select available unit", (item) => item.name + " · " + item.unit_type);
    setConnectionState("online", true);
  } catch (error) {
    setConnectionState("offline");
    throw error;
  }
}

let refreshPromise = null;
let refreshAgain = false;

async function refresh(force = true) {
  if (refreshPromise) {
    if (force) refreshAgain = true;
    return refreshPromise;
  }
  refreshPromise = (async () => {
    do {
      refreshAgain = false;
      await refreshWorkspace();
    } while (refreshAgain);
  })();
  const currentRefresh = refreshPromise;
  try {
    await currentRefresh;
  } finally {
    if (refreshPromise === currentRefresh) refreshPromise = null;
  }
}
async function runAction(operation, successMessage) {
  try {
    await operation();
  } catch (error) {
    showMessage(error.message, true);
    return;
  }
  try {
    await refresh();
    showMessage(successMessage);
  } catch (error) {
    showMessage(`${successMessage} The change was saved, but the workspace could not refresh: ${error.message}`, true);
  }
}
async function runFormAction(form, operation, successMessage) {
  const submitButton = form.querySelector('button[type="submit"]');
  if (submitButton.disabled) return;
  submitButton.disabled = true;
  submitButton.setAttribute("aria-busy", "true");
  try {
    try {
      await operation();
    } catch (error) {
      showMessage(error.message, true);
      return;
    }
    try {
      await refresh();
      showMessage(successMessage);
    } catch (error) {
      showMessage(`${successMessage} The change was saved, but the workspace could not refresh: ${error.message}`, true);
    }
  } finally {
    submitButton.disabled = false;
    submitButton.removeAttribute("aria-busy");
  }
}

async function changeIncidentStatus(id, status) {
  await runAction(() => request("/api/incidents/" + encodeURIComponent(id) + "/status",
    { method:"PATCH", body:JSON.stringify({ status }) }), "Incident status updated to " + status + ".");
}
async function changeUnitStatus(id, status) {
  await runAction(() => request("/api/units/" + encodeURIComponent(id) + "/status",
    { method:"PATCH", body:JSON.stringify({ status }) }), "Unit status updated to " + status + ".");
}
async function changeDispatchStatus(id, status) {
  await runAction(async () => {
    await request("/api/dispatches/" + encodeURIComponent(id) + "/status",
      { method:"PATCH", body:JSON.stringify({ status }) });
    dispatchPagination.cursors = [null];
  }, "Dispatch status updated to " + status + ".");
}
byId("incident-form").addEventListener("submit", async (event) => {
  event.preventDefault(); const form = event.currentTarget, data = Object.fromEntries(new FormData(form));
  await runFormAction(form, async () => {
    await request("/api/incidents", { method:"POST", body:JSON.stringify(data) });
    incidentPagination.cursors = [null];
    form.reset();
  }, "Incident recorded.");
});
byId("unit-form").addEventListener("submit", async (event) => {
  event.preventDefault(); const form = event.currentTarget, data = Object.fromEntries(new FormData(form));
  await runFormAction(form, async () => {
    await request("/api/units", { method:"POST", body:JSON.stringify(data) });
    form.reset();
  }, "Unit registered.");
});
byId("dispatch-form").addEventListener("submit", async (event) => {
  event.preventDefault(); const form = event.currentTarget, data = Object.fromEntries(new FormData(form));
  await runFormAction(form, async () => {
    await request("/api/incidents/" + encodeURIComponent(data.incident_id) + "/dispatch",
      { method:"POST", body:JSON.stringify({ unit_id:data.unit_id, notes:data.notes }) });
    dispatchPagination.cursors = [null];
    form.reset();
  }, "Unit assigned to incident.");
});
byId("refresh-button").addEventListener("click", async () => {
  try {
    await refresh();
    showMessage("Workspace refreshed.");
  } catch (error) {
    showMessage(error.message, true);
  }
});


byId("unit-status-filter").addEventListener("change", () => {
  renderUnits(visibleUnits());
});

byId("dispatch-status-filter").addEventListener("change", async () => {
  dispatchPagination.cursors = [null];
  try {
    await refreshDispatchPage();
    showMessage("Dispatch status filter applied.");
  } catch (error) {
    showMessage(error.message, true);
  }
});
byId("dispatch-previous").addEventListener("click", async () => {
  if (dispatchPagination.cursors.length <= 1) return;
  const previous = dispatchPagination.cursors.pop();
  try {
    await refreshDispatchPage();
  } catch (error) {
    dispatchPagination.cursors.push(previous);
    showMessage(error.message, true);
  }
});
byId("dispatch-next").addEventListener("click", async () => {
  if (!dispatchPagination.nextCursor) return;
  dispatchPagination.cursors.push(dispatchPagination.nextCursor);
  try {
    await refreshDispatchPage();
  } catch (error) {
    dispatchPagination.cursors.pop();
    showMessage(error.message, true);
  }
});

byId("audit-filter-button").addEventListener("click", async () => {
  auditPagination.cursors = [null];
  try {
    await refreshAuditPage();
    showMessage("Audit filters applied.");
  } catch (error) {
    showMessage(error.message, true);
  }
});
byId("audit-clear-button").addEventListener("click", async () => {
  byId("audit-entity-type").value = "";
  byId("audit-entity-id").value = "";
  auditPagination.cursors = [null];
  try {
    await refreshAuditPage();
    showMessage("Audit filters cleared.");
  } catch (error) {
    showMessage(error.message, true);
  }
});
byId("audit-previous").addEventListener("click", async () => {
  if (auditPagination.cursors.length <= 1) return;
  auditPagination.cursors.pop();
  try { await refreshAuditPage(); } catch (error) { showMessage(error.message, true); }
});
byId("audit-next").addEventListener("click", async () => {
  if (!auditPagination.nextCursor) return;
  auditPagination.cursors.push(auditPagination.nextCursor);
  try { await refreshAuditPage(); } catch (error) {
    auditPagination.cursors.pop();
    showMessage(error.message, true);
  }
});

byId("incident-filter-button").addEventListener("click", async () => {
  incidentPagination.cursors = [null];
  try {
    await refresh();
    showMessage("Incident filters applied.");
  } catch (error) {
    showMessage(error.message, true);
  }
});
byId("incident-previous").addEventListener("click", async () => {
  if (incidentPagination.cursors.length <= 1) return;
  incidentPagination.cursors.pop();
  try {
    await refresh();
  } catch (error) {
    showMessage(error.message, true);
  }
});
byId("incident-next").addEventListener("click", async () => {
  if (!incidentPagination.nextCursor) return;
  incidentPagination.cursors.push(incidentPagination.nextCursor);
  try {
    await refresh();
  } catch (error) {
    incidentPagination.cursors.pop();
    showMessage(error.message, true);
  }
});

refresh().catch((error) => showMessage(error.message, true));
