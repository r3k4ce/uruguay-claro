import { hubApi } from "./api.js";
import { cleanText, esc, fmtDate, fmtInt, fmtMoney, renderCurrencyPills, renderGapNotice, renderTrace, safeUrl, statusBadgeClass } from "./format.js";

export async function renderProveedorProfile(container, rut, forcedAnio = null) {
  const qsAnio = forcedAnio !== null ? forcedAnio : new URLSearchParams(window.location.search).get("anio");
  const selectedAnio = qsAnio && /^\d{4}$/.test(String(qsAnio)) ? Number(qsAnio) : null;
  container.innerHTML = `<div class="hub-container"><div class="hub-loading">Cargando ficha oficial del proveedor…</div></div>`;
  let d;
  try {
    d = await hubApi.proveedor(rut, selectedAnio);
  } catch (err) {
    container.innerHTML = `
      <div class="hub-container">
        <div class="${err.status === 400 ? "hub-notice hub-notice-privacy" : "hub-error"}">
          <h2 style="margin-top:0;">${err.status === 400 ? "Consulta restringida por privacidad" : "Proveedor no encontrado"}</h2>
          <p class="hub-profile-sub">${esc(err.message)}</p>
          <p style="margin-top:14px;"><a class="hub-chip" href="/proveedores" data-hub-link>Ver ranking de proveedores</a></p>
        </div>
      </div>
    `;
    return;
  }

  const id = d.identidad;
  const rupe = d.rupe;
  const concSections = Object.entries(d.concentracion_por_moneda || {})
    .map(
      ([cur, list]) => `
        <div style="margin-top:14px;">
          <h3 style="font-size:13.5px; margin:0 0 6px;">Concentración por organismo comprador en <strong>${esc(cur)}</strong></h3>
          <div class="hub-table-wrap">
            <table class="hub-table">
              <thead><tr><th>Organismo comprador</th><th class="hub-num">Adjud.</th><th class="hub-num">Monto (${esc(cur)})</th><th class="hub-num">% del total</th></tr></thead>
              <tbody>
                ${list
                  .map(
                    (o) => `
                    <tr>
                      <td>${o.organismo_slug ? `<a href="/organismo/${esc(o.organismo_slug)}" data-hub-link>${esc(o.organismo_nombre)}</a>` : esc(o.organismo_nombre)}</td>
                      <td class="hub-num">${esc(fmtInt(o.adjudicaciones))}</td>
                      <td class="hub-num">${esc(fmtMoney(o.monto, cur, false))}</td>
                      <td class="hub-num"><strong>${esc(o.pct_total)}%</strong></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      `
    )
    .join("");

  container.innerHTML = `
    <div class="hub-container">
      <nav class="hub-breadcrumb">
        <a href="/" data-hub-link>Inicio</a> › <a href="/proveedores" data-hub-link>Proveedores</a> › <span>${esc(id.rut || id.slug)}</span>
      </nav>

      <div class="hub-profile-head">
        <div>
          <div class="hub-inline-links">
            <span class="hub-badge hub-badge-accent">${esc(id.id_tipo === "EXTRANJERO" ? "Proveedor extranjero" : `RUT ${id.rut}`)}</span>
            ${rupe.disponible && rupe.estado ? `<span class="hub-badge ${statusBadgeClass(rupe.estado)}">RUPE: ${esc(rupe.estado)}</span>` : ""}
          </div>
          <h1 class="hub-profile-title">${esc(id.canonical_name)}</h1>
          <p class="hub-profile-sub">Historial oficial de adjudicaciones ARCE ${esc(d.anio_filtro ? String(d.anio_filtro) : ((d.anios_disponibles?.length || 0) > 1 ? `${d.anios_disponibles[d.anios_disponibles.length - 1]}–${d.anios_disponibles[0]}` : "2026"))} desglosado por organismo y moneda original.</p>
        </div>
        <button type="button" class="hub-ai-btn" data-hub-ask="Resumí el perfil oficial del proveedor ${esc(id.canonical_name)} (RUT ${esc(id.rut)}) a partir de sus datos RUPE y compras ARCE.">
          Explicar con Asistente IA
        </button>
      </div>

      <section class="hub-section">
        <div class="hub-section-head">
          <div><h2 class="hub-section-title">Datos registrales RUPE</h2></div>
        </div>
        ${rupe.disponible
          ? `
            <div class="hub-kpi-grid">
              <div class="hub-kpi-card"><div class="hub-kpi-label">Estado</div><div class="hub-kpi-val" style="font-size:17px;">${esc(rupe.estado || "—")}</div><div class="hub-kpi-sub">${esc(rupe.corte_periodo || "")}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Departamento</div><div class="hub-kpi-val" style="font-size:17px;">${esc(rupe.departamento || "—")}</div><div class="hub-kpi-sub">${esc((rupe.localidad && rupe.localidad.toLowerCase() !== (rupe.departamento || "").toLowerCase()) ? rupe.localidad : (rupe.pais || ""))}</div></div>
              <div class="hub-kpi-card" style="grid-column: span 2;"><div class="hub-kpi-label">Domicilio fiscal</div><div class="hub-kpi-val" style="font-size:15px;">${esc(rupe.domicilio || "No informado")}</div></div>
            </div>
          `
          : renderGapNotice(rupe.motivo_brecha)}
        ${renderTrace(rupe)}
      </section>

      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Adjudicaciones en ARCE${d.anio_filtro ? ` ${esc(d.anio_filtro)}` : (d.anios_disponibles?.length > 1 ? ` ${esc(d.anios_disponibles[d.anios_disponibles.length - 1])}–${esc(d.anios_disponibles[0])}` : "")}</h2>
            <p class="hub-section-sub">Montos separados por moneda original sin convertir ni mezclar.</p>
          </div>
          ${d.anomalias_excluidas_count > 0 ? `<span class="hub-badge hub-badge-warn">${esc(fmtInt(d.anomalias_excluidas_count))} anomalía(s) excluida(s)</span>` : ""}
        </div>

        ${(d.anios_disponibles?.length || 0) > 1 || d.equivalente_uyu_bcu?.disponible
          ? `
            <div class="hub-inline-links" style="margin-bottom:12px; justify-content:space-between; flex-wrap:wrap; gap:8px;">
              <div class="hub-inline-links" role="group" aria-label="Filtrar año de adjudicaciones">
                ${(d.anios_disponibles?.length || 0) > 1
                  ? `<button type="button" class="hub-chip ${!d.anio_filtro ? "is-active" : ""}" data-prov-anio="">Todos</button>
                     ${d.anios_disponibles.map((y) => `<button type="button" class="hub-chip ${d.anio_filtro === y ? "is-active" : ""}" data-prov-anio="${esc(y)}">${esc(y)}</button>`).join("")}`
                  : ""}
              </div>
              ${d.equivalente_uyu_bcu?.disponible
                ? `<label class="hub-fx-toggle"><input type="checkbox" id="prov-fx-toggle" /> Ver equivalente en UYU (cotización oficial BCU)</label>`
                : ""}
            </div>
          `
          : ""}
        <div id="prov-fx-banner" class="hub-notice" hidden style="margin-bottom:12px;">
          <strong>Equivalente referencial en UYU (BCU):</strong> ${esc(fmtMoney(d.equivalente_uyu_bcu?.total_uyu_bcu || 0, "UYU", false))}
          (${esc(d.equivalente_uyu_bcu?.cobertura_pct || 0)}% convertidas a cotización oficial BCU del día o último hábil previo).
        </div>

        ${d.anomalias_excluidas_count > 0
          ? `<div class="hub-notice hub-notice-warn" style="margin-bottom:14px;"><strong>Cuarentena transparente:</strong> este proveedor tiene ${esc(fmtInt(d.anomalias_excluidas_count))} adjudicación(es) con monto atípico en origen ARCE, excluida(s) de los totales y porcentajes para evitar distorsiones.</div>`
          : ""}

        <div class="hub-kpi-grid">
          ${renderCurrencyPills(d.totales_por_moneda)}
        </div>

        ${d.evolucion_anual?.length > 1
          ? `
            <div style="margin:14px 0;">
              <h3 style="font-size:13px; margin:0 0 6px; color:var(--ink-secondary);">Evolución anual de adjudicaciones</h3>
              <div class="hub-table-wrap">
                <table class="hub-table">
                  <thead><tr><th>Año</th><th class="hub-num">Adjud.</th><th>Montos por moneda</th><th class="hub-num prov-fx-col" hidden>Equiv. UYU (BCU)</th></tr></thead>
                  <tbody>
                    ${d.evolucion_anual.map((ev) => `
                      <tr>
                        <td><strong>${esc(ev.anio)}</strong></td>
                        <td class="hub-num">${esc(fmtInt(ev.cantidad))}</td>
                        <td>${Object.entries(ev.totales_por_moneda || {}).map(([m, info]) => `<span class="hub-badge" style="margin-right:4px;">${esc(fmtMoney(info.total, m, true))}</span>`).join("")}</td>
                        <td class="hub-num prov-fx-col" hidden>${esc(fmtMoney(ev.total_uyu_bcu, "UYU", true))}</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            </div>
          `
          : ""}

        ${concSections}

        ${d.adjudicaciones?.length
          ? `
            <div style="margin-top:18px;">
              <h3 style="font-size:13.5px; margin:0 0 6px;">Historial de adjudicaciones (${esc(fmtInt(d.adjudicaciones.length))} mostradas)</h3>
              <div class="hub-table-wrap">
                <table class="hub-table">
                  <thead><tr><th>Fecha</th><th>Organismo</th><th>Objeto / Procedimiento</th><th class="hub-num">Monto</th><th>Oficial</th></tr></thead>
                  <tbody>
                    ${d.adjudicaciones
                      .map(
                        (a) => `
                        <tr>
                          <td style="white-space:nowrap;">${esc(fmtDate(a.fecha))}</td>
                          <td>
                            ${a.organismo_slug ? `<a href="/organismo/${esc(a.organismo_slug)}" data-hub-link>${esc(a.organismo_nombre)}</a>` : esc(a.organismo_nombre)}
                            ${a.ue_nombre && a.ue_slug !== a.organismo_slug ? `<div class="hub-rank-meta"><a href="/organismo/${esc(a.ue_slug)}" data-hub-link>${esc(a.ue_nombre)}</a></div>` : ""}
                          </td>
                          <td>
                            <div>${esc(cleanText(a.titulo || "Sin título"))}</div>
                            <div class="hub-rank-meta">${esc(a.tipo_compra)}</div>
                            ${a.is_amount_anomaly ? `<div class="hub-badge hub-badge-warn" style="margin-top:4px;">Monto atípico: ${esc(a.anomaly_reason)}</div>` : ""}
                          </td>
                          <td class="hub-num">${esc(fmtMoney(a.monto, a.moneda, false))}</td>
                          <td><a href="${esc(safeUrl(a.url_oficial))}" target="_blank" rel="noopener noreferrer">ARCE ↗</a></td>
                        </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
            </div>
          `
          : renderGapNotice("Este proveedor figura en RUPE pero no tiene adjudicaciones registradas en ARCE 2026.")}
        ${renderTrace(d.fuente_compras)}
      </section>
    </div>
  `;

  container.querySelectorAll("[data-prov-anio]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const y = btn.dataset.provAnio || "";
      const nextUrl = y ? `/proveedor/${encodeURIComponent(rut)}?anio=${y}` : `/proveedor/${encodeURIComponent(rut)}`;
      window.history.replaceState({}, "", nextUrl);
      renderProveedorProfile(container, rut, y ? Number(y) : 0);
    });
  });
  const fxToggle = container.querySelector("#prov-fx-toggle");
  if (fxToggle) {
    fxToggle.addEventListener("change", () => {
      const banner = container.querySelector("#prov-fx-banner");
      if (banner) banner.hidden = !fxToggle.checked;
      container.querySelectorAll(".prov-fx-col").forEach((el) => { el.hidden = !fxToggle.checked; });
    });
  }
}
