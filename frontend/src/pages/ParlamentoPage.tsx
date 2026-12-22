import { useCallback, useEffect, useState } from "react";
import {
  fetchParlamentoResumen,
  searchParlamentoDiputados,
  searchParlamentoPedidos,
  searchParlamentoProyectos,
  type ParlDiputadoItem,
  type ParlamentoResumenResponse,
  type ParlPedidoItem,
  type ParlProyectoItem,
} from "../api/legacy";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { fmtInt, fmtUyuExact, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

function PedidoCard({
  item,
  onOpenDoc,
  onNavigate,
}: {
  item: ParlPedidoItem;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const oficioHref = safeUrl(item.url_oficio);
  const contestHref = safeUrl(item.url_contestacion);
  return (
    <article className="parl-item">
      <div className="parl-item-meta">
        {item.organismo || "Organismo"} · {item.fecha || ""} · {item.estado || "En trámite"}
      </div>
      <div className="parl-item-title">{item.tema || ""}</div>
      <div className="parl-item-meta">{item.autores || ""}</div>
      <div className="parl-item-links">
        {item.url_oficio ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={() =>
              onOpenDoc({
                url: item.url_oficio ?? "",
                title: `Oficio: ${item.tema || ""}`,
                kicker: "Parlamento",
                scope: "parlamento",
              })
            }
          >
            Leer oficio
          </button>
        ) : null}
        {item.url_contestacion ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={() =>
              onOpenDoc({
                url: item.url_contestacion ?? "",
                title: `Contestación: ${item.tema || ""}`,
                kicker: "Parlamento",
                scope: "parlamento",
              })
            }
          >
            Leer contestación
          </button>
        ) : null}
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Resumí en lenguaje claro este pedido de informes al ${item.organismo ?? ""} (${item.fecha ?? ""}) de ${item.autores ?? ""}: "${item.tema ?? ""}".`,
                "parlamento",
              ),
            )
          }
        >
          Explicar →
        </button>
        {oficioHref !== "#" ? (
          <a href={oficioHref} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
            Oficio ↗
          </a>
        ) : null}
        {contestHref !== "#" ? (
          <a
            href={contestHref}
            target="_blank"
            rel="noopener noreferrer"
            className="link-quiet-ext"
          >
            Contestación ↗
          </a>
        ) : null}
      </div>
    </article>
  );
}

function ProyectoCard({
  item,
  onOpenDoc,
  onNavigate,
}: {
  item: ParlProyectoItem;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const href = safeUrl(item.url);
  return (
    <article className="parl-item">
      <div className="parl-item-meta">
        {item.tipo_proyecto || "Proyecto"} · Asunto N° {item.asunto_nro || "S/N"} ·{" "}
        {item.fecha_ingreso || ""}
      </div>
      <div className="parl-item-title">{item.titulo || ""}</div>
      <div className="parl-item-meta">
        {item.cuerpo || ""}
        {item.ultima_actuacion ? ` · ${item.ultima_actuacion}` : ""}
      </div>
      <div className="parl-item-links">
        {item.url ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={() =>
              onOpenDoc({
                url: item.url ?? "",
                title: item.titulo || `Asunto ${item.asunto_nro ?? ""}`,
                kicker: "Parlamento",
                scope: "parlamento",
              })
            }
          >
            Leer ficha acá
          </button>
        ) : null}
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Explicame de qué trata el proyecto parlamentario Asunto N° ${item.asunto_nro ?? ""} ("${item.titulo ?? ""}") y cuál es su estado actual.`,
                "parlamento",
              ),
            )
          }
        >
          Explicar →
        </button>
        {href !== "#" ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
            Original ↗
          </a>
        ) : null}
      </div>
    </article>
  );
}

