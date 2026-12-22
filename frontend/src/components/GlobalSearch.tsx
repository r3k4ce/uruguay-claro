import { useEffect, useRef, useState } from "react";
import { hubApi } from "../api/client";
import type {
  HubRouteResponse,
  HubSearchResponse,
  SearchEntityItem,
  SearchNormaItem,
  SearchProyectoItem,
  SearchTramiteItem,
} from "../api/types";
import { fmtDate, safeUrl } from "../lib/format";
import { HubLink } from "./HubLink";
import { Badge, Notice } from "./ui";

const QUICK_LINKS = [
  { href: "/organismo/asse", label: "ASSE" },
  { href: "/organismo/ministerio-de-salud-publica", label: "Ministerio de Salud Pública" },
  { href: "/organismo/ute", label: "UTE" },
  { href: "/organismo/ose", label: "OSE" },
] as const;

const SUGGESTIONS = [
  { query: "Hospital Maciel", label: "Hospital Maciel" },
  { query: "trámite", label: "Trámites" },
] as const;

function DropdownGroup({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="border-b border-slate-100 py-1.5 last:border-b-0">
      <p className="px-3 py-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">
        {label}
      </p>
      {children}
    </div>
  );
}

function EntityRows({
  items,
  label,
  hrefFor,
  onNavigate,
  onSelect,
  renderBadges,
}: {
  items: SearchEntityItem[];
  label: string;
  hrefFor: (item: SearchEntityItem) => string;
  onNavigate: (to: string) => void;
  onSelect: () => void;
  renderBadges?: (item: SearchEntityItem) => React.ReactNode;
}) {
  if (items.length === 0) {
    return null;
  }
  return (
    <DropdownGroup label={label}>
      {items.map((item) => (
        <HubLink
          key={`${label}-${item.slug}-${item.rut ?? ""}`}
          href={hrefFor(item)}
          onNavigate={(to) => {
            onSelect();
            onNavigate(to);
          }}
          className="block rounded-lg px-3 py-2 text-left hover:bg-slate-50"
        >
          <span className="flex flex-wrap items-center gap-1.5 text-sm font-medium text-slate-900">
            {item.canonical_name}
            {renderBadges ? renderBadges(item) : null}
          </span>
          {item.subtitle ? (
            <span className="mt-0.5 block text-xs text-slate-500">{item.subtitle}</span>
          ) : null}
        </HubLink>
      ))}
    </DropdownGroup>
  );
}

function ExternalRows({
  proyectos,
  tramites,
  normas,
}: {
  proyectos: SearchProyectoItem[];
  tramites: SearchTramiteItem[];
  normas: SearchNormaItem[];
}) {
  return (
    <>
      {proyectos.length > 0 ? (
        <DropdownGroup label="Proyectos y asuntos parlamentarios (Leg. 50)">
          {proyectos.map((p, idx) => (
            <a
              key={`proy-${idx}`}
              href={safeUrl(p.url_ficha)}
              target="_blank"
              rel="noopener noreferrer"
              className="block rounded-lg px-3 py-2 hover:bg-slate-50"
            >
              <span className="block text-sm font-medium text-slate-900">{p.titulo} ↗</span>
              <span className="mt-0.5 block text-xs text-slate-500">
                {fmtDate(p.fecha)}
                {p.carpetas ? ` · ${p.carpetas}` : ""}
              </span>
            </a>
          ))}
        </DropdownGroup>
      ) : null}
      {tramites.length > 0 ? (
        <DropdownGroup label="Trámites oficiales (gub.uy)">
          {tramites.map((t) => (
            <a
              key={t.id}
              href={safeUrl(t.url_tramite)}
              target="_blank"
              rel="noopener noreferrer"
              className="block rounded-lg px-3 py-2 hover:bg-slate-50"
            >
              <span className="block text-sm font-medium text-slate-900">{t.nombre} ↗</span>
              <span className="mt-0.5 block text-xs text-slate-500">
                {t.institucion ?? ""}
                {t.extracto ? ` — ${t.extracto}` : ""}
              </span>
            </a>
          ))}
        </DropdownGroup>
      ) : null}
      {normas.length > 0 ? (
        <DropdownGroup label="Leyes y normativa (IMPO)">
          {normas.map((n, idx) => (
            <a
              key={`norm-${n.norma_id}-${idx}`}
              href={safeUrl(n.url_oficial)}
              target="_blank"
              rel="noopener noreferrer"
              className="block rounded-lg px-3 py-2 hover:bg-slate-50"
            >
              <span className="block text-sm font-medium text-slate-900">
                {n.nombre_norma} — Art. {n.nro_articulo} ↗
              </span>
              <span className="mt-0.5 block text-xs text-slate-500">
                {n.titulo_articulo || n.extracto || "Ver texto vigente en IMPO"}
              </span>
            </a>
          ))}
        </DropdownGroup>
      ) : null}
    </>
  );
}

