import { hubApi } from "./api.js";
import { cleanText, esc, fmtDate, fmtInt, fmtMoney, renderCurrencyPills, renderGapNotice, renderTrace, safeUrl, statusBadgeClass } from "./format.js";

export async function renderOrganismoProfile(container, slug, forcedAnio = null) {
  const qsAnio = forcedAnio !== null ? forcedAnio : new URLSearchParams(window.location.search).get("anio");
  const selectedAnio = qsAnio && /^\d{4}$/.test(String(qsAnio)) ? Number(qsAnio) : null;
  container.innerHTML = `<div class="hub-container"><div class="hub-loading">Cargando ficha oficial del organismo…</div></div>`;
  let d;
  try {
    d = await hubApi.organismo(slug, selectedAnio);
  } catch (err) {
    container.innerHTML = `
      <div class="hub-container">
        <div class="hub-error">
          <h2>Organismo no encontrado</h2>
          <p class="hub-profile-sub">${esc(err.message)}</p>
          <p style="margin-top:14px;"><a class="hub-chip" href="/organismos" data-hub-link>Ver directorio de organismos</a></p>
        </div>
      </div>
    `;
    return;
  }

  const id = d.identidad;
  const pres = d.presupuesto;
  const ejec = d.presupuesto_ejecutado || { disponible: false };
  const pue = d.puestos;
  const comp = d.compras;
  const ped = d.pedidos_informes;
  const uaip = d.uaip_reservas;
  const jutep = d.declaraciones_jutep || { disponible: false, total: 0, items: [] };
  const tram = d.tramites;
  const ds = d.datasets;

  const parentCrumb = id.parent
    ? ` › <a href="/organismo/${esc(id.parent.slug)}" data-hub-link>${esc(id.parent.short_name || id.parent.canonical_name)}</a>`
    : "";

  const topProvSections = Object.entries(comp.top_proveedores_por_moneda || {})
    .map(
      ([cur, list]) => `
        <div style="margin-top:14px;">
          <h3 style="font-size:13.5px; margin:0 0 6px; color:var(--ink);">Principales proveedores en <strong>${esc(cur)}</strong> <span class="hub-badge">excluye anomalías</span></h3>
          <div class="hub-table-wrap">
            <table class="hub-table">
              <thead><tr><th>Proveedor</th><th>RUT / ID</th><th class="hub-num">Adjud.</th><th class="hub-num">Monto (${esc(cur)})</th><th class="hub-num">%</th></tr></thead>
              <tbody>
                ${list
                  .map(
                    (p) => `
                    <tr>
                      <td>${p.slug ? `<a href="/proveedor/${esc(p.rut || p.slug)}" data-hub-link>${esc(p.nombre)}</a>` : esc(p.nombre)}</td>
                      <td><code>${esc(p.id_display || "—")}</code></td>
                      <td class="hub-num">${esc(fmtInt(p.adjudicaciones))}</td>
                      <td class="hub-num">${esc(fmtMoney(p.monto, cur, false))}</td>
                      <td class="hub-num">${esc(p.pct_moneda)}%</td>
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
        <a href="/" data-hub-link>Inicio</a> › <a href="/organismos" data-hub-link>Organismos</a>${parentCrumb} › <span>${esc(id.short_name || id.canonical_name)}</span>
      </nav>

      <div class="hub-profile-head">
        <div>
          <div class="hub-inline-links">
            <span class="hub-badge hub-badge-accent">${esc(id.entity_type === "ue" ? "Unidad Ejecutora" : id.clasificacion || "Organismo público")}</span>
            ${id.inciso_cod ? `<span class="hub-badge">Inciso ${esc(id.inciso_cod)}${id.ue_cod ? ` · UE ${esc(id.ue_cod)}` : ""}</span>` : ""}
            ${id.short_name ? `<span class="hub-badge">${esc(id.short_name)}</span>` : ""}
          </div>
          <h1 class="hub-profile-title">${esc(id.canonical_name)}</h1>
          <p class="hub-profile-sub">
            ${id.parent ? `Dependiente de <a href="/organismo/${esc(id.parent.slug)}" data-hub-link>${esc(id.parent.canonical_name)}</a>.` : "Ficha unificada determinista con fuentes oficiales enlazadas."}
          </p>
        </div>
        <button type="button" class="hub-ai-btn" data-hub-ask="Explicame con citas oficiales qué hace ${esc(id.canonical_name)}, cuál es su presupuesto o alcance y qué muestran sus compras y pedidos de informes.">
          Explicar con Asistente IA
        </button>
      </div>

      ${id.child_ues?.length
        ? `
          <section class="hub-section">
            <div class="hub-section-head">
              <div>
                <h2 class="hub-section-title">Unidades Ejecutoras dependientes (${esc(fmtInt(id.child_ues.length))})</h2>
                <p class="hub-section-sub">Los totales de esta ficha ya consolidan todas sus Unidades Ejecutoras sin doble conteo. Podés abrir cada una:</p>
              </div>
            </div>
            <div class="hub-ue-chips" id="org-ue-chips">
              ${id.child_ues
                .map(
                  (u, idx) => `<a class="hub-chip${idx >= 24 ? " hub-ue-extra" : ""}"${idx >= 24 ? " hidden" : ""} href="/organismo/${esc(u.slug)}" data-hub-link>${esc(u.short_name || u.canonical_name)}${u.compras_count ? ` (${fmtInt(u.compras_count)})` : ""}</a>`
                )
                .join("")}
              ${id.child_ues.length > 24 ? `<button type="button" class="hub-chip" id="btn-ue-expand" style="font-weight:600; color:var(--accent);">Ver todas (${esc(fmtInt(id.child_ues.length))})</button>` : ""}
            </div>
          </section>
        `
        : ""}

      <!-- Compras Estatales ARCE -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Compras estatales (ARCE${comp.anio_filtro ? ` ${esc(comp.anio_filtro)}` : (comp.anios_disponibles?.length > 1 ? ` ${esc(comp.anios_disponibles[comp.anios_disponibles.length - 1])}–${esc(comp.anios_disponibles[0])}` : "")})</h2>
            <p class="hub-section-sub">Adjudicaciones desagregadas por proveedor y moneda original${comp.fecha_desde ? ` (${esc(fmtDate(comp.fecha_desde))} al ${esc(fmtDate(comp.fecha_hasta))}${comp.fecha_desde < "2024-01-01" && !comp.anio_filtro ? ", incl. enmiendas de llamados previos" : ""})` : ""}.</p>
          </div>
          ${comp.anomalias_excluidas_count > 0 ? `<span class="hub-badge hub-badge-warn">${esc(fmtInt(comp.anomalias_excluidas_count))} monto(s) atípico(s) en cuarentena</span>` : ""}
        </div>
        ${(comp.anios_disponibles?.length || 0) > 1
          ? `
            <div class="hub-inline-links" style="margin-bottom:12px; justify-content:space-between; flex-wrap:wrap; gap:8px;">
              <div class="hub-inline-links" role="group" aria-label="Filtrar año de compras ARCE">
                <button type="button" class="hub-chip ${!comp.anio_filtro ? "is-active" : ""}" data-org-anio="">Todos (${esc(comp.anios_disponibles[comp.anios_disponibles.length - 1])}–${esc(comp.anios_disponibles[0])})</button>
                ${comp.anios_disponibles.map((y) => `<button type="button" class="hub-chip ${comp.anio_filtro === y ? "is-active" : ""}" data-org-anio="${esc(y)}">${esc(y)}</button>`).join("")}
              </div>
              ${comp.equivalente_uyu_bcu?.disponible
                ? `<label class="hub-fx-toggle"><input type="checkbox" id="org-fx-toggle" /> Ver equivalente en UYU (cotización oficial BCU)</label>`
                : ""}
            </div>
          `
          : (comp.equivalente_uyu_bcu?.disponible ? `<div style="margin-bottom:10px;"><label class="hub-fx-toggle"><input type="checkbox" id="org-fx-toggle" /> Ver equivalente en UYU (cotización oficial BCU)</label></div>` : "")}
        <div id="org-fx-banner" class="hub-notice" hidden style="margin-bottom:12px;">
          <strong>Equivalente referencial en UYU (BCU):</strong> ${esc(fmtMoney(comp.equivalente_uyu_bcu?.total_uyu_bcu || 0, "UYU", false))}
          (${esc(comp.equivalente_uyu_bcu?.cobertura_pct || 0)}% de adjudicaciones convertidas a cotización oficial BCU del día o último hábil previo; excluye anomalías).
        </div>
        ${comp.disponible
          ? `
            <div class="hub-kpi-grid">
              ${renderCurrencyPills(comp.totales_por_moneda)}
              <div class="hub-kpi-card">
                <div class="hub-kpi-label">Compra directa / excepción</div>
                <div class="hub-kpi-val">${esc(comp.directa_y_excepcion_pct)}%</div>
                <div class="hub-kpi-sub">${esc(fmtInt(comp.directa_y_excepcion_cantidad))} de ${esc(fmtInt(comp.total_clasificados))} clasificadas</div>
              </div>
              <div class="hub-kpi-card">
                <div class="hub-kpi-label">Licitaciones (Púb. / Abr.)</div>
                <div class="hub-kpi-val">${esc(comp.licitaciones_pct)}%</div>
                <div class="hub-kpi-sub">${esc(fmtInt(comp.licitaciones_cantidad))} procedimientos</div>
              </div>
            </div>
            ${comp.evolucion_anual?.length > 1
              ? `
                <div style="margin-bottom:14px;">
                  <h3 style="font-size:13px; margin:0 0 6px; color:var(--ink-secondary);">Evolución anual de adjudicaciones (por moneda original)</h3>
                  <div class="hub-table-wrap">
                    <table class="hub-table">
                      <thead><tr><th>Año</th><th class="hub-num">Adjud.</th><th>Montos por moneda</th><th class="hub-num org-fx-col" hidden>Equiv. UYU (BCU)</th></tr></thead>
                      <tbody>
                        ${comp.evolucion_anual.map((ev) => `
                          <tr>
                            <td><strong>${esc(ev.anio)}</strong></td>
                            <td class="hub-num">${esc(fmtInt(ev.cantidad))}</td>
                            <td>${Object.entries(ev.totales_por_moneda || {}).map(([m, info]) => `<span class="hub-badge" style="margin-right:4px;">${esc(fmtMoney(info.total, m, true))}</span>`).join("")}</td>
                            <td class="hub-num org-fx-col" hidden>${esc(fmtMoney(ev.total_uyu_bcu, "UYU", true))}</td>
                          </tr>
                        `).join("")}
                      </tbody>
                    </table>
                  </div>
                </div>
              `
              : ""}
            ${comp.anomalias_excluidas_count > 0
              ? `<div class="hub-notice hub-notice-warn" style="margin-bottom:14px;"><strong>Cuarentena transparente:</strong> ${esc(fmtInt(comp.anomalias_excluidas_count))} adjudicación(es) con montos extremos en origen ARCE (probable error de unidad OCDS) fueron excluidas de los totales y rankings, pero siguen visibles abajo con aviso y enlace oficial para verificación.</div>`
              : ""}
            ${comp.desglose_por_tipo?.length
              ? `
                <div class="hub-bar-list">
                  ${comp.desglose_por_tipo
                    .slice(0, 6)
                    .map(
                      (t) => `
                      <div class="hub-bar-row">
                        <span>${esc(t.tipo_compra)}</span>
                        <div class="hub-bar-track"><div class="hub-bar-fill" style="width:${Math.min(100, t.porcentaje)}%"></div></div>
                        <span class="hub-num">${esc(fmtInt(t.cantidad))} (${esc(t.porcentaje)}%)</span>
                      </div>`
                    )
                    .join("")}
                </div>
              `
              : ""}
            ${topProvSections}
            ${comp.recientes?.length
              ? `
                <div style="margin-top:18px;">
                  <h3 style="font-size:13.5px; margin:0 0 6px;">Adjudicaciones recientes y registros en cuarentena</h3>
                  <div class="hub-table-wrap">
                    <table class="hub-table">
                      <thead><tr><th>Fecha</th><th>Objeto / Procedimiento</th><th>Proveedor</th><th class="hub-num">Monto</th><th>Oficial</th></tr></thead>
                      <tbody>
                        ${comp.recientes
                          .map(
                            (r) => `
                            <tr>
                              <td style="white-space:nowrap;">${esc(fmtDate(r.fecha))}</td>
                              <td>
                                <div>${esc(cleanText(r.titulo || "Sin título"))}</div>
                                <div class="hub-rank-meta">${esc(r.tipo_compra)}${r.ue_nombre && id.entity_type === "organismo" ? ` · <a href="/organismo/${esc(r.ue_slug)}" data-hub-link>${esc(r.ue_nombre)}</a>` : ""}</div>
                                ${r.is_amount_anomaly ? `<div class="hub-badge hub-badge-warn" style="margin-top:4px;">Monto atípico: ${esc(r.anomaly_reason)}</div>` : ""}
                              </td>
                              <td>${r.proveedor_slug ? `<a href="/proveedor/${esc(r.proveedor_slug)}" data-hub-link>${esc(r.proveedor_nombre)}</a>` : esc(r.proveedor_nombre || "—")}${r.proveedor_id_display ? `<div class="hub-rank-meta"><code>${esc(r.proveedor_id_display)}</code></div>` : ""}</td>
                              <td class="hub-num">${esc(fmtMoney(r.monto, r.moneda, false))}</td>
                              <td><a href="${esc(safeUrl(r.url_oficial))}" target="_blank" rel="noopener noreferrer">ARCE ↗</a></td>
                            </tr>`
                          )
                          .join("")}
                      </tbody>
                    </table>
                  </div>
                </div>
              `
              : ""}
          `
          : renderGapNotice(comp.motivo_brecha)}
        ${renderTrace(comp)}
      </section>

      <!-- Presupuesto EJECUTADO 2025 (Rendición de Cuentas MEF) -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Presupuesto ejecutado 2025 (Rendición de Cuentas MEF)</h2>
            <p class="hub-section-sub">Ejecución real (crédito vigente vs. obligado), separada del presupuesto proyectado 2026–2029.</p>
          </div>
          ${ejec.disponible ? `<span class="hub-badge hub-badge-ok">Ejecutado real · ${esc(ejec.ejecucion_pct)}%</span>` : `<span class="hub-badge">No aplica</span>`}
        </div>
        ${ejec.disponible
          ? `
            <div class="hub-kpi-grid">
              <div class="hub-kpi-card">
                <div class="hub-kpi-label">Crédito vigente 2025</div>
                <div class="hub-kpi-val">${esc(fmtMoney(ejec.credito_vigente, "UYU", true))}</div>
                <div class="hub-kpi-sub">Apertura: ${esc(fmtMoney(ejec.credito_apertura, "UYU", true))}</div>
              </div>
              <div class="hub-kpi-card">
                <div class="hub-kpi-label">Obligado (ejecutado) 2025</div>
                <div class="hub-kpi-val">${esc(fmtMoney(ejec.obligado, "UYU", true))}</div>
                <div class="hub-kpi-sub">${esc(ejec.ejecucion_pct)}% del crédito vigente</div>
              </div>
              <div class="hub-kpi-card">
                <div class="hub-kpi-label">Obligado 2024</div>
                <div class="hub-kpi-val">${esc(fmtMoney(ejec.obligado_2024, "UYU", true))}</div>
                <div class="hub-kpi-sub">${ejec.variacion_obligado_pct !== null ? `Variación: ${ejec.variacion_obligado_pct > 0 ? "+" : ""}${esc(ejec.variacion_obligado_pct)}%` : "—"}</div>
              </div>
            </div>
            ${ejec.top_programas?.length
              ? `
                <div class="hub-table-wrap" style="margin-top:12px;">
                  <table class="hub-table">
                    <thead><tr><th>Programa</th><th class="hub-num">Crédito 2025</th><th class="hub-num">Ejecutado 2025</th><th class="hub-num">%</th></tr></thead>
                    <tbody>
                      ${ejec.top_programas.map((p) => `
                        <tr>
                          <td>${esc(p.programa)}</td>
                          <td class="hub-num">${esc(fmtMoney(p.credito, "UYU", true))}</td>
                          <td class="hub-num">${esc(fmtMoney(p.obligado, "UYU", true))}</td>
                          <td class="hub-num"><strong>${esc(p.ejecucion_pct)}%</strong></td>
                        </tr>
                      `).join("")}
                    </tbody>
                  </table>
                </div>
              `
              : ""}
          `
          : renderGapNotice(ejec.motivo_brecha)}
        ${renderTrace(ejec)}
      </section>

      <!-- Presupuesto Nacional -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Presupuesto Nacional ${!pres.disponible || !("2025" in (pres.totales_por_anio || {})) ? "2026–2029" : "2025–2029"}</h2>
            <p class="hub-section-sub">${esc(pres.tipo)}</p>
          </div>
          <span class="hub-badge">Proyectado · no ejecutado</span>
        </div>
        ${pres.disponible
          ? `
            <div class="hub-year-grid">
              ${Object.entries(pres.totales_por_anio || {})
                .map(
                  ([yr, val]) => `<div class="hub-year-cell"><div class="yr">${esc(yr)} (UYU)</div><div class="val">${esc(fmtMoney(val, "UYU", true))}</div></div>`
                )
                .join("")}
            </div>
            ${pres.top_programas_2026?.length
              ? `
                <div class="hub-table-wrap" style="margin-top:12px;">
                  <table class="hub-table">
                    <thead><tr><th>Programa (2026)</th><th class="hub-num">Crédito proyectado (UYU)</th></tr></thead>
                    <tbody>
                      ${pres.top_programas_2026
                        .map((pr) => `<tr><td>${esc(pr.programa)}</td><td class="hub-num">${esc(fmtMoney(pr.monto_2026_uyu, "UYU", false))}</td></tr>`)
                        .join("")}
                    </tbody>
                  </table>
                </div>
              `
              : ""}
          `
          : renderGapNotice(pres.motivo_brecha)}
        ${renderTrace(pres)}
      </section>

      <!-- Puestos de trabajo y escalafones P/Q -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Puestos de trabajo y cargos políticos / confianza (P y Q)</h2>
            <p class="hub-section-sub">Nómina presupuestal de puestos ocupados y vacantes (no incluye contratos tercerizados).</p>
          </div>
        </div>
        ${pue.disponible
          ? `
            <div class="hub-kpi-grid">
              <div class="hub-kpi-card"><div class="hub-kpi-label">Puestos ocupados (${esc(pue.anio)})</div><div class="hub-kpi-val">${esc(fmtInt(pue.total_ocupados))}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Vacantes</div><div class="hub-kpi-val">${esc(fmtInt(pue.total_vacantes))}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Políticos (P)</div><div class="hub-kpi-val">${esc(fmtInt(pue.escalafones_pq.politicos_p_ocupados))}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Confianza (Q)</div><div class="hub-kpi-val">${esc(fmtInt(pue.escalafones_pq.confianza_q_ocupados))}</div></div>
            </div>
          `
          : renderGapNotice(pue.motivo_brecha)}
        ${renderTrace(pue)}
      </section>

      <!-- Pedidos de informes parlamentarios -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Pedidos de informes recibidos (Diputados)</h2>
            <p class="hub-section-sub">Cámara de Representantes — Legislatura 50.</p>
          </div>
        </div>
        ${ped.disponible
          ? `
            <div class="hub-kpi-grid">
              <div class="hub-kpi-card"><div class="hub-kpi-label">Total recibidos</div><div class="hub-kpi-val">${esc(fmtInt(ped.total_pedidos))}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Contestados</div><div class="hub-kpi-val">${esc(fmtInt(ped.contestados))}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Sin respuesta / vencidos</div><div class="hub-kpi-val">${esc(fmtInt(ped.sin_respuesta_o_vencidos))}</div></div>
              <div class="hub-kpi-card"><div class="hub-kpi-label">Tasa no respuesta</div><div class="hub-kpi-val">${esc(ped.tasa_no_respuesta_pct)}%</div></div>
            </div>
            <div class="hub-table-wrap">
              <table class="hub-table">
                <thead><tr><th>Fecha</th><th>Tema</th><th>Autores</th><th>Estado</th><th>Docs</th></tr></thead>
                <tbody>
                  ${ped.items
                    .map(
                      (p) => `
                      <tr>
                        <td style="white-space:nowrap;">${esc(fmtDate(p.fecha))}</td>
                        <td>${esc(p.tema)}</td>
                        <td>
                          ${(p.autores_resueltos?.length
                            ? p.autores_resueltos
                                .map((a) => (a.slug ? `<a href="/persona/${esc(a.slug)}" data-hub-link>${esc(a.nombre)}</a>` : esc(a.nombre)))
                                .join(", ")
                            : esc(p.autores_raw || "—"))}
                        </td>
                        <td><span class="hub-badge ${statusBadgeClass(p.estado)}">${esc(p.estado)}</span></td>
                        <td style="white-space:nowrap;">
                          ${p.url_oficio ? `<a href="${esc(safeUrl(p.url_oficio))}" target="_blank" rel="noopener noreferrer">Oficio ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(p.url_oficio)}" data-hub-pdf-title="Oficio — ${esc(p.tema.slice(0, 70))}" data-hub-pdf-context="Pedido de informes a ${esc(id.canonical_name)}">IA</button>` : ""}
                          ${p.url_contestacion ? ` · <a href="${esc(safeUrl(p.url_contestacion))}" target="_blank" rel="noopener noreferrer">Resp. ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(p.url_contestacion)}" data-hub-pdf-title="Respuesta — ${esc(p.tema.slice(0, 70))}" data-hub-pdf-context="Respuesta de ${esc(id.canonical_name)}">IA</button>` : ""}
                        </td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `
          : renderGapNotice(ped.motivo_brecha)}
        ${renderTrace(ped)}
      </section>

      <!-- Reservas UAIP -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Información declarada reservada (UAIP)</h2>
            <p class="hub-section-sub">Registros reportados conforme a la Ley 18.381.</p>
          </div>
          ${uaip.disponible ? `<span class="hub-badge">${esc(fmtInt(uaip.total))} registros</span>` : ""}
        </div>
        ${uaip.calidad_aviso ? `<div class="hub-notice hub-notice-warn" style="margin-bottom:12px;"><strong>Nota de calidad en origen:</strong> ${esc(uaip.calidad_aviso)}</div>` : ""}
        ${uaip.disponible
          ? `
            <div class="hub-table-wrap">
              <table class="hub-table">
                <thead><tr><th>Año / Mes</th><th>Contenido temático</th><th>Resolución</th></tr></thead>
                <tbody>
                  ${uaip.items
                    .map(
                      (u) => `
                      <tr>
                        <td style="white-space:nowrap;">${esc([u.anio_informe, u.mes_informe].filter(Boolean).join(" / "))}</td>
                        <td>${esc(u.contenido_tematico || u.reserva || "—")}<div class="hub-rank-meta">${esc(u.organismo_raw || "")}</div></td>
                        <td>${esc(u.resolucion || "—")}<div class="hub-rank-meta">${esc(u.fecha_resolucion || "")}</div></td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `
          : renderGapNotice(uaip.motivo_brecha)}
        ${renderTrace(uaip)}
      </section>

      <!-- TCR Live (lazy async) -->
      <!-- DDJJ de autoridades (JUTEP) -->
      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Declaraciones juradas de autoridades (JUTEP)</h2>
            <p class="hub-section-sub">${jutep.disponible ? `${esc(fmtInt(jutep.total))} declaraciones publicadas para este organismo.` : "Sin declaraciones juradas indexadas."} <a href="/jutep" data-hub-link>Explorar todo JUTEP →</a></p>
          </div>
        </div>
        ${jutep.disponible
          ? `
            <div class="hub-table-wrap">
              <table class="hub-table">
                <thead><tr><th>Autoridad / Archivo</th><th>Cargo</th><th>Año</th><th>Tipo</th><th>PDF</th></tr></thead>
                <tbody>
                  ${jutep.items
                    .map(
                      (j) => `
                      <tr>
                        <td>${j.persona_slug ? `<a href="/persona/${esc(j.persona_slug)}" data-hub-link>${esc(j.nombre)}</a>` : esc(j.nombre)}</td>
                        <td>${esc(j.cargo || "—")}</td>
                        <td>${esc(j.anio || "—")}</td>
                        <td>${esc(j.tipo_declaracion || "—")}</td>
                        <td style="white-space:nowrap;">${j.url_pdf ? `<a href="${esc(safeUrl(j.url_pdf))}" target="_blank" rel="noopener noreferrer">PDF ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(j.url_pdf)}" data-hub-pdf-title="DDJJ ${esc(j.nombre)}${j.anio ? ` (${esc(j.anio)})` : ""}" data-hub-pdf-context="${esc([j.cargo, id.canonical_name, j.tipo_declaracion].filter(Boolean).join(" · "))}">Resumir IA</button>` : "—"}</td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `
          : renderGapNotice(jutep.motivo_brecha || "No se encontraron declaraciones juradas indexadas en JUTEP para este organismo.")}
        ${renderTrace(jutep)}
      </section>

      <section class="hub-section" id="org-tcr-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Tribunal de Cuentas — Resoluciones recientes (en vivo)</h2>
            <p class="hub-section-sub">Consulta diferida al portal del TCR (ventana de últimos 90 días).</p>
          </div>
        </div>
        <div id="org-tcr-slot"><div class="hub-loading" style="padding:12px 0;">Consultando resoluciones recientes del TCR…</div></div>
      </section>

      <!-- Trámites & Datasets -->
      <div class="hub-spotlight-grid" style="grid-template-columns: repeat(2, minmax(0, 1fr));">
        <section class="hub-section" style="margin-bottom:0;">
          <div class="hub-section-head">
            <div><h2 class="hub-section-title">Trámites (${esc(fmtInt(tram.total))})</h2></div>
          </div>
          ${tram.disponible
            ? `<div class="hub-rank-list">
                ${tram.items
                  .map(
                    (t) => `<a class="hub-rank-row" href="${esc(safeUrl(t.url_tramite || t.url_online))}" target="_blank" rel="noopener noreferrer"><div><div class="hub-rank-name">${esc(t.nombre)} ↗</div><div class="hub-rank-meta">${esc(t.canales || t.institucion || "")}</div></div></a>`
                  )
                  .join("")}
              </div>`
            : renderGapNotice(tram.motivo_brecha)}
          ${renderTrace(tram)}
        </section>

        <section class="hub-section" style="margin-bottom:0;">
          <div class="hub-section-head">
            <div><h2 class="hub-section-title">Datos abiertos (${esc(fmtInt(ds.total))})</h2></div>
          </div>
          ${ds.disponible
            ? `<div class="hub-rank-list">
                ${ds.items
                  .map(
                    (x) => `<a class="hub-rank-row" href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener noreferrer"><div><div class="hub-rank-name">${esc(x.title)} ↗</div><div class="hub-rank-meta">${esc(x.formats || "")} · ${esc(fmtDate(x.metadata_modified))}</div></div></a>`
                  )
                  .join("")}
              </div>`
            : renderGapNotice(ds.motivo_brecha)}
          ${renderTrace(ds)}
        </section>
      </div>
    </div>
  `;

  // Year filter buttons & optional BCU FX toggle
  container.querySelectorAll("[data-org-anio]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const y = btn.dataset.orgAnio || "";
      const nextUrl = y ? `/organismo/${encodeURIComponent(slug)}?anio=${y}` : `/organismo/${encodeURIComponent(slug)}`;
      window.history.replaceState({}, "", nextUrl);
      renderOrganismoProfile(container, slug, y ? Number(y) : 0);
    });
  });
  const fxToggle = container.querySelector("#org-fx-toggle");
  if (fxToggle) {
    fxToggle.addEventListener("change", () => {
      const banner = container.querySelector("#org-fx-banner");
      if (banner) banner.hidden = !fxToggle.checked;
      container.querySelectorAll(".org-fx-col").forEach((el) => { el.hidden = !fxToggle.checked; });
    });
  }

  // Expand all child UEs button
  const expandBtn = container.querySelector("#btn-ue-expand");
  if (expandBtn) {
    expandBtn.addEventListener("click", () => {
      container.querySelectorAll(".hub-ue-extra").forEach((el) => { el.hidden = false; });
      expandBtn.remove();
    });
  }

  // Async live TCR lookup (never blocks main profile render)
  const tcrSlot = container.querySelector("#org-tcr-slot");
  hubApi
    .organismoTcr(slug)
    .then((tcr) => {
      if (!tcrSlot || !tcrSlot.isConnected) return;
      if (!tcr.disponible || !tcr.items?.length) {
        tcrSlot.innerHTML = renderGapNotice(
          tcr.motivo_brecha || "No aparecieron resoluciones recientes del TCR para este organismo en la ventana abierta de 90 días."
        ) + renderTrace(tcr);
        return;
      }
      tcrSlot.innerHTML = `
        <div class="hub-rank-list">
          ${tcr.items
            .map(
              (it) => `<a class="hub-rank-row" href="${esc(safeUrl(it.url))}" target="_blank" rel="noopener noreferrer"><div><div class="hub-rank-name">${esc(it.titulo || "Resolución TCR")} ↗</div><div class="hub-rank-meta">${esc(it.fecha || "")}</div></div></a>`
            )
            .join("")}
        </div>
        ${renderTrace(tcr)}
      `;
    })
    .catch(() => {
      if (tcrSlot && tcrSlot.isConnected) {
        tcrSlot.innerHTML = renderGapNotice("El portal del Tribunal de Cuentas no respondió en este momento.");
      }
    });
}
