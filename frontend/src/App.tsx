import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "./api/client";
import AppShell from "./components/AppShell";
import { HubLink } from "./components/HubLink";
import type { PdfSummaryRequest } from "./components/pdfModalContext";
import { PdfSummaryModal } from "./components/PdfSummaryModal";
import { HomePage } from "./pages/HomePage";
import { routeToNavHref, useHubRouter, type HubRoute } from "./router";

const OFFLINE_HEALTH: HealthResponse = {
  status: "offline",
  project: "uruguay-claro",
};

function placeholderTitle(route: HubRoute): string {
  switch (route.name) {
    case "organismos":
      return "Directorio de organismos";
    case "organismo":
      return `Ficha de organismo: ${route.slug}`;
    case "proveedores":
      return "Ranking de proveedores";
    case "proveedor":
      return `Ficha de proveedor: ${route.rut}`;
    case "personas":
      return "Nómina de legisladores";
    case "persona":
      return `Ficha de legislador: ${route.slug}`;
    case "jutep":
      return "Explorador JUTEP";
    case "home":
      return "Uruguay Claro";
  }
}

function PendingRouteView({
  route,
  onNavigate,
}: {
  route: HubRoute;
  onNavigate: (to: string) => void;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
      <h1 className="text-xl font-semibold text-slate-900">{placeholderTitle(route)}</h1>
      <p className="mt-2 text-sm text-slate-600">
        Esta vista se migrará en las próximas oleadas del Hito 2.
      </p>
      <HubLink
        href="/"
        onNavigate={onNavigate}
        className="mt-4 inline-flex rounded-full border border-slate-300 px-4 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
      >
        Volver al inicio
      </HubLink>
    </section>
  );
}

export default function App() {
  const { route, navigate } = useHubRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [pdfRequest, setPdfRequest] = useState<PdfSummaryRequest | null>(null);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) {
          setHealth(data);
        }
      })
      .catch(() => {
        if (active) {
          setHealth(OFFLINE_HEALTH);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <AppShell health={health} activeNavHref={routeToNavHref(route)} onNavigate={navigate}>
      {route.name === "home" ? (
        <HomePage onNavigate={navigate} />
      ) : (
        <PendingRouteView route={route} onNavigate={navigate} />
      )}
      <PdfSummaryModal request={pdfRequest} onClose={() => setPdfRequest(null)} />
    </AppShell>
  );
}
