/* Uruguay Claro v4.0 — Ultra-Minimalist Civic Answer Engine */
(() => {
  "use strict";

  const STORAGE_THREADS = "uc_threads_v2";
  const STORAGE_THEME = "uc_theme";
  const STORAGE_WATCHED = "uc_watched_topics_v1";

  const SCOPE_LABELS = {
    all: "Todas las fuentes",
    leyes: "Leyes",
    tramites: "Trámites",
    presupuesto: "Presupuesto",
    economia: "Economía",
    salud: "Salud",
    compras: "Compras del Estado",
    empleo: "Empleo público",
    jurisprudencia: "Jurisprudencia",
    jutep: "JUTEP",
    parlamento: "Parlamento",
    catalogo: "Datos abiertos",
    web: "Búsqueda web",
  };

  const SOURCE_LABELS = {
    ley: "IMPO",
    tramite: "Trámites (gub.uy)",
    presupuesto: "Presupuesto",
    bcu: "BCU",
    economia: "INE / MEF",
    salud: "MSP (A tu Servicio)",
    arce: "Compras Estatales",
    concursa: "Uruguay Concursa",
    bjn: "Poder Judicial",
    diario_oficial: "Diario Oficial",
    departamental: "Normativa departamental",
    jutep: "JUTEP",
    parlamento: "Parlamento",
    dataset: "Datos abiertos",
    web_oficial: "Sitio oficial",
    prensa: "Prensa local",
    web: "Web",
  };

  const state = {
    view: "asistente",
    scope: "all",
    depth: "auto",
    threads: [],
    activeThreadId: null,
    watchedTopics: [],
    watchedData: null,
    activeWatchedTopic: null,
    activeAudio: null,
    activeAudioTurnId: null,
    selectedTextContext: "",
    slashOpen: false,
    slashStart: -1,
    slashQuery: "",
    slashSelected: 0,
    slashItems: [],
    slashDismissedVal: null,
    isStreaming: false,
    abortController: null,
    activeJobId: null,
    normas: [],
    activeNormaId: null,
    budgetYear: 2026,
    budgetLoaded: false,
    budgetData2026: null,
    economiaData: null,
    parametrosData: null,
    saludData: null,
    semanaLoaded: false,
    semanaData: null,
    semanaTab: "leyes",
    calcTab: "impuestos",
    sueldoMode: "sueldo_liquido",
    bizType: "administrativo",
    taxPeriod: "mensual",
    parlamentoLoaded: false,
    parlPartido: "",
    catalogLoaded: false,
    digestoLoaded: false,
    salariosLoaded: false,
    salariosCatalog: [],
    salariosActiveGrupo: null,
    consumidorLoaded: false,
    controlTab: "tcr",
    controlLoaded: { tcr: false, uaip: false, reservada: false },
    jutepTab: "declaraciones",
    jutepLoaded: false,
    bjnLoaded: false,
    fuentesLoaded: false,
    hogarMode: "tarifa_ute",
    futuroMode: "edad_jubilatoria",
    escritoTipo: "acceso_informacion",
    lastEscritoText: "",
    lastEscritoTitle: "escrito_uruguay_claro",
    servicioTab: "clima",
    servicioLoaded: { clima: false, tarifas: false, cobertura_salud: false, educacion: false, seguridad: false, rupe: false },
    topbarMoreOpen: false,
    inspectorOpen: false,
    inspectorTurnId: null,
    scopeMenuOpen: false,
    cmdItems: [],
    cmdSelected: 0,
    recognition: null,
    isRecording: false,
  };

  const MORE_VIEWS = new Set([
    "semana",
    "calculadoras",
    "leyes",
    "presupuesto",
    "parlamento",
    "digesto",
    "salarios",
    "consumidor",
    "control",
    "jutep",
    "jurisprudencia",
    "escritos",
    "servicios",
    "catalogo",
    "fuentes",
  ]);

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    const s = String(url || "").trim();
    return s.startsWith("https://") || s.startsWith("http://") ? s : "#";
  }

  function fmtInt(n) {
    return Math.round(Number(n || 0)).toLocaleString("es-UY");
  }

  function fmtUyuShort(val) {
    const n = Number(val || 0);
    const abs = Math.abs(n);
    if (abs >= 1e9) {
      return `$U ${(n / 1e9).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mil M`;
    }
    if (abs >= 1e6) {
      return `$U ${(n / 1e6).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} M`;
    }
    return `$U ${Math.round(n).toLocaleString("es-UY")}`;
  }

  function fmtUyuExact(val) {
    return `$U ${Math.round(Number(val || 0)).toLocaleString("es-UY")}`;
  }

  function sourceLabel(tipo) {
    return SOURCE_LABELS[tipo] || "Fuente oficial";
  }

  function toast(msg) {
    const el = $("#toast");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 2200);
  }

  function isDesktop() {
    return window.matchMedia("(min-width: 1024px)").matches;
  }

  /* ==================== THEME ==================== */
  function applyTheme(theme) {
    const isDark = theme === "dark";
    if (isDark) document.documentElement.setAttribute("data-theme", "dark");
    else document.documentElement.removeAttribute("data-theme");
    const meta = $("#meta-theme-color");
    if (meta) meta.setAttribute("content", isDark ? "#0e1013" : "#faf9f6");
    try { localStorage.setItem(STORAGE_THEME, isDark ? "dark" : "light"); } catch {}
  }

  function toggleTheme() {
    const root = document.documentElement;
    root.classList.add("theme-transitioning");
    const isDark = root.getAttribute("data-theme") === "dark";
    applyTheme(isDark ? "light" : "dark");
    clearTimeout(toggleTheme._t);
    toggleTheme._t = setTimeout(() => root.classList.remove("theme-transitioning"), 280);
  }

  /* ==================== PERSISTENCE ==================== */
  function loadThreads() {
    try {
      const raw = localStorage.getItem(STORAGE_THREADS);
      state.threads = raw ? JSON.parse(raw) : [];
    } catch {
      state.threads = [];
    }
  }

  function saveThreads() {
    try {
      const cleaned = state.threads.slice(0, 30).map((th) => ({
        ...th,
        turns: (th.turns || []).map((tu) => {
          const copy = {};
          for (const [k, v] of Object.entries(tu)) {
            if (!k.startsWith("_")) copy[k] = v;
          }
          copy.stepsExpanded = false;
          copy.streaming = false;
          return copy;
        }),
      }));
      localStorage.setItem(STORAGE_THREADS, JSON.stringify(cleaned));
    } catch {}
  }

  function getActiveThread() {
    return state.threads.find((t) => t.id === state.activeThreadId) || null;
  }

  function updateContinuePill() {
    const pill = $("#continue-last-pill");
    if (!pill) return;
    if (state.threads.length > 0) {
      const last = state.threads[0];
      $("#continue-last-text").textContent = `Retomar: ${last.title}`;
      pill.hidden = false;
    } else {
      pill.hidden = true;
    }
  }

  /* ==================== SAFE MARKDOWN + INLINE CITATIONS [1] ==================== */
  function fmtInline(text, turnId, citations) {
    let s = esc(text);
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    s = s.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (_m, numsStr) => {
      const nums = numsStr.split(",").map((x) => Number(x.trim())).filter(Boolean);
      return nums
        .map((num) => {
          const cit = (citations || []).find((c) => Number(c.idx) === num);
          const tip = cit ? esc(cit.titulo) : `Fuente ${num}`;
          return `<button type="button" class="inline-cite" data-turn-id="${esc(turnId)}" data-cite-idx="${num}" aria-label="${tip}">${num}</button>`;
        })
        .join("");
    });
    return s;
  }

  function stripChartFences(text) {
    return String(text || "").replace(/```grafico\s*\n([\s\S]*?)```/gi, (_, body) => {
      const lines = body.split("\n").map((l) => l.trim()).filter(Boolean);
      const out = [];
      lines.forEach((ln) => {
        if (/^titulo\s*:/i.test(ln)) {
          out.push(ln.replace(/^titulo\s*:\s*/i, "").trim());
        } else if (/^subtitulo\s*:/i.test(ln)) {
          return;
        } else if (ln.includes("|")) {
          const parts = ln.split("|").map((p) => p.trim());
          if (parts.length >= 2) {
            out.push(`• ${parts[0]}: ${parts[2] || parts[1]}`);
          }
        }
      });
      return out.join("\n");
    });
  }

  function renderInlineChart(rawLines) {
    let title = "";
    let sub = "";
    const rows = [];
    for (const raw of rawLines) {
      const ln = raw.trim();
      if (!ln) continue;
      if (/^t[ií]tulo\s*:/i.test(ln)) {
        title = ln.replace(/^t[ií]tulo\s*:\s*/i, "").trim();
        continue;
      }
      if (/^subt[ií]tulo\s*:/i.test(ln)) {
        sub = ln.replace(/^subt[ií]tulo\s*:\s*/i, "").trim();
        continue;
      }
      if (ln.includes("|")) {
        const parts = ln.split("|").map((p) => p.trim());
        if (parts.length >= 2) {
          const label = parts[0];
          const numStr = (parts[1] || "").replace(/\s+/g, "").replace(",", ".");
          const val = Number(numStr);
          const display = parts[2] || parts[1];
          if (label && Number.isFinite(val) && val >= 0) {
            rows.push({ label, val, display });
          }
        }
      }
    }
    if (rows.length < 2) {
      const fallback = rows.map((r) => `<li><strong>${esc(r.label)}:</strong> ${esc(r.display)}</li>`).join("");
      return fallback ? `<ul>${fallback}</ul>` : "";
    }
    const maxVal = Math.max(...rows.map((r) => r.val), 0.0001);
    const itemsHTML = rows.slice(0, 8).map((r) => {
      const pct = Math.max(2, Math.min(100, (r.val / maxVal) * 100));
      return `
        <div class="inline-chart-row">
          <div class="inline-chart-meta">
            <span class="inline-chart-label">${esc(r.label)}</span>
            <span class="inline-chart-value">${esc(r.display)}</span>
          </div>
          <div class="inline-chart-track" aria-hidden="true">
            <div class="inline-chart-fill" style="width:${pct.toFixed(1)}%"></div>
          </div>
        </div>`;
    }).join("");
    return `
      <figure class="inline-chart-card" role="group" aria-label="${esc(title || "Comparación visual")}">
        ${title || sub ? `<figcaption class="inline-chart-head">${title ? `<p class="inline-chart-title">${esc(title)}</p>` : ""}${sub ? `<p class="inline-chart-sub">${esc(sub)}</p>` : ""}</figcaption>` : ""}
        <div class="inline-chart-rows">${itemsHTML}</div>
      </figure>
    `;
  }

  function renderMarkdown(md, turnId, citations) {
    const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }

      const fenceMatch = line.trim().match(/^```([a-zA-Z0-9_-]*)$/);
      if (fenceMatch) {
        const lang = (fenceMatch[1] || "").toLowerCase();
        i++;
        const block = [];
        let closed = false;
        while (i < lines.length) {
          if (lines[i].trim() === "```") { closed = true; i++; break; }
          block.push(lines[i]);
          i++;
        }
        if (lang === "grafico") {
          if (!closed) {
            out.push(`<div class="inline-chart-loading">Preparando gráfico…</div>`);
            break;
          }
          out.push(renderInlineChart(block));
        } else {
          out.push(`<pre class="code-block"><code>${esc(block.join("\n"))}</code></pre>`);
        }
        continue;
      }

      const hMatch = line.match(/^(#{1,4})\s+(.*)$/);
      if (hMatch) {
        const lvl = Math.min(4, Math.max(2, hMatch[1].length + 1));
        out.push(`<h${lvl}>${fmtInline(hMatch[2], turnId, citations)}</h${lvl}>`);
        i++;
        continue;
      }

      if (line.includes("|") && i + 1 < lines.length && /^\|?[\s:-]+\|[\s|:-]+$/.test(lines[i + 1].trim())) {
        const splitRow = (r) => r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
        const headers = splitRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          rows.push(splitRow(lines[i]));
          i++;
        }
        out.push(
          '<div class="table-block">' +
            '<div class="table-toolbar">' +
              '<button type="button" class="table-tool-btn" data-copy-table title="Copiar tabla para pegar en planilla">Copiar tabla</button>' +
              '<button type="button" class="table-tool-btn" data-csv-table title="Descargar como planilla">Planilla</button>' +
            '</div>' +
            '<div class="table-scroll"><table><thead><tr>' +
            headers.map((h) => `<th>${fmtInline(h, turnId, citations)}</th>`).join("") +
            "</tr></thead><tbody>" +
            rows.map((r) => "<tr>" + r.map((c) => `<td>${fmtInline(c, turnId, citations)}</td>`).join("") + "</tr>").join("") +
            "</tbody></table></div>" +
          "</div>"
        );
        continue;
      }

      if (/^\s*[-*•]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*•]\s+/, ""));
          i++;
        }
        out.push("<ul>" + items.map((it) => `<li>${fmtInline(it, turnId, citations)}</li>`).join("") + "</ul>");
        continue;
      }

      if (/^\s*\d+[.)]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ""));
          i++;
        }
        out.push("<ol>" + items.map((it) => `<li>${fmtInline(it, turnId, citations)}</li>`).join("") + "</ol>");
        continue;
      }

      const para = [];
      while (
        i < lines.length && lines[i].trim() &&
        !/^```/.test(lines[i].trim()) &&
        !/^(#{1,4})\s+/.test(lines[i]) &&
        !/^\s*[-*•]\s+/.test(lines[i]) &&
        !/^\s*\d+[.)]\s+/.test(lines[i])
      ) {
        para.push(lines[i]);
        i++;
      }
      out.push(`<p>${para.map((p) => fmtInline(p, turnId, citations)).join("<br>")}</p>`);
    }
    return out.join("");
  }

  /* ==================== DRAWER & NAVIGATION ==================== */
  function openDrawer() {
    $("#app-shell").classList.add("drawer-open");
    $("#drawer-backdrop").hidden = false;
  }

  function closeDrawer() {
    $("#app-shell").classList.remove("drawer-open");
    $("#drawer-backdrop").hidden = true;
  }

  function toggleDrawer() {
    if ($("#app-shell").classList.contains("drawer-open")) closeDrawer();
    else openDrawer();
  }

  function updateTopbarNewVisibility() {
    const btn = $("#btn-topbar-new");
    if (!btn) return;
    btn.hidden = state.view === "hub" || (state.view === "asistente" && !getActiveThread());
  }

  function placeComposer(inThread) {
    const card = $("#composer-card");
    const dock = $("#composer-dock");
    const dockSlot = $("#composer-dock-slot");
    const landingSlot = $("#composer-landing-slot");
    const useDock = inThread || !isDesktop();
    const target = useDock ? dockSlot : landingSlot;
    if (card && target && card.parentElement !== target) {
      target.appendChild(card);
    }
    $("#landing-stage").hidden = inThread;
    $("#thread-stream").hidden = !inThread;
    if (dock) dock.hidden = !useDock;
    if (!inThread) {
      $("#btn-scroll-bottom").hidden = true;
      updateContinuePill();
    }
    updateTopbarNewVisibility();
  }

  function updateSubmitState() {
    const btn = $("#btn-submit");
    const ta = $("#prompt-input");
    if (!btn || !ta) return;
    const isEmpty = !state.isStreaming && !ta.value.trim();
    btn.classList.toggle("is-empty", isEmpty);
  }

  function autoResizeTextarea() {
    const ta = $("#prompt-input");
    if (!ta) return;
    ta.style.height = "auto";
    const h = Math.min(156, Math.max(28, ta.scrollHeight));
    ta.style.height = `${h}px`;
    ta.style.overflowY = ta.scrollHeight > 156 ? "auto" : "hidden";
    updateSubmitState();
  }

  function updateComposerBadge() {
    const chip = $("#active-scope-chip");
    const lbl = $("#active-scope-label");
    if (!chip || !lbl) return;
    const parts = [];
    if (state.scope && state.scope !== "all") parts.push(SCOPE_LABELS[state.scope]);
    if (state.depth === "rapido") parts.push("Rápido");
    else if (state.depth === "fondo") parts.push("A fondo");
    if (!parts.length) {
      chip.hidden = true;
    } else {
      lbl.textContent = parts.join(" · ");
      chip.hidden = false;
    }
  }

  function setDepth(depth) {
    const next = depth === "rapido" || depth === "fondo" ? depth : "auto";
    state.depth = next;
    $$(".depth-pill").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.depth === next);
    });
    updateComposerBadge();
  }

  function setScope(scope) {
    const next = SCOPE_LABELS[scope] ? scope : "all";
    state.scope = next;
    $$(".scope-option").forEach((b) => {
      const active = b.dataset.scope === next;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-checked", active ? "true" : "false");
    });
    updateComposerBadge();
    closeScopeMenu();
  }

  function toggleScopeMenu() {
    const pop = $("#scope-popover");
    const btn = $("#btn-scope-trigger");
    if (!pop || !btn) return;
    const willOpen = pop.hidden;
    if (willOpen) {
      closeSlashMenu();
      const openDown = isDesktop() && !getActiveThread();
      pop.classList.toggle("open-down", openDown);
      pop.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      state.scopeMenuOpen = true;
    } else {
      closeScopeMenu();
    }
  }

  function closeScopeMenu() {
    const pop = $("#scope-popover");
    const btn = $("#btn-scope-trigger");
    if (pop) pop.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
    state.scopeMenuOpen = false;
  }

  function toggleTopbarMore() {
    const menu = $("#topbar-more-menu");
    const btn = $("#btn-topbar-more");
    if (!menu || !btn) return;
    if (menu.hidden) {
      menu.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      state.topbarMoreOpen = true;
    } else {
      closeTopbarMore();
    }
  }

  function closeTopbarMore() {
    const menu = $("#topbar-more-menu");
    const btn = $("#btn-topbar-more");
    if (menu) menu.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
    state.topbarMoreOpen = false;
  }

  function switchView(viewName) {
    state.view = viewName;
    $$("[data-view]").forEach((b) => b.classList.toggle("is-active", b.dataset.view === viewName));
    $$(".view-pane").forEach((p) => p.classList.toggle("is-active", p.id === `view-${viewName}`));
    const moreBtn = $("#btn-topbar-more");
    if (moreBtn) moreBtn.classList.toggle("is-active", MORE_VIEWS.has(viewName));
    window.dispatchEvent(new CustomEvent("uc:view-change", { detail: { view: viewName } }));
    closeDrawer();
    closeScopeMenu();
    closeTopbarMore();
    if (viewName !== "asistente") closeInspector();
    updateTopbarNewVisibility();
    if (viewName === "semana" && !state.semanaLoaded) loadSemana(false);
    if (viewName === "calculadoras") initCalculatorsView();
    if (viewName === "leyes" && !state.normas.length) loadNormas();
    if (viewName === "digesto" && !state.digestoLoaded) runDigestoLookup({ tipo: "leyes", nro: "17250", anio: "2000" });
    if (viewName === "presupuesto" && !state.budgetLoaded) loadBudgetSummary(state.budgetYear);
    if (viewName === "parlamento" && !state.parlamentoLoaded) loadParlamentoSummary();
    if (viewName === "salarios" && !state.salariosLoaded) loadSalariosCatalog("");
    if (viewName === "consumidor" && !state.consumidorLoaded) {
      runConsumidorSearch("");
      runConsumidorEstablecimientos("");
    }
    if (viewName === "control") setControlTab(state.controlTab || "tcr");
    if (viewName === "jutep" && !state.jutepLoaded) runJutepSearch();
    if (viewName === "jurisprudencia" && !state.bjnLoaded) runBjnSearch("despido abusivo", "");
    if (viewName === "escritos") setEscritoTipo(state.escritoTipo || "acceso_informacion");
    if (viewName === "servicios") setServicioTab(state.servicioTab || "clima");
    if (viewName === "catalogo" && !state.catalogLoaded) runCatalogSearch("", true);
    if (viewName === "fuentes") loadFuentes(false);
  }

  function startNewThread() {
    if (state.isStreaming) stopStreaming();
    state.activeThreadId = null;
    closeInspector();
    closeDrawer();
    closeScopeMenu();
    renderHistory();
    switchView("asistente");
    placeComposer(false);
    $("#thread-stream").innerHTML = "";
    $("#prompt-input").value = "";
    autoResizeTextarea();
    updateSubmitState();
    if (isDesktop()) $("#prompt-input").focus();
  }

  function askInNewThread(question, scope = "all") {
    switchView("asistente");
    setScope(scope);
    state.activeThreadId = null;
    submitQuery(question, "simple");
  }

  /* ==================== HISTORY ==================== */
  function renderHistory() {
    updateContinuePill();
    const list = $("#history-list");
    if (!list) return;
    if (!state.threads.length) {
      list.innerHTML = `<p class="history-empty">Tus consultas recientes aparecen acá.</p>`;
      return;
    }
    list.innerHTML = "";
    state.threads.forEach((t) => {
      const row = document.createElement("div");
      row.className = "history-item" + (t.id === state.activeThreadId ? " is-active" : "");
      row.innerHTML = `
        <button type="button" class="history-item-btn" title="${esc(t.title)}">${esc(t.title)}</button>
        <button type="button" class="history-del" title="Eliminar" aria-label="Eliminar consulta">×</button>
      `;
      row.querySelector(".history-item-btn").addEventListener("click", () => openThread(t.id));
      row.querySelector(".history-del").addEventListener("click", (e) => {
        e.stopPropagation();
        state.threads = state.threads.filter((x) => x.id !== t.id);
        saveThreads();
        if (state.activeThreadId === t.id) startNewThread();
        else renderHistory();
      });
      list.appendChild(row);
    });
  }

  function openThread(id) {
    if (state.isStreaming) stopStreaming();
    state.activeThreadId = id;
    closeInspector();
    switchView("asistente");
    renderHistory();
    renderActiveThread();
  }

  /* ==================== SOURCES INSPECTOR ==================== */
  function findTurnById(turnId) {
    const thread = getActiveThread();
    return thread ? thread.turns.find((t) => t.id === turnId) || null : null;
  }

  function closeInspector() {
    state.inspectorOpen = false;
    $("#inspector-drawer").hidden = true;
    $("#inspector-backdrop").hidden = true;
  }

  const _ES_STOPWORDS = new Set([
    "para", "como", "esta", "este", "estos", "estas", "sobre", "entre", "desde", "hasta",
    "pero", "porque", "cuando", "donde", "quien", "cual", "tiene", "tienen", "puede",
    "pueden", "hacer", "hace", "todo", "toda", "todos", "todas", "solo", "también",
    "tambien", "según", "segun", "ante", "bajo", "contra", "hacia", "mediante",
    "durante", "sin", "con", "los", "las", "una", "uno", "unos", "unas", "del", "por",
    "que", "sus", "más", "mas", "muy", "cada", "otro", "otra", "otros", "otras",
    "son", "fue", "fueron", "era", "sean", "está", "están", "hay", "eso", "esa",
  ]);

  function _stripAccents(s) {
    return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function highlightEvidenceHTML(text, contextSentence) {
    const raw = String(text || "");
    const safeFull = esc(raw);
    if (!contextSentence || !raw) return safeFull;
    const rawTokens = String(contextSentence).match(/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]{4,}/g) || [];
    const terms = [];
    const seenNorm = new Set();
    for (const tk of rawTokens) {
      const n = _stripAccents(tk);
      if (n.length < 4 || _ES_STOPWORDS.has(n) || seenNorm.has(n)) continue;
      seenNorm.add(n);
      terms.push(n);
      if (terms.length >= 10) break;
    }
    if (!terms.length) return safeFull;
    return safeFull.replace(/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]{4,}/g, (word) => {
      const wn = _stripAccents(word);
      if (seenNorm.has(wn)) return `<mark class="evidence-hl">${word}</mark>`;
      return word;
    });
  }

  async function openInspector(turnId, focusIdx = null, contextSentence = "") {
    hideCitePopover();
    const turn = findTurnById(turnId) || getActiveThread()?.turns.slice(-1)[0] || null;
    if (!turn) return;
    state.inspectorOpen = true;
    state.inspectorTurnId = turn.id;
    $("#inspector-drawer").hidden = false;
    $("#inspector-backdrop").hidden = false;

    const citations = turn.citations || [];
    const body = $("#inspector-body");

    if (focusIdx != null) {
      const cit = citations.find((c) => Number(c.idx) === Number(focusIdx));
      if (cit) {
        $("#inspector-title").textContent = `Fuente [${cit.idx}]`;
        $("#inspector-sub").textContent = cit.subtitulo || "Fuente oficial verificada";
        const initialExtract = highlightEvidenceHTML(cit.extracto || "", contextSentence);
        body.innerHTML = `
          <button type="button" class="btn-text-accent" id="btn-inspector-all" style="align-self:flex-start;">← Todas las fuentes (${citations.length})</button>
          <div class="inspector-source-card">
            <div class="inspector-source-top">
              <span class="cite-num-badge">${cit.idx}</span>
              <span>${esc(sourceLabel(cit.tipo))}</span>
            </div>
            <h3 class="inspector-source-title">${esc(cit.titulo)}</h3>
            <p class="inspector-excerpt" id="inspector-verbatim">${initialExtract}</p>
            <div class="inspector-actions">
              <a href="${esc(safeUrl(cit.url))}" target="_blank" rel="noopener noreferrer" class="btn-outline-modern">Abrir fuente oficial ↗</a>
              <button type="button" class="btn-outline-modern" id="btn-inspector-copy-cite">Copiar cita</button>
              <button type="button" class="btn-primary-modern" id="btn-inspector-ask">Preguntar sobre esto</button>
            </div>
          </div>
        `;
        $("#btn-inspector-all").addEventListener("click", () => openInspector(turn.id, null));
        $("#btn-inspector-copy-cite").addEventListener("click", async () => {
          const refText = `${cit.titulo} (${sourceLabel(cit.tipo)}) — ${cit.url || ""}`.trim();
          try { await navigator.clipboard.writeText(refText); toast("Cita copiada"); }
          catch { toast("No se pudo copiar"); }
        });
        $("#btn-inspector-ask").addEventListener("click", () => {
          closeInspector();
          submitQuery(`Explicame en lenguaje claro qué establece: ${cit.titulo}`, "simple");
        });

        if (cit.tipo === "ley" && cit.meta?.norma_id && cit.meta?.nro_articulo) {
          try {
            const res = await fetch(`/api/normas/detalle?id=${encodeURIComponent(cit.meta.norma_id)}&q=${encodeURIComponent(cit.meta.nro_articulo)}&limit=10`);
            if (res.ok) {
              const d = await res.json();
              const exact = (d.articulos || []).find((a) => String(a.nro_articulo) === String(cit.meta.nro_articulo));
              const vEl = $("#inspector-verbatim");
              if (exact?.texto_articulo && vEl) {
                const fullTxt = (exact.titulos_articulo ? `${exact.titulos_articulo}\n\n` : "") + exact.texto_articulo;
                vEl.innerHTML = highlightEvidenceHTML(fullTxt, contextSentence);
              }
            }
          } catch {}
        }
        return;
      }
    }

    $("#inspector-title").textContent = "Fuentes oficiales";
    $("#inspector-sub").textContent = `${citations.length} documento${citations.length === 1 ? "" : "s"}`;
    if (!citations.length) {
      body.innerHTML = `<p class="surface-muted">Todavía no hay fuentes para esta respuesta.</p>`;
      return;
    }
    body.innerHTML = "";
    citations.forEach((cit) => {
      const card = document.createElement("article");
      card.className = "inspector-source-card";
      card.innerHTML = `
        <div class="inspector-source-top">
          <span class="cite-num-badge">${cit.idx}</span>
          <span>${esc(sourceLabel(cit.tipo))}</span>
        </div>
        <h3 class="inspector-source-title">${esc(cit.titulo)}</h3>
        <p class="inspector-source-sub">${esc(cit.subtitulo || "")}</p>
        <p class="inspector-excerpt">${esc((cit.extracto || "").slice(0, 260))}</p>
        <div class="inspector-actions">
          <button type="button" class="btn-text-accent btn-focus-cit">Leer completo</button>
          <a href="${esc(safeUrl(cit.url))}" target="_blank" rel="noopener noreferrer" style="font-size:13px;font-weight:500;">Oficial ↗</a>
        </div>
      `;
      card.querySelector(".btn-focus-cit").addEventListener("click", () => openInspector(turn.id, cit.idx));
      body.appendChild(card);
    });
  }

  /* ==================== DESKTOP HOVER CITATION POPOVER ==================== */
  function hideCitePopover() {
    $("#cite-popover").hidden = true;
  }

  function showCitePopover(btn) {
    if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    const turn = findTurnById(btn.dataset.turnId);
    const cit = (turn?.citations || []).find((c) => Number(c.idx) === Number(btn.dataset.citeIdx));
    if (!cit) return;
    const pop = $("#cite-popover");
    $("#cite-pop-meta").textContent = `[${cit.idx}] ${sourceLabel(cit.tipo)}`;
    $("#cite-pop-title").textContent = cit.titulo;
    $("#cite-pop-excerpt").textContent = cit.extracto || cit.subtitulo || "";
    pop.hidden = false;
    const rect = btn.getBoundingClientRect();
    const popW = Math.min(320, window.innerWidth - 20);
    let left = rect.left + rect.width / 2 - popW / 2;
    left = Math.max(10, Math.min(left, window.innerWidth - popW - 10));
    let top = rect.top - pop.offsetHeight - 8;
    if (top < 10) top = rect.bottom + 8;
    pop.style.left = `${left}px`;
    pop.style.top = `${top}px`;
  }

  /* ==================== QUICK SEARCH PALETTE (⌘K) ==================== */
  function buildCmdEntries(rawQuery) {
    const q = (rawQuery || "").trim().toLowerCase();
    const actions = [
      { group: "Acciones", label: "Nueva consulta", sub: "Asistente", run: startNewThread },
      { group: "Acciones", label: "Esta semana en Uruguay", sub: "Parlamento", run: () => switchView("semana") },
      { group: "Acciones", label: "Calculadoras ciudadanas", sub: "Impuestos · Días hábiles · Laboral", run: () => switchView("calculadoras") },
      { group: "Acciones", label: "Cambiar tema claro / oscuro", sub: "Apariencia", run: toggleTheme },
      { group: "Acciones", label: "Ir a Leyes", sub: "IMPO", run: () => switchView("leyes") },
      { group: "Acciones", label: "Ir a Digesto IMPO en vivo", sub: "Vigencia y decretos", run: () => switchView("digesto") },
      { group: "Acciones", label: "Ir a Presupuesto 2025–2029", sub: "Presupuesto", run: () => switchView("presupuesto") },
      { group: "Acciones", label: "Ir a Parlamento", sub: "Legislativo", run: () => switchView("parlamento") },
      { group: "Acciones", label: "Ir a Consejos de Salarios", sub: "MTSS · 24 grupos", run: () => switchView("salarios") },
      { group: "Acciones", label: "Ir a Precios y Consumidor", sub: "SIPC 2026 y MEF", run: () => switchView("consumidor") },
      { group: "Acciones", label: "Ir a TCR y UAIP", sub: "Control y reservas", run: () => switchView("control") },
      { group: "Acciones", label: "Ir a Declaraciones JUTEP", sub: "Bienes y omisos", run: () => switchView("jutep") },
      { group: "Acciones", label: "Ir a Jurisprudencia", sub: "Poder Judicial", run: () => switchView("jurisprudencia") },
      { group: "Acciones", label: "Ir a Escritos y reclamos", sub: "Borradores oficiales", run: () => switchView("escritos") },
      { group: "Acciones", label: "Ir a Servicios y País", sub: "Clima, UTE, salud, ANEP, RUPE", run: () => switchView("servicios") },
      { group: "Acciones", label: "Ir a Datos abiertos", sub: "Oficial", run: () => switchView("catalogo") },
      { group: "Acciones", label: "Ir a Fuentes al día", sub: "Actualización", run: () => switchView("fuentes") },
    ];
    const laws = state.normas.map((n) => ({
      group: "Normas",
      label: n.tipo === "constitucion" ? "Constitución de la República" : `${n.tipo_norma} ${n.nro_norma}/${n.anio_norma} — ${n.nombre_norma}`,
      sub: `${n.articulos_count} arts.`,
      run: () => {
        switchView("leyes");
        selectNorma(n.id);
      },
    }));
    const threads = state.threads.slice(0, 10).map((t) => ({
      group: "Consultas recientes",
      label: t.title,
      sub: `${t.turns.length} preg.`,
      run: () => openThread(t.id),
    }));

    return [...actions, ...laws, ...threads].filter(
      (it) => !q || it.label.toLowerCase().includes(q) || it.sub.toLowerCase().includes(q) || it.group.toLowerCase().includes(q)
    );
  }

  function renderCmdResults() {
    const box = $("#cmd-results");
    const items = buildCmdEntries($("#cmd-input").value);
    state.cmdItems = items;
    if (state.cmdSelected >= items.length) state.cmdSelected = 0;

    if (!items.length) {
      box.innerHTML = `<p class="surface-muted" style="padding:16px;text-align:center;">Sin coincidencias.</p>`;
      return;
    }

    let html = "";
    let lastGroup = "";
    items.forEach((it, idx) => {
      if (it.group !== lastGroup) {
        lastGroup = it.group;
        html += `<div class="cmd-group-label">${esc(it.group)}</div>`;
      }
      html += `
        <button type="button" class="cmd-item ${idx === state.cmdSelected ? "is-active" : ""}" data-cmd-idx="${idx}" role="option">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(it.label)}</span>
          <span class="cmd-item-sub">${esc(it.sub)}</span>
        </button>
      `;
    });
    box.innerHTML = html;
    box.querySelectorAll("[data-cmd-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const entry = state.cmdItems[Number(btn.dataset.cmdIdx)];
        closeCmdPalette();
        if (entry) entry.run();
      });
    });
  }

  function openCmdPalette() {
    closeDrawer();
    $("#cmd-palette").hidden = false;
    $("#cmd-input").value = "";
    state.cmdSelected = 0;
    renderCmdResults();
    $("#cmd-input").focus();
    if (!state.normas.length) {
      loadNormas().then(() => {
        if (!$("#cmd-palette").hidden) renderCmdResults();
      });
    }
  }

  function closeCmdPalette() {
    $("#cmd-palette").hidden = true;
  }

  /* ==================== VOICE INPUT (es-UY) ==================== */
  function initVoiceInput() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const btn = $("#btn-voice");
    if (!SpeechRec || !btn) return;
    btn.hidden = false;

    const rec = new SpeechRec();
    rec.lang = "es-UY";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    state.recognition = rec;

    rec.addEventListener("result", (e) => {
      const txt = e.results?.[0]?.[0]?.transcript || "";
      if (txt) {
        const ta = $("#prompt-input");
        ta.value = (ta.value ? ta.value + " " : "") + txt;
        autoResizeTextarea();
        ta.focus();
      }
    });
    rec.addEventListener("end", () => {
      state.isRecording = false;
      btn.classList.remove("is-recording");
    });
    rec.addEventListener("error", () => {
      state.isRecording = false;
      btn.classList.remove("is-recording");
      toast("No se pudo captar el audio");
    });

    btn.addEventListener("click", () => {
      if (state.isRecording) { rec.stop(); return; }
      try {
        state.isRecording = true;
        btn.classList.add("is-recording");
        rec.start();
        toast("Escuchando…");
      } catch {
        state.isRecording = false;
        btn.classList.remove("is-recording");
      }
    });
  }

  /* ==================== v8.2: SLASH COMMANDS (OpenCode-inspired) ==================== */
  function getSlashCommands() {
    return [
      // Modo (profundidad del compositor)
      { cmd: "rapido", label: "Modo rápido", desc: "Respuesta directa en segundos", badge: "Modo", aliases: ["fast", "breve", "corto", "velocidad"], isActive: () => state.depth === "rapido", run: () => { setDepth("rapido"); toast("Modo rápido activado"); } },
      { cmd: "fondo", label: "Investigar a fondo", desc: "Cruza múltiples organismos, leyes e incentivos", badge: "Modo", aliases: ["profundo", "deep", "completo", "detalle"], isActive: () => state.depth === "fondo", run: () => { setDepth("fondo"); toast("Modo a fondo activado"); } },
      { cmd: "auto", label: "Profundidad automática", desc: "Ajusta la profundidad según tu pregunta", badge: "Modo", aliases: ["normal", "estandar"], isActive: () => state.depth === "auto", run: () => { setDepth("auto"); toast("Profundidad automática"); } },
      // Fuente (alcance del compositor)
      { cmd: "todas", label: "Todas las fuentes", desc: "Busca en todo el Estado uruguayo", badge: "Fuente", aliases: ["all", "limpiar", "quitar"], isActive: () => state.scope === "all", run: () => setScope("all") },
      { cmd: "leyes", label: "Leyes e IMPO", desc: "Constitución, códigos y normativa vigente", badge: "Fuente", aliases: ["impo", "normas", "articulos", "decretos", "digesto"], isActive: () => state.scope === "leyes", run: () => setScope("leyes") },
      { cmd: "tramites", label: "Trámites", desc: "Requisitos, pasos y canales oficiales", badge: "Fuente", aliases: ["gub", "cedula", "pasaporte", "bps"], isActive: () => state.scope === "tramites", run: () => setScope("tramites") },
      { cmd: "presupuesto", label: "Presupuesto Nacional", desc: "Gastos, recursos y puestos públicos", badge: "Fuente", aliases: ["gasto", "mef", "incisos", "dinero"], isActive: () => state.scope === "presupuesto", run: () => setScope("presupuesto") },
      { cmd: "economia", label: "Economía (BCU / INE)", desc: "Dólar, UI, UR, inflación y parámetros", badge: "Fuente", aliases: ["bcu", "ine", "dolar", "bpc", "ipc", "cotizacion"], isActive: () => state.scope === "economia", run: () => setScope("economia") },
      { cmd: "compras", label: "Compras del Estado", desc: "Licitaciones, compras directas y proveedores", badge: "Fuente", aliases: ["arce", "licitaciones", "rupe", "proveedores"], isActive: () => state.scope === "compras", run: () => setScope("compras") },
      { cmd: "parlamento", label: "Parlamento", desc: "Proyectos, leyes promulgadas y pedidos de informes", badge: "Fuente", aliases: ["diputados", "senado", "pedidos", "legislativo"], isActive: () => state.scope === "parlamento", run: () => setScope("parlamento") },
      { cmd: "salud", label: "Salud (Mutualistas)", desc: "Comparativa MSP de tiempos, metas y cuotas", badge: "Fuente", aliases: ["msp", "mutualistas", "prestadores", "asse"], isActive: () => state.scope === "salud", run: () => setScope("salud") },
      { cmd: "empleo", label: "Empleo público", desc: "Llamados abiertos en Uruguay Concursa", badge: "Fuente", aliases: ["concursos", "trabajo", "onsc", "llamados"], isActive: () => state.scope === "empleo", run: () => setScope("empleo") },
      { cmd: "jurisprudencia", label: "Jurisprudencia", desc: "Sentencias del Poder Judicial", badge: "Fuente", aliases: ["bjn", "sentencias", "jueces", "fallos"], isActive: () => state.scope === "jurisprudencia", run: () => setScope("jurisprudencia") },
      { cmd: "jutep", label: "Declaraciones JUTEP", desc: "Bienes, ingresos y registro de omisos", badge: "Fuente", aliases: ["declaraciones", "omisos", "patrimonio"], isActive: () => state.scope === "jutep", run: () => setScope("jutep") },
      { cmd: "datos", label: "Datos abiertos", desc: "Catálogo de publicaciones oficiales", badge: "Fuente", aliases: ["catalogo", "archivos", "registros"], isActive: () => state.scope === "catalogo", run: () => setScope("catalogo") },
      { cmd: "web", label: "Búsqueda web", desc: "Prensa local y contexto actualizado", badge: "Fuente", aliases: ["prensa", "noticias", "diarios", "internet"], isActive: () => state.scope === "web", run: () => setScope("web") },
      // Herramientas y secciones
      { cmd: "calculadoras", label: "Calculadoras ciudadanas", desc: "Sueldo líquido, UTE, alquiler, jubilación y multas", badge: "Herramienta", aliases: ["sueldo", "irpf", "ute", "alquiler", "jubilacion", "sucive", "multa"], run: () => switchView("calculadoras") },
      { cmd: "escritos", label: "Escritos y reclamos", desc: "Redactá pedidos de acceso, reclamos o denuncias", badge: "Herramienta", aliases: ["reclamo", "borrador", "nota", "carta", "denuncia", "acceso"], run: () => switchView("escritos") },
      { cmd: "semana", label: "Esta semana en Uruguay", desc: "Leyes nuevas, Diario Oficial y actividad reciente", badge: "Sección", aliases: ["novedades", "hoy", "diario", "actualidad"], run: () => switchView("semana") },
      { cmd: "control", label: "TCR y UAIP", desc: "Observaciones de gasto y acceso público", badge: "Sección", aliases: ["tcr", "uaip", "tribunal", "reservas", "transparencia"], run: () => switchView("control") },
      { cmd: "salarios", label: "Consejos de Salarios", desc: "Laudos y 24 grupos de actividad del MTSS", badge: "Sección", aliases: ["mtss", "laudos", "convenios", "grupos"], run: () => switchView("salarios") },
      { cmd: "consumidor", label: "Precios y Consumidor", desc: "Precios de referencia y alertas del MEF", badge: "Sección", aliases: ["precios", "sipc", "supermercado", "defensa"], run: () => switchView("consumidor") },
      { cmd: "servicios", label: "Servicios y País", desc: "Clima INUMET, UTE, salud, ANEP y seguridad", badge: "Sección", aliases: ["clima", "inumet", "anep", "escuelas", "seguridad"], run: () => switchView("servicios") },
      { cmd: "fuentes", label: "Fuentes al día", desc: "Estado de actualización de fuentes oficiales", badge: "Sección", aliases: ["estado", "actualizacion"], run: () => switchView("fuentes") },
      // Acciones rápidas
      { cmd: "seguir", label: "Seguir un tema", desc: "Guardá un tema para ver novedades (ej.: /seguir OSE)", badge: "Acción", kind: "arg", aliases: ["alerta", "vigilar", "monitorear", "watch"], run: (arg) => { if (arg) toggleWatchTopic(arg); } },
      { cmd: "nueva", label: "Nueva consulta", desc: "Empieza una conversación nueva", badge: "Acción", aliases: ["nuevo", "clear", "reset"], run: () => startNewThread() },
      { cmd: "tema", label: "Cambiar tema", desc: "Alterna entre modo claro y oscuro", badge: "Acción", aliases: ["oscuro", "claro", "dark", "light", "noche"], run: () => toggleTheme() },
    ];
  }

  function findSlashTrigger(value, caretPos) {
    const pos = typeof caretPos === "number" ? caretPos : value.length;
    const before = value.slice(0, pos);
    for (let idx = before.lastIndexOf("/"); idx >= 0; idx = before.lastIndexOf("/", idx - 1)) {
      const prevCh = idx === 0 ? undefined : before[idx - 1];
      if (prevCh !== undefined && !/\s/.test(prevCh)) continue;
      const token = before.slice(idx + 1);
      if (/\s/.test(token) || token.includes("/")) return null;
      return { start: idx, query: token };
    }
    return null;
  }

  function filterSlashCommands(query) {
    const q = _stripAccents((query || "").trim());
    const cmds = getSlashCommands();
    if (!q) return cmds.map((item) => ({ item, matchedAlias: "" }));

    const scored = [];
    for (const item of cmds) {
      const cn = _stripAccents(item.cmd);
      const ln = _stripAccents(item.label);
      const dn = _stripAccents(item.desc);
      let score = 0;
      let matchedAlias = "";
      if (cn === q) score = 100;
      else if (cn.startsWith(q)) score = 90;
      else if (cn.includes(q)) score = 70;
      else {
        const aliasHit = (item.aliases || []).find((a) => _stripAccents(a).startsWith(q) || _stripAccents(a).includes(q));
        if (aliasHit) {
          score = _stripAccents(aliasHit).startsWith(q) ? 65 : 55;
          matchedAlias = aliasHit;
        } else if (ln.includes(q)) {
          score = 50;
        } else if (dn.includes(q)) {
          score = 30;
        }
      }
      if (score > 0) scored.push({ item, matchedAlias, score });
    }
    scored.sort((a, b) => b.score - a.score || a.item.cmd.localeCompare(b.item.cmd));
    return scored.map(({ item, matchedAlias }) => ({ item, matchedAlias }));
  }

  function openSlashMenu(start, query) {
    const pop = $("#slash-popover");
    if (!pop) return;
    closeScopeMenu();
    state.slashOpen = true;
    state.slashStart = start;
    state.slashQuery = query;
    state.slashItems = filterSlashCommands(query);
    if (state.slashSelected >= state.slashItems.length) state.slashSelected = 0;
    const openDown = isDesktop() && !getActiveThread();
    pop.classList.toggle("open-down", openDown);
    pop.hidden = false;
    renderSlashMenu();
  }

  function closeSlashMenu(rememberDismissal = false) {
    const pop = $("#slash-popover");
    if (rememberDismissal) {
      const ta = $("#prompt-input");
      state.slashDismissedVal = ta ? ta.value : null;
    }
    if (pop) pop.hidden = true;
    state.slashOpen = false;
    state.slashStart = -1;
    state.slashQuery = "";
    state.slashSelected = 0;
    state.slashItems = [];
  }

  function syncSlashMenuFromInput() {
    const ta = $("#prompt-input");
    if (!ta) return;
    if (state.slashDismissedVal !== null) {
      if (ta.value === state.slashDismissedVal) return;
      state.slashDismissedVal = null;
    }
    const trig = findSlashTrigger(ta.value, ta.selectionStart);
    if (!trig) {
      if (state.slashOpen) closeSlashMenu(false);
      return;
    }
    const resetSel = trig.query !== state.slashQuery || !state.slashOpen;
    if (resetSel) state.slashSelected = 0;
    openSlashMenu(trig.start, trig.query);
  }

  function renderSlashMenu() {
    const list = $("#slash-popover-list");
    if (!list) return;
    if (!state.slashItems.length) {
      list.innerHTML = `<div class="slash-empty">Sin comandos para "/${esc(state.slashQuery)}"</div>`;
      return;
    }
    list.innerHTML = state.slashItems.map(({ item, matchedAlias }, idx) => {
      const selected = idx === state.slashSelected;
      const active = typeof item.isActive === "function" && item.isActive();
      const aliasHTML = matchedAlias ? `<span class="slash-alias-tag">alias: ${esc(matchedAlias)}</span>` : "";
      const checkHTML = active
        ? `<svg class="slash-active-check" viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 8.5 6.5 11.5 12.5 4.5"/></svg>`
        : "";
      return `<button type="button" class="slash-item${selected ? " is-selected" : ""}" role="option" aria-selected="${selected ? "true" : "false"}" data-slash-idx="${idx}">
        <span class="slash-item-left">
          <span class="slash-cmd">/${esc(item.cmd)}</span>
          ${aliasHTML}
          <span class="slash-item-desc">${esc(item.desc)}</span>
        </span>
        <span class="slash-item-right">
          ${checkHTML}
          <span class="slash-badge">${esc(item.badge)}</span>
        </span>
      </button>`;
    }).join("");

    list.querySelectorAll("[data-slash-idx]").forEach((btn) => {
      btn.addEventListener("mousedown", (e) => {
        e.preventDefault();
        const entry = state.slashItems[Number(btn.dataset.slashIdx)];
        if (entry) applySlashCommand(entry);
      });
      btn.addEventListener("mouseenter", () => {
        const i = Number(btn.dataset.slashIdx);
        if (i !== state.slashSelected) {
          state.slashSelected = i;
          list.querySelectorAll(".slash-item").forEach((n, j) => {
            const isSel = j === i;
            n.classList.toggle("is-selected", isSel);
            n.setAttribute("aria-selected", isSel ? "true" : "false");
          });
        }
      });
    });

    const activeRow = list.querySelector(".slash-item.is-selected");
    activeRow?.scrollIntoView?.({ block: "nearest" });
  }

  function moveSlashSelection(delta) {
    const len = state.slashItems.length;
    if (!len) return;
    state.slashSelected = (state.slashSelected + delta + len) % len;
    renderSlashMenu();
  }

  function applySlashCommand(entry) {
    const ta = $("#prompt-input");
    if (!entry || !entry.item || !ta) return;
    const item = entry.item;
    const val = ta.value;
    const start = state.slashStart >= 0 ? state.slashStart : 0;
    const caret = typeof ta.selectionStart === "number" ? ta.selectionStart : val.length;
    const before = val.slice(0, start);
    const after = val.slice(caret);

    if (item.kind === "arg") {
      const rest = after.trim();
      if (start === 0 && rest) {
        ta.value = "";
        autoResizeTextarea();
        closeSlashMenu(false);
        item.run(rest);
        return;
      }
      const nextVal = `${before}/${item.cmd} ${after.replace(/^\s+/, "")}`;
      ta.value = nextVal;
      const nextCaret = before.length + item.cmd.length + 2;
      autoResizeTextarea();
      closeSlashMenu(false);
      ta.focus();
      ta.setSelectionRange(nextCaret, nextCaret);
      return;
    }

    // Remove the /token (and collapse duplicate surrounding space/newlines)
    const trimmedBefore = before.replace(/\s+$/, "");
    const trimmedAfter = after.replace(/^\s+/, "");
    const nextText = (trimmedBefore && trimmedAfter
      ? `${trimmedBefore} ${trimmedAfter}`
      : `${trimmedBefore}${trimmedAfter}`).replace(/^\s+|\s+$/g, "");
    ta.value = nextText;
    const nextCaret = Math.min(nextText.length, trimmedBefore.trimStart().length);
    state.slashDismissedVal = null;
    closeSlashMenu(false);
    autoResizeTextarea();
    item.run("");
    if (item.badge === "Modo" || item.badge === "Fuente") {
      ta.focus();
      ta.setSelectionRange(nextCaret, nextCaret);
    }
  }

  function handleComposerSubmit() {
    const ta = $("#prompt-input");
    if (!ta) return;
    const raw = ta.value.trim();
    if (!raw) return;

    const m = raw.match(/^\/([a-zA-Z0-9áéíóúüñ_-]+)(?:\s+([\s\S]*))?$/);
    if (m) {
      const typed = _stripAccents(m[1]);
      const rest = (m[2] || "").trim();
      const hit = getSlashCommands().find(
        (c) => _stripAccents(c.cmd) === typed || (c.aliases || []).some((a) => _stripAccents(a) === typed)
      );
      if (hit) {
        state.slashDismissedVal = null;
        closeSlashMenu(false);
        if (hit.kind === "arg") {
          if (rest) {
            ta.value = "";
            autoResizeTextarea();
            hit.run(rest);
          } else {
            ta.value = `/${hit.cmd} `;
            autoResizeTextarea();
            ta.focus();
            toast(`Escribí el tema después de /${hit.cmd}`);
          }
          return;
        }
        ta.value = "";
        autoResizeTextarea();
        hit.run(rest);
        if ((hit.badge === "Modo" || hit.badge === "Fuente") && rest) {
          submitQuery(rest, "simple");
        }
        return;
      }
    }

    closeSlashMenu(false);
    submitQuery(raw, "simple");
  }

  /* ==================== v8.1: SELECTION POPOVER ==================== */
  function hideSelectionPopover() {
    const pop = $("#selection-popover");
    if (pop) pop.hidden = true;
    state.selectedTextContext = "";
  }

  function initTextSelectionPopover() {
    const pop = $("#selection-popover");
    if (!pop) return;

    const evaluate = () => {
      const sel = window.getSelection?.();
      if (!sel || sel.isCollapsed || !sel.rangeCount) {
        hideSelectionPopover();
        return;
      }
      const txt = sel.toString().replace(/\s+/g, " ").trim();
      if (txt.length < 4 || txt.length > 260) {
        hideSelectionPopover();
        return;
      }
      const range = sel.getRangeAt(0);
      const ancestor = range.commonAncestorContainer?.nodeType === 1
        ? range.commonAncestorContainer
        : range.commonAncestorContainer?.parentElement;
      if (!ancestor?.closest?.(".report-prose")) {
        hideSelectionPopover();
        return;
      }
      const rect = range.getBoundingClientRect();
      if (!rect || (rect.width === 0 && rect.height === 0)) {
        hideSelectionPopover();
        return;
      }
      state.selectedTextContext = txt;
      pop.hidden = false;
      const popW = pop.offsetWidth || 260;
      const popH = pop.offsetHeight || 38;
      const left = Math.max(12, Math.min(window.innerWidth - popW - 12, rect.left + rect.width / 2 - popW / 2));
      const top = rect.top > popH + 16 ? rect.top - popH - 10 : Math.min(window.innerHeight - popH - 12, rect.bottom + 10);
      pop.style.left = `${Math.round(left)}px`;
      pop.style.top = `${Math.round(top)}px`;
    };

    document.addEventListener("mouseup", () => setTimeout(evaluate, 10));
    document.addEventListener("touchend", () => setTimeout(evaluate, 60));
    document.addEventListener("keyup", (e) => {
      if (e.key === "Escape") { hideSelectionPopover(); return; }
      if (e.shiftKey) setTimeout(evaluate, 10);
    });
    $("#assistant-scroll")?.addEventListener("scroll", hideSelectionPopover, { passive: true });
    document.addEventListener("mousedown", (e) => {
      if (!e.target.closest("#selection-popover") && !e.target.closest(".report-prose")) {
        hideSelectionPopover();
      }
    });

    $("#btn-sel-explain")?.addEventListener("click", () => {
      const txt = state.selectedTextContext;
      hideSelectionPopover();
      window.getSelection?.()?.removeAllRanges?.();
      if (!txt) return;
      submitQuery(`Explicame en lenguaje claro qué significa: "${txt}"`, "simple", "rapido");
    });

    $("#btn-sel-ask")?.addEventListener("click", () => {
      const txt = state.selectedTextContext;
      hideSelectionPopover();
      window.getSelection?.()?.removeAllRanges?.();
      if (!txt) return;
      const input = $("#prompt-input");
      if (input) {
        input.value = `Sobre "${txt}": `;
        autoResizeTextarea();
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
      }
    });
  }

  /* ==================== v8.1: INSTANT KPI WIDGETS ==================== */
  function renderAnswerWidgetsHTML(turn) {
    const widgets = Array.isArray(turn.widgets) ? turn.widgets.slice(0, 4) : [];
    if (!widgets.length) return "";
    return `<div class="answer-widgets-grid" role="region" aria-label="Datos clave">
      ${widgets.map((w) => {
        const tone = ["accent", "good", "warn"].includes(w.tone) ? w.tone : "neutral";
        const isBtn = Boolean(w.view);
        const inner = `
          <span class="widget-label">${esc(w.label || "")}</span>
          <strong class="widget-value">${esc(w.value || "")}</strong>
          ${w.sub ? `<span class="widget-sub">${esc(w.sub)}</span>` : ""}
        `;
        return isBtn
          ? `<button type="button" class="answer-widget-card tone-${tone} is-clickable" data-widget-view="${esc(w.view)}" title="Ir a ${esc(w.view)}">${inner}</button>`
          : `<div class="answer-widget-card tone-${tone}">${inner}</div>`;
      }).join("")}
    </div>`;
  }

  /* ==================== v8.1: OPENROUTER URUGUAYAN VOICE PLAYER ==================== */
  const _TTS_SPEEDS = [1, 1.25, 1.5, 0.85];

  function fmtAudioTime(sec) {
    const s = Math.max(0, Math.floor(Number(sec || 0)));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${String(r).padStart(2, "0")}`;
  }

  function stopActiveAudio(clearTurnFlag = true) {
    if (state.activeAudio) {
      try { state.activeAudio.pause(); } catch {}
      state.activeAudio = null;
    }
    if (clearTurnFlag && state.activeAudioTurnId) {
      const prevTurn = findTurnById(state.activeAudioTurnId);
      if (prevTurn) prevTurn._ttsPlaying = false;
      const prevEl = document.getElementById(`turn-${state.activeAudioTurnId}`);
      if (prevEl) {
        prevEl.querySelector("[data-tts-play]")?.classList.remove("is-playing");
        const bar = prevEl.querySelector("[data-tts-bar]");
        if (bar) bar.classList.remove("is-playing");
      }
      state.activeAudioTurnId = null;
    }
  }

  function renderAudioPlayerHTML(turn) {
    if (!turn._ttsOpen) return "";
    const loading = Boolean(turn._ttsLoading);
    const playing = Boolean(turn._ttsPlaying);
    const rate = Number(turn._ttsRate || 1);
    const dur = Number(turn._ttsDuration || 0);
    const cur = Number(turn._ttsCurrent || 0);
    const pct = dur > 0 ? Math.min(100, (cur / dur) * 100) : 0;
    const rateLbl = rate === 1 ? "1×" : `${String(rate).replace(".", ",")}×`;

    if (loading) {
      return `<div class="tts-player-bar is-loading" data-tts-bar="${esc(turn.id)}">
        <span class="trace-orb" aria-hidden="true"></span>
        <span class="tts-status-text">Preparando audio…</span>
        <button type="button" class="tts-close-btn" data-tts-close="${esc(turn.id)}" aria-label="Cerrar audio">×</button>
      </div>`;
    }
    return `<div class="tts-player-bar${playing ? " is-playing" : ""}" data-tts-bar="${esc(turn.id)}">
      <button type="button" class="tts-play-btn${playing ? " is-playing" : ""}" data-tts-play="${esc(turn.id)}" aria-label="${playing ? "Pausar" : "Reproducir"}">
        ${playing
          ? `<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true"><rect x="3.5" y="3" width="3.2" height="10" rx="1"/><rect x="9.3" y="3" width="3.2" height="10" rx="1"/></svg>`
          : `<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true"><path d="M4.2 2.8a.6.6 0 0 1 .9-.5l8 5a.6.6 0 0 1 0 1l-8 5a.6.6 0 0 1-.9-.5V2.8Z"/></svg>`}
      </button>
      <input type="range" class="tts-seek" data-tts-seek="${esc(turn.id)}" min="0" max="100" step="0.5" value="${pct.toFixed(1)}" aria-label="Posición del audio" />
      <span class="tts-time" data-tts-time="${esc(turn.id)}">${fmtAudioTime(cur)} / ${fmtAudioTime(dur)}</span>
      <button type="button" class="tts-speed-btn" data-tts-speed="${esc(turn.id)}" title="Cambiar velocidad">${rateLbl}</button>
      <button type="button" class="tts-close-btn" data-tts-close="${esc(turn.id)}" aria-label="Cerrar audio">×</button>
    </div>`;
  }

  async function toggleTurnAudio(turnEl, turn) {
    if (turn._ttsLoading) return;
    if (turn._ttsOpen && turn._ttsUrl) {
      if (state.activeAudioTurnId === turn.id && state.activeAudio) {
        if (!state.activeAudio.paused) {
          state.activeAudio.pause();
          turn._ttsPlaying = false;
        } else {
          state.activeAudio.play().catch(() => {});
          turn._ttsPlaying = true;
        }
        updateTurnElement(turnEl, turn);
        return;
      }
      playTurnAudioUrl(turnEl, turn, turn._ttsUrl);
      return;
    }

    stopActiveAudio();
    turn._ttsOpen = true;
    turn._ttsLoading = true;
    updateTurnElement(turnEl, turn);

    try {
      const resp = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: turn.answer || "", voice: "Charon" }),
      });
      if (!resp.ok) {
        const errTxt = await resp.json().then((j) => j?.detail).catch(() => "");
        throw new Error(errTxt || "No se pudo generar el audio en este momento.");
      }
      const blob = await resp.blob();
      if (!blob || blob.size < 100) throw new Error("El audio recibido está vacío.");
      if (turn._ttsUrl) {
        try { URL.revokeObjectURL(turn._ttsUrl); } catch {}
      }
      turn._ttsUrl = URL.createObjectURL(blob);
      turn._ttsLoading = false;
      turn._ttsRate = turn._ttsRate || 1;
      playTurnAudioUrl(turnEl, turn, turn._ttsUrl);
    } catch (err) {
      turn._ttsLoading = false;
      turn._ttsOpen = false;
      turn._ttsPlaying = false;
      updateTurnElement(turnEl, turn);
      toast(err?.message || "No se pudo generar el audio");
    }
  }

  function playTurnAudioUrl(turnEl, turn, url) {
    stopActiveAudio();
    const audio = new Audio(url);
    audio.playbackRate = Number(turn._ttsRate || 1);
    state.activeAudio = audio;
    state.activeAudioTurnId = turn.id;
    turn._ttsOpen = true;
    turn._ttsPlaying = true;

    audio.addEventListener("loadedmetadata", () => {
      turn._ttsDuration = audio.duration || 0;
      const tSpan = turnEl.querySelector(`[data-tts-time="${turn.id}"]`);
      if (tSpan) tSpan.textContent = `${fmtAudioTime(audio.currentTime)} / ${fmtAudioTime(turn._ttsDuration)}`;
    });
    audio.addEventListener("timeupdate", () => {
      turn._ttsCurrent = audio.currentTime || 0;
      turn._ttsDuration = audio.duration || turn._ttsDuration || 0;
      const seek = turnEl.querySelector(`[data-tts-seek="${turn.id}"]`);
      if (seek && turn._ttsDuration > 0) {
        seek.value = String(Math.min(100, (turn._ttsCurrent / turn._ttsDuration) * 100));
      }
      const tSpan = turnEl.querySelector(`[data-tts-time="${turn.id}"]`);
      if (tSpan) tSpan.textContent = `${fmtAudioTime(turn._ttsCurrent)} / ${fmtAudioTime(turn._ttsDuration)}`;
    });
    audio.addEventListener("ended", () => {
      turn._ttsPlaying = false;
      turn._ttsCurrent = 0;
      if (state.activeAudioTurnId === turn.id) state.activeAudioTurnId = null;
      updateTurnElement(turnEl, turn);
    });
    audio.addEventListener("error", () => {
      turn._ttsPlaying = false;
      if (state.activeAudioTurnId === turn.id) state.activeAudioTurnId = null;
      toast("No se pudo reproducir el audio");
      updateTurnElement(turnEl, turn);
    });

    updateTurnElement(turnEl, turn);
    audio.play().catch(() => {
      turn._ttsPlaying = false;
      updateTurnElement(turnEl, turn);
    });
  }

  /* ==================== v8.1: TABLE EXPORT & PRINT REPORT ==================== */
  function _tableRows(tableEl) {
    if (!tableEl) return [];
    return Array.from(tableEl.querySelectorAll("tr")).map((tr) =>
      Array.from(tr.querySelectorAll("th, td")).map((cell) =>
        (cell.innerText || cell.textContent || "").replace(/\s+/g, " ").trim()
      )
    );
  }

  function tableToDelimited(tableEl, sep = "\t") {
    const rows = _tableRows(tableEl);
    return rows.map((r) => r.map((v) => {
      if (sep === ",") return `"${String(v).replace(/"/g, '""')}"`;
      return String(v).replace(/[\t\r\n]+/g, " ");
    }).join(sep)).join("\r\n");
  }

  function downloadTableCsv(tableEl) {
    const csv = "\uFEFF" + tableToDelimited(tableEl, ",");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "uruguay-claro-tabla.csv";
    a.click();
    URL.revokeObjectURL(a.href);
    toast("Planilla descargada");
  }

  function printTurnReport(turnEl, turn) {
    closeAllSharePopovers();
    document.querySelectorAll(".is-printing-target").forEach((n) => n.classList.remove("is-printing-target"));
    turnEl.querySelectorAll(".print-only-header, .print-only-sources").forEach((n) => n.remove());

    const hdr = document.createElement("div");
    hdr.className = "print-only-header";
    const fecha = new Date().toLocaleDateString("es-UY", { day: "2-digit", month: "long", year: "numeric" });
    hdr.innerHTML = `<div class="print-brand">Uruguay Claro</div><div class="print-date">Informe generado el ${esc(fecha)}</div>`;
    turnEl.insertBefore(hdr, turnEl.firstChild);

    const cits = turn.citations || [];
    if (cits.length) {
      const src = document.createElement("div");
      src.className = "print-only-sources";
      src.innerHTML = `<h3>Fuentes oficiales</h3><ol>${cits.map((c) => `<li><strong>${esc(c.titulo || "Fuente")}</strong> (${esc(sourceLabel(c.tipo))}) — ${esc(c.url || "")}</li>`).join("")}</ol>`;
      turnEl.appendChild(src);
    }

    document.body.classList.add("is-printing-turn");
    turnEl.classList.add("is-printing-target");
    const cleanup = () => {
      document.body.classList.remove("is-printing-turn");
      turnEl.classList.remove("is-printing-target");
      turnEl.querySelectorAll(".print-only-header, .print-only-sources").forEach((n) => n.remove());
    };
    window.addEventListener("afterprint", cleanup, { once: true });
    setTimeout(() => window.print(), 60);
    setTimeout(cleanup, 2500);
  }

  /* ==================== v8.1: WATCHED TOPICS ("Seguir tema") ==================== */
  function loadWatchedTopics() {
    try {
      const raw = localStorage.getItem(STORAGE_WATCHED);
      const arr = raw ? JSON.parse(raw) : [];
      state.watchedTopics = Array.isArray(arr) ? arr.filter((t) => typeof t === "string" && t.trim().length >= 2).slice(0, 6) : [];
    } catch {
      state.watchedTopics = [];
    }
  }

  function saveWatchedTopics() {
    try { localStorage.setItem(STORAGE_WATCHED, JSON.stringify(state.watchedTopics.slice(0, 6))); } catch {}
  }

  function extractTopicFromQuestion(q) {
    const clean = String(q || "")
      .replace(/[¿?¡!.,;:()"]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    const words = clean.split(" ").filter((w) => {
      const n = _stripAccents(w);
      return n.length >= 3 && !_ES_STOPWORDS.has(n) && !["como", "cual", "cuanto", "cuales", "donde", "quiero", "saber", "explicame", "mostrame", "dame", "hola", "uruguay", "estado", "publico", "publica", "2025", "2026", "vale", "cuesta", "sale", "hoy", "ayer", "pasa", "paso", "puedo", "tengo", "sirve", "funciona", "esta", "estan", "que", "quien"].includes(n);
    });
    return words.slice(0, 3).join(" ") || clean.slice(0, 28);
  }

  function isTopicWatched(topic) {
    const tn = _stripAccents(topic);
    return state.watchedTopics.some((t) => _stripAccents(t) === tn);
  }

  function toggleWatchTopic(topic) {
    const clean = String(topic || "").trim().slice(0, 80);
    if (clean.length < 2) return;
    const tn = _stripAccents(clean);
    const idx = state.watchedTopics.findIndex((t) => _stripAccents(t) === tn);
    if (idx !== -1) {
      state.watchedTopics.splice(idx, 1);
      if (state.activeWatchedTopic && _stripAccents(state.activeWatchedTopic) === tn) {
        state.activeWatchedTopic = null;
      }
      saveWatchedTopics();
      renderWatchedTopics();
      toast("Dejaste de seguir este tema");
      return;
    }
    if (state.watchedTopics.length >= 6) {
      toast("Podés seguir hasta 6 temas a la vez");
      return;
    }
    state.watchedTopics.unshift(clean);
    saveWatchedTopics();
    renderWatchedTopics();
    refreshWatchedTopics();
    toast(`Siguiendo: ${clean}`);
  }

  async function refreshWatchedTopics() {
    if (!state.watchedTopics.length) {
      state.watchedData = null;
      renderWatchedTopics();
      return;
    }
    try {
      const resp = await fetch("/api/temas/novedades", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topics: state.watchedTopics }),
      });
      if (!resp.ok) return;
      state.watchedData = await resp.json();
      renderWatchedTopics();
    } catch {}
  }

  function renderWatchedTopics() {
    const box = $("#watched-topics-box");
    const list = $("#watched-topics-list");
    const detail = $("#watched-topic-detail");
    if (!box || !list || !detail) return;

    if (!state.watchedTopics.length) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const byTopic = new Map();
    for (const item of (state.watchedData?.temas || [])) {
      byTopic.set(_stripAccents(item.tema), item);
    }

    list.innerHTML = state.watchedTopics.map((topic) => {
      const info = byTopic.get(_stripAccents(topic));
      const count = info ? Number(info.total || 0) : null;
      const isActive = state.activeWatchedTopic && _stripAccents(state.activeWatchedTopic) === _stripAccents(topic);
      return `<div class="watched-topic-pill${isActive ? " is-active" : ""}">
        <button type="button" class="watched-pill-main" data-watch-open="${esc(topic)}">
          <span>${esc(topic)}</span>
          ${count != null && count > 0 ? `<span class="watched-count">${count}</span>` : ""}
        </button>
        <button type="button" class="watched-pill-rm" data-watch-rm="${esc(topic)}" aria-label="Dejar de seguir ${esc(topic)}" title="Dejar de seguir">×</button>
      </div>`;
    }).join("");

    list.querySelectorAll("[data-watch-open]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = btn.dataset.watchOpen;
        state.activeWatchedTopic = state.activeWatchedTopic === t ? null : t;
        renderWatchedTopics();
      });
    });
    list.querySelectorAll("[data-watch-rm]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        toggleWatchTopic(btn.dataset.watchRm);
      });
    });

    if (!state.activeWatchedTopic) {
      detail.hidden = true;
      detail.innerHTML = "";
      return;
    }
    const activeInfo = byTopic.get(_stripAccents(state.activeWatchedTopic));
    const items = activeInfo?.novedades || [];
    detail.hidden = false;
    detail.innerHTML = `
      <div class="watched-detail-head">
        <strong>Novedades sobre "${esc(state.activeWatchedTopic)}"</strong>
        <button type="button" class="btn-text-accent" data-watch-ask="${esc(state.activeWatchedTopic)}">Consultar novedades →</button>
      </div>
      ${items.length
        ? `<div class="watched-items">${items.map((it) => `
            <a class="watched-item-row" href="${esc(safeUrl(it.url))}" target="_blank" rel="noopener noreferrer">
              <span class="watched-item-tag">${esc(it.tipo || "Oficial")}</span>
              <span class="watched-item-title">${esc(it.titulo || "")}</span>
              ${it.fecha ? `<span class="watched-item-date">${esc(it.fecha)}</span>` : ""}
            </a>`).join("")}</div>`
        : `<p class="surface-muted" style="font-size:12.5px;margin:6px 0 0;">Sin novedades recientes en el corte de esta semana. Podés consultarlo directo con el asistente.</p>`}
    `;
    detail.querySelector("[data-watch-ask]")?.addEventListener("click", (e) => {
      const t = e.currentTarget.dataset.watchAsk;
      askInNewThread(`¿Qué novedades oficiales recientes hay en Uruguay sobre "${t}"?`, "all");
    });
  }

  /* ==================== RENDER CONVERSATION TURN ==================== */
  function traceCategoryIcon(category) {
    switch (category) {
      case "leyes":
        return `<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.2v11.6M3.5 5h9M4.8 5 3.2 9a1.8 1.8 0 0 0 3.2 0L4.8 5ZM11.2 5 9.6 9a1.8 1.8 0 0 0 3.2 0L11.2 5Z"/></svg>`;
      case "datos":
        return `<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 13V8.2M8 13V3.5M13 13V6.2"/></svg>`;
      case "parlamento":
        return `<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 13h11M3.8 13V7.2M6.6 13V7.2M9.4 13V7.2M12.2 13V7.2M2 7.2h12L8 2.8 2 7.2Z"/></svg>`;
      case "control":
        return `<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2 3 4.2v3.6c0 3 2.1 5.2 5 6.2 2.9-1 5-3.2 5-6.2V4.2L8 2Z"/><path d="m6 8.1 1.4 1.4L10.3 6.5"/></svg>`;
      case "documento":
        return `<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 2.2h5.2l3 3v8.6H4V2.2Z"/><path d="M9.2 2.2v3h3M6 8.2h4M6 10.7h3"/></svg>`;
      default:
        return `<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/><path d="M2.8 8h10.4M8 2.5c1.6 1.8 1.6 9.2 0 11M8 2.5c-1.6 1.8-1.6 9.2 0 11"/></svg>`;
    }
  }

  function fmtTraceDuration(ms) {
    const val = Math.max(0, Number(ms || 0));
    if (val <= 0) return "";
    if (val < 1000) {
      const sec = (val / 1000).toFixed(1).replace(".", ",");
      return `${sec}s`;
    }
    const totalSec = Math.round(val / 1000);
    if (totalSec < 60) return `${totalSec}s`;
    const mins = Math.floor(totalSec / 60);
    const rem = totalSec % 60;
    return `${mins}m ${String(rem).padStart(2, "0")}s`;
  }

  function shortDomain(url) {
    try {
      const host = new URL(url).hostname.replace(/^www\./i, "");
      if (host.includes("impo.com.uy")) return "IMPO";
      if (host.includes("parlamento.gub.uy")) return "Parlamento";
      if (host.includes("comprasestatales.gub.uy")) return "ARCE";
      if (host.includes("presupuestonacional.gub.uy")) return "Presupuesto";
      if (host.includes("bcu.gub.uy")) return "BCU";
      if (host.includes("bps.gub.uy")) return "BPS";
      if (host.includes("ute.com.uy")) return "UTE";
      if (host.includes("bjn.poderjudicial.gub.uy")) return "BJN";
      if (host.includes("catalogodatos.gub.uy")) return "Datos abiertos";
      if (host.includes("gub.uy")) return "gub.uy";
      return host.slice(0, 20);
    } catch {
      return "Oficial";
    }
  }

  function sourceBadgeInfo(url, tipo) {
    try {
      const host = new URL(url).hostname.replace(/^www\./i, "").toLowerCase();
      if (host.includes("impo.com.uy")) return { label: "IMPO", char: "I", tone: "impo" };
      if (host.includes("parlamento.gub.uy")) return { label: "Parlamento", char: "P", tone: "parl" };
      if (host.includes("comprasestatales.gub.uy")) return { label: "ARCE", char: "A", tone: "arce" };
      if (host.includes("presupuestonacional.gub.uy")) return { label: "Presupuesto", char: "$", tone: "pres" };
      if (host.includes("bcu.gub.uy")) return { label: "BCU", char: "B", tone: "bcu" };
      if (host.includes("bps.gub.uy")) return { label: "BPS", char: "S", tone: "bps" };
      if (host.includes("ute.com.uy")) return { label: "UTE", char: "U", tone: "ute" };
      if (host.includes("bjn.poderjudicial.gub.uy")) return { label: "BJN", char: "J", tone: "bjn" };
      if (host.includes("catalogodatos.gub.uy")) return { label: "Datos abiertos", char: "D", tone: "datos" };
      if (host.includes("gub.uy")) {
        const sub = host.split(".")[0] || "g";
        return { label: "gub.uy", char: (sub[0] || "G").toUpperCase(), tone: "gub" };
      }
      if (tipo === "prensa") {
        return { label: host.slice(0, 18), char: (host[0] || "N").toUpperCase(), tone: "prensa" };
      }
      return { label: host.slice(0, 18), char: (host[0] || "O").toUpperCase(), tone: "web" };
    } catch {
      return { label: "Oficial", char: "O", tone: "gub" };
    }
  }

  function renderSourceMonogramsHTML(cits, maxCount = 4) {
    const seen = new Set();
    const badges = [];
    for (const c of cits || []) {
      const info = sourceBadgeInfo(c.url, c.tipo);
      if (seen.has(info.label)) continue;
      seen.add(info.label);
      badges.push(info);
      if (badges.length >= maxCount) break;
    }
    if (!badges.length) return "";
    return `<span class="trace-monograms" aria-hidden="true">${badges
      .map((b) => `<span class="trace-monogram tone-${b.tone}" title="${esc(b.label)}">${esc(b.char)}</span>`)
      .join("")}</span>`;
  }

  function renderProgressHTML(turn) {
    const steps = turn.steps || [];
    const cits = turn.citations || [];
    const roundNotes = Array.isArray(turn.roundNotes) ? turn.roundNotes : [];
    const streaming = Boolean(turn.streaming);
    const hasElapsed = Number(turn.elapsed_ms || 0) > 0;
    if (!streaming && steps.length === 0 && !hasElapsed && cits.length === 0) return "";

    if (!turn._seenStepIds) turn._seenStepIds = {};
    const isOpen = Boolean(turn.stepsExpanded);
    const isActivelyThinking = streaming && !turn.answer;
    const runningCount = steps.filter((s) => s.status === "running").length;

    const liveMs = streaming && turn.startedAt ? Date.now() - turn.startedAt : Number(turn.elapsed_ms || 0);
    const durLabel = fmtTraceDuration(liveMs) || (streaming ? "0s" : "");

    let baseIcon = "";
    let headerText = "";
    let statusClass = "trace-status-text";
    if (isActivelyThinking) {
      baseIcon = `<span class="trace-orb" aria-hidden="true"></span>`;
      headerText = esc(turn.phaseText || turn.statusText || "Analizando tu pregunta…");
      statusClass = "trace-status-text trace-shimmer-text";
    } else if (streaming) {
      baseIcon = `<span class="pulse-dot" aria-hidden="true"></span>`;
      const parts = [];
      if (durLabel) parts.push(`Investigó en ${durLabel}`);
      if (steps.length) parts.push(`${steps.length} paso${steps.length === 1 ? "" : "s"}`);
      headerText = parts.join(" · ") || "Escribiendo respuesta…";
    } else {
      baseIcon = `<svg class="trace-check" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.2 8.3 6.5 11.6 12.8 4.8"/></svg>`;
      if (steps.length > 0) {
        const parts = [`Investigó${durLabel ? ` en ${durLabel}` : ""}`];
        parts.push(`${steps.length} paso${steps.length === 1 ? "" : "s"}`);
        headerText = parts.join(" · ");
      } else {
        headerText = durLabel ? `Razonó en ${durLabel}` : "Respuesta verificada";
      }
    }

    const canToggle = steps.length > 0 || isActivelyThinking || cits.length > 0;
    const iconSwapHTML = canToggle
      ? `<span class="trace-icon-swap" aria-hidden="true">
          <span class="trace-icon-base">${baseIcon}</span>
          <svg class="trace-swap-chevron" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m4 6 4 4 4-4"/></svg>
        </span>`
      : `<span class="trace-icon-static" aria-hidden="true">${baseIcon}</span>`;

    const hasExternalWeb = cits.some((c) => c.tipo === "prensa" || c.tipo === "web");
    const sourcesLabel = cits.length === 1
      ? (hasExternalWeb ? "1 fuente" : "1 oficial")
      : `${cits.length} fuente${cits.length === 1 ? "" : "s"}`;
    const sourcesTrigger = cits.length > 0
      ? `<button type="button" class="trace-sources-trigger" data-open-all-cits="${esc(turn.id)}" title="Ver fuentes consultadas">
          ${renderSourceMonogramsHTML(cits, 4)}
          <span class="trace-sources-count">${esc(sourcesLabel)}</span>
          <span class="trace-sources-chev" aria-hidden="true">›</span>
        </button>`
      : "";

    const roundNoteByNum = new Map();
    for (const rn of roundNotes) {
      if (rn && rn.round != null && rn.text) roundNoteByNum.set(Number(rn.round), String(rn.text));
    }

    const renderedRounds = new Set();
    const stepRows = steps.map((s) => {
      const isFresh = !turn._seenStepIds[s.id];
      turn._seenStepIds[s.id] = true;
      const roundNum = Number(s.round || 0);
      let roundCaption = "";
      if (roundNum > 0 && !renderedRounds.has(roundNum)) {
        renderedRounds.add(roundNum);
        const noteText = roundNoteByNum.get(roundNum);
        if (noteText) {
          roundCaption = `<div class="trace-round-note"><span>${esc(noteText)}</span></div>`;
        }
      }
      const st = s.status === "error" ? "error" : s.status === "running" ? "running" : "done";
      const railInner = st === "running"
        ? `<span class="trace-rail-spinner" aria-hidden="true"></span>`
        : st === "error"
        ? `<span class="trace-rail-err" aria-hidden="true">!</span>`
        : traceCategoryIcon(s.category);
      const stepDur = st !== "running" ? fmtTraceDuration(s.duration_ms) : "";
      const findings = Array.isArray(s.findings) ? s.findings.slice(0, 3) : [];
      const findingsHTML = st === "done" && findings.length
        ? `<div class="trace-findings">${findings.map((f) => `<span class="trace-finding-tag">${esc(f)}</span>`).join("")}</div>`
        : "";
      const metaParts = [];
      if (s.summary && st !== "running") metaParts.push(esc(s.summary));
      if (stepDur) metaParts.push(`<span class="trace-step-dur">${esc(stepDur)}</span>`);
      return `${roundCaption}
        <div class="trace-step is-${st}${isFresh ? " is-enter" : ""}">
          <span class="trace-rail-icon is-${st}" aria-hidden="true">${railInner}</span>
          <div class="trace-step-body">
            <div class="trace-step-top">
              <div class="trace-step-main">
                <span class="trace-step-label">${esc(s.label || "Consultando fuente oficial")}</span>
                ${s.detail ? `<span class="trace-detail-inline" title="${esc(s.detail)}">${esc(s.detail)}</span>` : ""}
              </div>
              <div class="trace-step-meta">${metaParts.join(" · ") || (st === "running" ? `<span class="thinking-dots" aria-hidden="true"><i></i><i></i><i></i></span>` : "")}</div>
            </div>
            ${findingsHTML}
          </div>
        </div>
      `;
    }).join("");

    // Show any pending round note whose steps haven't arrived yet
    let trailingNote = "";
    if (isActivelyThinking && roundNotes.length) {
      const latest = roundNotes[roundNotes.length - 1];
      const latestNum = Number(latest?.round || 0);
      if (latestNum > 0 && !renderedRounds.has(latestNum) && latest.text) {
        trailingNote = `<div class="trace-round-note"><span>${esc(latest.text)}</span></div>`;
      }
    }

    const thoughtRow = isActivelyThinking
      ? `${trailingNote}<div class="trace-step is-thought">
          <span class="trace-rail-icon is-thought" aria-hidden="true"><span class="trace-thought-dot"></span></span>
          <div class="trace-step-body">
            <div class="trace-step-top">
              <div class="trace-step-main">
                <span class="trace-step-label">${esc(runningCount >= 2 ? `Ejecutando ${runningCount} consultas en paralelo…` : (turn.phaseText || turn.statusText || "Analizando fuentes…"))}</span>
                <span class="thinking-dots" aria-hidden="true"><i></i><i></i><i></i></span>
              </div>
            </div>
          </div>
        </div>`
      : "";

    const sourcesStrip = cits.length > 0
      ? `<div class="trace-sources-strip" aria-label="Fuentes descubiertas">
          ${cits.slice(0, 12).map((c, idx) => `
            <button type="button" class="trace-source-chip" data-cite-idx="${idx + 1}" title="${esc(c.titulo || "")}">
              <span class="trace-source-dom">${esc(shortDomain(c.url))}</span>
              <span class="trace-source-title">${esc((c.titulo || "Fuente oficial").slice(0, 32))}</span>
            </button>`).join("")}
        </div>`
      : "";

    return `
      <div class="trace-block${isActivelyThinking ? " is-active" : ""}">
        <div class="trace-bar">
          <button type="button" class="trace-header${isOpen ? " is-open" : ""}" data-toggle-steps="${esc(turn.id)}" aria-expanded="${isOpen ? "true" : "false"}"${canToggle ? "" : " disabled"}>
            ${iconSwapHTML}
            <span class="${statusClass}">${headerText}</span>
            ${isActivelyThinking ? `<span class="trace-timer" data-trace-timer>${esc(durLabel)}</span>` : ""}
          </button>
          ${sourcesTrigger}
        </div>
        ${canToggle ? `<div class="trace-accordion${isOpen ? " is-open" : ""}">
          <div class="trace-accordion-inner">
            ${steps.length || thoughtRow ? `<div class="trace-timeline${isActivelyThinking ? " is-streaming" : ""}">${stepRows}${thoughtRow}</div>` : ""}
            ${sourcesStrip}
          </div>
        </div>` : ""}
      </div>
    `;
  }

  function renderTurnElement(turn, animate = true) {
    const el = document.createElement("article");
    el.className = "report-turn" + (animate ? " turn-enter" : "");
    if (animate) {
      el.addEventListener("animationend", () => el.classList.remove("turn-enter"), { once: true });
    }
    el.id = `turn-${turn.id}`;
    el.dataset.turnId = turn.id;
    updateTurnElement(el, turn);
    return el;
  }

  function updateTurnElement(el, turn) {
    const cits = turn.citations || [];
    const freshSources = cits.length > 0 && !turn._shownSources;
    if (cits.length > 0) turn._shownSources = true;

    const hasExternalWeb = cits.some((c) => c.tipo === "prensa" || c.tipo === "web");
    const chipWord = hasExternalWeb
      ? `consultada${cits.length === 1 ? "" : "s"}`
      : `oficial${cits.length === 1 ? "" : "es"}`;
    const progressHTML = renderProgressHTML(turn);
    const metaChip = !progressHTML && !turn.streaming && cits.length
      ? `<div class="turn-meta-row">
          <button type="button" class="sources-chip-btn${freshSources ? " is-fresh" : ""}" data-open-all-cits="${esc(turn.id)}">
            <span class="sources-dot" aria-hidden="true"></span>
            <span>${cits.length} fuente${cits.length === 1 ? "" : "s"} ${chipWord}</span>
            <span class="sources-chevron" aria-hidden="true">›</span>
          </button>
        </div>`
      : "";

    const hasRunningSteps = (turn.steps || []).some((s) => s.status === "running");
    const showPreparing = turn.streaming && !turn.answer && (turn.steps || []).length > 0 && !hasRunningSteps;
    const rendered = turn.answer
      ? renderMarkdown(turn.answer, turn.id, cits)
      : showPreparing
      ? `<div class="prose-preparing" aria-hidden="true"><span class="skeleton-line"></span><span class="skeleton-line short"></span></div>`
      : "";

    // Opción A: deep legal/technical analysis only as a quiet post-answer action
    const altMode = turn.mode === "detallado" ? "simple" : "detallado";
    const altLabel = altMode === "detallado" ? "Profundizar" : "Más simple";

    const fbBar = turn.feedbackOpen
      ? `<div class="feedback-chips">
          <span style="color:var(--ink-muted);font-weight:500;">${turn.feedbackOpen === "up" ? "¿Qué te sirvió?" : "¿Qué mejorarías?"}</span>
          ${(turn.feedbackOpen === "up" ? ["Buenas fuentes", "Muy claro", "Cifras exactas"] : ["Fuente incorrecta", "Incompleto", "Muy largo", "Confuso"])
            .map((lbl) => `<button type="button" class="fb-chip ${turn.feedbackReason === lbl ? "is-selected" : ""}" data-fb-reason="${esc(lbl)}">${esc(lbl)}</button>`)
            .join("")}
        </div>`
      : "";

    const isDoneWithAnswer = !turn.streaming && Boolean(turn.answer);
    const freshActions = isDoneWithAnswer && !turn._shownActions;
    if (isDoneWithAnswer) turn._shownActions = true;

    const watchTopic = extractTopicFromQuestion(turn.question);
    const watched = isTopicWatched(watchTopic);
    const canNativeShare = typeof navigator.share === "function";
    const ttsIconSVG = turn._ttsLoading
      ? `<span class="trace-orb" aria-hidden="true"></span>`
      : turn._ttsPlaying
      ? `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="3" width="2.8" height="10" rx="0.8"/><rect x="9.2" y="3" width="2.8" height="10" rx="0.8"/></svg>`
      : `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 6.2H5l3.3-2.7v9L5 9.8H2.5V6.2Z"/><path d="M10.7 5.7a3.2 3.2 0 0 1 0 4.6M12.6 4a5.6 5.6 0 0 1 0 8"/></svg>`;
    const ttsTip = turn._ttsLoading ? "Preparando audio…" : (turn._ttsPlaying ? "Pausar audio" : "Escuchar respuesta");
    const rewriteTip = altMode === "detallado" ? "Ver en detalle" : "Explicar más simple";
    const rewriteSVG = altMode === "detallado"
      ? `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 5.2 8 2.5l5.5 2.7L8 7.9 2.5 5.2Z"/><path d="m2.5 8.2 5.5 2.7 5.5-2.7"/><path d="m2.5 11.2 5.5 2.7 5.5-2.7"/></svg>`
      : `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 4.5h10M3 8h7M3 11.5h4.5"/></svg>`;
    const watchTip = watched ? "Siguiendo tema (tocar para quitar)" : "Seguir tema";
    const audioPlayerHTML = isDoneWithAnswer ? renderAudioPlayerHTML(turn) : "";
    const actionsHTML = isDoneWithAnswer
      ? `${audioPlayerHTML}<div class="answer-actions is-icon-bar${freshActions ? " is-fresh" : ""}">
          <div class="action-group">
            <button type="button" class="action-btn action-icon-btn${turn._ttsPlaying || turn._ttsLoading ? " is-active" : ""}" data-tts-turn="${esc(turn.id)}" aria-label="${ttsTip}" data-tip="${ttsTip}">
              ${ttsIconSVG}
            </button>
            <button type="button" class="action-btn action-icon-btn" data-copy-turn="${esc(turn.id)}" aria-label="Copiar respuesta" data-tip="Copiar respuesta">
              <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8.5" rx="1.6"/><path d="M3.5 10.5v-7A1.5 1.5 0 0 1 5 2h6"/></svg>
            </button>
            <div class="share-wrap">
              <button type="button" class="action-btn action-icon-btn" data-share-turn="${esc(turn.id)}" aria-haspopup="menu" aria-expanded="false" aria-label="Compartir o guardar PDF" data-tip="Compartir o guardar PDF">
                <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.5v7.5M5.2 5.3 8 2.5l2.8 2.8"/><path d="M3 9.5v3A1.5 1.5 0 0 0 4.5 14h7a1.5 1.5 0 0 0 1.5-1.5v-3"/></svg>
              </button>
              <div class="share-popover" data-share-popover="${esc(turn.id)}" role="menu" hidden>
                <button type="button" class="share-option" data-share-wa="${esc(turn.id)}" role="menuitem">
                  <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M16.5 9.7a6.5 6.5 0 0 1-9.6 5.7L3.5 16.5l1.1-3.3A6.5 6.5 0 1 1 16.5 9.7Z" />
                  </svg>
                  <span>Enviar por WhatsApp</span>
                </button>
                <button type="button" class="share-option" data-share-copy="${esc(turn.id)}" role="menuitem">
                  <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <rect x="6.5" y="6.5" width="9" height="10" rx="1.8" />
                    <path d="M4.5 12.5v-8A1.5 1.5 0 0 1 6 3h7" />
                  </svg>
                  <span>Copiar para WhatsApp</span>
                </button>
                <button type="button" class="share-option" data-print-turn="${esc(turn.id)}" role="menuitem">
                  <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M6 7V3.5h8V7M6 14H4a1.5 1.5 0 0 1-1.5-1.5v-4A1.5 1.5 0 0 1 4 7h12a1.5 1.5 0 0 1 1.5 1.5v4A1.5 1.5 0 0 1 16 14h-2" />
                    <rect x="6" y="11.5" width="8" height="5" rx="0.8" />
                  </svg>
                  <span>Imprimir / Guardar PDF</span>
                </button>
                ${canNativeShare ? `<button type="button" class="share-option" data-share-native="${esc(turn.id)}" role="menuitem">
                  <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <circle cx="14.5" cy="4.5" r="2" /><circle cx="5.5" cy="10" r="2" /><circle cx="14.5" cy="15.5" r="2" />
                    <path d="m7.3 9 5.4-3.4M7.3 11l5.4 3.4" />
                  </svg>
                  <span>Más opciones…</span>
                </button>` : ""}
              </div>
            </div>
            <button type="button" class="action-btn action-icon-btn" data-export-turn="${esc(turn.id)}" aria-label="Descargar texto" data-tip="Descargar texto">
              <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.5v7.5M5.2 7.2 8 10l2.8-2.8"/><path d="M3 11v1.5A1.5 1.5 0 0 0 4.5 14h7a1.5 1.5 0 0 0 1.5-1.5V11"/></svg>
            </button>
            ${turn.depthUsed === "rapido"
              ? `<button type="button" class="action-btn action-icon-btn action-btn-accent" data-deep-turn="${esc(turn.id)}" aria-label="Investigar a fondo" data-tip="Investigar a fondo"><svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="7" cy="7" r="4.25"/><path d="m10.2 10.2 3.3 3.3M7 5.2v3.6M5.2 7h3.6"/></svg></button>`
              : `<button type="button" class="action-btn action-icon-btn" data-rewrite-turn="${esc(turn.id)}" data-rewrite-mode="${altMode}" aria-label="${rewriteTip}" data-tip="${rewriteTip}">${rewriteSVG}</button>`}
            <button type="button" class="action-btn action-icon-btn${watched ? " is-active" : ""}" data-watch-turn="${esc(watchTopic)}" aria-label="${watchTip}" data-tip="${watchTip}">
              <svg viewBox="0 0 16 16" width="16" height="16" fill="${watched ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.2 2.5h7.6a.9.9 0 0 1 .9.9v10.3L8 11l-4.7 2.7V3.4a.9.9 0 0 1 .9-.9Z"/></svg>
            </button>
            <button type="button" class="action-btn action-icon-btn" data-regen-turn="${esc(turn.id)}" aria-label="Volver a consultar" data-tip="Volver a consultar">
              <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 8a5 5 0 1 1-1.3-3.35"/><path d="M13 2.8v2.7h-2.7"/></svg>
            </button>
          </div>
          <span class="action-sep" aria-hidden="true"></span>
          <div class="action-group">
            <button type="button" class="action-btn action-icon-btn${turn.feedback === "up" ? " is-active" : ""}" data-fb="up" aria-label="Respuesta útil" data-tip="Respuesta útil">
              <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.2 7.2V13.5H3.1a.9.9 0 0 1-.9-.9V8.1a.9.9 0 0 1 .9-.9h2.1Zm0 0 2.5-4.4a1.1 1.1 0 0 1 2 .55v2.35h2.6a1.15 1.15 0 0 1 1.13 1.38l-.8 4.4A1.5 1.5 0 0 1 11.25 13.5H5.2"/></svg>
            </button>
            <button type="button" class="action-btn action-icon-btn${turn.feedback === "down" ? " is-active" : ""}" data-fb="down" aria-label="Se puede mejorar" data-tip="Se puede mejorar">
              <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.2 8.8V2.5H3.1a.9.9 0 0 0-.9.9v4.5a.9.9 0 0 0 .9.9h2.1Zm0 0 2.5 4.4a1.1 1.1 0 0 0 2-.55v-2.35h2.6a1.15 1.15 0 0 0 1.13-1.38l-.8-4.4A1.5 1.5 0 0 0 11.25 2.5H5.2"/></svg>
            </button>
          </div>
        </div>${fbBar}`
      : "";

    const followupsHTML = !turn.streaming && (turn.followups || []).length
      ? `<div class="followups-box${freshActions ? " is-fresh" : ""}">
          <p class="followups-title">Relacionadas</p>
          ${turn.followups.map((fq) => `<button type="button" class="followup-row" data-followup="${esc(fq)}"><span>${esc(fq)}</span><span class="followup-plus">+</span></button>`).join("")}
        </div>`
      : "";

    const widgetsHTML = renderAnswerWidgetsHTML(turn);
    const editBtnHTML = !turn.streaming && !turn._editing
      ? `<button type="button" class="user-edit-btn" data-edit-turn="${esc(turn.id)}" aria-label="Editar pregunta" title="Editar pregunta">
          <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11.6 2.4a1.4 1.4 0 0 1 2 2L5.2 12.8 2 13.6l.8-3.2 8.8-8Z"/></svg>
        </button>`
      : "";
    const userRowHTML = turn._editing
      ? `<div class="user-bubble-row is-editing">
          <div class="user-edit-box">
            <textarea class="user-edit-input" rows="2" maxlength="2000">${esc(turn.question)}</textarea>
            <div class="user-edit-actions">
              <button type="button" class="btn-outline-modern" data-edit-cancel>Cancelar</button>
              <button type="button" class="btn-primary-modern" data-edit-save>Consultar</button>
            </div>
          </div>
        </div>`
      : `<div class="user-bubble-row">${editBtnHTML}<div class="user-bubble">${esc(turn.question)}</div></div>`;

    el.innerHTML = `
      ${userRowHTML}
      ${progressHTML}
      ${metaChip}
      ${widgetsHTML}
      <div class="report-prose">${rendered}${turn.streaming && turn.answer ? `<span class="streaming-cursor"></span>` : ""}</div>
      ${actionsHTML}
      ${followupsHTML}
    `;

    // Edit question inline handlers
    el.querySelector("[data-edit-turn]")?.addEventListener("click", () => {
      turn._editing = true;
      updateTurnElement(el, turn);
      const ta = el.querySelector(".user-edit-input");
      if (ta) {
        ta.focus();
        ta.setSelectionRange(ta.value.length, ta.value.length);
      }
    });
    el.querySelector("[data-edit-cancel]")?.addEventListener("click", () => {
      turn._editing = false;
      updateTurnElement(el, turn);
    });
    el.querySelector("[data-edit-save]")?.addEventListener("click", () => {
      const nextQ = (el.querySelector(".user-edit-input")?.value || "").trim();
      if (!nextQ) return;
      const thread = getActiveThread();
      if (thread) {
        const idx = thread.turns.findIndex((t) => t.id === turn.id);
        if (idx !== -1) {
          thread.turns = thread.turns.slice(0, idx);
          saveThreads();
          renderActiveThread();
        }
      }
      submitQuery(nextQ, turn.mode || "simple", state.depth);
    });

    // KPI widget navigation
    el.querySelectorAll("[data-widget-view]").forEach((btn) =>
      btn.addEventListener("click", () => switchView(btn.dataset.widgetView))
    );

    // Table copy / CSV export
    el.querySelectorAll("[data-copy-table]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        const tbl = btn.closest(".table-block")?.querySelector("table");
        try {
          await navigator.clipboard.writeText(tableToDelimited(tbl, "\t"));
          toast("Tabla copiada para planilla");
        } catch {
          toast("No se pudo copiar");
        }
      })
    );
    el.querySelectorAll("[data-csv-table]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const tbl = btn.closest(".table-block")?.querySelector("table");
        downloadTableCsv(tbl);
      })
    );

    // Audio player controls
    el.querySelector("[data-tts-turn]")?.addEventListener("click", () => toggleTurnAudio(el, turn));
    el.querySelector("[data-tts-play]")?.addEventListener("click", () => toggleTurnAudio(el, turn));
    el.querySelector("[data-tts-seek]")?.addEventListener("input", (e) => {
      if (state.activeAudioTurnId === turn.id && state.activeAudio && turn._ttsDuration > 0) {
        state.activeAudio.currentTime = (Number(e.target.value) / 100) * turn._ttsDuration;
      }
    });
    el.querySelector("[data-tts-speed]")?.addEventListener("click", () => {
      const curRate = Number(turn._ttsRate || 1);
      const nextIdx = (_TTS_SPEEDS.indexOf(curRate) + 1) % _TTS_SPEEDS.length;
      turn._ttsRate = _TTS_SPEEDS[nextIdx];
      if (state.activeAudioTurnId === turn.id && state.activeAudio) {
        state.activeAudio.playbackRate = turn._ttsRate;
      }
      updateTurnElement(el, turn);
    });
    el.querySelector("[data-tts-close]")?.addEventListener("click", () => {
      if (state.activeAudioTurnId === turn.id) stopActiveAudio();
      turn._ttsOpen = false;
      turn._ttsPlaying = false;
      updateTurnElement(el, turn);
    });

    const streamingTimeline = el.querySelector(".trace-timeline.is-streaming");
    if (streamingTimeline && turn.stepsExpanded) {
      streamingTimeline.scrollTop = streamingTimeline.scrollHeight;
    }

    el.querySelectorAll("[data-toggle-steps]").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (turn._autoCloseTimer) {
          clearTimeout(turn._autoCloseTimer);
          turn._autoCloseTimer = null;
        }
        turn.stepsUserToggled = true;
        turn.stepsExpanded = !turn.stepsExpanded;
        btn.classList.toggle("is-open", turn.stepsExpanded);
        btn.setAttribute("aria-expanded", turn.stepsExpanded ? "true" : "false");
        const acc = btn.closest(".trace-block")?.querySelector(".trace-accordion");
        if (acc) acc.classList.toggle("is-open", turn.stepsExpanded);
      })
    );
    el.querySelectorAll("[data-cite-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ctx = btn.classList.contains("inline-cite")
          ? (btn.closest("p, li, td")?.textContent || "").trim()
          : "";
        openInspector(turn.id, Number(btn.dataset.citeIdx), ctx);
      });
      if (btn.classList.contains("inline-cite")) {
        btn.addEventListener("mouseenter", () => showCitePopover(btn));
        btn.addEventListener("mouseleave", hideCitePopover);
      }
    });
    el.querySelectorAll("[data-open-all-cits]").forEach((btn) =>
      btn.addEventListener("click", () => openInspector(turn.id, null))
    );
    el.querySelectorAll("[data-followup]").forEach((btn) =>
      btn.addEventListener("click", () => submitQuery(btn.dataset.followup, "simple"))
    );
    el.querySelector("[data-deep-turn]")?.addEventListener("click", () =>
      submitQuery(turn.question, "simple", "fondo")
    );
    el.querySelector("[data-watch-turn]")?.addEventListener("click", (e) => {
      toggleWatchTopic(e.currentTarget.dataset.watchTurn);
      updateTurnElement(el, turn);
    });
    el.querySelector("[data-print-turn]")?.addEventListener("click", () => printTurnReport(el, turn));

    const copyBtn = el.querySelector("[data-copy-turn]");
    if (copyBtn) copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(stripChartFences(turn.answer));
        const origHTML = copyBtn.dataset.origHtml || copyBtn.innerHTML;
        copyBtn.dataset.origHtml = origHTML;
        copyBtn.classList.add("is-copied");
        copyBtn.setAttribute("data-tip", "Copiado");
        copyBtn.setAttribute("aria-label", "Copiado");
        copyBtn.innerHTML = `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3.5 8.5 3 3 6-6.5"/></svg>`;
        if (copyBtn._copyTimer) clearTimeout(copyBtn._copyTimer);
        copyBtn._copyTimer = setTimeout(() => {
          copyBtn.classList.remove("is-copied");
          copyBtn.setAttribute("data-tip", "Copiar respuesta");
          copyBtn.setAttribute("aria-label", "Copiar respuesta");
          copyBtn.innerHTML = origHTML;
        }, 1500);
        toast("Copiado");
      } catch {
        toast("No se pudo copiar");
      }
    });
    const shareBtn = el.querySelector("[data-share-turn]");
    const sharePop = el.querySelector("[data-share-popover]");
    if (shareBtn && sharePop) {
      shareBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        const willOpen = sharePop.hidden;
        closeAllSharePopovers();
        if (willOpen) {
          sharePop.hidden = false;
          shareBtn.setAttribute("aria-expanded", "true");
        }
      });
    }
    el.querySelector("[data-share-wa]")?.addEventListener("click", () => {
      const txt = buildShareSummary(turn);
      closeAllSharePopovers();
      window.open(`https://wa.me/?text=${encodeURIComponent(txt)}`, "_blank", "noopener,noreferrer");
    });
    el.querySelector("[data-share-copy]")?.addEventListener("click", async () => {
      const txt = buildShareSummary(turn);
      closeAllSharePopovers();
      try { await navigator.clipboard.writeText(txt); toast("Resumen listo para compartir"); }
      catch { toast("No se pudo copiar"); }
    });
    el.querySelector("[data-share-native]")?.addEventListener("click", async () => {
      const txt = buildShareSummary(turn);
      closeAllSharePopovers();
      try { await navigator.share({ title: "Uruguay Claro", text: txt }); } catch {}
    });

    const expBtn = el.querySelector("[data-export-turn]");
    if (expBtn) expBtn.addEventListener("click", () => downloadText(turn.question, [turn]));
    const rwBtn = el.querySelector("[data-rewrite-turn]");
    if (rwBtn) rwBtn.addEventListener("click", () => submitQuery(turn.question, rwBtn.dataset.rewriteMode));
    const rgBtn = el.querySelector("[data-regen-turn]");
    if (rgBtn) rgBtn.addEventListener("click", () => submitQuery(turn.question, turn.mode || "simple"));

    el.querySelectorAll("[data-fb]").forEach((btn) => btn.addEventListener("click", () => {
      turn.feedback = btn.dataset.fb;
      turn.feedbackOpen = btn.dataset.fb;
      saveThreads();
      updateTurnElement(el, turn);
    }));
    el.querySelectorAll("[data-fb-reason]").forEach((btn) => btn.addEventListener("click", () => {
      turn.feedbackReason = btn.dataset.fbReason;
      turn.feedbackOpen = null;
      saveThreads();
      updateTurnElement(el, turn);
      toast("Gracias por tu comentario");
    }));
  }

  function closeAllSharePopovers() {
    $$(".share-popover").forEach((p) => { p.hidden = true; });
    $$("[data-share-turn]").forEach((b) => b.setAttribute("aria-expanded", "false"));
  }

  function buildShareSummary(turn) {
    let clean = stripChartFences(turn.answer || "");
    clean = clean
      .replace(/^#{1,4}\s+/gm, "")
      .replace(/\*\*([^*]+)\*\*/g, "*$1*")
      .replace(/\[\d+\]/g, "")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    if (clean.length > 650) {
      const cut = clean.slice(0, 650);
      const lastBreak = Math.max(cut.lastIndexOf("\n"), cut.lastIndexOf(". "));
      clean = (lastBreak > 220 ? cut.slice(0, lastBreak + 1) : cut).trim() + "…";
    }
    const parts = [`*${turn.question}*`, "", clean];
    const topCits = (turn.citations || []).filter((c) => safeUrl(c.url) !== "#").slice(0, 3);
    if (topCits.length) {
      parts.push("", "Fuentes oficiales:");
      topCits.forEach((c) => parts.push(`• ${c.titulo}: ${c.url}`));
    }
    parts.push("", "— Uruguay Claro");
    return parts.join("\n");
  }

  function downloadText(title, turns) {
    const parts = [`${title}\n`];
    turns.forEach((t) => {
      parts.push(`${t.question}\n\n${stripChartFences(t.answer)}\n`);
      if ((t.citations || []).length) {
        parts.push("Fuentes oficiales:");
        t.citations.forEach((c) => parts.push(`- [${c.idx}] ${c.titulo} — ${c.url}`));
        parts.push("");
      }
    });
    const blob = new Blob([parts.join("\n")], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "uruguay-claro-consulta.txt";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  function renderActiveThread() {
    const thread = getActiveThread();
    if (!thread) { placeComposer(false); return; }
    placeComposer(true);
    const stream = $("#thread-stream");
    stream.innerHTML = "";
    thread.turns.forEach((turn) => {
      turn._shownSources = true;
      turn._shownActions = true;
      stream.appendChild(renderTurnElement(turn, false));
    });
  }

  /* ==================== ASYNC JOB POLLING ==================== */
  function stopStreaming() {
    if (state.activeJobId) {
      const jid = state.activeJobId;
      state.activeJobId = null;
      fetch(`/api/chat/jobs/${encodeURIComponent(jid)}/cancel`, { method: "POST" }).catch(() => {});
    }
    if (state.abortController) { state.abortController.abort(); state.abortController = null; }
    state.isStreaming = false;
    $("#btn-submit").classList.remove("is-streaming");
    $("#btn-submit").setAttribute("aria-label", "Enviar consulta");
    updateSubmitState();
  }

  function _sleepAbortable(ms, signal) {
    return new Promise((resolve) => {
      if (signal.aborted) { resolve(); return; }
      const tid = setTimeout(() => { signal.removeEventListener("abort", onAbort); resolve(); }, ms);
      function onAbort() { clearTimeout(tid); resolve(); }
      signal.addEventListener("abort", onAbort, { once: true });
    });
  }

  async function submitQuery(rawText, requestedMode = "simple", requestedDepth = null) {
    const question = (rawText || "").trim();
    if (!question || state.isStreaming) return;
    const mode = requestedMode === "detallado" ? "detallado" : "simple";
    const effectiveDepth = requestedDepth || state.depth || "auto";
    closeScopeMenu();

    let thread = getActiveThread();
    if (!thread) {
      thread = {
        id: `t_${Date.now()}`,
        title: question.length > 52 ? question.slice(0, 52) + "…" : question,
        createdAt: Date.now(),
        turns: [],
      };
      state.threads.unshift(thread);
      state.activeThreadId = thread.id;
      renderHistory();
    }

    const historyPayload = thread.turns.slice(-4).flatMap((t) => [
      { role: "user", content: t.question },
      { role: "assistant", content: t.answer },
    ]);

    const turn = {
      id: `q_${Date.now()}`,
      question,
      mode,
      scope: state.scope,
      depthUsed: effectiveDepth === "fondo" ? "fondo" : effectiveDepth === "rapido" ? "rapido" : "",
      answer: "",
      citations: [],
      steps: [],
      roundNotes: [],
      widgets: [],
      followups: [],
      statusText: "Analizando tu pregunta y planificando búsqueda…",
      phaseText: "Analizando tu pregunta y planificando búsqueda…",
      startedAt: Date.now(),
      streaming: true,
      stepsExpanded: true,
      stepsUserToggled: false,
      _autoCloseTimer: null,
      _seenStepIds: {},
      elapsed_ms: 0,
    };
    thread.turns.push(turn);
    placeComposer(true);
    $("#prompt-input").value = "";
    autoResizeTextarea();

    const turnEl = renderTurnElement(turn);
    $("#thread-stream").appendChild(turnEl);
    const scroller = $("#assistant-scroll");
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" });

    state.isStreaming = true;
    const ac = new AbortController();
    state.abortController = ac;
    $("#btn-submit").classList.add("is-streaming");
    $("#btn-submit").setAttribute("aria-label", "Detener respuesta");
    updateSubmitState();

    const traceTimerId = setInterval(() => {
      if (!turn.streaming || turn.answer) return;
      const tEl = turnEl.querySelector("[data-trace-timer]");
      if (tEl && turn.startedAt) {
        tEl.textContent = fmtTraceDuration(Date.now() - turn.startedAt) || "0s";
      }
    }, 1000);

    const scheduleAutoClose = () => {
      if (turn.stepsUserToggled || !turn.stepsExpanded || turn._autoCloseTimer) return;
      turn._autoCloseTimer = setTimeout(() => {
        turn._autoCloseTimer = null;
        if (turn.stepsUserToggled || !turn.stepsExpanded) return;
        turn.stepsExpanded = false;
        const hdr = turnEl.querySelector("[data-toggle-steps]");
        if (hdr) {
          hdr.classList.remove("is-open");
          hdr.setAttribute("aria-expanded", "false");
        }
        const acc = turnEl.querySelector(".trace-accordion");
        if (acc) acc.classList.remove("is-open");
        saveThreads();
      }, 850);
    };

    let rafPending = false;
    const scheduleRender = () => {
      if (rafPending) return;
      rafPending = true;
      requestAnimationFrame(() => { rafPending = false; updateTurnElement(turnEl, turn); });
    };

    try {
      const startResp = await fetch("/api/chat/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, history: historyPayload, mode, scope: state.scope, depth: effectiveDepth }),
        signal: ac.signal,
      });
      if (!startResp.ok) throw new Error(`Error ${startResp.status}`);
      const startData = await startResp.json();
      const jobId = startData.job_id;
      if (!jobId) throw new Error("No se pudo iniciar la consulta.");
      state.activeJobId = jobId;

      let cursor = 0;
      let pollErrors = 0;
      let finished = false;

      while (state.isStreaming && !ac.signal.aborted && !finished) {
        let data;
        try {
          const pollResp = await fetch(`/api/chat/jobs/${encodeURIComponent(jobId)}?cursor=${cursor}`, {
            cache: "no-store",
            signal: ac.signal,
          });
          if (!pollResp.ok) throw new Error(`Error ${pollResp.status}`);
          data = await pollResp.json();
          pollErrors = 0;
        } catch (pollErr) {
          if (pollErr.name === "AbortError" || ac.signal.aborted) throw pollErr;
          pollErrors += 1;
          if (pollErrors >= 3) throw pollErr;
          await _sleepAbortable(500, ac.signal);
          continue;
        }

        const events = data.events || [];
        for (const ev of events) {
          if (ev.type === "phase") {
            turn.phaseText = ev.text || turn.phaseText;
            turn.statusText = ev.text || turn.statusText;
            scheduleRender();
          } else if (ev.type === "status") {
            turn.statusText = ev.text;
            if (!turn.phaseText) turn.phaseText = ev.text;
            scheduleRender();
          } else if (ev.type === "round_note") {
            const rnRound = Number(ev.round || 0);
            const rnText = String(ev.text || "").trim();
            if (rnRound > 0 && rnText) {
              const rIdx = turn.roundNotes.findIndex((r) => Number(r.round) === rnRound);
              if (rIdx !== -1) turn.roundNotes[rIdx] = { round: rnRound, text: rnText };
              else turn.roundNotes.push({ round: rnRound, text: rnText });
              turn.phaseText = rnText;
              turn.statusText = rnText;
              scheduleRender();
            }
          } else if (ev.type === "step_start") {
            turn.steps.push(ev.step);
            turn.statusText = ev.step.label;
            scheduleRender();
          } else if (ev.type === "step_done") {
            const idx = turn.steps.findIndex((s) => s.id === ev.step.id);
            if (idx !== -1) turn.steps[idx] = ev.step; else turn.steps.push(ev.step);
            scheduleRender();
          } else if (ev.type === "citations") {
            turn.citations = ev.citations || [];
            scheduleRender();
          } else if (ev.type === "widgets") {
            turn.widgets = Array.isArray(ev.widgets) ? ev.widgets : [];
            scheduleRender();
          } else if (ev.type === "delta") {
            if (!turn.answer && !turn.stepsUserToggled) {
              scheduleAutoClose();
            }
            turn.answer += ev.content || "";
            scheduleRender();
          } else if (ev.type === "done") {
            turn.answer = ev.answer || turn.answer;
            turn.citations = ev.citations || turn.citations;
            turn.steps = ev.steps || turn.steps;
            if (Array.isArray(ev.round_notes)) turn.roundNotes = ev.round_notes;
            if (Array.isArray(ev.widgets)) turn.widgets = ev.widgets;
            if (ev.depth_used) turn.depthUsed = ev.depth_used;
            turn.followups = ev.followups || [];
            turn.elapsed_ms = ev.elapsed_ms || (Date.now() - turn.startedAt);
            turn.streaming = false;
            finished = true;
            if (!turn.stepsUserToggled) {
              scheduleAutoClose();
            }
          } else if (ev.type === "error") throw new Error(ev.detail || "No se pudo completar la consulta.");
        }

        cursor = Number(data.next_cursor ?? cursor + events.length);
        if (data.done || data.cancelled) {
          finished = true;
          break;
        }
        await _sleepAbortable(220, ac.signal);
      }

      if (finished) state.activeJobId = null;
    } catch (err) {
      if (err.name === "AbortError" || !state.isStreaming) {
        if (turn._autoCloseTimer) {
          clearTimeout(turn._autoCloseTimer);
          turn._autoCloseTimer = null;
        }
        turn.answer = turn.answer || "_Consulta detenida._";
      } else if (!turn.answer) {
        turn.answer = `No se pudo completar la consulta. Probá nuevamente en unos segundos.`;
      }
    } finally {
      clearInterval(traceTimerId);
      if (!turn.elapsed_ms && turn.startedAt) {
        turn.elapsed_ms = Date.now() - turn.startedAt;
      }
      turn.streaming = false;
      state.activeJobId = null;
      stopStreaming();
      updateTurnElement(turnEl, turn);
      saveThreads();
      renderHistory();
    }
  }

  /* ==================== EXPLORER: LEYES ==================== */
  async function loadNormas() {
    const list = $("#laws-list");
    list.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch("/api/normas");
      const data = await res.json();
      state.normas = data.normas || [];
      $("#normas-count-pill").textContent = String(state.normas.length);
      renderNormasList($("#laws-filter-input").value || "");
      if (isDesktop() && !state.activeNormaId && state.normas.length) selectNorma(state.normas[0].id);
    } catch {
      list.innerHTML = `<p class="surface-muted">No se pudieron cargar las normas.</p>`;
    }
  }

  function renderNormasList(filter) {
    const q = filter.trim().toLowerCase();
    const list = $("#laws-list");
    list.innerHTML = "";
    state.normas
      .filter((n) => !q || n.nombre_norma.toLowerCase().includes(q) || String(n.nro_norma).includes(q) || n.tipo_norma.toLowerCase().includes(q))
      .forEach((n) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "law-item-btn" + (n.id === state.activeNormaId ? " is-active" : "");
        const code = n.tipo === "constitucion" ? "Constitución" : `${n.tipo_norma} N° ${n.nro_norma}/${n.anio_norma}`;
        btn.innerHTML = `
          <span class="law-item-title">${esc(code)}</span>
          <span class="law-item-sub">${esc(n.nombre_norma)} · ${fmtInt(n.articulos_count)} arts.</span>
        `;
        btn.addEventListener("click", () => selectNorma(n.id));
        list.appendChild(btn);
      });
  }

  async function selectNorma(id, query = "") {
    state.activeNormaId = id;
    $(".laws-split")?.classList.add("has-selected");
    renderNormasList($("#laws-filter-input").value || "");
    $("#reader-placeholder").hidden = true;
    $("#reader-active").hidden = false;
    $("#articles-stack").innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/normas/detalle?id=${encodeURIComponent(id)}&q=${encodeURIComponent(query)}&limit=120`);
      const d = await res.json();
      const n = d.norma;
      const code = n.tipo === "constitucion" ? "Constitución de la República" : `${n.tipo_norma} N° ${n.nro_norma}/${n.anio_norma}`;
      $("#reader-meta").textContent = `${code} · ${fmtInt(n.articulos_count)} artículos · ${n.fecha_publicacion || "s/f"}`;
      $("#reader-heading").textContent = n.nombre_norma;
      $("#reader-external").href = safeUrl(n.url_oficial);
      const stack = $("#articles-stack");
      const arts = d.articulos || [];
      if (!arts.length) {
        stack.innerHTML = `<p class="surface-muted">Sin coincidencias para "${esc(query)}".</p>`;
        return;
      }
      stack.innerHTML = "";
      arts.forEach((a) => {
        const card = document.createElement("article");
        card.className = "article-card";
        card.innerHTML = `
          ${a.titulos_articulo ? `<div class="mono-meta">${esc(a.titulos_articulo)}</div>` : ""}
          <div class="article-head">
            <h3 class="article-title" style="margin:0;">${esc(a.titulo_articulo || `Artículo ${a.nro_articulo}`)}</h3>
            <div style="display:flex;gap:12px;align-items:center;flex-shrink:0;">
              <button type="button" class="btn-text-accent btn-explain-art">Explicar →</button>
              <a href="${esc(safeUrl(a.url_articulo))}" target="_blank" rel="noopener noreferrer" style="font-size:12.5px;font-weight:500;">IMPO ↗</a>
            </div>
          </div>
          <p class="article-text">${esc(a.texto_articulo)}</p>
          ${a.notas_articulo ? `<div class="vigencia-note"><strong>Vigencia y modificaciones:</strong> ${esc(a.notas_articulo)}</div>` : ""}
        `;
        card.querySelector(".btn-explain-art").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro qué dice el ${a.titulo_articulo || "Artículo " + a.nro_articulo} de ${code} (${n.nombre_norma}) y cómo aplica en la práctica.`, "leyes");
        });
        stack.appendChild(card);
      });
    } catch {
      $("#articles-stack").innerHTML = `<p class="surface-muted">No se pudieron cargar los artículos.</p>`;
    }
  }

  async function runGlobalLawsSearch(rawQuery) {
    const q = (rawQuery || "").trim();
    const box = $("#global-laws-results");
    if (q.length < 2) { box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/normas/buscar?q=${encodeURIComponent(q)}&limit=18`);
      const d = await res.json();
      const hits = d.articulos || [];
      if (!hits.length) {
        box.innerHTML = `<div class="global-results-head"><span>Sin coincidencias para "<strong>${esc(q)}</strong>".</span><button type="button" class="btn-text-modern" id="btn-close-global-laws">Cerrar</button></div>`;
        $("#btn-close-global-laws").addEventListener("click", () => { box.hidden = true; });
        return;
      }
      box.innerHTML = `<div class="global-results-head"><span><strong>${hits.length}</strong> artículo${hits.length === 1 ? "" : "s"} encontrados</span><button type="button" class="btn-text-modern" id="btn-close-global-laws">Cerrar ×</button></div><div class="global-results-list" id="global-results-list"></div>`;
      $("#btn-close-global-laws").addEventListener("click", () => { box.hidden = true; });
      const list = $("#global-results-list");
      hits.forEach((h) => {
        const code = h.tipo_norma.toUpperCase().startsWith("CONSTITUC") ? "Constitución" : `${h.tipo_norma} N° ${h.nro_norma}/${h.anio_norma}`;
        const card = document.createElement("article");
        card.className = "global-hit-card";
        card.innerHTML = `
          <div class="mono-meta">${esc(code)} · ${esc(h.titulo_articulo || "Art. " + h.nro_articulo)}</div>
          <p class="article-text" style="margin-bottom:8px;">${esc((h.texto_articulo || "").slice(0, 280))}</p>
          <div style="display:flex;gap:14px;align-items:center;font-size:13px;">
            <button type="button" class="btn-text-accent btn-open-norm">Ver norma</button>
            <button type="button" class="btn-text-accent btn-explain-hit">Explicar →</button>
            <a href="${esc(safeUrl(h.url_articulo))}" target="_blank" rel="noopener noreferrer">IMPO ↗</a>
          </div>
        `;
        card.querySelector(".btn-open-norm").addEventListener("click", () => {
          $("#reader-search-input").value = q;
          selectNorma(h.norma_id, q);
        });
        card.querySelector(".btn-explain-hit").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro qué dice el ${h.titulo_articulo || "Artículo " + h.nro_articulo} de ${code} (${h.nombre_norma}) respecto a "${q}".`, "leyes");
        });
        list.appendChild(card);
      });
    } catch {
      box.innerHTML = `<p class="surface-muted">Error al buscar en las normas.</p>`;
    }
  }

  /* ==================== EXPLORER: PRESUPUESTO ==================== */
  function renderBudgetEvolution(totales, activeYr) {
    const strip = $("#budget-evolution-strip");
    if (!strip) return;
    const base = Number((totales || {})["2026"] || 0);
    strip.innerHTML = [2026, 2027, 2028, 2029]
      .map((yr) => {
        const val = Number((totales || {})[String(yr)] || 0);
        const deltaPct = base && yr !== 2026 ? ((val - base) / base) * 100 : 0;
        const deltaTxt = yr === 2026 ? "Año base" : `${deltaPct >= 0 ? "+" : ""}${deltaPct.toFixed(2).replace(".", ",")}% vs. 2026`;
        return `<button type="button" class="evo-col ${yr === activeYr ? "is-active" : ""}" data-evo-year="${yr}"><div class="evo-year">${yr}</div><div class="evo-val">${esc(fmtUyuShort(val))}</div><div class="evo-delta">${esc(deltaTxt)}</div></button>`;
      })
      .join("");
    strip.querySelectorAll("[data-evo-year]").forEach((btn) => btn.addEventListener("click", () => loadBudgetSummary(Number(btn.dataset.evoYear))));
  }

  function renderBars(sel, items, clickable = false) {
    const el = $(sel);
    if (!items || !items.length) { el.innerHTML = `<p class="surface-muted">Sin datos.</p>`; return; }
    const max = Math.max(...items.map((x) => Number(x.monto_uyu || 0)), 1);
    el.innerHTML = items.slice(0, 8).map((it) => {
      const w = Math.max(2, (Number(it.monto_uyu || 0) / max) * 100);
      return `<div class="bar-row" ${clickable ? `role="button" tabindex="0" data-filter-grupo="${esc(it.grupo)}"` : ""}><div class="bar-meta"><span class="bar-name">${esc(it.grupo)}</span><span class="bar-amount">${esc(fmtUyuShort(it.monto_uyu))} · ${it.porcentaje_total}%</span></div><div class="bar-track"><div class="bar-fill" style="width:${w.toFixed(1)}%"></div></div></div>`;
    }).join("");
    if (clickable) {
      el.querySelectorAll("[data-filter-grupo]").forEach((row) => {
        const go = () => {
          $("#budget-search-input").value = row.dataset.filterGrupo;
          runBudgetSearch(row.dataset.filterGrupo);
          $("#budget-search-results").scrollIntoView({ behavior: "smooth", block: "nearest" });
        };
        row.addEventListener("click", go);
        row.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      });
    }
  }

  async function loadBudgetSummary(yr) {
    state.budgetYear = yr;
    $$(".year-seg").forEach((b) => b.classList.toggle("is-active", Number(b.dataset.year) === yr));
    $("#kpi-total-label").textContent = `Gasto total ${yr}`;
    try {
      const res = await fetch(`/api/presupuesto/resumen?anio=${yr}`);
      const d = await res.json();
      state.budgetLoaded = true;
      if (yr === 2026) state.budgetData2026 = d;
      const tot = Number((d.totales_gastos || {})[String(yr)] || 0);
      $("#kpi-total-gasto").textContent = fmtUyuShort(tot);
      $("#kpi-total-recursos").textContent = fmtUyuShort(d.total_recursos_anio || 0);
      const edu = (d.areas || []).find((a) => a.grupo.toUpperCase().includes("EDUCAC"));
      const sal = (d.areas || []).find((a) => a.grupo.toUpperCase().includes("SALUD"));
      const sum = Number(edu?.monto_uyu || 0) + Number(sal?.monto_uyu || 0);
      $("#kpi-edu-salud").textContent = tot ? `${((sum / tot) * 100).toFixed(1)}%` : "—";
      $("#kpi-edu-salud-sub").textContent = fmtUyuShort(sum);
      const pr = d.puestos_resumen || {};
      $("#kpi-puestos").textContent = fmtInt(pr.total_puestos || 0);
      $("#kpi-puestos-sub").textContent = `${fmtInt(pr.ocupados || 0)} ocupados`;

      renderBudgetEvolution(d.totales_gastos || {}, yr);
      renderBars("#chart-areas", (d.areas || []).slice(0, 12), true);
      renderBars("#chart-instituciones", d.instituciones || [], true);
      renderBars("#chart-tipos", d.tipos_gasto || [], false);
      renderBars("#chart-recursos", d.recursos_clases || [], false);
    } catch {
      $("#kpi-total-gasto").textContent = "—";
    }
  }

  async function runBudgetSearch(q) {
    const out = $("#budget-search-results");
    out.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/presupuesto/buscar?q=${encodeURIComponent(q)}&anio=${state.budgetYear}`);
      const d = await res.json();
      const items = d.gastos?.items || [];
      const puestos = d.puestos?.items || [];
      if (!items.length && !puestos.length) {
        out.innerHTML = `<p class="surface-muted">Sin resultados para "${esc(q)}".</p>`;
        return;
      }
      let html = "";
      if (items.length) {
        html += `<h3 class="surface-title" style="margin-bottom:8px;">Programas (${d.anio}) — ${esc(fmtUyuShort(d.gastos.total_filtrado_uyu))}</h3>
        <div class="table-scroll"><table class="result-table"><thead><tr><th>Programa</th><th style="text-align:right;">Monto</th><th style="text-align:right;">%</th><th></th></tr></thead><tbody>
        ${items.map((it) => `<tr><td>${esc(it.grupo)}</td><td style="text-align:right;">${esc(fmtUyuShort(it.monto_uyu))}</td><td style="text-align:right;">${it.porcentaje_total}%</td><td style="text-align:right;"><button type="button" class="btn-text-accent btn-b-ask" data-prog="${esc(it.grupo)}">Explicar</button></td></tr>`).join("")}</tbody></table></div>`;
      }
      if (puestos.length) {
        html += `<h3 class="surface-title" style="margin:14px 0 8px;">Puestos 2025 — ${fmtInt(d.puestos.resumen.ocupados)} ocupados, ${fmtInt(d.puestos.resumen.vacantes)} vacantes</h3>
        <div class="table-scroll"><table class="result-table"><thead><tr><th>Institución</th><th style="text-align:right;">Ocup.</th><th style="text-align:right;">Vac.</th><th style="text-align:right;">Mensual</th></tr></thead><tbody>
        ${puestos.slice(0, 8).map((p) => `<tr><td>${esc(p.grupo)}</td><td style="text-align:right;">${fmtInt(p.ocupados)}</td><td style="text-align:right;">${fmtInt(p.vacantes)}</td><td style="text-align:right;">${esc(fmtUyuShort(p.importe_mensual_uyu))}</td></tr>`).join("")}</tbody></table></div>`;
      }
      out.innerHTML = html;
      out.querySelectorAll(".btn-b-ask").forEach((b) =>
        b.addEventListener("click", () =>
          askInNewThread(`Explicame qué incluye el programa presupuestal "${b.dataset.prog}" en ${state.budgetYear} y su evolución 2026–2029.`, "presupuesto")
        )
      );
    } catch {
      out.innerHTML = `<p class="surface-muted">Error al consultar el presupuesto.</p>`;
    }
  }

  /* ==================== EXPLORER: DATOS ABIERTOS ==================== */
  async function runCatalogSearch(q, soloT) {
    $("#catalog-count-text").textContent = "Cargando publicaciones…";
    const grid = $("#catalog-grid");
    grid.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/catalogo/buscar?q=${encodeURIComponent(q)}&transparencia=${soloT ? "true" : "false"}&rows=12`);
      const d = await res.json();
      state.catalogLoaded = true;
      $("#catalog-source-badge").textContent = d.source === "en_vivo" ? "Actualizado" : "Oficial";
      $("#catalog-count-text").textContent = `${fmtInt(d.total || 0)} publicaciones${q ? ` para "${q}"` : ""}`;
      grid.innerHTML = "";
      const list = d.datasets || [];
      if (!list.length) {
        grid.innerHTML = `<div class="surface-card" style="grid-column:1/-1;text-align:center;color:var(--ink-muted);">Sin publicaciones con ese criterio.</div>`;
        return;
      }
      list.forEach((ds) => {
        const card = document.createElement("article");
        card.className = "dataset-card";
        const resources = Array.isArray(ds.resources) ? ds.resources : [];
        const queryable = resources.filter((r) => r.datastore_active || /csv|json|txt/i.test(r.format || ""));
        const defaultRes = queryable.find((r) => r.datastore_active) || queryable[0] || null;
        card.innerHTML = `
          <span class="dataset-org">${esc(ds.organization || "Organismo público")}</span>
          <h3 class="dataset-title">${esc(ds.title)}</h3>
          <p class="dataset-desc">${esc(ds.notes || "Publicación oficial de datos abiertos.")}</p>
          <div class="dataset-foot">
            <span>Act. ${esc(ds.metadata_modified || "s/f")}</span>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
              ${defaultRes ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-ds-data">Ver datos acá</button>` : ""}
              <button type="button" class="btn-text-accent btn-ds-ask">Explicar</button>
              <a href="${esc(safeUrl(ds.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Portal ↗</a>
            </div>
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-ds-ask").addEventListener("click", () =>
          askInNewThread(`Explicame para qué sirve la publicación oficial "${ds.title}" de ${ds.organization || "el Estado uruguayo"} y qué información contiene.`, "catalogo")
        );
        const dataBtn = card.querySelector(".btn-ds-data");
        const preview = card.querySelector(".doc-preview-box");
        if (dataBtn && preview && defaultRes) {
          let activeIdx = queryable.indexOf(defaultRes);
          async function loadResTable(idx, qFilter = "") {
            const target = queryable[idx] || defaultRes;
            preview.hidden = false;
            preview.innerHTML = `<span class="surface-muted">Cargando filas reales desde el registro oficial…</span>`;
            const params = new URLSearchParams({ limit: "20" });
            if (target.datastore_active && target.id) params.set("resource_id", target.id);
            else if (target.url) params.set("url", target.url);
            if (qFilter) params.set("q", qFilter);
            try {
              const resp = await fetch(`/api/catalogo/recurso?${params.toString()}`);
              const rd = await readJsonSafe(resp);
              if (!resp.ok) throw new Error(rd.detail || `HTTP ${resp.status}`);
              const totalNum = rd.es_total_filtrado ? rd.total_coincidencias_filtro : rd.total_registros;
              const totalTxt = totalNum != null ? `${fmtInt(totalNum)} filas${rd.es_total_filtrado ? " (filtradas)" : ""}` : `${(rd.filas || []).length} filas`;
              preview.innerHTML = `
                <div class="doc-preview-toolbar">
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <span class="mono-pill">${esc(totalTxt)}</span>
                    ${queryable.length > 1 ? `<select class="select-modern ds-res-select" style="height:28px;font-size:12px;padding:0 6px;">${queryable.map((r, i) => `<option value="${i}" ${i === idx ? "selected" : ""}>${esc(r.name || r.format || `Archivo ${i + 1}`)}</option>`).join("")}</select>` : ""}
                  </div>
                  <a href="${esc(safeUrl(rd.url_oficial || target.url || ds.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Archivo ↗</a>
                </div>
                <form class="inline-bar ds-table-filter" style="gap:6px;">
                  <input type="search" class="input-modern ds-filter-input" style="height:30px;font-size:12.5px;" value="${esc(qFilter)}" placeholder="Filtrar filas dentro de este archivo…" />
                  <button type="submit" class="btn-outline-modern doc-mini-btn">Filtrar</button>
                </form>
                ${renderInlineTableHTML(rd.campos, rd.filas)}
              `;
              preview.querySelector(".ds-res-select")?.addEventListener("change", (ev) => {
                activeIdx = Number(ev.target.value);
                loadResTable(activeIdx, "");
              });
              preview.querySelector(".ds-table-filter")?.addEventListener("submit", (ev) => {
                ev.preventDefault();
                loadResTable(activeIdx, preview.querySelector(".ds-filter-input").value.trim());
              });
              dataBtn.dataset.loaded = "1";
              dataBtn.textContent = "Ocultar datos";
            } catch (err) {
              preview.innerHTML = `
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                  <p class="surface-muted" style="margin:0;">${esc(friendlyErr(err, "Este archivo no permite vista previa directa."))}</p>
                  <a href="${esc(safeUrl(target.url || ds.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>
                </div>
              `;
              dataBtn.textContent = "Reintentar";
            } finally {
              dataBtn.disabled = false;
            }
          }
          dataBtn.addEventListener("click", () => {
            if (!preview.hidden && dataBtn.dataset.loaded === "1") {
              preview.hidden = true;
              dataBtn.textContent = "Ver datos acá";
              return;
            }
            if (dataBtn.dataset.loaded === "1") {
              preview.hidden = false;
              dataBtn.textContent = "Ocultar datos";
              return;
            }
            dataBtn.disabled = true;
            dataBtn.textContent = "Cargando…";
            loadResTable(activeIdx, "");
          });
        }
        grid.appendChild(card);
      });
    } catch {
      grid.innerHTML = "";
      $("#catalog-count-text").textContent = "No se pudieron cargar las publicaciones.";
    }
  }

  /* ==================== EXPLORER: PARLAMENTO ==================== */
  function renderParlPedidos(items, box) {
    if (!items || !items.length) {
      box.innerHTML = `<p class="surface-muted">Sin pedidos de informes para esa búsqueda.</p>`;
      return;
    }
    box.innerHTML = "";
    items.forEach((p) => {
      const card = document.createElement("article");
      card.className = "parl-item";
      const readBtns = [];
      const extLinks = [];
      if (p.url_oficio) {
        readBtns.push(`<button type="button" class="btn-outline-modern doc-mini-btn btn-ped-oficio">Leer oficio</button>`);
        extLinks.push(`<a href="${esc(safeUrl(p.url_oficio))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Oficio ↗</a>`);
      }
      if (p.url_contestacion) {
        readBtns.push(`<button type="button" class="btn-outline-modern doc-mini-btn btn-ped-contest">Leer contestación</button>`);
        extLinks.push(`<a href="${esc(safeUrl(p.url_contestacion))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Contestación ↗</a>`);
      }
      card.innerHTML = `
        <div class="parl-item-meta">${esc(p.organismo || "Organismo")} · ${esc(p.fecha || "")} · ${esc(p.estado || "En trámite")}</div>
        <div class="parl-item-title">${esc(p.tema || "")}</div>
        <div class="parl-item-meta">${esc(p.autores || "")}</div>
        <div class="parl-item-links">
          ${readBtns.join("")}
          <button type="button" class="btn-text-accent btn-explain-ped">Explicar →</button>
          ${extLinks.join("")}
        </div>
        <div class="doc-preview-box" hidden></div>
      `;
      card.querySelector(".btn-explain-ped").addEventListener("click", () => {
        askInNewThread(`Resumí en lenguaje claro este pedido de informes al ${p.organismo} (${p.fecha}) de ${p.autores}: "${p.tema}".`, "parlamento");
      });
      if (p.url_oficio) {
        attachOfficialDocReader(card, ".btn-ped-oficio", p.url_oficio, `Oficio: ${p.tema || ""}`, "parlamento", { openLabel: "Leer oficio", closeLabel: "Ocultar oficio" });
      }
      if (p.url_contestacion) {
        attachOfficialDocReader(card, ".btn-ped-contest", p.url_contestacion, `Contestación: ${p.tema || ""}`, "parlamento", { openLabel: "Leer contestación", closeLabel: "Ocultar contestación" });
      }
      box.appendChild(card);
    });
  }

  function renderParlDiputados(items, box) {
    if (!items || !items.length) {
      box.innerHTML = `<p class="surface-muted">Sin coincidencias.</p>`;
      return;
    }
    box.innerHTML = items.map((d) => `
      <div class="parl-dip-card">
        <div class="parl-dip-name">${esc(d.nombre)}</div>
        <div class="parl-dip-meta">${esc(d.partido || "")} · ${esc(d.departamento || "")}${d.hoja_votacion ? ` · Lista ${esc(d.hoja_votacion)}` : ""}</div>
      </div>
    `).join("");
  }

  async function runParlProyectos(q) {
    const box = $("#parl-proyectos-list");
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/parlamento/proyectos?q=${encodeURIComponent(q || "")}&limit=8`);
      const d = await res.json();
      const items = d.proyectos || [];
      if (!items.length) {
        box.innerHTML = `<p class="surface-muted">Sin proyectos recientes para "${esc(q)}".</p>`;
        return;
      }
      box.innerHTML = "";
      items.forEach((p) => {
        const card = document.createElement("article");
        card.className = "parl-item";
        card.innerHTML = `
          <div class="parl-item-meta">${esc(p.tipo_proyecto || "Proyecto")} · Asunto N° ${esc(p.asunto_nro || "S/N")} · ${esc(p.fecha_ingreso || "")}</div>
          <div class="parl-item-title">${esc(p.titulo || "")}</div>
          <div class="parl-item-meta">${esc(p.cuerpo || "")}${p.ultima_actuacion ? ` · ${esc(p.ultima_actuacion)}` : ""}</div>
          <div class="parl-item-links">
            ${p.url ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-proy-read">Leer ficha acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-explain-proy">Explicar →</button>
            ${p.url ? `<a href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-explain-proy").addEventListener("click", () => {
          askInNewThread(`Explicame de qué trata el proyecto parlamentario Asunto N° ${p.asunto_nro} ("${p.titulo}") y cuál es su estado actual.`, "parlamento");
        });
        if (p.url) {
          attachOfficialDocReader(card, ".btn-proy-read", p.url, p.titulo || `Asunto ${p.asunto_nro}`, "parlamento", { openLabel: "Leer ficha acá", closeLabel: "Ocultar" });
        }
        box.appendChild(card);
      });
    } catch {
      box.innerHTML = `<p class="surface-muted">No se pudieron consultar los proyectos en este momento.</p>`;
    }
  }

  async function runParlPedidos(q) {
    const box = $("#parl-pedidos-list");
    box.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/parlamento/pedidos?q=${encodeURIComponent(q || "")}&limit=12`);
      const d = await res.json();
      $("#parl-pedidos-meta").textContent = `${fmtInt(d.total_coincidentes)} pedidos encontrados · ${fmtInt(d.contestados)} contestados.`;
      renderParlPedidos(d.items || [], box);
    } catch {
      box.innerHTML = `<p class="surface-muted">Error al buscar pedidos de informes.</p>`;
    }
  }

  async function runParlDiputados(q, partido) {
    const box = $("#parl-diputados-list");
    box.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const params = new URLSearchParams();
      if (q) params.set("q", q);
      if (partido) params.set("partido", partido);
      params.set("limit", "40");
      const res = await fetch(`/api/parlamento/diputados?${params.toString()}`);
      const d = await res.json();
      renderParlDiputados(d.items || [], box);
    } catch {
      box.innerHTML = `<p class="surface-muted">Error al cargar la nómina.</p>`;
    }
  }

  async function loadParlamentoSummary() {
    try {
      const res = await fetch("/api/parlamento/resumen");
      const d = await res.json();
      state.parlamentoLoaded = true;

      const salBox = $("#parl-salary-strip");
      const pols = d.remuneraciones_politicas || [];
      salBox.innerHTML = pols.slice(0, 4).map((it) => `
        <div class="parl-salary-card">
          <div class="parl-salary-role">${esc(it.cargo)} (${fmtInt(it.ocupados)}) · ${esc(it.camara.includes("Senad") ? "Senado" : "Diputados")}</div>
          <div class="parl-salary-total">${esc(fmtUyuExact(it.total_nominal))}</div>
          <div class="parl-salary-sub">Básico ${esc(fmtUyuExact(it.sueldo_basico))} + Rep. ${esc(fmtUyuExact(it.gastos_representacion))}</div>
        </div>
      `).join("");

      $("#parl-comisiones-pill").textContent = `${fmtInt(d.comisiones_vigentes)} comisiones`;
      $("#parl-pedidos-meta").textContent = `${fmtInt(d.pedidos_total)} pedidos · ${fmtInt(d.pedidos_contestados)} contestados.`;
      renderParlPedidos(d.pedidos_recientes || [], $("#parl-pedidos-list"));

      const chips = $("#parl-party-chips");
      const parties = [{ partido: "", label: "Todos" }].concat(
        (d.por_partido || []).slice(0, 8).map((p) => ({ partido: p.partido, label: `${p.partido} (${p.cantidad})` }))
      );
      chips.innerHTML = parties.map((p) => `<button type="button" class="parl-chip ${state.parlPartido === p.partido ? "is-active" : ""}" data-partido="${esc(p.partido)}">${esc(p.label)}</button>`).join("");
      chips.querySelectorAll("[data-partido]").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.parlPartido = btn.dataset.partido || "";
          chips.querySelectorAll(".parl-chip").forEach((b) => b.classList.toggle("is-active", b === btn));
          runParlDiputados($("#parl-diputados-input").value.trim(), state.parlPartido);
        });
      });

      runParlDiputados("", "");
      runParlProyectos("salud");
    } catch {
      $("#parl-salary-strip").innerHTML = `<p class="surface-muted">No se pudo cargar la información del Parlamento.</p>`;
    }
  }

  /* ==================== ESTA SEMANA EN URUGUAY ==================== */
  async function loadSemana(forceRefresh = false) {
    const meta = $("#semana-meta");
    const list = $("#semana-list");
    if (!list) return;
    if (meta) meta.textContent = forceRefresh ? "Actualizando desde el Parlamento…" : "Consultando actividad reciente del Parlamento…";
    list.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/semana${forceRefresh ? "?refresh=1" : ""}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await res.json();
      state.semanaLoaded = true;
      state.semanaData = d;
      const leyes = d.leyes || [];
      const llamados = d.llamados || [];
      const pedidos = d.pedidos || [];
      const concursos = d.concursos || [];
      const doItems = d.diario_oficial?.items || [];
      const compras = d.compras || [];
      $("#semana-count-leyes").textContent = String(leyes.length);
      $("#semana-count-llamados").textContent = String(llamados.length);
      $("#semana-count-pedidos").textContent = String(pedidos.length);
      if ($("#semana-count-concursos")) $("#semana-count-concursos").textContent = String(concursos.length);
      if ($("#semana-count-do")) $("#semana-count-do").textContent = String(doItems.length);
      if ($("#semana-count-compras")) $("#semana-count-compras").textContent = String(compras.length);
      if (meta) {
        const ts = d.actualizado_en ? new Date(d.actualizado_en) : new Date();
        const hora = ts.toLocaleTimeString("es-UY", { hour: "2-digit", minute: "2-digit" });
        const doFecha = d.diario_oficial?.fecha_edicion ? ` · Diario Oficial ${d.diario_oficial.fecha_edicion}` : "";
        const cFecha = d.compras_fecha_max ? ` · Compras hasta ${d.compras_fecha_max}` : "";
        meta.textContent = `Actualizado desde fuentes oficiales${doFecha}${cFecha} · ${hora}`;
      }
      renderSemanaList(state.semanaTab || "leyes");
    } catch {
      if (meta) meta.textContent = "No se pudo cargar la actividad reciente en este momento.";
      list.innerHTML = `<div class="surface-card"><p class="surface-muted" style="margin:0;">Probá actualizar en unos segundos o consultá directamente al asistente.</p></div>`;
    }
  }

  function renderSemanaList(tabName) {
    state.semanaTab = tabName;
    $$("[data-semana-tab]").forEach((b) => {
      const active = b.dataset.semanaTab === tabName;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
      if (active) b.scrollIntoView?.({ inline: "nearest", block: "nearest", behavior: "smooth" });
    });
    const list = $("#semana-list");
    if (!list || !state.semanaData) return;
    const items = tabName === "diario_oficial"
      ? (state.semanaData.diario_oficial?.items || [])
      : (state.semanaData[tabName] || []);
    if (!items.length) {
      list.innerHTML = `<div class="surface-card"><p class="surface-muted" style="margin:0;">Sin publicaciones recientes en esta categoría.</p></div>`;
      return;
    }
    list.innerHTML = "";
    items.forEach((it) => {
      const card = document.createElement("article");
      card.className = "semana-card";
      if (tabName === "leyes") {
        const nro = it.nro_ley || "";
        const fecha = it.fecha || it.fecha_promulgacion || "";
        const titulo = (it.titulo && it.titulo.toUpperCase() !== "IMPO") ? it.titulo : `Ley N° ${nro}`;
        const url = safeUrl(it.url_impo || it.url);
        card.innerHTML = `
          <div class="semana-card-top">
            <span class="mono-pill">Ley N° ${esc(nro || "—")}</span>
            ${fecha ? `<span class="mono-meta">${esc(fecha)}</span>` : ""}
          </div>
          <h3 class="semana-card-title">${esc(titulo)}</h3>
          <div class="semana-card-actions">
            ${url !== "#" ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-sem-read">Leer acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-sem-ask">Explicar en claro →</button>
            ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-sem-ask").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro de qué trata la Ley N° ${nro} (${titulo})${fecha ? ` promulgada el ${fecha}` : ""} y qué cambia en la práctica para la gente.`, "all");
        });
        if (url !== "#") attachOfficialDocReader(card, ".btn-sem-read", url, titulo, "leyes", { openLabel: "Leer acá", closeLabel: "Ocultar" });
      } else if (tabName === "llamados") {
        const fecha = it.fecha || "";
        const cuerpo = it.cuerpo || "";
        const asunto = it.asunto_nro ? `Asunto ${it.asunto_nro}` : "Llamado a sala";
        const titulo = it.titulo || "Convocatoria parlamentaria";
        const url = safeUrl(it.url);
        card.innerHTML = `
          <div class="semana-card-top">
            <span class="mono-pill">${esc(cuerpo || asunto)}</span>
            ${fecha ? `<span class="mono-meta">${esc(fecha)}</span>` : ""}
          </div>
          <h3 class="semana-card-title">${esc(titulo)}</h3>
          <div class="semana-card-actions">
            ${url !== "#" ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-sem-read">Leer acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-sem-ask">Explicar en claro →</button>
            ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-sem-ask").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro este llamado a sala en el Parlamento (${cuerpo || "Poder Legislativo"}${fecha ? `, ${fecha}` : ""}): ${titulo}`, "parlamento");
        });
        if (url !== "#") attachOfficialDocReader(card, ".btn-sem-read", url, titulo, "parlamento", { openLabel: "Leer acá", closeLabel: "Ocultar" });
      } else if (tabName === "concursos") {
        const numero = it.numero || "";
        const org = it.organismo || "Estado uruguayo";
        const cierre = it.fecha_cierre || "";
        const salario = it.salario || "";
        const titulo = it.titulo || `Llamado ${numero}`;
        const url = safeUrl(it.url);
        card.innerHTML = `
          <div class="semana-card-top">
            <span class="mono-pill">${esc(numero ? `Llamado ${numero}` : "Abierto")}</span>
            ${cierre ? `<span class="mono-meta">Cierra ${esc(cierre)}</span>` : ""}
          </div>
          <h3 class="semana-card-title">${esc(titulo)}</h3>
          <p class="surface-muted" style="margin:0;font-size:12.5px;">${esc(org)}${salario ? ` · ${esc(salario)}` : ""}</p>
          <div class="semana-card-actions">
            ${it.id ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-conc-detail">Ver requisitos acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-sem-ask">Explicar →</button>
            ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Postularme ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-sem-ask").addEventListener("click", () => {
          askInNewThread(`Mostrame en lenguaje claro los requisitos, tareas, sueldo y fecha de cierre del llamado ${numero} (${titulo}, ID ${it.id}) en Uruguay Concursa.`, "empleo");
        });
        const detBtn = card.querySelector(".btn-conc-detail");
        const detBox = card.querySelector(".doc-preview-box");
        if (detBtn && detBox && it.id) {
          detBtn.addEventListener("click", async () => {
            if (!detBox.hidden && detBtn.dataset.loaded === "1") {
              detBox.hidden = true;
              detBtn.textContent = "Ver requisitos acá";
              return;
            }
            if (detBtn.dataset.loaded === "1") {
              detBox.hidden = false;
              detBtn.textContent = "Ocultar";
              return;
            }
            detBtn.disabled = true;
            detBtn.textContent = "Cargando…";
            detBox.hidden = false;
            detBox.innerHTML = `<span class="surface-muted">Trayendo ficha oficial del llamado…</span>`;
            try {
              const resp = await fetch(`/api/concursos/${encodeURIComponent(it.id)}`);
              const dd = await readJsonSafe(resp);
              if (!resp.ok) throw new Error(dd.detail || `HTTP ${resp.status}`);
              const ll = dd.llamado || {};
              detBox.innerHTML = `
                <div class="doc-preview-toolbar">
                  <span class="mono-pill">${esc(ll.estado || "Abierto")}${ll.salario ? ` · ${esc(ll.salario)}` : ""}</span>
                  ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Ir a postularme ↗</a>` : ""}
                </div>
                <div class="concurso-detail-grid">
                  ${ll.descripcion_tareas ? `<div><strong>Tareas:</strong> ${esc(ll.descripcion_tareas)}</div>` : ""}
                  ${ll.requisitos ? `<div><strong>Requisitos:</strong> ${esc(ll.requisitos)}</div>` : ""}
                  ${ll.regimen_incorporacion ? `<div><strong>Vínculo:</strong> ${esc(ll.regimen_incorporacion)}</div>` : ""}
                  ${ll.medio_postulacion ? `<div><strong>Cómo postularse:</strong> ${esc(ll.medio_postulacion)}</div>` : ""}
                </div>
              `;
              detBtn.dataset.loaded = "1";
              detBtn.textContent = "Ocultar";
            } catch (err) {
              detBox.innerHTML = `<p class="surface-muted" style="margin:0;">${esc(friendlyErr(err, "No se pudo abrir la ficha completa en este momento."))}</p>`;
              detBtn.textContent = "Reintentar";
            } finally {
              detBtn.disabled = false;
            }
          });
        }
      } else if (tabName === "diario_oficial") {
        const doMeta = state.semanaData.diario_oficial || {};
        const badge = it.organismo || it.seccion || `Edición ${doMeta.fecha_edicion || ""}`;
        const pag = it.pagina ? `Pág. ${it.pagina}` : (doMeta.fecha_edicion || "");
        const resumen = it.resumen || "";
        const url = safeUrl(doMeta.url_pdf || doMeta.url_edicion);
        card.innerHTML = `
          <div class="semana-card-top">
            <span class="mono-pill">${esc(badge)}</span>
            ${pag ? `<span class="mono-meta">${esc(pag)}</span>` : ""}
          </div>
          <h3 class="semana-card-title">${esc(resumen)}</h3>
          <div class="semana-card-actions">
            ${url !== "#" ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-sem-read">Leer edición acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-sem-ask">Explicar en claro →</button>
            ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">PDF ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-sem-ask").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro esta publicación del Diario Oficial (${doMeta.fecha_edicion || ""}): ${resumen}`, "all");
        });
        if (url !== "#") attachOfficialDocReader(card, ".btn-sem-read", url, `Diario Oficial ${doMeta.fecha_edicion || ""}`, "leyes", { openLabel: "Leer edición acá", closeLabel: "Ocultar" });
      } else if (tabName === "compras") {
        const org = it.organismo || it.unidad_compradora || "Organismo público";
        const tipo = it.tipo_compra || "Compra estatal";
        const fecha = it.fecha || "";
        const prov = it.proveedor || "Proveedor adjudicado";
        const monRaw = String(it.moneda || "UYU").toUpperCase();
        const monLabel = monRaw === "UYU" ? "$U" : (monRaw === "USD" ? "USD" : monRaw);
        const montoNum = Number(it.monto || 0);
        const montoFmt = montoNum > 0
          ? `${monLabel} ${montoNum.toLocaleString("es-UY", { maximumFractionDigits: 0 })}`
          : "Sin monto informado";
        const titulo = it.titulo || `${tipo} — ${org}`;
        const url = safeUrl(it.url_oficial || "https://www.comprasestatales.gub.uy");
        card.innerHTML = `
          <div class="semana-card-top">
            <span class="mono-pill">${esc(tipo)}</span>
            ${fecha ? `<span class="mono-meta">${esc(fecha)}</span>` : ""}
          </div>
          <h3 class="semana-card-title">${esc(titulo)}</h3>
          <p class="surface-muted" style="margin:0;font-size:12.5px;">${esc(org)} · <strong>${esc(montoFmt)}</strong> · ${esc(prov)}</p>
          <div class="semana-card-actions">
            ${url !== "#" ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-sem-read">Ver detalle acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-sem-ask">Explicar en claro →</button>
            ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">ARCE ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-sem-ask").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro esta compra estatal de ${org} (${fecha}): "${titulo}", adjudicada a ${prov} por ${montoFmt} (${tipo}).`, "compras");
        });
        if (url !== "#") attachOfficialDocReader(card, ".btn-sem-read", url, titulo, "compras", { openLabel: "Ver detalle acá", closeLabel: "Ocultar" });
      } else {
        const fecha = it.fecha || "";
        const orgClean = String(it.organismo || "").replace(/\*/g, "").replace(/;\s*/g, ", ").trim();
        const badge = orgClean || it.cuerpo || "Pedido de informes";
        const iniciante = String(it.iniciante || "").trim();
        const titulo = it.titulo || "Pedido de informes";
        const url = safeUrl(it.url);
        card.innerHTML = `
          <div class="semana-card-top">
            <span class="mono-pill">${esc(badge)}</span>
            ${fecha ? `<span class="mono-meta">${esc(fecha)}</span>` : ""}
          </div>
          <h3 class="semana-card-title">${esc(titulo)}</h3>
          ${iniciante ? `<p class="surface-muted" style="margin:0;font-size:12.5px;">Presentado por ${esc(iniciante)}</p>` : ""}
          <div class="semana-card-actions">
            ${url !== "#" ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-sem-read">Leer acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-sem-ask">Explicar en claro →</button>
            ${url !== "#" ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-sem-ask").addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro qué se pregunta y qué contexto hay sobre este pedido de informes en el Parlamento (${badge}${fecha ? `, ${fecha}` : ""}): ${titulo}`, "parlamento");
        });
        if (url !== "#") attachOfficialDocReader(card, ".btn-sem-read", url, titulo, "parlamento", { openLabel: "Leer acá", closeLabel: "Ocultar" });
      }
      list.appendChild(card);
    });
  }

  /* ==================== CALCULADORAS CIUDADANAS ==================== */
  let _calcInitialized = false;

  function setCalcTab(tabName) {
    state.calcTab = tabName;
    $$("[data-calc-tab]").forEach((b) => {
      const active = b.dataset.calcTab === tabName;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
      if (active) b.scrollIntoView?.({ inline: "nearest", block: "nearest", behavior: "smooth" });
    });
    ["impuestos", "sueldo", "plazos", "laboral", "hogar", "futuro", "cotizaciones", "mutualistas"].forEach((t) => {
      const p = $(`#calc-panel-${t}`);
      if (p) p.hidden = t !== tabName;
    });
    if (tabName === "impuestos") ensureTaxData();
    if (tabName === "sueldo") calcSueldoLiquido();
    if (tabName === "hogar") calcHogar();
    if (tabName === "futuro") calcFuturo();
    if (tabName === "cotizaciones") ensureEconomiaData();
    if (tabName === "mutualistas") ensureSaludData();
  }

  let _sueldoTimer = null;
  function scheduleSueldoCalc() {
    clearTimeout(_sueldoTimer);
    _sueldoTimer = setTimeout(calcSueldoLiquido, 180);
  }

  async function calcSueldoLiquido() {
    const summary = $("#calc-sueldo-summary");
    const grid = $("#calc-sueldo-grid");
    const lbl = $("#calc-sueldo-nominal-lbl");
    const isIass = state.sueldoMode === "iass";
    $$(".sueldo-irpf-only").forEach((el) => { el.hidden = isIass; });
    if (lbl) lbl.textContent = isIass ? "Jubilación nominal mensual ($U)" : "Sueldo nominal mensual ($U)";
    if (!summary || !grid) return;

    const nominal = Math.max(0, Number($("#calc-sueldo-nominal")?.value || 0));
    const hijos = Math.max(0, Math.min(10, Math.round(Number($("#calc-sueldo-hijos")?.value || 0))));
    const hipoteca = Math.max(0, Number($("#calc-sueldo-hipoteca")?.value || 0));
    const conyuge = Boolean($("#calc-sueldo-conyuge")?.checked);

    const payload = isIass
      ? { tipo: "iass", nominal_uyu: nominal }
      : {
          tipo: "sueldo_liquido",
          nominal_uyu: nominal,
          hijos,
          conyuge_a_cargo: conyuge,
          cuota_hipoteca_mensual_uyu: hipoteca,
        };

    try {
      const res = await fetch("/api/calcular", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await res.json();
      const bpcFmt = d.bpc_usada ? `$U ${Number(d.bpc_usada).toLocaleString("es-UY", { maximumFractionDigits: 0 })}` : "";
      const fechaBps = d.fecha_valores_bps ? ` · BPS ${d.fecha_valores_bps}` : "";

      if (isIass) {
        const liq = Number(d.liquido_estimado ?? (nominal - Number(d.iass || 0)));
        const iass = Number(d.iass || 0);
        const pct = nominal > 0 ? ((iass / nominal) * 100).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : "0,0";
        summary.innerHTML = `
          <span class="calc-summary-kicker">Jubilación líquida estimada (antes de FONASA pasivo)</span>
          <span class="calc-summary-value">${esc(fmtUyuExact(liq))}</span>
          <span class="calc-summary-sub">IASS: ${esc(fmtUyuExact(iass))} (${pct}%) · BPC vigente ${esc(bpcFmt)}${esc(fechaBps)}</span>
        `;
        const libre9 = Number(d.bpc_usada || 6864) * 9;
        grid.innerHTML = `
          <div class="calc-kpi">
            <span class="calc-kpi-label">IASS mensual (Ley 20.124)</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(iass))}</span>
            <span class="calc-kpi-sub">Tasa efectiva: ${pct}%</span>
          </div>
          <div class="calc-kpi">
            <span class="calc-kpi-label">Franja no imponible (9 BPC)</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(libre9))}</span>
            <span class="calc-kpi-sub">Montos hasta ese valor no pagan IASS.</span>
          </div>
          <div class="calc-kpi">
            <span class="calc-kpi-label">Nominal ingresado</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(nominal))}</span>
            <span class="calc-kpi-sub">Pasividad mensual antes de descuentos.</span>
          </div>
          <div class="calc-kpi">
            <span class="calc-kpi-label">BPC vigente</span>
            <span class="calc-kpi-val">${esc(bpcFmt || "—")}</span>
            <span class="calc-kpi-sub">Base oficial del BPS.</span>
          </div>
        `;
      } else {
        const liq = Number(d.sueldo_liquido || 0);
        const totDesc = Number(d.total_descuentos || 0);
        const tasa = Number(d.tasa_efectiva_total_pct || 0).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
        summary.innerHTML = `
          <span class="calc-summary-kicker">Sueldo líquido estimado en mano</span>
          <span class="calc-summary-value">${esc(fmtUyuExact(liq))}</span>
          <span class="calc-summary-sub">Descuentos totales: ${esc(fmtUyuExact(totDesc))} (${tasa}%) · BPC ${esc(bpcFmt)}${esc(fechaBps)}</span>
        `;
        const fonasaPct = Number(d.tasa_fonasa_pct || 0).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
        grid.innerHTML = `
          <div class="calc-kpi">
            <span class="calc-kpi-label">Aporte jubilatorio (BPS)</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(d.bps_jubilatorio || 0))}</span>
            <span class="calc-kpi-sub">15% (topeado Ley 16.713)</span>
          </div>
          <div class="calc-kpi">
            <span class="calc-kpi-label">FONASA (${fonasaPct}%)</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(d.fonasa || 0))}</span>
            <span class="calc-kpi-sub">${conyuge ? "Con cónyuge" : "Sin cónyuge"}${hijos > 0 ? ` · ${hijos} hijo${hijos === 1 ? "" : "s"}` : ""}</span>
          </div>
          <div class="calc-kpi">
            <span class="calc-kpi-label">IRPF mensual</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(d.irpf || 0))}</span>
            <span class="calc-kpi-sub">${d.irpf > 0 ? "Con deducciones aplicadas." : "Exento por franja / deducciones."}</span>
          </div>
          <div class="calc-kpi">
            <span class="calc-kpi-label">FRL (0,1%)</span>
            <span class="calc-kpi-val">${esc(fmtUyuExact(d.frl || 0))}</span>
            <span class="calc-kpi-sub">Fondo de Reconversión Laboral.</span>
          </div>
        `;
      }
    } catch {
      summary.innerHTML = `
        <span class="calc-summary-kicker">Cálculo salarial</span>
        <span class="calc-summary-value">—</span>
        <span class="calc-summary-sub">No se pudo calcular en este momento. Probá consultarlo en el asistente.</span>
      `;
      grid.innerHTML = "";
    }
  }

  async function ensureSaludData() {
    if (state.saludData?.prestadores?.length) {
      renderSaludComparator();
      return;
    }
    const wrap = $("#salud-compare-wrap");
    if (wrap) wrap.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch("/api/salud/prestadores?limit=60");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await res.json();
      state.saludData = d;
      const list = d.prestadores || [];
      const sels = [$("#salud-sel-0"), $("#salud-sel-1"), $("#salud-sel-2")];
      const opts = list.map((p) => `<option value="${esc(p.id_institucion)}">${esc(p.nombre)} (${fmtInt(p.total_usuarios)})</option>`).join("");
      const pickDefault = (kwList, fallbackIdx) => {
        for (const kw of kwList) {
          const m = list.find((p) => p.nombre.toUpperCase().includes(kw));
          if (m) return m.id_institucion;
        }
        return list[fallbackIdx]?.id_institucion || "";
      };
      const defaults = [
        pickDefault(["ESPAÑOLA", "ESPANOLA"], 0),
        pickDefault(["MEDICA URUGUAYA", "MÉDICA URUGUAYA"], 1),
        pickDefault(["CASMU", "ASSE"], 2),
      ];
      sels.forEach((sel, idx) => {
        if (!sel) return;
        sel.innerHTML = opts;
        if (defaults[idx]) sel.value = defaults[idx];
      });
      renderSaludComparator();
    } catch {
      if (wrap) wrap.innerHTML = `<p class="surface-muted" style="padding:14px;margin:0;">No se pudieron cargar los datos del MSP en este momento.</p>`;
    }
  }

  function renderSaludComparator() {
    const wrap = $("#salud-compare-wrap");
    const list = state.saludData?.prestadores || [];
    if (!wrap || !list.length) return;
    const byId = new Map(list.map((p) => [p.id_institucion, p]));
    const selected = [$("#salud-sel-0")?.value, $("#salud-sel-1")?.value, $("#salud-sel-2")?.value]
      .filter((id, i, arr) => id && arr.indexOf(id) === i)
      .map((id) => byId.get(id))
      .filter(Boolean);
    if (!selected.length) {
      wrap.innerHTML = `<p class="surface-muted" style="padding:14px;margin:0;">Elegí al menos un prestador.</p>`;
      return;
    }

    const findInd = (prov, cat, codePrefix) => {
      const arr = prov[cat] || [];
      return arr.find((x) => x.indicador === codePrefix) || arr.find((x) => (x.indicador || "").includes(codePrefix)) || null;
    };

    const rowsSpec = [
      { group: "General" },
      { label: "Total de usuarios", get: (p) => ({ val: p.total_usuarios, txt: fmtInt(p.total_usuarios), yr: p.anio_datos }), best: "max" },
      { label: "Usuarios FONASA", get: (p) => ({ val: p.usuarios_fonasa, txt: p.usuarios_fonasa ? fmtInt(p.usuarios_fonasa) : "—", yr: p.anio_datos }), best: "none" },
      { group: "Tiempos de espera promedio (días)" },
      { label: "Medicina General", cat: "espera", code: "te_mg_sindisc_pres_telem", best: "min" },
      { label: "Pediatría", cat: "espera", code: "te_ped_sindisc_pres_telem", best: "min" },
      { label: "Ginecología", cat: "espera", code: "te_gine_sindisc_pres_telem", best: "min" },
      { label: "Cardiología", cat: "espera", code: "te_cardio_sindisc_pres_telem", best: "min" },
      { label: "Cirugía General", cat: "espera", code: "te_cg_sindisc_pres_telem", best: "min" },
      { group: "Precios oficiales FONASA ($U)" },
      { label: "Ticket medicamentos general", cat: "tasas", code: "med_general_fonasa", best: "min" },
      { label: "Ticket antihipertensivos", cat: "tasas", code: "med_antihipert_fonasa", best: "min" },
      { label: "Consulta Medicina General", cat: "tasas", code: "cons_mg_fonasa", best: "min" },
      { label: "Consulta otras especialidades", cat: "tasas", code: "cons_esp_fonasa", best: "min" },
      { label: "Urgencia centralizada", cat: "tasas", code: "urgencia_central_fonasa", best: "min" },
      { label: "Ecografía simple", cat: "tasas", code: "ecografia_fonasa", best: "min" },
      { label: "Resonancia magnética", cat: "tasas", code: "rnm_fonasa", best: "min" },
    ];

    const thead = `<thead><tr><th>Indicador</th>${selected.map((p) => `<th>${esc(p.nombre)}</th>`).join("")}</tr></thead>`;
    const bodyRows = rowsSpec.map((spec) => {
      if (spec.group) {
        return `<tr class="salud-group-row"><td colspan="${selected.length + 1}">${esc(spec.group)}</td></tr>`;
      }
      const cells = selected.map((p) => {
        if (spec.get) return spec.get(p);
        const ind = findInd(p, spec.cat, spec.code);
        if (!ind || ind.valor === null || ind.valor === undefined) return { val: null, txt: "s/d", yr: null };
        const txt = spec.cat === "tasas"
          ? `$U ${Number(ind.valor).toLocaleString("es-UY", { maximumFractionDigits: 0 })}`
          : `${Number(ind.valor).toLocaleString("es-UY", { maximumFractionDigits: 2 })} días`;
        return { val: Number(ind.valor), txt, yr: ind.anio };
      });
      const validVals = cells.map((c) => c.val).filter((v) => v !== null && !Number.isNaN(v));
      let bestVal = null;
      if (validVals.length >= 2 && spec.best === "min") bestVal = Math.min(...validVals);
      if (validVals.length >= 2 && spec.best === "max") bestVal = Math.max(...validVals);
      return `<tr><td>${esc(spec.label)}</td>${cells.map((c) => {
        const isBest = bestVal !== null && c.val === bestVal;
        return `<td class="${isBest ? "salud-val-best" : ""}">${esc(c.txt)}${c.yr ? `<span class="salud-yr">${esc(c.yr)}</span>` : ""}</td>`;
      }).join("")}</tr>`;
    }).join("");

    wrap.innerHTML = `<table class="salud-table">${thead}<tbody>${bodyRows}</tbody></table>`;
  }

  async function ensureEconomiaData() {
    if (state.economiaData?.bcu?.cotizaciones?.length && state.parametrosData) {
      renderBcuConverter();
      return;
    }
    const grid = $("#calc-bcu-grid");
    const pGrid = $("#calc-params-grid");
    if (grid && !state.economiaData) grid.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    if (pGrid && !state.parametrosData) pGrid.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const [ecoRes, parRes] = await Promise.allSettled([
        fetch("/api/economia").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }),
        fetch("/api/parametros").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }),
      ]);
      if (ecoRes.status === "fulfilled") state.economiaData = ecoRes.value;
      if (parRes.status === "fulfilled") state.parametrosData = parRes.value;
      if (!state.economiaData && !state.parametrosData) throw new Error("unavailable");
      renderBcuConverter();
    } catch {
      const resBox = $("#calc-bcu-result");
      if (resBox) {
        resBox.innerHTML = `<span class="calc-summary-kicker">Cotizaciones oficiales</span><span class="calc-summary-value">—</span><span class="calc-summary-sub">No se pudieron cargar las cotizaciones del BCU en este momento.</span>`;
      }
      if (grid) grid.innerHTML = "";
      if (pGrid) pGrid.innerHTML = "";
    }
  }

  function renderBcuConverter() {
    const data = state.economiaData;
    const pData = state.parametrosData;
    const rates = data?.bcu?.cotizaciones || [];
    const cierre = data?.bcu?.fecha_cierre || "";
    const resBox = $("#calc-bcu-result");
    const grid = $("#calc-bcu-grid");
    const pGrid = $("#calc-params-grid");
    const strip = $("#calc-macro-strip");

    if (rates.length) {
      const amount = Math.max(0, Number($("#calc-bcu-amount")?.value || 0));
      const unit = ($("#calc-bcu-unit")?.value || "UI").toUpperCase();
      const byIso = {};
      rates.forEach((r) => { byIso[r.iso] = r; });

      if (resBox) {
        if (unit === "UYU") {
          const ui = Number(byIso.UI?.valor_uyu || 0);
          const ur = Number(byIso.UR?.valor_uyu || 0);
          const usd = Number(byIso.USD?.valor_uyu || 0);
          const parts = [];
          if (ui) parts.push(`${(amount / ui).toLocaleString("es-UY", { maximumFractionDigits: 2 })} UI`);
          if (ur) parts.push(`${(amount / ur).toLocaleString("es-UY", { maximumFractionDigits: 2 })} UR`);
          if (usd) parts.push(`US$ ${(amount / usd).toLocaleString("es-UY", { maximumFractionDigits: 2 })}`);
          resBox.innerHTML = `
            <span class="calc-summary-kicker">Equivalente de ${esc(fmtUyuExact(amount))} (BCU · ${esc(cierre)})</span>
            <span class="calc-summary-value">${esc(parts.join("  ·  ") || "—")}</span>
            <span class="calc-summary-sub">Cálculo directo con los valores de cierre oficial del Banco Central del Uruguay.</span>
          `;
        } else {
          const entry = byIso[unit];
          const rate = Number(entry?.valor_uyu || 0);
          const uyuVal = amount * rate;
          resBox.innerHTML = `
            <span class="calc-summary-kicker">${esc(amount.toLocaleString("es-UY"))} ${esc(unit)} a pesos uruguayos (BCU · ${esc(cierre)})</span>
            <span class="calc-summary-value">${esc("$U " + uyuVal.toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 2 }))}</span>
            <span class="calc-summary-sub">${esc(entry?.nombre || unit)} = $U ${esc(rate.toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 4 }))}</span>
          `;
        }
      }

      if (grid) {
        grid.innerHTML = rates.map((r) => `
          <div class="calc-kpi">
            <span class="calc-kpi-label">${esc(r.nombre)}</span>
            <span class="calc-kpi-val">$U ${esc(Number(r.valor_uyu).toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 4 }))}</span>
            <span class="calc-kpi-sub">Cierre oficial: ${esc(r.fecha || cierre)}</span>
          </div>
        `).join("");
      }
    }

    if (pGrid) {
      const cards = [];
      const bpsVals = pData?.bps?.valores || {};
      const bpsFecha = pData?.bps?.fecha_actualizacion || "Vigente";
      if (bpsVals.bpc) cards.push({ label: "BPC (BPS)", val: `$U ${Number(bpsVals.bpc).toLocaleString("es-UY", { maximumFractionDigits: 0 })}`, sub: bpsFecha });
      if (bpsVals.smn) cards.push({ label: "Salario Mínimo Nacional", val: `$U ${Number(bpsVals.smn).toLocaleString("es-UY", { maximumFractionDigits: 0 })}`, sub: bpsFecha });
      if (bpsVals.cuota_mutual) cards.push({ label: "Cuota mutual (BPS)", val: `$U ${Number(bpsVals.cuota_mutual).toLocaleString("es-UY", { maximumFractionDigits: 0 })}`, sub: "Valor mensual de referencia" });
      if (bpsVals.cpe) cards.push({ label: "CPE (FONASA)", val: `$U ${Number(bpsVals.cpe).toLocaleString("es-UY", { maximumFractionDigits: 0 })}`, sub: "Costo Promedio Equivalente" });

      const urseaList = pData?.combustibles?.ursea_ppi_consumidor || [];
      ["Gasolina Súper 95", "Gas Oil 50S", "GLP"].forEach((prodName) => {
        const match = urseaList.find((x) => (x.producto || "").toLowerCase().includes(prodName.toLowerCase()));
        if (match && match.precio_ppi_consumidor_uyu) {
          const valNum = Number(match.precio_ppi_consumidor_uyu);
          const lbl = prodName === "GLP" ? "Supergás (GLP · ref. URSEA)" : `${prodName} (ref. URSEA)`;
          cards.push({
            label: lbl,
            val: `$U ${valNum.toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
            sub: `Vigencia ref.: ${match.fecha_vigencia || match.fecha_cierre || "—"}`,
          });
        }
      });

      pGrid.innerHTML = cards.length
        ? cards.map((c) => `
            <div class="calc-kpi">
              <span class="calc-kpi-label">${esc(c.label)}</span>
              <span class="calc-kpi-val">${esc(c.val)}</span>
              <span class="calc-kpi-sub">${esc(c.sub)}</span>
            </div>
          `).join("")
        : `<p class="surface-muted" style="margin:0;">Sin valores adicionales disponibles en este momento.</p>`;
    }

    if (strip) {
      const pills = [];
      (data?.ine?.indicadores || []).slice(0, 3).forEach((it) => pills.push(it.texto));
      if (data?.mef?.resumen) pills.push(data.mef.resumen);
      strip.innerHTML = pills.map((p) => `<span class="calc-holiday-pill">${esc(p)}</span>`).join("");
    }
  }

  async function ensureTaxData() {
    if (state.budgetData2026?.areas?.length) {
      renderTaxBreakdown();
      return;
    }
    const bars = $("#calc-tax-bars");
    if (bars) bars.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch("/api/presupuesto/resumen?anio=2026");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.budgetData2026 = d;
      renderTaxBreakdown();
    } catch {
      if (bars) bars.innerHTML = `<p class="surface-muted">No se pudieron cargar los datos del Presupuesto 2026 en este momento.</p>`;
    }
  }

  function renderTaxBreakdown() {
    const bars = $("#calc-tax-bars");
    const totalEl = $("#calc-tax-total");
    const rawVal = Math.max(0, Number($("#calc-tax-amount")?.value || 0));
    const isAnnual = state.taxPeriod === "anual";
    if (totalEl) totalEl.textContent = `${fmtUyuExact(rawVal)} / ${isAnnual ? "año" : "mes"}`;
    if (!bars) return;
    const areas = (state.budgetData2026?.areas || []).slice();
    if (!areas.length) return;
    const grandTotal = areas.reduce((acc, a) => acc + Number(a.monto_uyu || 0), 0) || 1;
    const maxAmt = Math.max(...areas.map((a) => Number(a.monto_uyu || 0)), 1);
    bars.innerHTML = areas.map((a) => {
      const share = Number(a.monto_uyu || 0) / grandTotal;
      const myUyu = rawVal * share;
      const pctLabel = (share * 100).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
      const barPct = Math.max(2, (Number(a.monto_uyu || 0) / maxAmt) * 100);
      return `
        <div class="inline-chart-row">
          <div class="inline-chart-meta">
            <span class="inline-chart-label">${esc(a.grupo)}</span>
            <span class="inline-chart-value">${esc(fmtUyuExact(myUyu))} <span style="font-weight:400;color:var(--ink-muted);">(${pctLabel}%)</span></span>
          </div>
          <div class="inline-chart-track" aria-hidden="true">
            <div class="inline-chart-fill" style="width:${barPct.toFixed(1)}%"></div>
          </div>
        </div>
      `;
    }).join("");
  }

  function computus(year) {
    // Anonymous Gregorian algorithm for Easter Sunday
    const a = year % 19;
    const b = Math.floor(year / 100);
    const c = year % 100;
    const d = Math.floor(b / 4);
    const e = b % 4;
    const f = Math.floor((b + 8) / 25);
    const g = Math.floor((b - f + 1) / 3);
    const h = (19 * a + b - d - g + 15) % 30;
    const i = Math.floor(c / 4);
    const k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7;
    const m = Math.floor((a + 11 * h + 22 * l) / 451);
    const month = Math.floor((h + l - 7 * m + 114) / 31); // 3=March, 4=April
    const day = ((h + l - 7 * m + 114) % 31) + 1;
    return new Date(year, month - 1, day);
  }

  function dateKey(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function addDays(d, n) {
    const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    copy.setDate(copy.getDate() + n);
    return copy;
  }

  function uyHolidays(year) {
    const map = new Map();
    const fixed = [
      [0, 1, "Año Nuevo"],
      [0, 6, "Día de los Niños (Reyes)"],
      [3, 19, "Desembarco de los 33 Orientales"],
      [4, 1, "Día de los Trabajadores"],
      [4, 18, "Batalla de Las Piedras"],
      [5, 19, "Natalicio de Artigas"],
      [6, 18, "Jura de la Constitución"],
      [7, 25, "Declaratoria de la Independencia"],
      [9, 12, "Día de la Diversidad Cultural"],
      [10, 2, "Día de los Difuntos"],
      [11, 25, "Día de la Familia (Navidad)"],
    ];
    fixed.forEach(([m, day, name]) => map.set(dateKey(new Date(year, m, day)), name));
    const easter = computus(year);
    map.set(dateKey(addDays(easter, -48)), "Carnaval");
    map.set(dateKey(addDays(easter, -47)), "Carnaval");
    for (let offset = -6; offset <= -2; offset++) {
      map.set(dateKey(addDays(easter, offset)), "Semana de Turismo");
    }
    return map;
  }

  function isFeriaJudicial(d) {
    const m = d.getMonth();
    const day = d.getDate();
    if ((m === 11 && day >= 25) || (m === 0 && day <= 31)) return "Feria Judicial Mayor";
    if (m === 6 && day >= 1 && day <= 15) return "Feria Judicial Menor";
    return null;
  }

  function calcBusinessDays() {
    const startVal = $("#calc-biz-start")?.value;
    const days = Math.max(1, Math.min(180, Math.round(Number($("#calc-biz-days")?.value || 20))));
    const box = $("#calc-biz-result");
    if (!box || !startVal) return;
    const [yy, mm, dd] = startVal.split("-").map(Number);
    if (!yy || !mm || !dd) return;
    const isJudicial = state.bizType === "judicial";
    let cur = new Date(yy, mm - 1, dd);
    const holidayCache = new Map();
    const getHols = (y) => {
      if (!holidayCache.has(y)) holidayCache.set(y, uyHolidays(y));
      return holidayCache.get(y);
    };

    let counted = 0;
    let calDays = 0;
    let feriaDays = 0;
    const skippedHols = [];
    const seenFerias = new Set();
    while (counted < days && calDays < 600) {
      cur = addDays(cur, 1);
      calDays++;
      const dow = cur.getDay();
      if (dow === 0 || dow === 6) continue;
      if (isJudicial) {
        const feria = isFeriaJudicial(cur);
        if (feria) {
          feriaDays++;
          seenFerias.add(feria);
          continue;
        }
      }
      const hol = getHols(cur.getFullYear()).get(dateKey(cur));
      if (hol) {
        const lbl = cur.toLocaleDateString("es-UY", { day: "numeric", month: "short" });
        skippedHols.push(`${lbl} (${hol})`);
        continue;
      }
      counted++;
    }
    const fmtDate = cur.toLocaleDateString("es-UY", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    const capDate = fmtDate.charAt(0).toUpperCase() + fmtDate.slice(1);
    const pills = [];
    seenFerias.forEach((f) => pills.push(`${f} (días hábiles inhábiles)`));
    const maxHolPills = 6;
    skippedHols.slice(0, maxHolPills).forEach((s) => pills.push(s));
    if (skippedHols.length > maxHolPills) {
      pills.push(`+${skippedHols.length - maxHolPills} feriado${skippedHols.length - maxHolPills === 1 ? "" : "s"} más`);
    }
    const skippedHTML = pills.length
      ? `<div class="calc-holidays-row">${pills.map((s) => `<span class="calc-holiday-pill">${esc(s)}</span>`).join("")}</div>`
      : "";
    const modeLabel = isJudicial ? "judicial, excluye ferias" : "administrativo";
    const metaParts = [`Transcurren ${calDays} días corridos`];
    if (skippedHols.length) {
      metaParts.push(`${skippedHols.length} feriado${skippedHols.length === 1 ? "" : "s"} descontado${skippedHols.length === 1 ? "" : "s"}`);
    }
    if (feriaDays) {
      metaParts.push(`${feriaDays} día${feriaDays === 1 ? "" : "s"} de feria judicial`);
    }
    if (!skippedHols.length && !feriaDays) metaParts.push("Sin feriados en el medio");
    box.innerHTML = `
      <span class="calc-summary-kicker">Vencimiento estimado (${days} días hábiles · ${modeLabel})</span>
      <span class="calc-summary-value">${esc(capDate)}</span>
      <span class="calc-summary-sub">${metaParts.join(" · ")}.</span>
      ${skippedHTML}
    `;
  }

  function calcLabor() {
    const box = $("#calc-lab-results");
    if (!box) return;
    const salary = Math.max(0, Number($("#calc-lab-salary")?.value || 0));
    const years = Math.max(0, Math.min(50, Number($("#calc-lab-years")?.value || 0)));
    const months = Math.max(1, Math.min(6, Math.round(Number($("#calc-lab-months")?.value || 6))));

    const aguinaldo = (salary * months) / 12;
    const wholeYears = Math.floor(years);
    // Ley 12.590 Art. 2 (criterio MTSS): >5 años suma 1 día por cada 4 años de antigüedad
    // (1–4: 20, 5–7: 21, 8–11: 22, 12–15: 23, etc.)
    const diasLicencia = wholeYears >= 5 ? 20 + Math.floor(wholeYears / 4) : 20;
    const salarioVacacional = Math.round((salary / 30) * 0.8 * diasLicencia);
    const despidoMensualidades = years > 0 ? Math.min(6, Math.max(1, Math.ceil(years))) : 0;
    const despidoBase = despidoMensualidades * salary;
    const despidoConInc = Math.round(despidoBase * 1.233);

    box.innerHTML = `
      <div class="calc-kpi">
        <span class="calc-kpi-label">Aguinaldo del semestre (Ley 12.840)</span>
        <span class="calc-kpi-val">${esc(fmtUyuExact(aguinaldo))}</span>
        <span class="calc-kpi-sub">Calculado sobre ${months} mes${months === 1 ? "" : "es"} de sueldo nominal (sin descontar aportes).</span>
      </div>
      <div class="calc-kpi">
        <span class="calc-kpi-label">Licencia y salario vacacional (Leyes 12.590 y 16.101)</span>
        <span class="calc-kpi-val">${diasLicencia} días</span>
        <span class="calc-kpi-sub">Salario vacacional estimado: <strong>${esc(fmtUyuExact(salarioVacacional))}</strong> (aprox. 80% del jornal × ${diasLicencia} días).</span>
      </div>
      <div class="calc-kpi">
        <span class="calc-kpi-label">Despido común estimado (Leyes 10.489 y 10.570)</span>
        <span class="calc-kpi-val">${esc(fmtUyuExact(despidoBase))}</span>
        <span class="calc-kpi-sub">${despidoMensualidades} mensualidad${despidoMensualidades === 1 ? "" : "es"} base · Con incidencias aprox.: <strong>${esc(fmtUyuExact(despidoConInc))}</strong>.</span>
      </div>
    `;
  }

  function initCalculatorsView() {
    if (!_calcInitialized) {
      _calcInitialized = true;
      const startInput = $("#calc-biz-start");
      if (startInput && !startInput.value) startInput.value = dateKey(new Date());
      calcBusinessDays();
      calcLabor();
    }
    setCalcTab(state.calcTab || "impuestos");
  }

  /* ==================== DIGESTO IMPO EN VIVO ==================== */
  async function runDigestoLookup(opts = {}) {
    const box = $("#digesto-result");
    if (!box) return;
    const params = new URLSearchParams();
    if (opts.q) params.set("q", opts.q);
    if (opts.tipo) params.set("tipo", opts.tipo);
    if (opts.nro) params.set("nro", opts.nro);
    if (opts.anio) params.set("anio", opts.anio);
    if (opts.articulo) params.set("articulo", opts.articulo);
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/impo/vivo?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.digestoLoaded = true;
      if (d.error) {
        box.innerHTML = `
          <div class="surface-card" style="display:flex;flex-direction:column;gap:10px;">
            <p class="surface-muted" style="margin:0;">${esc(d.error)}</p>
            <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
              <button type="button" class="btn-primary-modern" id="btn-digesto-fallback-ask">Consultar con el Asistente →</button>
              <a href="${esc(safeUrl(d.url_portal || "https://www.impo.com.uy/bases"))}" target="_blank" rel="noopener noreferrer" class="btn-outline-modern">Abrir IMPO ↗</a>
            </div>
          </div>
        `;
        $("#btn-digesto-fallback-ask")?.addEventListener("click", () => {
          const term = opts.q || [opts.tipo, opts.nro, opts.anio].filter(Boolean).join(" ") || "normativa uruguaya";
          askInNewThread(`Buscá en IMPO y explicame en lenguaje claro la norma sobre "${term}"${opts.articulo ? ` (artículo ${opts.articulo})` : ""}.`, "leyes");
        });
        return;
      }
      const code = String(d.tipo_norma || "").toUpperCase().startsWith("CONSTITUC")
        ? "Constitución de la República"
        : `${d.tipo_norma || "Norma"} N° ${d.nro_norma || ""}${d.anio_norma ? `/${d.anio_norma}` : ""}`;
      const arts = d.articulos || [];
      box.innerHTML = `
        <div class="surface-card" style="display:flex;flex-direction:column;gap:14px;">
          <div class="reader-head" style="margin-bottom:0;">
            <div>
              <span class="mono-meta">${esc(code)} · ${fmtInt(d.total_articulos || arts.length)} artículos${d.fecha_publicacion ? ` · Pub. ${esc(d.fecha_publicacion)}` : ""}</span>
              <h2 class="reader-heading">${esc(d.nombre_norma || code)}</h2>
              ${d.leyenda ? `<p class="surface-muted" style="margin:6px 0 0;">${esc(d.leyenda)}</p>` : ""}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn-primary-modern" id="btn-digesto-explain-norm">Explicar en claro →</button>
              <a href="${esc(safeUrl(d.url_oficial))}" target="_blank" rel="noopener noreferrer" class="btn-outline-modern">Ver en IMPO ↗</a>
            </div>
          </div>
          ${d.referencias_norma ? `<div class="vigencia-note"><strong>Referencias y vigencia general:</strong> ${esc(d.referencias_norma)}</div>` : ""}
          ${d.aviso ? `<p class="surface-muted" style="margin:0;">${esc(d.aviso)}</p>` : ""}
          <div class="articles-stack" id="digesto-articles"></div>
        </div>
      `;
      $("#btn-digesto-explain-norm")?.addEventListener("click", () => {
        askInNewThread(`Explicame en lenguaje claro de qué trata ${code} (${d.nombre_norma || ""}) y cuáles son sus puntos principales y vigencia actual.`, "leyes");
      });
      const stack = $("#digesto-articles");
      if (!arts.length) {
        stack.innerHTML = `<p class="surface-muted">No se encontraron artículos para mostrar.</p>`;
        return;
      }
      arts.forEach((a) => {
        const card = document.createElement("article");
        card.className = "article-card";
        card.innerHTML = `
          ${a.capitulo ? `<div class="mono-meta">${esc(a.capitulo)}</div>` : ""}
          <div class="article-head">
            <h3 class="article-title" style="margin:0;">${esc(a.titulo_articulo || `Artículo ${a.nro_articulo}`)}</h3>
            <div style="display:flex;gap:12px;align-items:center;flex-shrink:0;">
              <button type="button" class="btn-text-accent btn-dig-art-ask">Explicar →</button>
              ${a.url_articulo ? `<a href="${esc(safeUrl(a.url_articulo))}" target="_blank" rel="noopener noreferrer" style="font-size:12.5px;font-weight:500;">IMPO ↗</a>` : ""}
            </div>
          </div>
          <p class="article-text">${esc(a.texto || "")}</p>
          ${a.notas_vigencia ? `<div class="vigencia-note"><strong>Vigencia y modificaciones:</strong> ${esc(a.notas_vigencia)}</div>` : ""}
        `;
        card.querySelector(".btn-dig-art-ask")?.addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro qué establece el Artículo ${a.nro_articulo} de ${code} (${d.nombre_norma || ""})${a.notas_vigencia ? " y qué implican sus notas de vigencia" : ""}.`, "leyes");
        });
        stack.appendChild(card);
      });
    } catch {
      box.innerHTML = `<div class="surface-card"><p class="surface-muted" style="margin:0;">No se pudo consultar IMPO en este momento. Probá nuevamente en unos segundos.</p></div>`;
    }
  }

  /* ==================== CONSEJOS DE SALARIOS (MTSS) ==================== */
  async function loadSalariosCatalog(q = "") {
    const list = $("#salarios-groups-list");
    const countPill = $("#salarios-count-pill");
    if (!list) return;
    list.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const params = new URLSearchParams({ limit: "24" });
      if (q) params.set("q", q);
      const res = await fetch(`/api/mtss/consejos?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.salariosLoaded = true;
      state.salariosCatalog = d.grupos_encontrados || [];
      if (countPill) countPill.textContent = String(state.salariosCatalog.length);
      renderSalariosList();
      if (state.salariosCatalog.length) {
        const firstDetail = (d.detalle_grupos || [])[0];
        if (firstDetail && Number(firstDetail.grupo) === Number(state.salariosCatalog[0].grupo)) {
          state.salariosActiveGrupo = firstDetail.grupo;
          renderSalariosList();
          renderSalariosDetail(firstDetail);
        } else {
          selectSalariosGrupo(state.salariosCatalog[0].grupo);
        }
      } else {
        const detail = $("#salarios-detail");
        if (detail) {
          detail.innerHTML = `<div class="reader-placeholder">Sin grupos para "${esc(q)}". Probá con otro rubro o consultá al Asistente.</div>`;
        }
      }
    } catch {
      list.innerHTML = `<p class="surface-muted">No se pudieron cargar los grupos del MTSS en este momento.</p>`;
    }
  }

  function renderSalariosList() {
    const list = $("#salarios-groups-list");
    if (!list) return;
    list.innerHTML = "";
    state.salariosCatalog.forEach((g) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "law-item-btn" + (Number(g.grupo) === Number(state.salariosActiveGrupo) ? " is-active" : "");
      const cleanTitle = String(g.titulo || "").replace(new RegExp(`^\\s*${g.grupo}\\s+`), "");
      btn.innerHTML = `
        <span class="law-item-title">Grupo ${esc(g.grupo)}</span>
        <span class="law-item-sub">${esc(cleanTitle || g.titulo)}</span>
      `;
      btn.addEventListener("click", () => selectSalariosGrupo(g.grupo));
      list.appendChild(btn);
    });
  }

  async function selectSalariosGrupo(grupoNum) {
    state.salariosActiveGrupo = grupoNum;
    renderSalariosList();
    const detail = $("#salarios-detail");
    if (!detail) return;
    detail.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch(`/api/mtss/consejos?grupo=${encodeURIComponent(grupoNum)}&limit=1`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      const info = (d.detalle_grupos || [])[0] || (d.grupos_encontrados || [])[0];
      if (!info) throw new Error("missing");
      renderSalariosDetail(info);
    } catch {
      detail.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo abrir el detalle del Grupo ${esc(grupoNum)} en este momento.</p>`;
    }
  }

  function renderSalariosDetail(info) {
    const detail = $("#salarios-detail");
    if (!detail || !info) return;
    const subs = info.subgrupos || [];
    const docs = info.documentos || [];
    const cleanTitle = String(info.titulo || "").replace(new RegExp(`^\\s*${info.grupo}\\s+`), "") || `Grupo ${info.grupo}`;
    detail.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="reader-head" style="margin-bottom:0;">
          <div>
            <span class="mono-meta">MTSS · Consejo de Salarios Grupo ${esc(info.grupo)}</span>
            <h2 class="reader-heading">${esc(cleanTitle)}</h2>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="dv-icon" id="btn-salarios-detail-ask" data-tip="Explicar en simple" aria-label="Explicar en simple">${DV_ICONS.spark}</button>
            ${info.url ? `<a href="${esc(safeUrl(info.url))}" target="_blank" rel="noopener noreferrer" class="dv-icon" data-tip="Ver en el sitio oficial" aria-label="Ver en el sitio oficial">${DV_ICONS.ext}</a>` : ""}
          </div>
        </div>
        ${info.error ? `<p class="surface-muted" style="margin:0;">${esc(info.error)}</p>` : ""}
        <div>
          <h3 class="surface-title" style="font-size:15px;margin:0 0 8px;">Elegí tu subgrupo</h3>
          ${subs.length
            ? `<div class="dv-list salarios-sub-list">${subs.map((s, i) => `
                <button type="button" class="dv-row" data-sub-idx="${i}" ${s.url ? "" : "disabled"}>
                  <span class="dv-row-main">
                    <span class="dv-row-title">${esc(s.titulo)}</span>
                  </span>
                  <span class="dv-row-chev">${DV_ICONS.chev}</span>
                </button>`).join("")}</div>`
            : `<p class="surface-muted" style="margin:0;">Este grupo no lista subgrupos separados en la página principal del MTSS.</p>`}
        </div>
        ${docs.length ? `
        <div>
          <h3 class="surface-title" style="font-size:15px;margin:0 0 8px;">Documentos del grupo</h3>
          <div class="dv-list">${docs.map((doc, i) => `
            <button type="button" class="dv-row" data-doc-idx="${i}">
              <span class="dv-row-icon">${DV_ICONS.doc}</span>
              <span class="dv-row-main"><span class="dv-row-title">${esc(doc.titulo)}</span></span>
              <span class="dv-row-chev">${DV_ICONS.chev}</span>
            </button>`).join("")}</div>
        </div>` : ""}
      </div>
    `;
    const kicker = `Grupo ${info.grupo} · ${cleanTitle}`;
    detail.querySelectorAll("[data-sub-idx]").forEach((row) => {
      row.addEventListener("click", () => {
        const sg = subs[Number(row.dataset.subIdx)];
        if (sg?.url) openDocViewer({ url: sg.url, titulo: sg.titulo, kicker, mode: "page" }, "empleo");
      });
    });
    detail.querySelectorAll("[data-doc-idx]").forEach((row) => {
      row.addEventListener("click", () => {
        const doc = docs[Number(row.dataset.docIdx)];
        if (doc?.url) openDocViewer({ url: doc.url, titulo: doc.titulo, kicker }, "empleo");
      });
    });
    $("#btn-salarios-detail-ask")?.addEventListener("click", () => {
      askInNewThread(`Explicame en lenguaje claro qué actividades entran en el Grupo ${info.grupo} de los Consejos de Salarios (${cleanTitle}) y cuáles son los últimos ajustes, salarios mínimos y convenios vigentes.`, "all");
    });
  }

  /* ==================== PRECIOS Y CONSUMIDOR (SIPC 2026 / MEF) ==================== */
  async function runConsumidorEstablecimientos(q = "") {
    const box = $("#cons-estab-box");
    const meta = $("#cons-estab-meta");
    if (!box) return;
    box.innerHTML = `<span class="surface-muted">Cargando comercios adheridos…</span>`;
    try {
      const params = new URLSearchParams({ limit: "20" });
      if (q) params.set("q", q);
      const res = await fetch(`/api/consumidor/establecimientos?${params.toString()}`);
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);
      const totalNum = d.es_total_filtrado ? d.total_coincidencias_filtro : d.total_registros;
      if (meta && totalNum != null) {
        meta.textContent = `${fmtInt(totalNum)} comercio${totalNum === 1 ? "" : "s"}${d.es_total_filtrado ? " (filtrados)" : ""}`;
      }
      box.innerHTML = renderInlineTableHTML(d.campos, d.filas);
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudieron cargar los comercios adheridos en este momento.</p>`;
    }
  }

  async function runConsumidorSearch(q = "") {
    const prodBox = $("#cons-productos-list");
    const newsBox = $("#cons-noticias-list");
    if (prodBox) prodBox.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    if (newsBox && !state.consumidorLoaded) newsBox.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const params = new URLSearchParams({ limit: "12" });
      if (q) params.set("q", q);
      const res = await fetch(`/api/consumidor?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.consumidorLoaded = true;
      const sipc = d.sipc || {};
      if ($("#cons-kpi-prods") && sipc.total_productos_encontrados != null) {
        $("#cons-kpi-prods").textContent = fmtInt(sipc.total_productos_encontrados);
      }
      if ($("#cons-kpi-estab") && sipc.total_establecimientos_sipc) {
        $("#cons-kpi-estab").textContent = fmtInt(sipc.total_establecimientos_sipc);
      }
      if (prodBox) {
        const prods = sipc.productos || [];
        if (!prods.length) {
          prodBox.innerHTML = `<p class="surface-muted" style="margin:0;">Sin productos encontrados para "${esc(q)}".</p>`;
        } else {
          prodBox.innerHTML = prods.map((p) => {
            const title = p.nombre || [p.producto, p.marca].filter(Boolean).join(" · ") || "Producto SIPC";
            const meta = [p.producto, p.marca, p.especificacion].filter(Boolean).join(" · ");
            return `
              <article class="parl-item">
                <div class="parl-item-title">${esc(title)}</div>
                ${meta ? `<div class="parl-item-meta">${esc(meta)}</div>` : ""}
                <div class="parl-item-links">
                  <button type="button" class="btn-text-accent btn-cons-ask" data-prod="${esc(title)}">Consultar precios →</button>
                  <a href="https://www.precios.uy/" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">precios.uy ↗</a>
                </div>
              </article>`;
          }).join("");
          prodBox.querySelectorAll(".btn-cons-ask").forEach((b) => {
            b.addEventListener("click", () => {
              askInNewThread(`Buscá información oficial y referencias recientes de precios en Uruguay para "${b.dataset.prod}" y decime si hubo alertas o variaciones recientes.`, "all");
            });
          });
        }
      }
      if (newsBox) {
        const news = d.noticias_mef || [];
        if (!news.length) {
          newsBox.innerHTML = `<p class="surface-muted" style="margin:0;">Sin comunicaciones recientes para mostrar.</p>`;
        } else {
          newsBox.innerHTML = "";
          news.forEach((n) => {
            const card = document.createElement("article");
            card.className = "parl-item";
            card.innerHTML = `
              <div class="parl-item-title">${esc(n.titulo)}</div>
              <div class="parl-item-links">
                ${n.url ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-news-read">Leer acá</button>` : ""}
                <button type="button" class="btn-text-accent btn-news-ask" data-title="${esc(n.titulo)}">Resumir →</button>
                ${n.url ? `<a href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
              </div>
              <div class="doc-preview-box" hidden></div>
            `;
            card.querySelector(".btn-news-ask")?.addEventListener("click", () => {
              askInNewThread(`Resumí en lenguaje claro este comunicado del MEF / Defensa del Consumidor: "${n.titulo}".`, "all");
            });
            if (n.url) {
              attachOfficialDocReader(card, ".btn-news-read", n.url, n.titulo, "all", { openLabel: "Leer acá", closeLabel: "Ocultar" });
            }
            newsBox.appendChild(card);
          });
        }
      }
    } catch {
      if (prodBox) prodBox.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo consultar el catálogo SIPC en este momento.</p>`;
      if (newsBox) newsBox.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudieron cargar las novedades del MEF.</p>`;
    }
  }

  /* ==================== TCR Y UAIP ==================== */
  function setControlTab(tabName) {
    state.controlTab = tabName;
    $$("[data-control-tab]").forEach((b) => {
      const active = b.dataset.controlTab === tabName;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    ["tcr", "uaip", "reservada"].forEach((t) => {
      const panel = $(`#control-panel-${t}`);
      if (panel) panel.hidden = t !== tabName;
    });
    if (tabName === "tcr" && !state.controlLoaded.tcr) runTcrSearch();
    if (tabName === "uaip" && !state.controlLoaded.uaip) runUaipSearch();
    if (tabName === "reservada" && !state.controlLoaded.reservada) runReservadaSearch();
  }

  async function runTcrSearch() {
    const box = $("#tcr-list");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const params = new URLSearchParams({ limit: "15" });
    const q = ($("#tcr-q")?.value || "").trim();
    const org = ($("#tcr-org")?.value || "").trim();
    const urg = Boolean($("#tcr-urgente")?.checked);
    if (q) params.set("q", q);
    if (org) params.set("organismo", org);
    if (urg) params.set("solo_urgente", "true");
    try {
      const res = await fetch(`/api/tcr?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.controlLoaded.tcr = true;
      const items = d.items || [];
      if (!items.length) {
        box.innerHTML = `<div class="parl-item"><div class="parl-item-title">Sin resoluciones coincidentes en el listado reciente.</div><div class="parl-item-links"><button type="button" class="btn-text-accent" id="btn-tcr-empty-ask">Buscar en el Asistente →</button></div></div>`;
        $("#btn-tcr-empty-ask")?.addEventListener("click", () => {
          askInNewThread(`Buscá resoluciones del Tribunal de Cuentas (TCR) sobre "${q || org || "observaciones recientes"}".`, "all");
        });
        return;
      }
      box.innerHTML = "";
      items.forEach((it) => {
        const card = document.createElement("article");
        card.className = "parl-item";
        card.innerHTML = `
          <div class="parl-item-meta">${esc(it.fecha || "Fecha s/d")}${it.es_pdf ? " · Documento oficial" : ""}</div>
          <div class="parl-item-title">${esc(it.titulo)}</div>
          <div class="parl-item-links">
            ${it.url ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-doc-read">Leer acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-tcr-ask">Explicar resolución →</button>
            ${it.url ? `<a href="${esc(safeUrl(it.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-tcr-ask")?.addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro qué trata y qué resuelve esta actuación del Tribunal de Cuentas: "${it.titulo}".`, "all");
        });
        if (it.url) {
          attachOfficialDocReader(card, ".btn-doc-read", it.url, it.titulo, "all", { openLabel: "Leer acá", closeLabel: "Ocultar" });
        }
        box.appendChild(card);
      });
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudieron cargar las resoluciones del TCR en este momento.</p>`;
    }
  }

  async function runUaipSearch() {
    const box = $("#uaip-list");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const params = new URLSearchParams({ limit: "12" });
    const q = ($("#uaip-q")?.value || "").trim();
    const tipo = ($("#uaip-tipo")?.value || "todos").trim();
    if (q) params.set("q", q);
    if (tipo) params.set("tipo", tipo);
    try {
      const res = await fetch(`/api/uaip?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.controlLoaded.uaip = true;
      const items = d.items || [];
      if (!items.length) {
        box.innerHTML = `<p class="surface-muted" style="margin:0;">Sin resultados en la normativa de la UAIP.</p>`;
        return;
      }
      box.innerHTML = "";
      items.forEach((it) => {
        const card = document.createElement("article");
        card.className = "parl-item";
        card.innerHTML = `
          <div class="parl-item-meta">${esc(it.tipo || "Normativa")}</div>
          <div class="parl-item-title">${esc(it.titulo)}</div>
          ${it.extracto ? `<p class="bjn-excerpt">${esc(it.extracto)}</p>` : ""}
          <div class="parl-item-links">
            ${it.url ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-doc-read">Leer acá</button>` : ""}
            <button type="button" class="btn-text-accent btn-uaip-ask">Explicar en claro →</button>
            ${it.url ? `<a href="${esc(safeUrl(it.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-uaip-ask")?.addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro el criterio de la UAIP en "${it.titulo}".`, "leyes");
        });
        if (it.url) {
          attachOfficialDocReader(card, ".btn-doc-read", it.url, it.titulo, "leyes", { openLabel: "Leer acá", closeLabel: "Ocultar" });
        }
        box.appendChild(card);
      });
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo consultar la UAIP en este momento.</p>`;
    }
  }

  async function runReservadaSearch() {
    const box = $("#reservada-list");
    const meta = $("#reservada-meta");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const params = new URLSearchParams({ incluir_reservada: "true", tipo: "reservada", limit: "15" });
    const q = ($("#reservada-q")?.value || "").trim();
    if (q) params.set("q", q);
    try {
      const res = await fetch(`/api/uaip?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.controlLoaded.reservada = true;
      const items = d.informacion_reservada || [];
      if (meta && d.total_reservada != null) {
        meta.textContent = `${fmtInt(d.total_reservada)} registros de información declarada reservada${q ? ` para "${q}"` : ""}.`;
      }
      if (!items.length) {
        box.innerHTML = `<p class="surface-muted" style="margin:0;">Sin registros de información reservada para "${esc(q)}".</p>`;
        return;
      }
      box.innerHTML = items.map((r) => `
        <article class="parl-item">
          <div class="parl-item-meta">${esc(r.organismo || r.inciso || "Organismo")}${r.anio_informe ? ` · ${esc(r.mes_informe ? `${r.mes_informe}/` : "")}${esc(r.anio_informe)}` : ""}${r.resolucion ? ` · Res. ${esc(r.resolucion)}` : ""}</div>
          <div class="parl-item-title">${esc(r.contenido_tematico || r.reserva || "Información clasificada")}</div>
          ${r.comentarios ? `<div class="parl-item-meta">${esc(r.comentarios)}</div>` : ""}
          <div class="parl-item-links">
            <button type="button" class="btn-text-accent btn-res-ask" data-org="${esc(r.organismo || r.inciso || "")}" data-tema="${esc(r.contenido_tematico || r.reserva || "")}">Consultar en el asistente →</button>
          </div>
        </article>`).join("");
      box.querySelectorAll(".btn-res-ask").forEach((b) => {
        b.addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro por qué ${b.dataset.org || "un organismo público"} puede declarar reservada la información sobre "${b.dataset.tema}" y cómo puedo reclamar si no corresponde según la Ley 18.381.`, "leyes");
        });
      });
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo cargar el registro de información reservada.</p>`;
    }
  }

  /* ==================== DECLARACIONES JURADAS (JUTEP) ==================== */
  function setJutepTab(tabName) {
    state.jutepTab = tabName;
    $$("[data-jutep-tab]").forEach((b) => {
      const active = b.dataset.jutepTab === tabName;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    runJutepSearch();
  }

  async function runJutepSearch() {
    const box = $("#jutep-list");
    const meta = $("#jutep-meta");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const params = new URLSearchParams({ tipo: state.jutepTab, limit: "20" });
    const q = ($("#jutep-q")?.value || "").trim();
    const anio = ($("#jutep-anio")?.value || "").trim();
    if (q) params.set("q", q);
    if (anio) params.set("anio", anio);
    try {
      const res = await fetch(`/api/jutep?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.jutepLoaded = true;
      if (meta) {
        meta.textContent = `${fmtInt(d.total_declaraciones_indice || 0)} declaraciones juradas y ${fmtInt(d.total_omisos_indice || 0)} registros de omisos indexados.`;
      }
      if (state.jutepTab === "omisos") {
        const items = d.omisos || [];
        if (!items.length) {
          box.innerHTML = `<p class="surface-muted" style="margin:0;">Sin coincidencias en el registro de omisos.</p>`;
          return;
        }
        box.innerHTML = items.map((o) => `
          <article class="parl-item">
            <div class="parl-item-meta">${esc(o.tipo_lista || "Omiso")}${o.anio ? ` · ${esc(o.anio)}` : ""}</div>
            <div class="parl-item-title">${esc(o.cargo_o_departamento || o.nombre || "Registro JUTEP")}</div>
            <div class="parl-item-meta">${esc(o.detalle || "")}</div>
            ${o.url_fuente ? `<div class="parl-item-links"><a href="${esc(safeUrl(o.url_fuente))}" target="_blank" rel="noopener noreferrer">Ver fuente oficial ↗</a></div>` : ""}
          </article>`).join("");
        return;
      }
      const items = d.declaraciones || [];
      if (!items.length) {
        box.innerHTML = `<p class="surface-muted" style="margin:0;">Sin declaraciones para "${esc(q)}".</p>`;
        return;
      }
      box.innerHTML = "";
      items.forEach((it) => {
        const card = document.createElement("article");
        card.className = "parl-item";
        const subParts = [it.cargo, it.organismo, it.anio ? String(it.anio) : ""].filter(Boolean);
        card.innerHTML = `
          <div class="parl-item-meta">${esc(subParts.join(" · ") || "Declaración jurada")}</div>
          <div class="parl-item-title">${esc(it.nombre || it.titulo_pagina || "Declaración oficial")}</div>
          <div class="parl-item-links">
            ${it.url_pdf ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-jutep-read">Ver declaración</button>` : ""}
            <button type="button" class="btn-text-accent btn-jutep-ask">Explicar</button>
            <a href="${esc(safeUrl(it.url_pdf || it.url_pagina))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-jutep-ask")?.addEventListener("click", () => {
          askInNewThread(`Buscá y explicame en lenguaje claro la declaración jurada de bienes e ingresos de ${it.nombre || ""}${it.cargo ? ` (${it.cargo})` : ""}${it.anio ? ` del año ${it.anio}` : ""}.`, "jutep");
        });
        if (it.url_pdf) {
          attachOfficialDocReader(card, ".btn-jutep-read", it.url_pdf, `Declaración jurada · ${it.nombre || ""}`, "jutep", { openLabel: "Ver declaración", kicker: subParts.join(" · ") });
        }
        box.appendChild(card);
      });
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo consultar el índice de la JUTEP en este momento.</p>`;
    }
  }

  /* ==================== JURISPRUDENCIA (PODER JUDICIAL) ==================== */
  async function runBjnSearch(qOverride = null, sedeOverride = null) {
    const box = $("#bjn-list");
    const meta = $("#bjn-meta");
    if (!box) return;
    const qInput = $("#bjn-q");
    const sedeSel = $("#bjn-sede");
    const q = (qOverride !== null ? qOverride : (qInput?.value || "")).trim() || "despido abusivo";
    const sede = (sedeOverride !== null ? sedeOverride : (sedeSel?.value || "")).trim();
    if (qInput && qOverride !== null) qInput.value = qOverride;
    if (sedeSel && sedeOverride !== null) sedeSel.value = sedeOverride;
    $$("[data-bjn-preset]").forEach((b) => b.classList.toggle("is-active", b.dataset.bjnPreset === q.toLowerCase()));
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const params = new URLSearchParams({ q, limit: "8" });
      if (sede) params.set("sede", sede);
      const res = await fetch(`/api/jurisprudencia?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.bjnLoaded = true;
      if (d.error) {
        if (meta) meta.textContent = "";
        box.innerHTML = `<div class="surface-card"><p class="surface-muted" style="margin:0;">${esc(d.error)}</p></div>`;
        return;
      }
      if (meta) {
        const prefix = d.total_aproximado ? "Más de " : "";
        meta.textContent = `${prefix}${fmtInt(d.total || 0)} sentencias encontradas para "${q}"${sede ? ` en ${sede}` : ""}.`;
      }
      const items = d.sentencias || [];
      if (!items.length) {
        box.innerHTML = `<p class="surface-muted" style="margin:0;">Sin sentencias para "${esc(q)}".</p>`;
        return;
      }
      box.innerHTML = "";
      items.forEach((s) => {
        const badges = [
          ...(s.materias || []).slice(0, 3),
          ...(s.importancia ? [`Importancia ${s.importancia.toLowerCase()}`] : []),
        ];
        const temas = (s.tematizaciones || []).filter(Boolean);
        const fullTxt = s.texto_completo || s.extracto || "";
        const card = document.createElement("article");
        card.className = "parl-item";
        card.innerHTML = `
          <div class="parl-item-meta">${esc(s.sede || "Sede judicial")} · Sentencia ${esc(s.numero || "S/N")} · ${esc(s.fecha || "")}${s.tipo ? ` · ${esc(s.tipo)}` : ""}</div>
          ${badges.length ? `<div class="bjn-tema-list">${badges.map((m) => `<span class="mono-pill">${esc(m)}</span>`).join("")}</div>` : ""}
          ${temas.length ? `<div class="parl-item-meta" style="margin-top:4px;">${temas.map((t) => esc(t)).join(" · ")}</div>` : ""}
          ${s.extracto ? `<p class="bjn-excerpt">${esc(s.extracto.slice(0, 420))}${s.extracto.length > 420 ? "…" : ""}</p>` : ""}
          <div class="parl-item-links">
            ${fullTxt ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-bjn-read">Leer sentencia</button>` : ""}
            <button type="button" class="btn-text-accent btn-bjn-ask">Explicar</button>
            <a href="${esc(safeUrl(s.url || "https://bjn.poderjudicial.gub.uy/"))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">BJN ↗</a>
          </div>
          <div class="doc-preview-box" hidden></div>
        `;
        card.querySelector(".btn-bjn-ask")?.addEventListener("click", () => {
          askInNewThread(`Explicame en lenguaje claro qué decidió la sentencia ${s.numero || ""} de ${s.sede || ""} (${s.fecha || ""}) sobre "${q}" y qué criterio judicial establece.`, "jurisprudencia");
        });
        const readBtn = card.querySelector(".btn-bjn-read");
        const bjnOpen = () => {
          const metaLine = [
            s.ficha ? `Ficha: ${s.ficha}` : "",
            s.procedimiento ? `Procedimiento: ${s.procedimiento}` : "",
            (s.firmantes || []).length ? `Firmantes: ${s.firmantes.join(", ")}` : "",
          ].filter(Boolean).join(" · ");
          openDocViewer({
            titulo: `Sentencia ${s.numero || "S/N"} · ${s.fecha || ""}`,
            kicker: s.sede || "Poder Judicial",
            url: s.url || "",
            text: `${metaLine ? metaLine + "\n\n" : ""}${fullTxt}${s.truncado ? "\n\n(…el texto sigue en el sitio oficial)" : ""}`,
          }, "jurisprudencia");
        };
        if (readBtn) {
          readBtn.addEventListener("click", (ev) => { ev.stopPropagation(); bjnOpen(); });
          card.classList.add("is-openable");
          card.addEventListener("click", (ev) => {
            if (ev.target.closest("a, button")) return;
            if (String(window.getSelection?.() || "").trim()) return;
            bjnOpen();
          });
        }
        box.appendChild(card);
      });
    } catch {
      if (meta) meta.textContent = "";
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo consultar la Base de Jurisprudencia Nacional en este momento.</p>`;
    }
  }

  /* ==================== FUENTES AL DÍA ==================== */
  function mapLiveSourceView(nombre) {
    const n = String(nombre || "").toLowerCase();
    if (n.includes("tarifas ute") || n.includes("sucive") || n.includes("rupe") || n.includes("cobertura de salud") || n.includes("centros educativos") || n.includes("seguridad") || n.includes("inumet")) return "servicios";
    if (n.includes("banco central") || n.includes("bps") || n.includes("combustibles") || n.includes("ine y mef")) return "calculadoras";
    if (n.includes("diario oficial") || n.includes("digesto")) return "digesto";
    if (n.includes("consejos de salarios") || n.includes("mtss")) return "salarios";
    if (n.includes("tribunal de cuentas") || n.includes("uaip")) return "control";
    if (n.includes("defensa del consumidor") || n.includes("sipc")) return "consumidor";
    if (n.includes("empleo público") || n.includes("uruguay concursa")) return "semana";
    if (n.includes("jurisprudencia") || n.includes("poder judicial")) return "jurisprudencia";
    if (n.includes("parlamento")) return "parlamento";
    if (n.includes("jutep")) return "jutep";
    return null;
  }

  function fmtFechaUy(isoStr) {
    if (!isoStr) return "Pendiente";
    try {
      const dt = new Date(isoStr);
      if (Number.isNaN(dt.getTime())) return isoStr;
      return dt.toLocaleString("es-UY", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return isoStr;
    }
  }

  async function loadFuentes(showToast = false) {
    const summary = $("#fuentes-summary");
    const liveGrid = $("#fuentes-live-grid");
    const syncGrid = $("#fuentes-sync-list");
    if (!liveGrid || !syncGrid) return;
    if (!state.fuentesLoaded) {
      liveGrid.innerHTML = `<div class="skeleton skeleton-card"></div>`;
      syncGrid.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    }
    try {
      const res = await fetch("/api/freshness");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await readJsonSafe(res);
      state.fuentesLoaded = true;
      const auto = d.auto_sync || {};
      const liveList = d.en_vivo || [];
      const syncList = d.sincronizadas || [];
      if ($("#fuentes-live-count")) $("#fuentes-live-count").textContent = String(liveList.length);
      if ($("#fuentes-sync-count")) $("#fuentes-sync-count").textContent = String(syncList.length);
      if (summary) {
        const chkTxt = auto.ultimo_chequeo ? `Último chequeo: ${fmtFechaUy(auto.ultimo_chequeo)}` : "Chequeo automático habilitado";
        const cTxt = d.compras_fecha_max ? ` · Compras estatales hasta ${d.compras_fecha_max}` : "";
        const intTxt = auto.intervalo_chequeo_min ? ` · Cada ${auto.intervalo_chequeo_min} min` : "";
        summary.innerHTML = `
          <span class="calc-summary-kicker">Actualización automática</span>
          <span class="calc-summary-value">${auto.enabled ? "Activa y funcionando" : "Modo manual"}</span>
          <span class="calc-summary-sub">${esc(chkTxt + intTxt + cTxt)}</span>
        `;
      }
      liveGrid.innerHTML = liveList.map((src) => {
        const target = mapLiveSourceView(src.fuente);
        return `
          <article class="fuente-card">
            <div class="fuente-card-head">
              <h3 class="fuente-card-title">${esc(src.fuente)}</h3>
              <span class="status-pill-ok"><span class="live-dot" aria-hidden="true"></span>En vivo</span>
            </div>
            ${target ? `<div><button type="button" class="btn-text-accent btn-fuente-open" data-target-view="${esc(target)}">Abrir sección →</button></div>` : ""}
          </article>`;
      }).join("");
      liveGrid.querySelectorAll(".btn-fuente-open").forEach((b) => {
        b.addEventListener("click", () => switchView(b.dataset.targetView));
      });
      syncGrid.innerHTML = syncList.map((src) => {
        const isOk = src.estado === "ok" || src.estado === "seeded";
        const isPend = src.estado === "pendiente";
        const pillCls = isOk ? "status-pill-ok" : "status-pill-warn";
        const pillLbl = isOk ? "Al día" : isPend ? "Pendiente" : "En revisión";
        return `
          <article class="fuente-card">
            <div class="fuente-card-head">
              <h3 class="fuente-card-title">${esc(src.fuente)}</h3>
              <span class="${pillCls}">${esc(pillLbl)}</span>
            </div>
            <div class="fuente-card-meta">
              <div><strong>${fmtInt(src.registros || 0)}</strong> registros · Frecuencia: ${esc(src.cadencia || "Periódica")}</div>
              <div>Actualizada: ${esc(fmtFechaUy(src.ultima_actualizacion))}</div>
            </div>
          </article>`;
      }).join("");
      if (showToast) toast("Estado de fuentes actualizado");
    } catch {
      if (summary) {
        summary.innerHTML = `
          <span class="calc-summary-kicker">Estado de fuentes</span>
          <span class="calc-summary-value">—</span>
          <span class="calc-summary-sub">No se pudo verificar el estado en este momento.</span>
        `;
      }
      if (!state.fuentesLoaded) {
        liveGrid.innerHTML = `<p class="surface-muted" style="margin:0;">Sin respuesta en este momento. Probá actualizar en unos segundos.</p>`;
        syncGrid.innerHTML = `<p class="surface-muted" style="margin:0;">Sin respuesta en este momento. Probá actualizar en unos segundos.</p>`;
      }
    }
  }

  /* ==================== HELPER SEGURO DE RESPUESTAS ==================== */
  async function readJsonSafe(res, fallbackMsg = "No se pudo completar la consulta en este momento.") {
    const raw = await res.text();
    let parsed = null;
    try {
      parsed = raw ? JSON.parse(raw) : {};
    } catch {
      parsed = null;
    }
    if (!parsed) {
      throw new Error(fallbackMsg);
    }
    return parsed;
  }

  function friendlyErr(err, fallbackMsg = "No se pudo completar la consulta en este momento.") {
    const msg = String(err?.message || "").trim();
    if (!msg) return fallbackMsg;
    if (/json|unexpected token|syntaxerror|failed to fetch|networkerror|load failed|http\s+\d{3}/i.test(msg)) {
      return fallbackMsg;
    }
    return msg;
  }

  /* ==================== LECTOR INLINE DE DOCUMENTOS OFICIALES ==================== */
  function fmtTableColLabel(col) {
    const raw = String(col || "").trim();
    const map = {
      "id.establecimientos": "ID",
      "razon.social": "Razón social",
      "nombre.sucursal": "Sucursal",
      "direccion": "Dirección",
      "ccz": "CCZ",
      "barrio": "Barrio",
      "cajas": "Cajas",
      "cadena": "Cadena",
      "departamento": "Departamento",
      "ciudad": "Ciudad",
    };
    if (map[raw.toLowerCase()]) return map[raw.toLowerCase()];
    const clean = raw.replace(/[._]+/g, " ").replace(/\s+/g, " ").trim();
    return clean ? clean.charAt(0).toUpperCase() + clean.slice(1) : raw;
  }

  function fmtTableCell(val) {
    if (val === null || val === undefined) return "—";
    const s = String(val).trim();
    if (!s || /^null$/i.test(s) || /^n\/a$/i.test(s)) return "—";
    return s;
  }

  function renderInlineTableHTML(campos, filas) {
    if (!filas || !filas.length) {
      return `<p class="surface-muted" style="margin:0;">Sin filas coincidentes en este registro.</p>`;
    }
    const cols = (campos && campos.length ? campos : Object.keys(filas[0])).slice(0, 8);
    return `
      <div class="inline-data-scroll">
        <table class="inline-data-table">
          <thead>
            <tr>${cols.map((c) => `<th>${esc(fmtTableColLabel(c))}</th>`).join("")}</tr>
          </thead>
          <tbody>
            ${filas.map((row) => `<tr>${cols.map((c) => `<td>${esc(fmtTableCell(row[c]))}</td>`).join("")}</tr>`).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  /* ==================== VISOR DE DOCUMENTOS (PDF real + páginas limpias) ==================== */
  const DV_ICONS = {
    back: `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg>`,
    close: `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>`,
    spark: `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.2 9.3 6.7 13.8 8 9.3 9.3 8 13.8 6.7 9.3 2.2 8 6.7 6.7 8 2.2Z"/></svg>`,
    text: `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M3 4h10M3 7h10M3 10h7M3 13h5"/></svg>`,
    doc: `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 2.2h5.2l3 3v8.6H4V2.2Z"/><path d="M9.2 2.2v3h3"/></svg>`,
    ext: `<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 3h4v4M13 3 7.5 8.5M11.5 9.5V13h-8.5V4.5H6.5"/></svg>`,
    download: `<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.5v8M4.8 7.5 8 10.7l3.2-3.2M3 13.2h10"/></svg>`,
    chev: `<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 3.5 4.5 4.5L6 12.5"/></svg>`,
  };

  const docViewer = { el: null, stack: [], current: null, scope: "all", reqId: 0, lastFocus: null };

  function dvIsPdfUrl(u) {
    try { return /\.pdf$/i.test(new URL(u).pathname); } catch { return false; }
  }
  function dvCanInlinePdf() {
    const coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    return navigator.pdfViewerEnabled !== false && !coarse && window.innerWidth >= 720;
  }
  function dvPdfSrc(u) { return `/api/documento/pdf?url=${encodeURIComponent(u)}`; }

  function ensureDocViewer() {
    if (docViewer.el) return docViewer.el;
    const el = document.createElement("div");
    el.className = "dv-overlay";
    el.id = "doc-viewer";
    el.hidden = true;
    el.innerHTML = `
      <div class="dv-panel" role="dialog" aria-modal="true" aria-labelledby="dv-title">
        <header class="dv-head">
          <button type="button" class="dv-icon dv-back" data-tip="Volver" aria-label="Volver">${DV_ICONS.back}</button>
          <div class="dv-titles">
            <span class="dv-kicker"></span>
            <h2 class="dv-title" id="dv-title"></h2>
          </div>
          <div class="dv-actions">
            <button type="button" class="dv-icon dv-toggle-text" data-tip="Ver como texto" aria-label="Ver como texto">${DV_ICONS.text}</button>
            <button type="button" class="dv-icon dv-explain" data-tip="Explicar en simple" aria-label="Explicar en simple">${DV_ICONS.spark}</button>
            <a class="dv-icon dv-original" data-tip="Ver en el sitio oficial" aria-label="Ver en el sitio oficial" target="_blank" rel="noopener noreferrer">${DV_ICONS.ext}</a>
            <button type="button" class="dv-icon dv-close" data-tip="Cerrar" aria-label="Cerrar">${DV_ICONS.close}</button>
          </div>
        </header>
        <div class="dv-body"></div>
      </div>`;
    document.body.appendChild(el);
    el.addEventListener("click", (ev) => { if (ev.target === el) closeDocViewer(); });
    el.querySelector(".dv-close").addEventListener("click", closeDocViewer);
    el.querySelector(".dv-back").addEventListener("click", () => {
      const prev = docViewer.stack.pop();
      if (prev) dvRender(prev, false);
    });
    el.querySelector(".dv-explain").addEventListener("click", () => {
      const cur = docViewer.current;
      if (!cur) return;
      const ref = cur.url ? `: ${cur.url}` : "";
      closeDocViewer();
      askInNewThread(`Leé y explicame en simple, como para cualquier vecino, qué dice este documento oficial ("${cur.titulo || "documento"}")${ref}`, docViewer.scope);
    });
    el.querySelector(".dv-toggle-text").addEventListener("click", () => {
      const cur = docViewer.current;
      if (!cur || !cur.url) return;
      const mode = cur.mode === "pdf" ? "pdftext" : "pdf";
      dvRender({ ...cur, mode }, false);
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && docViewer.el && !docViewer.el.hidden) closeDocViewer();
    });
    docViewer.el = el;
    return el;
  }

  function closeDocViewer() {
    if (!docViewer.el) return;
    docViewer.reqId++;
    docViewer.el.classList.remove("is-open");
    document.body.classList.remove("dv-lock");
    setTimeout(() => {
      if (!docViewer.el.classList.contains("is-open")) {
        docViewer.el.hidden = true;
        docViewer.el.querySelector(".dv-body").innerHTML = "";
      }
    }, 220);
    docViewer.stack = [];
    docViewer.current = null;
    docViewer.lastFocus?.focus?.();
  }

  /** Open the shared in-app viewer. item: { url, titulo, kicker, mode?, text? } */
  function openDocViewer(item, scope = "all") {
    const el = ensureDocViewer();
    docViewer.scope = scope || "all";
    docViewer.stack = [];
    docViewer.lastFocus = document.activeElement;
    el.hidden = false;
    document.body.classList.add("dv-lock");
    requestAnimationFrame(() => el.classList.add("is-open"));
    dvRender(item, false);
    setTimeout(() => el.querySelector(".dv-close")?.focus(), 60);
  }

  function dvPush(item) {
    if (docViewer.current) docViewer.stack.push(docViewer.current);
    dvRender(item, false);
  }

  function dvSetChrome(item) {
    const el = docViewer.el;
    el.querySelector(".dv-title").textContent = item.titulo || "Documento oficial";
    el.querySelector(".dv-kicker").textContent = item.kicker || "";
    el.querySelector(".dv-kicker").hidden = !item.kicker;
    el.querySelector(".dv-back").hidden = docViewer.stack.length === 0;
    const orig = el.querySelector(".dv-original");
    if (item.url) { orig.href = safeUrl(item.url); orig.hidden = false; } else { orig.hidden = true; }
    const tgl = el.querySelector(".dv-toggle-text");
    const isPdfish = item.mode === "pdf" || item.mode === "pdftext";
    tgl.hidden = !isPdfish;
    tgl.classList.toggle("is-active", item.mode === "pdftext");
    tgl.dataset.tip = item.mode === "pdftext" ? "Ver el PDF" : "Ver como texto";
    tgl.setAttribute("aria-label", tgl.dataset.tip);
    tgl.innerHTML = item.mode === "pdftext" ? DV_ICONS.doc : DV_ICONS.text;
  }

  function dvLoading(msg = "Abriendo…") {
    return `<div class="dv-loading"><span class="dv-spinner" aria-hidden="true"></span><span>${esc(msg)}</span></div>`;
  }

  function dvError(msg, url) {
    return `<div class="dv-empty">
      <p>${esc(msg)}</p>
      ${url ? `<a class="dv-link" href="${esc(safeUrl(url))}" target="_blank" rel="noopener noreferrer">Abrir en el sitio oficial ${DV_ICONS.ext}</a>` : ""}
    </div>`;
  }

  function dvParagraphs(text) {
    const blocks = String(text || "").split(/\n{2,}|\n(?=[A-ZÁÉÍÓÚÑ0-9][^\n]{0,80}\n)/).map((b) => b.trim()).filter(Boolean);
    return blocks.map((b) => `<p>${esc(b).replace(/\n/g, "<br>")}</p>`).join("");
  }

  async function dvRender(item, _unused) {
    ensureDocViewer();
    const body = docViewer.el.querySelector(".dv-body");
    const myReq = ++docViewer.reqId;
    let it = { ...item };
    if (!it.mode) {
      if (it.text != null) it.mode = "text";
      else if (it.url && dvIsPdfUrl(it.url)) it.mode = "pdf";
      else it.mode = "page";
    }
    docViewer.current = it;
    dvSetChrome(it);
    body.scrollTop = 0;
    body.className = "dv-body";

    if (it.mode === "text") {
      body.innerHTML = `<article class="dv-prose">${dvParagraphs(it.text)}</article>`;
      return;
    }

    if (it.mode === "pdf") {
      body.classList.add("is-pdf");
      if (dvCanInlinePdf()) {
        body.innerHTML = `${dvLoading("Abriendo el PDF…")}<iframe class="dv-pdf-frame" title="${esc(it.titulo || "Documento PDF")}" src="${esc(dvPdfSrc(it.url))}#view=FitH"></iframe>`;
        const fr = body.querySelector("iframe");
        fr.addEventListener("load", () => body.querySelector(".dv-loading")?.remove(), { once: true });
      } else {
        body.innerHTML = dvLoading("Abriendo el PDF…");
        dvRenderPdfJs(body, it.url, myReq);
      }
      return;
    }

    if (it.mode === "pdftext") {
      body.innerHTML = dvLoading("Pasando el documento a texto…");
      try {
        const resp = await fetch("/api/documento/leer", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: it.url, query: "" }),
        });
        const data = await readJsonSafe(resp);
        if (myReq !== docViewer.reqId) return;
        if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
        const txt = data.texto || data.extracto || "";
        body.innerHTML = txt
          ? `<article class="dv-prose">${data.paginas ? `<p class="dv-meta">${esc(data.paginas)} páginas</p>` : ""}${dvParagraphs(txt)}</article>`
          : dvError(data.nota || "Este documento no tiene texto legible (puede estar escaneado). Mirá el PDF.", "");
      } catch (err) {
        if (myReq !== docViewer.reqId) return;
        body.innerHTML = dvError(friendlyErr(err, "No se pudo pasar a texto este documento."), it.url);
      }
      return;
    }

    // mode === "page": clean structured view (documents first, short text after)
    body.innerHTML = dvLoading("Abriendo…");
    try {
      const params = new URLSearchParams({ url: it.url });
      if (it.page) params.set("page", String(it.page));
      const resp = await fetch(`/api/documento/vista?${params.toString()}`);
      const data = await readJsonSafe(resp);
      if (myReq !== docViewer.reqId) return;
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      if (data.tipo === "pdf") {
        dvRender({ ...it, url: data.url || it.url, mode: "pdf" }, false);
        return;
      }
      const docs = Array.isArray(data.documentos) ? data.documentos : [];
      const texto = String(data.texto || "").trim();
      // A page that is just a wrapper for one PDF → go straight to the PDF
      if (docs.length === 1 && texto.length < 280 && docs[0].tipo === "pdf" && !it.page) {
        dvRender({ url: docs[0].url, titulo: it.titulo || data.titulo || docs[0].titulo, kicker: it.kicker, mode: "pdf" }, false);
        return;
      }
      if (!it.titulo && data.titulo) { it.titulo = data.titulo; dvSetChrome(it); }
      const prevDocs = Array.isArray(it._docs) ? it._docs : [];
      const allDocs = prevDocs.concat(docs);
      it._docs = allDocs;
      const rows = allDocs.map((d, i) => {
        const meta = [d.fecha, d.detalle && d.detalle.toLowerCase() !== String(d.titulo || "").toLowerCase() ? d.detalle : "", d.tamano].filter(Boolean).join(" · ");
        return `<button type="button" class="dv-row" data-dv-doc="${i}">
          <span class="dv-row-icon">${DV_ICONS.doc}</span>
          <span class="dv-row-main">
            <span class="dv-row-title">${esc(d.titulo || "Documento")}</span>
            ${meta ? `<span class="dv-row-meta">${esc(meta)}</span>` : ""}
          </span>
          <span class="dv-row-chev">${DV_ICONS.chev}</span>
        </button>`;
      }).join("");
      body.innerHTML = `
        ${data.fecha ? `<p class="dv-meta">${esc(data.fecha)}</p>` : ""}
        ${allDocs.length ? `<div class="dv-section-label">${allDocs.length === 1 ? "1 documento" : `${allDocs.length} documentos`}</div><div class="dv-list">${rows}</div>` : ""}
        ${data.pagina_siguiente ? `<button type="button" class="dv-more">Ver más antiguos</button>` : ""}
        ${texto ? (allDocs.length
          ? `<details class="dv-details"><summary>Texto de la página</summary><article class="dv-prose">${dvParagraphs(texto)}</article></details>`
          : `<article class="dv-prose">${dvParagraphs(texto)}</article>`) : ""}
        ${!allDocs.length && !texto ? dvError("Esta página no tiene contenido para mostrar acá.", it.url) : ""}
      `;
      body.querySelectorAll("[data-dv-doc]").forEach((row) => {
        row.addEventListener("click", () => {
          const d = allDocs[Number(row.dataset.dvDoc)];
          if (!d) return;
          docViewer.current = { ...it, _docs: undefined, page: 0 };
          dvPush({ url: d.url, titulo: d.titulo, kicker: it.titulo || it.kicker || "", mode: d.tipo === "pdf" ? "pdf" : "page" });
        });
      });
      body.querySelector(".dv-more")?.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        btn.disabled = true;
        btn.textContent = "Cargando…";
        const keepScroll = body.scrollTop;
        await dvRender({ ...it, page: data.pagina_siguiente, _docs: allDocs }, false);
        body.scrollTop = keepScroll;
      });
    } catch (err) {
      if (myReq !== docViewer.reqId) return;
      body.innerHTML = dvError(friendlyErr(err, "No se pudo abrir este contenido acá."), it.url);
    }
  }

  let _pdfjsPromise = null;
  function loadPdfJs() {
    if (!_pdfjsPromise) {
      const base = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.4.168/build/";
      _pdfjsPromise = import(`${base}pdf.min.mjs`).then((mod) => {
        mod.GlobalWorkerOptions.workerSrc = `${base}pdf.worker.min.mjs`;
        return mod;
      }).catch((e) => { _pdfjsPromise = null; throw e; });
    }
    return _pdfjsPromise;
  }

  async function dvRenderPdfJs(body, url, myReq) {
    try {
      const pdfjs = await loadPdfJs();
      const doc = await pdfjs.getDocument({ url: dvPdfSrc(url) }).promise;
      if (myReq !== docViewer.reqId) return;
      body.innerHTML = `<div class="dv-pages"></div><p class="dv-meta dv-pages-count">${doc.numPages} ${doc.numPages === 1 ? "página" : "páginas"}</p>`;
      const wrap = body.querySelector(".dv-pages");
      const maxPages = Math.min(doc.numPages, 60);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const io = new IntersectionObserver((entries) => {
        entries.forEach(async (en) => {
          if (!en.isIntersecting || en.target.dataset.done) return;
          en.target.dataset.done = "1";
          io.unobserve(en.target);
          try {
            const page = await doc.getPage(Number(en.target.dataset.page));
            const cssW = wrap.clientWidth || 360;
            const vp0 = page.getViewport({ scale: 1 });
            const vp = page.getViewport({ scale: (cssW / vp0.width) * dpr });
            const canvas = document.createElement("canvas");
            canvas.width = vp.width; canvas.height = vp.height;
            canvas.style.width = "100%";
            en.target.style.aspectRatio = "";
            en.target.appendChild(canvas);
            await page.render({ canvasContext: canvas.getContext("2d"), viewport: vp }).promise;
          } catch { /* ignore one page */ }
        });
      }, { root: body, rootMargin: "600px 0px" });
      for (let i = 1; i <= maxPages; i++) {
        const ph = document.createElement("div");
        ph.className = "dv-page";
        ph.dataset.page = String(i);
        ph.style.aspectRatio = "1 / 1.414";
        wrap.appendChild(ph);
        io.observe(ph);
      }
    } catch {
      if (myReq !== docViewer.reqId) return;
      body.classList.remove("is-pdf");
      body.innerHTML = `<div class="dv-empty">
        <p>Tu navegador no puede mostrar el PDF acá adentro.</p>
        <div class="dv-empty-actions">
          <a class="dv-btn" href="${esc(dvPdfSrc(url))}" target="_blank" rel="noopener">${DV_ICONS.download} Abrir PDF</a>
          <button type="button" class="dv-btn dv-btn-quiet dv-as-text">${DV_ICONS.text} Ver como texto</button>
        </div>
      </div>`;
      body.querySelector(".dv-as-text")?.addEventListener("click", () => dvRender({ ...docViewer.current, mode: "pdftext" }, false));
    }
  }

  /** Wire a card button to the shared viewer (kept name/signature for all existing call sites). */
  function attachOfficialDocReader(card, btnSelector, url, titulo, scope = "all", opts = {}) {
    const readBtn = card?.querySelector(btnSelector);
    if (!readBtn || !url) return;
    if (opts.openLabel) readBtn.textContent = opts.openLabel;
    // The viewer already offers "Ver en el sitio oficial": hide the duplicate link on the card
    card.querySelectorAll("a.link-quiet-ext").forEach((a) => {
      if (a.getAttribute("href") === safeUrl(url) || /^original/i.test(a.textContent.trim())) a.classList.add("is-redundant");
    });
    const open = () => openDocViewer({ url, titulo, kicker: opts.kicker || "" }, scope);
    readBtn.addEventListener("click", (ev) => { ev.stopPropagation(); open(); });
    if (!card.dataset.dvOpenable) {
      card.dataset.dvOpenable = "1";
      card.classList.add("is-openable");
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("a, button, input, select, textarea, summary, label, .doc-preview-box")) return;
        if (window.getSelection && String(window.getSelection()).trim()) return;
        open();
      });
    }
  }

  /* ==================== CALCULADORAS: HOGAR (UTE, ALQUILER, SUCIVE) ==================== */
  let hogarCalcTimer = null;
  function setHogarMode(mode) {
    state.hogarMode = mode || "tarifa_ute";
    $$("[data-hogar-mode]").forEach((b) => {
      const active = b.dataset.hogarMode === state.hogarMode;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    $$(".hogar-mode-block").forEach((el) => {
      el.hidden = el.dataset.hogarBlock !== state.hogarMode;
    });
    calcHogar();
  }

  function scheduleHogarCalc() {
    clearTimeout(hogarCalcTimer);
    hogarCalcTimer = setTimeout(calcHogar, 260);
  }

  async function calcHogar() {
    const summary = $("#calc-hogar-summary");
    const grid = $("#calc-hogar-grid");
    if (!summary || !grid) return;
    const mode = state.hogarMode || "tarifa_ute";
    const body = { tipo: mode };
    if (mode === "tarifa_ute") {
      body.consumo_kwh = Math.max(0, Number($("#calc-ute-kwh")?.value || 0));
      body.potencia_kw = Math.max(1, Number($("#calc-ute-pot")?.value || 3.7));
      body.pct_punta = Math.max(0, Math.min(100, Number($("#calc-ute-punta")?.value || 25)));
    } else if (mode === "reajuste_alquiler") {
      body.alquiler_actual_uyu = Math.max(0, Number($("#calc-alq-actual")?.value || 0));
      body.regimen = $("#calc-alq-regimen")?.value || "ley_14219";
      const vRaw = ($("#calc-alq-var")?.value || "").trim();
      if (vRaw !== "" && Number.isFinite(Number(vRaw))) body.porcentaje_variacion = Number(vRaw);
    } else {
      body.unidades_ur = Math.max(0, Number($("#calc-suc-ur")?.value || 0));
      const pat = Number($("#calc-suc-pat")?.value || 0);
      if (pat > 0) body.patente_anual_uyu = pat;
    }

    summary.innerHTML = `<span class="calc-summary-kicker">Calculando…</span><span class="calc-summary-value">—</span><span class="calc-summary-sub">Consultando valores oficiales vigentes.</span>`;
    try {
      const res = await fetch("/api/calcular", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);

      if (mode === "tarifa_ute") {
        const recName = d.tarifa_recomendada === "doble_horario" ? "Doble Horario" : "Residencial Simple";
        summary.innerHTML = `
          <span class="calc-summary-kicker">Tarifa más conveniente · ${esc(d.tarifas_vigentes?.vigencia || "Pliego UTE 2026")}</span>
          <span class="calc-summary-value">${esc(recName)}</span>
          <span class="calc-summary-sub">Ahorro estimado: ${fmtUyuExact(d.ahorro_mensual_uyu)} / mes (${fmtUyuExact(d.ahorro_anual_uyu)} / año)</span>
        `;
        grid.innerHTML = `
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Residencial Simple</span>
            <span class="calc-stat-val">${fmtUyuExact(d.simple_total_uyu)}</span>
            <span class="calc-stat-sub">Incluye IVA 22% en energía y potencia</span>
          </div>
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Doble Horario</span>
            <span class="calc-stat-val">${fmtUyuExact(d.doble_horario_total_uyu)}</span>
            <span class="calc-stat-sub">${d.pct_punta_ingresado}% en Punta (${d.doble_horario_desglose?.kwh_punta_efectivos ?? 0} kWh)</span>
          </div>
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Cargo fijo (Simple / DH)</span>
            <span class="calc-stat-val">${fmtUyuExact(d.simple_desglose?.cargo_fijo_exento_iva)} / ${fmtUyuExact(d.doble_horario_desglose?.cargo_fijo_exento_iva)}</span>
            <span class="calc-stat-sub">Exonerado de IVA (Decreto 070/014)</span>
          </div>
        `;
      } else if (mode === "reajuste_alquiler") {
        summary.innerHTML = `
          <span class="calc-summary-kicker">Nuevo alquiler mensual estimado</span>
          <span class="calc-summary-value">${fmtUyuExact(d.nuevo_alquiler_uyu)}</span>
          <span class="calc-summary-sub">Aumento de ${fmtUyuExact(d.aumento_uyu)} (${d.variacion_aplicada_pct > 0 ? "+" : ""}${d.variacion_aplicada_pct}%) · ${esc(d.indice_usado || "")}</span>
        `;
        grid.innerHTML = `
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Alquiler actual</span>
            <span class="calc-stat-val">${fmtUyuExact(d.alquiler_actual_uyu)}</span>
            <span class="calc-stat-sub">${esc((d.leyes_referencia || [])[0] || "")}</span>
          </div>
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Variación aplicada</span>
            <span class="calc-stat-val">${d.variacion_aplicada_pct > 0 ? "+" : ""}${d.variacion_aplicada_pct}%</span>
            <span class="calc-stat-sub">+${fmtUyuExact(d.aumento_uyu)} / mes</span>
          </div>
        `;
      } else {
        const pat = d.patente || null;
        summary.innerHTML = `
          <span class="calc-summary-kicker">Multa equivalente en pesos (${d.unidades_ur} UR)</span>
          <span class="calc-summary-value">${fmtUyuExact(d.multa_uyu)}</span>
          <span class="calc-summary-sub">UR vigente: ${fmtUyuExact(d.ur_valor_uyu)} · Calendario SUCIVE ${esc(d.calendario_anio || "2026")}</span>
        `;
        const cuotas = (d.calendario_sucive || []).slice(0, 6);
        grid.innerHTML = `
          ${pat ? `
            <div class="calc-stat-card">
              <span class="calc-stat-lbl">Patente anual contado (-20%)</span>
              <span class="calc-stat-val">${fmtUyuExact(pat.pago_contado_anual_20pct_off_uyu)}</span>
              <span class="calc-stat-sub">Ahorrás ${fmtUyuExact(pat.ahorro_contado_uyu)} sobre ${fmtUyuExact(pat.anual_nominal_uyu)}</span>
            </div>
            <div class="calc-stat-card">
              <span class="calc-stat-lbl">Cuota bimestral en fecha (-10%)</span>
              <span class="calc-stat-val">${fmtUyuExact(pat.cuota_en_fecha_10pct_off_uyu)}</span>
              <span class="calc-stat-sub">Nominal: ${fmtUyuExact(pat.cuota_bimestral_nominal_uyu)}</span>
            </div>
          ` : ""}
          ${cuotas.length ? `
            <div class="calc-stat-card" style="grid-column:1 / -1;">
              <span class="calc-stat-lbl">Vencimientos SUCIVE ${esc(d.calendario_anio || "2026")}</span>
              <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px;">
                ${cuotas.map((c) => `<span class="mono-pill">${esc(c.cuota || c.nombre || "Cuota")}: ${esc(c.fecha || c.vencimiento || "")}</span>`).join("")}
              </div>
            </div>
          ` : ""}
        `;
      }
    } catch (err) {
      summary.innerHTML = `<span class="calc-summary-kicker">Error de cálculo</span><span class="calc-summary-value">—</span><span class="calc-summary-sub">${esc(friendlyErr(err, "No se pudo completar el cálculo."))}</span>`;
      grid.innerHTML = "";
    }
  }

  /* ==================== CALCULADORAS: JUBILACIÓN Y EMPRENDEDORES ==================== */
  let futuroCalcTimer = null;
  function setFuturoMode(mode) {
    state.futuroMode = mode || "edad_jubilatoria";
    $$("[data-futuro-mode]").forEach((b) => {
      const active = b.dataset.futuroMode === state.futuroMode;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    $$(".futuro-mode-block").forEach((el) => {
      el.hidden = el.dataset.futuroBlock !== state.futuroMode;
    });
    calcFuturo();
  }

  function scheduleFuturoCalc() {
    clearTimeout(futuroCalcTimer);
    futuroCalcTimer = setTimeout(calcFuturo, 260);
  }

  async function calcFuturo() {
    const summary = $("#calc-futuro-summary");
    const grid = $("#calc-futuro-grid");
    if (!summary || !grid) return;
    const mode = state.futuroMode || "edad_jubilatoria";
    const body = { tipo: mode };
    if (mode === "edad_jubilatoria") {
      body.anio_nacimiento = Math.round(Number($("#calc-jub-anio")?.value || 1976));
      body.anios_servicios = Math.max(0, Number($("#calc-jub-serv")?.value || 0));
      body.hijos_computados = Math.max(0, Math.min(5, Math.round(Number($("#calc-jub-hijos")?.value || 0))));
    } else {
      body.facturacion_mensual_uyu = Math.max(0, Number($("#calc-ind-fact")?.value || 0));
      body.actividad = $("#calc-ind-act")?.value || "comercio_oficio";
      body.hijos = Math.max(0, Math.round(Number($("#calc-ind-hijos")?.value || 0)));
    }

    summary.innerHTML = `<span class="calc-summary-kicker">Calculando…</span><span class="calc-summary-value">—</span><span class="calc-summary-sub">Aplicando normas vigentes…</span>`;
    try {
      const res = await fetch("/api/calcular", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);

      if (mode === "edad_jubilatoria") {
        summary.innerHTML = `
          <span class="calc-summary-kicker">${esc(d.regimen_aplicable || "Ley 20.130")}</span>
          <span class="calc-summary-value">${d.edad_minima_comun} años (${d.anio_estimado_retiro})</span>
          <span class="calc-summary-sub">Te faltan ${d.anios_para_edad_minima} años para la edad mínima · Servicios computados: ${d.servicios_totales_computados} años</span>
        `;
        grid.innerHTML = `
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Años aportados + hijos</span>
            <span class="calc-stat-val">${d.servicios_totales_computados} años</span>
            <span class="calc-stat-sub">${d.cumple_servicios_comun ? "Ya cumplís el mínimo de 30 años" : `Te faltan ${d.servicios_faltantes_para_30} años para los 30`}</span>
          </div>
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">Año estimado de retiro</span>
            <span class="calc-stat-val">${d.anio_estimado_retiro}</span>
            <span class="calc-stat-sub">Edad actual aprox.: ${d.edad_aprox_actual} años</span>
          </div>
          ${(d.opciones_anticipadas_y_avanzada || []).length ? `
            <div class="calc-stat-card" style="grid-column:1 / -1;">
              <span class="calc-stat-lbl">Otras opciones vigentes</span>
              <ul class="serv-steps-list">${d.opciones_anticipadas_y_avanzada.map((o) => `<li>${esc(o)}</li>`).join("")}</ul>
            </div>
          ` : ""}
        `;
      } else {
        summary.innerHTML = `
          <span class="calc-summary-kicker">Régimen inicial sugerido (orientativo)</span>
          <span class="calc-summary-value">${esc(d.regimen_sugerido || "Evaluar opciones")}</span>
          <span class="calc-summary-sub">Facturación anual: ${fmtUyuExact(d.facturacion_anual_uyu)} (${fmtInt(Math.round(d.facturacion_anual_ui || 0))} UI)</span>
        `;
        grid.innerHTML = (d.comparativa || []).map((r) => `
          <div class="calc-stat-card" style="${r.elegible ? "" : "opacity:0.65;"}">
            <span class="calc-stat-lbl">${esc(r.regimen)} ${r.elegible ? "· Elegible" : "· No aplica"}</span>
            <span class="calc-stat-val">${r.costo_mensual_estimado_uyu != null ? fmtUyuExact(r.costo_mensual_estimado_uyu) + "/mes" : "A evaluar"}</span>
            <span class="calc-stat-sub">${esc(r.elegible ? r.detalle : (r.motivo_no_elegible || r.detalle))}</span>
          </div>
        `).join("");
      }
    } catch (err) {
      summary.innerHTML = `<span class="calc-summary-kicker">Error de cálculo</span><span class="calc-summary-value">—</span><span class="calc-summary-sub">${esc(friendlyErr(err, "No se pudo completar el cálculo."))}</span>`;
      grid.innerHTML = "";
    }
  }

  /* ==================== ESCRITOS Y RECLAMOS ==================== */
  const ESCRITO_LABELS = {
    acceso_informacion: { org: "Organismo público destinatario", ph: "Ej.: Ministerio de Salud Pública", asuntoPh: "Ej.: Tiempos de espera en policlínicas 2026" },
    defensa_consumidor: { org: "Empresa o comercio", ph: "Ej.: Cadena de electrodomésticos", asuntoPh: "Ej.: Incumplimiento de garantía / cobro indebido" },
    reclamo_laboral: { org: "Nombre o razón social del empleador", ph: "Ej.: Empresa S.A.", asuntoPh: "Ej.: Reclamo de liquidación y despido" },
    peticion_administrativa: { org: "Organismo público destinatario", ph: "Ej.: Intendencia de Montevideo", asuntoPh: "Ej.: Solicitud formal al amparo del Art. 318" },
    reclamo_regulador: { org: "Empresa prestadora denunciada", ph: "Ej.: UTE, OSE, operador móvil, banco", asuntoPh: "Ej.: Sobrefacturación / falta de servicio" },
  };

  function setEscritoTipo(tipo) {
    state.escritoTipo = ESCRITO_LABELS[tipo] ? tipo : "acceso_informacion";
    $$("[data-escrito-tipo]").forEach((b) => {
      const active = b.dataset.escritoTipo === state.escritoTipo;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    const meta = ESCRITO_LABELS[state.escritoTipo];
    if ($("#esc-org-lbl")) $("#esc-org-lbl").textContent = meta.org;
    if ($("#esc-org")) $("#esc-org").placeholder = meta.ph;
    if ($("#esc-asunto")) $("#esc-asunto").placeholder = meta.asuntoPh;
    $$(".esc-regulador-only").forEach((el) => { el.hidden = state.escritoTipo !== "reclamo_regulador"; });
    $$(".esc-laboral-only").forEach((el) => { el.hidden = state.escritoTipo !== "reclamo_laboral"; });
  }

  async function generateEscrito() {
    const out = $("#escritos-result");
    if (!out) return;
    out.hidden = false;
    out.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    const payload = {
      tipo: state.escritoTipo || "acceso_informacion",
      organismo_o_empresa: ($("#esc-org")?.value || "").trim(),
      departamento: ($("#esc-depto")?.value || "Montevideo").trim() || "Montevideo",
      nombre_solicitante: ($("#esc-nombre")?.value || "").trim(),
      asunto: ($("#esc-asunto")?.value || "").trim(),
      hechos: ($("#esc-hechos")?.value || "").trim(),
      solicitud: ($("#esc-solicitud")?.value || "").trim(),
    };
    if (payload.tipo === "reclamo_regulador") {
      payload.sector = $("#esc-sector")?.value || "energia_agua";
    }
    if (payload.tipo === "reclamo_laboral") {
      const s = Number($("#esc-sueldo")?.value || 0);
      const aRaw = ($("#esc-anios")?.value || "").trim();
      if (s > 0) payload.sueldo_nominal_uyu = s;
      if (aRaw !== "" && Number.isFinite(Number(aRaw))) payload.anios_antiguedad = Number(aRaw);
      payload.meses_semestre = Math.max(1, Math.min(6, Math.round(Number($("#esc-meses")?.value || 6))));
    }
    try {
      const res = await fetch("/api/escritos/generar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);
      state.lastEscritoText = d.texto_escrito || d.borrador_texto || d.texto || "";
      state.lastEscritoTitle = d.titulo || "escrito-uruguay-claro";
      const plazos = d.plazos || {};
      const plazoBanner = plazos.vencimiento_base_texto
        ? `<div class="calc-summary-banner"><span class="calc-summary-kicker">Plazo legal calculado desde hoy</span><span class="calc-summary-value">${esc(plazos.vencimiento_base_texto)}</span><span class="calc-summary-sub">${plazos.plazo_base_habiles} días hábiles${plazos.vencimiento_prorroga_texto ? ` · Con prórroga (${plazos.plazo_prorroga_habiles} días): ${esc(plazos.vencimiento_prorroga_texto)}` : ""}</span></div>`
        : "";
      const leyes = (d.marco_legal || []).map((l) => `<span class="mono-pill">${esc(l)}</span>`).join("");
      const pasos = (d.siguientes_pasos || d.pasos_siguientes || d.pasos || []).map((p) => `<li>${esc(p)}</li>`).join("");
      out.innerHTML = `
        <div class="surface-card" style="display:flex;flex-direction:column;gap:14px;">
          <div class="surface-top-row" style="flex-wrap:wrap;gap:10px;">
            <div>
              <h2 class="surface-title">${esc(d.titulo || "Borrador listo")}</h2>
              ${d.canal_presentacion ? `<p class="surface-muted" style="margin:4px 0 0;">${esc(d.canal_presentacion)}</p>` : ""}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn-primary-modern" id="btn-escrito-copy">Copiar texto</button>
              <button type="button" class="btn-outline-modern" id="btn-escrito-dl">Descargar .txt</button>
              <button type="button" class="btn-outline-modern" id="btn-escrito-refine">Ajustar con el Asistente →</button>
            </div>
          </div>
          ${plazoBanner}
          ${leyes ? `<div class="bjn-tema-list">${leyes}</div>` : ""}
          <pre class="escrito-letter">${esc(state.lastEscritoText)}</pre>
          ${pasos ? `<div><h3 class="surface-title" style="font-size:14.5px;margin:0 0 6px;">Pasos para presentarlo</h3><ol class="serv-steps-list">${pasos}</ol></div>` : ""}
        </div>
      `;
      $("#btn-escrito-copy")?.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(state.lastEscritoText);
          toast("Borrador copiado");
        } catch {
          toast("No se pudo copiar automáticamente");
        }
      });
      $("#btn-escrito-dl")?.addEventListener("click", () => {
        const slug = String(state.lastEscritoTitle || "escrito").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48) || "escrito";
        const blob = new Blob([state.lastEscritoText], { type: "text/plain;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${slug}.txt`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1500);
        toast("Archivo descargado");
      });
      $("#btn-escrito-refine")?.addEventListener("click", () => {
        askInNewThread(`Revisá y mejorá en lenguaje claro y formal este borrador de ${d.titulo || "reclamo"} para ${payload.organismo_o_empresa || "el destinatario"}. Decime también si me conviene agregar algún comprobante:\n\n${state.lastEscritoText.slice(0, 1200)}`, "leyes");
      });
      out.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      out.innerHTML = `<div class="surface-card"><p class="surface-muted" style="margin:0;">${esc(friendlyErr(err, "No se pudo generar el borrador."))}</p></div>`;
    }
  }

  /* ==================== SERVICIOS Y PAÍS ==================== */
  function setServicioTab(tabName) {
    const valid = ["clima", "tarifas", "cobertura_salud", "educacion", "seguridad", "rupe"];
    const t = valid.includes(tabName) ? tabName : "clima";
    state.servicioTab = t;
    $$("[data-servicio-tab]").forEach((b) => {
      const active = b.dataset.servicioTab === t;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    valid.forEach((k) => {
      const panel = $(`#serv-panel-${k}`);
      if (panel) panel.hidden = k !== t;
    });
    if (t === "clima" && !state.servicioLoaded.clima) loadServClima();
    if (t === "tarifas" && !state.servicioLoaded.tarifas) loadServTarifas();
    if (t === "cobertura_salud" && !state.servicioLoaded.cobertura_salud) runServSalud();
    if (t === "educacion" && !state.servicioLoaded.educacion) runServAnep();
    if (t === "seguridad" && !state.servicioLoaded.seguridad) runServSeguridad();
    if (t === "rupe" && !state.servicioLoaded.rupe) runServRupe();
  }

  async function loadServClima(force = false) {
    const box = $("#serv-clima-box");
    if (!box) return;
    if (!state.servicioLoaded.clima || force) box.innerHTML = `<div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch("/api/servicios?categoria=clima");
      const d = await readJsonSafe(res);
      if (!res.ok || d.error) throw new Error(d.error || d.detail || `HTTP ${res.status}`);
      state.servicioLoaded.clima = true;
      const activo = Boolean(d.activo);
      box.innerHTML = `
        <div class="calc-summary-banner">
          <span class="calc-summary-kicker">${activo ? "Advertencia meteorológica vigente" : "Sin advertencias activas"}</span>
          <span class="calc-summary-value">${esc(d.titulo || "INUMET")}</span>
          <span class="calc-summary-sub">${esc(d.fecha_actualizacion || "Consultado en tiempo real desde inumet.gub.uy")}</span>
        </div>
        <p class="surface-muted" style="margin:10px 0 0;line-height:1.55;">${esc(d.texto || "")}</p>
        <div class="parl-item-links" style="margin-top:10px;">
          ${d.url_pdf ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-clima-read">Leer boletín acá</button>` : ""}
          <a href="${esc(safeUrl(d.url_fuente || "https://www.inumet.gub.uy/"))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">INUMET ↗</a>
          ${d.url_pdf ? `<a href="${esc(safeUrl(d.url_pdf))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">PDF ↗</a>` : ""}
        </div>
        <div class="doc-preview-box" hidden></div>
      `;
      if (d.url_pdf) {
        attachOfficialDocReader(box, ".btn-clima-read", d.url_pdf, d.titulo || "Boletín INUMET", "all", { openLabel: "Leer boletín acá", closeLabel: "Ocultar" });
      }
      if (force) toast("Estado del clima actualizado");
    } catch (err) {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">${esc(friendlyErr(err, "No se pudo consultar INUMET en este momento."))}</p>`;
    }
  }

  async function loadServTarifas() {
    const box = $("#serv-tarifas-box");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    try {
      const res = await fetch("/api/servicios?categoria=tarifas");
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);
      state.servicioLoaded.tarifas = true;
      const s = d.ute?.simple || {};
      const dh = d.ute?.doble_horario || {};
      const cuotas = d.sucive?.cuotas || [];
      const comb = d.combustibles?.ursea_ppi_consumidor || [];
      const canales = d.canales_oficiales || [];
      box.innerHTML = `
        <div class="calc-result-grid">
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">UTE Residencial Simple (${esc(d.ute?.vigencia || "2026")})</span>
            <span class="calc-stat-val">${esc(s.cargo_fijo != null ? fmtUyuExact(s.cargo_fijo) : "—")} fijo</span>
            <span class="calc-stat-sub">Potencia: ${esc(s.cargo_potencia_kw ?? "—")} $/kW · Energía desde ${esc(s.tramo1_precio ?? "—")} $/kWh</span>
          </div>
          <div class="calc-stat-card">
            <span class="calc-stat-lbl">UTE Doble Horario</span>
            <span class="calc-stat-val">${esc(dh.cargo_fijo != null ? fmtUyuExact(dh.cargo_fijo) : "—")} fijo</span>
            <span class="calc-stat-sub">Fuera de punta: ${esc(dh.fuera_punta_precio ?? "—")} · Punta: ${esc(dh.punta_precio ?? "—")} $/kWh</span>
          </div>
        </div>
        ${cuotas.length ? `
          <div style="margin-top:12px;">
            <h3 class="surface-title" style="font-size:14.5px;margin:0 0 8px;">Calendario SUCIVE ${esc(d.sucive?.anio || "2026")}</h3>
            <div style="display:flex;flex-wrap:wrap;gap:6px;">
              ${cuotas.map((c) => `<span class="mono-pill">${esc(c.cuota || c.nombre || "Cuota")}: ${esc(c.fecha || c.vencimiento || "")}</span>`).join("")}
            </div>
          </div>
        ` : ""}
        ${comb.length ? `
          <div style="margin-top:12px;">
            <h3 class="surface-title" style="font-size:14.5px;margin:0 0 8px;">Combustibles (referencia URSEA)</h3>
            <div style="display:flex;flex-wrap:wrap;gap:6px;">
              ${comb.slice(0, 6).map((c) => `<span class="mono-pill">${esc(c.producto || c.nombre || "")}: ${esc(c.precio_ppi_consumidor_uyu != null ? fmtUyuExact(c.precio_ppi_consumidor_uyu) : "—")}</span>`).join("")}
            </div>
          </div>
        ` : ""}
        <div class="parl-list" style="margin-top:12px;">
          ${canales.map((ch) => `
            <article class="parl-item">
              <div class="parl-item-title">${esc(ch.organismo)}</div>
              <div class="parl-item-meta">${esc(ch.detalle)}</div>
              <div class="parl-item-links"><a href="${esc(safeUrl(ch.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Sitio oficial ↗</a></div>
            </article>
          `).join("")}
        </div>
      `;
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudieron cargar las tarifas públicas en este momento.</p>`;
    }
  }

  async function runServSalud() {
    const box = $("#serv-salud-box");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const q = ($("#serv-salud-q")?.value || "").trim();
    const params = new URLSearchParams({ categoria: "cobertura_salud", limit: "12" });
    if (q) params.set("q", q);
    try {
      const res = await fetch(`/api/servicios?${params.toString()}`);
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);
      state.servicioLoaded.cobertura_salud = true;
      const items = d.prestaciones || [];
      const ftm = d.ftm_actualizaciones || [];
      box.innerHTML = `
        <p class="semana-meta" style="margin:0 0 8px;">${fmtInt(d.total_pias || 0)} prestaciones en el catálogo oficial del PIAS${q ? ` para "${esc(q)}"` : ""}.</p>
        <div class="parl-list">
          ${items.length ? items.map((p) => `
            <article class="parl-item">
              <div class="parl-item-meta">${esc([p.tipo, p.especialidad, p.cobertura_snis].filter(Boolean).join(" · ") || "Prestación SNIS")}</div>
              <div class="parl-item-title">${esc(p.nombre)}${p.sinonimo ? ` (${esc(p.sinonimo)})` : ""}</div>
              <div class="parl-item-links">
                <button type="button" class="btn-text-accent btn-serv-salud-ask" data-name="${esc(p.nombre)}">Consultar cobertura →</button>
                ${p.fnr_o_prestador ? `<a href="${esc(safeUrl(p.fnr_o_prestador))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">FNR ↗</a>` : ""}
              </div>
            </article>
          `).join("") : `<p class="surface-muted" style="margin:0;">Sin coincidencias en el PIAS para "${esc(q)}".</p>`}
        </div>
        ${ftm.length ? `
          <div style="margin-top:14px;">
            <h3 class="surface-title" style="font-size:14.5px;margin:0 0 8px;">Actualizaciones del Formulario Terapéutico (FTM)</h3>
            <div class="parl-list" id="serv-ftm-list"></div>
          </div>
        ` : ""}
      `;
      const ftmList = box.querySelector("#serv-ftm-list");
      if (ftmList) {
        ftm.slice(0, 5).forEach((n) => {
          const card = document.createElement("article");
          card.className = "parl-item";
          card.innerHTML = `
            <div class="parl-item-title">${esc(n.titulo)}</div>
            <div class="parl-item-links">
              ${n.url ? `<button type="button" class="btn-outline-modern doc-mini-btn btn-ftm-read">Leer ordenanza acá</button>` : ""}
              <button type="button" class="btn-text-accent btn-ftm-ask">Explicar →</button>
              ${n.url ? `<a href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener noreferrer" class="link-quiet-ext">Original ↗</a>` : ""}
            </div>
            <div class="doc-preview-box" hidden></div>
          `;
          card.querySelector(".btn-ftm-ask")?.addEventListener("click", () => {
            askInNewThread(`Explicame en lenguaje claro qué cambia esta actualización del FTM del MSP: "${n.titulo}".`, "salud");
          });
          if (n.url) {
            attachOfficialDocReader(card, ".btn-ftm-read", n.url, n.titulo, "salud", { openLabel: "Leer ordenanza acá", closeLabel: "Ocultar" });
          }
          ftmList.appendChild(card);
        });
      }
      box.querySelectorAll(".btn-serv-salud-ask").forEach((b) => {
        b.addEventListener("click", () => askInNewThread(`Explicame en lenguaje claro si "${b.dataset.name}" está cubierto por el SNIS (PIAS / FNR) en Uruguay y qué requisitos tiene.`, "salud"));
      });
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudo consultar la cobertura de salud en este momento.</p>`;
    }
  }

  async function runServAnep() {
    const box = $("#serv-anep-box");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const q = ($("#serv-anep-q")?.value || "").trim();
    const sub = $("#serv-anep-sub")?.value || "todos";
    const depto = ($("#serv-anep-depto")?.value || "").trim();
    const params = new URLSearchParams({ categoria: "educacion", subsistema: sub, limit: "15" });
    if (q) params.set("q", q);
    if (depto) params.set("departamento", depto);
    try {
      const res = await fetch(`/api/servicios?${params.toString()}`);
      const d = await readJsonSafe(res);
      if (!res.ok) throw new Error(d.detail || `HTTP ${res.status}`);
      state.servicioLoaded.educacion = true;
      const tot = d.totales_por_subsistema || {};
      const totParts = Object.entries(tot).map(([k, v]) => `${k.toUpperCase()}: ${fmtInt(v)}`);
      const centros = d.centros || [];
      box.innerHTML = `
        ${totParts.length ? `<p class="semana-meta" style="margin:0 0 8px;">${esc(totParts.join(" · "))}</p>` : ""}
        <div class="parl-list">
          ${centros.length ? centros.map((c) => `
            <article class="parl-item">
              <div class="parl-item-meta">${esc([c.subsistema, c.departamento, c.localidad || c.barrio].filter(Boolean).join(" · "))}</div>
              <div class="parl-item-title">${esc(c.nombre || "Centro educativo")}</div>
              <div class="parl-item-meta">${esc([c.direccion, c.telefono ? `Tel. ${c.telefono}` : "", c.correo].filter(Boolean).join(" · "))}</div>
            </article>
          `).join("") : `<p class="surface-muted" style="margin:0;">Sin centros encontrados con ese filtro.</p>`}
        </div>
      `;
    } catch {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">No se pudieron cargar los centros ANEP en este momento.</p>`;
    }
  }

  async function runServSeguridad() {
    const box = $("#serv-seg-box");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const tipo = $("#serv-seg-tipo")?.value || "homicidios";
    const depto = ($("#serv-seg-depto")?.value || "").trim();
    const params = new URLSearchParams({ categoria: "seguridad", tipo, limit: "12" });
    if (depto) params.set("departamento", depto);
    try {
      const res = await fetch(`/api/servicios?${params.toString()}`);
      const d = await readJsonSafe(res);
      if (!res.ok || d.error) throw new Error(d.error || d.detail || `HTTP ${res.status}`);
      state.servicioLoaded.seguridad = true;
      const anios = d.por_anio || [];
      const deptos = d.por_departamento || [];
      const muestra = d.muestra || [];
      box.innerHTML = `
        <div class="calc-summary-banner">
          <span class="calc-summary-kicker">${esc(d.fuente || "Ministerio del Interior")}</span>
          <span class="calc-summary-value">${fmtInt(d.total_registros || 0)} registros</span>
          <span class="calc-summary-sub">Alcance: ${esc(d.departamento || "Todo el país")}</span>
        </div>
        ${anios.length ? `
          <div style="margin-top:12px;">
            <h3 class="surface-title" style="font-size:14.5px;margin:0 0 8px;">Por año</h3>
            <div style="display:flex;flex-wrap:wrap;gap:6px;">
              ${anios.map((r) => `<span class="mono-pill">${esc(r.anio)}: ${fmtInt(r.cantidad)}</span>`).join("")}
            </div>
          </div>
        ` : ""}
        ${deptos.length ? `
          <div style="margin-top:12px;">
            <h3 class="surface-title" style="font-size:14.5px;margin:0 0 8px;">Departamentos con más registros</h3>
            <div style="display:flex;flex-wrap:wrap;gap:6px;">
              ${deptos.map((r) => `<span class="mono-pill">${esc(r.departamento)}: ${fmtInt(r.cantidad)}</span>`).join("")}
            </div>
          </div>
        ` : ""}
        ${muestra.length ? `
          <div class="parl-list" style="margin-top:12px;">
            ${muestra.slice(0, 6).map((m) => {
              if (tipo === "homicidios") {
                return `<article class="parl-item">
                  <div class="parl-item-meta">${esc([m.fecha || m.anio, m.departamento, m.jurisdiccion].filter(Boolean).join(" · "))}</div>
                  <div class="parl-item-title">${esc(m.lugar || m.motivo || "Registro oficial")}${m.estado ? ` · ${esc(m.estado)}` : ""}</div>
                </article>`;
              }
              const txt = Object.entries(m).slice(0, 5).map(([k, v]) => `${k}: ${v}`).join(" · ");
              return `<article class="parl-item"><div class="parl-item-meta">${esc(txt)}</div></article>`;
            }).join("")}
          </div>
        ` : ""}
      `;
    } catch (err) {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">${esc(friendlyErr(err, "No se pudieron consultar los datos de seguridad."))}</p>`;
    }
  }

  async function runServRupe() {
    const box = $("#serv-rupe-box");
    if (!box) return;
    box.innerHTML = `<div class="skeleton skeleton-card"></div><div class="skeleton skeleton-card"></div>`;
    const q = ($("#serv-rupe-q")?.value || "").trim();
    const estado = ($("#serv-rupe-estado")?.value || "").trim();
    const params = new URLSearchParams({ limit: "12" });
    if (q) params.set("q", q);
    if (estado) params.set("estado", estado);
    try {
      const res = await fetch(`/api/rupe?${params.toString()}`);
      const d = await readJsonSafe(res);
      if (!res.ok || d.error) throw new Error(d.error || d.detail || `HTTP ${res.status}`);
      state.servicioLoaded.rupe = true;
      const items = d.proveedores || [];
      box.innerHTML = `
        <p class="semana-meta" style="margin:0 0 8px;">${fmtInt(d.total_coincidentes || 0)} proveedores coincidentes · ${esc(d.corte || "RUPE 2026")}</p>
        <div class="parl-list">
          ${items.length ? items.map((p) => `
            <article class="parl-item">
              <div class="parl-item-meta">${esc([p.estado, p.rut_o_id ? `ID ${p.rut_o_id}` : "", p.departamento || p.pais].filter(Boolean).join(" · "))}</div>
              <div class="parl-item-title">${esc(p.nombre || "Proveedor")}</div>
              ${p.domicilio ? `<div class="parl-item-meta">${esc([p.domicilio, p.localidad].filter(Boolean).join(" · "))}</div>` : ""}
              ${p.compras_2026_count ? `<div class="parl-item-meta"><strong>${fmtInt(p.compras_2026_count)}</strong> adjudicaciones 2026 · ${fmtUyuShort(p.compras_2026_total_uyu || 0)}</div>` : ""}
              <div class="parl-item-links">
                <button type="button" class="btn-text-accent btn-rupe-ask" data-name="${esc(p.nombre || "")}" data-rut="${esc(p.rut_o_id || "")}">Ver compras y perfil →</button>
              </div>
            </article>
          `).join("") : `<p class="surface-muted" style="margin:0;">Sin proveedores encontrados para "${esc(q)}".</p>`}
        </div>
      `;
      box.querySelectorAll(".btn-rupe-ask").forEach((b) => {
        b.addEventListener("click", () => askInNewThread(`Buscá el estado en RUPE y las compras estatales adjudicadas a "${b.dataset.name}"${b.dataset.rut ? ` (${b.dataset.rut})` : ""}.`, "compras"));
      });
    } catch (err) {
      box.innerHTML = `<p class="surface-muted" style="margin:0;">${esc(friendlyErr(err, "No se pudo consultar el registro RUPE."))}</p>`;
    }
  }

  /* ==================== INIT ==================== */
  function init() {
    loadThreads();
    loadWatchedTopics();
    renderHistory();
    renderWatchedTopics();
    if (state.watchedTopics.length) refreshWatchedTopics();
    placeComposer(false);
    updateSubmitState();
    initVoiceInput();
    initTextSelectionPopover();

    // Watched topics add controls
    $("#btn-watched-add")?.addEventListener("click", () => {
      const row = $("#watched-add-row");
      if (!row) return;
      row.hidden = !row.hidden;
      if (!row.hidden) $("#watched-add-input")?.focus();
    });
    const addWatchedFromInput = () => {
      const inp = $("#watched-add-input");
      const val = (inp?.value || "").trim();
      if (val.length < 2) return;
      toggleWatchTopic(val);
      if (inp) inp.value = "";
      const row = $("#watched-add-row");
      if (row) row.hidden = true;
    };
    $("#btn-watched-save")?.addEventListener("click", addWatchedFromInput);
    $("#watched-add-input")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); addWatchedFromInput(); }
      else if (e.key === "Escape") { const row = $("#watched-add-row"); if (row) row.hidden = true; }
    });

    // Responsive composer placement on viewport resize
    const mq = window.matchMedia("(min-width: 1024px)");
    mq.addEventListener?.("change", () => placeComposer(Boolean(getActiveThread())));

    // Drawer controls
    $("#btn-open-drawer")?.addEventListener("click", toggleDrawer);
    $("#btn-close-drawer")?.addEventListener("click", closeDrawer);
    $("#drawer-backdrop")?.addEventListener("click", closeDrawer);

    // Brand / new thread (brand returns to Hub home when available)
    const goHubHome = () => {
      closeDrawer();
      if (window.__ucHub && typeof window.__ucHub.goHome === "function") {
        window.__ucHub.goHome();
      } else {
        startNewThread();
      }
    };
    window.__ucSwitchView = switchView;
    $("#brand-home")?.addEventListener("click", goHubHome);
    $("#btn-topbar-brand")?.addEventListener("click", goHubHome);
    $("#btn-mobile-brand")?.addEventListener("click", goHubHome);
    $("#btn-new-thread")?.addEventListener("click", startNewThread);
    $("#btn-topbar-new")?.addEventListener("click", startNewThread);
    $("#btn-mobile-new")?.addEventListener("click", startNewThread);

    // View navigation
    $$("[data-view]").forEach((btn) => btn.addEventListener("click", () => switchView(btn.dataset.view)));

    // Theme toggles
    $("#btn-theme-toggle")?.addEventListener("click", toggleTheme);
    $("#btn-topbar-theme")?.addEventListener("click", toggleTheme);

    // Quick search palette
    $("#btn-open-cmd-sidebar")?.addEventListener("click", openCmdPalette);
    $("#cmd-palette")?.addEventListener("click", (e) => { if (e.target === $("#cmd-palette")) closeCmdPalette(); });
    $("#cmd-input")?.addEventListener("input", () => { state.cmdSelected = 0; renderCmdResults(); });
    $("#cmd-input")?.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        state.cmdSelected = Math.min(state.cmdItems.length - 1, state.cmdSelected + 1);
        renderCmdResults();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        state.cmdSelected = Math.max(0, state.cmdSelected - 1);
        renderCmdResults();
      } else if (e.key === "Enter") {
        e.preventDefault();
        const entry = state.cmdItems[state.cmdSelected];
        closeCmdPalette();
        if (entry) entry.run();
      }
    });

    // Continue last thread
    $("#continue-last-pill")?.addEventListener("click", () => {
      if (state.threads[0]) openThread(state.threads[0].id);
    });

    // Scroll to bottom
    const scroller = $("#assistant-scroll");
    scroller?.addEventListener("scroll", () => {
      if (!getActiveThread()) return;
      const dist = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight;
      $("#btn-scroll-bottom").hidden = dist < 220;
    });
    $("#btn-scroll-bottom")?.addEventListener("click", () =>
      scroller.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" })
    );

    // Composer & scope popover + depth picker
    $("#btn-scope-trigger")?.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleScopeMenu();
    });
    $$(".depth-pill").forEach((b) =>
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        setDepth(b.dataset.depth);
      })
    );
    $$(".scope-option").forEach((b) =>
      b.addEventListener("click", () => setScope(b.dataset.scope))
    );
    $("#active-scope-chip")?.addEventListener("click", () => {
      setDepth("auto");
      setScope("all");
    });
    $("#btn-topbar-more")?.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleTopbarMore();
    });
    document.addEventListener("click", (e) => {
      if (state.scopeMenuOpen && !e.target.closest("#scope-popover") && !e.target.closest("#btn-scope-trigger")) {
        closeScopeMenu();
      }
      if (state.slashOpen && !e.target.closest("#slash-popover") && !e.target.closest("#prompt-input")) {
        closeSlashMenu(false);
      }
      if (state.topbarMoreOpen && !e.target.closest(".topbar-more-wrap")) {
        closeTopbarMore();
      }
      if (!e.target.closest(".share-wrap")) {
        closeAllSharePopovers();
      }
    });

    const promptInput = $("#prompt-input");
    let _suppressEnterNewlineUntil = 0;
    promptInput?.addEventListener("beforeinput", (e) => {
      if (
        (e.inputType === "insertLineBreak" || e.inputType === "insertParagraph") &&
        Date.now() < _suppressEnterNewlineUntil
      ) {
        e.preventDefault();
      }
    });
    promptInput?.addEventListener("input", () => {
      if (Date.now() < _suppressEnterNewlineUntil && promptInput.value === "\n") {
        promptInput.value = "";
      }
      autoResizeTextarea();
      syncSlashMenuFromInput();
    });
    promptInput?.addEventListener("click", syncSlashMenuFromInput);
    promptInput?.addEventListener("keyup", (e) => {
      if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
        syncSlashMenuFromInput();
      }
    });
    promptInput?.addEventListener("keydown", (e) => {
      if (state.slashOpen) {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          moveSlashSelection(1);
          return;
        }
        if (e.key === "ArrowUp") {
          e.preventDefault();
          moveSlashSelection(-1);
          return;
        }
        if (e.key === "Tab" && state.slashItems.length) {
          e.preventDefault();
          applySlashCommand(state.slashItems[state.slashSelected]);
          return;
        }
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          e.stopPropagation();
          _suppressEnterNewlineUntil = Date.now() + 180;
          if (state.slashItems.length) {
            applySlashCommand(state.slashItems[state.slashSelected]);
          } else {
            closeSlashMenu(false);
          }
          return;
        }
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          closeSlashMenu(true);
          return;
        }
      }
      if (
        e.key === "Backspace" &&
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey &&
        promptInput.selectionStart === 0 &&
        promptInput.selectionEnd === 0
      ) {
        if (state.depth !== "auto") {
          e.preventDefault();
          setDepth("auto");
          return;
        }
        if (state.scope !== "all") {
          e.preventDefault();
          setScope("all");
          return;
        }
      }
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        _suppressEnterNewlineUntil = Date.now() + 180;
        if (!state.isStreaming) handleComposerSubmit();
      }
    });
    $("#btn-submit")?.addEventListener("click", () => {
      if (state.isStreaming) stopStreaming();
      else handleComposerSubmit();
    });

    // Starter suggestions (desktop rows + mobile chips)
    $$(".starter-row, .starter-chip").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (btn.dataset.scope) setScope(btn.dataset.scope);
        submitQuery(btn.dataset.question, "simple");
      })
    );

    // Inspector drawer
    $("#btn-close-inspector")?.addEventListener("click", closeInspector);
    $("#inspector-backdrop")?.addEventListener("click", closeInspector);

    // Global keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if ($("#cmd-palette").hidden) openCmdPalette();
        else closeCmdPalette();
      } else if (e.key === "Escape") {
        closeAllSharePopovers();
        if (state.slashOpen) closeSlashMenu(true);
        else if (!$("#cmd-palette").hidden) closeCmdPalette();
        else if (state.scopeMenuOpen) closeScopeMenu();
        else if (state.topbarMoreOpen) closeTopbarMore();
        else if (state.inspectorOpen) closeInspector();
        else closeDrawer();
      }
    });

    // Explorers
    $("#btn-laws-back")?.addEventListener("click", () => $(".laws-split")?.classList.remove("has-selected"));
    $("#global-laws-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runGlobalLawsSearch($("#global-laws-search-input").value); });
    $("#laws-filter-input")?.addEventListener("input", (e) => renderNormasList(e.target.value));
    $("#reader-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); if (state.activeNormaId) selectNorma(state.activeNormaId, $("#reader-search-input").value); });
    $("#reader-search-reset")?.addEventListener("click", () => { $("#reader-search-input").value = ""; if (state.activeNormaId) selectNorma(state.activeNormaId, ""); });

    $$(".year-seg").forEach((b) => b.addEventListener("click", () => loadBudgetSummary(Number(b.dataset.year))));
    $("#btn-ask-areas")?.addEventListener("click", () => askInNewThread(`Cómo se distribuye el Presupuesto Nacional ${state.budgetYear} por áreas programáticas (las 6 principales con montos y porcentajes).`, "presupuesto"));
    $("#btn-ask-inst")?.addEventListener("click", () => askInNewThread(`¿Cuáles son las instituciones con mayor presupuesto en ${state.budgetYear} y qué explica esos montos?`, "presupuesto"));
    $("#budget-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runBudgetSearch($("#budget-search-input").value.trim()); });

    $("#catalog-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runCatalogSearch($("#catalog-search-input").value.trim(), $("#catalog-transparencia-toggle").checked); });
    $("#catalog-transparencia-toggle")?.addEventListener("change", () => runCatalogSearch($("#catalog-search-input").value.trim(), $("#catalog-transparencia-toggle").checked));

    $("#btn-ask-parl-sueldos")?.addEventListener("click", () => askInNewThread("¿Cuánto cobran el Presidente, los Ministros, el Vicepresidente, los Senadores y los Diputados en Uruguay? Mostrá sueldo básico y gastos de representación.", "all"));
    $("#parl-proyectos-form")?.addEventListener("submit", (e) => { e.preventDefault(); runParlProyectos($("#parl-proyectos-input").value.trim()); });
    $("#parl-pedidos-form")?.addEventListener("submit", (e) => { e.preventDefault(); runParlPedidos($("#parl-pedidos-input").value.trim()); });
    $("#parl-diputados-form")?.addEventListener("submit", (e) => { e.preventDefault(); runParlDiputados($("#parl-diputados-input").value.trim(), state.parlPartido || ""); });

    // Esta semana
    $("#btn-semana-refresh")?.addEventListener("click", () => loadSemana(true));
    $$("[data-semana-tab]").forEach((b) => b.addEventListener("click", () => renderSemanaList(b.dataset.semanaTab)));

    // Calculadoras
    $$("[data-calc-tab]").forEach((b) => b.addEventListener("click", () => setCalcTab(b.dataset.calcTab)));
    $("#calc-tax-amount")?.addEventListener("input", () => {
      const val = String(Math.round(Number($("#calc-tax-amount").value || 0)));
      $$("[data-tax-preset]").forEach((b) => b.classList.toggle("is-active", b.dataset.taxPreset === val));
      renderTaxBreakdown();
    });
    $$("[data-tax-preset]").forEach((b) => b.addEventListener("click", () => {
      $("#calc-tax-amount").value = b.dataset.taxPreset;
      $$("[data-tax-preset]").forEach((x) => x.classList.toggle("is-active", x === b));
      renderTaxBreakdown();
    }));
    $$("[data-tax-period]").forEach((b) => b.addEventListener("click", () => {
      state.taxPeriod = b.dataset.taxPeriod;
      $$("[data-tax-period]").forEach((x) => x.classList.toggle("is-active", x === b));
      renderTaxBreakdown();
    }));
    $("#btn-calc-tax-ask")?.addEventListener("click", () => askInNewThread("¿Cómo se distribuye el Presupuesto Nacional 2026 por áreas programáticas y cuáles son las 6 principales?", "presupuesto"));

    $$("[data-sueldo-mode]").forEach((b) => b.addEventListener("click", () => {
      state.sueldoMode = b.dataset.sueldoMode;
      $$("[data-sueldo-mode]").forEach((x) => x.classList.toggle("is-active", x === b));
      calcSueldoLiquido();
    }));
    $("#calc-sueldo-nominal")?.addEventListener("input", () => {
      const val = String(Math.round(Number($("#calc-sueldo-nominal").value || 0)));
      $$("[data-sueldo-preset]").forEach((b) => b.classList.toggle("is-active", b.dataset.sueldoPreset === val));
      scheduleSueldoCalc();
    });
    ["#calc-sueldo-hijos", "#calc-sueldo-hipoteca"].forEach((sel) => {
      $(sel)?.addEventListener("input", scheduleSueldoCalc);
    });
    $("#calc-sueldo-conyuge")?.addEventListener("change", calcSueldoLiquido);
    $$("[data-sueldo-preset]").forEach((b) => b.addEventListener("click", () => {
      if ($("#calc-sueldo-nominal")) $("#calc-sueldo-nominal").value = b.dataset.sueldoPreset;
      $$("[data-sueldo-preset]").forEach((x) => x.classList.toggle("is-active", x === b));
      calcSueldoLiquido();
    }));
    $("#btn-calc-sueldo-ask")?.addEventListener("click", () => {
      const nominal = Math.max(0, Math.round(Number($("#calc-sueldo-nominal")?.value || 80000)));
      const hijos = Math.max(0, Math.round(Number($("#calc-sueldo-hijos")?.value || 0)));
      const conyuge = Boolean($("#calc-sueldo-conyuge")?.checked);
      const q = state.sueldoMode === "iass"
        ? `Explicame en lenguaje claro cuánto pago de IASS si mi jubilación nominal es de $U ${nominal.toLocaleString("es-UY")} por mes.`
        : `Explicame en lenguaje claro cómo se compone mi sueldo líquido si cobro $U ${nominal.toLocaleString("es-UY")} nominales${hijos > 0 ? `, con ${hijos} hijo${hijos === 1 ? "" : "s"} a cargo` : ""}${conyuge ? " y cónyuge a cargo" : ""}.`;
      askInNewThread(q, "all");
    });

    $$("[data-biz-type]").forEach((b) => b.addEventListener("click", () => {
      state.bizType = b.dataset.bizType;
      $$("[data-biz-type]").forEach((x) => x.classList.toggle("is-active", x === b));
      calcBusinessDays();
    }));
    $("#calc-biz-start")?.addEventListener("input", calcBusinessDays);
    $("#calc-biz-days")?.addEventListener("input", () => {
      const val = String(Math.round(Number($("#calc-biz-days").value || 0)));
      $$("[data-biz-preset]").forEach((b) => b.classList.toggle("is-active", b.dataset.bizPreset === val));
      calcBusinessDays();
    });
    $$("[data-biz-preset]").forEach((b) => b.addEventListener("click", () => {
      $("#calc-biz-days").value = b.dataset.bizPreset;
      $$("[data-biz-preset]").forEach((x) => x.classList.toggle("is-active", x === b));
      calcBusinessDays();
    }));
    $("#btn-calc-biz-ask")?.addEventListener("click", () => askInNewThread("¿Qué pasa si un organismo público no contesta mi pedido de acceso a la información pública dentro de los 20 días hábiles?", "leyes"));

    ["#calc-lab-salary", "#calc-lab-years", "#calc-lab-months"].forEach((sel) => {
      $(sel)?.addEventListener("input", calcLabor);
    });
    $("#btn-calc-lab-ask")?.addEventListener("click", () => askInNewThread("¿Cuáles son mis derechos laborales básicos en Uruguay sobre aguinaldo, licencia anual, salario vacacional y despido?", "leyes"));

    $("#calc-bcu-amount")?.addEventListener("input", () => {
      const key = `${Math.round(Number($("#calc-bcu-amount").value || 0))}:${($("#calc-bcu-unit")?.value || "UI").toUpperCase()}`;
      $$("[data-bcu-preset]").forEach((b) => b.classList.toggle("is-active", b.dataset.bcuPreset === key));
      renderBcuConverter();
    });
    $("#calc-bcu-unit")?.addEventListener("change", () => {
      const key = `${Math.round(Number($("#calc-bcu-amount").value || 0))}:${($("#calc-bcu-unit").value || "UI").toUpperCase()}`;
      $$("[data-bcu-preset]").forEach((b) => b.classList.toggle("is-active", b.dataset.bcuPreset === key));
      renderBcuConverter();
    });
    $$("[data-bcu-preset]").forEach((b) => b.addEventListener("click", () => {
      const [amt, unit] = (b.dataset.bcuPreset || "100:UI").split(":");
      if ($("#calc-bcu-amount")) $("#calc-bcu-amount").value = amt;
      if ($("#calc-bcu-unit")) $("#calc-bcu-unit").value = unit;
      $$("[data-bcu-preset]").forEach((x) => x.classList.toggle("is-active", x === b));
      renderBcuConverter();
    }));
    $("#btn-calc-eco-ask")?.addEventListener("click", () => askInNewThread("¿Cómo están hoy el dólar, la UI, la UR, la inflación (IPC), los salarios (IMS) y el resultado fiscal en Uruguay?", "economia"));

    $$(".salud-sel").forEach((sel) => sel.addEventListener("change", renderSaludComparator));
    $("#btn-calc-salud-ask")?.addEventListener("click", () => {
      const list = state.saludData?.prestadores || [];
      const byId = new Map(list.map((p) => [p.id_institucion, p.nombre]));
      const names = [$("#salud-sel-0")?.value, $("#salud-sel-1")?.value, $("#salud-sel-2")?.value]
        .filter((id, i, arr) => id && arr.indexOf(id) === i)
        .map((id) => byId.get(id))
        .filter(Boolean);
      const q = names.length >= 2
        ? `Compará en lenguaje claro a ${names.join(", ")} según los datos del MSP (tiempos de espera, precios de tickets y órdenes, y cantidad de usuarios).`
        : "¿Cómo se comparan las principales mutualistas y ASSE en Uruguay según el MSP?";
      askInNewThread(q, "salud");
    });

    // Digesto IMPO en vivo
    $("#digesto-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      $$("[data-digesto-preset]").forEach((x) => x.classList.remove("is-active"));
      runDigestoLookup({
        q: ($("#digesto-query")?.value || "").trim(),
        tipo: $("#digesto-tipo")?.value || "",
        nro: ($("#digesto-nro")?.value || "").trim(),
        anio: ($("#digesto-anio")?.value || "").trim(),
        articulo: ($("#digesto-articulo")?.value || "").trim(),
      });
    });
    $$("[data-digesto-preset]").forEach((b) => b.addEventListener("click", () => {
      const [tipo, nro, anio] = (b.dataset.digestoPreset || "").split("|");
      if ($("#digesto-tipo")) $("#digesto-tipo").value = tipo || "leyes";
      if ($("#digesto-nro")) $("#digesto-nro").value = nro || "";
      if ($("#digesto-anio")) $("#digesto-anio").value = anio || "";
      if ($("#digesto-articulo")) $("#digesto-articulo").value = "";
      if ($("#digesto-query")) $("#digesto-query").value = "";
      $$("[data-digesto-preset]").forEach((x) => x.classList.toggle("is-active", x === b));
      runDigestoLookup({ tipo, nro, anio });
    }));

    // Consejos de Salarios (MTSS)
    $("#salarios-search-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      loadSalariosCatalog(($("#salarios-search-input")?.value || "").trim());
    });
    $("#btn-salarios-reset")?.addEventListener("click", () => {
      if ($("#salarios-search-input")) $("#salarios-search-input").value = "";
      loadSalariosCatalog("");
    });
    $("#btn-salarios-ask")?.addEventListener("click", () => {
      askInNewThread("Ayudame a identificar qué grupo de los Consejos de Salarios (MTSS) me corresponde según mi trabajo en Uruguay y cómo consultar mi laudo y aumento salarial.", "all");
    });

    // Precios y Consumidor (SIPC 2026 / MEF)
    $("#cons-search-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const q = ($("#cons-search-input")?.value || "").trim();
      $$("[data-cons-preset]").forEach((x) => x.classList.toggle("is-active", x.dataset.consPreset === q.toLowerCase()));
      runConsumidorSearch(q);
    });
    $("#cons-estab-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      runConsumidorEstablecimientos(($("#cons-estab-input")?.value || "").trim());
    });
    $$("[data-cons-preset]").forEach((b) => b.addEventListener("click", () => {
      const q = b.dataset.consPreset || "";
      if ($("#cons-search-input")) $("#cons-search-input").value = q;
      $$("[data-cons-preset]").forEach((x) => x.classList.toggle("is-active", x === b));
      runConsumidorSearch(q);
    }));
    $("#btn-consumidor-ask")?.addEventListener("click", () => {
      askInNewThread("¿Cómo hago un reclamo ante Defensa del Consumidor en Uruguay según la Ley 17.250? Explicame los pasos, plazos y canales gratuitos.", "leyes");
    });

    // TCR y UAIP
    $$("[data-control-tab]").forEach((b) => b.addEventListener("click", () => setControlTab(b.dataset.controlTab)));
    $("#tcr-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runTcrSearch(); });
    $("#tcr-urgente")?.addEventListener("change", runTcrSearch);
    $("#uaip-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runUaipSearch(); });
    $("#uaip-tipo")?.addEventListener("change", runUaipSearch);
    $("#reservada-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runReservadaSearch(); });
    $("#btn-control-ask")?.addEventListener("click", () => {
      askInNewThread("Explicame paso a paso cómo hacer un pedido de acceso a la información pública (Ley 18.381) en Uruguay, qué plazos tiene el organismo y cómo reclamar ante la UAIP.", "leyes");
    });

    // Declaraciones JUTEP
    $$("[data-jutep-tab]").forEach((b) => b.addEventListener("click", () => setJutepTab(b.dataset.jutepTab)));
    $("#jutep-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runJutepSearch(); });
    $("#jutep-anio")?.addEventListener("change", runJutepSearch);
    $("#btn-jutep-ask")?.addEventListener("click", () => {
      askInNewThread("¿Quiénes están obligados a presentar declaración jurada de bienes e ingresos ante la JUTEP en Uruguay y qué pasa si no cumplen?", "jutep");
    });

    // Jurisprudencia (BJN)
    $("#bjn-search-form")?.addEventListener("submit", (e) => { e.preventDefault(); runBjnSearch(); });
    $("#bjn-sede")?.addEventListener("change", () => runBjnSearch());
    $$("[data-bjn-preset]").forEach((b) => b.addEventListener("click", () => {
      runBjnSearch(b.dataset.bjnPreset || "despido abusivo", null);
    }));

    // Fuentes al día
    $("#btn-fuentes-refresh")?.addEventListener("click", () => loadFuentes(true));
    $("#btn-fuentes-ask")?.addEventListener("click", () => {
      askInNewThread("¿Qué fuentes oficiales de Uruguay consultás y qué temas puedo verificar con vos?", "all");
    });

    // Calculadoras: Hogar (UTE, alquiler, SUCIVE)
    $$("[data-hogar-mode]").forEach((b) => b.addEventListener("click", () => setHogarMode(b.dataset.hogarMode)));
    ["#calc-ute-kwh", "#calc-ute-pot", "#calc-ute-punta", "#calc-alq-actual", "#calc-alq-var", "#calc-suc-ur", "#calc-suc-pat"].forEach((sel) => {
      $(sel)?.addEventListener("input", scheduleHogarCalc);
    });
    $("#calc-alq-regimen")?.addEventListener("change", calcHogar);
    $("#btn-calc-hogar-ask")?.addEventListener("click", () => {
      if (state.hogarMode === "tarifa_ute") {
        const kwh = Math.max(0, Number($("#calc-ute-kwh")?.value || 420));
        askInNewThread(`Con un consumo de ${kwh} kWh por mes en Uruguay, explicame en lenguaje claro si me conviene Tarifa Residencial Simple o Doble Horario de UTE y qué hábitos me ayudan a ahorrar.`, "economia");
      } else if (state.hogarMode === "reajuste_alquiler") {
        const monto = Math.max(0, Math.round(Number($("#calc-alq-actual")?.value || 25000)));
        const reg = $("#calc-alq-regimen")?.value === "ley_14219" ? "Ley 14.219" : "LUC";
        askInNewThread(`Explicame en lenguaje claro cómo se calcula el reajuste anual de un alquiler de $U ${monto.toLocaleString("es-UY")} bajo el régimen de ${reg}.`, "leyes");
      } else {
        const ur = Math.max(0, Number($("#calc-suc-ur")?.value || 5));
        askInNewThread(`¿Cuánto es hoy una multa de ${ur} UR en pesos y cuáles son las fechas y bonificaciones de la patente SUCIVE 2026?`, "economia");
      }
    });

    // Calculadoras: Jubilación y Emprendedores
    $$("[data-futuro-mode]").forEach((b) => b.addEventListener("click", () => setFuturoMode(b.dataset.futuroMode)));
    ["#calc-jub-anio", "#calc-jub-serv", "#calc-jub-hijos", "#calc-ind-fact", "#calc-ind-hijos"].forEach((sel) => {
      $(sel)?.addEventListener("input", scheduleFuturoCalc);
    });
    $("#calc-ind-act")?.addEventListener("change", calcFuturo);
    $("#btn-calc-futuro-ask")?.addEventListener("click", () => {
      if (state.futuroMode === "edad_jubilatoria") {
        const anio = Math.round(Number($("#calc-jub-anio")?.value || 1976));
        const serv = Number($("#calc-jub-serv")?.value || 25);
        askInNewThread(`Nací en ${anio} y tengo ${serv} años aportados. Explicame en lenguaje claro cuándo me puedo jubilar según la Ley 20.130 y si tengo opciones anticipadas.`, "leyes");
      } else {
        const fact = Math.max(0, Math.round(Number($("#calc-ind-fact")?.value || 75000)));
        askInNewThread(`Si quiero emprender o facturar $U ${fact.toLocaleString("es-UY")} por mes en Uruguay, ¿qué diferencia hay entre Monotributo, Literal E, Unipersonal y SAS?`, "all");
      }
    });

    // Escritos y reclamos
    $$("[data-escrito-tipo]").forEach((b) => b.addEventListener("click", () => setEscritoTipo(b.dataset.escritoTipo)));
    $("#escritos-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      generateEscrito();
    });
    $("#btn-escritos-ask")?.addEventListener("click", () => {
      askInNewThread("Ayudame a elegir y redactar un escrito oficial en Uruguay (pedido de acceso a la información pública, reclamo de Defensa del Consumidor, reclamo laboral o petición administrativa).", "leyes");
    });

    // Servicios y País
    $$("[data-servicio-tab]").forEach((b) => b.addEventListener("click", () => setServicioTab(b.dataset.servicioTab)));
    $("#btn-serv-clima-refresh")?.addEventListener("click", () => loadServClima(true));
    $("#btn-serv-to-ute-calc")?.addEventListener("click", () => {
      switchView("calculadoras");
      setCalcTab("hogar");
      setHogarMode("tarifa_ute");
    });
    $("#serv-salud-form")?.addEventListener("submit", (e) => { e.preventDefault(); runServSalud(); });
    $("#serv-anep-form")?.addEventListener("submit", (e) => { e.preventDefault(); runServAnep(); });
    $("#serv-seg-form")?.addEventListener("submit", (e) => { e.preventDefault(); runServSeguridad(); });
    $("#serv-seg-tipo")?.addEventListener("change", runServSeguridad);
    $("#serv-rupe-form")?.addEventListener("submit", (e) => { e.preventDefault(); runServRupe(); });
    $("#serv-rupe-estado")?.addEventListener("change", runServRupe);
    $("#btn-servicios-ask")?.addEventListener("click", () => {
      askInNewThread("¿Qué información en vivo puedo consultar sobre alertas INUMET, tarifas de UTE, cobertura de salud PIAS/FTM, escuelas/liceos ANEP, seguridad y proveedores RUPE?", "all");
    });

    // Botones contextuales de mecanismos políticos e incentivos
    $("#btn-control-incentivos")?.addEventListener("click", () => {
      askInNewThread("¿Cómo funcionan las observaciones y la reiteración del gasto ante el Tribunal de Cuentas (TCR) en Uruguay, qué incentivos crea esa regla y qué muestran los datos actuales de compras directas, reservas UAIP y omisos JUTEP?", "all");
    });
    $("#btn-parl-incentivos")?.addEventListener("click", () => {
      askInNewThread("¿Qué pasa cuando un ministerio no contesta un pedido de informes, cómo funciona la censura ministerial frente a la disolución de las Cámaras y qué organismos acumulan más pedidos sin respuesta o vencidos?", "all");
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
