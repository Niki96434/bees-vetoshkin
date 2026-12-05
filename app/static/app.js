"use strict";

const API_BASE = "/api/v1";

const statusBanner = document.getElementById("status-banner");
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

let placesMap = new Map();

function showStatus(message, isError = false) {
  statusBanner.textContent = message;
  statusBanner.className = `status-banner ${isError ? "is-error" : "is-success"}`;
  statusBanner.hidden = false;
}

async function apiFetch(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data && data.detail
      ? (Array.isArray(data.detail) ? data.detail.map((e) => e.msg).join("; ") : data.detail)
      : `Ошибка HTTP ${response.status}`;
    throw new Error(detail);
  }
  return data;
}

function selectTab(selectedTab, focusPanel = false) {
  for (const tab of tabs) {
    const isSelected = tab === selectedTab;
    tab.setAttribute("aria-selected", String(isSelected));
    tab.toggleAttribute("focusgroupstart", isSelected);
  }

  for (const panel of panels) {
    const isTarget = panel.getAttribute("aria-labelledby") === selectedTab.id;
    if (isTarget) {
      panel.removeAttribute("hidden");
      panel.setAttribute("tabindex", "0");
      if (focusPanel) {
        panel.focus();
      }
    } else {
      panel.setAttribute("hidden", "until-found");
      panel.removeAttribute("tabindex");
    }
  }

  selectedTab.scrollIntoView({ block: "nearest", inline: "nearest" });
}

tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectTab(tab));
  tab.addEventListener("keydown", (event) => {
    let nextIndex = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length;
    if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = tabs.length - 1;
    if (nextIndex !== null) {
      event.preventDefault();
      tabs[nextIndex].focus();
      selectTab(tabs[nextIndex]);
    }
  });
});

panels.forEach((panel) => {
  panel.addEventListener("beforematch", () => {
    const ownerTab = document.getElementById(panel.getAttribute("aria-labelledby"));
    if (ownerTab) {
      selectTab(ownerTab);
    }
  });
});

function createCell(text, label) {
  const td = document.createElement("td");
  td.textContent = text;
  if (label) {
    td.dataset.label = label;
  }
  return td;
}

function createBadgeCell(text, badgeClass, label) {
  const td = document.createElement("td");
  if (label) td.dataset.label = label;
  const span = document.createElement("span");
  span.className = `badge ${badgeClass}`;
  span.textContent = text;
  td.appendChild(span);
  return td;
}

function setEmptyRow(tbody, colSpan, message) {
  tbody.replaceChildren();
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = colSpan;
  td.className = "empty-cell";
  td.textContent = message;
  tr.appendChild(td);
  tbody.appendChild(tr);
}

async function loadPlaces() {
  const places = await apiFetch("/places");
  placesMap = new Map(places.map((p) => [p.id, p]));

  const select = document.getElementById("plan-place-id");
  const tbody = document.getElementById("places-tbody");
  select.replaceChildren();
  tbody.replaceChildren();

  if (places.length === 0) {
    setEmptyRow(tbody, 4, "Нет загруженных полей");
    return;
  }

  for (const place of places) {
    const option = document.createElement("option");
    option.value = String(place.id);
    option.textContent = `${place.name} (${place.crop})`;
    select.appendChild(option);

    const tr = document.createElement("tr");
    tr.append(
      createCell(String(place.id), "ID"),
      createCell(place.name, "Название"),
      createCell(place.cadastral_number, "Кадастровый №"),
      createCell(place.crop, "Культура"),
    );
    tbody.appendChild(tr);
  }
}

