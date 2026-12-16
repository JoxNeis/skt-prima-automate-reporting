"use strict";

const state = {
  schema: null, table: null, rows: [], selectedId: null, uploadAction: null,
  editing: null,   // the grid cell being edited
  saving: null,    // a promise while a cell is being saved
};
const $ = (id) => document.getElementById(id);
const EDIT_KEYS = "Enter saves, Esc cancels, Tab saves and moves to the next cell. Clicking elsewhere also saves.";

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
function showMessage(text, title = "Settings") { return openMessageBox(text, title, "OK", false); }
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
    await showMessage(error.message, label);
    return null;
  }
}

// ---- Tables and the grid ----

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

// Saves the cell being edited (if any) and waits for it, before the grid is replaced.
// A value that couldn't be saved (its error was shown) is dropped.
async function settle() {
  if (state.editing) await finishEdit(true, null, true);
  if (state.saving) await state.saving;
  if (state.editing && !state.editing.busy) {
    restoreCell(state.editing);
    state.editing = null;
  }
}

async function selectTable(name) {
  await settle();
  state.table = state.schema.tables.find((table) => table.name === name);
  state.selectedId = null;
  renderTabs();
  $("tabs").querySelector(".current").scrollIntoView({ block: "nearest", inline: "center" });
  $("table-title").textContent = state.table.label;
  $("table-note").textContent = state.table.note || "";
  $("table-note").hidden = !state.table.note;
  $("new-button").hidden = !state.table.can_create;
  $("edit-button").hidden = !state.table.can_edit;
  $("delete-button").hidden = !state.table.can_delete;
  await loadRows();
}

async function loadRows() {
  const data = await run(`Loading ${state.table.label}`,
    () => api(`/api/rows?table=${encodeURIComponent(state.table.name)}`));
  state.rows = data ? data.rows : [];
  if (!state.rows.some((row) => row.id === state.selectedId)) state.selectedId = null;
  renderGrid();
  showHint(null);
}

function optionLabel(column, value) {
  if (value === null || value === undefined) return "";
  const option = column.options.find((item) => String(item.value) === String(value));
  return option ? option.label : String(value);
}

function shownValue(column, row) {
  const value = row[column.name];
  if (column.type === "select") return optionLabel(column, value);
  if (column.type === "password") return value ? "********" : "";
  return value === null || value === undefined ? "" : String(value);
}

function inputValue(value) { return value === null || value === undefined ? "" : String(value); }
function isNumber(column) { return column.type === "int" || column.type === "real"; }
function gridColumns() { return state.table.columns.filter((column) => column.in_grid); }
function canEditCell(column) { return state.table.can_edit && !column.readonly && column.type !== "textarea"; }
function editableColumns() { return gridColumns().filter(canEditCell); }
function columnNamed(name) { return state.table.columns.find((column) => column.name === name); }

function renderGrid() {
  const columns = gridColumns();
  const editable = columns.some(canEditCell);
  const grid = $("grid");
  grid.replaceChildren();
  grid.classList.toggle("editable-grid", editable);
  const head = grid.createTHead().insertRow();
  for (const column of columns) {
    const th = document.createElement("th");
    th.textContent = column.label + (column.required && canEditCell(column) ? " *" : "");
    th.className = [isNumber(column) ? "number" : "", column.note ? "has-note" : ""].join(" ").trim();
    if (column.note) th.title = column.note;
    head.append(th);
  }
  const body = grid.createTBody();
  for (const row of state.rows) {
    const tr = body.insertRow();
    tr.dataset.id = String(row.id);
    tr.className = row.id === state.selectedId ? "current" : "";
    if (!editable) {
      tr.tabIndex = 0;
      tr.onclick = () => selectRow(row.id);
      tr.onkeydown = (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); selectRow(row.id); }
      };
    }
    for (const column of columns) {
      const cell = tr.insertCell();
      cell.textContent = shownValue(column, row);
      cell.dataset.label = column.label;
      cell.dataset.column = column.name;
      const classes = isNumber(column) ? ["number"] : [];
      if (canEditCell(column)) {
        classes.push("editable");
        cell.tabIndex = 0;
        cell.title = column.note ? `${column.label}: ${column.note}` : `Click to change ${column.label}`;
        // Editing starts when the button goes down, not on the full click: saving the previous cell
        // redraws the grid, and a click whose press and release land on different elements is lost.
        cell.onmousedown = (event) => {
          if (event.button !== 0) return;
          if (state.editing && state.editing.cell === cell) return;   // moving the caret in the open input
          event.preventDefault();   // the clicked cell's input takes the focus
          beginEdit(row.id, column.name);
        };
        cell.onkeydown = (event) => onCellKey(event, row.id, column.name);
      } else if (editable) {
        cell.onclick = () => selectRow(row.id);
      }
      cell.className = classes.join(" ");
    }
  }
  if (!state.rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = Math.max(columns.length, 1);
    cell.className = "empty";
    cell.textContent = state.table.can_create ? "No rows yet. Click New to add one." : "No rows yet.";
  }
  updateToolbar();
}