export function ParlamentoPage({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [resumen, setResumen] = useState<ParlamentoResumenResponse | null>(null);
  const [proyQ, setProyQ] = useState("");
  const [proyectos, setProyectos] = useState<ParlProyectoItem[]>([]);
  const [proyLoading, setProyLoading] = useState(true);

  const [pedQ, setPedQ] = useState("");
  const [pedidos, setPedidos] = useState<ParlPedidoItem[]>([]);
  const [pedMeta, setPedMeta] = useState("Solicitudes de Diputados con documentos oficiales.");

  const [dipQ, setDipQ] = useState("");
  const [partido, setPartido] = useState("");
  const [diputados, setDiputados] = useState<ParlDiputadoItem[]>([]);

  const loadProyectos = useCallback((q: string): void => {
    setProyLoading(true);
    searchParlamentoProyectos(q, 8)
      .then((res) => setProyectos(res.proyectos))
      .catch(() => setProyectos([]))
      .finally(() => setProyLoading(false));
  }, []);

  const loadPedidos = useCallback((q: string): void => {
    searchParlamentoPedidos(q, 12)
      .then((res) => {
        setPedidos(res.items);
        setPedMeta(
          `${fmtInt(res.total_coincidentes)} pedidos encontrados · ${fmtInt(res.contestados)} contestados.`,
        );
      })
      .catch(() => setPedidos([]));
  }, []);

  const loadDiputados = useCallback((q: string, p: string): void => {
    searchParlamentoDiputados({ q, partido: p, limit: 40 })
      .then((res) => setDiputados(res.items))
      .catch(() => setDiputados([]));
  }, []);

  useEffect(() => {
    let active = true;
    fetchParlamentoResumen()
      .then((res) => {
        if (!active) {
          return;
        }
        setResumen(res);
        setPedidos(res.pedidos_recientes);
        setPedMeta(
          `${fmtInt(res.pedidos_total)} pedidos · ${fmtInt(res.pedidos_contestados)} contestados.`,
        );
      })
      .catch(() => {});
    void Promise.resolve().then(() => {
      if (active) {
        loadProyectos("salud");
        loadDiputados("", "");
      }
    });
    return () => {
      active = false;
    };
  }, [loadDiputados, loadProyectos]);

  const parties = [
    { partido: "", label: "Todos" },
    ...(resumen?.por_partido ?? []).slice(0, 8).map((p) => ({
      partido: p.partido,
      label: `${p.partido} (${p.cantidad})`,
    })),
  ];

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Parlamento</h1>
          <p className="explorer-subtitle">
            Proyectos de ley, remuneraciones legislativas, pedidos de informes y representantes de
            la Legislatura 50.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "¿Qué pasa con los pedidos de informes sin respuesta y la censura parlamentaria en Uruguay?",
                  "parlamento",
                ),
              )
            }
          >
            Pedidos sin respuesta y censura →
          </button>
          <a
            href="https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/proyectos-ingresados"
            target="_blank"
            rel="noopener noreferrer"
            className="btn-outline-modern"
          >
            Ir al portal ↗
          </a>
        </div>
      </header>

      <div className="surface-card parl-panel">
        <div className="surface-top-row">
          <div>
            <h2 className="surface-title">Remuneraciones del Poder Legislativo</h2>
            <p className="surface-muted">
              Montos mensuales nominales en $U (básico y gastos de representación).
            </p>
          </div>
          <button
            type="button"
            className="btn-text-accent"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "Explicame cuánto gana un senador y un diputado en Uruguay y cómo se compone el sueldo.",
                  "parlamento",
                ),
              )
            }
          >
            Explicar sueldos →
          </button>
        </div>
        <div className="parl-salary-strip">
          {resumen ? (
            resumen.remuneraciones_politicas.slice(0, 4).map((it) => (
              <div key={`${it.cargo}-${it.camara}`} className="parl-salary-card">
                <div className="parl-salary-role">
                  {it.cargo} ({fmtInt(it.ocupados)}) ·{" "}
                  {it.camara.includes("Senad") ? "Senado" : "Diputados"}
                </div>
                <div className="parl-salary-total">{fmtUyuExact(it.total_nominal)}</div>
                <div className="parl-salary-sub">
                  Básico {fmtUyuExact(it.sueldo_basico)} + Rep.{" "}
                  {fmtUyuExact(it.gastos_representacion)}
                </div>
              </div>
            ))
          ) : (
            <>
              <div className="skeleton skeleton-card" />
              <div className="skeleton skeleton-card" />
            </>
          )}
        </div>
      </div>

      <div className="parl-grid">
        <div className="surface-card parl-panel">
          <div className="surface-top-row">
            <div>
              <h2 className="surface-title">Proyectos ingresados</h2>
              <p className="surface-muted">Consulta directa a la actividad reciente del Parlamento.</p>
            </div>
            <span className="mono-pill">Actualizado</span>
          </div>
          <form
            className="inline-bar"
            onSubmit={(e) => {
              e.preventDefault();
              loadProyectos(proyQ.trim());
            }}
          >
            <input
              type="search"
              className="input-modern"
              placeholder="Ej.: salud, educación, vivienda…"
              value={proyQ}
              onChange={(e) => setProyQ(e.target.value)}
            />
            <button type="submit" className="btn-primary-modern">
              Buscar
            </button>
          </form>
          <div className="parl-list">
            {proyLoading ? (
              <div className="skeleton skeleton-card" />
            ) : proyectos.length === 0 ? (
              <p className="surface-muted">Sin proyectos recientes para &quot;{proyQ}&quot;.</p>
            ) : (
              proyectos.map((p, idx) => (
                <ProyectoCard
                  key={`${p.asunto_nro}-${idx}`}
                  item={p}
                  onOpenDoc={onOpenDoc}
                  onNavigate={onNavigate}
                />
              ))
            )}
          </div>
        </div>

        <div className="surface-card parl-panel">
          <div className="surface-top-row">
            <div>
              <h2 className="surface-title">Pedidos de informes</h2>
              <p className="surface-muted">{pedMeta}</p>
            </div>
            <span className="mono-pill">Oficial</span>
          </div>
          <form
            className="inline-bar"
            onSubmit={(e) => {
              e.preventDefault();
              loadPedidos(pedQ.trim());
            }}
          >
            <input
              type="search"
              className="input-modern"
              placeholder="Ej.: licencias, ASSE, MSP, UTE…"
              value={pedQ}
              onChange={(e) => setPedQ(e.target.value)}
            />
            <button type="submit" className="btn-primary-modern">
              Buscar
            </button>
          </form>
          <div className="parl-list">
            {pedidos.length === 0 ? (
              <p className="surface-muted">Sin pedidos de informes para esa búsqueda.</p>
            ) : (
              pedidos.map((p, idx) => (
                <PedidoCard
                  key={`${p.url_oficio ?? p.tema}-${idx}`}
                  item={p}
                  onOpenDoc={onOpenDoc}
                  onNavigate={onNavigate}
                />
              ))
            )}
          </div>
        </div>
      </div>

      <div className="surface-card parl-panel">
        <div className="surface-top-row">
          <div>
            <h2 className="surface-title">Nómina de Diputados (Legislatura 50)</h2>
            <p className="surface-muted">Filtrá por nombre, partido político o departamento.</p>
          </div>
          <span className="mono-pill">
            {resumen ? `${fmtInt(resumen.comisiones_vigentes)} comisiones` : "Comisiones"}
          </span>
        </div>
        <div className="parl-party-chips">
          {parties.map((p) => (
            <button
              key={p.partido || "all"}
              type="button"
              className={`parl-chip${partido === p.partido ? " is-active" : ""}`}
              onClick={() => {
                setPartido(p.partido);
                loadDiputados(dipQ.trim(), p.partido);
              }}
            >
              {p.label}
            </button>
          ))}
        </div>
        <form
          className="inline-bar"
          onSubmit={(e) => {
            e.preventDefault();
            loadDiputados(dipQ.trim(), partido);
          }}
        >
          <input
            type="search"
            className="input-modern"
            placeholder="Ej.: Montevideo, Canelones, Frente Amplio…"
            value={dipQ}
            onChange={(e) => setDipQ(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern">
            Filtrar
          </button>
        </form>
        <div className="parl-dip-grid">
          {diputados.length === 0 ? (
            <p className="surface-muted">Sin coincidencias.</p>
          ) : (
            diputados.map((d, idx) => (
              <div key={`${d.nombre}-${idx}`} className="parl-dip-card">
                <div className="parl-dip-name">{d.nombre}</div>
                <div className="parl-dip-meta">
                  {d.partido || ""} · {d.departamento || ""}
                  {d.hoja_votacion ? ` · Lista ${d.hoja_votacion}` : ""}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </>
  );
}
