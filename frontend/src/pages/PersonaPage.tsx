import { useEffect, useState } from "react";
import { hubApi } from "../api/client";
import type { PersonaProfileResponse } from "../api/types";
import { HubLink } from "../components/HubLink";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import {
  Badge,
  Breadcrumb,
  DataTableRegion,
  GapNotice,
  KpiCard,
  Notice,
  SectionCard,
  TraceFooter,
} from "../components/ui";
import { fmtDate, fmtInt, fmtMoney, fmtPartido, safeUrl, statusBadgeTone } from "../lib/format";
import { buildAssistantHref } from "../router";

interface FetchState {
  key: string;
  data?: PersonaProfileResponse;
  error?: string;
}

function AsistenciasSection({ asist }: { asist: PersonaProfileResponse["asistencias"] }) {
  return (
    <SectionCard
      title="Asistencias a sesiones (Leg. 50)"
      subtitle="Categorías exactas publicadas por Parlamento del Uruguay para esta cámara."
    >
      {asist.disponible ? (
        <DataTableRegion label="Asistencias a sesiones">
          <table className="w-full min-w-[640px] border-collapse text-right">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-4 py-2">Citaciones</th>
                <th className="px-4 py-2">Asistencias</th>
                <th className="px-4 py-2">% Asist.</th>
                <th className="px-4 py-2">Faltas c/aviso</th>
                <th className="px-4 py-2">Faltas s/aviso</th>
                <th className="px-4 py-2">No citado (licencia)</th>
                <th className="px-4 py-2">Pasaje a Pres.</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-t border-slate-100 text-sm tabular-nums">
                <td className="px-4 py-2.5">{fmtInt(asist.citaciones)}</td>
                <td className="px-4 py-2.5">{fmtInt(asist.asistencias)}</td>
                <td className="px-4 py-2.5 font-semibold">{asist.porcentaje_asistencias}%</td>
                <td className="px-4 py-2.5">
                  {fmtInt(asist.faltas_con_aviso)} ({asist.porcentaje_faltas_aviso}%)
                </td>
                <td className="px-4 py-2.5">
                  {fmtInt(asist.faltas_sin_aviso)} ({asist.porcentaje_faltas_sin_aviso}%)
                </td>
                <td className="px-4 py-2.5">{fmtInt(asist.no_citado_licencia)}</td>
                <td className="px-4 py-2.5">{fmtInt(asist.pasajes_presidente)}</td>
              </tr>
            </tbody>
          </table>
        </DataTableRegion>
      ) : (
        <GapNotice message={asist.motivo_brecha} />
      )}
      <TraceFooter trace={asist} />
    </SectionCard>
  );
}

