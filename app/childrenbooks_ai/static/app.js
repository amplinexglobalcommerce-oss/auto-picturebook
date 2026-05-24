const state = {
  dashboard: null,
  tasks: [],
  events: [],
  preview: null,
  currentMonth: new Date(),
  selectedTaskId: null,
  selectedDate: formatDate(new Date()),
  historyCollapsed: false,
  plannerStatus: {
    busy: false,
    text: "Waiting for publish plan confirmation.",
    time: "--:--:--",
    kind: "idle",
  },
};

document.addEventListener("DOMContentLoaded", async () => {
  bindTabs();
  bindActions();
  hydrateLocalKeys();
  seedDateDefaults();
  renderPlannerStatus();
  renderPreview();
  await refreshAll();
});

function bindTabs() {
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach((item) => item.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((panel) => panel.classList.remove("active"));
      button.classList.add("active");
      document.getElementById(`${button.dataset.tab}-panel`).classList.add("active");
    });
  });
}

function bindActions() {
  bindClick("confirm-brief-btn", confirmBriefToChat);
  bindClick("chat-send-btn", sendChat);
  bindClick("preview-plan-btn", previewPlan);
  bindClick("create-series-btn", createSeries);
  bindClick("save-settings-btn", saveSettings);
  bindClick("calendar-prev", () => shiftMonth(-1));
  bindClick("calendar-next", () => shiftMonth(1));
  bindClick("calendar-today", jumpToToday);
  bindClick("calendar-jump-btn", jumpToDate);
  bindClick("calendar-reschedule-btn", rescheduleSelectedTask);
  bindClick("run-worker-btn", runWorker);
  bindClick("seed-demo-btn", seedDemo);
  bindClick("clear-chat-btn", clearChat);
  bindClick("toggle-history-btn", toggleHistory);
  bindClick("clear-pending-btn", clearAllTasks);
  document.querySelectorAll("[data-close-modal]").forEach((button) => {
    button.addEventListener("click", () => closeModal(button.dataset.closeModal));
  });
}

function bindClick(id, handler) {
  const el = document.getElementById(id);
  if (el) el.addEventListener("click", handler);
}

async function refreshAll() {
  await Promise.all([loadSettings(), loadMessages(), loadDashboard(), loadTasks(), loadEvents()]);
  renderCalendar();
}

async function loadSettings() {
  const settings = await apiGet("/api/settings");
  setValue("childrenbooks-mode", settings.childrenbooks_mode || "mock");
  setValue("glm-provider", settings.glm_provider || "mock");
  setValue("glm-model", settings.glm_model || "glm-5.1");
  setValue("default-age-range", settings.default_age_range || "4-7");
  setValue("default-language", settings.default_language || "chinese");
  setValue("default-style", settings.default_style || "watercolor");
  setValue("default-page-count", settings.default_page_count || 8);
  setValue("default-tone", settings.default_tone || "heartwarming");
  setValue("poll-interval-seconds", settings.poll_interval_seconds || 8);
}

async function loadMessages() {
  const messages = await apiGet("/api/planner/messages");
  const context = await apiGet("/api/planner/context");
  const container = document.getElementById("chat-list");
  container.innerHTML = "";
  document.getElementById("planner-context-meta").textContent =
    `Context: chat ${context.effectiveChatCount}, plan ${context.effectivePlanCount}${context.summaryEnabled ? " (with summary)" : ""}`;
  if (!messages.length) {
    container.innerHTML = `<div class="chat-item assistant"><div class="chat-role">assistant</div><div>Confirm the publish plan first, then we can use AI to complete the story fields together.</div></div>`;
    return;
  }
  messages.forEach((message, index) => {
    container.insertAdjacentHTML(
      "beforeend",
      `<details class="chat-thread ${message.role}" ${index >= messages.length - 2 ? "open" : ""}>
        <summary>
          <span class="chat-role">${escapeHtml(message.role)}</span>
          <span>${escapeHtml(message.created_at || "")}</span>
        </summary>
        <div class="chat-item ${message.role}">${escapeHtml(message.content)}</div>
      </details>`
    );
  });
}

