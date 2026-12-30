"""Tests de rutas y navegación de la aplicación Flask.

Ejecutar con:  py -m pytest -q
"""

from __future__ import annotations

from app import app


def test_get_ayuda_devuelve_200_y_enlace_ayuda_antes_de_exportar_csv():
    app.config.update(TESTING=True)
    cliente = app.test_client()

    respuesta = cliente.get("/ayuda")
    html = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Ayuda" in html
    assert 'href="/ayuda"' in html
    assert 'href="/api/export.csv"' in html
    # El enlace del menú debe quedar entre Historial y Exportar CSV.
    assert html.index('href="/#historial"') < html.index('href="/ayuda"')
    assert html.index('href="/ayuda"') < html.index('href="/api/export.csv"')
