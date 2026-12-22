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
        <div className="uc-inline-stack">
          <div className="hub-kpi-grid" style={{ marginBottom: 0 }}>
            <KpiCard label="Total recibidos" value={fmtInt(ped.total_pedidos)} />
            <KpiCard label="Contestados" value={fmtInt(ped.contestados)} />
            <KpiCard
              label="Sin respuesta / vencidos"
              value={fmtInt(ped.sin_respuesta_o_vencidos)}
            />
            <KpiCard label="Tasa no respuesta" value={`${ped.tasa_no_respuesta_pct ?? 0}%`} />
          </div>
          <DataTableRegion label="Pedidos de informes recibidos">
            <table className="hub-table">
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Tema</th>
                  <th>Autores</th>
                  <th>Estado</th>
                  <th>Docs</th>
                </tr>
              </thead>
              <tbody>
                {(ped.items ?? []).map((p, idx) => (
                  <tr key={`${p.fecha ?? ""}-${idx}`}>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtDate(p.fecha)}</td>
                    <td>{p.tema}</td>
                    <td>
                      {p.autores_resueltos && p.autores_resueltos.length > 0
                        ? p.autores_resueltos.map((a, aIdx) => (
                            <span key={`${a.nombre}-${aIdx}`}>
                              {aIdx > 0 ? ", " : ""}
                              {a.slug ? (
                                <HubLink href={`/persona/${a.slug}`} onNavigate={onNavigate}>
                                  {a.nombre}
                                </HubLink>
                              ) : (
                                a.nombre
                              )}
                            </span>
                          ))
                        : p.autores_raw || "—"}
                    </td>
                    <td>
                      <Badge tone={statusBadgeTone(p.estado)}>{p.estado}</Badge>
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      <div className="hub-inline-links">
                        {p.url_oficio ? (
                          <>
                            <a
                              href={safeUrl(p.url_oficio)}
                              target="_blank"
                              rel="noopener noreferrer"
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
                              className="hub-mini-btn"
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
                              className="hub-mini-btn"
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
    return <div className="hub-loading">Consultando resoluciones recientes del TCR…</div>;
  }
  if (error) {
    return <GapNotice message="El portal del Tribunal de Cuentas no respondió en este momento." />;
  }
  if (data?.disponible && data.items.length > 0) {
    return (
      <>
        <div className="hub-rank-list">
          {data.items.map((it, idx) => (
            <a
              key={`${it.url ?? ""}-${idx}`}
              href={safeUrl(it.url)}
              target="_blank"
              rel="noopener noreferrer"
              className="hub-rank-row"
            >
              <div>
                <div className="hub-rank-name">{it.titulo || "Resolución TCR"} ↗</div>
                {it.fecha ? <div className="hub-rank-meta">{it.fecha}</div> : null}
              </div>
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
        <div style={{ marginBottom: 12 }}>
          <Notice tone="warn">
            <strong>Nota de calidad en origen:</strong> {uaip.calidad_aviso}
          </Notice>
        </div>
      ) : null}
      {uaip.disponible ? (
        <DataTableRegion label="Reservas UAIP">
          <table className="hub-table">
            <thead>
              <tr>
                <th>Año / Mes</th>
                <th>Contenido temático</th>
                <th>Resolución</th>
              </tr>
            </thead>
            <tbody>
              {(uaip.items ?? []).map((u, idx) => (
                <tr key={`${u.resolucion ?? ""}-${idx}`}>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {[u.anio_informe, u.mes_informe].filter(Boolean).join(" / ")}
                  </td>
                  <td>
                    <div>{u.contenido_tematico || u.reserva || "—"}</div>
                    {u.organismo_raw ? (
                      <div className="hub-section-sub">{u.organismo_raw}</div>
                    ) : null}
                  </td>
                  <td>
                    <div>{u.resolucion || "—"}</div>
                    {u.fecha_resolucion ? (
                      <div className="hub-section-sub">{u.fecha_resolucion}</div>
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
        <HubLink href="/jutep" onNavigate={onNavigate} className="hub-chip">
          Explorar todo JUTEP →
        </HubLink>
      }
    >
      {jutep?.disponible ? (
        <DataTableRegion label="DDJJ de autoridades">
          <table className="hub-table">
            <thead>
              <tr>
                <th>Autoridad / Archivo</th>
                <th>Cargo</th>
                <th>Año</th>
                <th>Tipo</th>
                <th>PDF</th>
              </tr>
            </thead>
            <tbody>
              {jutep.items.map((j, idx) => (
                <tr key={`${j.url_pdf ?? ""}-${idx}`}>
                  <td>
                    {j.persona_slug ? (
                      <HubLink href={`/persona/${j.persona_slug}`} onNavigate={onNavigate}>
                        {j.nombre}
                      </HubLink>
                    ) : (
                      j.nombre
                    )}
                  </td>
                  <td>{j.cargo || "—"}</td>
                  <td>{j.anio || "—"}</td>
                  <td>{j.tipo_declaracion || "—"}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {j.url_pdf ? (
                      <div className="hub-inline-links">
                        <a href={safeUrl(j.url_pdf)} target="_blank" rel="noopener noreferrer">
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
                          className="hub-mini-btn"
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
      <div className="hub-spotlight-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))" }}>
        <SectionCard title={`Trámites (${fmtInt(tramites.total)})`}>
          {tramites.disponible ? (
            <div className="hub-rank-list">
              {tramites.items.map((t, idx) => (
                <a
                  key={`${t.nombre}-${idx}`}
                  href={safeUrl(t.url_tramite || t.url_online)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="hub-rank-row"
                >
                  <div>
                    <div className="hub-rank-name">{t.nombre} ↗</div>
                    <div className="hub-rank-meta">{t.canales || t.institucion || ""}</div>
                  </div>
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
            <div className="hub-rank-list">
              {datasets.items.map((x, idx) => (
                <a
                  key={`${x.title}-${idx}`}
                  href={safeUrl(x.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="hub-rank-row"
                >
                  <div>
                    <div className="hub-rank-name">{x.title} ↗</div>
                    <div className="hub-rank-meta">
                      {x.formats || ""} · {fmtDate(x.metadata_modified)}
                    </div>
                  </div>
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
