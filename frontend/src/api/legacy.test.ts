import { afterEach, expect, test, vi } from "vitest";
import { ApiError } from "./client";
import {
  fetchCatalogoRecurso,
  fetchConcursoDetail,
  fetchEconomia,
  fetchNormaDetalle,
  fetchNormas,
  fetchOfficialDocView,
  fetchParametros,
  fetchParlamentoResumen,
  fetchPresupuestoResumen,
  fetchSaludPrestadores,
  fetchSemana,
  generarEscrito,
  readOfficialDocText,
  runCalculo,
  searchCatalogo,
  searchNormas,
  searchParlamentoDiputados,
  searchParlamentoPedidos,
  searchParlamentoProyectos,
  searchPresupuesto,
} from "./legacy";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("legacy API client calls expected URLs and surfaces ApiError detail", async () => {
  const fetchMock = vi.fn(async () => ({
    ok: true,
    status: 200,
    json: async () => ({ ok: true }),
  }));
  vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);

  await fetchNormas();
  await searchNormas("alquiler", 10);
  await fetchNormaDetalle("n1", "art");
  await fetchPresupuestoResumen(2027);
  await searchPresupuesto("ASSE", 2027);
  await searchCatalogo("rupe", true, 12);
  await fetchCatalogoRecurso({ resourceId: "r1", q: "x" });
  await fetchCatalogoRecurso({ url: "https://example.org/a.csv" });
  await fetchParlamentoResumen();
  await searchParlamentoProyectos("salud");
  await searchParlamentoPedidos("asse");
  await searchParlamentoDiputados({ q: "ana", partido: "FA" });
  await fetchSemana(true);
  await fetchConcursoDetail("c1");
  await runCalculo({ tipo: "iass", nominal_uyu: 50000 });
  await fetchEconomia(true);
  await fetchParametros("bps");
  await fetchSaludPrestadores(40);
  await generarEscrito({
    tipo: "acceso_informacion",
    organismo_o_empresa: "MSP",
    departamento: "Montevideo",
    nombre_solicitante: "",
    asunto: "Datos",
    hechos: "Hechos",
    solicitud: "Solicitud",
  });
  await fetchOfficialDocView("https://www.impo.com.uy/doc");
  await readOfficialDocText("https://www.gub.uy/doc.pdf", "salario");

  expect(fetchMock).toHaveBeenCalledTimes(21);

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 400,
      json: async () => ({ detail: "Parámetro inválido" }),
    })) as unknown as typeof fetch,
  );
  await expect(fetchNormas()).rejects.toMatchObject({
    status: 400,
    message: "Parámetro inválido",
  });
  await expect(fetchNormas()).rejects.toBeInstanceOf(ApiError);
});