function hasAnySearchResult(
  data: HubSearchResponse,
  routeData: HubRouteResponse | null,
): boolean {
  const routesCount = routeData?.routes.length ?? 0;
  return (
    routesCount +
      data.organismos.length +
      data.proveedores.length +
      data.personas.length +
      data.proyectos.length +
      data.tramites.length +
      data.normas.length >
    0
  );
}

function RouteSuggestionsGroup({
  routeData,
  onNavigate,
  onSelect,
}: {
  routeData: HubRouteResponse | null;
  onNavigate: (to: string) => void;
  onSelect: () => void;
}) {
  if (!routeData || routeData.routes.length === 0) {
    return null;
  }
  return (
    <DropdownGroup label="Atajos deterministas a tu pregunta">
      {routeData.routes.map((r) => (
        <HubLink
          key={r.url}
          href={r.url}
          onNavigate={(to) => {
            onSelect();
            onNavigate(to);
          }}
          className="block rounded-lg px-3 py-2 hover:bg-slate-50"
        >
          <span className="flex flex-wrap items-center gap-1.5 text-sm font-medium text-slate-900">
            {r.title}
            <Badge tone="accent">Ir directo</Badge>
          </span>
          {r.subtitle ? (
            <span className="mt-0.5 block text-xs text-slate-500">{r.subtitle}</span>
          ) : null}
        </HubLink>
      ))}
    </DropdownGroup>
  );
}

function DropdownContent({
  loading,
  error,
  data,
  routeData,
  onNavigate,
  onSelect,
}: {
  loading: boolean;
  error: string;
  data: HubSearchResponse | null;
  routeData: HubRouteResponse | null;
  onNavigate: (to: string) => void;
  onSelect: () => void;
}) {
  if (loading) {
    return <p className="p-4 text-sm text-slate-500">Buscando en fuentes oficiales…</p>;
  }
  if (error) {
    return (
      <div className="p-2">
        <Notice tone="warn">{error}</Notice>
      </div>
    );
  }
  if (!data) {
    return null;
  }
  if (data.blocked_privacy || routeData?.blocked_privacy) {
    return (
      <div className="p-2">
        <Notice tone="privacy">{data.aviso || routeData?.aviso}</Notice>
      </div>
    );
  }
  if (!hasAnySearchResult(data, routeData)) {
    return (
      <div className="p-2">
        <Notice>
          No encontramos coincidencias exactas para &quot;{data.query}&quot;. Probá con una sigla
          (MSP, ASSE, UTE, OSE), un RUT de 12 dígitos o el apellido de un legislador.
        </Notice>
      </div>
    );
  }

  return (
    <>
      <RouteSuggestionsGroup
        routeData={routeData}
        onNavigate={onNavigate}
        onSelect={onSelect}
      />
      <EntityRows
        items={data.organismos}
        label="Organismos y Unidades Ejecutoras"
        hrefFor={(o) => `/organismo/${o.slug}`}
        onNavigate={onNavigate}
        onSelect={onSelect}
        renderBadges={(o) => (
          <>
            {o.short_name ? <Badge tone="accent">{o.short_name}</Badge> : null}
            {o.entity_type === "ue" ? <Badge>UE</Badge> : null}
          </>
        )}
      />
      <EntityRows
        items={data.proveedores}
        label="Proveedores del Estado (RUPE / ARCE)"
        hrefFor={(p) => `/proveedor/${p.rut || p.slug}`}
        onNavigate={onNavigate}
        onSelect={onSelect}
        renderBadges={(p) => (p.en_rupe ? <Badge tone="ok">RUPE</Badge> : null)}
      />
      <EntityRows
        items={data.personas}
        label="Legisladores (Senado y Diputados · Leg. 50)"
        hrefFor={(p) => `/persona/${p.slug}`}
        onNavigate={onNavigate}
        onSelect={onSelect}
      />
      <ExternalRows
        proyectos={data.proyectos}
        tramites={data.tramites}
        normas={data.normas}
      />
    </>
  );
}