async function loadPlans() {
  const form = document.getElementById("filter-plans-form");
  const params = new URLSearchParams();
  const statusVal = form.elements.status.value;
  const dangerVal = form.elements.danger_class.value;
  const patVal = form.elements.pat_name.value.trim();

  if (statusVal) params.set("status", statusVal);
  if (dangerVal) params.set("danger_class", dangerVal);
  if (patVal) params.set("pat_name", patVal);

  const query = params.toString() ? `?${params.toString()}` : "";
  const plans = await apiFetch(`/plans${query}`);
  const tbody = document.getElementById("plans-tbody");
  tbody.replaceChildren();

  if (plans.length === 0) {
    setEmptyRow(tbody, 9, "Планы не найдены");
    return;
  }

  for (const plan of plans) {
    const tr = document.createElement("tr");
    const place = placesMap.get(plan.place_id);
    const placeLabel = place ? place.name : `Поле #${plan.place_id}`;
    const statusClass = plan.status === "ACTUAL" ? "badge-actual" : "badge-draft";
    const dangerClass = plan.danger_class === 1 ? "badge-danger-1" : "";

    const actionsTd = document.createElement("td");
    actionsTd.dataset.label = "Действия";
    if (plan.status === "DRAFT") {
      const wrap = document.createElement("div");
      wrap.className = "actions-row";

      const publishBtn = document.createElement("button");
      publishBtn.type = "button";
      publishBtn.className = "btn btn-primary btn-sm";
      publishBtn.textContent = "Опубликовать";
      publishBtn.addEventListener("click", () => handlePublishPlan(plan.id, publishBtn));

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "btn btn-danger btn-sm";
      deleteBtn.textContent = "Удалить";
      deleteBtn.addEventListener("click", () => handleDeletePlan(plan.id, deleteBtn));

      wrap.append(publishBtn, deleteBtn);
      actionsTd.appendChild(wrap);
    } else {
      actionsTd.textContent = "—";
    }

    tr.append(
      createCell(String(plan.id), "ID"),
      createCell(plan.pat_name, "ПАТ"),
      createCell(placeLabel, "Поле"),
      createBadgeCell(`${plan.danger_class} класс`, dangerClass, "Класс"),
      createCell(plan.application_method, "Способ"),
      createCell(`${plan.planned_start_date} — ${plan.planned_end_date}`, "Период"),
      createCell(`${plan.flight_restriction_days} дн.`, "Изоляция"),
      createBadgeCell(plan.status, statusClass, "Статус"),
      actionsTd,
    );
    tbody.appendChild(tr);
  }
}

async function handlePublishPlan(planId, button) {
  button.disabled = true;
  try {
    const alerts = await apiFetch(`/plans/${planId}/publish`, { method: "POST" });
    showStatus(`План #${planId} опубликован (ACTUAL). Сформировано оповещений: ${alerts.length}.`);
    await Promise.all([loadPlans(), loadAlerts(), loadSummary()]);
  } catch (err) {
    showStatus(err.message, true);
    button.disabled = false;
  }
}

async function handleDeletePlan(planId, button) {
  button.disabled = true;
  try {
    await apiFetch(`/plans/${planId}`, { method: "DELETE" });
    showStatus(`Черновик плана #${planId} удалён.`);
    await Promise.all([loadPlans(), loadSummary()]);
  } catch (err) {
    showStatus(err.message, true);
    button.disabled = false;
  }
}

async function loadApiaries() {
  const form = document.getElementById("filter-apiaries-form");
  const params = new URLSearchParams();
  const typeVal = form.elements.is_nomadic.value;
  const searchVal = form.elements.search.value.trim();

  if (typeVal) params.set("is_nomadic", typeVal);
  if (searchVal) params.set("search", searchVal);

  const query = params.toString() ? `?${params.toString()}` : "";
  const apiaries = await apiFetch(`/apiaries${query}`);
  const tbody = document.getElementById("apiaries-tbody");
  tbody.replaceChildren();

  if (apiaries.length === 0) {
    setEmptyRow(tbody, 6, "Пасеки не найдены");
    return;
  }

  for (const apiary of apiaries) {
    const tr = document.createElement("tr");
    const actionTd = document.createElement("td");
    actionTd.dataset.label = "Действие";

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn btn-danger btn-sm";
    deleteBtn.textContent = "Удалить";
    deleteBtn.addEventListener("click", async () => {
      deleteBtn.disabled = true;
      try {
        await apiFetch(`/apiaries/${apiary.id}`, { method: "DELETE" });
        showStatus(`Пасека #${apiary.id} удалена.`);
        await Promise.all([loadApiaries(), loadAlerts(), loadSummary()]);
      } catch (err) {
        showStatus(err.message, true);
        deleteBtn.disabled = false;
      }
    });
    actionTd.appendChild(deleteBtn);

    tr.append(
      createCell(String(apiary.id), "ID"),
      createCell(apiary.owner_name, "Владелец"),
      createCell(`${apiary.latitude.toFixed(4)}, ${apiary.longitude.toFixed(4)}`, "Координаты"),
      createCell(apiary.is_nomadic ? "Кочевая" : "Стационарная", "Тип"),
      createCell(String(apiary.hives_count), "Семьи"),
      actionTd,
    );
    tbody.appendChild(tr);
  }
}

async function loadAlerts() {
  const alerts = await apiFetch("/alerts");
  const tbody = document.getElementById("alerts-tbody");
  tbody.replaceChildren();

  if (alerts.length === 0) {
    setEmptyRow(tbody, 7, "Предупреждений пока нет");
    return;
  }

  for (const alert of alerts) {
    const tr = document.createElement("tr");
    tr.append(
      createCell(String(alert.id), "ID"),
      createCell(`#${alert.plan_id}`, "План"),
      createCell(`#${alert.apiary_id}`, "Пасека"),
      createCell(String(alert.buffer_radius_km), "Буфер (км)"),
      createCell(String(alert.distance_km), "Расстояние (км)"),
      createBadgeCell(alert.status, "badge-sent", "Статус"),
      createCell(alert.message, "Сообщение"),
    );
    tbody.appendChild(tr);
  }
}

