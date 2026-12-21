import { hubApi } from "./api.js";
import { esc, fmtDate, fmtInt, fmtMoney, safeUrl } from "./format.js";

let debounceTimer = null;

function renderDropdownResults(data, routeData = null) {
  if (data.blocked_privacy || routeData?.blocked_privacy) {
    return `<div class="hub-notice hub-notice-privacy">${esc(data.aviso || routeData?.aviso)}</div>`;
  }
  const groups = [];
  if (routeData?.routes?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Atajos deterministas a tu pregunta</div>
        ${routeData.routes
          .map(
            (r) => `
            <a class="hub-dd-item" href="${esc(r.url)}" data-hub-link>
              <span class="hub-dd-title">${esc(r.title)} <span class="hub-badge hub-badge-accent">Ir directo</span></span>
              <span class="hub-dd-sub">${esc(r.subtitle || "")}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (data.organismos?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Organismos y Unidades Ejecutoras</div>
        ${data.organismos
          .map(
            (o) => `
            <a class="hub-dd-item" href="/organismo/${esc(o.slug)}" data-hub-link>
              <span class="hub-dd-title">${esc(o.canonical_name)} ${o.short_name ? `<span class="hub-badge hub-badge-accent">${esc(o.short_name)}</span>` : ""} ${o.entity_type === "ue" ? `<span class="hub-badge">UE</span>` : ""}</span>
              <span class="hub-dd-sub">${esc(o.subtitle || "")}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (data.proveedores?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Proveedores del Estado (RUPE / ARCE)</div>
        ${data.proveedores
          .map(
            (p) => `
            <a class="hub-dd-item" href="/proveedor/${esc(p.rut || p.slug)}" data-hub-link>
              <span class="hub-dd-title">${esc(p.canonical_name)} ${p.en_rupe ? `<span class="hub-badge hub-badge-ok">RUPE</span>` : ""}</span>
              <span class="hub-dd-sub">${esc(p.subtitle || "")}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (data.personas?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Legisladores (Senado y Diputados · Leg. 50)</div>
        ${data.personas
          .map(
            (p) => `
            <a class="hub-dd-item" href="/persona/${esc(p.slug)}" data-hub-link>
              <span class="hub-dd-title">${esc(p.canonical_name)}</span>
              <span class="hub-dd-sub">${esc(p.subtitle || "")}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (data.proyectos?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Proyectos y asuntos parlamentarios (Leg. 50)</div>
        ${data.proyectos
          .map(
            (p) => `
            <a class="hub-dd-item" href="${esc(safeUrl(p.url_ficha))}" target="_blank" rel="noopener noreferrer">
              <span class="hub-dd-title">${esc(p.titulo)} ↗</span>
              <span class="hub-dd-sub">${esc(fmtDate(p.fecha))}${p.carpetas ? ` · ${esc(p.carpetas)}` : ""}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (data.tramites?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Trámites oficiales (gub.uy)</div>
        ${data.tramites
          .map(
            (t) => `
            <a class="hub-dd-item" href="${esc(safeUrl(t.url_tramite))}" target="_blank" rel="noopener noreferrer">
              <span class="hub-dd-title">${esc(t.nombre)} ↗</span>
              <span class="hub-dd-sub">${esc(t.institucion || "")}${t.extracto ? ` — ${esc(t.extracto)}` : ""}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (data.normas?.length) {
    groups.push(`
      <div class="hub-dd-group">
        <div class="hub-dd-label">Leyes y normativa (IMPO)</div>
        ${data.normas
          .map(
            (n) => `
            <a class="hub-dd-item" href="${esc(safeUrl(n.url_oficial))}" target="_blank" rel="noopener noreferrer">
              <span class="hub-dd-title">${esc(n.nombre_norma)} — Art. ${esc(n.nro_articulo)} ↗</span>
              <span class="hub-dd-sub">${esc(n.titulo_articulo || n.extracto || "Ver texto vigente en IMPO")}</span>
            </a>`
          )
          .join("")}
      </div>
    `);
  }
  if (!groups.length) {
    return `<div class="hub-notice" style="margin:6px;">No encontramos coincidencias exactas para "${esc(data.query)}". Probá con una sigla (MSP, ASSE, UTE, OSE), un RUT de 12 dígitos o el apellido de un diputado.</div>`;
  }
  return groups.join("");
}

export async function renderHubHome(container, navigate) {
  container.innerHTML = `
    <div class="hub-container">
      <section class="hub-hero">
        <div class="hub-eyebrow">Datos públicos verificables de Uruguay</div>
        <h1 class="hub-title">Buscá y cruzá información oficial del Estado</h1>
        <p class="hub-subtitle">
          Consultá cualquier organismo, proveedor o legislador en un solo lugar, sin saber en qué portal vive cada dato y sin depender de un chat de IA.
        </p>

        <div class="hub-search-wrap">
          <div class="hub-search-box" role="search">
            <svg class="hub-search-icon" viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <circle cx="9" cy="9" r="5.5"></circle>
              <path d="m13.5 13.5 4 4"></path>
            </svg>
            <input
              type="text"
              id="hub-global-search"
              class="hub-search-input"
              placeholder="Ej: ASSE, MSP, UTE, Hospital Maciel, RUT, Salle, trámite…"
              autocomplete="off"
              aria-label="Buscar organismos, proveedores, legisladores, trámites o leyes"
            />
            <button type="button" class="hub-search-clear" id="hub-search-clear" hidden>Limpiar</button>
          </div>
          <div class="hub-search-dropdown" id="hub-search-dropdown" hidden></div>
        </div>

        <div class="hub-chips">
          <a href="/organismo/asse" class="hub-chip" data-hub-link>ASSE</a>
          <a href="/organismo/ministerio-de-salud-publica" class="hub-chip" data-hub-link>Ministerio de Salud Pública</a>
          <a href="/organismo/ute" class="hub-chip" data-hub-link>UTE</a>
          <a href="/organismo/ose" class="hub-chip" data-hub-link>OSE</a>
          <button type="button" class="hub-chip" data-hub-suggest="Hospital Maciel">Hospital Maciel</button>
          <button type="button" class="hub-chip" data-hub-suggest="trámite">Trámites</button>
        </div>
      </section>

      <div id="hub-overview-slot">
        <div class="hub-loading">Cargando indicadores oficiales…</div>
      </div>
    </div>
  `;

  const input = container.querySelector("#hub-global-search");
  const clearBtn = container.querySelector("#hub-search-clear");
  const dd = container.querySelector("#hub-search-dropdown");

  async function runSearch(val) {
    const q = String(val || "").trim();
    clearBtn.hidden = !q;
    if (q.length < 2) {
      dd.hidden = true;
      dd.innerHTML = "";
      return;
    }
    dd.hidden = false;
    dd.innerHTML = `<div class="hub-loading" style="padding:14px;">Buscando en fuentes oficiales…</div>`;
    try {
      const isNatural = q.split(/\s+/).length >= 3;
      const [data, routeData] = await Promise.all([
        hubApi.search(q, "all", 8),
        isNatural ? hubApi.route(q).catch(() => null) : Promise.resolve(null),
      ]);
      if (input.value.trim() !== q) return;
      dd.innerHTML = renderDropdownResults(data, routeData);
    } catch (err) {
      dd.innerHTML = `<div class="hub-notice" style="margin:6px;">${esc(err.message)}</div>`;
    }
  }

  input.addEventListener("input", () => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => runSearch(input.value), 180);
  });
  input.addEventListener("focus", () => {
    if (input.value.trim().length >= 2 && dd.innerHTML) dd.hidden = false;
  });
  clearBtn.addEventListener("click", () => {
    input.value = "";
    clearBtn.hidden = true;
    dd.hidden = true;
    dd.innerHTML = "";
    input.focus();
  });
  container.querySelectorAll("[data-hub-suggest]").forEach((btn) => {
    btn.addEventListener("click", () => {
      input.value = btn.dataset.hubSuggest;
      input.focus();
      runSearch(input.value);
    });
  });

  document.addEventListener(
    "click",
    (e) => {
      if (!e.target.closest?.(".hub-search-wrap")) dd.hidden = true;
    },
    { once: false }
  );

  // Load overview
  const slot = container.querySelector("#hub-overview-slot");
  try {
    const ov = await hubApi.overview();
    const c = ov.compras_totales_por_moneda || {};
    const uyu = c.UYU || { total: 0, cantidad: 0 };
    const usd = c.USD || { total: 0, cantidad: 0 };
    const sp = ov.spotlights || {};
    const aniosArr = ov.compras_anios_disponibles || [2026];
    const rangoAnios = aniosArr.length > 1 ? `${aniosArr[aniosArr.length - 1]}–${aniosArr[0]}` : String(aniosArr[0]);
    const fxUsd = ov.fx_ultimo?.USD;
    const fxUi = ov.fx_ultimo?.UI;
    const fxPill = fxUsd
      ? `<span class="hub-badge" title="Cotización oficial BCU (${esc(fxUsd.fecha)})">BCU (${esc(fmtDate(fxUsd.fecha))}): USD $${esc(fxUsd.valor_uyu)}${fxUi ? ` · UI $${esc(fxUi.valor_uyu)}` : ""}</span>`
      : "";

    slot.innerHTML = `
      <div class="hub-pillar-grid">
        <a class="hub-pillar-card" href="/organismos" data-hub-link>
          <span class="hub-pillar-kicker">Organismos públicos</span>
          <span class="hub-pillar-num">${esc(fmtInt(ov.counts.organismos))}</span>
          <span class="hub-pillar-desc">Ministerios, poderes, entes y empresas públicas e Intendencias (+ ${esc(fmtInt(ov.counts.ues))} dependencias).</span>
        </a>
        <a class="hub-pillar-card" href="/proveedores" data-hub-link>
          <span class="hub-pillar-kicker">Proveedores del Estado</span>
          <span class="hub-pillar-num">${esc(fmtInt(ov.counts.proveedores_con_adjudicaciones))}</span>
          <span class="hub-pillar-desc">Con adjudicaciones en ARCE ${esc(rangoAnios)} (${esc(fmtInt(ov.counts.rupe_total))} en el registro RUPE).</span>
        </a>
        <a class="hub-pillar-card" href="/personas" data-hub-link>
          <span class="hub-pillar-kicker">Legisladores</span>
          <span class="hub-pillar-num">${esc(fmtInt(ov.counts.personas))}</span>
          <span class="hub-pillar-desc">${esc(fmtInt(ov.counts.senadores || 0))} en Senado y ${esc(fmtInt(ov.counts.diputados || 0))} en Diputados · ${esc(fmtInt(ov.counts.proyectos_ley || 0))} asuntos entrados.</span>
        </a>
        <a class="hub-pillar-card" href="/jutep" data-hub-link>
          <span class="hub-pillar-kicker">JUTEP (DDJJ y Omisos)</span>
          <span class="hub-pillar-num">${esc(fmtInt(ov.counts.jutep_declaraciones || 0))}</span>
          <span class="hub-pillar-desc">Declaraciones juradas indexadas y ${esc(fmtInt(ov.counts.jutep_omisos || 0))} omisos/incumplimientos (C.I. enmascarada).</span>
        </a>
      </div>

      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Panorama oficial de compras estatales ${esc(rangoAnios)}</h2>
            <p class="hub-section-sub">Montos separados estrictamente por moneda original (${esc(fmtDate(ov.compras_fecha_desde))} al ${esc(fmtDate(ov.compras_fecha_hasta))}${ov.compras_fecha_desde && ov.compras_fecha_desde < "2024-01-01" ? ", incl. enmiendas de llamados previos" : ""}).</p>
          </div>
          <div class="hub-inline-links">
            ${fxPill}
            ${ov.anomalias_excluidas_count > 0 ? `<span class="hub-badge hub-badge-warn">${esc(fmtInt(ov.anomalias_excluidas_count))} montos atípicos en cuarentena</span>` : ""}
          </div>
        </div>
        <div class="hub-kpi-grid">
          <div class="hub-kpi-card">
            <div class="hub-kpi-label">Adjudicado en pesos (UYU)</div>
            <div class="hub-kpi-val">${esc(fmtMoney(uyu.total, "UYU", true))}</div>
            <div class="hub-kpi-sub">${esc(fmtInt(uyu.cantidad))} adjudicaciones</div>
          </div>
          <div class="hub-kpi-card">
            <div class="hub-kpi-label">Adjudicado en dólares (USD)</div>
            <div class="hub-kpi-val">${esc(fmtMoney(usd.total, "USD", true))}</div>
            <div class="hub-kpi-sub">${esc(fmtInt(usd.cantidad))} adjudicaciones</div>
          </div>
          <div class="hub-kpi-card">
            <div class="hub-kpi-label">Compra Directa / Excepción</div>
            <div class="hub-kpi-val">${esc(ov.compras_directas_y_excepcion_pct)}%</div>
            <div class="hub-kpi-sub">sobre ${esc(fmtInt(ov.compras_procedimientos_clasificados))} procedimientos clasificados</div>
          </div>
          <div class="hub-kpi-card">
            <div class="hub-kpi-label">Reservas UAIP locales</div>
            <div class="hub-kpi-val">${esc(fmtInt(ov.counts.uaip_reservas))}</div>
            <div class="hub-kpi-sub">registros clasificados abiertos</div>
          </div>
        </div>
      </section>

      <div class="hub-spotlight-grid">
        <section class="hub-section" style="margin-bottom:0;">
          <div class="hub-section-head">
            <div>
              <h2 class="hub-section-title">Más compra directa</h2>
              <p class="hub-section-sub">% sobre procedimientos clasificados (mín. 25)</p>
            </div>
          </div>
          <div class="hub-rank-list">
            ${(sp.organismos_compra_directa || [])
              .map(
                (r) => `
                <a class="hub-rank-row" href="/organismo/${esc(r.slug)}" data-hub-link title="${esc(r.canonical_name)}">
                  <div>
                    <div class="hub-rank-name">${esc(r.canonical_name)}</div>
                    <div class="hub-rank-meta">${esc(fmtInt(r.directas_y_excepciones))} de ${esc(fmtInt(r.total_clasificados))}${r.short_name ? ` · ${esc(r.short_name)}` : ""}</div>
                  </div>
                  <div class="hub-rank-val">${esc(r.pct)}%</div>
                </a>`
              )
              .join("") || `<p class="hub-section-sub">Sin datos suficientes todavía.</p>`}
          </div>
        </section>

        <section class="hub-section" style="margin-bottom:0;">
          <div class="hub-section-head">
            <div>
              <h2 class="hub-section-title">Pedidos sin respuesta</h2>
              <p class="hub-section-sub">Vencidos o sin contestar (mín. 10)</p>
            </div>
          </div>
          <div class="hub-rank-list">
            ${(sp.organismos_pedidos_sin_respuesta || [])
              .map(
                (r) => `
                <a class="hub-rank-row" href="/organismo/${esc(r.slug)}" data-hub-link title="${esc(r.canonical_name)}">
                  <div>
                    <div class="hub-rank-name">${esc(r.canonical_name)}</div>
                    <div class="hub-rank-meta">${esc(fmtInt(r.sin_respuesta))} de ${esc(fmtInt(r.total_pedidos))} pedidos${r.short_name ? ` · ${esc(r.short_name)}` : ""}</div>
                  </div>
                  <div class="hub-rank-val">${esc(r.pct)}%</div>
                </a>`
              )
              .join("") || `<p class="hub-section-sub">Sin datos suficientes todavía.</p>`}
          </div>
        </section>

        <section class="hub-section" style="margin-bottom:0;">
          <div class="hub-section-head">
            <div>
              <h2 class="hub-section-title">Top proveedores (UYU)</h2>
              <p class="hub-section-sub">Excluye montos atípicos en cuarentena</p>
            </div>
          </div>
          <div class="hub-rank-list">
            ${(sp.top_proveedores_uyu || [])
              .map(
                (r) => `
                <a class="hub-rank-row" href="/proveedor/${esc(r.rut || r.slug)}" data-hub-link>
                  <div>
                    <div class="hub-rank-name">${esc(r.canonical_name)}</div>
                    <div class="hub-rank-meta">RUT ${esc(r.rut)} · ${esc(fmtInt(r.organismos_distintos))} org.</div>
                  </div>
                  <div class="hub-rank-val">${esc(fmtMoney(r.total_uyu, "UYU", true))}</div>
                </a>`
              )
              .join("") || `<p class="hub-section-sub">Sin datos suficientes todavía.</p>`}
          </div>
        </section>
      </div>

      <div class="hub-notice" style="margin-top:16px; display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px;">
        <span><strong>Transparencia de datos:</strong> todos los cruces se generan directamente desde registros oficiales (ARCE, RUPE, MEF, Parlamento, gub.uy e IMPO) sin usar IA para cifras ni vínculos.</span>
        <span><strong>Última sincronización:</strong> ${esc(fmtDate(ov.cobertura?.actualizado_at))}</span>
      </div>
    `;
  } catch (err) {
    slot.innerHTML = `<div class="hub-error"><p>${esc(err.message)}</p></div>`;
  }
}
