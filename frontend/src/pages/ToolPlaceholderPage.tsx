import { HubLink } from "../components/HubLink";
import { Badge, Breadcrumb, Notice, SectionCard } from "../components/ui";
import { getToolByRouteName } from "../lib/toolsCatalog";
import type { ToolRouteName } from "../router";

export function ToolPlaceholderPage({
  routeName,
  onNavigate,
}: {
  routeName: ToolRouteName;
  onNavigate: (to: string) => void;
}) {
  const tool = getToolByRouteName(routeName);
  return (
    <div className="space-y-6">
      <Breadcrumb
        items={[
          { label: "Inicio", href: "/" },
          { label: "Herramientas", href: "/herramientas" },
          { label: tool.title },
        ]}
        onNavigate={onNavigate}
      />

      <SectionCard
        title={tool.title}
        subtitle={tool.subtitle}
        badge={<Badge tone="accent">Próxima oleada</Badge>}
      >
        <Notice>
          Esta herramienta se migrará al nuevo frontend en las próximas oleadas del Hito 3.{" "}
          {tool.sourceNote}
        </Notice>
        <div className="mt-4 flex flex-wrap gap-2">
          <HubLink
            href="/herramientas"
            onNavigate={onNavigate}
            className="rounded-full border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            Volver a Herramientas
          </HubLink>
          <HubLink
            href="/asistente"
            onNavigate={onNavigate}
            className="rounded-full border border-cyan-300 bg-cyan-50 px-3.5 py-1.5 text-xs font-medium text-cyan-900 hover:bg-cyan-100"
          >
            Consultar en Asistente IA
          </HubLink>
        </div>
      </SectionCard>
    </div>
  );
}
