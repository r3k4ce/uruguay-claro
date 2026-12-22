import { useState, type FormEvent } from "react";
import { generarEscrito, type EscritoPayload, type EscritoResponse } from "../api/legacy";
import { showToast } from "../lib/assistantStorage";
import { buildAssistantHref } from "../router";

type EscritoTipo =
  | "acceso_informacion"
  | "defensa_consumidor"
  | "reclamo_laboral"
  | "peticion_administrativa"
  | "reclamo_regulador";

const ESCRITO_TABS: ReadonlyArray<{ id: EscritoTipo; label: string }> = [
  { id: "acceso_informacion", label: "Acceso a la información" },
  { id: "defensa_consumidor", label: "Defensa del Consumidor" },
  { id: "reclamo_laboral", label: "Reclamo laboral (MTSS)" },
  { id: "peticion_administrativa", label: "Petición administrativa" },
  { id: "reclamo_regulador", label: "Reclamo ante regulador" },
];

const ESCRITO_META = new Map<
  EscritoTipo,
  { orgLabel: string; orgPh: string; asuntoPh: string }
>([
  [
    "acceso_informacion",
    {
      orgLabel: "Organismo público destinatario",
      orgPh: "Ej.: Ministerio de Salud Pública",
      asuntoPh: "Ej.: Tiempos de espera en policlínicas 2026",
    },
  ],
  [
    "defensa_consumidor",
    {
      orgLabel: "Empresa o comercio",
      orgPh: "Ej.: Cadena de electrodomésticos",
      asuntoPh: "Ej.: Incumplimiento de garantía / cobro indebido",
    },
  ],
  [
    "reclamo_laboral",
    {
      orgLabel: "Nombre o razón social del empleador",
      orgPh: "Ej.: Empresa S.A.",
      asuntoPh: "Ej.: Reclamo de liquidación y despido",
    },
  ],
  [
    "peticion_administrativa",
    {
      orgLabel: "Organismo público destinatario",
      orgPh: "Ej.: Intendencia de Montevideo",
      asuntoPh: "Ej.: Solicitud formal al amparo del Art. 318",
    },
  ],
  [
    "reclamo_regulador",
    {
      orgLabel: "Empresa prestadora denunciada",
      orgPh: "Ej.: UTE, OSE, operador móvil, banco",
      asuntoPh: "Ej.: Sobrefacturación / falta de servicio",
    },
  ],
]);

function PlazoBanner({ plazos }: { plazos?: EscritoResponse["plazos"] }) {
  if (!plazos?.vencimiento_base_texto) {
    return null;
  }
  return (
    <div className="calc-summary-banner">
      <span className="calc-summary-kicker">Plazo legal calculado desde hoy</span>
      <span className="calc-summary-value">{plazos.vencimiento_base_texto}</span>
      <span className="calc-summary-sub">
        {plazos.plazo_base_habiles} días hábiles
        {plazos.vencimiento_prorroga_texto
          ? ` · Con prórroga (${plazos.plazo_prorroga_habiles} días): ${plazos.vencimiento_prorroga_texto}`
          : ""}
      </span>
    </div>
  );
}

function extractEscritoFields(result: EscritoResponse) {
  return {
    letterText: result.texto_escrito ?? result.borrador_texto ?? result.texto ?? "",
    title: result.titulo ?? "Borrador listo",
    pasos: result.siguientes_pasos ?? result.pasos_siguientes ?? result.pasos ?? [],
    marco: result.marco_legal ?? [],
  };
}

