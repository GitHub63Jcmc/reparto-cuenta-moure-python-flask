"""Acceso a MySQL/MariaDB con PyMySQL: pool de conexiones y consultas parametrizadas.

Todas las funciones públicas traducen cualquier fallo de MySQL a
:class:`ErrorBaseDatos`, que contiene un mensaje claro en español listo para
mostrar en la interfaz (nunca se filtra un 500 crudo al usuario).

No se usa ORM: SQL explícito con marcadores ``%s`` (nunca se concatenan
valores del usuario en la consulta).
"""

from __future__ import annotations

import queue
from collections import defaultdict
from contextlib import contextmanager
from typing import Iterator

import pymysql
from pymysql.cursors import DictCursor

from config import Config
from services.reparto import ResultadoReparto

# Códigos de error de MySQL/MariaDB que sabemos explicar al usuario
_CODIGOS_CONEXION = {2002, 2003, 2005, 2006, 2013}
_CODIGOS_ESQUEMA = {1054, 1146}


class ErrorBaseDatos(Exception):
    """Fallo de MySQL/MariaDB con un mensaje comprensible para la UI."""

    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


def _traducir_error(exc: BaseException) -> ErrorBaseDatos:
    """Convierte una excepción de PyMySQL/OS en un ``ErrorBaseDatos`` amable."""
    codigo = None
    if exc.args and isinstance(exc.args[0], int):
        codigo = exc.args[0]
    detalle = str(exc)
    destino = f"{Config.DB_HOST}:{Config.DB_PORT}"

    if codigo in _CODIGOS_CONEXION or isinstance(exc, OSError):
        mensaje = (
            f"No se puede conectar con MySQL/MariaDB en {destino}. "
            "Comprueba que el servicio esté arrancado (en XAMPP, MySQL en el "
            f"puerto {Config.DB_PORT}) y que DB_HOST y DB_PORT de tu archivo "
            ".env son correctos."
        )
    elif codigo == 1045:
        mensaje = (
            f"MySQL rechaza al usuario «{Config.DB_USER}». "
            "Revisa DB_USER y DB_PASSWORD en tu archivo .env."
        )
    elif codigo == 1044:
        mensaje = (
            f"El usuario «{Config.DB_USER}» no tiene permisos sobre la base de "
            f"datos «{Config.DB_NAME}». Revisa los privilegios en phpMyAdmin."
        )
    elif codigo == 1049:
        mensaje = (
            f"La base de datos «{Config.DB_NAME}» no existe. "
            "Impórtala desde phpMyAdmin (pestaña «Importar» → schema.sql) o "
            "por consola con: mysql -h 127.0.0.1 -P "
            f"{Config.DB_PORT} -u {Config.DB_USER} < schema.sql"
        )
    elif codigo in _CODIGOS_ESQUEMA:
        mensaje = (
            f"El esquema de la base de datos «{Config.DB_NAME}» no está "
            "actualizado o falta una tabla. Importa schema.sql desde "
            "phpMyAdmin para crear las tablas «cenas» y «desglose_cenas»."
        )
    else:
        sufijo = f" (código {codigo})" if codigo is not None else ""
        mensaje = f"Error inesperado de MySQL/MariaDB{sufijo}. Inténtalo de nuevo en unos segundos."
    return ErrorBaseDatos(mensaje, detalle)


class _PoolConexiones:
    """Pool sencillo y seguro para hilos basado en ``queue.LifoQueue``.

    Cada conexión se entrega a un único hilo cada vez. Si una conexión falla
    o queda en mal estado se cierra y se descarta; se creará otra al vuelo.
    """

    def __init__(self, tamano: int):
        self._tamano = max(1, tamano)
        self._huecos = queue.LifoQueue(maxsize=self._tamano)

    def _nueva(self) -> pymysql.connections.Connection:
        try:
            return pymysql.connect(
                host=Config.DB_HOST,
                port=Config.DB_PORT,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.DB_NAME,
                charset="utf8mb4",
                cursorclass=DictCursor,
                autocommit=False,
                connect_timeout=Config.DB_CONNECT_TIMEOUT,
                read_timeout=Config.DB_READ_TIMEOUT,
                write_timeout=Config.DB_READ_TIMEOUT,
            )
        except (pymysql.err.MySQLError, OSError) as exc:
            raise _traducir_error(exc) from exc

    def obtener(self) -> pymysql.connections.Connection:
        while True:
            try:
                conexion = self._huecos.get_nowait()
            except queue.Empty:
                return self._nueva()
            try:
                conexion.ping(reconnect=True)
                return conexion
            except Exception:
                self._cerrar(conexion)

    def devolver(self, conexion: pymysql.connections.Connection) -> None:
        try:
            if conexion.open:
                self._huecos.put_nowait(conexion)
                return
        except queue.Full:
            pass
        self._cerrar(conexion)

    @staticmethod
    def _cerrar(conexion: pymysql.connections.Connection) -> None:
        try:
            conexion.close()
        except Exception:
            pass


