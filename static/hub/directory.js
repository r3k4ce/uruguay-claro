import { hubApi } from "./api.js";
import { esc, fmtInt, fmtMoney, statusBadgeClass } from "./format.js";

export async function renderOrganismosDirectory(container) {
  container.innerHTML = `
    <div class="hub-container">
      <nav class="hub-breadcrumb"><a href="/" data-hub-link>Inicio</a> › <span>Organismos</span></nav>
      <div class="hub-profile-head">
        <div>
          <h1 class="hub-profile-title">Organismos públicos de Uruguay</h1>
          <p class="hub-profile-sub">Administración Central, Art. 220, Entes Autónomos y Servicios Descentralizados (Art. 221), Gobiernos Departamentales y Unidades Ejecutoras.</p>
        </div>
      </div>
      <div class="hub-filters">
        <input type="search" id="dir-org-q" placeholder="Filtrar por nombre o sigla (ej: MSP, ASSE, UTE, Canelones)…" />
        <select id="dir-org-clasif">
          <option value="">Todas las clasificaciones</option>
          <option value="Administración Central">Administración Central</option>
          <option value="Art. 220">Organismos del Art. 220</option>
          <option value="Art. 221">Entes y Serv. Descentralizados (Art. 221)</option>
          <option value="Gobiernos Departamentales">Intendencias y Juntas</option>
        </select>
        <select id="dir-org-sort">
          <option value="compras">Ordenar por cantidad de compras</option>
          <option value="presupuesto">Ordenar por presupuesto 2026</option>
          <option value="pedidos">Ordenar por pedidos de informes</option>
          <option value="nombre">Ordenar A–Z</option>
        </select>
        <label class="hub-checkbox"><input type="checkbox" id="dir-org-ues" /> Incluir Unidades Ejecutoras</label>
      </div>
      <section class="hub-section" id="dir-org-results"><div class="hub-loading">Cargando organismos…</div></section>
    </div>
  `;

  const qEl = container.querySelector("#dir-org-q");
  const clEl = container.querySelector("#dir-org-clasif");
  const sortEl = container.querySelector("#dir-org-sort");
  const ueEl = container.querySelector("#dir-org-ues");
  const out = container.querySelector("#dir-org-results");

  async function load() {
    out.innerHTML = `<div class="hub-loading">Consultando organismos…</div>`;
    try {
      const data = await hubApi.organismos({
        q: qEl.value.trim(),
        clasificacion: clEl.value,
        sort: sortEl.value,
        include_ues: ueEl.checked ? "true" : "false",
        limit: 120,
      });
      if (!data.items?.length) {
        out.innerHTML = `<div class="hub-notice">No se encontraron organismos con esos filtros.</div>`;
        return;
      }
      out.innerHTML = `
        <p class="hub-section-sub" style="margin:0 0 8px;">${esc(fmtInt(data.total))} resultados</p>
        <div class="hub-table-wrap">
          <table class="hub-table">
            <thead>
              <tr>
                <th>Organismo</th>
                <th>Clasificación</th>
                <th class="hub-num">Presup. 2026 (UYU)</th>
                <th class="hub-num">Adjudicaciones</th>
                <th class="hub-num">Pedidos inf.</th>
              </tr>
            </thead>
            <tbody>
              ${data.items
                .map(
                  (r) => `
                  <tr>
                    <td>
                      <a href="/organismo/${esc(r.slug)}" data-hub-link>${esc(r.canonical_name)}</a>
                      ${r.short_name ? `<span class="hub-badge hub-badge-accent" style="margin-left:6px;">${esc(r.short_name)}</span>` : ""}
                      ${r.entity_type === "ue" ? `<span class="hub-badge" style="margin-left:4px;">UE</span>` : ""}
                    </td>
                    <td>${esc(r.clasificacion || "")}</td>
                    <td class="hub-num">${r.presupuesto_2026_uyu != null ? esc(fmtMoney(r.presupuesto_2026_uyu, "UYU", true)) : `<span class="hub-badge">No aplica</span>`}</td>
                    <td class="hub-num">${esc(fmtInt(r.compras_count))}</td>
                    <td class="hub-num">${r.pedidos_count > 0 ? esc(fmtInt(r.pedidos_count)) : "—"}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="hub-notice">${esc(err.message)}</div>`;
    }
  }

  let t = null;
  qEl.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(load, 180);
  });
  clEl.addEventListener("change", load);
  sortEl.addEventListener("change", load);
  ueEl.addEventListener("change", load);
  load();
}

export async function renderProveedoresDirectory(container) {
  container.innerHTML = `
    <div class="hub-container">
      <nav class="hub-breadcrumb"><a href="/" data-hub-link>Inicio</a> › <span>Proveedores</span></nav>
      <div class="hub-profile-head">
        <div>
          <h1 class="hub-profile-title">Proveedores del Estado</h1>
          <p class="hub-profile-sub">Ranking determinista por moneda original (sin mezclar UYU/USD/UI y excluyendo anomalías OCDS en cuarentena). Cruzado con RUPE.</p>
        </div>
      </div>
      <div class="hub-filters">
        <input type="search" id="dir-prov-q" placeholder="Buscar razón social o RUT de 12 dígitos…" />
        <select id="dir-prov-anio">
          <option value="">Todos los años (2024–2026)</option>
          <option value="2026">Año: 2026</option>
          <option value="2025">Año: 2025</option>
          <option value="2024">Año: 2024</option>
        </select>
        <select id="dir-prov-cur">
          <option value="UYU">Moneda: Pesos (UYU)</option>
          <option value="USD">Moneda: Dólares (USD)</option>
          <option value="UI">Moneda: Unidades Indexadas (UI)</option>
          <option value="EUR">Moneda: Euros (EUR)</option>
        </select>
        <select id="dir-prov-est">
          <option value="">Cualquier estado RUPE</option>
          <option value="ACTIVO">ACTIVO</option>
          <option value="EN INGRESO">EN INGRESO</option>
          <option value="SUSPENDIDO">SUSPENDIDO</option>
        </select>
        <select id="dir-prov-sort">
          <option value="monto">Mayor monto adjudicado</option>
          <option value="adjudicaciones">Más adjudicaciones</option>
        </select>
      </div>
      <section class="hub-section" id="dir-prov-results"><div class="hub-loading">Cargando proveedores…</div></section>
    </div>
  `;

  const qEl = container.querySelector("#dir-prov-q");
  const anioEl = container.querySelector("#dir-prov-anio");
  const curEl = container.querySelector("#dir-prov-cur");
  const estEl = container.querySelector("#dir-prov-est");
  const sortEl = container.querySelector("#dir-prov-sort");
  const out = container.querySelector("#dir-prov-results");
  const initAnio = new URLSearchParams(window.location.search).get("anio");
  if (initAnio && anioEl) anioEl.value = initAnio;

  async function load() {
    out.innerHTML = `<div class="hub-loading">Consultando proveedores…</div>`;
    try {
      const data = await hubApi.proveedores({
        q: qEl.value.trim(),
        anio: anioEl.value,
        moneda: curEl.value,
        estado: estEl.value,
        sort: sortEl.value,
        limit: 60,
      });
      if (data.blocked_privacy) {
        out.innerHTML = `<div class="hub-notice hub-notice-privacy">${esc(data.aviso)}</div>`;
        return;
      }
      if (!data.items?.length) {
        out.innerHTML = `<div class="hub-notice">Sin proveedores coincidentes en ${esc(curEl.value)}.</div>`;
        return;
      }
      out.innerHTML = `
        <p class="hub-section-sub" style="margin:0 0 8px;">${esc(fmtInt(data.total))} proveedores con adjudicaciones válidas en <strong>${esc(data.moneda)}</strong> (mostrando top ${esc(data.items.length)})</p>
        <div class="hub-table-wrap">
          <table class="hub-table">
            <thead>
              <tr>
                <th>Proveedor</th>
                <th>RUT / ID</th>
                <th>Depto. / Estado RUPE</th>
                <th class="hub-num">Adjud.</th>
                <th class="hub-num">Org.</th>
                <th class="hub-num">Total (${esc(data.moneda)})</th>
              </tr>
            </thead>
            <tbody>
              ${data.items
                .map(
                  (r) => `
                  <tr>
                    <td><a href="/proveedor/${esc(r.rut || r.slug)}${anioEl.value ? `?anio=${esc(anioEl.value)}` : ""}" data-hub-link>${esc(r.canonical_name)}</a></td>
                    <td><code>${esc(r.rut)}</code></td>
                    <td>${esc(r.departamento || "—")} ${r.rupe_estado ? `<span class="hub-badge ${statusBadgeClass(r.rupe_estado)}">${esc(r.rupe_estado)}</span>` : ""}</td>
                    <td class="hub-num">${esc(fmtInt(r.adjudicaciones))}</td>
                    <td class="hub-num">${esc(fmtInt(r.organismos_distintos))}</td>
                    <td class="hub-num"><strong>${esc(fmtMoney(r.total_monto, data.moneda, false))}</strong></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="hub-notice">${esc(err.message)}</div>`;
    }
  }

  let t = null;
  qEl.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(load, 180);
  });
  anioEl.addEventListener("change", load);
  curEl.addEventListener("change", load);
  estEl.addEventListener("change", load);
  sortEl.addEventListener("change", load);
  load();
}

