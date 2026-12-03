const state = {
  token: sessionStorage.getItem("financia-token"),
  user: null,
  stocks: [],
  favorites: new Set(),
  selectedTicker: "AAPL",
  selectedPeriod: "1M",
  page: "market",
  listMode: "all",
  search: "",
  account: null,
  journal: [],
  chartPoints: [],
  chartFrame: null,
  chartResizeObserver: null,
  analysisRequest: 0,
  marketPollTimer: null,
  marketPollBusy: false,
};

const byId = (id) => document.getElementById(id);
const loginScreen = byId("login-screen");
const appShell = byId("app-shell");
const syncScreen = byId("sync-screen");

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function money(value, currency = "USD") {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  try {
    return new Intl.NumberFormat("ru-RU", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(Number(value));
  } catch {
    return `${Number(value).toFixed(2)} ${currency}`;
  }
}

function compactNumber(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 }).format(Number(value));
}

function percentage(value, includeSign = true) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  const number = Number(value);
  return `${includeSign && number > 0 ? "+" : ""}${number.toFixed(2)}%`;
}

async function api(path, options = {}) {
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && path !== "/api/me") signOut(false);
    throw new Error(payload.error || `Ошибка запроса (${response.status}).`);
  }
  return payload;
}

function showToast(message, isError = false) {
  const toast = document.createElement("div");
  toast.className = `toast${isError ? " is-error" : ""}`;
  toast.textContent = message;
  byId("toast-region").append(toast);
  window.setTimeout(() => toast.remove(), 3600);
}

function showSync() {
  syncScreen.classList.add("is-visible");
  syncScreen.classList.remove("is-dismissed");
  syncScreen.setAttribute("aria-hidden", "false");
}

function hideSync() {
  syncScreen.classList.add("is-dismissed");
  syncScreen.setAttribute("aria-hidden", "true");
  window.setTimeout(() => syncScreen.classList.remove("is-visible"), 420);
}

function showLogin() {
  loginScreen.classList.remove("is-hidden");
  appShell.classList.add("is-hidden");
  hideSync();
}

function applyTheme(theme) {
  const value = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = value;
  localStorage.setItem("financia-theme", value);
  byId("theme-icon").textContent = value === "dark" ? "☀" : "☾";
  window.requestAnimationFrame(drawChart);
}

function setupTheme() {
  const saved = localStorage.getItem("financia-theme");
  const systemPrefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  applyTheme(saved || (systemPrefersDark ? "dark" : "light"));
  byId("theme-toggle").addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  });
}

async function enterApp(user, token) {
  state.user = user;
  state.token = token;
  sessionStorage.setItem("financia-token", token);
  sessionStorage.setItem("financia-user", JSON.stringify(user));
  byId("user-name").textContent = user.username;
  byId("user-avatar").textContent = (user.username.trim()[0] || "A").toLocaleUpperCase("ru-RU");
  loginScreen.classList.add("is-hidden");
  appShell.classList.remove("is-hidden");
  byId("stock-list").innerHTML = `<div class="list-placeholder"><span class="mini-loader"></span>Загружаем котировки</div>`;
  byId("stock-count").textContent = "Подключаем рынок";
  byId("market-updated").textContent = "подключаем источник котировок";

  try {
    const market = await api("/api/stocks");
    state.stocks = market.stocks || [];
    if (!state.stocks.some((stock) => stock.ticker === state.selectedTicker)) {
      state.selectedTicker = state.stocks[0]?.ticker || "";
    }
    renderMarket();
    renderTickerBar();
    byId("cash-balance").textContent = "Загружаем…";
    setPage("market");
    hideSync();
    loadSelectedInstrument();
    loadWorkspaceData();
    if (market.loading) startMarketPolling();
  } catch (error) {
    sessionStorage.removeItem("financia-token");
    sessionStorage.removeItem("financia-user");
    state.token = null;
    state.user = null;
    showLogin();
    byId("login-message").textContent = error.message;
  }
}

