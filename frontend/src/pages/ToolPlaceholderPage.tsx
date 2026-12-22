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
    <>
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
        <div className="hub-inline-links" style={{ marginTop: 14 }}>
          <HubLink href="/herramientas" onNavigate={onNavigate} className="hub-chip">
            Volver a Herramientas
          </HubLink>
          <HubLink href="/asistente" onNavigate={onNavigate} className="hub-ai-btn">
            Consultar en Asistente IA
          </HubLink>
        </div>
      </SectionCard>
    </>
  );
}
