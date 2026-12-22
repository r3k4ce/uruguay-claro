import { useCallback, useEffect, useState } from "react";
import { fetchServicios } from "../../api/legacy";
import type { OfficialDocRequest } from "../../components/OfficialDocModal";
import { showToast } from "../../lib/assistantStorage";
import { fmtUyuExact, safeUrl } from "../../lib/format";

interface ClimaResponse {
  error?: string;
  activo?: boolean;
  titulo?: string;
  fecha_actualizacion?: string;
  texto?: string;
  url_pdf?: string;
  url_fuente?: string;
}

interface TarifasResponse {
  ute?: {
    vigencia?: string;
    simple?: { cargo_fijo?: number; cargo_potencia_kw?: number; tramo1_precio?: number };
    doble_horario?: { cargo_fijo?: number; fuera_punta_precio?: number; punta_precio?: number };
  };
  sucive?: { anio?: string | number; cuotas?: Array<{ cuota?: string; nombre?: string; fecha?: string; vencimiento?: string }> };
  combustibles?: { ursea_ppi_consumidor?: Array<{ producto?: string; nombre?: string; precio_ppi_consumidor_uyu?: number }> };
  canales_oficiales?: Array<{ organismo?: string; detalle?: string; url?: string }>;
}

function ClimaBody({
  data,
  onOpenDoc,
}: {
  data: ClimaResponse;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const fuenteHref = safeUrl(data.url_fuente ?? "https://www.inumet.gub.uy/");
  const pdfHref = safeUrl(data.url_pdf);
  return (
    <>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">
          {data.activo ? "Advertencia meteorológica vigente" : "Sin advertencias activas"}
        </span>
        <span className="calc-summary-value">{data.titulo ?? "INUMET"}</span>
        <span className="calc-summary-sub">
          {data.fecha_actualizacion ?? "Consultado en tiempo real desde inumet.gub.uy"}
        </span>
      </div>
      <p className="surface-muted" style={{ margin: "10px 0 0", lineHeight: 1.55 }}>
        {data.texto ?? ""}
      </p>
      <div className="parl-item-links" style={{ marginTop: 10 }}>
        {data.url_pdf ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={() =>
              onOpenDoc({
                url: data.url_pdf ?? "",
                title: data.titulo ?? "Boletín INUMET",
                kicker: "INUMET",
                scope: "all",
              })
            }
          >
            Leer boletín acá
          </button>
        ) : null}
        <a href={fuenteHref} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
          INUMET ↗
        </a>
        {pdfHref !== "#" ? (
          <a href={pdfHref} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
            PDF ↗
          </a>
        ) : null}
      </div>
    </>
  );
}

export function ClimaPanel({ onOpenDoc }: { onOpenDoc: (req: OfficialDocRequest) => void }) {
  const [data, setData] = useState<ClimaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback((notify: boolean): void => {
    setLoading(true);
    setError("");
    fetchServicios<ClimaResponse>({ categoria: "clima" })
      .then((res) => {
        if (res.error) {
          setError(res.error);
          return;
        }
        setData(res);
        if (notify) {
          showToast("Estado del clima actualizado");
        }
      })
      .catch(() => setError("No se pudo consultar INUMET en este momento."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        load(false);
      }
    });
    return () => {
      active = false;
    };
  }, [load]);

  return (
    <div className="surface-card parl-panel">
      <div className="surface-top-row">
        <div>
          <h2 className="surface-title">Advertencias meteorológicas (INUMET)</h2>
          <p className="surface-muted">
            Estado oficial publicado en tiempo real por el Instituto Uruguayo de Meteorología.
          </p>
        </div>
        <button type="button" className="btn-outline-modern" onClick={() => load(true)}>
          Actualizar
        </button>
      </div>
      {loading ? (
        <div className="skeleton skeleton-card" />
      ) : error ? (
        <p className="surface-muted" style={{ margin: 0 }}>
          {error}
        </p>
      ) : data ? (
        <ClimaBody data={data} onOpenDoc={onOpenDoc} />
      ) : null}
    </div>
  );
}

function fmtValOrDash(val: number | undefined): string {
  return val !== undefined ? String(val) : "—";
}

function fmtCargoFijo(val: number | undefined): string {
  return val !== undefined ? `${fmtUyuExact(val)} fijo` : "— fijo";
}

function UteStatCard({ label, fijo, sub }: { label: string; fijo: number | undefined; sub: string }) {
  return (
    <div className="calc-stat-card">
      <span className="calc-stat-lbl">{label}</span>
      <span className="calc-stat-val">{fmtCargoFijo(fijo)}</span>
      <span className="calc-stat-sub">{sub}</span>
    </div>
  );
}

