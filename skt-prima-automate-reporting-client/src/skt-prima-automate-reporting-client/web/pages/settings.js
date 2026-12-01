"use strict";
// Settings page: grids and forms are built from /api/schema, so the same page serves the
// client and the server. Kept identical in both packages.

const state = { schema: null, table: null, rows: [], selectedId: null, uploadAction: null };
const $ = (id) => document.getElementById(id);

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({ ok: false, error: `HTTP ${response.status}` }));
  if (!data.ok) throw new Error(data.error || "The request failed.");
  return data;
}

function setStatus(text) { $("status").textContent = text; }

function showMessage(text, title = "Settings") {
  $("message-title").textContent = title;
  $("message-text").textContent = text;
  $("message-box").showModal();
}
$("message-ok").onclick = $("message-close").onclick = () => $("message-box").close();

async function run(label, action) {
  setStatus(`${label}...`);
  try {
    const result = await action();
    setStatus(`${label}: done`);
    return result;
  } catch (error) {
    setStatus(`${label}: failed`);
    showMessage(error.message, label);
    return null;
  }
}

// region TABS / GRID
function renderTabs() {
  const tabs = $("tabs");
  tabs.replaceChildren();
  for (const table of state.schema.tables) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = table.label;
    button.className = table.name === state.table?.name ? "tab current" : "tab";
    button.onclick = () => selectTable(table.name);
    tabs.append(button);
  }
}

async function selectTable(name) {
  state.table = state.schema.tables.find((table) => table.name === name);
  state.selectedId = null;
  closeEditor();
  renderTabs();
  $("table-title").textContent = state.table.label;
  $("table-note").textContent = state.table.note || "";
  $("table-note").hidden = !state.table.note;
  $("new-button").hidden = !state.table.can_create;
  $("delete-button").hidden = !state.table.can_delete;
  await loadRows();
}

async function loadRows() {
  const data = await run(`Loading ${state.table.label}`, () => api(`/api/rows?table=${encodeURIComponent(state.table.name)}`));
  state.rows = data ? data.rows : [];
  renderGrid();
}

function optionLabel(column, value) {
  if (value === null || value === undefined) return "";
  const option = column.options.find((item) => String(item.value) === String(value));
  return option ? option.label : String(value);
}

function renderGrid() {
  const columns = state.table.columns.filter((column) => column.in_grid);
  const grid = $("grid");
  grid.replaceChildren();
  const head = grid.createTHead().insertRow();
  head.append(Object.assign(document.createElement("th"), { className: "row-header" }));
  for (const column of columns) head.append(Object.assign(document.createElement("th"), { textContent: column.label }));
  const body = grid.createTBody();
  for (const row of state.rows) {
    const tr = body.insertRow();
    tr.className = row.id === state.selectedId ? "current" : "";
    tr.append(Object.assign(document.createElement("th"), { className: "row-header" }));
    for (const column of columns) {
      const cell = tr.insertCell();
      const value = column.type === "select" ? optionLabel(column, row[column.name]) : row[column.name];
      cell.textContent = value === null || value === undefined ? "" : String(value);
      if (column.type === "int" || column.type === "real") cell.className = "number";
    }
    tr.onclick = () => { state.selectedId = row.id; renderGrid(); if (state.table.can_edit) openEditor(row); };
  }
  if (!state.rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = columns.length + 1;
    cell.className = "empty";
    cell.textContent = "No rows.";
  }
  $("delete-button").disabled = state.selectedId === null;
}
// endregion