export function GlobalSearch({ onNavigate }: { onNavigate: (to: string) => void }) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reqIdRef = useRef(0);

  const [value, setValue] = useState("");
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [data, setData] = useState<HubSearchResponse | null>(null);
  const [routeData, setRouteData] = useState<HubRouteResponse | null>(null);

  useEffect(() => {
    const onDocClick = (event: MouseEvent): void => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("click", onDocClick);
    return () => {
      document.removeEventListener("click", onDocClick);
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  function runSearch(raw: string): void {
    const q = raw.trim();
    const id = reqIdRef.current + 1;
    reqIdRef.current = id;
    if (q.length < 2) {
      setOpen(false);
      setLoading(false);
      setError("");
      setData(null);
      setRouteData(null);
      return;
    }
    setOpen(true);
    setLoading(true);
    setError("");
    const isNatural = q.split(/\s+/).length >= 3;
    const routePromise = isNatural ? hubApi.route(q).catch(() => null) : Promise.resolve(null);
    Promise.all([hubApi.search(q, "all", 8), routePromise])
      .then(([searchRes, routeRes]) => {
        if (reqIdRef.current !== id) {
          return;
        }
        setData(searchRes);
        setRouteData(routeRes);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (reqIdRef.current !== id) {
          return;
        }
        setError(err instanceof Error ? err.message : "No se pudo completar la búsqueda.");
        setLoading(false);
      });
  }

  function handleChange(next: string): void {
    setValue(next);
    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }
    timerRef.current = setTimeout(() => {
      runSearch(next);
    }, 180);
  }

  function handleClear(): void {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }
    reqIdRef.current += 1;
    setValue("");
    setOpen(false);
    setLoading(false);
    setError("");
    setData(null);
    setRouteData(null);
    inputRef.current?.focus();
  }

  function handleSuggest(query: string): void {
    setValue(query);
    inputRef.current?.focus();
    runSearch(query);
  }

  return (
    <div className="mt-6">
      <div ref={wrapRef} className="relative">
        <div
          role="search"
          className="flex items-center gap-3 rounded-xl border border-slate-300 bg-white px-4 py-3 shadow-xs focus-within:border-cyan-700 focus-within:ring-2 focus-within:ring-cyan-100"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 20 20"
            width="20"
            height="20"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            className="shrink-0 text-slate-400"
          >
            <circle cx="9" cy="9" r="5.5" />
            <path d="m13.5 13.5 4 4" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            value={value}
            onChange={(e) => handleChange(e.target.value)}
            onFocus={() => {
              if (value.trim().length >= 2 && (data || error)) {
                setOpen(true);
              }
            }}
            placeholder="Ej: ASSE, MSP, UTE, Hospital Maciel, RUT, Salle, trámite…"
            autoComplete="off"
            aria-label="Buscar organismos, proveedores, legisladores, trámites o leyes"
            className="w-full bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
          />
          {value ? (
            <button
              type="button"
              onClick={handleClear}
              className="rounded-md px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              Limpiar
            </button>
          ) : null}
        </div>

        {open ? (
          <div className="absolute right-0 left-0 z-20 mt-2 max-h-[26rem] overflow-y-auto rounded-xl border border-slate-200 bg-white p-2 shadow-lg">
            <DropdownContent
              loading={loading}
              error={error}
              data={data}
              routeData={routeData}
              onNavigate={onNavigate}
              onSelect={() => setOpen(false)}
            />
          </div>
        ) : null}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        {QUICK_LINKS.map((item) => (
          <HubLink
            key={item.href}
            href={item.href}
            onNavigate={onNavigate}
            className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:border-cyan-300 hover:bg-cyan-50 hover:text-cyan-900"
          >
            {item.label}
          </HubLink>
        ))}
        {SUGGESTIONS.map((item) => (
          <button
            key={item.query}
            type="button"
            onClick={() => handleSuggest(item.query)}
            className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:border-cyan-300 hover:bg-cyan-50 hover:text-cyan-900"
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );
}
