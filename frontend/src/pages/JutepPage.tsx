import { useEffect, useState, type KeyboardEvent } from "react";
import { hubApi } from "../api/client";
import type {
  JutepDeclaracionItem,
  JutepOmisoItem,
  JutepSearchResponse,
} from "../api/types";
import { HubLink } from "../components/HubLink";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import { Badge, Breadcrumb, DataTableRegion, GapNotice, Notice, TraceFooter } from "../components/ui";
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

function ConfidenceBadge({
  confidence,
  metodo,
}: {
  confidence?: string;
  metodo?: string;
}) {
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
    <tr className="border-t border-slate-100 hover:bg-slate-50">
      <td className="px-4 py-3 text-sm">
        {item.persona_slug ? (
          <HubLink
            href={`/persona/${item.persona_slug}`}
            onNavigate={onNavigate}
            className="font-medium text-cyan-800 hover:underline"
          >
            {item.nombre}
          </HubLink>
        ) : (
          item.nombre
        )}
      </td>
      <td className="px-4 py-3 text-sm text-slate-600">{item.cargo || "—"}</td>
      <td className="px-4 py-3 text-sm text-slate-600">
        {item.organismo_slug ? (
          <HubLink
            href={`/organismo/${item.organismo_slug}`}
            onNavigate={onNavigate}
            className="text-cyan-800 hover:underline"
          >
            {item.organismo || "—"}
          </HubLink>
        ) : (
          item.organismo || "—"
        )}
      </td>
      <td className="px-4 py-3 text-sm whitespace-nowrap text-slate-700">{item.anio || "—"}</td>
      <td className="px-4 py-3 text-sm text-slate-600">{item.tipo_declaracion || "—"}</td>
      <td className="px-4 py-3 text-sm">
        <ConfidenceBadge
          confidence={item.match_confidence}
          metodo={item.metodo_extraccion}
        />
      </td>
      <td className="px-4 py-3 text-sm whitespace-nowrap">
        {item.url_pdf ? (
          <div className="flex items-center gap-2">
            <a
              href={safeUrl(item.url_pdf)}
              target="_blank"
              rel="noopener noreferrer"
              className="text-cyan-800 hover:underline"
            >
              PDF ↗
            </a>
            <button
              type="button"
              onClick={() =>
                onOpenPdfSummary({ url: item.url_pdf ?? "", title, context })
              }
              className="rounded-full border border-cyan-200 bg-cyan-50 px-2.5 py-0.5 text-xs font-medium text-cyan-800 hover:bg-cyan-100"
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
    <div className="space-y-3">
      <p className="text-xs text-slate-500">
        {fmtInt(data.total)} declaraciones juradas indexadas (mostrando {fmtInt(items.length)})
      </p>
      <DataTableRegion label="Declaraciones Juradas JUTEP">
        <table className="w-full min-w-[780px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold tracking-wide text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Nombre</th>
              <th className="px-4 py-2.5">Cargo</th>
              <th className="px-4 py-2.5">Organismo</th>
              <th className="px-4 py-2.5">Año</th>
              <th className="px-4 py-2.5">Tipo</th>
              <th className="px-4 py-2.5">Estado / Lectura</th>
              <th className="px-4 py-2.5">PDF oficial</th>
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
    </div>
  );
}

function OmisosTable({ data }: { data: JutepSearchResponse }) {
  const items = data.items as JutepOmisoItem[];
  return (
    <div className="space-y-3">
      {data.nota_privacidad ? <Notice tone="privacy">{data.nota_privacidad}</Notice> : null}
      <p className="text-xs text-slate-500">
        {fmtInt(data.total)} registros encontrados (mostrando {fmtInt(items.length)})
      </p>
      <DataTableRegion label="Omisos e incumplimientos JUTEP">
        <table className="w-full min-w-[760px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold tracking-wide text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Lista</th>
              <th className="px-4 py-2.5">Nombre</th>
              <th className="px-4 py-2.5">C.I.</th>
              <th className="px-4 py-2.5">Organismo / Partido</th>
              <th className="px-4 py-2.5">Cargo / Candidatura</th>
              <th className="px-4 py-2.5">Fecha</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, idx) => (
              <tr key={`${item.id ?? item.nombre}-${idx}`} className="border-t border-slate-100 hover:bg-slate-50">
                <td className="px-4 py-3 text-sm">
                  <Badge tone={item.tipo_lista === "funcionario_omiso" ? "warn" : "neutral"}>
                    {item.tipo_lista === "funcionario_omiso" ? "Funcionario omiso" : "Candidato"}
                  </Badge>
                </td>
                <td className="px-4 py-3 text-sm font-medium text-slate-900">{item.nombre}</td>
                <td className="px-4 py-3 text-xs text-slate-700">
                  {item.ci_masked ? (
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 whitespace-nowrap">
                      {item.ci_masked}
                    </code>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="px-4 py-3 text-sm text-slate-600">
                  {item.organismo_o_partido || "—"}
                </td>
                <td className="px-4 py-3 text-sm text-slate-600">
                  {item.cargo_o_departamento || "—"}
                </td>
                <td className="px-4 py-3 text-sm whitespace-nowrap text-slate-700">
                  {item.fecha_omision ? fmtDate(item.fecha_omision) : item.anio || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTableRegion>
      <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
        <strong className="font-medium text-slate-700">Fuentes oficiales:</strong>
        <a
          href={safeUrl(data.url_fuente)}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-cyan-800 hover:underline"
        >
          Funcionarios omisos (CKAN) ↗
        </a>
        <span>·</span>
        <a
          href={safeUrl(data.url_candidatos)}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-cyan-800 hover:underline"
        >
          Candidatos en incumplimiento (CKAN) ↗
        </a>
        {data.actualizado_at ? (
          <span>· Última sincronización: {fmtDate(data.actualizado_at)}</span>
        ) : null}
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
    return <p className="py-4 text-sm text-slate-500">Consultando índice oficial de JUTEP…</p>;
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
    <div className="space-y-5">
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "JUTEP (DDJJ y Omisos)" }]}
        onNavigate={onNavigate}
      />
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          JUTEP — Declaraciones Juradas y Omisos
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Explorador determinista del registro público de declaraciones juradas de bienes e
          ingresos, funcionarios declarados omisos y candidatos en incumplimiento.
        </p>
      </header>

      <div
        role="tablist"
        aria-label="Listados de JUTEP"
        className="flex gap-4 overflow-x-auto border-b border-slate-200"
      >
        <button
          type="button"
          role="tab"
          id="jutep-tab-dec"
          aria-selected={activeTab === "declaraciones"}
          onClick={() => selectTab("declaraciones")}
          onKeyDown={handleTabKeyDown}
          className="shrink-0 px-2 pb-2.5 text-sm font-medium text-slate-600 hover:text-slate-900 aria-selected:text-cyan-900"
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
          className="shrink-0 px-2 pb-2.5 text-sm font-medium text-slate-600 hover:text-slate-900 aria-selected:text-cyan-900"
        >
          Omisos e incumplimientos
        </button>
      </div>

      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:grid-cols-3">
        <input
          type="search"
          aria-label="Buscar en JUTEP"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Buscar por nombre, apellido, cargo u organismo…"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100 focus:outline-none"
        />
        <input
          type="text"
          aria-label="Año"
          inputMode="numeric"
          value={anio}
          onChange={(e) => setAnio(e.target.value)}
          placeholder="Año (ej: 2025)"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
        />
        <select
          aria-label="Tipo"
          value={tipo}
          onChange={(e) => setTipo(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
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
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <JutepResults
          loading={loading}
          fetched={fetched}
          activeTab={activeTab}
          onNavigate={onNavigate}
          onOpenPdfSummary={onOpenPdfSummary}
        />
      </section>
    </div>
  );
}