// region EDITOR
function openEditor(row) {
  const form = $("editor-form");
  form.replaceChildren();
  form.dataset.id = row ? row.id : "";
  $("editor-title").textContent = row ? `Edit ${state.table.label} #${row.id}` : `New ${state.table.label}`;
  for (const column of state.table.columns) {
    const id = `field-${column.name}`;
    const label = Object.assign(document.createElement("label"), { htmlFor: id, textContent: column.label + (column.required ? " *" : "") });
    let input;
    if (column.type === "select") {
      input = document.createElement("select");
      input.append(new Option("", ""));
      for (const option of column.options) input.append(new Option(option.label, option.value));
    } else if (column.type === "textarea") {
      input = document.createElement("textarea");
      input.rows = 6;
    } else {
      input = document.createElement("input");
      input.type = column.type === "password" ? "password" : column.type === "date" ? "date" : "text";
    }
    input.id = id;
    input.name = column.name;
    input.disabled = column.readonly;
    const value = row ? row[column.name] : null;
    input.value = value === null || value === undefined ? "" : String(value);
    const wrapper = document.createElement("div");
    wrapper.append(input);
    if (column.note) wrapper.append(Object.assign(document.createElement("div"), { className: "note", textContent: column.note }));
    form.append(label, wrapper);
  }
  $("editor").hidden = false;
  $("editor").scrollIntoView({ block: "nearest" });
}

function closeEditor() { $("editor").hidden = true; }

async function saveEditor() {
  const form = $("editor-form");
  const row = { _id: form.dataset.id || null };
  for (const column of state.table.columns) {
    if (!column.readonly) row[column.name] = form.elements[column.name].value;
  }
  const result = await run(`Saving ${state.table.label}`, () => api("/api/save", { table: state.table.name, row }));
  if (result) {
    state.selectedId = result.id;
    closeEditor();
    await reloadSchema();
    await loadRows();
  }
}

async function deleteSelected() {
  if (state.selectedId === null) return;
  if (!confirm(`Delete ${state.table.label} #${state.selectedId}?`)) return;
  const result = await run(`Deleting ${state.table.label}`, () => api("/api/delete", { table: state.table.name, id: state.selectedId }));
  if (result) {
    state.selectedId = null;
    closeEditor();
    await reloadSchema();
    await loadRows();
  }
}
// endregion

// region ACTIONS
function renderActions() {
  const box = $("actions");
  box.replaceChildren();
  $("actions-box").hidden = !state.schema.actions.length;
  for (const action of state.schema.actions) {
    const button = Object.assign(document.createElement("button"), { type: "button", textContent: action.label, title: action.note || "" });
    button.onclick = () => runAction(action);
    box.append(button);
  }
}

async function runAction(action) {
  if (action.kind === "download") {
    window.location.href = action.endpoint;
    setStatus(`${action.label}: downloading`);
    return;
  }
  if (action.kind === "upload") {
    state.uploadAction = action;
    $("upload-input").value = "";
    $("upload-input").click();
    return;
  }
  const result = await run(action.label, () => api(action.endpoint, {}));
  if (result) showResult(action, result);
}

$("upload-input").onchange = async () => {
  const file = $("upload-input").files[0];
  const action = state.uploadAction;
  if (!file || !action) return;
  const content = await file.text();
  const result = await run(action.label, () => api(action.endpoint, { file_name: file.name, content }));
  if (result) {
    showResult(action, result);
    await reloadSchema();
    if (state.table) await loadRows();
  }
};

function showResult(action, result) {
  const lines = result.lines || (result.message ? [result.message] : ["Done."]);
  const output = $("check-output");
  output.textContent = lines.join("\n");
  output.hidden = false;
  if (result.message && !result.lines) showMessage(result.message, action.label);
}
// endregion

async function reloadSchema() {
  const data = await run("Loading", () => api("/api/schema"));
  if (!data) return;
  state.schema = data;
  if (state.table) state.table = data.tables.find((table) => table.name === state.table.name) || data.tables[0];
  document.title = data.title;
  $("status-title").textContent = data.title;
  renderActions();
  renderTabs();
}

$("new-button").onclick = () => { state.selectedId = null; renderGrid(); openEditor(null); };
$("delete-button").onclick = deleteSelected;
$("reload-button").onclick = async () => { await reloadSchema(); await loadRows(); };
$("cancel-button").onclick = closeEditor;
$("save-button").onclick = saveEditor;

(async () => {
  await reloadSchema();
  if (state.schema && state.schema.tables.length) await selectTable(state.schema.tables[0].name);
})();