function selectRow(id) {
  state.selectedId = id;
  for (const tr of $("grid").tBodies[0]?.rows || []) tr.classList.toggle("current", tr.dataset.id === String(id));
  updateToolbar();
}

function updateToolbar() {
  const selected = state.selectedId !== null;
  $("delete-button").disabled = !selected;
  $("edit-button").disabled = !selected;
}

function findCell(rowId, columnName) {
  const tr = [...($("grid").tBodies[0]?.rows || [])].find((item) => item.dataset.id === String(rowId));
  return tr ? [...tr.cells].find((cell) => cell.dataset.column === columnName) || null : null;
}

function focusCell(rowId, columnName) {
  const cell = findCell(rowId, columnName);
  if (cell) cell.focus();
}

function showHint(column) {
  const hint = $("cell-hint");
  if (column) {
    const required = column.required ? " (required)" : "";
    hint.textContent = `${column.label}${required}${column.note ? ": " + column.note : ""}\n${EDIT_KEYS}`;
  } else if (state.table && editableColumns().length) {
    hint.textContent = "Click a cell to change it, or select it and start typing. "
      + "Edit all fields shows every field of the selected row, with its notes.";
  } else {
    hint.textContent = state.table && state.table.can_delete ? "Read-only. Click a row to select it." : "Read-only.";
  }
}

// The next editable cell: by column (Tab, Left/Right, wrapping to the next row) or by row (Up/Down).
function neighbour(rowId, columnName, step, byRow) {
  const columns = editableColumns();
  const rowIndex = state.rows.findIndex((row) => row.id === rowId);
  if (byRow) {
    const next = state.rows[rowIndex + step];
    return next ? { rowId: next.id, columnName } : null;
  }
  let index = columns.findIndex((column) => column.name === columnName) + step;
  let target = rowIndex;
  if (index >= columns.length) { index = 0; target += 1; }
  if (index < 0) { index = columns.length - 1; target -= 1; }
  const next = state.rows[target];
  return next && columns[index] ? { rowId: next.id, columnName: columns[index].name } : null;
}

function onCellKey(event, rowId, columnName) {
  const moves = { ArrowRight: [1, false], ArrowLeft: [-1, false], ArrowDown: [1, true], ArrowUp: [-1, true] };
  if (event.key === "Enter" || event.key === "F2") {
    event.preventDefault();
    beginEdit(rowId, columnName);
  } else if (moves[event.key]) {
    event.preventDefault();
    const target = neighbour(rowId, columnName, ...moves[event.key]);
    if (target) { selectRow(target.rowId); focusCell(target.rowId, target.columnName); }
  } else if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
    const column = columnNamed(columnName);
    if (column && column.type !== "select" && column.type !== "date") {
      event.preventDefault();
      beginEdit(rowId, columnName, event.key);
    }
  }
}

// ---- Editing a cell in the grid ----

function createInput(column, value) {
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
  input.name = column.name;
  input.value = inputValue(value);
  return input;
}

