"""FTS5 index rebuilders for Uruguay Claro Hub tables."""

from __future__ import annotations

import sqlite3


def rebuild_compras_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``compras_fts`` from ``compras_estatales``."""
    conn.execute("DROP TABLE IF EXISTS compras_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE compras_fts USING fts5(
            organismo,
            unidad_compradora,
            tipo_compra,
            titulo,
            proveedor,
            rut_proveedor,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO compras_fts(
            rowid, organismo, unidad_compradora, tipo_compra, titulo, proveedor, rut_proveedor
        )
        SELECT id, COALESCE(organismo, ''), COALESCE(unidad_compradora, ''),
               COALESCE(tipo_compra, ''), COALESCE(titulo, ''),
               COALESCE(proveedor, ''), COALESCE(rut_proveedor, '')
        FROM compras_estatales
        """
    )
    conn.commit()


def rebuild_articulos_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``articulos_fts`` from ``articulos`` joined with ``normas``."""
    conn.execute("INSERT INTO articulos_fts(articulos_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO articulos_fts(
            rowid, norma_id, nro_articulo, titulos_articulo,
            titulo_articulo, texto_articulo, nombre_norma, nro_norma
        )
        SELECT
            a.id, a.norma_id, a.nro_articulo, a.titulos_articulo,
            a.titulo_articulo, a.texto_articulo, n.nombre_norma, n.nro_norma
        FROM articulos a
        JOIN normas n ON n.id = a.norma_id;
        """
    )
    conn.commit()


def index_single_norma_fts(conn: sqlite3.Connection, norma_id: str) -> None:
    """Refresh FTS after updating one norma (contentless FTS5 requires full rebuild)."""
    _ = norma_id
    rebuild_articulos_fts(conn)


def rebuild_datasets_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``datasets_fts`` from ``datasets_catalogo``."""
    conn.execute("INSERT INTO datasets_fts(datasets_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO datasets_fts(rowid, dataset_id, title, organization, notes, groups)
        SELECT rowid, id, title, COALESCE(organization, ''), COALESCE(notes, ''),
               COALESCE(groups, '')
        FROM datasets_catalogo;
        """
    )
    conn.commit()


def rebuild_tramites_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``tramites_fts`` from ``tramites_estado``."""
    conn.execute("INSERT INTO tramites_fts(tramites_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO tramites_fts(
            rowid, tramite_id, nombre, institucion, que_es, requisitos, como_se_hace
        )
        SELECT rowid, id, nombre, COALESCE(institucion, ''), COALESCE(que_es, ''),
               COALESCE(requisitos, ''), COALESCE(como_se_hace, '')
        FROM tramites_estado;
        """
    )
    conn.commit()


def rebuild_pedidos_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``parlamento_pedidos_fts`` from ``parlamento_pedidos``."""
    conn.execute("INSERT INTO parlamento_pedidos_fts(parlamento_pedidos_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO parlamento_pedidos_fts(rowid, organismo, autores, tema, estado)
        SELECT id, COALESCE(organismo, ''), COALESCE(autores, ''), COALESCE(tema, ''),
               COALESCE(estado, '')
        FROM parlamento_pedidos;
        """
    )
    conn.commit()


def rebuild_jutep_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``jutep_declaraciones_fts`` from ``jutep_declaraciones``."""
    conn.execute(
        "INSERT INTO jutep_declaraciones_fts(jutep_declaraciones_fts) VALUES('delete-all');"
    )
    conn.execute(
        """
        INSERT INTO jutep_declaraciones_fts(
            rowid, nombre, cargo, organismo, categoria, titulo_pagina
        )
        SELECT id, COALESCE(nombre, ''), COALESCE(cargo, ''), COALESCE(organismo, ''),
               COALESCE(categoria, ''), COALESCE(titulo_pagina, '')
        FROM jutep_declaraciones
        """
    )
    conn.commit()


def rebuild_proyectos_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``parlamento_proyectos_fts`` from ``parlamento_proyectos``."""
    conn.execute("DROP TABLE IF EXISTS parlamento_proyectos_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE parlamento_proyectos_fts USING fts5(
            asunto UNINDEXED,
            carpetas,
            titulo,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO parlamento_proyectos_fts(rowid, asunto, carpetas, titulo)
        SELECT id, COALESCE(asunto, ''), COALESCE(carpetas, ''), COALESCE(titulo, '')
        FROM parlamento_proyectos
        """
    )
    conn.commit()


def rebuild_entity_search_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``entity_search_fts`` from ``entities`` plus concatenated aliases."""
    conn.execute("DROP TABLE IF EXISTS entity_search_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE entity_search_fts USING fts5(
            entity_id UNINDEXED,
            entity_type UNINDEXED,
            canonical_name,
            short_name,
            aliases,
            canonical_key,
            subtitle,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO entity_search_fts(
            rowid, entity_id, entity_type, canonical_name, short_name,
            aliases, canonical_key, subtitle
        )
        SELECT
            e.rowid,
            e.entity_id,
            e.entity_type,
            COALESCE(e.canonical_name, ''),
            COALESCE(e.short_name, ''),
            COALESCE((
                SELECT GROUP_CONCAT(a.alias_raw, ' ')
                FROM entity_aliases a
                WHERE a.entity_id = e.entity_id
            ), ''),
            COALESCE(e.canonical_key, ''),
            COALESCE(e.subtitle, '')
        FROM entities e
        """
    )
    conn.commit()


def rebuild_rupe_fts(conn: sqlite3.Connection) -> None:
    """Rebuild ``rupe_fts`` excluding any C.I. identifier for Ley 18.331 privacy."""
    conn.execute("DROP TABLE IF EXISTS rupe_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE rupe_fts USING fts5(
            id_raw UNINDEXED,
            rut_12,
            denominacion,
            departamento,
            estado,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO rupe_fts(rowid, id_raw, rut_12, denominacion, departamento, estado)
        SELECT
            rowid,
            id_raw,
            COALESCE(rut_12, ''),
            COALESCE(denominacion, ''),
            COALESCE(departamento, ''),
            COALESCE(estado, '')
        FROM rupe_proveedores
        """
    )
    conn.commit()
