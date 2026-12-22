import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import AppShell from "./AppShell";
import { HubLink } from "./HubLink";
import {
  Badge,
  Breadcrumb,
  CurrencyKpiGrid,
  DataTableRegion,
  GapNotice,
  KpiCard,
  Notice,
  SectionCard,
  TraceFooter,
} from "./ui";

afterEach(() => {
  cleanup();
});

test("HubLink intercepts plain left-clicks and preserves modified/external clicks", () => {
  const onNavigate = vi.fn();
  render(
    <HubLink href="/organismos" onNavigate={onNavigate}>
      Organismos
    </HubLink>,
  );
  const link = screen.getByRole("link", { name: "Organismos" });

  // Ctrl+click opens new tab normally
  fireEvent.click(link, { ctrlKey: true, button: 0 });
  expect(onNavigate).not.toHaveBeenCalled();

  // Middle-click ignored
  fireEvent.click(link, { button: 1 });
  expect(onNavigate).not.toHaveBeenCalled();

  // Plain left-click triggers SPA navigation
  fireEvent.click(link, { button: 0 });
  expect(onNavigate).toHaveBeenCalledWith("/organismos");
});

test("AppShell highlights active nav item with aria-current='page' and live status", () => {
  const onNavigate = vi.fn();
  render(
    <AppShell
      health={{ status: "ok", project: "uruguay-claro" }}
      activeNavHref="/organismos"
      onNavigate={onNavigate}
    >
      <p>Contenido</p>
    </AppShell>,
  );

  const nav = screen.getByRole("navigation", { name: "Navegación principal" });
  expect(within(nav).getByRole("link", { name: "Organismos" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(within(nav).getByRole("link", { name: "Buscar" })).not.toHaveAttribute("aria-current");
  expect(screen.getByRole("status")).toHaveTextContent("Backend: uruguay-claro ok");
  fireEvent.click(within(nav).getByRole("link", { name: "Proveedores" }));
  expect(onNavigate).toHaveBeenCalledWith("/proveedores");
});

test("CurrencyKpiGrid separates currencies, handles zero-amount subcount and empty state", () => {
  const { rerender } = render(
    <CurrencyKpiGrid
      totales={{
        UYU: { total: 2_500_000, cantidad: 5, cantidad_con_monto: 3, cantidad_sin_monto: 2 },
        USD: { total: 1000, cantidad: 1 },
        EUR: { total: 0, cantidad: 0 },
      }}
    />,
  );
  expect(screen.getByText("Adjudicado (UYU)")).toBeInTheDocument();
  expect(screen.getByText("3 con monto (+ 2 sin monto)")).toBeInTheDocument();
  expect(screen.getByText("Adjudicado (USD)")).toBeInTheDocument();
  expect(screen.getByText("1 adjudicación en USD")).toBeInTheDocument();
  expect(screen.queryByText("Adjudicado (EUR)")).not.toBeInTheDocument();

  rerender(<CurrencyKpiGrid totales={{}} />);
  expect(screen.getByText("Sin montos monetarios registrados")).toBeInTheDocument();
});

test("TraceFooter renders source, date, and safe official link only", () => {
  const { rerender } = render(
    <TraceFooter
      trace={{
        fuente: "ARCE",
        url_fuente: "https://www.comprasestatales.gub.uy/",
        actualizado_at: "2026-04-02",
      }}
    />,
  );
  expect(screen.getByText(/ARCE/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Ver registro oficial/i })).toHaveAttribute(
    "href",
    "https://www.comprasestatales.gub.uy/",
  );

  rerender(<TraceFooter trace={{ fuente: "Demo", url_fuente: "javascript:alert(1)" }} />);
  expect(screen.queryByRole("link", { name: /Ver registro oficial/i })).not.toBeInTheDocument();
});

test("Breadcrumb, Notice, GapNotice, Badge, KpiCard, SectionCard, and DataTableRegion render", () => {
  const onNavigate = vi.fn();
  render(
    <div>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Organismos" }]}
        onNavigate={onNavigate}
      />
      <SectionCard
        title="Sección demo"
        subtitle="Subtítulo"
        badge={<Badge tone="warn">Aviso</Badge>}
        actions={<Badge tone="ok">OK</Badge>}
      >
        <KpiCard label="Total" value="42" sub="registros" />
        <Notice tone="privacy">C.I. protegida</Notice>
        <GapNotice />
        <DataTableRegion label="Tabla de prueba">
          <table>
            <tbody>
              <tr>
                <td>Celda</td>
              </tr>
            </tbody>
          </table>
        </DataTableRegion>
      </SectionCard>
    </div>,
  );

  fireEvent.click(screen.getByRole("link", { name: "Inicio" }));
  expect(onNavigate).toHaveBeenCalledWith("/");
  expect(screen.getByText("C.I. protegida")).toBeInTheDocument();
  expect(
    screen.getByText("Este dato no está disponible en formato abierto para esta entidad."),
  ).toBeInTheDocument();
  const region = screen.getByRole("region", { name: "Tabla de prueba" });
  expect(region).toHaveAttribute("tabindex", "0");
});