function EscritoResultCard({
  result,
  orgName,
  onNavigate,
}: {
  result: EscritoResponse;
  orgName: string;
  onNavigate: (to: string) => void;
}) {
  const { letterText, title, pasos, marco } = extractEscritoFields(result);

  async function handleCopy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(letterText);
      showToast("Borrador copiado");
    } catch {
      showToast("No se pudo copiar automáticamente");
    }
  }

  function handleDownload(): void {
    const slug =
      title
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
        .slice(0, 48) || "escrito";
    const blob = new Blob([letterText], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${slug}.txt`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    showToast("Archivo descargado");
  }

  return (
    <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="surface-top-row" style={{ flexWrap: "wrap", gap: 10 }}>
        <div>
          <h2 className="surface-title">{title}</h2>
          {result.canal_presentacion ? (
            <p className="surface-muted" style={{ margin: "4px 0 0" }}>
              {result.canal_presentacion}
            </p>
          ) : null}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-primary-modern"
            onClick={() => void handleCopy()}
          >
            Copiar texto
          </button>
          <button type="button" className="btn-outline-modern" onClick={handleDownload}>
            Descargar .txt
          </button>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Revisá y mejorá en lenguaje claro y formal este borrador de ${title} para ${orgName || "el destinatario"}:\n\n${letterText.slice(0, 1200)}`,
                  "leyes",
                ),
              )
            }
          >
            Ajustar con el Asistente →
          </button>
        </div>
      </div>
      <PlazoBanner plazos={result.plazos} />
      {marco.length > 0 ? (
        <div className="bjn-tema-list">
          {marco.map((ley) => (
            <span key={ley} className="mono-pill">
              {ley}
            </span>
          ))}
        </div>
      ) : null}
      <pre className="escrito-letter">{letterText}</pre>
      {pasos.length > 0 ? (
        <div>
          <h3 className="surface-title" style={{ fontSize: 14.5, margin: "0 0 6px" }}>
            Pasos para presentarlo
          </h3>
          <ol className="serv-steps-list">
            {pasos.map((paso) => (
              <li key={paso}>{paso}</li>
            ))}
          </ol>
        </div>
      ) : null}
    </div>
  );
}

