"""FastAPI application factory and uvicorn entrypoint for Uruguay Claro."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from uruguay_claro_backend.api.chat import router as chat_router
from uruguay_claro_backend.api.health import router as health_router
from uruguay_claro_backend.api.hub import router as hub_router
from uruguay_claro_backend.api.legacy_data import router as legacy_data_router
from uruguay_claro_backend.api.legacy_live import router as legacy_live_router
from uruguay_claro_backend.api.misc import router as misc_router
from uruguay_claro_backend.config import get_frontend_dist_dir, load_project_env

load_project_env()

_SPA_PATHS: tuple[str, ...] = (
    "/",
    "/organismos",
    "/organismo/{slug}",
    "/proveedores",
    "/proveedor/{rut}",
    "/personas",
    "/persona/{slug}",
    "/jutep",
    "/herramientas",
    "/asistente",
    "/semana",
    "/calculadoras",
    "/escritos",
    "/leyes",
    "/digesto",
    "/presupuesto",
    "/parlamento",
    "/salarios",
    "/consumidor",
    "/control",
    "/jurisprudencia",
    "/servicios",
    "/catalogo",
    "/fuentes",
)


_PUBLIC_FILES: tuple[str, ...] = (
    "/favicon.svg",
    "/logo.svg",
    "/logo.png",
    "/manifest.json",
)


def create_app(frontend_dist: Path | None = None) -> FastAPI:
    """Create and configure the FastAPI application serving API routes and ``frontend/dist``."""
    dist_dir = frontend_dist if frontend_dist is not None else get_frontend_dist_dir()
    application = FastAPI(
        title="Uruguay Claro",
        description="Hub determinista de datos públicos del Estado uruguayo.",
        version="4.0.0",
    )
    application.include_router(health_router)
    application.include_router(hub_router)
    application.include_router(legacy_data_router)
    application.include_router(legacy_live_router)
    application.include_router(chat_router)
    application.include_router(misc_router)

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    def _serve_spa() -> FileResponse:
        index_path = dist_dir / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=404, detail="Frontend build no encontrado.")
        return FileResponse(str(index_path))

    for route_path in _SPA_PATHS:
        application.add_api_route(route_path, _serve_spa, methods=["GET"], include_in_schema=False)

    for public_path in _PUBLIC_FILES:
        file_name = public_path.lstrip("/")

        def _make_public_handler(name: str) -> Callable[[], FileResponse]:
            def _serve_public() -> FileResponse:
                target = dist_dir / name
                if not target.is_file():
                    raise HTTPException(status_code=404, detail="Recurso no encontrado.")
                return FileResponse(str(target))

            return _serve_public

        application.add_api_route(
            public_path,
            _make_public_handler(file_name),
            methods=["GET"],
            include_in_schema=False,
        )

    return application


app = create_app()


def main() -> None:
    """CLI entrypoint for ``uruguay-claro-backend``."""
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("uruguay_claro_backend.main:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
