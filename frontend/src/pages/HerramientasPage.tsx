import { HubLink } from "../components/HubLink";
import { Breadcrumb, Notice, SectionCard } from "../components/ui";
import { TOOL_CATEGORIES, TOOLS_CATALOG, type ToolCatalogItem } from "../lib/toolsCatalog";

function ToolCard({
  tool,
  onNavigate,
}: {
  tool: ToolCatalogItem;
  onNavigate: (to: string) => void;
}) {
  return (
    <HubLink
      href={tool.href}
      onNavigate={onNavigate}
      className="flex flex-col rounded-xl border border-slate-200 bg-slate-50/70 p-4 transition-colors hover:border-cyan-300 hover:bg-cyan-50/40"
    >
      <span className="text-sm font-semibold text-slate-900">{tool.title}</span>
      <span className="mt-1 text-xs leading-5 text-slate-600">{tool.subtitle}</span>
    </HubLink>
  );
}

export function HerramientasPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  return (
    <div className="space-y-6">
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Herramientas" }]}
        onNavigate={onNavigate}
      />

      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Herramientas ciudadanas
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">
          El Hub Determinista sigue siendo la puerta principal para cruzar organismos, proveedores y
          personas. Acá encontrás las 14 herramientas especializadas de consulta directa y cálculo.
        </p>
      </header>

      {TOOL_CATEGORIES.map((cat) => {
        const items = TOOLS_CATALOG.filter((tool) => tool.category === cat.id);
        return (
          <SectionCard key={cat.id} title={cat.title} subtitle={cat.description}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {items.map((tool) => (
                <ToolCard key={tool.routeName} tool={tool} onNavigate={onNavigate} />
              ))}
            </div>
          </SectionCard>
        );
      })}

      <Notice>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span>
            Las declaraciones juradas y omisos de <strong>JUTEP</strong> están unificados en el
            explorador principal del Hub, y podés usar el <strong>Asistente IA</strong> como capa
            opcional para explicar documentos con citas.
          </span>
          <div className="flex flex-wrap gap-2">
            <HubLink
              href="/jutep"
              onNavigate={onNavigate}
              className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
            >
              Ir a JUTEP
            </HubLink>
            <HubLink
              href="/asistente"
              onNavigate={onNavigate}
              className="rounded-full border border-cyan-300 bg-cyan-50 px-3 py-1 text-xs font-medium text-cyan-900 hover:bg-cyan-100"
            >
              Abrir Asistente IA
            </HubLink>
          </div>
        </div>
      </Notice>
    </div>
  );
}