export async function renderPersonasDirectory(container) {
  container.innerHTML = `
    <div class="hub-container">
      <nav class="hub-breadcrumb"><a href="/" data-hub-link>Inicio</a> › <span>Legisladores</span></nav>
      <div class="hub-profile-head">
        <div>
          <h1 class="hub-profile-title">Legisladores — Parlamento (Leg. 50)</h1>
          <p class="hub-profile-sub">Cámara de Senadores y Cámara de Representantes con asistencias a sesiones, pedidos de informes (Diputados) y declaraciones juradas digitales de JUTEP vinculadas sin falsos positivos.</p>
        </div>
      </div>
      <div class="hub-filters">
        <input type="search" id="dir-pers-q" placeholder="Buscar por nombre o apellido…" />
        <select id="dir-pers-camara">
          <option value="">Todas las cámaras</option>
          <option value="senadores">Cámara de Senadores</option>
          <option value="diputados">Cámara de Representantes</option>
        </select>
        <select id="dir-pers-partido">
          <option value="">Todos los partidos</option>
          <option value="Frente Amplio">Frente Amplio</option>
          <option value="Partido Nacional">Partido Nacional</option>
          <option value="Partido Colorado">Partido Colorado</option>
          <option value="Identidad Soberana">Identidad Soberana</option>
          <option value="Cabildo Abierto">Cabildo Abierto</option>
          <option value="Partido Independiente">Partido Independiente</option>
        </select>
      </div>
      <section class="hub-section" id="dir-pers-results"><div class="hub-loading">Cargando legisladores…</div></section>
    </div>
  `;

  const qEl = container.querySelector("#dir-pers-q");
  const cEl = container.querySelector("#dir-pers-camara");
  const pEl = container.querySelector("#dir-pers-partido");
  const out = container.querySelector("#dir-pers-results");

  async function load() {
    out.innerHTML = `<div class="hub-loading">Consultando legisladores…</div>`;
    try {
      const data = await hubApi.personas({ q: qEl.value.trim(), camara: cEl.value, partido: pEl.value, limit: 150 });
      if (!data.items?.length) {
        out.innerHTML = `<div class="hub-notice">No se encontraron legisladores con esos filtros.</div>`;
        return;
      }
      out.innerHTML = `
        <p class="hub-section-sub" style="margin:0 0 8px;">${esc(fmtInt(data.total))} legisladores/suplentes</p>
        <div class="hub-table-wrap">
          <table class="hub-table">
            <thead>
              <tr>
                <th>Legislador/a</th>
                <th>Cámara / Cargo</th>
                <th>Partido</th>
                <th>Depto.</th>
                <th class="hub-num">Asistencia</th>
                <th class="hub-num">DDJJ</th>
                <th class="hub-num">Pedidos</th>
              </tr>
            </thead>
            <tbody>
              ${data.items
                .map(
                  (r) => `
                  <tr>
                    <td><a href="/persona/${esc(r.slug)}" data-hub-link>${esc(r.canonical_name)}</a></td>
                    <td>${r.camara === "Cámara de Senadores" ? `<span class="hub-badge hub-badge-accent">Senado</span>` : `<span class="hub-badge">Diputados</span>`}${r.cargo && r.cargo !== "Diputado/a" && r.cargo !== "Senador/a" ? ` <span class="hub-badge hub-badge-ok">${esc(r.cargo)}</span>` : ""}</td>
                    <td>${esc(r.partido || "—")}</td>
                    <td>${esc(r.departamento || "—")}</td>
                    <td class="hub-num">${r.asistencia_pct !== null && r.asistencia_pct !== undefined ? `${esc(r.asistencia_pct)}%` : "—"}</td>
                    <td class="hub-num">${r.ddjj_count > 0 ? `<span class="hub-badge hub-badge-ok">${esc(fmtInt(r.ddjj_count))}</span>` : "—"}</td>
                    <td class="hub-num">${r.camara === "Cámara de Senadores" ? "—" : (r.pedidos_count > 0 ? `<strong>${esc(fmtInt(r.pedidos_count))}</strong>` : "0")}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="hub-notice">${esc(err.message)}</div>`;
    }
  }

  let t = null;
  qEl.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(load, 180);
  });
  cEl.addEventListener("change", load);
  pEl.addEventListener("change", load);
  load();
}
