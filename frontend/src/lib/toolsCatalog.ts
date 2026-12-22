import type { ToolRouteName } from "../router";

export type ToolCategoryId = "actualidad" | "leyes_estado" | "economia_servicios";

export interface ToolCategoryMeta {
  id: ToolCategoryId;
  title: string;
  description: string;
}

export interface ToolCatalogItem {
  routeName: ToolRouteName;
  href: string;
  title: string;
  shortTitle: string;
  shortSub: string;
  subtitle: string;
  category: ToolCategoryId;
  sourceNote: string;
}

export const TOOL_CATEGORIES: ReadonlyArray<ToolCategoryMeta> = [
  {
    id: "actualidad",
    title: "Actualidad y Trámites",
    description: "Resumen semanal, simuladores deterministas y borradores de escritos oficiales.",
  },
  {
    id: "leyes_estado",
    title: "Leyes y Estado",
    description: "Normativa IMPO, presupuesto nacional, actividad parlamentaria, control y sentencias.",
  },
  {
    id: "economia_servicios",
    title: "Economía y Servicios",
    description: "Salarios MTSS, precios minoristas, servicios públicos, datos abiertos y frescura.",
  },
];

export const TOOLS_CATALOG: ReadonlyArray<ToolCatalogItem> = [
  {
    routeName: "semana",
    href: "/semana",
    title: "Esta semana en Uruguay",
    shortTitle: "Esta semana",
    shortSub: "Resumen reciente",
    subtitle: "Leyes promulgadas, Diario Oficial, compras, pedidos, concursos y temas seguidos.",
    category: "actualidad",
    sourceNote: "Fuentes: Parlamento, IMPO, ARCE, Uruguay Concursa, BCU e INE.",
  },
  {
    routeName: "calculadoras",
    href: "/calculadoras",
    title: "Calculadoras Uruguay",
    shortTitle: "Calculadoras",
    shortSub: "Sueldo, impuestos, laboral",
    subtitle: "Impuestos, sueldo líquido/IASS, días hábiles, laboral, UTE, alquiler, jubilación y mutualistas.",
    category: "actualidad",
    sourceNote: "Fuentes: parámetros oficiales BPS, DGI, URSEA, INE, SUCIVE y MSP.",
  },
  {
    routeName: "leyes",
    href: "/leyes",
    title: "Leyes y normas IMPO",
    shortTitle: "Leyes",
    shortSub: "Códigos y normas indexadas",
    subtitle: "Buscador híbrido sobre códigos y leyes indexadas localmente con lector por artículo.",
    category: "leyes_estado",
    sourceNote: "Fuente: IMPO (índice local SQLite).",
  },
  {
    routeName: "presupuesto",
    href: "/presupuesto",
    title: "Presupuesto 2025–2029",
    shortTitle: "Presupuesto",
    shortSub: "Explorador por inciso y objeto",
    subtitle: "Totales proyectados por año, áreas, organismos, tipos de gasto, recursos y puestos públicos.",
    category: "leyes_estado",
    sourceNote: "Fuente: Presupuesto Nacional (presupuestonacional.gub.uy).",
  },
  {
    routeName: "parlamento",
    href: "/parlamento",
    title: "Parlamento",
    shortTitle: "Parlamento",
    shortSub: "Diarios, comisiones y pedidos",
    subtitle: "Resumen legislativo, proyectos ingresados en vivo, pedidos de informes y diputados.",
    category: "leyes_estado",
    sourceNote: "Fuente: Parlamento del Uruguay.",
  },
  {
    routeName: "digesto",
    href: "/digesto",
    title: "Digesto IMPO en vivo",
    shortTitle: "Digesto IMPO en vivo",
    shortSub: "Leyes, decretos y vigencia",
    subtitle: "Consulta directa de normas vigentes, decretos y documentos oficiales en PDF o vista limpia.",
    category: "leyes_estado",
    sourceNote: "Fuente: IMPO en vivo y proxy oficial de documentos.",
  },
  {
    routeName: "salarios",
    href: "/salarios",
    title: "Consejos de Salarios y Concursos",
    shortTitle: "Consejos de Salarios",
    shortSub: "24 grupos del MTSS",
    subtitle: "Grupos y laudos del MTSS junto con llamados laborales abiertos en Uruguay Concursa.",
    category: "economia_servicios",
    sourceNote: "Fuentes: MTSS y ONSC / Uruguay Concursa.",
  },
  {
    routeName: "consumidor",
    href: "/consumidor",
    title: "Precios y Consumidor",
    shortTitle: "Precios y Consumidor",
    shortSub: "SIPC 2026 y alertas MEF",
    subtitle: "Sistema de Información de Precios al Consumidor (SIPC), alertas MEF y comercios registrados.",
    category: "economia_servicios",
    sourceNote: "Fuente: Defensa del Consumidor (MEF / SIPC).",
  },
  {
    routeName: "control",
    href: "/control",
    title: "TCR, UAIP y RUPE",
    shortTitle: "TCR y UAIP",
    shortSub: "Control y acceso público",
    subtitle: "Resoluciones del Tribunal de Cuentas, acceso a la información pública y proveedores RUPE.",
    category: "leyes_estado",
    sourceNote: "Fuentes: TCR, UAIP y ARCE/RUPE (con protección Ley 18.331).",
  },
  {
    routeName: "jurisprudencia",
    href: "/jurisprudencia",
    title: "Jurisprudencia BJN",
    shortTitle: "Jurisprudencia",
    shortSub: "Sentencias del Poder Judicial",
    subtitle: "Búsqueda de sentencias del Poder Judicial por palabra clave y sede.",
    category: "leyes_estado",
    sourceNote: "Fuente: Base de Jurisprudencia Nacional (Poder Judicial).",
  },
  {
    routeName: "escritos",
    href: "/escritos",
    title: "Escritos y reclamos",
    shortTitle: "Escritos y reclamos",
    shortSub: "Borradores listos para presentar",
    subtitle: "Borradores listos para copiar o descargar: acceso a la información, consumo, laboral y reguladores.",
    category: "actualidad",
    sourceNote: "Fuentes: plantillas deterministas basadas en Ley 18.381, Ley 17.250 y normativa aplicable.",
  },
  {
    routeName: "servicios",
    href: "/servicios",
    title: "Servicios y País",
    shortTitle: "Servicios y País",
    shortSub: "Clima, UTE, salud, ANEP, RUPE",
    subtitle: "Clima INUMET, tarifas UTE y SUCIVE, cobertura salud PIAS/FTM, centros ANEP, seguridad MI y RUPE.",
    category: "economia_servicios",
    sourceNote: "Fuentes: INUMET, UTE, SUCIVE, MSP, ANEP, MI y RUPE.",
  },
  {
    routeName: "catalogo",
    href: "/catalogo",
    title: "Datos abiertos CKAN",
    shortTitle: "Datos abiertos",
    shortSub: "Publicaciones oficiales",
    subtitle: "Búsqueda en el Catálogo Nacional de Datos Abiertos y explorador tabular de recursos.",
    category: "economia_servicios",
    sourceNote: "Fuente: catalogodatos.gub.uy (CKAN).",
  },
  {
    routeName: "fuentes",
    href: "/fuentes",
    title: "Fuentes al día",
    shortTitle: "Fuentes al día",
    shortSub: "Estado de actualización",
    subtitle: "Estado de frescura, cadencia y conteos de fuentes sincronizadas y conectores en vivo.",
    category: "economia_servicios",
    sourceNote: "Fuente: metadatos internos de sincronización de Uruguay Claro.",
  },
];

export function getToolByRouteName(name: ToolRouteName): ToolCatalogItem {
  const match = TOOLS_CATALOG.find((item) => item.routeName === name);
  if (match) {
    return match;
  }
  return TOOLS_CATALOG[0] as ToolCatalogItem;
}