_pool = _PoolConexiones(Config.DB_POOL_SIZE)


@contextmanager
def conexion(commit: bool = False) -> Iterator[pymysql.connections.Connection]:
    """Cede una conexión del pool.

    Con ``commit=True`` confirma la transacción al salir; en cualquier otro
    caso (o si hay una excepción) hace rollback. Las conexiones que han
    fallado se cierran en lugar de devolverse al pool.
    """
    conn = _pool.obtener()
    try:
        yield conn
        if commit:
            conn.commit()
        else:
            conn.rollback()
    except ErrorBaseDatos:
        _pool._cerrar(conn)
        conn = None  # type: ignore[assignment]
        raise
    except (pymysql.err.MySQLError, OSError) as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        _pool._cerrar(conn)
        conn = None  # type: ignore[assignment]
        raise _traducir_error(exc) from exc
    except BaseException:
        try:
            conn.rollback()
        except Exception:
            pass
        _pool._cerrar(conn)
        conn = None  # type: ignore[assignment]
        raise
    finally:
        if conn is not None:
            _pool.devolver(conn)


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def _adjuntar_desglose(conn, cenas: list[dict]) -> None:
    """Carga en una sola consulta el desglose de todas las cenas indicadas."""
    if not cenas:
        return
    ids = [c["id"] for c in cenas]
    marcadores = ", ".join(["%s"] * len(ids))  # solo %s, nunca datos del usuario
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, cena_id, concepto, importe_bebedores, "
            "importe_no_bebedores, diferencia_redondeo "
            "FROM desglose_cenas "
            f"WHERE cena_id IN ({marcadores}) "
            "ORDER BY cena_id ASC, id ASC",
            ids,
        )
        filas = cur.fetchall()
    por_cena: dict[int, list[dict]] = defaultdict(list)
    for fila in filas:
        por_cena[fila["cena_id"]].append(fila)
    for cena in cenas:
        cena["desglose"] = por_cena.get(cena["id"], [])


def listar_cenas(limite: int = 50) -> list[dict]:
    """Devuelve las últimas cenas guardadas (más recientes primero) con su desglose."""
    limite = max(1, int(limite))
    with conexion() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, titulo, total_cuenta, precio_vino, num_comensales, "
                "num_no_bebedores, modo_calculo, notas, creado_en "
                "FROM cenas "
                "ORDER BY creado_en DESC, id DESC "
                "LIMIT %s",
                (limite,),
            )
            cenas = list(cur.fetchall())
        _adjuntar_desglose(conn, cenas)
    return cenas


def obtener_cena(cena_id: int) -> dict | None:
    """Devuelve una cena con su desglose o ``None`` si no existe."""
    with conexion() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, titulo, total_cuenta, precio_vino, num_comensales, "
                "num_no_bebedores, modo_calculo, notas, creado_en "
                "FROM cenas WHERE id = %s",
                (int(cena_id),),
            )
            cena = cur.fetchone()
        if cena is None:
            return None
        _adjuntar_desglose(conn, [cena])
    return cena


def crear_cena(*, titulo: str, resultado: ResultadoReparto, notas: str | None = None) -> int:
    """Guarda una cena y su desglose en una única transacción.

    Devuelve el ``id`` de la cena creada. Si algo falla no se guarda nada.
    """
    with conexion(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO cenas "
                "(titulo, total_cuenta, precio_vino, num_comensales, "
                "num_no_bebedores, modo_calculo, notas) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    titulo,
                    resultado.total_cuenta,
                    resultado.precio_vino,
                    resultado.num_comensales,
                    resultado.num_no_bebedores,
                    resultado.modo,
                    notas,
                ),
            )
            cena_id = int(cur.lastrowid)
            cur.executemany(
                "INSERT INTO desglose_cenas "
                "(cena_id, concepto, importe_bebedores, importe_no_bebedores, "
                "diferencia_redondeo) "
                "VALUES (%s, %s, %s, %s, %s)",
                [
                    (
                        cena_id,
                        linea.concepto,
                        linea.importe_bebedores,
                        linea.importe_no_bebedores,
                        linea.diferencia_redondeo,
                    )
                    for linea in resultado.lineas
                ],
            )
    return cena_id


def eliminar_cena(cena_id: int) -> bool:
    """Elimina una cena (su desglose cae por ``ON DELETE CASCADE``).

    Devuelve ``True`` si existía y se ha borrado, ``False`` si no existía.
    """
    with conexion(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM cenas WHERE id = %s", (int(cena_id),))
            return cur.rowcount > 0