async function loadSummary() {
  const summary = await apiFetch("/reports/risk-summary");
  document.getElementById("metric-total-plans").textContent = String(summary.total_plans);
  document.getElementById("metric-actual-plans").textContent = String(summary.actual_plans);
  document.getElementById("metric-total-alerts").textContent = String(summary.total_alerts);
  document.getElementById("metric-affected-apiaries").textContent = String(summary.affected_apiaries_count);

  const tbody = document.getElementById("threats-tbody");
  tbody.replaceChildren();

  if (summary.critical_threats.length === 0) {
    setEmptyRow(tbody, 8, "Критических угроз не зафиксировано");
    return;
  }

  for (const threat of summary.critical_threats) {
    const tr = document.createElement("tr");
    const statusClass = threat.status === "ACTUAL" ? "badge-actual" : "badge-draft";
    tr.append(
      createCell(`#${threat.plan_id}`, "План"),
      createCell(threat.pat_name, "ПАТ"),
      createCell(threat.place_name, "Поле"),
      createBadgeCell(`${threat.danger_class} класс`, threat.danger_class === 1 ? "badge-danger-1" : "", "Класс"),
      createCell(threat.application_method, "Способ"),
      createCell(`${threat.planned_start_date} — ${threat.planned_end_date}`, "Период"),
      createBadgeCell(threat.status, statusClass, "Статус"),
      createCell(String(threat.affected_apiaries_count), "Пасек в зоне"),
    );
    tbody.appendChild(tr);
  }
}

function setDefaultPlanDates() {
  const startInput = document.getElementById("plan-start-date");
  const endInput = document.getElementById("plan-end-date");
  const today = new Date();
  const start = new Date(today.getTime() + 7 * 86400000);
  const end = new Date(today.getTime() + 9 * 86400000);
  startInput.value = start.toISOString().slice(0, 10);
  endInput.value = end.toISOString().slice(0, 10);
}

document.getElementById("create-plan-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submitBtn = form.querySelector('button[type="submit"]');
  submitBtn.disabled = true;

  try {
    const payload = {
      place_id: Number(form.elements.place_id.value),
      pat_name: form.elements.pat_name.value.trim(),
      danger_class: Number(form.elements.danger_class.value),
      application_method: form.elements.application_method.value,
      planned_start_date: form.elements.planned_start_date.value,
      planned_end_date: form.elements.planned_end_date.value,
      flight_restriction_days: Number(form.elements.flight_restriction_days.value),
    };
    const created = await apiFetch("/plans", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showStatus(`Создан черновик плана #${created.id} (${created.pat_name}).`);
    form.elements.pat_name.value = "";
    await Promise.all([loadPlans(), loadSummary()]);
  } catch (err) {
    showStatus(err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

document.getElementById("create-apiary-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submitBtn = form.querySelector('button[type="submit"]');
  submitBtn.disabled = true;

  try {
    const payload = {
      owner_name: form.elements.owner_name.value.trim(),
      owner_snils_mask: form.elements.owner_snils_mask.value.trim(),
      latitude: Number(form.elements.latitude.value),
      longitude: Number(form.elements.longitude.value),
      hives_count: Number(form.elements.hives_count.value),
      is_nomadic: form.elements.is_nomadic.checked,
    };
    const created = await apiFetch("/apiaries", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showStatus(`Зарегистрирована пасека #${created.id} (${created.owner_name}).`);
    form.elements.owner_name.value = "";
    await loadApiaries();
  } catch (err) {
    showStatus(err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

document.getElementById("filter-plans-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadPlans().catch((err) => showStatus(err.message, true));
});

document.getElementById("filter-apiaries-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadApiaries().catch((err) => showStatus(err.message, true));
});

document.getElementById("refresh-alerts-btn").addEventListener("click", () => {
  loadAlerts().catch((err) => showStatus(err.message, true));
});

document.getElementById("refresh-summary-btn").addEventListener("click", () => {
  loadSummary().catch((err) => showStatus(err.message, true));
});

async function init() {
  setDefaultPlanDates();
  try {
    await loadPlaces();
    await Promise.all([loadPlans(), loadApiaries(), loadAlerts(), loadSummary()]);
  } catch (err) {
    showStatus(`Не удалось загрузить данные: ${err.message}`, true);
  }
}

init();