function JutepSection({
  name,
  ddjj,
  onNavigate,
  onOpenPdfSummary,
}: {
  name: string;
  ddjj: PersonaProfileResponse["declaraciones_jutep"];
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  return (
    <SectionCard
      title="Declaraciones Juradas (JUTEP)"
      subtitle="Solo se muestran vínculos verificados por nombre y apellidos digitales o curados manualmente."
      actions={
        <HubLink href="/jutep" onNavigate={onNavigate} className="text-xs font-medium text-cyan-800 hover:underline">
          Explorar todo JUTEP →
        </HubLink>
      }
    >
      {ddjj.disponible ? (
        <DataTableRegion label="Declaraciones juradas del legislador">
          <table className="w-full min-w-[600px] border-collapse text-left">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-4 py-2">Año</th>
                <th className="px-4 py-2">Cargo</th>
                <th className="px-4 py-2">Tipo</th>
                <th className="px-4 py-2">Vínculo</th>
                <th className="px-4 py-2">PDF oficial</th>
              </tr>
            </thead>
            <tbody>
              {ddjj.items.map((j, idx) => (
                <tr key={`${j.url_pdf ?? idx}-${idx}`} className="border-t border-slate-100 text-sm">
                  <td className="px-4 py-2.5">{j.anio || "—"}</td>
                  <td className="px-4 py-2.5">{j.cargo || "—"}</td>
                  <td className="px-4 py-2.5">{j.tipo_declaracion || "—"}</td>
                  <td className="px-4 py-2.5">
                    <Badge tone="ok">
                      {j.match_confidence === "curated_manual" ? "Curado" : "Verificado"}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5 whitespace-nowrap">
                    {j.url_pdf ? (
                      <div className="flex items-center gap-2">
                        <a
                          href={safeUrl(j.url_pdf)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-cyan-800 hover:underline"
                        >
                          PDF ↗
                        </a>
                        <button
                          type="button"
                          onClick={() =>
                            onOpenPdfSummary({
                              url: j.url_pdf ?? "",
                              title: `DDJJ ${name}${j.anio ? ` (${j.anio})` : ""}`,
                              context: [j.cargo, j.organismo, j.tipo_declaracion]
                                .filter(Boolean)
                                .join(" · "),
                            })
                          }
                          className="rounded-full border border-cyan-200 bg-cyan-50 px-2.5 py-0.5 text-xs font-medium text-cyan-800 hover:bg-cyan-100"
                        >
                          Resumir IA
                        </button>
                      </div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataTableRegion>
      ) : (
        <GapNotice message={ddjj.motivo_brecha} />
      )}
      <TraceFooter trace={ddjj} />
    </SectionCard>
  );
}

function PedidosSection({
  name,
  ped,
  onNavigate,
  onOpenPdfSummary,
}: {
  name: string;
  ped: PersonaProfileResponse["pedidos_informes"];
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  return (
    <SectionCard
      title="Pedidos de informes presentados"
      subtitle="Separación determinista de coautores; solo se vinculan coincidencias únicas en la nómina de Legislatura 50."
    >
      {ped.disponible ? (
        <div className="space-y-4">
          {ped.por_organismo && ped.por_organismo.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {ped.por_organismo.map((o) =>
                o.organismo_slug ? (
                  <HubLink
                    key={o.organismo_slug}
                    href={`/organismo/${o.organismo_slug}`}
                    onNavigate={onNavigate}
                    className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:border-cyan-300 hover:bg-cyan-50"
                  >
                    {o.organismo_nombre} ({fmtInt(o.cantidad)})
                  </HubLink>
                ) : (
                  <Badge key={o.organismo_nombre}>
                    {o.organismo_nombre} ({fmtInt(o.cantidad)})
                  </Badge>
                ),
              )}
            </div>
          ) : null}
          <DataTableRegion label="Pedidos de informes del legislador">
            <table className="w-full min-w-[700px] border-collapse text-left">
              <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-2">Fecha</th>
                  <th className="px-4 py-2">Organismo consultado</th>
                  <th className="px-4 py-2">Tema</th>
                  <th className="px-4 py-2">Estado</th>
                  <th className="px-4 py-2">Docs</th>
                </tr>
              </thead>
              <tbody>
                {(ped.items ?? []).map((p, idx) => (
                  <tr key={`${p.fecha ?? ""}-${idx}`} className="border-t border-slate-100 text-sm">
                    <td className="px-4 py-2.5 whitespace-nowrap">{fmtDate(p.fecha)}</td>
                    <td className="px-4 py-2.5">
                      {p.organismo_slug ? (
                        <HubLink
                          href={`/organismo/${p.organismo_slug}`}
                          onNavigate={onNavigate}
                          className="text-cyan-800 hover:underline"
                        >
                          {p.organismo_nombre}
                        </HubLink>
                      ) : (
                        p.organismo_nombre
                      )}
                    </td>
                    <td className="px-4 py-2.5">{p.tema}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone={statusBadgeTone(p.estado)}>{p.estado}</Badge>
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {p.url_oficio ? (
                          <>
                            <a
                              href={safeUrl(p.url_oficio)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-cyan-800 hover:underline"
                            >
                              Oficio ↗
                            </a>
                            <button
                              type="button"
                              onClick={() =>
                                onOpenPdfSummary({
                                  url: p.url_oficio ?? "",
                                  title: `Oficio — ${p.tema.slice(0, 70)}`,
                                  context: `Pedido de informes de ${name}`,
                                })
                              }
                              className="rounded-full border border-cyan-200 bg-cyan-50 px-2 py-0.5 text-xs font-medium text-cyan-800 hover:bg-cyan-100"
                            >
                              IA
                            </button>
                          </>
                        ) : null}
                        {p.url_contestacion ? (
                          <>
                            <a
                              href={safeUrl(p.url_contestacion)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-cyan-800 hover:underline"
                            >
                              Resp. ↗
                            </a>
                            <button
                              type="button"
                              onClick={() =>
                                onOpenPdfSummary({
                                  url: p.url_contestacion ?? "",
                                  title: `Respuesta — ${p.tema.slice(0, 70)}`,
                                  context: `Respuesta a pedido de ${name}`,
                                })
                              }
                              className="rounded-full border border-cyan-200 bg-cyan-50 px-2 py-0.5 text-xs font-medium text-cyan-800 hover:bg-cyan-100"
                            >
                              IA
                            </button>
                          </>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </DataTableRegion>
        </div>
      ) : (
        <GapNotice message={ped.motivo_brecha} />
      )}
      <TraceFooter trace={ped} />
    </SectionCard>
  );
}

function PersonaHeader({
  id,
  onNavigate,
}: {
  id: PersonaProfileResponse["identidad"];
  onNavigate: (to: string) => void;
}) {
  return (
    <>
      <Breadcrumb
        items={[
          { label: "Inicio", href: "/" },
          { label: "Legisladores", href: "/personas" },
          { label: id.canonical_name },
        ]}
        onNavigate={onNavigate}
      />
      <header>
        <div className="flex flex-wrap gap-2">
          <Badge tone="accent">
            {id.camara} · Leg. {id.legislatura}
          </Badge>
          {id.cargo ? <Badge tone="ok">{id.cargo}</Badge> : null}
          {id.partido ? <Badge>{fmtPartido(id.partido)}</Badge> : null}
          {id.departamento && id.departamento !== "Nacional" ? (
            <Badge>{id.departamento}</Badge>
          ) : null}
          {id.hoja_votacion ? <Badge>Lista {id.hoja_votacion}</Badge> : null}
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
          {id.canonical_name}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Nómina oficial: {id.nombre_oficial}
          {id.sustituciones ? ` · ${id.sustituciones}` : ""}
        </p>
        <div className="mt-3">
          <button
            type="button"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Resumí la actividad pública registrada de ${id.canonical_name} (${id.camara}).`,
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

function PersonaKpis({ d }: { d: PersonaProfileResponse }) {
  const isSenado = d.identidad.camara.includes("Senadores");
  const esc = d.escala_salarial_cargo;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <KpiCard
        label="Asistencia a sesiones"
        value={d.asistencias.disponible ? `${d.asistencias.porcentaje_asistencias}%` : "No disponible"}
        sub={
          d.asistencias.disponible
            ? `${fmtInt(d.asistencias.asistencias)} de ${fmtInt(d.asistencias.citaciones)} citaciones`
            : "Sin coincidencia única"
        }
      />
      <KpiCard
        label="DDJJ JUTEP vinculadas"
        value={fmtInt(d.declaraciones_jutep.total)}
        sub={
          d.declaraciones_jutep.disponible
            ? "PDF digital verificado o curado"
            : "Ver PDFs escaneados en /jutep"
        }
      />
      <KpiCard
        label="Pedidos de informes"
        value={isSenado ? "Sin dato abierto" : fmtInt(d.pedidos_informes.total_pedidos)}
        sub={
          isSenado
            ? "CSV Senado con timeout en origen"
            : `${fmtInt(d.pedidos_informes.contestados)} contestados · ${fmtInt(d.pedidos_informes.sin_respuesta_o_vencidos)} sin resp./venc.`
        }
      />
      <KpiCard
        label="Escala nominal del cargo"
        value={esc.disponible ? fmtMoney(esc.total_nominal, "UYU", false) : "No disponible"}
        sub={`Escala oficial (${esc.cargo || "cargo"}, no recibo personal)`}
      />
    </div>
  );
}

export function PersonaPage({
  slug,
  onNavigate,
  onOpenPdfSummary,
}: {
  slug: string;
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== slug;

  useEffect(() => {
    let active = true;
    hubApi
      .persona(slug)
      .then((data) => {
        if (active) {
          setFetched({ key: slug, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({
            key: slug,
            error: err instanceof Error ? err.message : "No se pudo cargar el legislador.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [slug]);

  if (loading) {
    return <p className="py-6 text-sm text-slate-500">Cargando ficha oficial del legislador/a…</p>;
  }
  if (!fetched?.data) {
    return (
      <Notice tone="danger">
        <h1 className="text-lg font-semibold">Legislador/a no encontrado/a</h1>
        <p className="mt-1">{fetched?.error ?? "Legislador no encontrado."}</p>
        <HubLink
          href="/personas"
          onNavigate={onNavigate}
          className="mt-3 inline-flex rounded-full border border-current/25 bg-white px-3.5 py-1 text-xs font-medium hover:bg-slate-50"
        >
          Ver nómina de Legisladores
        </HubLink>
      </Notice>
    );
  }

  const d = fetched.data;
  return (
    <div className="space-y-6">
      <PersonaHeader id={d.identidad} onNavigate={onNavigate} />
      <PersonaKpis d={d} />
      <AsistenciasSection asist={d.asistencias} />
      <JutepSection
        name={d.identidad.canonical_name}
        ddjj={d.declaraciones_jutep}
        onNavigate={onNavigate}
        onOpenPdfSummary={onOpenPdfSummary}
      />
      <PedidosSection
        name={d.identidad.canonical_name}
        ped={d.pedidos_informes}
        onNavigate={onNavigate}
        onOpenPdfSummary={onOpenPdfSummary}
      />
      <SectionCard title="Escala salarial oficial del cargo">
        <Notice>{d.escala_salarial_cargo.nota}</Notice>
        <TraceFooter trace={d.escala_salarial_cargo} />
      </SectionCard>
      <SectionCard
        title="Brechas de datos (transparencia)"
        subtitle="Qué información no está cruzada automáticamente en esta ficha y por qué:"
        badge={<Badge tone="warn">Alcance</Badge>}
      >
        <ul className="list-disc space-y-1.5 pl-5 text-sm leading-6 text-slate-700">
          {(d.brechas_conocidas ?? []).map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      </SectionCard>
    </div>
  );
}
