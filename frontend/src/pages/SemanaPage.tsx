import { useCallback, useEffect, useState } from "react";
import {
  fetchConcursoDetail,
  fetchSemana,
  type ConcursoDetailResponse,
  type SemanaItem,
  type SemanaResponse,
} from "../api/legacy";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { fmtInt, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

type SemanaTab = "leyes" | "llamados" | "pedidos" | "concursos" | "diario_oficial" | "compras";

const TABS: ReadonlyArray<{ id: SemanaTab; label: string }> = [
  { id: "leyes", label: "Leyes" },
  { id: "llamados", label: "Llamados a sala" },
  { id: "pedidos", label: "Pedidos" },
  { id: "concursos", label: "Empleo público" },
  { id: "diario_oficial", label: "Diario Oficial" },
  { id: "compras", label: "Compras" },
];

function ConcursoDetailBox({
  loading,
  error,
  detail,
}: {
  loading: boolean;
  error: string;
  detail: ConcursoDetailResponse["llamado"] | null;
}) {
  if (loading) {
    return <span className="surface-muted">Trayendo ficha oficial del llamado…</span>;
  }
  if (error) {
    return (
      <p className="surface-muted" style={{ margin: 0 }}>
        {error}
      </p>
    );
  }
  if (!detail) {
    return null;
  }
  return (
    <div className="concurso-detail-grid">
      {detail.descripcion_tareas ? (
        <div>
          <strong>Tareas:</strong> {detail.descripcion_tareas}
        </div>
      ) : null}
      {detail.requisitos ? (
        <div>
          <strong>Requisitos:</strong> {detail.requisitos}
        </div>
      ) : null}
      {detail.regimen_incorporacion ? (
        <div>
          <strong>Vínculo:</strong> {detail.regimen_incorporacion}
        </div>
      ) : null}
    </div>
  );
}

function concursoToggleLabel(loading: boolean, open: boolean, loaded: boolean): string {
  if (loading) {
    return "Cargando…";
  }
  return open && loaded ? "Ocultar" : "Ver requisitos acá";
}

function ConcursoCard({
  item,
  onNavigate,
}: {
  item: SemanaItem;
  onNavigate: (to: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<ConcursoDetailResponse["llamado"] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const href = safeUrl(item.url);
  const titulo = item.titulo ?? `Llamado ${item.numero ?? ""}`;

  function handleToggle(): void {
    if (detail) {
      setOpen((prev) => !prev);
      return;
    }
    if (!item.id) {
      return;
    }
    setOpen(true);
    setLoading(true);
    setError("");
    fetchConcursoDetail(item.id)
      .then((res) => setDetail(res.llamado))
      .catch(() => setError("No se pudo abrir la ficha completa en este momento."))
      .finally(() => setLoading(false));
  }

  return (
    <article className="semana-card">
      <div className="semana-card-top">
        <span className="mono-pill">{item.numero ? `Llamado ${item.numero}` : "Abierto"}</span>
        {item.fecha_cierre ? <span className="mono-meta">Cierra {item.fecha_cierre}</span> : null}
      </div>
      <h3 className="semana-card-title">{titulo}</h3>
      <p className="surface-muted" style={{ margin: 0, fontSize: 12.5 }}>
        {item.organismo ?? "Estado uruguayo"}
        {item.salario ? ` · ${item.salario}` : ""}
      </p>
      <div className="semana-card-actions">
        {item.id ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            disabled={loading}
            onClick={handleToggle}
          >
            {concursoToggleLabel(loading, open, detail !== null)}
          </button>
        ) : null}
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Mostrame en lenguaje claro los requisitos, tareas, sueldo y fecha de cierre del llamado ${item.numero ?? ""} (${titulo}) en Uruguay Concursa.`,
                "empleo",
              ),
            )
          }
        >
          Explicar →
        </button>
        {href !== "#" ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
            Postularme ↗
          </a>
        ) : null}
      </div>
      {open ? (
        <div className="doc-preview-box">
          <ConcursoDetailBox loading={loading} error={error} detail={detail} />
        </div>
      ) : null}
    </article>
  );
}

function formatCompraMonto(item: SemanaItem): string {
  const mon = (item.moneda ?? "UYU").toUpperCase();
  const label = mon === "UYU" ? "$U" : mon === "USD" ? "USD" : mon;
  const num = Number(item.monto ?? 0);
  return num > 0 ? `${label} ${fmtInt(num)}` : "Sin monto informado";
}

interface CardDisplay {
  url: string;
  badge: string;
  titulo: string;
  sub: string;
  scope: string;
  readLabel: string;
  extLabel: string;
}

function displayForCompra(item: SemanaItem): CardDisplay {
  const org = item.organismo ?? item.unidad_compradora ?? "Organismo";
  return {
    url: safeUrl(item.url_oficial ?? "https://www.comprasestatales.gub.uy"),
    badge: item.tipo_compra ?? "Compra estatal",
    titulo: item.titulo ?? "Compra estatal",
    sub: `${org} · ${formatCompraMonto(item)} · ${item.proveedor ?? "Proveedor"}`,
    scope: "compras",
    readLabel: "Ver detalle acá",
    extLabel: "ARCE ↗",
  };
}

function displayForParl(tab: "llamados" | "pedidos", item: SemanaItem): CardDisplay {
  const cleanOrg = item.organismo?.replace(/\*/g, "").replace(/;\s*/g, ", ").trim();
  const fallback = tab === "llamados" ? "Llamado a sala" : "Pedido";
  return {
    url: safeUrl(item.url_impo ?? item.url),
    badge: cleanOrg ?? item.cuerpo ?? fallback,
    titulo: item.titulo ?? "",
    sub: tab === "pedidos" && item.iniciante ? `Presentado por ${item.iniciante}` : "",
    scope: "parlamento",
    readLabel: "Leer acá",
    extLabel: "Original ↗",
  };
}

function displayForLey(item: SemanaItem): CardDisplay {
  const nro = item.nro_ley ?? "";
  return {
    url: safeUrl(item.url_impo ?? item.url),
    badge: `Ley N° ${nro || "—"}`,
    titulo: item.titulo ?? `Ley N° ${nro}`,
    sub: "",
    scope: "leyes",
    readLabel: "Leer acá",
    extLabel: "Original ↗",
  };
}

function buildGenericDisplay(
  tab: Exclude<SemanaTab, "concursos">,
  item: SemanaItem,
  doFecha: string,
  doUrl: string,
): CardDisplay {
  if (tab === "leyes") {
    return displayForLey(item);
  }
  if (tab === "diario_oficial") {
    return {
      url: safeUrl(doUrl),
      badge: item.organismo ?? item.seccion ?? `Edición ${doFecha}`,
      titulo: item.resumen ?? "",
      sub: "",
      scope: "leyes",
      readLabel: "Leer edición acá",
      extLabel: "PDF ↗",
    };
  }
  return tab === "compras" ? displayForCompra(item) : displayForParl(tab, item);
}

function SemanaGenericCard({
  tab,
  item,
  doFecha,
  doUrl,
  onOpenDoc,
  onNavigate,
}: {
  tab: Exclude<SemanaTab, "concursos">;
  item: SemanaItem;
  doFecha: string;
  doUrl: string;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const info = buildGenericDisplay(tab, item, doFecha, doUrl);
  const fecha = item.fecha ?? item.fecha_promulgacion;

  return (
    <article className="semana-card">
      <div className="semana-card-top">
        <span className="mono-pill">{info.badge}</span>
        {fecha ? <span className="mono-meta">{fecha}</span> : null}
      </div>
      <h3 className="semana-card-title">{info.titulo}</h3>
      {info.sub ? (
        <p className="surface-muted" style={{ margin: 0, fontSize: 12.5 }}>
          {info.sub}
        </p>
      ) : null}
      <div className="semana-card-actions">
        {info.url !== "#" ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={() =>
              onOpenDoc({ url: info.url, title: info.titulo, kicker: info.badge, scope: info.scope })
            }
          >
            {info.readLabel}
          </button>
        ) : null}
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(`Explicame en lenguaje claro: ${info.titulo}`, info.scope),
            )
          }
        >
          Explicar en claro →
        </button>
        {info.url !== "#" ? (
          <a href={info.url} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
            {info.extLabel}
          </a>
        ) : null}
      </div>
    </article>
  );
}

function getTabCount(data: SemanaResponse | null, tab: SemanaTab): string {
  if (!data) {
    return "—";
  }
  const len = tab === "diario_oficial" ? (data.diario_oficial?.items?.length ?? 0) : data[tab].length;
  return String(len);
}

function formatSemanaMeta(
  loading: boolean,
  error: string,
  data: SemanaResponse | null,
): string {
  if (loading) {
    return "Consultando actividad oficial reciente…";
  }
  if (error) {
    return error;
  }
  const doFecha = data?.diario_oficial?.fecha_edicion;
  const cFecha = data?.compras_fecha_max;
  return `Actualizado desde fuentes oficiales${doFecha ? ` · Diario Oficial ${doFecha}` : ""}${cFecha ? ` · Compras hasta ${cFecha}` : ""}`;
}

function SemanaItemsList({
  loading,
  tab,
  items,
  doFecha,
  doUrl,
  onOpenDoc,
  onNavigate,
}: {
  loading: boolean;
  tab: SemanaTab;
  items: SemanaItem[];
  doFecha: string;
  doUrl: string;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return (
      <>
        <div className="skeleton skeleton-card" />
        <div className="skeleton skeleton-card" />
      </>
    );
  }
  if (items.length === 0) {
    return (
      <div className="surface-card">
        <p className="surface-muted" style={{ margin: 0 }}>
          Sin publicaciones recientes en esta categoría.
        </p>
      </div>
    );
  }
  return (
    <>
      {items.map((item, idx) =>
        tab === "concursos" ? (
          <ConcursoCard key={`${item.id ?? idx}`} item={item} onNavigate={onNavigate} />
        ) : (
          <SemanaGenericCard
            key={`${item.nro_ley ?? item.url ?? idx}-${idx}`}
            tab={tab}
            item={item}
            doFecha={doFecha}
            doUrl={doUrl}
            onOpenDoc={onOpenDoc}
            onNavigate={onNavigate}
          />
        ),
      )}
    </>
  );
}

function getSemanaItems(data: SemanaResponse | null, tab: SemanaTab): SemanaItem[] {
  if (!data) {
    return [];
  }
  return tab === "diario_oficial" ? (data.diario_oficial?.items ?? []) : data[tab];
}

export function SemanaPage({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [data, setData] = useState<SemanaResponse | null>(null);
  const [tab, setTab] = useState<SemanaTab>("leyes");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback((refresh: boolean): void => {
    setLoading(true);
    setError("");
    fetchSemana(refresh)
      .then(setData)
      .catch(() => setError("No se pudo cargar la actividad reciente en este momento."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        load(false);
      }
    });
    return () => {
      active = false;
    };
  }, [load]);

  const diario = data?.diario_oficial;

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Esta semana en Uruguay</h1>
          <p className="explorer-subtitle">
            Leyes recién promulgadas, actividad del Parlamento, empleo público, Diario Oficial y
            Compras Estatales.
          </p>
        </div>
        <button type="button" className="btn-outline-modern" onClick={() => load(true)}>
          Actualizar
        </button>
      </header>

      <div className="seg-tabs" role="tablist" aria-label="Categorías recientes">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`seg-tab${tab === t.id ? " is-active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            <span>{t.label}</span>
            <span className="seg-tab-count">{getTabCount(data, t.id)}</span>
          </button>
        ))}
      </div>

      <p className="semana-meta">{formatSemanaMeta(loading, error, data)}</p>
      <div className="semana-list">
        <SemanaItemsList
          loading={loading}
          tab={tab}
          items={getSemanaItems(data, tab)}
          doFecha={diario?.fecha_edicion ?? ""}
          doUrl={diario?.url_pdf ?? diario?.url_edicion ?? ""}
          onOpenDoc={onOpenDoc}
          onNavigate={onNavigate}
        />
      </div>
    </>
  );
}