async function loadDashboard() {
  state.dashboard = await apiGet("/api/dashboard");
  renderDashboard();
}

async function loadTasks() {
  state.tasks = await apiGet("/api/tasks");
  renderTasks();
}

async function loadEvents() {
  state.events = await apiGet("/api/calendar/events");
}

function renderDashboard() {
  if (!state.dashboard) return;
  const metrics = state.dashboard.metrics || {};
  document.getElementById("metric-grid").innerHTML = [
    metricCard("Completed", metrics.completed_tasks || 0),
    metricCard("Pending", (metrics.queued_tasks || 0) + (metrics.running_tasks || 0)),
    metricCard("Failed", metrics.failed_tasks || 0),
    metricCard("Total", metrics.total_tasks || 0),
  ].join("");

  document.getElementById("theme-breakdown").innerHTML = state.dashboard.themeBreakdown.length
    ? state.dashboard.themeBreakdown.map((item) => `<span class="tag">${escapeHtml(item.theme)} <strong>${item.count}</strong></span>`).join("")
    : `<div class="stack-item">No data yet.</div>`;

  document.getElementById("style-breakdown").innerHTML = state.dashboard.styleBreakdown.length
    ? state.dashboard.styleBreakdown.map((item) => `<span class="tag">${escapeHtml(item.illustration_style)} <strong>${item.count}</strong></span>`).join("")
    : `<div class="stack-item">No data yet.</div>`;

  document.getElementById("recent-task-list").innerHTML = state.dashboard.recentTasks.length
    ? state.dashboard.recentTasks.map((task) => `
        <div class="stack-item">
          <div><strong>${escapeHtml(task.title)}</strong></div>
          <div>${escapeHtml(task.series_name)} · ${humanizeTaskStatus(task.status)}</div>
          <div>${escapeHtml(task.scheduled_at.replace("T", " "))} · ${task.progress}%</div>
        </div>
      `).join("")
    : `<div class="stack-item">No tasks yet. Create one from Planner.</div>`;
}

function renderTasks() {
  document.getElementById("task-table-body").innerHTML = state.tasks.map((task) => `
    <tr>
      <td>${escapeHtml(task.series_name)}</td>
      <td>${escapeHtml(task.title)}</td>
      <td><span class="badge badge-${task.display_status}">${escapeHtml(task.display_status_label)}</span></td>
      <td>${escapeHtml(task.scheduled_at.replace("T", " "))}</td>
      <td>${task.progress}%</td>
      <td class="actions-cell">
        <button class="secondary-btn" data-task-detail="${task.id}">View</button>
        ${task.can_pause ? `<button class="secondary-btn" data-task-pause="${task.id}">Pause</button>` : ""}
        ${task.can_resume ? `<button class="secondary-btn" data-task-resume="${task.id}">Resume</button>` : ""}
        <button class="secondary-btn danger-btn" data-task-delete="${task.id}">Delete</button>
      </td>
    </tr>
  `).join("");

  document.querySelectorAll("[data-task-detail]").forEach((button) => {
    button.addEventListener("click", () => showTaskDetail(button.dataset.taskDetail));
  });
  document.querySelectorAll("[data-task-delete]").forEach((button) => {
    button.addEventListener("click", () => deleteTask(button.dataset.taskDelete));
  });
  document.querySelectorAll("[data-task-pause]").forEach((button) => {
    button.addEventListener("click", () => pauseTask(button.dataset.taskPause));
  });
  document.querySelectorAll("[data-task-resume]").forEach((button) => {
    button.addEventListener("click", () => resumeTask(button.dataset.taskResume));
  });
}

