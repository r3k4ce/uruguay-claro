import { hubApi } from "./api.js";
import { esc, safeUrl } from "./format.js";

function renderSafeLines(text) {
  const lines = String(text || "")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (!lines.length) return "";
  const blocks = [];
  let listBuf = [];
  const flushList = () => {
    if (listBuf.length) {
      blocks.push(`<ul class="hub-dialog-list">${listBuf.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`);
      listBuf = [];
    }
  };
  for (const line of lines) {
    if (/^[-*•]\s+/.test(line)) {
      listBuf.push(line.replace(/^[-*•]\s+/, ""));
    } else {
      flushList();
      blocks.push(`<p class="hub-dialog-p">${esc(line)}</p>`);
    }
  }
  flushList();
  return blocks.join("");
}

function ensureDialog() {
  let dlg = document.querySelector("#hub-pdf-dialog");
  if (dlg) return dlg;
  dlg = document.createElement("dialog");
  dlg.id = "hub-pdf-dialog";
  dlg.className = "hub-dialog";
  dlg.setAttribute("closedby", "any");
  dlg.setAttribute("aria-labelledby", "hub-pdf-dialog-title");
  dlg.innerHTML = `
    <div class="hub-dialog-card">
      <div class="hub-dialog-head">
        <div class="hub-dialog-title-wrap">
          <h2 id="hub-pdf-dialog-title" class="hub-dialog-title">Resumen de documento oficial</h2>
          <div id="hub-pdf-dialog-meta" class="hub-dialog-meta"></div>
        </div>
        <button type="button" class="hub-dialog-x" data-dialog-close aria-label="Cerrar ventana">×</button>
      </div>
      <div id="hub-pdf-dialog-body" class="hub-dialog-body"></div>
      <div class="hub-dialog-foot">
        <a id="hub-pdf-dialog-open" class="hub-chip" href="#" target="_blank" rel="noopener noreferrer">Abrir PDF oficial ↗</a>
        <div class="hub-inline-links">
          <button type="button" class="hub-ai-btn" id="hub-pdf-dialog-ask" hidden>Seguir en Asistente IA</button>
          <button type="button" class="hub-chip" data-dialog-close>Cerrar</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(dlg);

  dlg.addEventListener("click", (e) => {
    if (e.target === dlg || e.target.closest?.("[data-dialog-close]")) {
      dlg.close();
    }
  });
  return dlg;
}

function modeBadge(modo) {
  if (modo === "ia") return `<span class="hub-badge hub-badge-ok">Resumen IA</span>`;
  if (modo === "extracto_sin_ia") return `<span class="hub-badge hub-badge-warn">Extracto literal sin IA</span>`;
  return `<span class="hub-badge hub-badge-warn">PDF escaneado</span>`;
}

export async function openPdfSummaryModal({ url, title = "", context = "" }) {
  const dlg = ensureDialog();
  const titleEl = dlg.querySelector("#hub-pdf-dialog-title");
  const metaEl = dlg.querySelector("#hub-pdf-dialog-meta");
  const bodyEl = dlg.querySelector("#hub-pdf-dialog-body");
  const openLink = dlg.querySelector("#hub-pdf-dialog-open");
  const askBtn = dlg.querySelector("#hub-pdf-dialog-ask");

  const safeHref = safeUrl(url);
  titleEl.textContent = title || "Resumen de documento oficial";
  openLink.href = safeHref;
  metaEl.innerHTML = `<span class="hub-badge">Leyendo documento oficial…</span>`;
  askBtn.hidden = true;
  bodyEl.innerHTML = `<div class="hub-loading" style="padding:20px 0;">Descargando texto del PDF oficial (cédulas enmascaradas)…</div>`;

  if (!dlg.open) dlg.showModal();

  try {
    const res = await hubApi.summarizePdf(url, title, context);
    metaEl.innerHTML = `
      ${modeBadge(res.modo)}
      ${res.paginas ? `<span class="hub-badge">${esc(res.paginas)} pág.</span>` : ""}
      ${res.modelo ? `<span class="hub-badge">${esc(res.modelo)}</span>` : ""}
    `;
    const parts = [];
    if (res.aviso) {
      parts.push(`<div class="hub-notice ${res.modo === "ia" ? "" : "hub-notice-warn"}" style="margin-bottom:12px;">${esc(res.aviso)}</div>`);
    }
    if (res.resumen) {
      parts.push(`<div class="hub-dialog-summary">${renderSafeLines(res.resumen)}</div>`);
    }
    if (res.extracto_literal) {
      const openAttr = res.resumen ? "" : " open";
      parts.push(`
        <details class="hub-dialog-details"${openAttr}>
          <summary>Ver texto literal extraído (C.I. enmascarada)</summary>
          <pre class="hub-dialog-pre">${esc(res.extracto_literal)}</pre>
        </details>
      `);
    }
    bodyEl.innerHTML = parts.join("") || `<div class="hub-notice">No se obtuvo texto legible del documento.</div>`;

    askBtn.hidden = false;
    askBtn.onclick = () => {
      dlg.close();
      const q = `Analizá este documento oficial (${title || "PDF"}): ${url}`;
      if (typeof window.__ucSwitchView === "function") {
        window.__ucSwitchView("asistente");
      }
      const promptEl = document.querySelector("#prompt-input");
      if (promptEl) {
        promptEl.value = q;
        promptEl.dispatchEvent(new Event("input", { bubbles: true }));
        promptEl.focus();
      }
    };
  } catch (err) {
    metaEl.innerHTML = `<span class="hub-badge hub-badge-warn">No disponible</span>`;
    bodyEl.innerHTML = `
      <div class="hub-notice hub-notice-warn">
        ${esc(err.message || "No se pudo leer el PDF oficial en este momento.")}
        Podés abrir el documento directamente con el botón <strong>Abrir PDF oficial ↗</strong>.
      </div>
    `;
  }
}