async function loadWorkspaceData() {
  const tasks = [
    api("/api/favorites").then((response) => {
      state.favorites = new Set(response.tickers || []);
      renderMarket();
    }),
    api("/api/account").then((account) => {
      state.account = account;
      renderAccount();
    }),
    api("/api/journal").then((journal) => {
      state.journal = journal.trades || [];
      renderJournal();
      renderActivity();
      if (journal.errors?.length) {
        showToast(`Не удалось проверить котировки: ${journal.errors.join(", ")}`, true);
      }
    }),
  ];
  const results = await Promise.allSettled(tasks);
  if (results.some((result) => result.status === "rejected")) {
    const failure = results.find((result) => result.status === "rejected");
    showToast(failure.reason?.message || "Не удалось загрузить часть данных профиля.", true);
  }
}

function startMarketPolling() {
  window.clearInterval(state.marketPollTimer);
  state.marketPollTimer = window.setInterval(async () => {
    if (state.marketPollBusy) return;
    state.marketPollBusy = true;
    try {
      const market = await api("/api/stocks");
      state.stocks = market.stocks || [];
      renderMarket();
      if (!market.loading) {
        window.clearInterval(state.marketPollTimer);
        state.marketPollTimer = null;
        if (!state.stocks.some((stock) => stock.price !== null)) {
          showToast("Поставщик котировок временно не отвечает. Нажми «Обновить», чтобы попробовать снова.", true);
          return;
        }
        await loadSelectedInstrument();
        if (state.account) {
          state.account = await api("/api/account");
          renderAccount();
        }
      }
    } catch (error) {
      byId("market-updated").textContent = "нет соединения с источником котировок";
    } finally {
      state.marketPollBusy = false;
    }
  }, 1800);
}

function signOut(notify = true) {
  if (state.token) {
    api("/api/logout", { method: "POST", body: JSON.stringify({}) }).catch(() => {});
  }
  sessionStorage.removeItem("financia-token");
  sessionStorage.removeItem("financia-user");
  state.token = null;
  state.user = null;
  state.stocks = [];
  state.account = null;
  state.journal = [];
  window.clearInterval(state.marketPollTimer);
  state.marketPollTimer = null;
  showLogin();
  byId("username").focus();
  if (notify) byId("login-message").textContent = "";
}

function visibleStocks() {
  const query = state.search.trim().toLocaleLowerCase("ru-RU");
  return state.stocks.filter((stock) => {
    const matchesQuery = !query
      || stock.ticker.toLocaleLowerCase("ru-RU").includes(query)
      || stock.name.toLocaleLowerCase("ru-RU").includes(query);
    const matchesList = state.listMode !== "favorites" || state.favorites.has(stock.ticker);
    return matchesQuery && matchesList;
  });
}

function renderMarket() {
  const stocks = visibleStocks();
  const list = byId("stock-list");
  if (!stocks.length) {
    list.innerHTML = `<div class="list-placeholder">${state.listMode === "favorites" ? "Добавь акции в избранное" : "Ничего не найдено"}</div>`;
  } else {
    list.innerHTML = stocks.map((stock) => {
      const direction = stock.change_pct === null
        ? ""
        : Number(stock.change_pct) >= 0 ? "is-up" : "is-down";
      return `<button class="stock-row${stock.ticker === state.selectedTicker ? " is-active" : ""}" data-ticker="${escapeHtml(stock.ticker)}">
        <span class="stock-id"><span class="stock-avatar">${escapeHtml(stock.ticker.slice(0, 1))}</span><span class="stock-titles"><strong>${escapeHtml(stock.ticker)}</strong><small>${escapeHtml(stock.name)}</small></span></span>
        <span class="stock-quote"><strong>${money(stock.price, stock.currency)}</strong><small class="${direction}">${percentage(stock.change_pct)}</small></span>
      </button>`;
    }).join("");
  }
  byId("stock-count").textContent = state.search || state.listMode === "favorites"
    ? `${stocks.length} инструментов`
    : `${state.stocks.length} инструментов`;
  byId("market-updated").textContent = `котировки · ${new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" }).format(new Date())}`;
  list.querySelectorAll("[data-ticker]").forEach((button) => {
    button.addEventListener("click", () => selectTicker(button.dataset.ticker));
  });
  renderInstrumentHeader();
  renderTickerBar();
}