async function showTaskDetail(taskId) {
  const task = await apiGet(`/api/tasks/${taskId}`);
  state.selectedTaskId = taskId;
  const characterLines = normalizeCharacterList(task.structured_json.main_characters || [])
    .map((character) => `${character.name} (${character.role}): ${character.appearance}`)
    .join("\n");
  const pages = (task.pages || []).map((page) => `Page ${page.page_index + 1}: ${page.content || ""}`).join("\n\n");
  const events = (task.events || [])
    .map((event) => `${event.created_at} | ${humanizeEventType(event.event_type)} | ${event.message}`)
    .join("\n\n");

  document.getElementById("task-modal-body").textContent =
    `Series: ${task.series_name}\nTitle: ${task.title}\nStatus: ${task.display_status_label}\nInternal Status: ${task.status}\nScheduled At: ${task.scheduled_at}\n\n` +
    `Last Error:\n${task.last_error || "None"}\n\n` +
    `Story Background:\n${task.structured_json.story_background}\n\n` +
    `Characters:\n${characterLines}\n\n` +
    `ChildrenBooks API Fields:\n` +
    `storyIdea: ${task.story_idea_final}\n` +
    `ageRange: ${task.structured_json.reader_age}\n` +
    `style: ${task.structured_json.illustration_style}\n` +
    `pageCount: ${task.structured_json.page_count}\n` +
    `tone: ${task.structured_json.tone}\n` +
    `language: ${task.structured_json.language}\n\n` +
    `Publish Events:\n${events || "No logs yet"}\n\n` +
    `Pages:\n${pages || "None"}`;
  openModal("task-modal");
}

function renderCalendar() {
  const month = state.currentMonth;
  document.getElementById("calendar-title").textContent = `${month.getFullYear()}-${`${month.getMonth() + 1}`.padStart(2, "0")}`;
  const grid = document.getElementById("calendar-grid");
  grid.innerHTML = "";
  ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].forEach((name) => {
    grid.insertAdjacentHTML("beforeend", `<div class="calendar-day-name">${name}</div>`);
  });

  const firstDay = new Date(month.getFullYear(), month.getMonth(), 1);
  const start = new Date(month.getFullYear(), month.getMonth(), 1 - firstDay.getDay());
  for (let i = 0; i < 42; i += 1) {
    const day = new Date(start);
    day.setDate(start.getDate() + i);
    const isoDate = formatDate(day);
    const dayEvents = state.events.filter((event) => event.start.startsWith(isoDate));
    const cell = document.createElement("div");
    cell.className = `calendar-cell ${day.getMonth() !== month.getMonth() ? "is-other-month" : ""} ${isoDate === state.selectedDate ? "is-selected" : ""}`;
    cell.innerHTML = `<div class="day-head"><span>${day.getDate()}</span><span>${dayEvents.length || ""}</span></div>`;
    cell.addEventListener("click", () => {
      state.selectedDate = isoDate;
      renderCalendar();
    });
    dayEvents.forEach((event) => {
      const chip = document.createElement("button");
      chip.className = `event-chip status-${event.displayStatus}`;
      chip.type = "button";
      chip.innerHTML = `<strong>${escapeHtml(event.title)}</strong><span>${event.start.slice(11, 16)} · ${escapeHtml(event.displayStatusLabel)}</span>`;
      chip.addEventListener("click", async (e) => {
        e.stopPropagation();
        await showCalendarTask(event.id);
      });
      cell.appendChild(chip);
    });
    grid.appendChild(cell);
  }
  renderSelectedDateList();
}

async function showCalendarTask(taskId) {
  const task = await apiGet(`/api/tasks/${taskId}`);
  state.selectedTaskId = taskId;
  setValue("calendar-reschedule-date", task.scheduled_at.slice(0, 10));
  setValue("calendar-reschedule-time", task.scheduled_at.slice(11, 16));
  document.getElementById("calendar-task-detail").textContent =
    `Series: ${task.series_name}\nTitle: ${task.title}\nStatus: ${task.display_status_label}\nInternal Status: ${task.status}\nScheduled At: ${task.scheduled_at}\nProgress: ${task.progress}%\nLast Error: ${task.last_error || "None"}`;
}

