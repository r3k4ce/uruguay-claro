import { useEffect, useState, type KeyboardEvent } from "react";
import { hubApi } from "../api/client";
import type {
  JutepDeclaracionItem,
  JutepOmisoItem,
  JutepSearchResponse,
} from "../api/types";
import { HubLink } from "../components/HubLink";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import {
  Badge,
  Breadcrumb,
  DataTableRegion,
  GapNotice,
  Notice,
  TraceFooter,
} from "../components/ui";
import { fmtDate, fmtInt, safeUrl } from "../lib/format";
import { useDebouncedValue } from "../lib/useDebouncedValue";

type JutepTab = "declaraciones" | "omisos";

interface FetchState {
  key: string;
  data?: JutepSearchResponse;
  error?: string;
}

const DECLARACION_TIPOS = [
  { value: "", label: "Todos los tipos" },
  { value: "inicio", label: "Inicio / Asunción" },
  { value: "cese", label: "Cese" },
  { value: "periodica", label: "Periódica / Bienal" },
  { value: "candidato", label: "Candidato" },
] as const;

const OMISO_TIPOS = [
  { value: "", label: "Todas las listas" },
  { value: "funcionario_omiso", label: "Funcionarios omisos" },
  { value: "candidato_incumplimiento", label: "Candidatos en incumplimiento" },
] as const;

function ConfidenceBadge({ confidence, metodo }: { confidence?: string; metodo?: string }) {
  if (confidence === "curated_manual") {
    return (
      <Badge tone="ok" title="Vínculo verificado manualmente">
        Curado
      </Badge>
    );
  }
  if (confidence === "verified_rule") {
    return (
      <Badge
        tone="ok"
        title="Coincidencia digital única por nombre, apellidos, cámara y período"
      >
        Verificado
      </Badge>
    );
  }
  if (metodo === "escaneado_sin_texto") {
    return (
      <Badge tone="warn" title="PDF escaneado sin texto digital extraíble">
        Escaneado
      </Badge>
    );
  }
  if (metodo === "pypdf_digital") {
    return <Badge>Texto digital</Badge>;
  }
  return <>—</>;
}

