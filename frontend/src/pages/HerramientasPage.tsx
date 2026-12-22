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
    <HubLink href={tool.href} onNavigate={onNavigate} className="hub-pillar-card">
      <span className="hub-pillar-kicker">{tool.title}</span>
      <span className="hub-pillar-desc">{tool.subtitle}</span>
    </HubLink>
  );
}

export function HerramientasPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  return (
    <>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Herramientas" }]}
        onNavigate={onNavigate}
      />

      <div className="hub-profile-head">
        <div>
          <h1 className="hub-profile-title">Herramientas ciudadanas</h1>
          <p className="hub-profile-sub">
            El Hub Determinista sigue siendo la puerta principal para cruzar organismos, proveedores
            y personas. Acá encontrás las 14 herramientas especializadas de consulta directa y
            cálculo.
          </p>
        </div>
      </div>

      {TOOL_CATEGORIES.map((cat) => {
        const items = TOOLS_CATALOG.filter((tool) => tool.category === cat.id);
        return (
          <SectionCard key={cat.id} title={cat.title} subtitle={cat.description}>
            <div className="uc-tools-grid">
              {items.map((tool) => (
                <ToolCard key={tool.routeName} tool={tool} onNavigate={onNavigate} />
              ))}
            </div>
          </SectionCard>
        );
      })}

      <Notice>
        <div className="hub-inline-links" style={{ justifyContent: "space-between" }}>
          <span>
            Las declaraciones juradas y omisos de <strong>JUTEP</strong> están unificados en el
            explorador principal del Hub, y podés usar el <strong>Asistente IA</strong> como capa
            opcional para explicar documentos con citas.
          </span>
          <div className="hub-inline-links">
            <HubLink href="/jutep" onNavigate={onNavigate} className="hub-chip">
              Ir a JUTEP
            </HubLink>
            <HubLink href="/asistente" onNavigate={onNavigate} className="hub-ai-btn">
              Abrir Asistente IA
            </HubLink>
          </div>
        </div>
      </Notice>
    </>
  );
}