function renderSelectedDateList() {
  document.getElementById("selected-date-title").textContent = state.selectedDate;
  const items = state.tasks.filter((task) => task.scheduled_at.startsWith(state.selectedDate));
  document.getElementById("calendar-day-list").innerHTML = items.length
    ? items.map((task) => `<button class="stack-item stack-button" data-day-task="${task.id}"><strong>${escapeHtml(task.title)}</strong><span>${task.scheduled_at.slice(11, 16)} · ${escapeHtml(task.display_status_label)}</span></button>`).join("")
    : `<div class="stack-item">No tasks on this day.</div>`;
  document.querySelectorAll("[data-day-task]").forEach((button) => {
    button.addEventListener("click", () => showCalendarTask(button.dataset.dayTask));
  });
}

async function confirmBriefToChat() {
  const brief = collectPlanForm();
  if (!brief.seriesName || !brief.theme || !brief.totalBooks || !brief.startDate) {
    alert("Please fill at least plan name, theme, total books, and start date.");
    return;
  }
  const summary = [
    "Please use this publish brief to start planning the series with me:",
    `Plan Name: ${brief.seriesName}`,
    `Theme: ${brief.theme}`,
    `Total Books: ${brief.totalBooks}`,
    `Start Date: ${brief.startDate}`,
    `Publish Time: ${brief.publishTime}`,
    `Interval Days: ${brief.intervalDays}`,
    `ageRange: ${brief.ageRange}`,
    `tone: ${brief.tone}`,
    `pageCount: ${brief.pageCount}`,
    `style: ${brief.illustrationStyle}`,
    `language: ${brief.language}`,
    `Series Description: ${brief.description || "TBD"}`,
    "",
    "Please summarize your understanding first, then guide me to complete any ChildrenBooks API fields that are still missing.",
  ].join("\n");

  await sendPlannerMessage(summary, {
    busyText: "Sending publish brief to AI...",
    successText: "Publish brief sent to AI. Continue the discussion below.",
    buttonId: "confirm-brief-btn",
    sendingLabel: "Sending...",
  });
}

async function sendChat() {
  const message = document.getElementById("chat-input").value.trim();
  if (!message) return;
  await sendPlannerMessage(message, {
    busyText: "AI is thinking...",
    successText: "AI response received.",
    buttonId: "chat-send-btn",
    sendingLabel: "Sending...",
    clearInput: true,
  });
}

