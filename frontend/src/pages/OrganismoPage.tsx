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
      <div className="hub-ue-chips">
        {visible.map((u) => (
          <HubLink
            key={u.slug}
            href={`/organismo/${u.slug}`}
            onNavigate={onNavigate}
            className="hub-chip"
          >
            {u.short_name || u.canonical_name}
            {u.compras_count ? ` (${fmtInt(u.compras_count)})` : ""}
          </HubLink>
        ))}
        {!expanded && ues.length > 24 ? (
          <button type="button" onClick={() => setExpanded(true)} className="hub-chip is-active">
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
      <div className="hub-profile-head">
        <div>
          <div className="hub-inline-links">
            <Badge tone="accent">
              {id.entity_type === "ue"
                ? "Unidad Ejecutora"
                : id.clasificacion || "Organismo público"}
            </Badge>
            {id.inciso_cod ? (
              <Badge>
                Inciso {id.inciso_cod}
                {id.ue_cod ? ` · UE ${id.ue_cod}` : ""}
              </Badge>
            ) : null}
            {id.short_name ? <Badge>{id.short_name}</Badge> : null}
          </div>
          <h1 className="hub-profile-title">{id.canonical_name}</h1>
          <p className="hub-profile-sub">
            {id.parent ? (
              <>
                Dependiente de{" "}
                <HubLink href={`/organismo/${id.parent.slug}`} onNavigate={onNavigate}>
                  {id.parent.canonical_name}
                </HubLink>
                .
              </>
            ) : (
              "Ficha unificada determinista con fuentes oficiales enlazadas."
            )}
          </p>
        </div>
        <button
          type="button"
          className="hub-ai-btn"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Explicame con citas oficiales qué hace ${id.canonical_name}, cuál es su presupuesto o alcance y qué compras o controles relevantes tiene.`,
              ),
            )
          }
        >
          Explicar con Asistente IA
        </button>
      </div>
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
    return <div className="hub-loading">Cargando ficha oficial del organismo…</div>;
  }
  if (!fetched?.data) {
    return (
      <Notice tone="danger">
        <h1 className="hub-profile-title">Organismo no encontrado</h1>
        <p className="hub-profile-sub">{fetched?.error ?? "Organismo no encontrado."}</p>
        <div style={{ marginTop: 12 }}>
          <HubLink href="/organismos" onNavigate={onNavigate} className="hub-chip">
            Ver directorio de organismos
          </HubLink>
        </div>
      </Notice>
    );
  }

  const d = fetched.data;
  function handleSelectYear(nextYear: number | null): void {
    const qs = nextYear !== null ? `?anio=${nextYear}` : "";
    onReplaceUrl(`/organismo/${encodeURIComponent(slug)}${qs}`);
  }

  return (
    <>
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
    </>
  );
}