async function beginEdit(rowId, columnName, typed) {
  if (state.editing && state.editing.rowId === rowId && state.editing.column.name === columnName) return;
  await settle();
  const row = state.rows.find((item) => item.id === rowId);
  const column = columnNamed(columnName);
  const cell = findCell(rowId, columnName);
  if (!row || !column || !cell || !canEditCell(column)) return;

  selectRow(rowId);
  const input = createInput(column, row[column.name]);
  input.classList.add("cell-input");
  input.setAttribute("aria-label", column.label);
  const edit = { rowId, column, cell, input, table: state.table.name, original: input.value, busy: false };
  state.editing = edit;
  cell.classList.add("editing");
  cell.replaceChildren(input);
  showHint(column);
  input.focus();
  if (typed !== undefined) {
    input.value = typed;
  } else if (input.select && input.type !== "date") {
    input.select();
  }

  let changedByKeys = false;
  input.onkeydown = (event) => {
    if (event.key === "Enter" && !event.altKey) {
      event.preventDefault();
      finishEdit(true, null);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      finishEdit(false, null);
    } else if (event.key === "Tab") {
      event.preventDefault();
      finishEdit(true, event.shiftKey ? -1 : 1);
    } else if (input.tagName === "SELECT" && event.key.startsWith("Arrow")) {
      changedByKeys = true;
    }
  };
  input.onblur = () => { if (state.editing === edit && !edit.busy) finishEdit(true, null, true); };
  if (input.tagName === "SELECT") {
    // A choice picked with the mouse saves at once; one picked with the arrow keys is saved by Enter or Tab.
    input.onchange = () => { if (!changedByKeys) finishEdit(true, null); changedByKeys = false; };
  }
}

function restoreCell(edit) {
  const row = state.rows.find((item) => item.id === edit.rowId);
  edit.cell.classList.remove("editing", "saving", "invalid");
  edit.cell.textContent = row ? shownValue(edit.column, row) : "";
}

// Ends the cell edit. save=false (Esc) or an unchanged value only closes it. move: -1/1 = previous/next cell.
async function finishEdit(save, move, fromBlur = false) {
  const edit = state.editing;
  if (!edit || edit.busy) return;
  const value = edit.input.value;
  if (!save || value === edit.original) {
    state.editing = null;
    restoreCell(edit);
    showHint(null);
    if (move) {
      const target = neighbour(edit.rowId, edit.column.name, move, false);
      if (target) beginEdit(target.rowId, target.columnName);
    } else if (!fromBlur) {
      edit.cell.focus();
    }
    return;
  }
  const savedId = await saveCell(edit, value);
  if (savedId === null) return;
  if (move) {
    const target = neighbour(savedId, edit.column.name, move, false);
    if (target) beginEdit(target.rowId, target.columnName);
    else focusCell(savedId, edit.column.name);
  } else if (!fromBlur) {
    focusCell(savedId, edit.column.name);
  }
}

// Saves the whole row with the cell's new value. Returns the row's id, or null if it wasn't saved
// (the cell then stays open with the typed value, to fix it or press Esc).
async function saveCell(edit, value) {
  let release;
  state.saving = new Promise((resolve) => { release = resolve; });
  edit.busy = true;
  edit.input.disabled = true;
  edit.cell.classList.add("saving");
  const label = `Saving ${edit.column.label}`;
  setStatus(`${label}...`);
  try {
    const row = state.rows.find((item) => item.id === edit.rowId) || {};
    const values = { _id: edit.rowId };
    for (const column of state.table.columns) {
      if (!column.readonly) values[column.name] = column.name === edit.column.name ? value : inputValue(row[column.name]);
    }
    let result;
    try {
      result = await api("/api/save", { table: edit.table, row: values });
    } catch (error) {
      setStatus(`${label}: failed`);
      await showMessage(error.message, `${label} (${state.table.label})`);
      edit.busy = false;
      edit.input.disabled = false;
      edit.cell.classList.remove("saving");
      edit.cell.classList.add("invalid");
      edit.input.focus();
      return null;
    }
    state.editing = null;
    state.selectedId = result.id;
    await reloadSchema(false);   // the choices of other tables' columns may have changed
    await loadRows();
    setStatus(`Saved ${edit.column.label}`);
    return result.id;
  } finally {
    state.saving = null;
    release();
  }
}