async function sendPlannerMessage(message, options) {
  const button = document.getElementById(options.buttonId);
  const originalText = button.textContent;
  button.disabled = true;
  button.textContent = options.sendingLabel;
  setPlannerStatus("running", options.busyText);
  try {
    const response = await apiPost("/api/planner/chat", { message });
    if (options.clearInput) document.getElementById("chat-input").value = "";
    await loadMessages();
    if (response.suggestedBrief) {
      const seriesNameInput = document.getElementById("series-name");
      const seriesThemeInput = document.getElementById("series-theme");
      const seriesCountInput = document.getElementById("series-count");
      const seriesDescriptionInput = document.getElementById("series-description");

      if (!seriesNameInput.value.trim()) {
        setValue("series-name", response.suggestedBrief.seriesName);
      }
      if (!seriesThemeInput.value.trim()) {
        setValue("series-theme", response.suggestedBrief.theme);
      }
      if (!Number(seriesCountInput.value)) {
        setValue("series-count", response.suggestedBrief.totalBooks);
      }
      if (!seriesDescriptionInput.value.trim()) {
        setValue("series-description", response.suggestedBrief.description);
      }
    }
    setPlannerStatus("success", options.successText);
  } catch (error) {
    setPlannerStatus("error", `Chat failed: ${error.message}`);
    alert(`Chat failed: ${error.message}`);
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
}

async function previewPlan() {
  const button = document.getElementById("preview-plan-btn");
  const originalText = button.textContent;
  button.disabled = true;
  button.textContent = "Working...";
  setPlannerStatus("running", "Generating final plan...");
  try {
    state.preview = await apiPost("/api/planner/preview", collectPlanForm());
    renderPreview();
    setPlannerStatus("success", `Plan ready. ${state.preview.books.length} book(s) generated.`);
  } catch (error) {
    setPlannerStatus("error", `Plan generation failed: ${error.message}`);
    alert(`Plan generation failed: ${error.message}`);
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
}

function renderPreview() {
  const container = document.getElementById("plan-preview");
  if (!state.preview) {
    container.innerHTML = `<div class="stack-item">Generate a plan after the AI discussion, then review and export it here.</div>`;
    return;
  }
  container.innerHTML = `
    <div class="preview-book preview-summary">
      <strong>${escapeHtml(state.preview.series.name)}</strong>
      <div>${escapeHtml(state.preview.series.description)}</div>
      <div class="hint">Review the generated books below. You can edit fields before exporting.</div>
    </div>
    ${state.preview.books.map((book, index) => {
      const characters = normalizeCharacterList(book.main_characters || [])
        .map((character) => `${character.name}|${character.role}|${character.appearance}`)
        .join("\n");
      return `
        <details class="preview-book editable-book" ${index === 0 ? "open" : ""}>
          <summary>
            <span><strong>${index + 1}. ${escapeHtml(book.title)}</strong></span>
            <span>${escapeHtml(state.preview.schedules[index].replace("T", " ").slice(0, 16))}</span>
          </summary>
          <div class="editable-grid" data-book-index="${index}">
            <label>Schedule<input data-field="schedule" type="datetime-local" value="${escapeAttribute(toDateTimeLocal(state.preview.schedules[index]))}" /></label>
            <label>Title<input data-field="title" value="${escapeAttribute(book.title)}" /></label>
            <label>Story Background<textarea data-field="story_background" rows="2">${escapeHtml(book.story_background)}</textarea></label>
            <label>Protagonist<textarea data-field="protagonist" rows="2">${escapeHtml(book.protagonist)}</textarea></label>
            <label>Main Characters<textarea data-field="main_characters" rows="5">${escapeHtml(characters)}</textarea></label>
            <label>Plot Summary<textarea data-field="plot_summary" rows="3">${escapeHtml(book.plot_summary)}</textarea></label>
            <label>ChildrenBooks storyIdea<textarea data-field="story_idea_final" rows="4">${escapeHtml(book.story_idea_final)}</textarea></label>
            <div class="api-field-grid">
              <label>ageRange<input data-field="reader_age" value="${escapeAttribute(book.reader_age)}" /></label>
              <label>style<input data-field="illustration_style" value="${escapeAttribute(book.illustration_style)}" /></label>
              <label>pageCount<input data-field="page_count" type="number" min="1" max="15" value="${book.page_count}" /></label>
              <label>tone<input data-field="tone" value="${escapeAttribute(book.tone)}" /></label>
              <label>language<input data-field="language" value="${escapeAttribute(book.language)}" /></label>
              <label>wordCount<input data-field="word_count" type="number" min="50" value="${book.word_count}" /></label>
            </div>
          </div>
        </details>
      `;
    }).join("")}
  `;
}

async function createSeries() {
  if (!state.preview) {
    alert("Generate a plan first.");
    return;
  }
  setPlannerStatus("running", "Exporting plan to tasks...");
  try {
    await apiPost("/api/series", collectEditedPreviewPayload());
    state.preview = null;
    renderPreview();
    await refreshAll();
    setPlannerStatus("success", "Plan exported. Tasks and calendar are updated.");
    document.querySelector('[data-tab="tasks"]').click();
  } catch (error) {
    setPlannerStatus("error", `Export failed: ${error.message}`);
    alert(`Export failed: ${error.message}`);
  }
}

async function saveSettings() {
  const payload = {
    childrenbooks_api_key: document.getElementById("childrenbooks-api-key").value.trim(),
    glm_api_key: document.getElementById("glm-api-key").value.trim(),
    childrenbooks_mode: document.getElementById("childrenbooks-mode").value,
    glm_provider: document.getElementById("glm-provider").value,
    glm_model: document.getElementById("glm-model").value.trim() || "glm-5.1",
    default_age_range: document.getElementById("default-age-range").value,
    default_language: document.getElementById("default-language").value,
    default_style: document.getElementById("default-style").value.trim(),
    default_page_count: Number(document.getElementById("default-page-count").value),
    default_tone: document.getElementById("default-tone").value.trim(),
    poll_interval_seconds: Number(document.getElementById("poll-interval-seconds").value),
  };
  localStorage.setItem("childrenbooks_api_key", payload.childrenbooks_api_key);
  localStorage.setItem("glm_api_key", payload.glm_api_key);
  await apiPost("/api/settings", payload);
  await loadSettings();
  alert("Settings saved.");
}

async function runWorker() {
  const result = await apiGet("/api/worker/run");
  document.getElementById("worker-status").textContent = `Worker: created ${result.created} task(s), polled ${result.polled} task(s).`;
  await refreshAll();
}

async function seedDemo() {
  try {
    await apiPost("/api/series", {
      seriesName: "Princess Story Series",
      theme: "Princess Adventure",
      totalBooks: 4,
      description: "Demo series with a few sample scheduled books.",
      startDate: document.getElementById("series-start-date").value,
      publishTime: "09:00",
      intervalDays: 2,
      schedules: [],
      books: [],
    });
  } catch (_) {
    // Best effort only.
  }
  await refreshAll();
}

async function clearChat() {
  if (!confirm("Clear planner conversation history?")) return;
  await apiPost("/api/planner/clear", {});
  setPlannerStatus("idle", "Conversation cleared. Confirm a new publish brief when ready.");
  await loadMessages();
}

function toggleHistory() {
  state.historyCollapsed = !state.historyCollapsed;
  document.getElementById("chat-list").classList.toggle("is-collapsed", state.historyCollapsed);
  document.getElementById("toggle-history-btn").textContent = state.historyCollapsed ? "Show History" : "Hide History";
}

function collectPlanForm() {
  return {
    seriesName: document.getElementById("series-name").value.trim(),
    theme: document.getElementById("series-theme").value.trim(),
    totalBooks: Number(document.getElementById("series-count").value),
    startDate: document.getElementById("series-start-date").value,
    publishTime: document.getElementById("series-publish-time").value,
    intervalDays: Number(document.getElementById("series-interval-days").value),
    ageRange: document.getElementById("series-age-range").value,
    tone: document.getElementById("series-tone").value,
    pageCount: Number(document.getElementById("series-page-count").value),
    illustrationStyle: document.getElementById("series-style").value,
    language: document.getElementById("series-language").value,
    description: document.getElementById("series-description").value.trim(),
  };
}

function collectEditedPreviewPayload() {
  const series = {
    ...state.preview.series,
    name: document.getElementById("series-name").value.trim() || state.preview.series.name,
    theme: document.getElementById("series-theme").value.trim() || state.preview.series.theme,
    description: document.getElementById("series-description").value.trim() || state.preview.series.description,
    total_books: Number(document.getElementById("series-count").value) || state.preview.series.total_books,
  };
  const books = [...document.querySelectorAll(".editable-grid")].map((card) => ({
    title: card.querySelector('[data-field="title"]').value.trim(),
    story_background: card.querySelector('[data-field="story_background"]').value.trim(),
    protagonist: card.querySelector('[data-field="protagonist"]').value.trim(),
    main_characters: parseCharacterLines(card.querySelector('[data-field="main_characters"]').value),
    plot_summary: card.querySelector('[data-field="plot_summary"]').value.trim(),
    story_style: card.querySelector('[data-field="tone"]').value.trim(),
    page_count: Number(card.querySelector('[data-field="page_count"]').value),
    word_count: Number(card.querySelector('[data-field="word_count"]').value),
    language: card.querySelector('[data-field="language"]').value.trim(),
    illustration_style: card.querySelector('[data-field="illustration_style"]').value.trim(),
    reader_age: card.querySelector('[data-field="reader_age"]').value.trim(),
    tone: card.querySelector('[data-field="tone"]').value.trim(),
    story_idea_final: card.querySelector('[data-field="story_idea_final"]').value.trim(),
  }));
  const schedules = [...document.querySelectorAll('[data-field="schedule"]')].map((input) => `${input.value || `${formatDate(new Date())}T09:00`}:00`);
  return { series, books, schedules };
}

function parseCharacterLines(raw) {
  return raw.split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
    const [name, role, appearance] = line.split("|").map((part) => (part || "").trim());
    return {
      name: name || "Unnamed Character",
      role: role || "Main Character",
      appearance: appearance || "Appearance description needed.",
    };
  });
}

