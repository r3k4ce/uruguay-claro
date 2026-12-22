import { useEffect, useState } from "react";
import { hubApi } from "../api/client";
import type { OrganismoProfileResponse, OrganismoRef } from "../api/types";
import { HubLink } from "../components/HubLink";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import { Badge, Breadcrumb, Notice, SectionCard } from "../components/ui";
import { fmtInt } from "../lib/format";
import { buildAssistantHref } from "../router";
import { OrganismoBudgetSections } from "./organismo/OrganismoBudgetSections";
import { OrganismoComprasSection } from "./organismo/OrganismoComprasSection";
import { OrganismoControlSections } from "./organismo/OrganismoControlSections";

interface FetchState {
  key: string;
  data?: OrganismoProfileResponse;
  error?: string;
}

function parseYear(search: string): number | null {
  const raw = new URLSearchParams(search).get("anio") ?? "";
  return /^\d{4}$/.test(raw) ? Number(raw) : null;
}

function ChildUesSection({
  ues,
  onNavigate,
}: {
  ues: OrganismoRef[];
  onNavigate: (to: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  if (ues.length === 0) {
    return null;
  }
  const visible = expanded ? ues : ues.slice(0, 24);
  return (
    <SectionCard
      title={`Unidades Ejecutoras dependientes (${fmtInt(ues.length)})`}
      subtitle="Los totales de esta ficha ya consolidan todas sus Unidades Ejecutoras sin doble conteo. Podés abrir cada una:"
    >
      <div className="flex flex-wrap gap-2">
        {visible.map((u) => (
          <HubLink
            key={u.slug}
            href={`/organismo/${u.slug}`}
            onNavigate={onNavigate}
            className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:border-cyan-300 hover:bg-cyan-50"
          >
            {u.short_name || u.canonical_name}
            {u.compras_count ? ` (${fmtInt(u.compras_count)})` : ""}
          </HubLink>
        ))}
        {!expanded && ues.length > 24 ? (
          <button
            type="button"
            onClick={() => setExpanded(true)}
            className="rounded-full border border-cyan-300 bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-800 hover:bg-cyan-100"
          >
            Ver todas ({fmtInt(ues.length)})
          </button>
        ) : null}
      </div>
    </SectionCard>
  );
}

function OrganismoHeader({
  id,
  onNavigate,
}: {
  id: OrganismoProfileResponse["identidad"];
  onNavigate: (to: string) => void;
}) {
  const crumbs = [
    { label: "Inicio", href: "/" },
    { label: "Organismos", href: "/organismos" },
    ...(id.parent
      ? [
          {
            label: id.parent.short_name || id.parent.canonical_name,
            href: `/organismo/${id.parent.slug}`,
          },
        ]
      : []),
    { label: id.short_name || id.canonical_name },
  ];
  return (
    <>
      <Breadcrumb items={crumbs} onNavigate={onNavigate} />
      <header>
        <div className="flex flex-wrap gap-2">
          <Badge tone="accent">
            {id.entity_type === "ue" ? "Unidad Ejecutora" : id.clasificacion || "Organismo público"}
          </Badge>
          {id.inciso_cod ? (
            <Badge>
              Inciso {id.inciso_cod}
              {id.ue_cod ? ` · UE ${id.ue_cod}` : ""}
            </Badge>
          ) : null}
          {id.short_name ? <Badge>{id.short_name}</Badge> : null}
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
          {id.canonical_name}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          {id.parent ? (
            <>
              Dependiente de{" "}
              <HubLink
                href={`/organismo/${id.parent.slug}`}
                onNavigate={onNavigate}
                className="text-cyan-800 hover:underline"
              >
                {id.parent.canonical_name}
              </HubLink>
              .
            </>
          ) : (
            "Ficha unificada determinista con fuentes oficiales enlazadas."
          )}
        </p>
        <div className="mt-3">
          <button
            type="button"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Explicame con citas oficiales qué hace ${id.canonical_name}, cuál es su presupuesto o alcance y qué compras o controles relevantes tiene.`,
                ),
              )
            }
            className="rounded-full border border-cyan-300 bg-cyan-50 px-3.5 py-1.5 text-xs font-medium text-cyan-900 hover:bg-cyan-100"
          >
            Explicar con Asistente IA
          </button>
        </div>
      </header>
    </>
  );
}

export function OrganismoPage({
  slug,
  search,
  onNavigate,
  onReplaceUrl,
  onOpenPdfSummary,
}: {
  slug: string;
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const selectedYear = parseYear(search);
  const queryKey = `${slug}|${selectedYear ?? "all"}`;
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== queryKey;

  useEffect(() => {
    let active = true;
    hubApi
      .organismo(slug, selectedYear)
      .then((data) => {
        if (active) {
          setFetched({ key: queryKey, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({
            key: queryKey,
            error: err instanceof Error ? err.message : "No se pudo cargar el organismo.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [slug, selectedYear, queryKey]);

  if (loading) {
    return <p className="py-6 text-sm text-slate-500">Cargando ficha oficial del organismo…</p>;
  }
  if (!fetched?.data) {
    return (
      <Notice tone="danger">
        <h1 className="text-lg font-semibold">Organismo no encontrado</h1>
        <p className="mt-1">{fetched?.error ?? "Organismo no encontrado."}</p>
        <HubLink
          href="/organismos"
          onNavigate={onNavigate}
          className="mt-3 inline-flex rounded-full border border-current/25 bg-white px-3.5 py-1 text-xs font-medium hover:bg-slate-50"
        >
          Ver directorio de organismos
        </HubLink>
      </Notice>
    );
  }

  const d = fetched.data;
  function handleSelectYear(nextYear: number | null): void {
    const qs = nextYear !== null ? `?anio=${nextYear}` : "";
    onReplaceUrl(`/organismo/${encodeURIComponent(slug)}${qs}`);
  }

  return (
    <div className="space-y-6">
      <OrganismoHeader id={d.identidad} onNavigate={onNavigate} />
      <ChildUesSection ues={d.identidad.child_ues ?? []} onNavigate={onNavigate} />
      <OrganismoComprasSection
        compras={d.compras}
        isParentOrg={d.identidad.entity_type === "organismo"}
        onSelectYear={handleSelectYear}
        onNavigate={onNavigate}
      />
      <OrganismoBudgetSections data={d} />
      <OrganismoControlSections
        data={d}
        onNavigate={onNavigate}
        onOpenPdfSummary={onOpenPdfSummary}
      />
    </div>
  );
}
