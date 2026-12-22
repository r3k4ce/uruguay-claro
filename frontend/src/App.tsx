import { useEffect, useState } from "react";
import {
  fetchHealth,
  fetchHubOverview,
  type HealthResponse,
  type HubOverviewCounts,
} from "./api/client";
import AppShell from "./components/AppShell";

const OFFLINE_HEALTH: HealthResponse = {
  status: "offline",
  project: "uruguay-claro",
};

function SummaryCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function OverviewCards({ counts }: { counts: HubOverviewCounts | null }) {
  if (!counts) {
    return null;
  }
  return (
    <section aria-label="Resumen del Hub" className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <SummaryCard label="Organismos" value={counts.organismos} />
      <SummaryCard
        label="Proveedores ARCE"
        value={counts.proveedores_con_adjudicaciones ?? 0}
      />
      <SummaryCard label="Legisladores" value={counts.personas} />
      <SummaryCard label="DDJJ JUTEP" value={counts.jutep_declaraciones ?? 0} />
    </section>
  );
}

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [counts, setCounts] = useState<HubOverviewCounts | null>(null);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) setHealth(data);
      })
      .catch(() => {
        if (active) setHealth(OFFLINE_HEALTH);
      });

    fetchHubOverview()
      .then((data) => {
        if (active && data.counts) setCounts(data.counts);
      })
      .catch(() => {
        if (active) setCounts(null);
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <AppShell health={health}>
      <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Hub determinista de datos públicos del Estado uruguayo
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-600">
          Arquitectura base de Uruguay Claro sobre React, TypeScript y FastAPI. En el próximo
          hito se migrarán las vistas interactivas de organismos, proveedores, legisladores y
          JUTEP manteniendo trazabilidad oficial y privacidad según la Ley 18.331.
        </p>
      </section>
      <OverviewCards counts={counts} />
    </AppShell>
  );
}