function renderTickerBar() {
  const preferred = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "TSLA", "META", "JPM"];
  const ordered = preferred.map((ticker) => state.stocks.find((stock) => stock.ticker === ticker)).filter(Boolean);
  byId("market-ticker").innerHTML = ordered.map((stock) => {
    const direction = stock.change_pct === null
      ? ""
      : Number(stock.change_pct) >= 0 ? "is-up" : "is-down";
    return `<button class="ticker-item" data-ticker="${escapeHtml(stock.ticker)}"><strong>${escapeHtml(stock.ticker)}</strong><span>${money(stock.price, stock.currency)}</span><span class="ticker-change ${direction}">${percentage(stock.change_pct)}</span></button>`;
  }).join("");
  byId("market-ticker").querySelectorAll("[data-ticker]").forEach((button) => {
    button.addEventListener("click", () => {
      selectTicker(button.dataset.ticker);
      setPage("market");
    });
  });
}

function getSelectedStock() {
  return state.stocks.find((stock) => stock.ticker === state.selectedTicker) || null;
}

function renderInstrumentHeader() {
  const stock = getSelectedStock();
  if (!stock) return;
  byId("instrument-logo").textContent = stock.ticker.slice(0, 1);
  byId("selected-name").textContent = stock.name;
  byId("selected-meta").textContent = `${stock.ticker} · ${stock.region} · ${stock.currency}`;
  byId("selected-price").textContent = money(stock.price, stock.currency);
  byId("selected-change").textContent = percentage(stock.change_pct);
  byId("selected-change").className = stock.change_pct === null
    ? ""
    : Number(stock.change_pct) >= 0 ? "is-up" : "is-down";
  byId("selected-sector").textContent = stock.sector || "—";
  byId("selected-volume").textContent = compactNumber(stock.volume);
  byId("selected-cap").textContent = stock.market_cap_bn === null
    ? "—"
    : `${compactNumber(stock.market_cap_bn)} млрд`;
  const favorite = state.favorites.has(stock.ticker);
  byId("favorite-toggle").textContent = favorite ? "★" : "☆";
  byId("favorite-toggle").classList.toggle("is-favorite", favorite);
  updateTradeEstimate();
}

async function selectTicker(ticker) {
  if (state.selectedTicker === ticker && state.chartPoints.length) return;
  state.selectedTicker = ticker;
  state.chartPoints = [];
  renderMarket();
  renderInstrumentHeader();
  loadSelectedInstrument();
}

async function loadSelectedInstrument() {
  const ticker = state.selectedTicker;
  if (!ticker) return;
  byId("chart-empty").classList.add("is-hidden");
  await Promise.all([loadChart(ticker, state.selectedPeriod), loadAnalysis(ticker)]);
}

async function loadChart(ticker, period) {
  byId("chart-empty").classList.add("is-hidden");
  try {
    const response = await api(`/api/history?ticker=${encodeURIComponent(ticker)}&period=${encodeURIComponent(period)}`);
    if (ticker !== state.selectedTicker || period !== state.selectedPeriod) return;
    state.chartPoints = response.points || [];
    byId("chart-range-label").textContent = `${ticker} · ${period}`;
    drawChart();
  } catch (error) {
    if (ticker !== state.selectedTicker || period !== state.selectedPeriod) return;
    state.chartPoints = [];
    drawChart();
    byId("chart-empty").textContent = error.message.includes("нет доступных")
      ? "История котировок временно недоступна"
      : error.message;
    byId("chart-empty").classList.remove("is-hidden");
  }
}

