import { useEffect, useState } from "react";
import { fetchHubOverview } from "../api/client";
import type { HubOverviewCounts, HubOverviewResponse } from "../api/types";
import { GlobalSearch } from "../components/GlobalSearch";
import { HubLink } from "../components/HubLink";
import { SpotlightsGrid } from "../components/SpotlightsGrid";
import { Badge, KpiCard, Notice, SectionCard } from "../components/ui";
import { fmtDate, fmtInt, fmtMoney } from "../lib/format";

function formatYearRange(years?: number[]): string {
  const list = years && years.length > 0 ? years : [2026];
  const newest = list[0];
  const oldest = list[list.length - 1];
  if (list.length > 1 && newest !== undefined && oldest !== undefined) {
    return `${oldest}–${newest}`;
  }
  return String(newest ?? 2026);
}

function PillarGrid({
  counts,
  rangoAnios,
  onNavigate,
}: {
  counts: HubOverviewCounts;
  rangoAnios: string;
  onNavigate: (to: string) => void;
}) {
  const cards = [
    {
      href: "/organismos",
      kicker: "Organismos públicos",
      value: counts.organismos,
      desc: `Ministerios, poderes, entes y empresas públicas e Intendencias (+ ${fmtInt(counts.ues)} dependencias).`,
    },
    {
      href: "/proveedores",
      kicker: "Proveedores del Estado",
      value: counts.proveedores_con_adjudicaciones ?? 0,
      desc: `Con adjudicaciones en ARCE ${rangoAnios} (${fmtInt(counts.rupe_total)} en el registro RUPE).`,
    },
    {
      href: "/personas",
      kicker: "Legisladores",
      value: counts.personas,
      desc: `${fmtInt(counts.senadores)} en Senado y ${fmtInt(counts.diputados)} en Diputados · ${fmtInt(counts.proyectos_ley)} asuntos entrados.`,
    },
    {
      href: "/jutep",
      kicker: "JUTEP (DDJJ y Omisos)",
      value: counts.jutep_declaraciones ?? 0,
      desc: `Declaraciones juradas indexadas y ${fmtInt(counts.jutep_omisos)} omisos/incumplimientos (C.I. enmascarada).`,
    },
  ];
  return (
    <section aria-label="Pilares del Hub" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((card) => (
        <HubLink
          key={card.href}
          href={card.href}
          onNavigate={onNavigate}
          className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition-colors hover:border-cyan-300"
        >
          <span className="text-xs font-semibold tracking-wide text-cyan-800 uppercase">
            {card.kicker}
          </span>
          <span className="mt-2 text-3xl font-semibold text-slate-900 tabular-nums">
            {fmtInt(card.value)}
          </span>
          <span className="mt-2 text-xs leading-5 text-slate-600">{card.desc}</span>
        </HubLink>
      ))}
    </section>
  );
}

function PanoramaBadges({ overview }: { overview: HubOverviewResponse }) {
  const fxUsd = overview.fx_ultimo?.USD;
  const fxUi = overview.fx_ultimo?.UI;
  const anomalies = overview.anomalias_excluidas_count ?? 0;
  return (
    <>
      {fxUsd ? (
        <Badge title={`Cotización oficial BCU (${fxUsd.fecha})`}>
          BCU ({fmtDate(fxUsd.fecha)}): USD ${fxUsd.valor_uyu}
          {fxUi ? ` · UI $${fxUi.valor_uyu}` : ""}
        </Badge>
      ) : null}
      {anomalies > 0 ? (
        <Badge tone="warn">{fmtInt(anomalies)} montos atípicos en cuarentena</Badge>
      ) : null}
    </>
  );
}

function OverviewContent({
  overview,
  onNavigate,
}: {
  overview: HubOverviewResponse;
  onNavigate: (to: string) => void;
}) {
  const counts: HubOverviewCounts = overview.counts ?? { organismos: 0, personas: 0 };
  const rangoAnios = formatYearRange(overview.compras_anios_disponibles);
  const uyu = overview.compras_totales_por_moneda?.UYU ?? { total: 0, cantidad: 0 };
  const usd = overview.compras_totales_por_moneda?.USD ?? { total: 0, cantidad: 0 };

  return (
    <div className="space-y-6">
      <PillarGrid counts={counts} rangoAnios={rangoAnios} onNavigate={onNavigate} />

      <SectionCard
        title={`Panorama oficial de compras estatales ${rangoAnios}`}
        subtitle={`Montos separados estrictamente por moneda original (${fmtDate(overview.compras_fecha_desde)} al ${fmtDate(overview.compras_fecha_hasta)}).`}
        actions={<PanoramaBadges overview={overview} />}
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Adjudicado en pesos (UYU)"
            value={fmtMoney(uyu.total, "UYU", true)}
            sub={`${fmtInt(uyu.cantidad)} adjudicaciones`}
          />
          <KpiCard
            label="Adjudicado en dólares (USD)"
            value={fmtMoney(usd.total, "USD", true)}
            sub={`${fmtInt(usd.cantidad)} adjudicaciones`}
          />
          <KpiCard
            label="Compra Directa / Excepción"
            value={`${overview.compras_directas_y_excepcion_pct ?? 0}%`}
            sub={`sobre ${fmtInt(overview.compras_procedimientos_clasificados)} procedimientos clasificados`}
          />
          <KpiCard
            label="Reservas UAIP locales"
            value={fmtInt(counts.uaip_reservas)}
            sub="registros clasificados abiertos"
          />
        </div>
      </SectionCard>

      <SpotlightsGrid spotlights={overview.spotlights} onNavigate={onNavigate} />

      <Notice>
        <div className="flex flex-wrap justify-between gap-2">
          <span>
            <strong>Transparencia de datos:</strong> todos los cruces se generan directamente desde
            registros oficiales (ARCE, RUPE, MEF, Parlamento, gub.uy e IMPO) sin usar IA para
            cifras ni vínculos.
          </span>
          <span>
            <strong>Última sincronización:</strong> {fmtDate(overview.cobertura?.actualizado_at)}
          </span>
        </div>
      </Notice>
    </div>
  );
}

export function HomePage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [overview, setOverview] = useState<HubOverviewResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchHubOverview()
      .then((data) => {
        if (active) {
          setOverview(data);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : "No se pudo cargar el panorama oficial.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
        <p className="text-xs font-semibold tracking-wider text-cyan-800 uppercase">
          Datos públicos verificables de Uruguay
        </p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
          Buscá y cruzá información oficial del Estado
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-600">
          Consultá cualquier organismo, proveedor o legislador en un solo lugar, sin saber en qué
          portal vive cada dato y sin depender de un chat de IA.
        </p>
        <GlobalSearch onNavigate={onNavigate} />
      </section>

      {error ? <Notice tone="danger">{error}</Notice> : null}
      {!error && !overview ? (
        <p className="py-6 text-sm text-slate-500">Cargando indicadores oficiales…</p>
      ) : null}
      {overview ? <OverviewContent overview={overview} onNavigate={onNavigate} /> : null}
    </div>
  );
}
