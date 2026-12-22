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
          <table className="hub-table">
            <thead>
              <tr>
                <th className="hub-num">Citaciones</th>
                <th className="hub-num">Asistencias</th>
                <th className="hub-num">% Asist.</th>
                <th className="hub-num">Faltas c/aviso</th>
                <th className="hub-num">Faltas s/aviso</th>
                <th className="hub-num">No citado (licencia)</th>
                <th className="hub-num">Pasaje a Pres.</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="hub-num">{fmtInt(asist.citaciones)}</td>
                <td className="hub-num">{fmtInt(asist.asistencias)}</td>
                <td className="hub-num">
                  <strong>{asist.porcentaje_asistencias}%</strong>
                </td>
                <td className="hub-num">
                  {fmtInt(asist.faltas_con_aviso)} ({asist.porcentaje_faltas_aviso}%)
                </td>
                <td className="hub-num">
                  {fmtInt(asist.faltas_sin_aviso)} ({asist.porcentaje_faltas_sin_aviso}%)
                </td>
                <td className="hub-num">{fmtInt(asist.no_citado_licencia)}</td>
                <td className="hub-num">{fmtInt(asist.pasajes_presidente)}</td>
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
        <HubLink href="/jutep" onNavigate={onNavigate} className="hub-chip">
          Explorar todo JUTEP →
        </HubLink>
      }
    >
      {ddjj.disponible ? (
        <DataTableRegion label="Declaraciones juradas del legislador">
          <table className="hub-table">
            <thead>
              <tr>
                <th>Año</th>
                <th>Cargo</th>
                <th>Tipo</th>
                <th>Vínculo</th>
                <th>PDF oficial</th>
              </tr>
            </thead>
            <tbody>
              {ddjj.items.map((j, idx) => (
                <tr key={`${j.url_pdf ?? idx}-${idx}`}>
                  <td>{j.anio || "—"}</td>
                  <td>{j.cargo || "—"}</td>
                  <td>{j.tipo_declaracion || "—"}</td>
                  <td>
                    <Badge tone="ok">
                      {j.match_confidence === "curated_manual" ? "Curado" : "Verificado"}
                    </Badge>
                  </td>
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
                              title: `DDJJ ${name}${j.anio ? ` (${j.anio})` : ""}`,
                              context: [j.cargo, j.organismo, j.tipo_declaracion]
                                .filter(Boolean)
                                .join(" · "),
                            })
                          }
                          className="hub-mini-btn"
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
        <div className="uc-inline-stack">
          {ped.por_organismo && ped.por_organismo.length > 0 ? (
            <div className="hub-ue-chips">
              {ped.por_organismo.map((o) =>
                o.organismo_slug ? (
                  <HubLink
                    key={o.organismo_slug}
                    href={`/organismo/${o.organismo_slug}`}
                    onNavigate={onNavigate}
                    className="hub-chip"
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
            <table className="hub-table">
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Organismo consultado</th>
                  <th>Tema</th>
                  <th>Estado</th>
                  <th>Docs</th>
                </tr>
              </thead>
              <tbody>
                {(ped.items ?? []).map((p, idx) => (
                  <tr key={`${p.fecha ?? ""}-${idx}`}>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtDate(p.fecha)}</td>
                    <td>
                      {p.organismo_slug ? (
                        <HubLink href={`/organismo/${p.organismo_slug}`} onNavigate={onNavigate}>
                          {p.organismo_nombre}
                        </HubLink>
                      ) : (
                        p.organismo_nombre
                      )}
                    </td>
                    <td>{p.tema}</td>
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
                                  context: `Pedido de informes de ${name}`,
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
                                  context: `Respuesta a pedido de ${name}`,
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
      <div className="hub-profile-head">
        <div>
          <div className="hub-inline-links">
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
          <h1 className="hub-profile-title">{id.canonical_name}</h1>
          <p className="hub-profile-sub">
            Nómina oficial: {id.nombre_oficial}
            {id.sustituciones ? ` · ${id.sustituciones}` : ""}
          </p>
        </div>
        <button
          type="button"
          className="hub-ai-btn"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Resumí la actividad pública registrada de ${id.canonical_name} (${id.camara}).`,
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

function PersonaKpis({ d }: { d: PersonaProfileResponse }) {
  const isSenado = d.identidad.camara.includes("Senadores");
  const esc = d.escala_salarial_cargo;
  return (
    <div className="hub-kpi-grid">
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
    return <div className="hub-loading">Cargando ficha oficial del legislador/a…</div>;
  }
  if (!fetched?.data) {
    return (
      <Notice tone="danger">
        <h1 className="hub-profile-title">Legislador/a no encontrado/a</h1>
        <p className="hub-profile-sub">{fetched?.error ?? "Legislador no encontrado."}</p>
        <div style={{ marginTop: 12 }}>
          <HubLink href="/personas" onNavigate={onNavigate} className="hub-chip">
            Ver nómina de Legisladores
          </HubLink>
        </div>
      </Notice>
    );
  }

  const d = fetched.data;
  return (
    <>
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
        <ul className="hub-dialog-list">
          {(d.brechas_conocidas ?? []).map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      </SectionCard>
    </>
  );
}