async function loadAnalysis(ticker) {
  const requestId = ++state.analysisRequest;
  byId("selected-signal").textContent = "Анализируем…";
  try {
    const result = await api(`/api/analysis?ticker=${encodeURIComponent(ticker)}`);
    if (requestId !== state.analysisRequest) return;
    byId("selected-signal").textContent = result.technical_signal || "Нет данных";
    if (result.predicted_price !== null) {
      byId("analysis-note").textContent = `Экспериментальная модель: ориентир ${money(result.predicted_price, getSelectedStock()?.currency || "USD")} (${percentage(result.predicted_change_pct)} за сессию). Модель может ошибаться.`;
    } else {
      byId("analysis-note").textContent = "Для экспериментального прогноза пока недостаточно котировок. Сигнал не является финансовой рекомендацией.";
    }
  } catch {
    if (requestId === state.analysisRequest) {
      byId("selected-signal").textContent = "Нет данных";
      byId("analysis-note").textContent = "Не удалось получить аналитический сигнал. Данные могут быть временно недоступны.";
    }
  }
}

function drawChart() {
  const canvas = byId("price-chart");
  if (!canvas || canvas.offsetWidth === 0) return;
  const context = canvas.getContext("2d");
  const bounds = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(bounds.width * ratio));
  canvas.height = Math.max(1, Math.floor(bounds.height * ratio));
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, bounds.width, bounds.height);
  const points = state.chartPoints;
  if (!points.length) return;

  const css = getComputedStyle(document.documentElement);
  const grid = css.getPropertyValue("--line").trim();
  const muted = css.getPropertyValue("--muted").trim();
  const wine = css.getPropertyValue("--wine").trim();
  const left = 51;
  const right = 12;
  const top = 14;
  const bottom = 25;
  const width = Math.max(1, bounds.width - left - right);
  const height = Math.max(1, bounds.height - top - bottom);
  const prices = points.map((point) => Number(point.close)).filter(Number.isFinite);
  if (!prices.length) return;
  let low = Math.min(...prices);
  let high = Math.max(...prices);
  if (low === high) { low *= .995; high *= 1.005; }
  const pad = (high - low) * .12;
  low -= pad;
  high += pad;

  context.font = "9px DM Mono, Consolas, monospace";
  context.textAlign = "right";
  context.textBaseline = "middle";
  for (let line = 0; line < 5; line += 1) {
    const fraction = line / 4;
    const y = top + fraction * height;
    context.beginPath();
    context.strokeStyle = grid;
    context.lineWidth = 1;
    context.moveTo(left, y);
    context.lineTo(left + width, y);
    context.stroke();
    const labelPrice = high - fraction * (high - low);
    context.fillStyle = muted;
    context.fillText(labelPrice.toFixed(labelPrice < 10 ? 4 : 2), left - 8, y);
  }

  const x = (index) => left + (index / Math.max(points.length - 1, 1)) * width;
  const y = (price) => top + ((high - price) / (high - low)) * height;
  context.beginPath();
  points.forEach((point, index) => {
    const px = x(index);
    const py = y(Number(point.close));
    if (index === 0) context.moveTo(px, py);
    else context.lineTo(px, py);
  });
  context.lineTo(left + width, top + height);
  context.lineTo(left, top + height);
  context.closePath();
  const gradient = context.createLinearGradient(0, top, 0, top + height);
  gradient.addColorStop(0, wine);
  gradient.addColorStop(1, wine);
  context.fillStyle = gradient;
  context.globalAlpha = .12;
  context.fill();
  context.globalAlpha = 1;

  context.beginPath();
  points.forEach((point, index) => {
    const px = x(index);
    const py = y(Number(point.close));
    if (index === 0) context.moveTo(px, py);
    else context.lineTo(px, py);
  });
  context.strokeStyle = wine;
  context.lineWidth = 2;
  context.lineJoin = "round";
  context.lineCap = "round";
  context.stroke();

  const latest = points[points.length - 1];
  context.beginPath();
  context.arc(x(points.length - 1), y(Number(latest.close)), 3.2, 0, Math.PI * 2);
  context.fillStyle = wine;
  context.fill();

  context.textAlign = "left";
  context.textBaseline = "alphabetic";
  const firstDate = new Date(points[0].time * 1000);
  const lastDate = new Date(latest.time * 1000);
  const dateOptions = state.selectedPeriod === "1D"
    ? { hour: "2-digit", minute: "2-digit" }
    : { day: "numeric", month: "short" };
  context.fillStyle = muted;
  context.fillText(new Intl.DateTimeFormat("ru-RU", dateOptions).format(firstDate), left, top + height + 18);
  const lastLabel = new Intl.DateTimeFormat("ru-RU", dateOptions).format(lastDate);
  context.textAlign = "right";
  context.fillText(lastLabel, left + width, top + height + 18);
}