function DeclaracionRow({
  item,
  onNavigate,
  onOpenPdfSummary,
}: {
  item: JutepDeclaracionItem;
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const title = `DDJJ ${item.nombre}${item.anio ? ` (${item.anio})` : ""}`;
  const context = [item.cargo, item.organismo, item.tipo_declaracion].filter(Boolean).join(" · ");
  return (
    <tr>
      <td>
        {item.persona_slug ? (
          <HubLink href={`/persona/${item.persona_slug}`} onNavigate={onNavigate}>
            {item.nombre}
          </HubLink>
        ) : (
          item.nombre
        )}
      </td>
      <td>{item.cargo || "—"}</td>
      <td>
        {item.organismo_slug ? (
          <HubLink href={`/organismo/${item.organismo_slug}`} onNavigate={onNavigate}>
            {item.organismo || "—"}
          </HubLink>
        ) : (
          item.organismo || "—"
        )}
      </td>
      <td style={{ whiteSpace: "nowrap" }}>{item.anio || "—"}</td>
      <td>{item.tipo_declaracion || "—"}</td>
      <td>
        <ConfidenceBadge confidence={item.match_confidence} metodo={item.metodo_extraccion} />
      </td>
      <td style={{ whiteSpace: "nowrap" }}>
        {item.url_pdf ? (
          <div className="hub-inline-links">
            <a href={safeUrl(item.url_pdf)} target="_blank" rel="noopener noreferrer">
              PDF ↗
            </a>
            <button
              type="button"
              onClick={() => onOpenPdfSummary({ url: item.url_pdf ?? "", title, context })}
              className="hub-mini-btn"
            >
              Resumir IA
            </button>
          </div>
        ) : null}
      </td>
    </tr>
  );
}

function DeclaracionesTable({
  data,
  onNavigate,
  onOpenPdfSummary,
}: {
  data: JutepSearchResponse;
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const items = data.items as JutepDeclaracionItem[];
  return (
    <>
      <p className="hub-section-sub" style={{ marginBottom: 8 }}>
        {fmtInt(data.total)} declaraciones juradas indexadas (mostrando {fmtInt(items.length)})
      </p>
      <DataTableRegion label="Declaraciones Juradas JUTEP">
        <table className="hub-table">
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
            {items.map((item, idx) => (
              <DeclaracionRow
                key={`${item.id ?? item.nombre}-${idx}`}
                item={item}
                onNavigate={onNavigate}
                onOpenPdfSummary={onOpenPdfSummary}
              />
            ))}
          </tbody>
        </table>
      </DataTableRegion>
      <TraceFooter trace={data} />
    </>
  );
}

function OmisosTable({ data }: { data: JutepSearchResponse }) {
  const items = data.items as JutepOmisoItem[];
  return (
    <div className="uc-inline-stack">
      {data.nota_privacidad ? <Notice tone="privacy">{data.nota_privacidad}</Notice> : null}
      <p className="hub-section-sub">
        {fmtInt(data.total)} registros encontrados (mostrando {fmtInt(items.length)})
      </p>
      <DataTableRegion label="Omisos e incumplimientos JUTEP">
        <table className="hub-table">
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
            {items.map((item, idx) => (
              <tr key={`${item.id ?? item.nombre}-${idx}`}>
                <td>
                  <Badge tone={item.tipo_lista === "funcionario_omiso" ? "warn" : "neutral"}>
                    {item.tipo_lista === "funcionario_omiso" ? "Funcionario omiso" : "Candidato"}
                  </Badge>
                </td>
                <td>
                  <strong>{item.nombre}</strong>
                </td>
                <td>
                  {item.ci_masked ? (
                    <code style={{ whiteSpace: "nowrap" }}>{item.ci_masked}</code>
                  ) : (
                    "—"
                  )}
                </td>
                <td>{item.organismo_o_partido || "—"}</td>
                <td>{item.cargo_o_departamento || "—"}</td>
                <td style={{ whiteSpace: "nowrap" }}>
                  {item.fecha_omision ? fmtDate(item.fecha_omision) : item.anio || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTableRegion>
      <div className="hub-trace">
        <span>
          <strong>Fuentes oficiales:</strong>{" "}
          <a href={safeUrl(data.url_fuente)} target="_blank" rel="noopener noreferrer">
            Funcionarios omisos (CKAN) ↗
          </a>{" "}
          ·{" "}
          <a href={safeUrl(data.url_candidatos)} target="_blank" rel="noopener noreferrer">
            Candidatos en incumplimiento (CKAN) ↗
          </a>
          {data.actualizado_at
            ? ` · Última sincronización: ${fmtDate(data.actualizado_at)}`
            : ""}
        </span>
      </div>
    </div>
  );
}

function JutepResults({
  loading,
  fetched,
  activeTab,
  onNavigate,
  onOpenPdfSummary,
}: {
  loading: boolean;
  fetched: FetchState | null;
  activeTab: JutepTab;
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  if (loading) {
    return <div className="hub-loading">Consultando índice oficial de JUTEP…</div>;
  }
  if (fetched?.error) {
    return <Notice tone="warn">{fetched.error}</Notice>;
  }
  const data = fetched?.data;
  if (data?.blocked_privacy) {
    return <Notice tone="privacy">{data.aviso}</Notice>;
  }
  if (!data || data.items.length === 0) {
    return (
      <>
        <GapNotice message="No se encontraron registros de JUTEP con esos filtros." />
        <TraceFooter trace={data} />
      </>
    );
  }
  return activeTab === "declaraciones" ? (
    <DeclaracionesTable
      data={data}
      onNavigate={onNavigate}
      onOpenPdfSummary={onOpenPdfSummary}
    />
  ) : (
    <OmisosTable data={data} />
  );
}

export function JutepPage({
  search,
  onNavigate,
  onReplaceUrl,
  onOpenPdfSummary,
}: {
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const params = new URLSearchParams(search);
  const initialTab: JutepTab = params.get("tab") === "omisos" ? "omisos" : "declaraciones";
  const [activeTab, setActiveTab] = useState<JutepTab>(initialTab);
  const [q, setQ] = useState(params.get("q") ?? "");
  const [anio, setAnio] = useState("");
  const [tipo, setTipo] = useState("");
  const debouncedQ = useDebouncedValue(q.trim(), 180);
  const debouncedAnio = useDebouncedValue(anio.trim(), 200);

  const queryKey = `${activeTab}|${debouncedQ}|${debouncedAnio}|${tipo}`;
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== queryKey;

  useEffect(() => {
    let active = true;
    hubApi
      .jutep({ tab: activeTab, q: debouncedQ, anio: debouncedAnio, tipo, limit: 50 })
      .then((data) => {
        if (active) {
          setFetched({ key: queryKey, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({
            key: queryKey,
            error: err instanceof Error ? err.message : "No se pudo consultar JUTEP.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [activeTab, debouncedQ, debouncedAnio, tipo, queryKey]);

  function selectTab(next: JutepTab): void {
    if (next === activeTab) {
      return;
    }
    setActiveTab(next);
    setTipo("");
    onReplaceUrl(next === "omisos" ? "/jutep?tab=omisos" : "/jutep");
  }

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>): void {
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      selectTab(activeTab === "declaraciones" ? "omisos" : "declaraciones");
    } else if (event.key === "Home") {
      event.preventDefault();
      selectTab("declaraciones");
    } else if (event.key === "End") {
      event.preventDefault();
      selectTab("omisos");
    }
  }

  const tipoOptions = activeTab === "declaraciones" ? DECLARACION_TIPOS : OMISO_TIPOS;

  return (
    <>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "JUTEP (DDJJ y Omisos)" }]}
        onNavigate={onNavigate}
      />
      <div className="hub-profile-head">
        <div>
          <h1 className="hub-profile-title">JUTEP — Declaraciones Juradas y Omisos</h1>
          <p className="hub-profile-sub">
            Explorador determinista del registro público de declaraciones juradas de bienes e
            ingresos, funcionarios declarados omisos y candidatos en incumplimiento.
          </p>
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Listados de JUTEP"
        className="hub-inline-links"
        style={{ marginBottom: 14 }}
      >
        <button
          type="button"
          role="tab"
          id="jutep-tab-dec"
          aria-selected={activeTab === "declaraciones"}
          onClick={() => selectTab("declaraciones")}
          onKeyDown={handleTabKeyDown}
          className={`hub-chip${activeTab === "declaraciones" ? " is-active" : ""}`}
        >
          Declaraciones Juradas
        </button>
        <button
          type="button"
          role="tab"
          id="jutep-tab-om"
          aria-selected={activeTab === "omisos"}
          onClick={() => selectTab("omisos")}
          onKeyDown={handleTabKeyDown}
          className={`hub-chip${activeTab === "omisos" ? " is-active" : ""}`}
        >
          Omisos e incumplimientos
        </button>
      </div>

      <div className="hub-filters">
        <input
          type="search"
          aria-label="Buscar en JUTEP"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Buscar por nombre, apellido, cargo u organismo…"
        />
        <input
          type="text"
          aria-label="Año"
          inputMode="numeric"
          value={anio}
          onChange={(e) => setAnio(e.target.value)}
          placeholder="Año (ej: 2025)"
          style={{ flex: "0 1 160px", minWidth: 120 }}
        />
        <select aria-label="Tipo" value={tipo} onChange={(e) => setTipo(e.target.value)}>
          {tipoOptions.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <section
        role="tabpanel"
        aria-labelledby={activeTab === "declaraciones" ? "jutep-tab-dec" : "jutep-tab-om"}
        className="hub-section"
      >
        <JutepResults
          loading={loading}
          fetched={fetched}
          activeTab={activeTab}
          onNavigate={onNavigate}
          onOpenPdfSummary={onOpenPdfSummary}
        />
      </section>
    </>
  );
}
