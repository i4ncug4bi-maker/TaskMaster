"use strict";

const $ = (id) => document.getElementById(id);
const nodes = {
  auth: $("auth-view"), workspace: $("workspace"), authForm: $("auth-form"), authError: $("auth-error"),
  taskForm: $("task-form"), taskDialog: $("task-dialog"), deleteDialog: $("delete-dialog"),
  taskList: $("task-list"), taskError: $("task-error"), dialogError: $("dialog-error"),
};
const state = { token: null, user: null, tasks: [], view: "all", authMode: "login", editing: null, deleting: null, generation: 0 };
const views = { all: ["Overview", "All tasks"], today: ["Today", "Due today"], overdue: ["Overdue", "Overdue tasks"], completed: ["Completed", "Completed tasks"] };
const priorityOrder = { High: 0, Medium: 1, Low: 2 };
let toastTimer;
let fetchSequence = 0;

function storageGet(store, key) { try { return store.getItem(key); } catch { return null; } }
function storageSet(store, key, value) { try { value === null ? store.removeItem(key) : store.setItem(key, value); } catch { /* unavailable storage remains optional */ } }
function errorText(error) { return error instanceof Error ? error.message : "Something went wrong. Please try again."; }
function showError(node, message = "") { node.textContent = message; node.hidden = !message; }
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 3500);
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  storageSet(localStorage, "taskmaster-theme", theme);
  document.querySelectorAll(".theme-toggle").forEach(btn => {
    const label = btn.querySelector(".theme-label");
    const icon = btn.querySelector(".nav-icon");
    if (label) {
      label.textContent = theme === "dark" ? "Light mode" : "Dark mode";
      icon.textContent = theme === "dark" ? "☀" : "☾";
    } else {
      btn.textContent = theme === "dark" ? "☀" : "☾";
    }
  });
}
const savedTheme = storageGet(localStorage, "taskmaster-theme");
setTheme(savedTheme === "dark" || savedTheme === "light" ? savedTheme : (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
document.querySelectorAll(".theme-toggle").forEach(btn => btn.addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark")));

async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = { Accept: "application/json" };
  if (auth && state.token) headers.Authorization = `Bearer ${state.token}`;
  if (body instanceof URLSearchParams) {
    headers["Content-Type"] = "application/x-www-form-urlencoded";
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const generation = state.generation;
  let response;
  try { response = await fetch(path, { method, headers, body, cache: "no-store", credentials: "same-origin" }); }
  catch { throw new Error("Unable to connect. Check your connection and try again."); }
  if (auth && generation !== state.generation) throw new Error("Session changed.");
  if (auth && response.status === 401) {
    if (state.token) signOut("Your session has expired. Please sign in again.");
    throw new Error("Please sign in again.");
  }
  if (response.status === 204) return null;
  let data;
  try { data = await response.json(); } catch { throw new Error("The server returned an unexpected response."); }
  if (!response.ok) {
    const detail = data.detail;
    const message = Array.isArray(detail) ? detail.map(item => item.msg || "Invalid value").join(". ") : (typeof detail === "string" ? detail : "The request could not be completed.");
    throw new Error(message);
  }
  return data;
}

function authMode(mode) {
  state.authMode = mode;
  const register = mode === "register";
  $("login-tab").classList.toggle("selected", !register);
  $("register-tab").classList.toggle("selected", register);
  $("login-tab").setAttribute("aria-pressed", String(!register));
  $("register-tab").setAttribute("aria-pressed", String(register));
  $("auth-title").textContent = register ? "Create your account" : "Sign in to TaskMaster";
  $("auth-subtitle").textContent = register ? "Build a workspace of your own." : "Your tasks are waiting for you.";
  $("password").autocomplete = register ? "new-password" : "current-password";
  $("password").minLength = register ? 8 : 1;
  $("password-hint").hidden = !register;
  $("auth-submit").textContent = register ? "Create account →" : "Sign in →";
  showError(nodes.authError);
}
$("login-tab").addEventListener("click", () => authMode("login"));
$("register-tab").addEventListener("click", () => authMode("register"));
$("show-password").addEventListener("click", () => {
  const input = $("password");
  const visible = input.type === "password";
  input.type = visible ? "text" : "password";
  $("show-password").textContent = visible ? "Hide" : "Show";
  $("show-password").setAttribute("aria-label", visible ? "Hide password" : "Show password");
});

function showAuth(message = "") {
  $("loading").hidden = true;
  nodes.workspace.hidden = true;
  nodes.auth.hidden = false;
  if (nodes.taskDialog.open) nodes.taskDialog.close();
  if (nodes.deleteDialog.open) nodes.deleteDialog.close();
  nodes.authForm.reset();
  $("password").type = "password";
  $("show-password").textContent = "Show";
  $("show-password").setAttribute("aria-label", "Show password");
  authMode("login");
  showError(nodes.authError, message);
}

function signOut(message = "") {
  state.generation += 1;
  state.token = null;
  state.user = null;
  state.tasks = [];
  state.editing = null;
  state.deleting = null;
  fetchSequence++;
  storageSet(sessionStorage, "taskmaster-token", null);
  nodes.taskList.replaceChildren();
  $("profile-email").textContent = "";
  $("profile-name").textContent = "";
  $("toast").hidden = true;
  showAuth(message);
  $("email").focus();
}

function resetFilters() {
  $("search").value = "";
  $("filter-status").value = "all";
  $("filter-priority").value = "all";
  $("filter-category").value = "all";
  $("sort").value = "default";
}

function enterWorkspace() {
  $("loading").hidden = true;
  nodes.auth.hidden = true;
  nodes.workspace.hidden = false;
  const username = state.user.email.split("@")[0];
  const display = username.split(/[._-]/).filter(Boolean).map(part => part[0]?.toUpperCase() + part.slice(1)).join(" ");
  $("profile-name").textContent = display || "My account";
  $("profile-email").textContent = state.user.email;
  $("profile-avatar").textContent = (username[0] || "T").toUpperCase();
  $("today-date").textContent = new Intl.DateTimeFormat("en", { weekday: "long", month: "long", day: "numeric", year: "numeric" }).format(new Date());
  state.view = "all";
  resetFilters();
  setView("all", false);
  render();
}

nodes.authForm.addEventListener("submit", async event => {
  event.preventDefault();
  const btn = $("auth-submit");
  const mode = state.authMode;
  const email = $("email").value.trim();
  const password = $("password").value;
  showError(nodes.authError);
  btn.disabled = true;
  $("login-tab").disabled = $("register-tab").disabled = true;
  btn.textContent = mode === "register" ? "Creating account…" : "Signing in…";
  try {
    if (mode === "register") await api("/auth/register", { method: "POST", body: { email, password }, auth: false });
    const login = await api("/auth/login", { method: "POST", body: new URLSearchParams({ username: email, password }), auth: false });
    state.generation++;
    state.token = login.access_token;
    state.user = await api("/auth/me");
    storageSet(sessionStorage, "taskmaster-token", state.token);
    nodes.authForm.reset();
    enterWorkspace();
    await loadTasks();
    if (mode === "register" && state.user) toast("Account created. Welcome to TaskMaster!");
  } catch (error) {
    state.token = null;
    storageSet(sessionStorage, "taskmaster-token", null);
    showError(nodes.authError, errorText(error));
  } finally {
    btn.disabled = false;
    $("login-tab").disabled = $("register-tab").disabled = false;
    btn.textContent = state.authMode === "register" ? "Create account →" : "Sign in →";
  }
});
$("logout").addEventListener("click", () => signOut());
$("mobile-logout").addEventListener("click", () => signOut());

function localDate() {
  const now = new Date();
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
}
function normalDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const parsed = new Date(value + "T00:00:00Z");
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value ? value : null;
}
function isOverdue(task) { const due = normalDate(task.due_date); return !task.done && due && due < localDate(); }
function isToday(task) { return !task.done && normalDate(task.due_date) === localDate(); }
function dateLabel(value) {
  const valid = normalDate(value);
  if (!valid) return value ? "Invalid date" : "No deadline";
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(valid + "T00:00:00Z"));
}

function updateStats() {
  const total = state.tasks.length;
  const completed = state.tasks.filter(task => task.done).length;
  const overdue = state.tasks.filter(isOverdue).length;
  const today = state.tasks.filter(isToday).length;
  const percent = total ? Math.round(100 * completed / total) : 0;
  const values = { "stat-total": total, "stat-open": total - completed, "stat-done": completed, "stat-overdue": overdue, "nav-total": total, "nav-today": today, "nav-overdue": overdue, "nav-completed": completed, "sidebar-percent": percent + "%", "stat-done-caption": percent + "% completion rate", "sidebar-summary": total ? `${completed} of ${total} tasks completed` : "No tasks yet" };
  Object.entries(values).forEach(([id, value]) => { $(id).textContent = value; });
  $("sidebar-progress").value = percent;
}
function categories() {
  return [...new Set(state.tasks.map(task => task.category).filter(Boolean))].sort((a, b) => a.localeCompare(b));
}
function updateCategories() {
  const select = $("filter-category");
  const previous = select.value;
  select.replaceChildren(new Option("All categories", "all"));
  $("categories").replaceChildren();
  for (const category of categories()) {
    select.add(new Option(category, "cat:" + category));
    const option = document.createElement("option");
    option.value = category;
    $("categories").append(option);
  }
  select.value = Array.from(select.options).some(opt => opt.value === previous) ? previous : "all";
}
function setView(view, reset = true) {
  state.view = view;
  $("breadcrumb-view").textContent = views[view][0];
  $("tasks-heading").textContent = views[view][1];
  document.querySelectorAll("[data-view]").forEach(btn => {
    const active = btn.dataset.view === view;
    btn.classList.toggle("active", active);
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  if (reset) resetFilters();
  render();
}
document.querySelectorAll("[data-view]").forEach(btn => btn.addEventListener("click", () => setView(btn.dataset.view)));
["search", "filter-status", "filter-priority", "filter-category", "sort"].forEach(id => $(id).addEventListener(id === "search" ? "input" : "change", render));

function visibleTasks() {
  const query = $("search").value.trim().toLowerCase();
  const status = $("filter-status").value;
  const priority = $("filter-priority").value;
  const category = $("filter-category").value;
  const result = state.tasks.filter(task => {
    if (state.view === "today" && !isToday(task)) return false;
    if (state.view === "overdue" && !isOverdue(task)) return false;
    if (state.view === "completed" && !task.done) return false;
    if (status === "done" && !task.done || status === "open" && task.done) return false;
    if (priority !== "all" && task.priority !== priority) return false;
    if (category !== "all" && "cat:" + task.category !== category) return false;
    return !query || [task.title, task.category || ""].some(text => text.toLowerCase().includes(query));
  });
  const newest = (a, b) => b.id - a.id;
  const sorts = {
    default: (a, b) => Number(a.done) - Number(b.done) || newest(a, b),
    newest,
    deadline: (a, b) => (normalDate(a.due_date) || "9999-99-99").localeCompare(normalDate(b.due_date) || "9999-99-99") || newest(a, b),
    priority: (a, b) => (priorityOrder[a.priority] ?? 3) - (priorityOrder[b.priority] ?? 3) || newest(a, b),
    title: (a, b) => a.title.localeCompare(b.title) || newest(a, b),
  };
  return result.sort(sorts[$("sort").value] || sorts.default);
}
function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}
function rowFor(task) {
  const row = element("tr");
  const titleCell = element("td");
  const name = element("div", "task-name");
  const checkbox = element("input");
  checkbox.type = "checkbox";
  checkbox.checked = task.done;
  checkbox.setAttribute("aria-label", (task.done ? "Reopen " : "Complete ") + task.title);
  checkbox.addEventListener("change", async () => {
    checkbox.disabled = true;
    await updateCompletion(task, checkbox.checked);
  });
  name.append(checkbox, element("span", task.done ? "checked" : "", task.title));
  titleCell.append(name);
  const categoryCell = element("td");
  categoryCell.append(element("span", task.category ? "category-chip" : "muted", task.category || "—"));
  const priorityCell = element("td");
  const priorityClass = ["High", "Medium", "Low"].includes(task.priority) ? task.priority.toLowerCase() : "medium";
  priorityCell.append(element("span", "priority-chip priority-" + priorityClass, task.priority));
  const deadlineCell = element("td");
  const overdue = isOverdue(task), today = isToday(task);
  const due = element("span", "deadline" + (overdue ? " overdue" : today ? " today" : ""), dateLabel(task.due_date));
  if (overdue) due.textContent = "Overdue · " + due.textContent;
  else if (today) due.textContent = "Today";
  deadlineCell.append(due);
  const actionCell = element("td");
  const actions = element("div", "actions");
  const edit = element("button", "row-action", "✎");
  edit.type = "button"; edit.title = "Edit task"; edit.setAttribute("aria-label", "Edit " + task.title);
  edit.addEventListener("click", () => openTaskDialog(task));
  const del = element("button", "row-action delete", "×");
  del.type = "button"; del.title = "Delete task"; del.setAttribute("aria-label", "Delete " + task.title);
  del.addEventListener("click", () => openDelete(task));
  actions.append(edit, del); actionCell.append(actions);
  row.append(titleCell, categoryCell, priorityCell, deadlineCell, actionCell);
  return row;
}
function render() {
  if (!state.user) return;
  updateStats();
  const tasks = visibleTasks();
  $("results-count").textContent = `${tasks.length} ${tasks.length === 1 ? "task" : "tasks"}`;
  nodes.taskList.replaceChildren(...tasks.map(rowFor));
  $("task-table").hidden = tasks.length === 0;
  $("empty-state").hidden = tasks.length !== 0;
  const isFresh = state.tasks.length === 0 && state.view === "all";
  $("empty-title").textContent = isFresh ? "A fresh start" : "No matching tasks";
  $("empty-description").textContent = isFresh ? "Create your first task to start organizing your day." : "Change your filters or return to the overview.";
  $("empty-action").textContent = isFresh ? "Create a task" : "Show all tasks";
}
$("empty-action").addEventListener("click", () => state.tasks.length === 0 ? openTaskDialog() : setView("all"));

async function loadTasks() {
  const sequence = ++fetchSequence;
  const generation = state.generation;
  $("refresh-tasks").disabled = true;
  showError(nodes.taskError);
  try {
    const tasks = await api("/tasks/");
    if (sequence !== fetchSequence || generation !== state.generation) return;
    state.tasks = tasks;
    updateCategories();
    render();
  } catch (error) {
    if (state.user && generation === state.generation) showError(nodes.taskError, errorText(error));
  } finally {
    if (sequence === fetchSequence) $("refresh-tasks").disabled = false;
  }
}
$("refresh-tasks").addEventListener("click", loadTasks);
function replaceTask(task) {
  const i = state.tasks.findIndex(item => item.id === task.id);
  if (i < 0) state.tasks.push(task);
  else state.tasks[i] = task;
  updateCategories();
  render();
}
async function updateCompletion(task, done) {
  const generation = state.generation;
  showError(nodes.taskError);
  try {
    const result = await api("/tasks/" + task.id, { method: "PATCH", body: { done } });
    ++fetchSequence;
    $("refresh-tasks").disabled = false;
    replaceTask(result);
    toast(done ? "Task completed" : "Task reopened");
  } catch (error) {
    if (state.user && generation === state.generation) { showError(nodes.taskError, errorText(error)); render(); }
  }
}
function openTaskDialog(task = null) {
  state.editing = task ? task.id : null;
  nodes.taskForm.reset();
  $("dialog-title").textContent = task ? "Edit task" : "New task";
  $("save-task").textContent = task ? "Save changes" : "Create task";
  $("task-title").value = task?.title || "";
  $("task-category").value = task?.category || "";
  $("task-priority").value = task?.priority || "Medium";
  $("task-date").value = normalDate(task?.due_date) || "";
  $("task-done").checked = !!task?.done;
  showError(nodes.dialogError);
  nodes.taskDialog.showModal();
  $("task-title").focus();
}
$("new-task").addEventListener("click", () => openTaskDialog());
function closeTaskDialog() { if (!$("save-task").disabled) nodes.taskDialog.close(); }
$("close-dialog").addEventListener("click", closeTaskDialog);
$("cancel-dialog").addEventListener("click", closeTaskDialog);
nodes.taskDialog.addEventListener("cancel", event => { if ($("save-task").disabled) event.preventDefault(); });

nodes.taskForm.addEventListener("submit", async event => {
  event.preventDefault();
  const title = $("task-title").value.trim();
  if (!title) { showError(nodes.dialogError, "Enter a task name."); $("task-title").focus(); return; }
  const payload = {
    title, category: $("task-category").value.trim() || null,
    priority: $("task-priority").value, due_date: $("task-date").value || null, done: $("task-done").checked,
  };
  const editing = state.editing, generation = state.generation;
  const save = $("save-task");
  save.disabled = $("cancel-dialog").disabled = $("close-dialog").disabled = true;
  showError(nodes.dialogError);
  try {
    const task = await api(editing === null ? "/tasks/" : "/tasks/" + editing, { method: editing === null ? "POST" : "PATCH", body: payload });
    ++fetchSequence;
    $("refresh-tasks").disabled = false;
    replaceTask(task);
    nodes.taskDialog.close();
    if (editing === null) setView("all");
    toast(editing === null ? "Task created" : "Task updated");
  } catch (error) {
    if (state.user && generation === state.generation) showError(nodes.dialogError, errorText(error));
  } finally {
    save.disabled = $("cancel-dialog").disabled = $("close-dialog").disabled = false;
  }
});
function openDelete(task) {
  state.deleting = task.id;
  $("delete-name").textContent = task.title;
  showError($("delete-error"));
  nodes.deleteDialog.showModal();
  $("cancel-delete").focus();
}
function closeDelete() { if (!$("confirm-delete").disabled) nodes.deleteDialog.close(); }
$("close-delete").addEventListener("click", closeDelete);
$("cancel-delete").addEventListener("click", closeDelete);
nodes.deleteDialog.addEventListener("cancel", event => { if ($("confirm-delete").disabled) event.preventDefault(); });
$("confirm-delete").addEventListener("click", async () => {
  const id = state.deleting, generation = state.generation;
  $("confirm-delete").disabled = $("cancel-delete").disabled = $("close-delete").disabled = true;
  showError($("delete-error"));
  try {
    await api("/tasks/" + id, { method: "DELETE" });
    ++fetchSequence;
    $("refresh-tasks").disabled = false;
    state.tasks = state.tasks.filter(task => task.id !== id);
    updateCategories();
    render();
    nodes.deleteDialog.close();
    toast("Task deleted");
  } catch (error) {
    if (state.user && generation === state.generation) showError($("delete-error"), errorText(error));
  } finally { $("confirm-delete").disabled = $("cancel-delete").disabled = $("close-delete").disabled = false; }
});
document.addEventListener("visibilitychange", () => { if (!document.hidden && state.user) render(); });

async function start() {
  state.token = storageGet(sessionStorage, "taskmaster-token");
  if (!state.token) { showAuth(); return; }
  try {
    state.user = await api("/auth/me");
    enterWorkspace();
    await loadTasks();
  } catch (error) {
    if (state.token) signOut(errorText(error));
  }
}
start();
