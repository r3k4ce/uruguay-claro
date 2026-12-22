import { useEffect, useState } from "react";
import { hubApi } from "../../api/client";
import type { OrganismoProfileResponse, OrganismoTcrResponse } from "../../api/types";
import { HubLink } from "../../components/HubLink";
import type { PdfSummaryRequest } from "../../components/pdfModalContext";
import {
  Badge,
  DataTableRegion,
  GapNotice,
  KpiCard,
  Notice,
  SectionCard,
  TraceFooter,
} from "../../components/ui";
import { fmtDate, fmtInt, safeUrl, statusBadgeTone } from "../../lib/format";

function PedidosSection({
  orgName,
  ped,
  onNavigate,
  onOpenPdfSummary,
}: {
  orgName: string;
  ped: OrganismoProfileResponse["pedidos_informes"];
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  return (
    <SectionCard
      title="Pedidos de informes recibidos (Diputados)"
      subtitle="Cámara de Representantes — Legislatura 50."
    >
      {ped.disponible ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard label="Total recibidos" value={fmtInt(ped.total_pedidos)} />
            <KpiCard label="Contestados" value={fmtInt(ped.contestados)} />
            <KpiCard
              label="Sin respuesta / vencidos"
              value={fmtInt(ped.sin_respuesta_o_vencidos)}
            />
            <KpiCard label="Tasa no respuesta" value={`${ped.tasa_no_respuesta_pct ?? 0}%`} />
          </div>
          <DataTableRegion label="Pedidos de informes recibidos">
            <table className="w-full min-w-[700px] border-collapse text-left">
              <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-2">Fecha</th>
                  <th className="px-4 py-2">Tema</th>
                  <th className="px-4 py-2">Autores</th>
                  <th className="px-4 py-2">Estado</th>
                  <th className="px-4 py-2">Docs</th>
                </tr>
              </thead>
              <tbody>
                {(ped.items ?? []).map((p, idx) => (
                  <tr key={`${p.fecha ?? ""}-${idx}`} className="border-t border-slate-100 text-sm">
                    <td className="px-4 py-2.5 whitespace-nowrap">{fmtDate(p.fecha)}</td>
                    <td className="px-4 py-2.5">{p.tema}</td>
                    <td className="px-4 py-2.5">
                      {p.autores_resueltos && p.autores_resueltos.length > 0
                        ? p.autores_resueltos.map((a, aIdx) => (
                            <span key={`${a.nombre}-${aIdx}`}>
                              {aIdx > 0 ? ", " : ""}
                              {a.slug ? (
                                <HubLink
                                  href={`/persona/${a.slug}`}
                                  onNavigate={onNavigate}
                                  className="text-cyan-800 hover:underline"
                                >
                                  {a.nombre}
                                </HubLink>
                              ) : (
                                a.nombre
                              )}
                            </span>
                          ))
                        : p.autores_raw || "—"}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={statusBadgeTone(p.estado)}>{p.estado}</Badge>
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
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
                                  context: `Pedido de informes a ${orgName}`,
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
                                  context: `Respuesta de ${orgName}`,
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

function TcrLiveBody({
  loading,
  error,
  data,
}: {
  loading: boolean;
  error?: boolean;
  data?: OrganismoTcrResponse;
}) {
  if (loading) {
    return <p className="py-2 text-sm text-slate-500">Consultando resoluciones recientes del TCR…</p>;
  }
  if (error) {
    return <GapNotice message="El portal del Tribunal de Cuentas no respondió en este momento." />;
  }
  if (data?.disponible && data.items.length > 0) {
    return (
      <>
        <div className="divide-y divide-slate-100">
          {data.items.map((it, idx) => (
            <a
              key={`${it.url ?? ""}-${idx}`}
              href={safeUrl(it.url)}
              target="_blank"
              rel="noopener noreferrer"
              className="block py-2.5 text-sm hover:bg-slate-50"
            >
              <p className="font-medium text-cyan-800">{it.titulo || "Resolución TCR"} ↗</p>
              {it.fecha ? <p className="text-xs text-slate-500">{it.fecha}</p> : null}
            </a>
          ))}
        </div>
        <TraceFooter trace={data} />
      </>
    );
  }
  return (
    <>
      <GapNotice
        message={
          data?.motivo_brecha ||
          "No aparecieron resoluciones recientes del TCR para este organismo en la ventana abierta de 90 días."
        }
      />
      <TraceFooter trace={data} />
    </>
  );
}

function TcrLiveSection({ slug }: { slug: string }) {
  const [fetched, setFetched] = useState<{
    slug: string;
    data?: OrganismoTcrResponse;
    error?: boolean;
  } | null>(null);
  const loading = fetched?.slug !== slug;

  useEffect(() => {
    let active = true;
    hubApi
      .organismoTcr(slug)
      .then((data) => {
        if (active) {
          setFetched({ slug, data });
        }
      })
      .catch(() => {
        if (active) {
          setFetched({ slug, error: true });
        }
      });
    return () => {
      active = false;
    };
  }, [slug]);

  return (
    <SectionCard
      title="Tribunal de Cuentas — Resoluciones recientes (en vivo)"
      subtitle="Consulta diferida al portal del TCR (ventana de últimos 90 días)."
    >
      <TcrLiveBody loading={loading} error={fetched?.error} data={fetched?.data} />
    </SectionCard>
  );
}

function UaipSection({ uaip }: { uaip: OrganismoProfileResponse["uaip_reservas"] }) {
  return (
    <SectionCard
      title="Información declarada reservada (UAIP)"
      subtitle="Registros reportados conforme a la Ley 18.381."
      badge={uaip.disponible ? <Badge>{fmtInt(uaip.total)} registros</Badge> : undefined}
    >
      {uaip.calidad_aviso ? (
        <div className="mb-3">
          <Notice tone="warn">
            <strong>Nota de calidad en origen:</strong> {uaip.calidad_aviso}
          </Notice>
        </div>
      ) : null}
      {uaip.disponible ? (
        <DataTableRegion label="Reservas UAIP">
          <table className="w-full min-w-[560px] border-collapse text-left">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-4 py-2">Año / Mes</th>
                <th className="px-4 py-2">Contenido temático</th>
                <th className="px-4 py-2">Resolución</th>
              </tr>
            </thead>
            <tbody>
              {(uaip.items ?? []).map((u, idx) => (
                <tr key={`${u.resolucion ?? ""}-${idx}`} className="border-t border-slate-100 text-sm">
                  <td className="px-4 py-2 whitespace-nowrap">
                    {[u.anio_informe, u.mes_informe].filter(Boolean).join(" / ")}
                  </td>
                  <td className="px-4 py-2">
                    <div>{u.contenido_tematico || u.reserva || "—"}</div>
                    {u.organismo_raw ? (
                      <div className="text-xs text-slate-500">{u.organismo_raw}</div>
                    ) : null}
                  </td>
                  <td className="px-4 py-2">
                    <div>{u.resolucion || "—"}</div>
                    {u.fecha_resolucion ? (
                      <div className="text-xs text-slate-500">{u.fecha_resolucion}</div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataTableRegion>
      ) : (
        <GapNotice message={uaip.motivo_brecha} />
      )}
      <TraceFooter trace={uaip} />
    </SectionCard>
  );
}

function OrgJutepSection({
  orgName,
  jutep,
  onNavigate,
  onOpenPdfSummary,
}: {
  orgName: string;
  jutep?: OrganismoProfileResponse["declaraciones_jutep"];
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  return (
    <SectionCard
      title="Declaraciones juradas de autoridades (JUTEP)"
      subtitle={
        jutep?.disponible
          ? `${fmtInt(jutep.total)} declaraciones publicadas para este organismo.`
          : "Sin declaraciones juradas indexadas."
      }
      actions={
        <HubLink
          href="/jutep"
          onNavigate={onNavigate}
          className="text-xs font-medium text-cyan-800 hover:underline"
        >
          Explorar todo JUTEP →
        </HubLink>
      }
    >
      {jutep?.disponible ? (
        <DataTableRegion label="DDJJ de autoridades">
          <table className="w-full min-w-[600px] border-collapse text-left">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-4 py-2">Autoridad / Archivo</th>
                <th className="px-4 py-2">Cargo</th>
                <th className="px-4 py-2">Año</th>
                <th className="px-4 py-2">Tipo</th>
                <th className="px-4 py-2">PDF</th>
              </tr>
            </thead>
            <tbody>
              {jutep.items.map((j, idx) => (
                <tr key={`${j.url_pdf ?? ""}-${idx}`} className="border-t border-slate-100 text-sm">
                  <td className="px-4 py-2">
                    {j.persona_slug ? (
                      <HubLink
                        href={`/persona/${j.persona_slug}`}
                        onNavigate={onNavigate}
                        className="font-medium text-cyan-800 hover:underline"
                      >
                        {j.nombre}
                      </HubLink>
                    ) : (
                      j.nombre
                    )}
                  </td>
                  <td className="px-4 py-2">{j.cargo || "—"}</td>
                  <td className="px-4 py-2">{j.anio || "—"}</td>
                  <td className="px-4 py-2">{j.tipo_declaracion || "—"}</td>
                  <td className="px-4 py-2 whitespace-nowrap">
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
                              title: `DDJJ ${j.nombre}${j.anio ? ` (${j.anio})` : ""}`,
                              context: [j.cargo, orgName, j.tipo_declaracion]
                                .filter(Boolean)
                                .join(" · "),
                            })
                          }
                          className="rounded-full border border-cyan-200 bg-cyan-50 px-2.5 py-0.5 text-xs font-medium text-cyan-800 hover:bg-cyan-100"
                        >
                          Resumir IA
                        </button>
                      </div>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataTableRegion>
      ) : (
        <GapNotice
          message={
            jutep?.motivo_brecha ||
            "No se encontraron declaraciones juradas indexadas en JUTEP para este organismo."
          }
        />
      )}
      <TraceFooter trace={jutep} />
    </SectionCard>
  );
}

export function OrganismoControlSections({
  data,
  onNavigate,
  onOpenPdfSummary,
}: {
  data: OrganismoProfileResponse;
  onNavigate: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const { identidad, uaip_reservas: uaip, declaraciones_jutep: jutep, tramites, datasets } = data;
  return (
    <>
      <PedidosSection
        orgName={identidad.canonical_name}
        ped={data.pedidos_informes}
        onNavigate={onNavigate}
        onOpenPdfSummary={onOpenPdfSummary}
      />
      <UaipSection uaip={uaip} />
      <OrgJutepSection
        orgName={identidad.canonical_name}
        jutep={jutep}
        onNavigate={onNavigate}
        onOpenPdfSummary={onOpenPdfSummary}
      />
      <TcrLiveSection slug={identidad.slug} />
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={`Trámites (${fmtInt(tramites.total)})`}>
          {tramites.disponible ? (
            <div className="divide-y divide-slate-100">
              {tramites.items.map((t, idx) => (
                <a
                  key={`${t.nombre}-${idx}`}
                  href={safeUrl(t.url_tramite || t.url_online)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block py-2.5 text-sm hover:bg-slate-50"
                >
                  <p className="font-medium text-cyan-800">{t.nombre} ↗</p>
                  <p className="text-xs text-slate-500">{t.canales || t.institucion || ""}</p>
                </a>
              ))}
            </div>
          ) : (
            <GapNotice message={tramites.motivo_brecha} />
          )}
          <TraceFooter trace={tramites} />
        </SectionCard>

        <SectionCard title={`Datos abiertos (${fmtInt(datasets.total)})`}>
          {datasets.disponible ? (
            <div className="divide-y divide-slate-100">
              {datasets.items.map((x, idx) => (
                <a
                  key={`${x.title}-${idx}`}
                  href={safeUrl(x.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block py-2.5 text-sm hover:bg-slate-50"
                >
                  <p className="font-medium text-cyan-800">{x.title} ↗</p>
                  <p className="text-xs text-slate-500">
                    {x.formats || ""} · {fmtDate(x.metadata_modified)}
                  </p>
                </a>
              ))}
            </div>
          ) : (
            <GapNotice message={datasets.motivo_brecha} />
          )}
          <TraceFooter trace={datasets} />
        </SectionCard>
      </div>
    </>
  );
}