function renderAccount() {
  const account = state.account;
  if (!account) return;
  byId("cash-balance").textContent = money(account.cash);
  byId("position-count").textContent = `${account.positions.length} позиций`;
  renderPortfolio();
  updateTradeEstimate();
}

function renderPortfolio() {
  const account = state.account;
  if (!account) return;
  const metrics = [
    ["Свободные средства", money(account.cash)],
    ["Стоимость акций", money(account.positions_value)],
    ["Общая оценка портфеля", money(account.total_value)],
  ];
  byId("portfolio-metrics").innerHTML = metrics.map(([label, value]) => `<article class="metric-card"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></article>`).join("");
  const positions = byId("portfolio-positions");
  if (!account.positions.length) {
    positions.innerHTML = `<div class="empty-state">Портфель пока пуст. Открой рынок и попробуй виртуальную сделку.</div>`;
    return;
  }
  positions.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>ИНСТРУМЕНТ</th><th>КОЛИЧЕСТВО</th><th>ПОСЛЕДНЯЯ ЦЕНА</th><th>РЫНОЧНАЯ СТОИМОСТЬ</th></tr></thead><tbody>${account.positions.map((position) => `<tr><td><strong>${escapeHtml(position.ticker)}</strong> · ${escapeHtml(position.name)}</td><td class="mono-cell">${Number(position.shares).toLocaleString("ru-RU")}</td><td class="mono-cell">${money(position.price)}</td><td class="mono-cell">${money(position.market_value)}</td></tr>`).join("")}</tbody></table></div>`;
}

function renderActivity() {
  const trades = state.journal.slice(0, 5);
  if (!trades.length) {
    byId("activity-strip").innerHTML = `<span class="empty-activity">Здесь появятся твои демо-сделки.</span>`;
    return;
  }
  byId("activity-strip").innerHTML = trades.map((trade) => {
    const isBuy = trade.side === "BUY";
    return `<div class="activity-item"><span class="activity-badge${isBuy ? "" : " is-sell"}">${isBuy ? "↑" : "↓"}</span><span><strong>${escapeHtml(trade.ticker)} · ${isBuy ? "Покупка" : "Продажа"}</strong><small>${Number(trade.shares).toLocaleString("ru-RU")} шт. · ${money(trade.price_usd)}</small></span></div>`;
  }).join("");
}

function renderJournal() {
  const completed = state.journal.filter((trade) => trade.outcome_date);
  const correct = completed.filter((trade) => Number(trade.outcome_correct) === 1).length;
  const pending = state.journal.filter((trade) => trade.expected_direction && !trade.outcome_date).length;
  const summaries = [
    ["Сделок записано", String(state.journal.length)],
    ["Гипотез проверено", String(completed.length)],
    ["Ожидают проверки", String(pending)],
  ];
  byId("journal-summary").innerHTML = summaries.map(([label, value]) => `<article class="metric-card"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></article>`).join("");
  const container = byId("journal-table");
  if (!state.journal.length) {
    container.innerHTML = `<div class="empty-state">Записей пока нет. Перед первой виртуальной покупкой сформулируй свою гипотезу.</div>`;
    return;
  }
  const directions = { UP: "Рост", DOWN: "Снижение", FLAT: "Без изменений" };
  const rows = state.journal.map((trade) => {
    const expectation = directions[trade.expected_direction] || "—";
    const outcome = directions[trade.outcome_direction] || "—";
    let result = "—";
    if (trade.outcome_date) result = Number(trade.outcome_correct) === 1 ? "Совпало" : "Не совпало";
    else if (trade.expected_direction) result = "Ждём 5 сессий";
    const resultClass = result === "Совпало" ? "is-up" : result === "Не совпало" ? "is-down" : "";
    const date = trade.outcome_date || trade.created_at || "";
    return `<tr><td><strong>${escapeHtml(trade.ticker)}</strong></td><td>${trade.side === "BUY" ? "Покупка" : "Продажа"}</td><td class="mono-cell">${Number(trade.shares).toLocaleString("ru-RU")}</td><td>${escapeHtml(expectation)}</td><td>${escapeHtml(outcome)} ${trade.outcome_change_pct !== null && trade.outcome_change_pct !== undefined ? `(${percentage(trade.outcome_change_pct)})` : ""}</td><td class="${resultClass}">${result}</td><td>${escapeHtml(date)}</td></tr>`;
  }).join("");
  container.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>АКЦИЯ</th><th>ОПЕРАЦИЯ</th><th>КОЛИЧЕСТВО</th><th>МОЯ ГИПОТЕЗА</th><th>РЕЗУЛЬТАТ</th><th>РАЗБОР</th><th>ДАТА</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  const accuracy = completed.length
    ? `${correct} из ${completed.length} совпали`
    : "Пока нет проверенных гипотез";
  byId("journal-summary").querySelector(".metric-card:nth-child(2) strong").textContent = `${completed.length} · ${accuracy}`;
}

function setPage(page) {
  if (!["market", "portfolio", "journal"].includes(page)) return;
  state.page = page;
  document.querySelectorAll(".page-view").forEach((view) => {
    view.classList.toggle("is-hidden", view.id !== `${page}-page`);
  });
  document.querySelectorAll("[data-page]").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.page === page && (
      button.classList.contains("top-nav-button") || button.classList.contains("rail-button")
    ));
  });
  if (page === "portfolio") renderPortfolio();
  if (page === "journal") renderJournal();
  if (page === "market") window.requestAnimationFrame(drawChart);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function updateTradeEstimate() {
  const stock = getSelectedStock();
  const shares = Number(byId("trade-shares")?.value);
  if (!stock || stock.price === null || stock.price === undefined) {
    byId("trade-estimate").textContent = stock ? "Загружаем цену…" : "—";
    return;
  }
  if (!Number.isFinite(shares) || shares <= 0) {
    byId("trade-estimate").textContent = "—";
    return;
  }
  byId("trade-estimate").textContent = money(shares * Number(stock.price), stock.currency);
}

async function toggleFavorite() {
  const stock = getSelectedStock();
  if (!stock) return;
  const favorite = !state.favorites.has(stock.ticker);
  try {
    const response = await api("/api/favorites", {
      method: "POST",
      body: JSON.stringify({ ticker: stock.ticker, favorite }),
    });
    state.favorites = new Set(response.tickers);
    renderInstrumentHeader();
    renderMarket();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function refreshMarket() {
  const button = byId("refresh-market");
  button.classList.add("is-spinning");
  try {
    const market = await api("/api/stocks?refresh=1");
    state.stocks = market.stocks || [];
    renderMarket();
    if (market.loading) {
      startMarketPolling();
      showToast("Обновление котировок запущено.");
    } else {
      await loadSelectedInstrument();
      showToast(state.stocks.length ? "Котировки обновлены." : "Источник котировок пока недоступен.", !state.stocks.length);
    }
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.classList.remove("is-spinning");
  }
}

async function submitTrade(event) {
  event.preventDefault();
  const stock = getSelectedStock();
  if (!stock) {
    byId("trade-message").textContent = "Выбери акцию из списка.";
    return;
  }
  const side = byId("trade-side").value;
  const payload = {
    ticker: stock.ticker,
    side,
    shares: Number(byId("trade-shares").value),
  };
  if (side === "BUY") {
    payload.expected_direction = byId("expected-direction").value;
    payload.rationale = byId("trade-rationale").value.trim();
    payload.risk_note = byId("trade-risk").value.trim();
  }
  const button = byId("submit-trade");
  const message = byId("trade-message");
  button.disabled = true;
  message.textContent = "";
  try {
    const result = await api("/api/trades", { method: "POST", body: JSON.stringify(payload) });
    state.account = await api("/api/account");
    const journal = await api("/api/journal");
    state.journal = journal.trades || [];
    renderAccount();
    renderJournal();
    renderActivity();
    byId("trade-rationale").value = "";
    byId("trade-risk").value = "";
    message.textContent = `Готово. Остаток: ${money(result.cash)}.`;
    message.classList.add("is-up");
    window.setTimeout(() => message.classList.remove("is-up"), 2800);
  } catch (error) {
    message.textContent = error.message;
    message.classList.remove("is-up");
  } finally {
    button.disabled = false;
  }
}

function setTradeSide(side) {
  byId("trade-side").value = side;
  document.querySelectorAll(".side-button").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.side === side);
  });
  const isBuy = side === "BUY";
  byId("buy-learning").hidden = !isBuy;
  byId("submit-trade-label").textContent = isBuy ? "Подтвердить покупку" : "Подтвердить продажу";
  byId("submit-trade").style.background = isBuy ? "" : "var(--red)";
  updateTradeEstimate();
}

function wireEvents() {
  byId("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = byId("username");
    byId("login-message").textContent = "";
    const submit = event.currentTarget.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
      const response = await api("/api/login", {
        method: "POST",
        body: JSON.stringify({ username: input.value }),
      });
      await enterApp(response.user, response.token);
    } catch (error) {
      byId("login-message").textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });

  document.addEventListener("click", (event) => {
    const target = event.target.closest("[data-page]");
    if (target) {
      event.preventDefault();
      setPage(target.dataset.page);
    }
  });

  document.querySelectorAll(".watchlist-tab").forEach((button) => {
    button.addEventListener("click", () => {
      state.listMode = button.dataset.list;
      document.querySelectorAll(".watchlist-tab").forEach((tab) => tab.classList.toggle("is-active", tab === button));
      renderMarket();
    });
  });
  byId("favorites-filter").addEventListener("click", () => {
    state.listMode = state.listMode === "favorites" ? "all" : "favorites";
    document.querySelectorAll(".watchlist-tab").forEach((button) => button.classList.toggle("is-active", button.dataset.list === state.listMode));
    renderMarket();
  });
  byId("favorite-toggle").addEventListener("click", toggleFavorite);
  byId("stock-search").addEventListener("input", (event) => {
    state.search = event.target.value;
    renderMarket();
  });
  byId("refresh-market").addEventListener("click", refreshMarket);
  byId("logout-button").addEventListener("click", () => signOut());
  byId("trade-form").addEventListener("submit", submitTrade);
  byId("trade-shares").addEventListener("input", updateTradeEstimate);
  document.querySelectorAll(".side-button").forEach((button) => {
    button.addEventListener("click", () => setTradeSide(button.dataset.side));
  });
  document.querySelectorAll(".timeframe-button").forEach((button) => {
    button.addEventListener("click", () => {
      state.selectedPeriod = button.dataset.period;
      document.querySelectorAll(".timeframe-button").forEach((item) => item.classList.toggle("is-active", item === button));
      loadChart(state.selectedTicker, state.selectedPeriod);
    });
  });
  byId("help-button").addEventListener("click", () => showToast("Это учебный терминал: цены приходят из Yahoo Finance, а сделки записываются только в виртуальный счёт."));
}

async function restoreSession() {
  if (!state.token) return;
  try {
    await api("/api/me");
    const user = JSON.parse(sessionStorage.getItem("financia-user") || "null");
    if (user?.username) {
      await enterApp(user, state.token);
      return;
    }
  } catch {
    // An in-memory server session may expire when the local app restarts.
  }
  sessionStorage.removeItem("financia-token");
  sessionStorage.removeItem("financia-user");
  state.token = null;
}

function init() {
  setupTheme();
  wireEvents();
  const splash = byId("money-loader");
  window.setTimeout(() => splash.classList.add("is-dismissed"), 1700);
  state.chartResizeObserver = new ResizeObserver(drawChart);
  state.chartResizeObserver.observe(byId("chart-wrap"));
  window.addEventListener("resize", drawChart);

  restoreSession();
}

document.addEventListener("DOMContentLoaded", init);
