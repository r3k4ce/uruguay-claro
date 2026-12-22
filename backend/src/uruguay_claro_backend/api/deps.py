"""Shared FastAPI dependencies for SQLite connections and Hub filter dataclasses."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, Field

from uruguay_claro_backend.core.db import get_conn
from uruguay_claro_backend.hub.queries import (
    JutepSearchFilters,
    OrganismoListFilters,
    PersonaListFilters,
    ProveedorListFilters,
)


class _OrganismoParams(BaseModel):
    clasificacion: str = ""
    q: str = ""
    include_ues: bool = False
    sort: str = "compras"
    limit: int = Field(default=50, ge=1, le=150)
    offset: int = Field(default=0, ge=0)


class _ProveedorParams(BaseModel):
    q: str = ""
    departamento: str = ""
    estado: str = ""
    moneda: str = "UYU"
    anio: int | None = None
    sort: str = "monto"
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class _PersonaParams(BaseModel):
    partido: str = ""
    departamento: str = ""
    camara: str = ""
    q: str = ""
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class _JutepParams(BaseModel):
    tab: str = "declaraciones"
    q: str = Field(default="", max_length=160)
    anio: str = ""
    tipo: str = ""
    limit: int = Field(default=40, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


def get_db_conn() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection configured with ``READONLY_DB`` semantics and close it."""
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()


def organismo_filters(
    params: Annotated[_OrganismoParams, Query()],
) -> OrganismoListFilters:
    """Build ``OrganismoListFilters`` from HTTP query parameters."""
    return OrganismoListFilters(
        clasificacion=params.clasificacion,
        q=params.q,
        include_ues=params.include_ues,
        sort=params.sort,
        limit=params.limit,
        offset=params.offset,
    )


def proveedor_filters(
    params: Annotated[_ProveedorParams, Query()],
) -> ProveedorListFilters:
    """Build ``ProveedorListFilters`` from HTTP query parameters."""
    return ProveedorListFilters(
        q=params.q,
        departamento=params.departamento,
        estado=params.estado,
        moneda=params.moneda,
        anio=params.anio,
        sort=params.sort,
        limit=params.limit,
        offset=params.offset,
    )


def persona_filters(
    params: Annotated[_PersonaParams, Query()],
) -> PersonaListFilters:
    """Build ``PersonaListFilters`` from HTTP query parameters."""
    return PersonaListFilters(
        partido=params.partido,
        departamento=params.departamento,
        camara=params.camara,
        q=params.q,
        limit=params.limit,
        offset=params.offset,
    )


def jutep_filters(
    params: Annotated[_JutepParams, Query()],
) -> JutepSearchFilters:
    """Build ``JutepSearchFilters`` from HTTP query parameters."""
    return JutepSearchFilters(
        tab=params.tab,
        q=params.q,
        anio=params.anio,
        tipo=params.tipo,
        limit=params.limit,
        offset=params.offset,
    )
