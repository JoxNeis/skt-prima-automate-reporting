"use strict";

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

function openMessageBox(text, title, okLabel, canCancel) {
  const box = $("message-box");
  $("message-title").textContent = title;
  $("message-text").textContent = text;
  $("message-ok").textContent = okLabel;
  $("message-ok").className = canCancel ? "danger" : "default";
  $("message-cancel").hidden = !canCancel;
  box.returnValue = "";
  box.showModal();
  return new Promise((resolve) => { box.onclose = () => resolve(box.returnValue === "ok"); });
}
function showMessage(text, title = "Settings") { openMessageBox(text, title, "OK", false); }
function askToConfirm(text, title, okLabel) { return openMessageBox(text, title, okLabel, true); }
$("message-ok").onclick = () => $("message-box").close("ok");
$("message-cancel").onclick = () => $("message-box").close("");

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

function renderTabs() {
  const tabs = $("tabs");
  tabs.replaceChildren();
  for (const table of state.schema.tables) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = table.label;
    button.className = table.name === state.table?.name ? "tab current" : "tab";
    if (table.name === state.table?.name) button.setAttribute("aria-current", "page");
    button.onclick = () => selectTable(table.name);
    tabs.append(button);
  }
}

async function selectTable(name) {
  state.table = state.schema.tables.find((table) => table.name === name);
  state.selectedId = null;
  closeEditor();
  renderTabs();
  $("tabs").querySelector(".current").scrollIntoView({ block: "nearest", inline: "center" });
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
  const isNumber = (column) => column.type === "int" || column.type === "real";
  for (const column of columns) {
    head.append(Object.assign(document.createElement("th"), { textContent: column.label, className: isNumber(column) ? "number" : "" }));
  }
  const body = grid.createTBody();
  for (const row of state.rows) {
    const tr = body.insertRow();
    tr.className = row.id === state.selectedId ? "current" : "";
    tr.tabIndex = 0;
    for (const column of columns) {
      const cell = tr.insertCell();
      const value = column.type === "select" ? optionLabel(column, row[column.name]) : row[column.name];
      cell.textContent = value === null || value === undefined ? "" : String(value);
      cell.dataset.label = column.label;
      if (isNumber(column)) cell.className = "number";
    }
    tr.onclick = () => { state.selectedId = row.id; renderGrid(); if (state.table.can_edit) openEditor(row); };
    tr.onkeydown = (event) => { if (event.key === "Enter") tr.onclick(); };
  }
  if (!state.rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = columns.length;
    cell.className = "empty";
    cell.textContent = state.table.can_create ? "No rows yet. Tap New to add one." : "No rows yet.";
  }
  $("delete-button").disabled = state.selectedId === null;
}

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
      if (column.type === "int") input.inputMode = "numeric";
      if (column.type === "real") input.inputMode = "decimal";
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
  $("editor").scrollIntoView({ block: "start" });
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
  const name = `${state.table.label} #${state.selectedId}`;
  if (!await askToConfirm(`Delete ${name}?`, "Delete", "Delete")) return;
  const result = await run(`Deleting ${state.table.label}`, () => api("/api/delete", { table: state.table.name, id: state.selectedId }));
  if (result) {
    state.selectedId = null;
    closeEditor();
    await reloadSchema();
    await loadRows();
  }
}

function renderActions() {
  const box = $("actions");
  box.replaceChildren();
  $("actions-box").hidden = !state.schema.actions.length;
  for (const action of state.schema.actions) {
    const button = Object.assign(document.createElement("button"), { type: "button", textContent: action.label });
    button.onclick = () => runAction(action);
    const item = document.createElement("div");
    item.append(button);
    if (action.note) item.append(Object.assign(document.createElement("p"), { className: "note", textContent: action.note }));
    box.append(item);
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
  output.replaceChildren(...lines.map((line) => Object.assign(document.createElement("div"), {
    textContent: line, className: line.startsWith("OK ") ? "ok" : line.startsWith("FIX ") ? "fix" : "",
  })));
  output.hidden = false;
  if (result.message && !result.lines) showMessage(result.message, action.label);
}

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