function normalizeCharacterList(rawList) {
  return rawList.map((item) => {
    if (typeof item === "string") {
      return { name: item, role: "Main Character", appearance: "Appearance description needed." };
    }
    return {
      name: item.name || "Unnamed Character",
      role: item.role || "Main Character",
      appearance: item.appearance || "Appearance description needed.",
    };
  });
}

async function rescheduleSelectedTask() {
  if (!state.selectedTaskId) {
    alert("Select a task from the calendar first.");
    return;
  }
  const date = document.getElementById("calendar-reschedule-date").value;
  const time = document.getElementById("calendar-reschedule-time").value || "09:00";
  if (!date) {
    alert("Pick a new date first.");
    return;
  }
  await apiPost(`/api/tasks/${state.selectedTaskId}/reschedule`, { scheduledAt: `${date}T${time}:00` });
  state.selectedDate = date;
  await refreshAll();
}

async function deleteTask(taskId) {
  if (!confirm("Delete this task?")) return;
  const result = await apiDelete(`/api/tasks/${taskId}`);
  if (!result.deleted) {
    alert("Delete failed.");
    return;
  }
  closeModal("task-modal");
  await refreshAll();
}

async function pauseTask(taskId) {
  await apiPost(`/api/tasks/${taskId}/pause`, {});
  if (state.selectedTaskId === taskId) closeModal("task-modal");
  await refreshAll();
}

