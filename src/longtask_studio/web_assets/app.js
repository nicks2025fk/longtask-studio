"use strict";

const $ = (id) => document.getElementById(id);

function text(id, value) {
  $(id).textContent = value;
}

function formatStatus(value) {
  return String(value || "not started").replaceAll("_", " ");
}

function renderPlan(task, state) {
  const list = $("plan-list");
  list.replaceChildren();
  const steps = task.steps || [];
  text("plan-count", `${steps.length} steps`);
  for (const [index, step] of steps.entries()) {
    const itemState = (state.steps || {})[step.id] || { status: "queued", attempts: 0 };
    const li = document.createElement("li");
    li.className = `plan-item ${itemState.status}`;

    const marker = document.createElement("span");
    marker.className = "step-index";
    marker.textContent = itemState.status === "completed" ? "✓" : String(index + 1).padStart(2, "0");

    const copy = document.createElement("div");
    const title = document.createElement("div");
    title.className = "step-title";
    title.textContent = step.title;
    const meta = document.createElement("div");
    meta.className = "step-meta";
    const attempts = itemState.attempts || 0;
    meta.textContent = `${step.kind.replaceAll("_", " ")} · ${step.units} units · ${attempts} attempt${attempts === 1 ? "" : "s"}`;
    copy.append(title, meta);

    const status = document.createElement("span");
    status.className = "step-state";
    status.textContent = formatStatus(itemState.status);
    li.append(marker, copy, status);
    list.append(li);
  }
}

function renderAcceptance(task, state) {
  const list = $("acceptance-list");
  list.replaceChildren();
  const results = new Map((state.acceptance || []).map((item) => [item.id, item]));
  for (const check of task.acceptance || []) {
    const result = results.get(check.id);
    const li = document.createElement("li");
    li.className = result?.passed ? "passed" : "";
    li.textContent = `${check.id}: ${result ? result.detail : "pending"}`;
    list.append(li);
  }
}

function renderLedger(events) {
  const body = $("ledger-body");
  body.replaceChildren();
  for (const event of events.slice(0, 8)) {
    const row = document.createElement("tr");
    const values = [
      new Date(event.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      formatStatus(event.type),
      event.data?.step_id || "run",
      event.receipt_hash.slice(0, 12),
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    body.append(row);
  }
  if (!events.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.className = "empty";
    cell.textContent = "No evidence receipts yet.";
    row.append(cell);
    body.append(row);
  }
}

function render(task, state, ledger) {
  text("nav-task", task.title || "No task started");
  text("task-title", task.title || "No task started");
  text("target-user", task.target_user || "Local workspace");
  text("task-outcome", task.outcome || "Start a task packet to populate this workspace.");
  const status = state.status || "not_started";
  text("run-status", formatStatus(status));
  $("state-dot").className = status;

  const budget = state.budget || {};
  text("budget-steps", `${budget.steps_used || 0} / ${budget.max_steps || task.budgets?.max_steps || 0}`);
  text("budget-units", `${budget.units_used || 0} / ${budget.max_units || task.budgets?.max_units || 0}`);
  text("budget-time", `${budget.max_seconds || task.budgets?.max_seconds || 0}s`);

  const waiting = (task.steps || []).find((step) => state.steps?.[step.id]?.status === "approval_required");
  text("approval-heading", waiting ? "Approval required" : "Approval clear");
  text("approval-copy", waiting ? `${waiting.title} is paused until a local approval receipt is recorded.` : "No step is waiting for approval.");
  $("approval-panel").classList.toggle("inactive", !waiting);
  renderPlan(task, state);
  renderAcceptance(task, state);
  renderLedger(ledger.events || []);
}

async function load() {
  try {
    const [taskResponse, stateResponse, ledgerResponse] = await Promise.all([
      fetch("/api/task", { cache: "no-store" }),
      fetch("/api/state", { cache: "no-store" }),
      fetch("/api/ledger", { cache: "no-store" }),
    ]);
    if (![taskResponse, stateResponse, ledgerResponse].every((response) => response.ok)) {
      throw new Error("Dashboard data request failed");
    }
    render(await taskResponse.json(), await stateResponse.json(), await ledgerResponse.json());
  } catch (error) {
    const banner = $("error-banner");
    banner.textContent = error instanceof Error ? error.message : String(error);
    banner.hidden = false;
  }
}

load();
setInterval(load, 4000);
