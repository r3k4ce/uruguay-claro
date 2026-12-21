import { hubApi } from "./api.js";
import { esc, fmtDate, fmtInt, renderGapNotice, renderTrace, safeUrl } from "./format.js";

function confidenceBadge(conf, metodo) {
  if (conf === "curated_manual") {
    return `<span class="hub-badge hub-badge-ok" title="Vínculo verificado manualmente">Curado</span>`;
  }
  if (conf === "verified_rule") {
    return `<span class="hub-badge hub-badge-ok" title="Coincidencia digital única por nombre, apellidos, cámara y período">Verificado</span>`;
  }
  if (metodo === "escaneado_sin_texto") {
    return `<span class="hub-badge hub-badge-warn" title="PDF escaneado sin texto digital extraíble">Escaneado</span>`;
  }
  if (metodo === "pypdf_digital") {
    return `<span class="hub-badge">Texto digital</span>`;
  }
  return "";
}

export async function renderJutepExplorer(container) {
  const params = new URLSearchParams(window.location.search);
  let activeTab = params.get("tab") === "omisos" ? "omisos" : "declaraciones";

  container.innerHTML = `
    <div class="hub-container">
      <nav class="hub-breadcrumb"><a href="/" data-hub-link>Inicio</a> › <span>JUTEP (DDJJ y Omisos)</span></nav>
      <div class="hub-profile-head">
        <div>
          <h1 class="hub-profile-title">JUTEP — Declaraciones Juradas y Omisos</h1>
          <p class="hub-profile-sub">
            Explorador determinista del registro público de declaraciones juradas de bienes e ingresos, funcionarios declarados omisos y candidatos en incumplimiento.
          </p>
        </div>
      </div>

      <div class="hub-inline-links" style="margin-bottom:14px;" role="tablist" aria-label="Listados de JUTEP">
        <button type="button" role="tab" id="jutep-tab-dec" class="hub-chip ${activeTab === "declaraciones" ? "is-active" : ""}" aria-selected="${activeTab === "declaraciones"}">Declaraciones Juradas</button>
        <button type="button" role="tab" id="jutep-tab-om" class="hub-chip ${activeTab === "omisos" ? "is-active" : ""}" aria-selected="${activeTab === "omisos"}">Omisos e incumplimientos</button>
      </div>

      <div class="hub-filters">
        <input type="search" id="jutep-q" placeholder="Buscar por nombre, apellido, cargo u organismo…" value="${esc(params.get("q") || "")}" />
        <input type="text" id="jutep-anio" placeholder="Año (ej: 2025)" inputmode="numeric" style="max-width:130px;" />
        <select id="jutep-tipo"></select>
      </div>

      <section class="hub-section" id="jutep-results"><div class="hub-loading">Consultando índice oficial de JUTEP…</div></section>
    </div>
  `;

  const tabDec = container.querySelector("#jutep-tab-dec");
  const tabOm = container.querySelector("#jutep-tab-om");
  const qEl = container.querySelector("#jutep-q");
  const anioEl = container.querySelector("#jutep-anio");
  const tipoEl = container.querySelector("#jutep-tipo");
  const out = container.querySelector("#jutep-results");

  function syncTipoOptions() {
    if (activeTab === "declaraciones") {
      tipoEl.innerHTML = `
        <option value="">Todos los tipos</option>
        <option value="inicio">Inicio / Asunción</option>
        <option value="cese">Cese</option>
        <option value="periodica">Periódica / Bienal</option>
        <option value="candidato">Candidato</option>
      `;
    } else {
      tipoEl.innerHTML = `
        <option value="">Todas las listas</option>
        <option value="funcionario_omiso">Funcionarios omisos</option>
        <option value="candidato_incumplimiento">Candidatos en incumplimiento</option>
      `;
    }
  }

  function updateTabUi() {
    tabDec.classList.toggle("is-active", activeTab === "declaraciones");
    tabDec.setAttribute("aria-selected", String(activeTab === "declaraciones"));
    tabOm.classList.toggle("is-active", activeTab === "omisos");
    tabOm.setAttribute("aria-selected", String(activeTab === "omisos"));
    const nextUrl = activeTab === "omisos" ? "/jutep?tab=omisos" : "/jutep";
    window.history.replaceState({}, "", nextUrl);
    syncTipoOptions();
  }

  async function load() {
    out.innerHTML = `<div class="hub-loading">Consultando JUTEP…</div>`;
    try {
      const data = await hubApi.jutep({
        tab: activeTab,
        q: qEl.value.trim(),
        anio: anioEl.value.trim(),
        tipo: tipoEl.value,
        limit: 50,
      });

      if (data.blocked_privacy) {
        out.innerHTML = `<div class="hub-notice hub-notice-privacy">${esc(data.aviso)}</div>`;
        return;
      }

      if (!data.items?.length) {
        out.innerHTML = renderGapNotice("No se encontraron registros de JUTEP con esos filtros.") + renderTrace(data);
        return;
      }

      if (activeTab === "declaraciones") {
        out.innerHTML = `
          <p class="hub-section-sub" style="margin:0 0 8px;">${esc(fmtInt(data.total))} declaraciones juradas indexadas (mostrando ${esc(fmtInt(data.items.length))})</p>
          <div class="hub-table-wrap">
            <table class="hub-table">
              <thead>
                <tr>
                  <th>Nombre</th>
                  <th>Cargo</th>
                  <th>Organismo</th>
                  <th>Año</th>
                  <th>Tipo</th>
                  <th>Estado / Lectura</th>
                  <th>PDF oficial</th>
                </tr>
              </thead>
              <tbody>
                ${data.items
                  .map(
                    (r) => `
                    <tr>
                      <td>
                        ${r.persona_slug
                          ? `<a href="/persona/${esc(r.persona_slug)}" data-hub-link>${esc(r.nombre)}</a>`
                          : esc(r.nombre)}
                      </td>
                      <td>${esc(r.cargo || "—")}</td>
                      <td>
                        ${r.organismo_slug
                          ? `<a href="/organismo/${esc(r.organismo_slug)}" data-hub-link>${esc(r.organismo || "—")}</a>`
                          : esc(r.organismo || "—")}
                      </td>
                      <td style="white-space:nowrap;">${esc(r.anio || "—")}</td>
                      <td>${esc(r.tipo_declaracion || "—")}</td>
                      <td>${confidenceBadge(r.match_confidence, r.metodo_extraccion) || "—"}</td>
                      <td style="white-space:nowrap;">
                        ${r.url_pdf
                          ? `<a href="${esc(safeUrl(r.url_pdf))}" target="_blank" rel="noopener noreferrer">PDF ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(r.url_pdf)}" data-hub-pdf-title="DDJJ ${esc(r.nombre)}${r.anio ? ` (${esc(r.anio)})` : ""}" data-hub-pdf-context="${esc([r.cargo, r.organismo, r.tipo_declaracion].filter(Boolean).join(" · "))}">Resumir IA</button>`
                          : ""}
                      </td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
          ${renderTrace(data)}
        `;
      } else {
        out.innerHTML = `
          <div class="hub-notice hub-notice-privacy" style="margin-bottom:12px;">${esc(data.nota_privacidad || "")}</div>
          <p class="hub-section-sub" style="margin:0 0 8px;">${esc(fmtInt(data.total))} registros encontrados (mostrando ${esc(fmtInt(data.items.length))})</p>
          <div class="hub-table-wrap">
            <table class="hub-table">
              <thead>
                <tr>
                  <th>Lista</th>
                  <th>Nombre</th>
                  <th>C.I.</th>
                  <th>Organismo / Partido</th>
                  <th>Cargo / Candidatura</th>
                  <th>Fecha</th>
                </tr>
              </thead>
              <tbody>
                ${data.items
                  .map(
                    (r) => `
                    <tr>
                      <td><span class="hub-badge ${r.tipo_lista === "funcionario_omiso" ? "hub-badge-warn" : ""}">${r.tipo_lista === "funcionario_omiso" ? "Funcionario omiso" : "Candidato"}</span></td>
                      <td>${esc(r.nombre)}</td>
                      <td>${r.ci_masked ? `<code style="white-space:nowrap;">${esc(r.ci_masked)}</code>` : "—"}</td>
                      <td>${esc(r.organismo_o_partido || "—")}</td>
                      <td>${esc(r.cargo_o_departamento || "—")}</td>
                      <td style="white-space:nowrap;">${esc(r.fecha_omision ? fmtDate(r.fecha_omision) : r.anio || "—")}</td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
          <div class="hub-trace" style="margin-top:10px;">
            <strong>Fuentes oficiales:</strong>
            <a href="${esc(safeUrl(data.url_fuente))}" target="_blank" rel="noopener noreferrer">Funcionarios omisos (CKAN) ↗</a>
            · <a href="${esc(safeUrl(data.url_candidatos))}" target="_blank" rel="noopener noreferrer">Candidatos en incumplimiento (CKAN) ↗</a>
            ${data.actualizado_at ? ` · Última sincronización: ${esc(fmtDate(data.actualizado_at))}` : ""}
          </div>
        `;
      }
    } catch (err) {
      out.innerHTML = `<div class="hub-notice">${esc(err.message)}</div>`;
    }
  }

  tabDec.addEventListener("click", () => {
    if (activeTab === "declaraciones") return;
    activeTab = "declaraciones";
    updateTabUi();
    load();
  });
  tabOm.addEventListener("click", () => {
    if (activeTab === "omisos") return;
    activeTab = "omisos";
    updateTabUi();
    load();
  });

  let t = null;
  qEl.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(load, 180);
  });
  anioEl.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(load, 220);
  });
  tipoEl.addEventListener("change", load);

  syncTipoOptions();
  load();
}
