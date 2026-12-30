"""Aplicación Flask: reparto de cuenta (ejercicio «Moure · Versión 2»).

Rutas
-----
GET  /                          Formulario precargado, comparativa e historial.
GET  /ayuda                     Guía de uso de la aplicación.
POST /calcular                  Calcula el reparto y, opcionalmente, lo guarda.
POST /cenas/<id>/eliminar       Borra una cena del historial.
GET  /api/export.csv            Descarga el historial en CSV (UTF-8 con BOM, «;»).
GET  /?ver=<id>                 Recupera una cena guardada y muestra su desglose.

Los fallos de MySQL/MariaDB nunca producen un 500 crudo: se capturan como
``ErrorBaseDatos`` y se muestran como un aviso claro en la interfaz.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal
from typing import Any

from flask import Flask, Response, flash, redirect, render_template, request, url_for

from config import Config
from db import ErrorBaseDatos, crear_cena, eliminar_cena, listar_cenas, obtener_cena
from services.reparto import (
    MODO_CORREGIDO,
    MODO_MOURE_V1,
    MODO_POR_DEFECTO,
    MAX_NOTAS,
    MAX_TITULO,
    ErrorReparto,
    ResultadoReparto,
    calcular_reparto,
    etiqueta_modo,
    formatear_euros,
    formatear_numero,
    formatear_rango,
)

app = Flask(__name__)
app.config.from_object(Config)


# ---------------------------------------------------------------------------
# Datos de la interfaz
# ---------------------------------------------------------------------------
FORM_DEFECTO: dict[str, str] = {
    "titulo": "",
    "total_cuenta": "80",
    "precio_vino": "20",
    "num_comensales": "6",
    "num_no_bebedores": "2",
    "modo_calculo": MODO_CORREGIDO,
    "notas": "",
}

# Botones de casos límite: un clic rellena el formulario y lo envía.
CASOS_LIMITE: list[dict[str, str]] = [
    {
        "etiqueta": "Cena estándar",
        "detalle": "6 comensales · 2 sin vino · 80 € · vino 20 €",
        "titulo": "Cena estándar",
        "total": "80",
        "vino": "20",
        "comensales": "6",
        "no_bebedores": "2",
        "modo": MODO_CORREGIDO,
        "grupo": "valido",
    },
    {
        "etiqueta": "Todos beben vino",
        "detalle": "4 comensales · 0 sin vino · 100 € · vino 20 €",
        "titulo": "Todos beben vino",
        "total": "100",
        "vino": "20",
        "comensales": "4",
        "no_bebedores": "0",
        "modo": MODO_CORREGIDO,
        "grupo": "valido",
    },
    {
        "etiqueta": "Sin vino en la mesa",
        "detalle": "5 comensales · 2 sin vino · 100 € · vino 0 €",
        "titulo": "Sin vino en la mesa",
        "total": "100",
        "vino": "0",
        "comensales": "5",
        "no_bebedores": "2",
        "modo": MODO_CORREGIDO,
        "grupo": "valido",
    },
    {
        "etiqueta": "Todo es vino",
        "detalle": "4 comensales · 2 sin vino · 40 € · vino 40 €",
        "titulo": "Todo es vino",
        "total": "40",
        "vino": "40",
        "comensales": "4",
        "no_bebedores": "2",
        "modo": MODO_CORREGIDO,
        "grupo": "valido",
    },
    {
        "etiqueta": "Un solo bebedor",
        "detalle": "10 comensales · 9 sin vino · 100 € · vino 30 €",
        "titulo": "Un solo bebedor",
        "total": "100",
        "vino": "30",
        "comensales": "10",
        "no_bebedores": "9",
        "modo": MODO_CORREGIDO,
        "grupo": "valido",
    },
    {
        "etiqueta": "Céntimos rebeldes",
        "detalle": "3 comensales · 1 sin vino · 50 € · vino 10 €",
        "titulo": "Céntimos rebeldes",
        "total": "50",
        "vino": "10",
        "comensales": "3",
        "no_bebedores": "1",
        "modo": MODO_CORREGIDO,
        "grupo": "valido",
    },
    {
        "etiqueta": "Moure V1 ajustado",
        "detalle": "6 comensales · 2 sin vino · 80 € · vino 20 €",
        "titulo": "Ajustado V1",
        "total": "80",
        "vino": "20",
        "comensales": "6",
        "no_bebedores": "2",
        "modo": MODO_MOURE_V1,
        "grupo": "valido",
    },
    {
        "etiqueta": "0 comensales",
        "detalle": "Error: no hay a quién repartir",
        "titulo": "Prueba: 0 comensales",
        "total": "80",
        "vino": "20",
        "comensales": "0",
        "no_bebedores": "0",
        "modo": MODO_CORREGIDO,
        "grupo": "error",
    },
    {
        "etiqueta": "0 bebedores",
        "detalle": "Error: 5 comensales, 5 sin vino",
        "titulo": "Prueba: 0 bebedores",
        "total": "80",
        "vino": "20",
        "comensales": "5",
        "no_bebedores": "5",
        "modo": MODO_CORREGIDO,
        "grupo": "error",
    },
    {
        "etiqueta": "No bebedores > comensales",
        "detalle": "Error: 4 comensales, 6 sin vino",
        "titulo": "Prueba: no bebedores > comensales",
        "total": "80",
        "vino": "20",
        "comensales": "4",
        "no_bebedores": "6",
        "modo": MODO_CORREGIDO,
        "grupo": "error",
    },
    {
        "etiqueta": "Vino > cuenta",
        "detalle": "Error: cuenta 50 €, vino 70 €",
        "titulo": "Prueba: vino > cuenta",
        "total": "50",
        "vino": "70",
        "comensales": "6",
        "no_bebedores": "2",
        "modo": MODO_CORREGIDO,
        "grupo": "error",
    },
    {
        "etiqueta": "Importe negativo",
        "detalle": "Error: cuenta −10 €",
        "titulo": "Prueba: importe negativo",
        "total": "-10",
        "vino": "0",
        "comensales": "6",
        "no_bebedores": "2",
        "modo": MODO_CORREGIDO,
        "grupo": "error",
    },
]


# ---------------------------------------------------------------------------
# Filtros Jinja
# ---------------------------------------------------------------------------
@app.template_filter("euros")
def filtro_euros(valor) -> str:
    return formatear_euros(valor)


@app.template_filter("euros_signo")
def filtro_euros_signo(valor) -> str:
    return formatear_euros(valor, con_signo=True)


@app.template_filter("numero")
def filtro_numero(valor) -> str:
    return formatear_numero(valor)


@app.template_filter("rango")
def filtro_rango(valores) -> str:
    return formatear_rango(valores)


@app.template_filter("modo")
def filtro_modo(valor) -> str:
    return etiqueta_modo(valor)


@app.template_filter("fecha")
def filtro_fecha(valor, formato: str = "%d/%m/%Y %H:%M") -> str:
    if valor is None:
        return "—"
    if isinstance(valor, datetime):
        return valor.strftime(formato)
    return str(valor)


@app.context_processor
def inyectar_config() -> dict[str, Any]:
    return {"config": Config}


# ---------------------------------------------------------------------------
# Utilidades internas
# ---------------------------------------------------------------------------
def _leer_formulario(form) -> dict[str, str]:
    """Extrae y normaliza los campos de texto del formulario."""
    return {
        "titulo": (form.get("titulo") or "").strip(),
        "total_cuenta": (form.get("total_cuenta") or "").strip(),
        "precio_vino": (form.get("precio_vino") or "").strip(),
        "num_comensales": (form.get("num_comensales") or "").strip(),
        "num_no_bebedores": (form.get("num_no_bebedores") or "").strip(),
        "modo_calculo": (form.get("modo_calculo") or MODO_POR_DEFECTO).strip(),
        "notas": (form.get("notas") or "").strip(),
    }


def _formulario_desde_cena(cena: dict) -> dict[str, str]:
    """Convierte una cena de la BD en valores para el formulario."""
    return {
        "titulo": cena["titulo"] or "",
        "total_cuenta": formatear_numero(cena["total_cuenta"]),
        "precio_vino": formatear_numero(cena["precio_vino"]),
        "num_comensales": str(cena["num_comensales"]),
        "num_no_bebedores": str(cena["num_no_bebedores"]),
        "modo_calculo": cena["modo_calculo"],
        "notas": cena["notas"] or "",
    }


def _calcular_desde_formulario(form: dict[str, str]) -> ResultadoReparto:
    return calcular_reparto(
        form["total_cuenta"],
        form["precio_vino"],
        form["num_comensales"],
        form["num_no_bebedores"],
        form["modo_calculo"],
    )


def _comparativa(
    total_cuenta, precio_vino, num_comensales, num_no_bebedores
) -> dict[str, ResultadoReparto] | None:
    """Calcula los dos modos con los mismos datos; ``None`` si no son válidos."""
    try:
        return {
            "v1": calcular_reparto(
                total_cuenta, precio_vino, num_comensales, num_no_bebedores, MODO_MOURE_V1
            ),
            "corregido": calcular_reparto(
                total_cuenta, precio_vino, num_comensales, num_no_bebedores, MODO_CORREGIDO
            ),
        }
    except ErrorReparto:
        return None


def _comparativa_desde_formulario(form: dict[str, str]) -> dict[str, ResultadoReparto] | None:
    return _comparativa(
        form["total_cuenta"],
        form["precio_vino"],
        form["num_comensales"],
        form["num_no_bebedores"],
    )


def _cargar_historial() -> tuple[list[dict], ErrorBaseDatos | None]:
    """Devuelve (cenas, aviso_db). Nunca lanza: si MySQL falla, devuelve el aviso."""
    try:
        cenas = listar_cenas(limite=Config.HISTORIAL_MAX)
    except ErrorBaseDatos as exc:
        return [], exc
    for cena in cenas:
        cena["num_bebedores"] = max(
            0, int(cena["num_comensales"]) - int(cena["num_no_bebedores"])
        )
        try:
            cena["resultado"] = calcular_reparto(
                cena["total_cuenta"],
                cena["precio_vino"],
                cena["num_comensales"],
                cena["num_no_bebedores"],
                cena["modo_calculo"],
            )
        except ErrorReparto:
            # Fila editada a mano en phpMyAdmin con datos incoherentes
            cena["resultado"] = None
    return cenas, None


def _render_index(
    form: dict[str, str] | None = None,
    *,
    resultado: ResultadoReparto | None = None,
    errores: list[str] | None = None,
    comparativa: dict[str, ResultadoReparto] | None = None,
    cenas: list[dict] | None = None,
    aviso_db: ErrorBaseDatos | None = None,
    cena_cargada: dict | None = None,
    guardar_marcado: bool = False,
    estado: int = 200,
):
    """Renderiza la página principal.

    Si no se pasan ``cenas`` ni ``aviso_db``, carga el historial (y su aviso).
    """
    if cenas is None and aviso_db is None:
        cenas, aviso_db = _cargar_historial()
    html = render_template(
        "index.html",
        form=form or dict(FORM_DEFECTO),
        resultado=resultado,
        errores=errores or [],
        comparativa=comparativa,
        cenas=cenas or [],
        aviso_db=aviso_db,
        cena_cargada=cena_cargada,
        guardar_marcado=guardar_marcado,
        casos=CASOS_LIMITE,
    )
    return html, estado


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    form = dict(FORM_DEFECTO)
    resultado: ResultadoReparto | None = None
    errores: list[str] = []
    comparativa: dict[str, ResultadoReparto] | None = None
    cena_cargada: dict | None = None

    cenas, aviso_db = _cargar_historial()

    ver = request.args.get("ver", type=int)
    if ver is not None:
        cena = None
        try:
            cena = obtener_cena(ver)
        except ErrorBaseDatos as exc:
            aviso_db = aviso_db or exc
        if cena is None:
            if aviso_db is None:
                flash(f"La cena nº {ver} no existe o ya se ha eliminado.", "warning")
            else:
                flash(f"No se ha podido cargar la cena nº {ver}.", "warning")
        else:
            cena_cargada = cena
            form = _formulario_desde_cena(cena)
            try:
                resultado = _calcular_desde_formulario(form)
                comparativa = _comparativa_desde_formulario(form)
            except ErrorReparto as exc:
                errores = [
                    f"La cena guardada nº {ver} tiene datos que hoy no son válidos: "
                    + " ".join(exc.errores)
                ]

    if resultado is None and not errores:
        comparativa = _comparativa_desde_formulario(form)

    return _render_index(
        form,
        resultado=resultado,
        errores=errores,
        comparativa=comparativa,
        cenas=cenas,
        aviso_db=aviso_db,
        cena_cargada=cena_cargada,
    )


@app.get("/ayuda")
def ayuda():
    return render_template("ayuda.html")


@app.post("/calcular")
def calcular():
    form = _leer_formulario(request.form)
    guardar = request.form.get("guardar") in {"1", "on", "true", "si", "sí"}

    cenas, aviso_db = _cargar_historial()
    resultado: ResultadoReparto | None = None
    comparativa: dict[str, ResultadoReparto] | None = None
    errores: list[str] = []

    try:
        resultado = _calcular_desde_formulario(form)
    except ErrorReparto as exc:
        errores = list(exc.errores)

    if resultado is not None:
        comparativa = _comparativa_desde_formulario(form)

        if guardar:
            titulo = form["titulo"] or "Cena sin título"
            notas = form["notas"] or None
            if len(titulo) > MAX_TITULO:
                errores.append(
                    f"El título de la cena no puede superar {MAX_TITULO} caracteres "
                    f"(tiene {len(titulo)})."
                )
            if len(form["notas"]) > MAX_NOTAS:
                errores.append(
                    f"Las notas no pueden superar {MAX_NOTAS} caracteres "
                    f"(tienen {len(form['notas'])})."
                )
            if not errores:
                try:
                    cena_id = crear_cena(titulo=titulo, resultado=resultado, notas=notas)
                except ErrorBaseDatos as exc:
                    aviso_db = aviso_db or exc
                    flash(
                        "El reparto se ha calculado, pero no se ha podido guardar en el "
                        "historial porque la base de datos no está disponible.",
                        "warning",
                    )
                else:
                    flash(f"Cena nº {cena_id} guardada en el historial.", "success")
                    return redirect(url_for("index", ver=cena_id) + "#resultado")

    estado = 400 if errores else 200
    return _render_index(
        form,
        resultado=resultado,
        errores=errores,
        comparativa=comparativa,
        cenas=cenas,
        aviso_db=aviso_db,
        guardar_marcado=guardar,
        estado=estado,
    )


@app.post("/cenas/<int:cena_id>/eliminar")
def eliminar(cena_id: int):
    try:
        borrada = eliminar_cena(cena_id)
    except ErrorBaseDatos as exc:
        flash(
            "No se ha podido eliminar la cena porque la base de datos no está "
            f"disponible. {exc.mensaje}",
            "error",
        )
    else:
        if borrada:
            flash(f"Cena nº {cena_id} eliminada del historial.", "success")
        else:
            flash(
                f"La cena nº {cena_id} no existe; puede que ya se hubiera eliminado.",
                "warning",
            )
    return redirect(url_for("index") + "#historial")


def _csv_numero(valor: Decimal) -> str:
    """Número para CSV en formato español (coma decimal, sin separador de miles)."""
    return f"{valor:.2f}".replace(".", ",")


@app.get("/api/export.csv")
def exportar_csv():
    try:
        cenas = listar_cenas(limite=Config.HISTORIAL_MAX)
    except ErrorBaseDatos as exc:
        # Sin 500: se muestra la página con el aviso claro de base de datos.
        html, estado = _render_index(
            dict(FORM_DEFECTO), aviso_db=exc, cenas=[], estado=503
        )
        return html, estado

    salida = io.StringIO()
    salida.write("\ufeff")  # BOM para que Excel reconozca UTF-8
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(
        [
            "id",
            "titulo",
            "creado_en",
            "modo_calculo",
            "total_cuenta",
            "precio_vino",
            "num_comensales",
            "num_bebedores",
            "num_no_bebedores",
            "comida_por_persona",
            "vino_por_bebedor",
            "pago_bebedor",
            "pago_no_bebedor",
            "total_repartido",
            "descuadre",
            "notas",
        ]
    )
    for cena in cenas:
        creado = cena["creado_en"]
        fecha_txt = creado.strftime("%d/%m/%Y %H:%M") if isinstance(creado, datetime) else ""
        try:
            r = calcular_reparto(
                cena["total_cuenta"],
                cena["precio_vino"],
                cena["num_comensales"],
                cena["num_no_bebedores"],
                cena["modo_calculo"],
            )
        except ErrorReparto:
            r = None
        if r is None:
            calculo = ["", "", "", "", "", "", "", "", ""]
        else:
            calculo = [
                r.num_comensales,
                r.num_bebedores,
                r.num_no_bebedores,
                _csv_numero(r.comida_por_persona),
                _csv_numero(r.vino_por_bebedor),
                _csv_numero(r.pago_bebedor),
                _csv_numero(r.pago_no_bebedor),
                _csv_numero(r.total_repartido),
                _csv_numero(r.descuadre),
            ]
        escritor.writerow(
            [
                cena["id"],
                cena["titulo"],
                fecha_txt,
                cena["modo_calculo"],
                _csv_numero(cena["total_cuenta"]),
                _csv_numero(cena["precio_vino"]),
                *calculo,
                cena["notas"] or "",
            ]
        )

    nombre = f"historial_reparto_cuenta_{datetime.now():%Y%m%d_%H%M%S}.csv"
    respuesta = Response(
        salida.getvalue().encode("utf-8"),
        content_type="text/csv; charset=utf-8",
    )
    respuesta.headers["Content-Disposition"] = f'attachment; filename="{nombre}"'
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


# ---------------------------------------------------------------------------
# Errores HTTP
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def error_404(_error):
    return (
        render_template(
            "error.html",
            codigo=404,
            titulo="Página no encontrada",
            mensaje="La dirección que buscas no existe. Puede que el enlace esté mal o que la cena se haya eliminado.",
        ),
        404,
    )


@app.errorhandler(405)
def error_405(_error):
    return (
        render_template(
            "error.html",
            codigo=405,
            titulo="Método no permitido",
            mensaje="Esa dirección solo admite otro tipo de petición (por ejemplo, el formulario debe enviarse con POST).",
        ),
        405,
    )


@app.errorhandler(500)
def error_500(_error):
    return (
        render_template(
            "error.html",
            codigo=500,
            titulo="Error interno",
            mensaje="Algo no ha ido como esperábamos. Vuelve a intentarlo; si el problema continúa, revisa la consola donde se ejecuta Flask.",
        ),
        500,
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=Config.PORT, debug=Config.DEBUG)
