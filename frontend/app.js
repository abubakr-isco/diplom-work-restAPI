(() => {
  "use strict";

  const API_BASE = (window.TASK_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
  const TOKEN_KEY = "ritm_token";

  const STATUS_LABELS = {
    todo: "К выполнению",
    in_progress: "В работе",
    done: "Выполнено",
  };

  const PRIORITY_LABELS = {
    1: "Низкий",
    2: "Средний",
    3: "Высокий",
  };

  const FIELD_LABELS = {
    username: "Имя пользователя",
    password: "Пароль",
    email: "Email",
    title: "Название",
    description: "Описание",
    category: "Категория",
    status: "Статус",
    priority: "Приоритет",
    deadline: "Дедлайн",
    name: "Название категории",
    days: "Количество дней",
    non_field_errors: "",
    detail: "",
  };

  const ICONS = {
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.2 4.2L19 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    calendar: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5.5" width="16" height="14" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8 3.5v4M16 3.5v4M4 10h16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    folder: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    pencil: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="m13.5 7.5 3 3" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
    trash: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V5h6v2m-8 0 1 12h8l1-12M10 11v5m4-5v5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="m16 16 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  };

  const state = {
    token: localStorage.getItem(TOKEN_KEY) || "",
    user: null,
    categories: [],
    tasks: null,
    page: 1,
    filters: {
      search: "",
      status: "",
      priority: "",
      category: "",
      overdue: "",
      ordering: "-created_at",
    },
    editingTask: null,
    currentPage: "tasks",
    dailyDays: 7,
    searchTimer: null,
  };

  const els = {};

  class ApiError extends Error {
    constructor(message, status = 0, data = null) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.data = data;
    }
  }

  function $(id) {
    return document.getElementById(id);
  }

  function $$(selector) {
    return Array.from(document.querySelectorAll(selector));
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[char]);
  }

  function pluralize(count, forms) {
    const n10 = count % 10;
    const n100 = count % 100;
    if (n10 === 1 && n100 !== 11) return forms[0];
    if (n10 >= 2 && n10 <= 4 && (n100 < 12 || n100 > 14)) return forms[1];
    return forms[2];
  }

  function localISODate(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function parseISODate(value) {
    const [year, month, day] = value.split("-").map(Number);
    return new Date(year, month - 1, day);
  }

  function formatShortDate(value) {
    if (value === localISODate()) return "сегодня";
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    if (value === localISODate(tomorrow)) return "завтра";
    const formatted = new Intl.DateTimeFormat("ru-RU", {
      day: "numeric",
      month: "short",
    }).format(parseISODate(value));
    return `${formatted.replace(".", "")}.`;
  }

  function formatFullDate(value) {
    return new Intl.DateTimeFormat("ru-RU", {
      day: "numeric",
      month: "long",
      year: "numeric",
    }).format(parseISODate(value));
  }

  function formatApiError(data, status) {
    if (status === 401) return "Требуется вход. Проверьте логин и пароль или войдите снова.";
    if (status === 403) return "Недостаточно прав для этого действия.";
    if (status === 404) return "Не найдено. Возможно, запись уже удалена.";
    if (status >= 500) return "Ошибка на сервере. Попробуйте позже.";
    if (!data) return `Запрос не выполнен (код ${status}).`;
    if (typeof data === "string") return data;
    if (Array.isArray(data)) return data.map(String).join(" ");

    const parts = [];
    for (const [key, value] of Object.entries(data)) {
      let text;
      if (Array.isArray(value)) {
        text = value.map((item) => (typeof item === "string" ? item : JSON.stringify(item))).join(" ");
      } else if (typeof value === "string") {
        text = value;
      } else if (value && typeof value === "object") {
        text = JSON.stringify(value);
      } else {
        text = String(value);
      }
      if (!text) continue;
      const label = FIELD_LABELS[key];
      parts.push(label ? `${label}: ${text}` : text);
    }
    return parts.join(" · ") || `Запрос не выполнен (код ${status}).`;
  }

  function setToken(token) {
    state.token = token || "";
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch (error) {
      // localStorage may be unavailable in private mode; session still works in memory
    }
  }

  async function api(path, { method = "GET", body, auth = true } = {}) {
    const headers = { Accept: "application/json" };
    if (auth && state.token) headers.Authorization = `Token ${state.token}`;
    const options = { method, headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }

    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, options);
    } catch (networkError) {
      throw new ApiError(
        `Не удалось связаться с сервером ${API_BASE}. Проверьте, что API запущен, а адрес в config.js указан верно.`,
        0
      );
    }

    if (response.status === 204) return null;

    const text = await response.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (error) {
        data = text;
      }
    }

    if (!response.ok) {
      if (response.status === 401 && auth) handleSessionExpired();
      throw new ApiError(formatApiError(data, response.status), response.status, data);
    }
    return data;
  }

  function setError(element, message) {
    if (!element) return;
    if (message) {
      element.textContent = message;
      element.hidden = false;
    } else {
      element.textContent = "";
      element.hidden = true;
    }
  }

  function setButtonLoading(button, isLoading, loadingText, idleText) {
    if (!button) return;
    button.disabled = isLoading;
    button.textContent = isLoading ? loadingText : idleText;
  }

  let toastTimer = null;
  function showToast(message, type = "success") {
    if (!els.toast) return;
    window.clearTimeout(toastTimer);
    els.toast.textContent = message;
    els.toast.className = `toast${type === "error" ? " is-error" : ""}`;
    els.toast.hidden = false;
    toastTimer = window.setTimeout(() => {
      els.toast.hidden = true;
    }, 3400);
  }

  /* ---------- Modals ---------- */

  function openModal(overlay) {
    overlay.hidden = false;
    document.body.style.overflow = "hidden";
  }

  function closeModal(overlay) {
    overlay.hidden = true;
    if (els.taskModal.hidden && els.categoriesModal.hidden) {
      document.body.style.overflow = "";
    }
    if (overlay === els.taskModal) state.editingTask = null;
  }

  function closeAllModals() {
    if (els.taskModal) closeModal(els.taskModal);
    if (els.categoriesModal) closeModal(els.categoriesModal);
  }

  /* ---------- Auth ---------- */

  function resetAuthForms() {
    if (els.loginForm) els.loginForm.reset();
    if (els.registerForm) els.registerForm.reset();
    setError(els.loginError, "");
    setError(els.registerError, "");
  }

  function switchAuthTab(tab) {
    const isLogin = tab === "login";
    els.tabLogin.classList.toggle("is-active", isLogin);
    els.tabLogin.setAttribute("aria-selected", String(isLogin));
    els.tabRegister.classList.toggle("is-active", !isLogin);
    els.tabRegister.setAttribute("aria-selected", String(!isLogin));
    els.loginFormWrap.hidden = !isLogin;
    els.registerFormWrap.hidden = isLogin;
    setError(els.loginError, "");
    setError(els.registerError, "");
  }

  function showAuth(tab = "login", message = "") {
    els.appView.hidden = true;
    els.authView.hidden = false;
    switchAuthTab(tab);
    if (message) setError(tab === "login" ? els.loginError : els.registerError, message);
  }

  function handleSessionExpired() {
    if (!state.token) return;
    setToken("");
    state.user = null;
    closeAllModals();
    resetAuthForms();
    showAuth("login", "Сессия истекла. Войдите снова.");
  }

  async function handleLogin(event) {
    event.preventDefault();
    if (els.loginSubmit.disabled) return;
    setError(els.loginError, "");

    const username = els.loginUsername.value.trim();
    const password = els.loginPassword.value;
    if (!username || !password) {
      setError(els.loginError, "Введите имя пользователя и пароль.");
      return;
    }

    setButtonLoading(els.loginSubmit, true, "Входим…", "Войти");
    try {
      const data = await api("/api/auth/login/", {
        method: "POST",
        body: { username, password },
        auth: false,
      });
      setToken(data.token);
      state.user = await api("/api/auth/me/");
      els.loginForm.reset();
      await enterApp();
    } catch (error) {
      setError(els.loginError, error.message);
    } finally {
      setButtonLoading(els.loginSubmit, false, "", "Войти");
    }
  }

  async function handleRegister(event) {
    event.preventDefault();
    if (els.registerSubmit.disabled) return;
    setError(els.registerError, "");

    const username = els.registerUsername.value.trim();
    const email = els.registerEmail.value.trim();
    const password = els.registerPassword.value;
    const password2 = els.registerPassword2.value;

    if (!username) {
      setError(els.registerError, "Придумайте имя пользователя.");
      return;
    }
    if (!password) {
      setError(els.registerError, "Введите пароль.");
      return;
    }
    if (password.length < 8) {
      setError(els.registerError, "Пароль должен быть не короче 8 символов.");
      return;
    }
    if (password !== password2) {
      setError(els.registerError, "Пароли не совпадают.");
      return;
    }

    setButtonLoading(els.registerSubmit, true, "Создаём аккаунт…", "Зарегистрироваться");
    try {
      const body = { username, password };
      if (email) body.email = email;
      await api("/api/auth/register/", { method: "POST", body, auth: false });
      const data = await api("/api/auth/login/", {
        method: "POST",
        body: { username, password },
        auth: false,
      });
      setToken(data.token);
      state.user = await api("/api/auth/me/");
      els.registerForm.reset();
      await enterApp();
      showToast("Аккаунт создан. Добро пожаловать!");
    } catch (error) {
      setError(els.registerError, error.message);
    } finally {
      setButtonLoading(els.registerSubmit, false, "", "Зарегистрироваться");
    }
  }

  async function handleLogout() {
    try {
      if (state.token) await api("/api/auth/logout/", { method: "POST" });
    } catch (error) {
      // локальную сессию всё равно очищаем
    } finally {
      setToken("");
      state.user = null;
      state.categories = [];
      state.tasks = null;
      state.page = 1;
      closeAllModals();
      resetAuthForms();
      showAuth("login");
      showToast("Вы вышли из аккаунта");
    }
  }

  async function enterApp() {
    els.authView.hidden = true;
    els.appView.hidden = false;

    els.userName.textContent = state.user.username;
    const initial = (state.user.username || "?").trim().charAt(0).toUpperCase();
    els.userAvatar.textContent = initial || "?";

    const dateText = new Intl.DateTimeFormat("ru-RU", {
      weekday: "long",
      day: "numeric",
      month: "long",
    }).format(new Date());
    els.todayLabel.textContent = dateText.charAt(0).toUpperCase() + dateText.slice(1);

    state.page = 1;
    state.filters = {
      search: "",
      status: "",
      priority: "",
      category: "",
      overdue: "",
      ordering: "-created_at",
    };
    state.dailyDays = 7;
    $$(".js-days").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.days === "7");
    });
    syncFilterControls();
    await loadCategories();
    switchPage("tasks");
  }

  /* ---------- Categories ---------- */

  function fillCategoryFilter(selected = "") {
    const value = String(selected ?? "");
    els.categoryFilter.innerHTML =
      '<option value="">Все категории</option>' +
      state.categories
        .map((category) => `<option value="${category.id}">${escapeHtml(category.name)}</option>`)
        .join("");
    const exists = state.categories.some((category) => String(category.id) === value);
    els.categoryFilter.value = exists ? value : "";
  }

  function fillTaskCategorySelect(selected = "") {
    const value = String(selected ?? "");
    els.taskCategory.innerHTML =
      '<option value="">Без категории</option>' +
      state.categories
        .map((category) => `<option value="${category.id}">${escapeHtml(category.name)}</option>`)
        .join("");
    const exists = state.categories.some((category) => String(category.id) === value);
    els.taskCategory.value = exists ? value : "";
  }

  function renderCategoriesModal() {
    if (!state.categories.length) {
      els.categoryList.innerHTML =
        '<p class="category-empty">Категорий пока нет. Добавьте первую, например «Учёба».</p>';
      return;
    }
    els.categoryList.innerHTML = state.categories
      .map(
        (category) => `
          <div class="category-row">
            <span class="category-row-name">${escapeHtml(category.name)}</span>
            <button type="button" class="icon-btn danger" data-category-delete="${category.id}" aria-label="Удалить категорию ${escapeHtml(category.name)}" title="Удалить категорию">
              ${ICONS.trash}
            </button>
          </div>`
      )
      .join("");
  }

  async function loadCategories() {
    try {
      const data = await api("/api/categories/");
      state.categories = Array.isArray(data) ? data : [];
    } catch (error) {
      state.categories = [];
      showToast(error.message, "error");
    }
    fillCategoryFilter(state.filters.category);
    fillTaskCategorySelect(els.taskCategory ? els.taskCategory.value : "");
    renderCategoriesModal();
  }

  function openCategoriesModal() {
    setError(els.categoryError, "");
    els.categoryNameInput.value = "";
    renderCategoriesModal();
    openModal(els.categoriesModal);
    window.setTimeout(() => els.categoryNameInput.focus(), 40);
  }

  async function handleCategoryCreate(event) {
    event.preventDefault();
    setError(els.categoryError, "");
    const name = els.categoryNameInput.value.trim();
    if (!name) {
      setError(els.categoryError, "Введите название категории.");
      return;
    }
    const button = els.categoryForm.querySelector('button[type="submit"]');
    setButtonLoading(button, true, "Добавляем…", "Добавить");
    try {
      await api("/api/categories/", { method: "POST", body: { name } });
      els.categoryNameInput.value = "";
      await loadCategories();
      showToast(`Категория «${name}» добавлена`);
    } catch (error) {
      setError(els.categoryError, error.message);
    } finally {
      setButtonLoading(button, false, "", "Добавить");
    }
  }

  async function handleCategoryListClick(event) {
    const button = event.target.closest("[data-category-delete]");
    if (!button) return;
    const id = Number(button.dataset.categoryDelete);
    const category = state.categories.find((item) => item.id === id);
    if (!category) return;
    if (!window.confirm(`Удалить категорию «${category.name}»? Задачи останутся без категории.`)) return;

    button.disabled = true;
    try {
      await api(`/api/categories/${id}/`, { method: "DELETE" });
      if (state.filters.category === String(id)) {
        state.filters.category = "";
        fillCategoryFilter("");
      }
      await loadCategories();
      showToast("Категория удалена");
      if (state.currentPage === "tasks") await loadTasks({ silent: true });
    } catch (error) {
      setError(els.categoryError, error.message);
      button.disabled = false;
    }
  }

  function toggleNewCategoryRow() {
    const willShow = els.newCategoryRow.hidden;
    els.newCategoryRow.hidden = !willShow;
    setError(els.taskFormError, "");
    if (willShow) {
      els.newCategoryName.value = "";
      els.newCategoryName.focus();
    }
  }

  async function handleQuickCategoryCreate() {
    setError(els.taskFormError, "");
    const name = els.newCategoryName.value.trim();
    if (!name) {
      setError(els.taskFormError, "Введите название новой категории.");
      els.newCategoryName.focus();
      return;
    }
    els.saveNewCategoryBtn.disabled = true;
    try {
      const created = await api("/api/categories/", { method: "POST", body: { name } });
      await loadCategories();
      fillTaskCategorySelect(created.id);
      els.newCategoryRow.hidden = true;
      els.newCategoryName.value = "";
      showToast(`Категория «${name}» добавлена`);
    } catch (error) {
      setError(els.taskFormError, error.message);
    } finally {
      els.saveNewCategoryBtn.disabled = false;
    }
  }

  /* ---------- Tasks ---------- */

  function syncFilterControls() {
    els.searchInput.value = state.filters.search;
    els.statusFilter.value = state.filters.status;
    els.priorityFilter.value = state.filters.priority;
    els.categoryFilter.value = state.filters.category;
    els.overdueFilter.checked = state.filters.overdue === "true";
    els.orderingFilter.value = state.filters.ordering;
  }

  function buildTasksQuery() {
    const params = new URLSearchParams();
    const { search, status, priority, category, overdue, ordering } = state.filters;
    if (search) params.set("search", search);
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    if (category) params.set("category", category);
    if (overdue) params.set("overdue", overdue);
    if (ordering) params.set("ordering", ordering);
    if (state.page > 1) params.set("page", String(state.page));
    const query = params.toString();
    return query ? `?${query}` : "";
  }

  function handleSearchInput() {
    window.clearTimeout(state.searchTimer);
    state.searchTimer = window.setTimeout(() => {
      state.filters.search = els.searchInput.value.trim();
      state.page = 1;
      loadTasks();
    }, 350);
  }

  function applyFilters() {
    window.clearTimeout(state.searchTimer);
    state.filters.search = els.searchInput.value.trim();
    state.filters.status = els.statusFilter.value;
    state.filters.priority = els.priorityFilter.value;
    state.filters.category = els.categoryFilter.value;
    state.filters.ordering = els.orderingFilter.value;
    state.filters.overdue = els.overdueFilter.checked ? "true" : "";
    state.page = 1;
    loadTasks();
  }

  function resetFilters() {
    window.clearTimeout(state.searchTimer);
    state.filters = {
      search: "",
      status: "",
      priority: "",
      category: "",
      overdue: "",
      ordering: "-created_at",
    };
    state.page = 1;
    syncFilterControls();
    loadTasks();
  }

  async function loadTasks({ silent = false } = {}) {
    if (state.currentPage !== "tasks") return;
    if (!silent) {
      els.ledger.innerHTML =
        '<div class="ledger-loading"><div class="spinner"></div>Загружаем задачи…</div>';
      els.pagination.hidden = true;
    }
    try {
      const data = await api(`/api/tasks/${buildTasksQuery()}`);
      state.tasks = data;
      renderTasks();
    } catch (error) {
      if (error.status === 404 && state.page > 1) {
        state.page = 1;
        return loadTasks({ silent });
      }
      renderTasksError(error);
    }
  }

  function renderTasksError(error) {
    els.ledger.innerHTML = `
      <div class="ledger-error">
        <p>${escapeHtml(error.message)}</p>
        <button type="button" class="btn btn-ghost btn-small" data-action="retry">Попробовать снова</button>
      </div>`;
    els.pagination.hidden = true;
  }

  function taskRowHtml(task) {
    const done = task.status === "done";
    const category = task.category
      ? state.categories.find((item) => item.id === task.category)
      : null;
    const statusClass =
      task.status === "in_progress"
        ? "tag-status-progress"
        : done
          ? "tag-status-done"
          : "tag-status-todo";
    const priority = Number(task.priority) || 2;

    let deadlineTag = "";
    if (task.deadline) {
      const overdue = Boolean(task.is_overdue);
      deadlineTag = `
        <span class="tag tag-deadline ${overdue ? "is-overdue" : ""}">
          ${ICONS.calendar}
          ${overdue ? `Просрочено · ${escapeHtml(formatShortDate(task.deadline))}` : `До ${escapeHtml(formatShortDate(task.deadline))}`}
        </span>`;
    }

    return `
      <article class="task-row ${done ? "is-done" : ""}" data-id="${task.id}" data-priority="${priority}">
        <button type="button" class="task-check" data-action="toggle" aria-label="${done ? "Вернуть задачу в работу" : "Отметить задачу выполненной"}" title="${done ? "Вернуть в работу" : "Отметить выполненной"}">
          ${ICONS.check}
        </button>
        <div class="task-main">
          <h2 class="task-title">${escapeHtml(task.title)}</h2>
          ${task.description ? `<p class="task-desc">${escapeHtml(task.description)}</p>` : ""}
          <div class="task-meta">
            <span class="tag ${statusClass}">${escapeHtml(STATUS_LABELS[task.status] || task.status)}</span>
            ${category ? `<span class="tag tag-category">${ICONS.folder}${escapeHtml(category.name)}</span>` : ""}
            <span class="tag tag-priority-${priority}">${escapeHtml(PRIORITY_LABELS[priority] || String(priority))} приоритет</span>
            ${deadlineTag}
          </div>
        </div>
        <div class="task-actions">
          <button type="button" class="icon-btn" data-action="edit" aria-label="Редактировать задачу" title="Редактировать">
            ${ICONS.pencil}
          </button>
          <button type="button" class="icon-btn danger" data-action="delete" aria-label="Удалить задачу" title="Удалить">
            ${ICONS.trash}
          </button>
        </div>
      </article>`;
  }

  function renderPagination(data) {
    const total = Number(data.count) || 0;
    const hasNext = Boolean(data.next);
    const hasPrev = Boolean(data.previous);
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(total / pageSize));

    if (!hasNext && !hasPrev) {
      els.pagination.hidden = true;
      return;
    }
    els.pagination.hidden = false;
    els.paginationInfo.textContent = `Страница ${state.page} из ${totalPages} · всего задач: ${total}`;
    els.prevPage.disabled = !hasPrev;
    els.nextPage.disabled = !hasNext;
  }

  function renderTasks() {
    const data = state.tasks;
    if (!data) return;
    const tasks = Array.isArray(data.results) ? data.results : [];

    if (!tasks.length) {
      const hasFilters = Boolean(
        state.filters.search ||
          state.filters.status ||
          state.filters.priority ||
          state.filters.category ||
          state.filters.overdue
      );
      if (hasFilters) {
        els.ledger.innerHTML = `
          <div class="empty-state">
            <div class="empty-mark">${ICONS.search}</div>
            <h2>Ничего не нашлось</h2>
            <p>Попробуйте изменить фильтры или поисковый запрос — возможно, нужная задача ждёт под другим условием.</p>
            <button type="button" class="btn btn-ghost" data-action="reset-filters-empty">Сбросить фильтры</button>
          </div>`;
      } else {
        els.ledger.innerHTML = `
          <div class="empty-state">
            <div class="empty-mark">${ICONS.check}</div>
            <h2>Здесь пока пусто</h2>
            <p>Запишите первое дело: название обязательно, а категорию, приоритет и дедлайн можно добавить по желанию.</p>
            <button type="button" class="btn btn-primary" data-action="new-task">＋ Новая задача</button>
          </div>`;
      }
      els.pagination.hidden = true;
      return;
    }

    els.ledger.innerHTML = tasks.map(taskRowHtml).join("");
    renderPagination(data);
  }

  async function toggleTask(task, button) {
    const newStatus = task.status === "done" ? "todo" : "done";
    button.disabled = true;
    try {
      await api(`/api/tasks/${task.id}/`, { method: "PATCH", body: { status: newStatus } });
      showToast(newStatus === "done" ? "Задача выполнена" : "Задача возвращена в работу");
      await loadTasks({ silent: true });
    } catch (error) {
      showToast(error.message, "error");
      button.disabled = false;
    }
  }

  async function deleteTask(task) {
    if (!window.confirm(`Удалить задачу «${task.title}»? Это действие нельзя отменить.`)) return;
    try {
      await api(`/api/tasks/${task.id}/`, { method: "DELETE" });
      showToast("Задача удалена");
      if (state.tasks && state.tasks.results.length === 1 && state.page > 1) {
        state.page -= 1;
      }
      await loadTasks({ silent: true });
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  async function handleLedgerClick(event) {
    const actionEl = event.target.closest("[data-action]");
    if (!actionEl) return;
    const action = actionEl.dataset.action;

    if (action === "new-task") {
      openTaskModal(null);
      return;
    }
    if (action === "reset-filters-empty") {
      resetFilters();
      return;
    }
    if (action === "retry") {
      loadTasks();
      return;
    }

    const row = actionEl.closest(".task-row");
    if (!row) return;
    const id = Number(row.dataset.id);
    const task =
      state.tasks && Array.isArray(state.tasks.results)
        ? state.tasks.results.find((item) => item.id === id)
        : null;
    if (!task) return;

    if (action === "toggle") await toggleTask(task, actionEl);
    else if (action === "edit") openTaskModal(task);
    else if (action === "delete") await deleteTask(task);
  }

  function changePage(delta) {
    const data = state.tasks;
    if (!data) return;
    if (delta > 0 && !data.next) return;
    if (delta < 0 && !data.previous) return;
    const target = state.page + delta;
    if (target < 1) return;
    state.page = target;
    loadTasks().then(() => {
      els.ledger.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function openTaskModal(task = null) {
    state.editingTask = task;
    setError(els.taskFormError, "");
    els.taskForm.reset();
    els.newCategoryRow.hidden = true;
    els.newCategoryName.value = "";
    fillTaskCategorySelect(task && task.category ? task.category : "");

    if (task) {
      els.taskModalTitle.textContent = "Редактировать задачу";
      els.taskSubmit.textContent = "Сохранить изменения";
      els.taskTitle.value = task.title || "";
      els.taskDescription.value = task.description || "";
      els.taskStatus.value = task.status || "todo";
      els.taskPriority.value = String(task.priority || 2);
      els.taskDeadline.value = task.deadline || "";
      els.taskDeadline.removeAttribute("min");
    } else {
      els.taskModalTitle.textContent = "Новая задача";
      els.taskSubmit.textContent = "Создать задачу";
      els.taskStatus.value = "todo";
      els.taskPriority.value = "2";
      els.taskDeadline.value = "";
      els.taskDeadline.min = localISODate();
    }

    openModal(els.taskModal);
    window.setTimeout(() => els.taskTitle.focus(), 40);
  }

  async function handleTaskSubmit(event) {
    event.preventDefault();
    if (els.taskSubmit.disabled) return;
    setError(els.taskFormError, "");

    const title = els.taskTitle.value.trim();
    if (!title) {
      setError(els.taskFormError, "Введите название задачи.");
      els.taskTitle.focus();
      return;
    }

    const payload = {
      title,
      description: els.taskDescription.value.trim(),
      category: els.taskCategory.value ? Number(els.taskCategory.value) : null,
      status: els.taskStatus.value,
      priority: Number(els.taskPriority.value),
      deadline: els.taskDeadline.value || null,
    };

    const editing = state.editingTask;
    const idleText = editing ? "Сохранить изменения" : "Создать задачу";
    setButtonLoading(els.taskSubmit, true, "Сохраняем…", idleText);

    try {
      if (editing) {
        const changes = {};
        if ((editing.title ?? "") !== payload.title) changes.title = payload.title;
        if ((editing.description ?? "") !== payload.description) {
          changes.description = payload.description;
        }
        const oldCategory =
          editing.category === null || editing.category === undefined ? "" : String(editing.category);
        const newCategory = payload.category === null ? "" : String(payload.category);
        if (oldCategory !== newCategory) changes.category = payload.category;
        if (editing.status !== payload.status) changes.status = payload.status;
        if (Number(editing.priority) !== Number(payload.priority)) {
          changes.priority = payload.priority;
        }
        if ((editing.deadline || null) !== payload.deadline) changes.deadline = payload.deadline;

        if (!Object.keys(changes).length) {
          closeModal(els.taskModal);
          showToast("Изменений нет");
          return;
        }
        await api(`/api/tasks/${editing.id}/`, { method: "PATCH", body: changes });
        showToast("Задача обновлена");
      } else {
        await api("/api/tasks/", { method: "POST", body: payload });
        state.page = 1;
        showToast("Задача создана");
      }
      closeModal(els.taskModal);
      await loadTasks({ silent: true });
    } catch (error) {
      setError(els.taskFormError, error.message);
    } finally {
      setButtonLoading(els.taskSubmit, false, "", idleText);
    }
  }

  /* ---------- Statistics ---------- */

  async function loadStats() {
    setError(els.progressError, "");
    try {
      const [summary, daily] = await Promise.all([
        api("/api/stats/summary/"),
        api(`/api/stats/daily/?days=${state.dailyDays}`),
      ]);
      renderSummary(summary);
      renderDaily(daily);
    } catch (error) {
      if (error.status !== 401) setError(els.progressError, error.message);
    }
  }

  function renderSummary(summary) {
    const total = Number(summary.total) || 0;
    const done = Number(summary.done) || 0;
    const rate = Number(summary.completion_rate) || 0;
    const rateText = Number.isInteger(rate) ? String(rate) : rate.toFixed(1);
    const clamped = Math.max(0, Math.min(100, rate));
    const circumference = 2 * Math.PI * 88;

    els.ringRate.textContent = `${rateText}%`;
    els.ringFill.style.strokeDasharray = String(circumference);
    els.ringFill.style.strokeDashoffset = String(circumference * (1 - clamped / 100));
    els.ringWrap.setAttribute("aria-label", `Выполнено ${rateText}% задач`);
    els.ringCaption.textContent = total
      ? `Выполнено ${done} из ${total} ${pluralize(total, ["задачи", "задач", "задач"])}. ${
          rate >= 50 ? "Хороший темп — продолжайте." : "Начните с одной небольшой задачи."
        }`
      : "Пока нет задач — самое время добавить первую.";

    els.statTotal.textContent = total;
    els.statTodo.textContent = Number(summary.todo) || 0;
    els.statProgress.textContent = Number(summary.in_progress) || 0;
    els.statDone.textContent = done;
    const overdue = Number(summary.overdue) || 0;
    els.statOverdue.textContent = overdue;
    els.statOverdueItem.classList.toggle("is-alert", overdue > 0);
  }

  function renderDaily(daily) {
    const results = Array.isArray(daily.results) ? daily.results : [];
    const counts = results.map((item) => Number(item.completed) || 0);
    const maxCount = Math.max(1, ...counts);
    const today = localISODate();
    const totalCompleted = Number(daily.total_completed) || 0;

    els.chartTotal.textContent = `Всего закрыто за период: ${totalCompleted}`;
    els.dailyBars.classList.toggle("is-dense", results.length > 14);
    els.dailyBars.setAttribute("role", "img");
    els.dailyBars.setAttribute(
      "aria-label",
      `График выполненных задач по дням: ${totalCompleted} за ${results.length} ${pluralize(results.length, ["день", "дня", "дней"])}`
    );

    els.dailyBars.innerHTML = results
      .map((item) => {
        const count = Number(item.completed) || 0;
        const height = count > 0 ? Math.max(2, Math.round((count / maxCount) * 100)) : 0;
        const isToday = item.date === today;
        const date = parseISODate(item.date);
        const label =
          results.length > 14
            ? String(date.getDate())
            : new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit" }).format(date);
        const title = `${formatFullDate(item.date)}: ${count} ${pluralize(count, ["задача", "задачи", "задач"])}`;
        return `
          <div class="bar-col ${isToday ? "is-today" : ""}" title="${escapeHtml(title)}">
            <span class="bar-value">${count > 0 ? count : ""}</span>
            <div class="bar-track"><div class="bar-fill" style="height:${height}%"></div></div>
            <span class="bar-date">${escapeHtml(label)}</span>
          </div>`;
      })
      .join("");
    els.chartNote.hidden = counts.some((count) => count > 0);
  }

  /* ---------- Navigation ---------- */

  function switchPage(page) {
    state.currentPage = page;
    $$(".js-nav").forEach((button) => {
      const active = button.dataset.page === page;
      button.classList.toggle("is-active", active);
      if (active) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    els.tasksPage.hidden = page !== "tasks";
    els.progressPage.hidden = page !== "progress";
    if (page === "tasks") loadTasks();
    else loadStats();
  }

  /* ---------- Init ---------- */

  function cacheElements() {
    els.authView = $("auth-view");
    els.tabLogin = $("tab-login");
    els.tabRegister = $("tab-register");
    els.loginFormWrap = $("login-form-wrap");
    els.registerFormWrap = $("register-form-wrap");
    els.loginForm = $("login-form");
    els.registerForm = $("register-form");
    els.loginUsername = $("login-username");
    els.loginPassword = $("login-password");
    els.loginError = $("login-error");
    els.loginSubmit = $("login-submit");
    els.registerUsername = $("register-username");
    els.registerEmail = $("register-email");
    els.registerPassword = $("register-password");
    els.registerPassword2 = $("register-password2");
    els.registerError = $("register-error");
    els.registerSubmit = $("register-submit");

    els.appView = $("app-view");
    els.userName = $("user-name");
    els.userAvatar = $("user-avatar");
    els.tasksPage = $("tasks-page");
    els.progressPage = $("progress-page");
    els.todayLabel = $("today-label");

    els.newTaskBtn = $("new-task-btn");
    els.categoriesBtn = $("categories-btn");
    els.searchInput = $("search-input");
    els.orderingFilter = $("ordering-filter");
    els.statusFilter = $("status-filter");
    els.priorityFilter = $("priority-filter");
    els.categoryFilter = $("category-filter");
    els.overdueFilter = $("overdue-filter");
    els.resetFilters = $("reset-filters");
    els.ledger = $("task-ledger");
    els.pagination = $("pagination");
    els.paginationInfo = $("pagination-info");
    els.prevPage = $("prev-page");
    els.nextPage = $("next-page");

    els.progressError = $("progress-error");
    els.ringWrap = $("ring-wrap");
    els.ringFill = $("ring-fill");
    els.ringRate = $("ring-rate");
    els.ringCaption = $("ring-caption");
    els.statTotal = $("stat-total");
    els.statTodo = $("stat-todo");
    els.statProgress = $("stat-progress");
    els.statDone = $("stat-done");
    els.statOverdue = $("stat-overdue");
    els.statOverdueItem = $("stat-overdue-item");
    els.chartTotal = $("chart-total");
    els.dailyBars = $("daily-bars");
    els.chartNote = $("chart-note");

    els.taskModal = $("task-modal");
    els.taskModalTitle = $("task-modal-title");
    els.taskForm = $("task-form");
    els.taskTitle = $("task-title");
    els.taskDescription = $("task-description");
    els.taskCategory = $("task-category");
    els.toggleNewCategory = $("toggle-new-category");
    els.newCategoryRow = $("new-category-row");
    els.newCategoryName = $("new-category-name");
    els.saveNewCategoryBtn = $("save-new-category");
    els.taskStatus = $("task-status");
    els.taskPriority = $("task-priority");
    els.taskDeadline = $("task-deadline");
    els.taskFormError = $("task-form-error");
    els.taskSubmit = $("task-submit");

    els.categoriesModal = $("categories-modal");
    els.categoryForm = $("category-form");
    els.categoryNameInput = $("category-name-input");
    els.categoryError = $("category-error");
    els.categoryList = $("category-list");

    els.toast = $("toast");
  }

  function bindEvents() {
    els.tabLogin.addEventListener("click", () => switchAuthTab("login"));
    els.tabRegister.addEventListener("click", () => switchAuthTab("register"));
    els.loginForm.addEventListener("submit", handleLogin);
    els.registerForm.addEventListener("submit", handleRegister);

    $$(".js-logout").forEach((button) => button.addEventListener("click", handleLogout));
    $$(".js-nav").forEach((button) => {
      button.addEventListener("click", () => switchPage(button.dataset.page));
    });

    els.newTaskBtn.addEventListener("click", () => openTaskModal(null));
    els.categoriesBtn.addEventListener("click", openCategoriesModal);
    els.searchInput.addEventListener("input", handleSearchInput);
    [els.statusFilter, els.priorityFilter, els.categoryFilter, els.orderingFilter].forEach(
      (select) => select.addEventListener("change", applyFilters)
    );
    els.overdueFilter.addEventListener("change", applyFilters);
    els.resetFilters.addEventListener("click", resetFilters);
    els.ledger.addEventListener("click", handleLedgerClick);
    els.prevPage.addEventListener("click", () => changePage(-1));
    els.nextPage.addEventListener("click", () => changePage(1));

    els.taskForm.addEventListener("submit", handleTaskSubmit);
    els.toggleNewCategory.addEventListener("click", toggleNewCategoryRow);
    els.saveNewCategoryBtn.addEventListener("click", handleQuickCategoryCreate);
    els.newCategoryName.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        handleQuickCategoryCreate();
      }
    });

    els.categoryForm.addEventListener("submit", handleCategoryCreate);
    els.categoryList.addEventListener("click", handleCategoryListClick);

    $$(".js-days").forEach((button) => {
      button.addEventListener("click", () => {
        const days = Number(button.dataset.days);
        if (!days || days === state.dailyDays) return;
        state.dailyDays = days;
        $$(".js-days").forEach((item) => item.classList.toggle("is-active", item === button));
        loadStats();
      });
    });

    [els.taskModal, els.categoriesModal].forEach((overlay) => {
      overlay.addEventListener("click", (event) => {
        if (event.target === overlay || event.target.closest("[data-close-modal]")) {
          closeModal(overlay);
        }
      });
    });

    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      if (!els.taskModal.hidden) closeModal(els.taskModal);
      else if (!els.categoriesModal.hidden) closeModal(els.categoriesModal);
    });
  }

  async function boot() {
    if (!state.token) {
      showAuth("login");
      return;
    }
    try {
      state.user = await api("/api/auth/me/");
      await enterApp();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return;
      setToken("");
      showAuth("login", error.message || "Не удалось открыть приложение. Войдите снова.");
    }
  }

  function init() {
    cacheElements();
    bindEvents();
    boot();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
