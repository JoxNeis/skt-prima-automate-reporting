// Shared helpers of the settings pages: status strip, message box, unsaved marks, API calls
// and an editable grid (like a DataGridView).
"use strict";

const ICONS = {
  error: '<svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="15" fill="#e81123"/><path d="M10.5 10.5l11 11M21.5 10.5l-11 11" stroke="#fff" stroke-width="2.4"/></svg>',
  warning: '<svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2L31 29H1z" fill="#ffc83d" stroke="#c19400"/><path d="M16 11v10" stroke="#000" stroke-width="2.6"/><circle cx="16" cy="25" r="1.6"/></svg>',
  info: '<svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="15" fill="#0078d7"/><path d="M16 14v10" stroke="#fff" stroke-width="2.6"/><circle cx="16" cy="9.5" r="1.7" fill="#fff"/></svg>',
};

const element = (id) => document.getElementById(id);

function setStatus(text) {
  element("status-text").textContent = text;
}

// Like MessageBox.Show: the icons come from ICONS, the text is set as plain text.
function showMessageBox(text, kind = "error") {
  const box = element("message-box");
  element("message-icon").innerHTML = ICONS[kind];
  element("message-text").textContent = text;
  if (!box.open) box.showModal();
  box.querySelector(".footer button").focus();
}

function timeNow() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

// region UNSAVED SECTIONS
const sections = {};

// Registers a fieldset: a "*" is added to its legend while it has unsaved changes.
function registerSection(key, fieldsetId, legendId) {
  const legend = element(legendId);
  sections[key] = { legend, name: legend.textContent, unsaved: false };
  element(fieldsetId).addEventListener("input", () => setUnsaved(key, true));
  element(fieldsetId).addEventListener("change", () => setUnsaved(key, true));
}

function setUnsaved(key, unsaved) {
  const section = sections[key];
  section.unsaved = unsaved;
  section.legend.textContent = unsaved ? `${section.name} *` : section.name;
  const anyUnsaved = Object.values(sections).some((item) => item.unsaved);
  const title = document.title.replace(/ \*$/, "");
  document.title = anyUnsaved ? `${title} *` : title;
}

window.addEventListener("beforeunload", (event) => {
  if (Object.values(sections).some((item) => item.unsaved)) event.preventDefault();
});
// endregion

// region API
async function callApi(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    throw new Error("The settings window isn't running. Start it again with its .bat file.");
  }
  let data;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error(`Unexpected answer from the settings window (HTTP ${response.status}).`);
  }
  if (!data.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

// Saves one section and shows the result. Returns true when it was saved.
async function saveSection(key, label, path, body) {
  setStatus(`Saving ${label}...`);
  try {
    const result = await callApi(path, body);
    setUnsaved(key, false);
    setStatus(`${result.message} (${timeNow()})`);
    if (result.warnings && result.warnings.length) showMessageBox(result.warnings.join("\n\n"), "warning");
    return true;
  } catch (error) {
    setStatus(`${label} not saved.`);
    showMessageBox(error.message, "error");
    return false;
  }
}

// Shows a message and disables the page when it can't reach its server. Returns the state.
async function loadState(path, batFile) {
  document.querySelectorAll("#message-box [data-close]").forEach((button) => {
    button.addEventListener("click", () => element("message-box").close());
  });
  if (location.protocol === "file:") {
    disableAll();
    setStatus("Not connected.");
    showMessageBox(
      `This page can't read or save the config when opened directly. Double-click ${batFile} instead.`,
      "warning",
    );
    return null;
  }
  try {
    const state = await callApi(path);
    element("config-file").textContent = state.config_file;
    return state;
  } catch (error) {
    disableAll();
    setStatus("Not loaded.");
    showMessageBox(`${error.message}\n\nFix the file by hand, then reload this page.`, "error");
    return null;
  }
}

function disableAll() {
  document.querySelectorAll(".form button, .form input, .form select").forEach((control) => { control.disabled = true; });
}
// endregion

// region NUMBERS
// Empty or invalid cells are sent as null, so the server's message names the field.
function readNumber(input) {
  const text = input.value.trim().replace(",", ".");
  if (text === "") return null;
  const number = Number(text);
  return Number.isFinite(number) ? number : null;
}

function formatNumber(value) {
  return String(Math.round(value * 10000) / 10000);
}
// endregion

// region GRID
// An editable table. columns: [{ field, label, type: "text" | "number" | "select",
// options: () => [{ value, label }], validate: (value, row) => bool }].
class Grid {
  constructor(tbody, columns, removeButton, onSelect = () => {}) {
    this.tbody = tbody;
    this.columns = columns;
    this.removeButton = removeButton;
    this.onSelect = onSelect;
    this.current = null;
    tbody.addEventListener("input", (event) => this._changed(event));
    tbody.addEventListener("change", (event) => this._changed(event));
    removeButton.addEventListener("click", () => this.removeSelected());
  }

  _changed(event) {
    const row = event.target.closest("tr");
    if (row) { this.validate(row); this.onSelect(row); }
  }

  addRow(values = {}) {
    const row = document.createElement("tr");
    const header = document.createElement("th");
    header.className = "row-header";
    row.append(header);
    for (const column of this.columns) {
      const cell = document.createElement("td");
      cell.dataset.field = column.field;
      let input;
      if (column.type === "select") {
        input = document.createElement("select");
        const current = values[column.field] ?? "";
        const options = column.options();
        if (current && !options.some((option) => option.value === current)) {
          options.unshift({ value: current, label: `${current} (not in brand settings)` });
        }
        input.append(new Option("", ""));
        for (const option of options) input.append(new Option(option.label, option.value));
        input.value = current;
      } else {
        input = document.createElement("input");
        input.type = "text";
        input.spellcheck = false;
        input.autocomplete = "off";
        input.value = values[column.field] ?? "";
        if (column.type === "number") { cell.className = "number"; input.inputMode = "decimal"; }
      }
      input.setAttribute("aria-label", column.label);
      cell.append(input);
      row.append(cell);
    }
    row.addEventListener("focusin", () => this.select(row));
    row.addEventListener("mousedown", (event) => {
      if (event.target === header) { this.select(row); event.preventDefault(); }
    });
    this.tbody.append(row);
    this.validate(row);
    return row;
  }

  value(row, field) {
    const input = row.querySelector(`td[data-field="${field}"] input, td[data-field="${field}"] select`);
    const column = this.columns.find((item) => item.field === field);
    return column.type === "number" ? readNumber(input) : input.value.trim();
  }

  validate(row) {
    for (const column of this.columns) {
      const value = this.value(row, column.field);
      const valid = column.validate ? column.validate(value, row) : value !== "" && value !== null;
      row.querySelector(`td[data-field="${column.field}"]`).classList.toggle("invalid", !valid);
    }
  }

  select(row) {
    if (this.current) this.current.classList.remove("current");
    this.current = row;
    if (row) row.classList.add("current");
    this.removeButton.disabled = !row;
    this.onSelect(row);
  }

  removeSelected() {
    if (!this.current) return;
    const next = this.current.nextElementSibling || this.current.previousElementSibling;
    this.current.remove();
    this.select(null);
    this.tbody.dispatchEvent(new Event("input", { bubbles: true }));
    if (next) next.querySelector("input, select").focus();
  }

  clear() {
    this.tbody.replaceChildren();
    this.select(null);
  }

  rows() {
    return [...this.tbody.querySelectorAll("tr")];
  }
}
// endregion