function uteSimpleCard(ute: TarifasResponse["ute"]): { label: string; fijo: number | undefined; sub: string } {
  const simple = ute?.simple;
  const vigencia = ute?.vigencia ?? "2026";
  return {
    label: `UTE Residencial Simple (${vigencia})`,
    fijo: simple?.cargo_fijo,
    sub: `Potencia: ${fmtValOrDash(simple?.cargo_potencia_kw)} $/kW · Energía desde ${fmtValOrDash(simple?.tramo1_precio)} $/kWh`,
  };
}

function uteDhCard(ute: TarifasResponse["ute"]): { label: string; fijo: number | undefined; sub: string } {
  const dh = ute?.doble_horario;
  return {
    label: "UTE Doble Horario",
    fijo: dh?.cargo_fijo,
    sub: `Fuera de punta: ${fmtValOrDash(dh?.fuera_punta_precio)} · Punta: ${fmtValOrDash(dh?.punta_precio)} $/kWh`,
  };
}

function UteCards({ ute }: { ute: TarifasResponse["ute"] }) {
  const s = uteSimpleCard(ute);
  const d = uteDhCard(ute);
  return (
    <div className="calc-result-grid">
      <UteStatCard label={s.label} fijo={s.fijo} sub={s.sub} />
      <UteStatCard label={d.label} fijo={d.fijo} sub={d.sub} />
    </div>
  );
}

function TarifasPills({
  title,
  items,
}: {
  title: string;
  items: string[];
}) {
  if (items.length === 0) {
    return null;
  }
  return (
    <div style={{ marginTop: 12 }}>
      <h3 className="surface-title" style={{ fontSize: 14.5, margin: "0 0 8px" }}>
        {title}
      </h3>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        {items.map((txt, idx) => (
          <span key={idx} className="mono-pill">
            {txt}
          </span>
        ))}
      </div>
    </div>
  );
}

function formatCuotas(cuotas: NonNullable<TarifasResponse["sucive"]>["cuotas"]): string[] {
  return (cuotas ?? []).map(
    (c) => `${c.cuota ?? c.nombre ?? "Cuota"}: ${c.fecha ?? c.vencimiento ?? ""}`,
  );
}

function formatCombustibles(
  items: NonNullable<TarifasResponse["combustibles"]>["ursea_ppi_consumidor"],
): string[] {
  return (items ?? []).slice(0, 6).map((c) => {
    const precio =
      c.precio_ppi_consumidor_uyu !== undefined ? fmtUyuExact(c.precio_ppi_consumidor_uyu) : "—";
    return `${c.producto ?? c.nombre ?? ""}: ${precio}`;
  });
}

function extractTarifasMeta(data: TarifasResponse | null) {
  return {
    canales: data?.canales_oficiales ?? [],
    suciveAnio: data?.sucive?.anio ?? "2026",
    cuotasItems: formatCuotas(data?.sucive?.cuotas),
    combItems: formatCombustibles(data?.combustibles?.ursea_ppi_consumidor),
  };
}

function TarifasBody({ data }: { data: TarifasResponse | null }) {
  const { canales, suciveAnio, cuotasItems, combItems } = extractTarifasMeta(data);
  return (
    <>
      <UteCards ute={data?.ute} />
      <TarifasPills title={`Calendario SUCIVE ${suciveAnio}`} items={cuotasItems} />
      <TarifasPills title="Combustibles (referencia URSEA)" items={combItems} />
      <div className="parl-list" style={{ marginTop: 12 }}>
        {canales.map((ch, idx) => (
          <article key={idx} className="parl-item">
            <div className="parl-item-title">{ch.organismo}</div>
            <div className="parl-item-meta">{ch.detalle}</div>
            <div className="parl-item-links">
              <a
                href={safeUrl(ch.url)}
                target="_blank"
                rel="noopener noreferrer"
                className="link-quiet-ext"
              >
                Sitio oficial ↗
              </a>
            </div>
          </article>
        ))}
      </div>
    </>
  );
}

export function TarifasPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [data, setData] = useState<TarifasResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchServicios<TarifasResponse>({ categoria: "tarifas" })
      .then((res) => {
        if (active) {
          setData(res);
        }
      })
      .catch(() => {
        if (active) {
          setError("No se pudieron cargar las tarifas públicas en este momento.");
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="surface-card parl-panel">
      <div className="surface-top-row">
        <div>
          <h2 className="surface-title">Tarifas UTE 2026 y calendario SUCIVE</h2>
          <p className="surface-muted">
            Pliego oficial residencial, vencimientos de patente y canales oficiales de servicios
            públicos.
          </p>
        </div>
        <button
          type="button"
          className="btn-outline-modern"
          onClick={() => onNavigate("/calculadoras?tab=hogar")}
        >
          Simular mi factura UTE →
        </button>
      </div>
      {loading ? (
        <>
          <div className="skeleton skeleton-card" />
          <div className="skeleton skeleton-card" />
        </>
      ) : error ? (
        <p className="surface-muted" style={{ margin: 0 }}>
          {error}
        </p>
      ) : (
        <TarifasBody data={data} />
      )}
    </div>
  );
}
