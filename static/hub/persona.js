import { hubApi } from "./api.js";
import { esc, fmtDate, fmtInt, fmtMoney, fmtPartido, renderGapNotice, renderTrace, safeUrl, statusBadgeClass } from "./format.js";

export async function renderPersonaProfile(container, slug) {
  container.innerHTML = `<div class="hub-container"><div class="hub-loading">Cargando ficha oficial del legislador/a…</div></div>`;
  let d;
  try {
    d = await hubApi.persona(slug);
  } catch (err) {
    container.innerHTML = `
      <div class="hub-container">
        <div class="hub-error">
          <h2>Legislador/a no encontrado/a</h2>
          <p class="hub-profile-sub">${esc(err.message)}</p>
          <p style="margin-top:14px;"><a class="hub-chip" href="/personas" data-hub-link>Ver nómina de Diputados</a></p>
        </div>
      </div>
    `;
    return;
  }

  const id = d.identidad;
  const escSal = d.escala_salarial_cargo;
  const asist = d.asistencias || { disponible: false };
  const ddjj = d.declaraciones_jutep || { disponible: false, items: [] };
  const ped = d.pedidos_informes;
  const isSenado = (id.camara || "").includes("Senadores");

  container.innerHTML = `
    <div class="hub-container">
      <nav class="hub-breadcrumb">
        <a href="/" data-hub-link>Inicio</a> › <a href="/personas" data-hub-link>Legisladores</a> › <span>${esc(id.canonical_name)}</span>
      </nav>

      <div class="hub-profile-head">
        <div>
          <div class="hub-inline-links">
            <span class="hub-badge hub-badge-accent">${esc(id.camara)} · Leg. ${esc(id.legislatura)}</span>
            ${id.cargo ? `<span class="hub-badge hub-badge-ok">${esc(id.cargo)}</span>` : ""}
            ${id.partido ? `<span class="hub-badge">${esc(fmtPartido(id.partido))}</span>` : ""}
            ${id.departamento && id.departamento !== "Nacional" ? `<span class="hub-badge">${esc(id.departamento)}</span>` : ""}
            ${id.hoja_votacion ? `<span class="hub-badge">Lista ${esc(id.hoja_votacion)}</span>` : ""}
          </div>
          <h1 class="hub-profile-title">${esc(id.canonical_name)}</h1>
          <p class="hub-profile-sub">Nómina oficial: ${esc(id.nombre_oficial)}${id.sustituciones ? ` · ${esc(id.sustituciones)}` : ""}</p>
        </div>
        <button type="button" class="hub-ai-btn" data-hub-ask="Resumí la actividad pública registrada de ${esc(id.canonical_name)} (${esc(id.camara)}).">
          Explicar con Asistente IA
        </button>
      </div>

      <div class="hub-kpi-grid">
        <div class="hub-kpi-card">
          <div class="hub-kpi-label">Asistencia a sesiones</div>
          <div class="hub-kpi-val">${asist.disponible ? `${esc(asist.porcentaje_asistencias)}%` : "No disponible"}</div>
          <div class="hub-kpi-sub">${asist.disponible ? `${esc(fmtInt(asist.asistencias))} de ${esc(fmtInt(asist.citaciones))} citaciones` : "Sin coincidencia única"}</div>
        </div>
        <div class="hub-kpi-card">
          <div class="hub-kpi-label">DDJJ JUTEP vinculadas</div>
          <div class="hub-kpi-val">${esc(fmtInt(ddjj.total || 0))}</div>
          <div class="hub-kpi-sub">${ddjj.disponible ? "PDF digital verificado o curado" : "Ver PDFs escaneados en /jutep"}</div>
        </div>
        <div class="hub-kpi-card">
          <div class="hub-kpi-label">Pedidos de informes</div>
          <div class="hub-kpi-val">${isSenado ? "Sin dato abierto" : esc(fmtInt(ped.total_pedidos))}</div>
          <div class="hub-kpi-sub">${isSenado ? "CSV Senado con timeout en origen" : `${esc(fmtInt(ped.contestados))} contestados · ${esc(fmtInt(ped.sin_respuesta_o_vencidos))} sin resp./venc.`}</div>
        </div>
        <div class="hub-kpi-card">
          <div class="hub-kpi-label">Escala nominal del cargo</div>
          <div class="hub-kpi-val">${escSal.disponible ? esc(fmtMoney(escSal.total_nominal, "UYU", false)) : "No disponible"}</div>
          <div class="hub-kpi-sub">Escala oficial (${esc(escSal.cargo || "cargo")}, no recibo personal)</div>
        </div>
      </div>

      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Asistencias a sesiones (Leg. 50)</h2>
            <p class="hub-section-sub">Categorías exactas publicadas por Parlamento del Uruguay para esta cámara.</p>
          </div>
        </div>
        ${asist.disponible
          ? `
            <div class="hub-table-wrap">
              <table class="hub-table">
                <thead>
                  <tr>
                    <th class="hub-num">Citaciones</th>
                    <th class="hub-num">Asistencias</th>
                    <th class="hub-num">% Asist.</th>
                    <th class="hub-num">Faltas c/aviso</th>
                    <th class="hub-num">Faltas s/aviso</th>
                    <th class="hub-num">No citado (licencia)</th>
                    <th class="hub-num">Pasaje a Pres.</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td class="hub-num">${esc(fmtInt(asist.citaciones))}</td>
                    <td class="hub-num">${esc(fmtInt(asist.asistencias))}</td>
                    <td class="hub-num"><strong>${esc(asist.porcentaje_asistencias)}%</strong></td>
                    <td class="hub-num">${esc(fmtInt(asist.faltas_con_aviso))} (${esc(asist.porcentaje_faltas_aviso)}%)</td>
                    <td class="hub-num">${esc(fmtInt(asist.faltas_sin_aviso))} (${esc(asist.porcentaje_faltas_sin_aviso)}%)</td>
                    <td class="hub-num">${esc(fmtInt(asist.no_citado_licencia))}</td>
                    <td class="hub-num">${esc(fmtInt(asist.pasajes_presidente))}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          `
          : renderGapNotice(asist.motivo_brecha)}
        ${renderTrace(asist)}
      </section>

      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Declaraciones Juradas (JUTEP)</h2>
            <p class="hub-section-sub">Solo se muestran vínculos verificados por nombre y apellidos digitales o curados manualmente. <a href="/jutep" data-hub-link>Explorar todo JUTEP →</a></p>
          </div>
        </div>
        ${ddjj.disponible
          ? `
            <div class="hub-table-wrap">
              <table class="hub-table">
                <thead><tr><th>Año</th><th>Cargo</th><th>Tipo</th><th>Vínculo</th><th>PDF oficial</th></tr></thead>
                <tbody>
                  ${ddjj.items
                    .map(
                      (j) => `
                      <tr>
                        <td>${esc(j.anio || "—")}</td>
                        <td>${esc(j.cargo || "—")}</td>
                        <td>${esc(j.tipo_declaracion || "—")}</td>
                        <td><span class="hub-badge hub-badge-ok">${j.match_confidence === "curated_manual" ? "Curado" : "Verificado"}</span></td>
                        <td style="white-space:nowrap;"><a href="${esc(safeUrl(j.url_pdf))}" target="_blank" rel="noopener noreferrer">PDF ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(j.url_pdf)}" data-hub-pdf-title="DDJJ ${esc(id.canonical_name)}${j.anio ? ` (${esc(j.anio)})` : ""}" data-hub-pdf-context="${esc([j.cargo, j.organismo, j.tipo_declaracion].filter(Boolean).join(" · "))}">Resumir IA</button></td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `
          : renderGapNotice(ddjj.motivo_brecha)}
        ${renderTrace(ddjj)}
      </section>

      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Pedidos de informes presentados</h2>
            <p class="hub-section-sub">Separación determinista de coautores; solo se vinculan coincidencias únicas en la nómina de Legislatura 50.</p>
          </div>
        </div>
        ${ped.disponible
          ? `
            ${ped.por_organismo?.length
              ? `
                <div class="hub-ue-chips" style="margin-bottom:14px;">
                  ${ped.por_organismo
                    .map((o) =>
                      o.organismo_slug
                        ? `<a class="hub-chip" href="/organismo/${esc(o.organismo_slug)}" data-hub-link>${esc(o.organismo_nombre)} (${esc(fmtInt(o.cantidad))})</a>`
                        : `<span class="hub-chip">${esc(o.organismo_nombre)} (${esc(fmtInt(o.cantidad))})</span>`
                    )
                    .join("")}
                </div>
              `
              : ""}
            <div class="hub-table-wrap">
              <table class="hub-table">
                <thead><tr><th>Fecha</th><th>Organismo consultado</th><th>Tema</th><th>Estado</th><th>Docs</th></tr></thead>
                <tbody>
                  ${ped.items
                    .map(
                      (p) => `
                      <tr>
                        <td style="white-space:nowrap;">${esc(fmtDate(p.fecha))}</td>
                        <td>${p.organismo_slug ? `<a href="/organismo/${esc(p.organismo_slug)}" data-hub-link>${esc(p.organismo_nombre)}</a>` : esc(p.organismo_nombre)}</td>
                        <td>${esc(p.tema)}</td>
                        <td><span class="hub-badge ${statusBadgeClass(p.estado)}">${esc(p.estado)}</span></td>
                        <td style="white-space:nowrap;">
                          ${p.url_oficio ? `<a href="${esc(safeUrl(p.url_oficio))}" target="_blank" rel="noopener noreferrer">Oficio ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(p.url_oficio)}" data-hub-pdf-title="Oficio — ${esc(p.tema.slice(0, 70))}" data-hub-pdf-context="Pedido de informes de ${esc(id.canonical_name)}">IA</button>` : ""}
                          ${p.url_contestacion ? ` · <a href="${esc(safeUrl(p.url_contestacion))}" target="_blank" rel="noopener noreferrer">Resp. ↗</a> <button type="button" class="hub-mini-btn" data-hub-pdf-url="${esc(p.url_contestacion)}" data-hub-pdf-title="Respuesta — ${esc(p.tema.slice(0, 70))}" data-hub-pdf-context="Respuesta a pedido de ${esc(id.canonical_name)}">IA</button>` : ""}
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

      <section class="hub-section">
        <div class="hub-section-head">
          <div><h2 class="hub-section-title">Escala salarial oficial del cargo</h2></div>
        </div>
        <div class="hub-notice">${esc(escSal.nota)}</div>
        ${renderTrace(escSal)}
      </section>

      <section class="hub-section">
        <div class="hub-section-head">
          <div>
            <h2 class="hub-section-title">Brechas de datos (transparencia)</h2>
            <p class="hub-section-sub">Qué información no está cruzada automáticamente en esta ficha y por qué:</p>
          </div>
          <span class="hub-badge hub-badge-warn">Alcance</span>
        </div>
        <ul style="margin:0; padding-left:18px; font-size:13.5px; color:var(--ink-secondary); line-height:1.6;">
          ${(d.brechas_conocidas || []).map((b) => `<li>${esc(b)}</li>`).join("")}
        </ul>
      </section>
    </div>
  `;
}