async function resumeTask(taskId) {
  await apiPost(`/api/tasks/${taskId}/resume`, {});
  if (state.selectedTaskId === taskId) closeModal("task-modal");
  await refreshAll();
}

async function clearAllTasks() {
  if (!confirm("Delete all tasks, including completed ones?")) return;
  const result = await apiPost("/api/tasks/clear-all", {});
  alert(`Deleted ${result.deleted} task(s).`);
  closeModal("task-modal");
  await refreshAll();
}

function jumpToToday() {
  const now = new Date();
  state.currentMonth = new Date(now.getFullYear(), now.getMonth(), 1);
  state.selectedDate = formatDate(now);
  setValue("calendar-jump-date", state.selectedDate);
  renderCalendar();
}

function jumpToDate() {
  const value = document.getElementById("calendar-jump-date").value;
  if (!value) return;
  const target = new Date(`${value}T00:00:00`);
  state.currentMonth = new Date(target.getFullYear(), target.getMonth(), 1);
  state.selectedDate = value;
  renderCalendar();
}

function shiftMonth(offset) {
  state.currentMonth = new Date(state.currentMonth.getFullYear(), state.currentMonth.getMonth() + offset, 1);
  renderCalendar();
}

function hydrateLocalKeys() {
  document.getElementById("childrenbooks-api-key").value = localStorage.getItem("childrenbooks_api_key") || "";
  document.getElementById("glm-api-key").value = localStorage.getItem("glm_api_key") || "";
}

function seedDateDefaults() {
  const today = formatDate(new Date());
  setValue("series-start-date", today);
  setValue("calendar-jump-date", today);
}

