"use strict";
const byId = (id) => document.getElementById(id);
const messageBox = byId("app-message");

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
      cell.textContent = "Complete or cancel dispatch first";
    } else if (next) {
      cell.append(actionButton(next.replaceAll("_", " "), () => changeIncidentStatus(incident.id, next), incident.id));
    } else {
      cell.textContent = "—";
    }
  }
}
function renderUnits(items) {
  const body = byId("unit-rows"); body.replaceChildren();
  if (!items.length) {
    const row = body.insertRow(), cell = row.insertCell();
    cell.colSpan = 4; cell.className = "empty-state"; cell.textContent = "No units registered."; return;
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
function renderBars(containerId, counts) {
  const container = byId(containerId); container.replaceChildren();
  const entries = Object.entries(counts);
  const maximum = Math.max(1, ...entries.map(([, count]) => count));
  for (const [label, count] of entries) {
    const row = element("div", undefined, "bar-row");
    const name = element("span", label.replaceAll("_", " "), "bar-label");
    const track = element("span", undefined, "bar-track");
    const fill = element("span", undefined, "bar-fill");
    fill.style.width = (count / maximum * 100) + "%";
    track.append(fill);
    row.append(name, track, element("strong", count, "bar-count"));
    container.append(row);
  }
  if (!entries.length) container.append(element("p", "No aggregate data available.", "helper"));
}
function renderTrend(items) {
  const chart = byId("incident-trend"); chart.replaceChildren();
  const maximum = Math.max(1, ...items.map((item) => item.count));
  for (const item of items) {
    const column = element("div", undefined, "trend-column");
    column.setAttribute("role", "img");
    column.setAttribute("aria-label", item.date + ": " + item.count + " incidents");
    column.title = item.date + ": " + item.count + " incidents";
    const bar = element("span", undefined, "trend-bar");
    bar.style.height = (item.count ? Math.max(4, item.count / maximum * 100) : 0) + "%";
    column.append(bar);
    chart.append(column);
  }
  byId("trend-start").textContent = items[0]?.date || "";
  byId("trend-end").textContent = items[items.length - 1]?.date || "";
}
function renderAnalytics(data) {
  byId("analytics-total-incidents").textContent = String(data.incidents.total);
  byId("analytics-active-dispatches").textContent = String(data.dispatches.active);
  byId("analytics-completion-rate").textContent = data.dispatches.completion_rate_percent + "%";
  byId("analytics-unit-utilization").textContent = data.units.utilization_percent + "%";
  byId("analytics-period-label").textContent = data.period.from + " to " + data.period.through;
  renderBars("severity-bars", data.incidents.by_severity);
  renderBars("dispatch-status-bars", data.dispatches.by_status);
  renderTrend(data.incidents.daily);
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
async function refresh() {
  const days = byId("analytics-days").value || "30";
  const [summary, incidents, units, dispatches, audit, analytics] = await Promise.all([
    request("/api/summary"), request("/api/incidents"), request("/api/units"),
    request("/api/dispatches"), request("/api/audit?limit=50"),
    request("/api/analytics?days=" + encodeURIComponent(days)),
  ]);
  byId("metric-open").textContent = String(summary.incidents.reported + summary.incidents.acknowledged);
  byId("metric-dispatched").textContent = String(summary.incidents.dispatched);
  byId("metric-available").textContent = String(summary.units.available);
  byId("metric-assigned").textContent = String(summary.units.assigned);
  const activeDispatchIncidentIds = new Set(
    dispatches.items
      .filter((dispatch) => ["assigned", "en_route", "on_scene"].includes(dispatch.status))
      .map((dispatch) => dispatch.incident_id),
  );
  renderIncidents(incidents.items, activeDispatchIncidentIds); renderUnits(units.items); renderDispatches(dispatches.items); renderAudit(audit.items);
  renderAnalytics(analytics);
  fillSelect(byId("dispatch-incident"), incidents.items.filter((item) => ["acknowledged", "dispatched"].includes(item.status)),
    "Select acknowledged incident", (item) => item.kind + " · " + item.location);
  fillSelect(byId("dispatch-unit"), units.items.filter((item) => item.status === "available"),
    "Select available unit", (item) => item.name + " · " + item.unit_type);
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
  await runAction(() => request("/api/dispatches/" + encodeURIComponent(id) + "/status",
    { method:"PATCH", body:JSON.stringify({ status }) }), "Dispatch status updated to " + status + ".");
}
byId("incident-form").addEventListener("submit", async (event) => {
  event.preventDefault(); const form = event.currentTarget, data = Object.fromEntries(new FormData(form));
  await runFormAction(form, async () => {
    await request("/api/incidents", { method:"POST", body:JSON.stringify(data) });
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
refresh().catch((error) => showMessage(error.message, true));

byId("analytics-days").addEventListener("change", () => {
  refresh().catch((error) => showMessage(error.message, true));
});