// ---- The full form (New, Edit all fields) ----

function openEditor(row) {
  const fields = $("editor-fields");
  fields.replaceChildren();
  $("editor-form").dataset.id = row ? row.id : "";
  $("editor-title").textContent = row ? `Edit ${state.table.label} #${row.id}` : `New ${state.table.label}`;
  for (const column of state.table.columns) {
    const id = `field-${column.name}`;
    const label = Object.assign(document.createElement("label"),
      { htmlFor: id, textContent: column.label + (column.required ? " *" : "") });
    const input = createInput(column, row ? row[column.name] : null);
    input.id = id;
    input.disabled = column.readonly;
    const wrapper = document.createElement("div");
    wrapper.append(input);
    if (column.note) wrapper.append(Object.assign(document.createElement("div"), { className: "note", textContent: column.note }));
    fields.append(label, wrapper);
  }
  $("editor").showModal();
  fields.scrollTop = 0;
  const first = fields.querySelector("input:not(:disabled), select:not(:disabled), textarea:not(:disabled)");
  if (first) first.focus();
}

$("editor-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = $("editor-form");
  const row = { _id: form.dataset.id || null };
  for (const column of state.table.columns) {
    if (!column.readonly) row[column.name] = form.elements[column.name].value;
  }
  const result = await run(`Saving ${state.table.label}`, () => api("/api/save", { table: state.table.name, row }));
  if (result) {
    state.selectedId = result.id;
    $("editor").close();
    await reloadSchema();
    await loadRows();
  }
};
$("cancel-button").onclick = () => $("editor").close();

async function deleteSelected() {
  await settle();
  if (state.selectedId === null) return;
  const name = `${state.table.label} #${state.selectedId}`;
  if (!await askToConfirm(`Delete ${name}?`, "Delete", "Delete")) return;
  const result = await run(`Deleting ${state.table.label}`,
    () => api("/api/delete", { table: state.table.name, id: state.selectedId }));
  if (result) {
    state.selectedId = null;
    await reloadSchema();
    await loadRows();
  }
}

// ---- Actions ----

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
  await settle();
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
  if (result) {
    showResult(action, result);
    if (state.table) await loadRows();
  }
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
  $("check-output").replaceChildren(...lines.map((line) => Object.assign(document.createElement("div"), {
    textContent: line, className: line.startsWith("OK ") ? "ok" : line.startsWith("FIX ") ? "fix" : "",
  })));
  $("check-box").hidden = false;
  if (result.message && !result.lines) showMessage(result.message, action.label);
}
$("check-hide").onclick = () => { $("check-box").hidden = true; };

// redraw=false only updates the column choices: a cell saved because a tab or an action button was pressed
// must not replace that button before its click completes.
async function reloadSchema(redraw = true) {
  const data = await run("Loading", () => api("/api/schema"));
  if (!data) return;
  state.schema = data;
  if (state.table) state.table = data.tables.find((table) => table.name === state.table.name) || data.tables[0];
  document.title = data.title;
  $("status-title").textContent = data.title;
  if (redraw) {
    renderActions();
    renderTabs();
  }
}

$("new-button").onclick = async () => { await settle(); openEditor(null); };
$("edit-button").onclick = async () => {
  await settle();
  const row = state.rows.find((item) => item.id === state.selectedId);
  if (row) openEditor(row);
};
$("delete-button").onclick = deleteSelected;
$("reload-button").onclick = async () => { await settle(); await reloadSchema(); await loadRows(); };

(async () => {
  await reloadSchema();
  if (state.schema && state.schema.tables.length) await selectTable(state.schema.tables[0].name);
})();