function setPlannerStatus(kind, text) {
  state.plannerStatus = {
    busy: kind === "running",
    text,
    time: new Date().toLocaleTimeString("zh-CN", { hour12: false }),
    kind,
  };
  renderPlannerStatus();
}

function renderPlannerStatus() {
  const badge = document.getElementById("planner-status-badge");
  const text = document.getElementById("planner-status-text");
  const time = document.getElementById("planner-status-time");
  if (!badge || !text || !time) return;
  badge.className = "badge";
  if (state.plannerStatus.kind === "running") {
    badge.classList.add("badge-running");
    badge.textContent = "Running";
  } else if (state.plannerStatus.kind === "success") {
    badge.classList.add("badge-published");
    badge.textContent = "Done";
  } else if (state.plannerStatus.kind === "error") {
    badge.classList.add("badge-error");
    badge.textContent = "Error";
  } else {
    badge.classList.add("badge-pending");
    badge.textContent = "Idle";
  }
  text.textContent = state.plannerStatus.text;
  time.textContent = state.plannerStatus.time;
}

function humanizeTaskStatus(status) {
  if (status === "completed") return "已发布";
  if (status === "failed") return "发布失败";
  if (status === "pending" || status === "processing") return "发布中";
  return "待发布";
}

function humanizeEventType(eventType) {
  const labels = {
    scheduled: "已排期",
    rescheduled: "已改期",
    publish_attempt: "开始发布",
    accepted: "API 已接受",
    poll: "状态轮询",
    retry: "等待重试",
    completed: "发布完成",
    failed: "发布失败",
    error: "错误",
  };
  return labels[eventType] || eventType;
}

function metricCard(label, value) {
  return `<div class="metric"><div class="metric-label">${escapeHtml(label)}</div><div class="metric-value">${value}</div></div>`;
}

function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

function formatDate(date) {
  return `${date.getFullYear()}-${`${date.getMonth() + 1}`.padStart(2, "0")}-${`${date.getDate()}`.padStart(2, "0")}`;
}

function toDateTimeLocal(value) {
  return value.slice(0, 16);
}

function setValue(id, value) {
  const el = document.getElementById(id);
  if (el && value !== undefined && value !== null) el.value = value;
}

async function apiGet(url) {
  const response = await fetch(url);
  if (!response.ok) {
    const message = await readErrorMessage(response, `GET ${url} failed`);
    throw new Error(message);
  }
  return response.json();
}

async function apiPost(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const message = await readErrorMessage(response, `POST ${url} failed`);
    throw new Error(message);
  }
  return response.json();
}

async function apiDelete(url) {
  const response = await fetch(url, { method: "DELETE" });
  if (!response.ok) {
    const message = await readErrorMessage(response, `DELETE ${url} failed`);
    throw new Error(message);
  }
  return response.json();
}

async function readErrorMessage(response, fallback) {
  try {
    const data = await response.json();
    if (data && data.error) return data.error;
  } catch (_) {
    try {
      const text = await response.text();
      if (text) return text;
    } catch (_) {
      // Ignore.
    }
  }
  return fallback;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function escapeAttribute(value) {
  return escapeHtml(value).replaceAll("\n", "&#10;");
}

function humanizeTaskStatus(status) {
  if (status === "completed") return "已发布";
  if (status === "paused") return "已暂停";
  if (status === "failed") return "发布失败";
  if (status === "pending" || status === "processing") return "发布中";
  return "待发布";
}

function humanizeEventType(eventType) {
  const labels = {
    scheduled: "已排期",
    rescheduled: "已改期",
    paused: "已暂停",
    resumed: "已恢复",
    publish_attempt: "开始发布",
    accepted: "API 已接受",
    poll: "状态轮询",
    retry: "等待重试",
    completed: "发布完成",
    failed: "发布失败",
    error: "错误",
  };
  return labels[eventType] || eventType;
}