export function EscritosPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [tipo, setTipo] = useState<EscritoTipo>("acceso_informacion");
  const [org, setOrg] = useState("");
  const [depto, setDepto] = useState("Montevideo");
  const [nombre, setNombre] = useState("");
  const [sector, setSector] = useState("energia_agua");
  const [sueldo, setSueldo] = useState("");
  const [anios, setAnios] = useState("");
  const [meses, setMeses] = useState("6");
  const [asunto, setAsunto] = useState("");
  const [hechos, setHechos] = useState("");
  const [solicitud, setSolicitud] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<EscritoResponse | null>(null);

  const meta = ESCRITO_META.get(tipo) ?? {
    orgLabel: "Organismo público destinatario",
    orgPh: "Ej.: Ministerio de Salud Pública",
    asuntoPh: "Ej.: Tiempos de espera en policlínicas 2026",
  };

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    setLoading(true);
    setError("");
    const payload: EscritoPayload = {
      tipo,
      organismo_o_empresa: org.trim(),
      departamento: depto.trim() || "Montevideo",
      nombre_solicitante: nombre.trim(),
      asunto: asunto.trim(),
      hechos: hechos.trim(),
      solicitud: solicitud.trim(),
    };
    if (tipo === "reclamo_regulador") {
      payload.sector = sector;
    }
    if (tipo === "reclamo_laboral") {
      const s = Number(sueldo);
      if (s > 0) {
        payload.sueldo_nominal_uyu = s;
      }
      if (anios.trim() !== "" && Number.isFinite(Number(anios))) {
        payload.anios_antiguedad = Number(anios);
      }
      payload.meses_semestre = Math.max(1, Math.min(6, Math.round(Number(meses) || 6)));
    }
    generarEscrito(payload)
      .then(setResult)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : "No se pudo generar el borrador."),
      )
      .finally(() => setLoading(false));
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Escritos y reclamos</h1>
          <p className="explorer-subtitle">
            Armá borradores formales listos para copiar o descargar, con las leyes vigentes y plazos
            en días hábiles ya calculados.
          </p>
        </div>
        <button
          type="button"
          className="btn-outline-modern"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                "Ayudame a redactar un escrito o reclamo oficial en Uruguay y decime ante qué organismo presentarlo.",
                "leyes",
              ),
            )
          }
        >
          Ayudame a redactarlo →
        </button>
      </header>

      <div className="seg-tabs" role="tablist" aria-label="Tipos de escrito">
        {ESCRITO_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tipo === t.id}
            className={`seg-tab${tipo === t.id ? " is-active" : ""}`}
            onClick={() => setTipo(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <form
          onSubmit={handleSubmit}
          style={{ display: "flex", flexDirection: "column", gap: 12 }}
        >
          <div className="calc-form-grid">
            <label className="calc-field">
              <span className="calc-label">{meta.orgLabel}</span>
              <input
                type="text"
                className="input-modern"
                placeholder={meta.orgPh}
                value={org}
                onChange={(e) => setOrg(e.target.value)}
              />
            </label>
            <label className="calc-field">
              <span className="calc-label">Departamento</span>
              <input
                type="text"
                className="input-modern"
                value={depto}
                onChange={(e) => setDepto(e.target.value)}
              />
            </label>
            <label className="calc-field">
              <span className="calc-label">Tu nombre (opcional)</span>
              <input
                type="text"
                className="input-modern"
                placeholder="Si lo dejás vacío queda entre corchetes"
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
              />
            </label>
          </div>

          {tipo === "reclamo_regulador" ? (
            <div className="calc-form-grid">
              <label className="calc-field">
                <span className="calc-label">Organismo regulador</span>
                <select
                  className="input-modern"
                  value={sector}
                  onChange={(e) => setSector(e.target.value)}
                >
                  <option value="energia_agua">URSEA (UTE / OSE / ANCAP)</option>
                  <option value="telecomunicaciones">URSEC (telefonía / internet)</option>
                  <option value="salud">MSP (mutualistas / ASSE)</option>
                  <option value="bancos_financiero">BCU (bancos / usuario financiero)</option>
                </select>
              </label>
            </div>
          ) : null}

          {tipo === "reclamo_laboral" ? (
            <div className="calc-form-grid">
              <label className="calc-field">
                <span className="calc-label">Sueldo nominal mensual ($U, opcional)</span>
                <input
                  type="number"
                  className="input-modern"
                  min="0"
                  step="1000"
                  placeholder="Ej.: 50000"
                  value={sueldo}
                  onChange={(e) => setSueldo(e.target.value)}
                />
              </label>
              <label className="calc-field">
                <span className="calc-label">Años trabajados (opcional)</span>
                <input
                  type="number"
                  className="input-modern"
                  min="0"
                  step="0.5"
                  placeholder="Ej.: 3"
                  value={anios}
                  onChange={(e) => setAnios(e.target.value)}
                />
              </label>
              <label className="calc-field">
                <span className="calc-label">Meses del semestre</span>
                <input
                  type="number"
                  className="input-modern"
                  min="1"
                  max="6"
                  value={meses}
                  onChange={(e) => setMeses(e.target.value)}
                />
              </label>
            </div>
          ) : null}

          <label className="calc-field">
            <span className="calc-label">Asunto breve</span>
            <input
              type="text"
              className="input-modern"
              placeholder={meta.asuntoPh}
              value={asunto}
              onChange={(e) => setAsunto(e.target.value)}
            />
          </label>
          <label className="calc-field">
            <span className="calc-label">Hechos o contexto</span>
            <textarea
              className="input-modern"
              rows={3}
              placeholder="Contá brevemente qué pasó, fechas o comprobantes…"
              value={hechos}
              onChange={(e) => setHechos(e.target.value)}
            />
          </label>
          <label className="calc-field">
            <span className="calc-label">¿Qué solicitás concretamente?</span>
            <textarea
              className="input-modern"
              rows={2}
              placeholder="Ej.: Solicito copia de la información detallada por prestador…"
              value={solicitud}
              onChange={(e) => setSolicitud(e.target.value)}
            />
          </label>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <button type="submit" className="btn-primary-modern" disabled={loading}>
              {loading ? "Generando…" : "Generar borrador"}
            </button>
            <span className="calc-note">
              Los datos que no ingreses quedan marcados entre corchetes para completar.
            </span>
          </div>
        </form>
      </div>

      {loading ? <div className="skeleton skeleton-card" /> : null}
      {error ? (
        <div className="surface-card">
          <p className="surface-muted" style={{ margin: 0 }}>
            {error}
          </p>
        </div>
      ) : null}
      {result && !loading ? (
        <EscritoResultCard result={result} orgName={org} onNavigate={onNavigate} />
      ) : null}
    </>
  );
}
