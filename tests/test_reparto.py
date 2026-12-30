"""Tests de la lógica de reparto (servicios/reparto.py).

Ejecutar con:  py -m pytest -q
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import pytest

from services.reparto import (
    CENTIMO,
    CERO,
    MODO_CORREGIDO,
    MODO_MOURE_V1,
    ErrorReparto,
    calcular_reparto,
    etiqueta_modo,
    formatear_euros,
    formatear_numero,
    formatear_rango,
)

D = Decimal


# ---------------------------------------------------------------------------
# Caso por defecto del ejercicio: 6 comensales, 2 no bebedores, 80 €, vino 20 €
# ---------------------------------------------------------------------------
class TestCasoPorDefecto:
    def test_corregido_reparte_comida_entre_todos_y_vino_solo_entre_bebedores(self):
        r = calcular_reparto("80", "20", 6, 2, MODO_CORREGIDO)

        assert r.modo == MODO_CORREGIDO
        assert r.num_bebedores == 4
        assert r.num_no_bebedores == 2
        assert r.comida_por_persona == D("10.00")
        assert r.vino_por_bebedor == D("5.00")
        assert r.pago_bebedor == D("15.00")
        assert r.pago_no_bebedor == D("10.00")
        assert r.total_repartido == D("80.00")
        assert r.descuadre == D("0.00")
        assert r.cuadra is True

    def test_corregido_desglose_individual_cuadra(self):
        r = calcular_reparto("80", "20", 6, 2, MODO_CORREGIDO)

        assert len(r.personas) == 6
        for persona in r.personas[:4]:
            assert persona.bebe_vino is True
            assert persona.importe == D("15.00")
            assert persona.comida == D("10.00")
            assert persona.vino == D("5.00")
            assert persona.ajuste == CERO
        for persona in r.personas[4:]:
            assert persona.bebe_vino is False
            assert persona.importe == D("10.00")
            assert persona.comida == D("10.00")
            assert persona.vino == CERO
        assert sum(p.importe for p in r.personas) == D("80.00")

    def test_corregido_lineas_de_desglose(self):
        r = calcular_reparto("80", "20", 6, 2, MODO_CORREGIDO)

        assert [linea.concepto for linea in r.lineas] == [
            "Comida (reparto entre todos)",
            "Vino (solo entre bebedores)",
        ]
        comida, vino = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("40.00"), D("20.00"))
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("20.00"), D("0.00"))
        assert comida.diferencia_redondeo == CERO
        assert vino.diferencia_redondeo == CERO

    def test_moure_v1_resta_el_vino_y_reparte_comida_y_vino_por_separado(self):
        """V1 = (total − vino)/comensales para todos + vino/bebedores a los bebedores."""
        r = calcular_reparto("80", "20", 6, 2, MODO_MOURE_V1)

        comida = (D("60") / D(6)).quantize(CENTIMO, rounding=ROUND_HALF_UP)  # 10.00
        vino_bebedor = (D("20") / D(4)).quantize(CENTIMO, rounding=ROUND_HALF_UP)  # 5.00
        assert comida == D("10.00")
        assert r.comida_por_persona == comida
        assert r.vino_por_bebedor == vino_bebedor
        assert r.pago_bebedor == D("15.00")
        assert r.pago_no_bebedor == D("10.00")

        assert [p.importe for p in r.personas] == [
            D("15.00"), D("15.00"), D("15.00"), D("15.00"), D("10.00"), D("10.00"),
        ]
        assert [p.comida for p in r.personas] == [D("10.00")] * 6
        assert [p.vino for p in r.personas] == [D("5.00")] * 4 + [CERO, CERO]
        assert all(p.ajuste == CERO for p in r.personas)
        assert r.total_repartido == D("80.00")
        assert r.descuadre == CERO
        assert r.cuadra is True

        # Con divisiones exactas, V1 coincide con el modo corregido en los pagos
        corregido = calcular_reparto("80", "20", 6, 2, MODO_CORREGIDO)
        assert [p.importe for p in r.personas] == [p.importe for p in corregido.personas]
        assert r.total_repartido == corregido.total_repartido

    def test_moure_v1_lineas_de_desglose(self):
        r = calcular_reparto("80", "20", 6, 2, MODO_MOURE_V1)

        assert [linea.concepto for linea in r.lineas] == [
            "Comida sin vino (reparto borrador V1)",
            "Vino (solo bebedores, borrador V1)",
        ]
        comida, vino = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("40.00"), D("20.00"))
        assert comida.diferencia_redondeo == CERO
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("20.00"), D("0.00"))
        assert vino.diferencia_redondeo == CERO
        assert sum(l.total for l in r.lineas) == r.total_repartido == D("80.00")
        assert sum(l.diferencia_redondeo for l in r.lineas) == r.descuadre == CERO

    def test_modo_por_defecto_es_corregido(self):
        r = calcular_reparto("80", "20", 6, 2)
        assert r.modo == MODO_CORREGIDO
        assert r.cuadra is True

    def test_etiquetas_y_resumenes(self):
        r = calcular_reparto("80", "20", 6, 2, MODO_CORREGIDO)
        assert r.etiqueta_modo == "Corregido"
        assert r.personas[0].etiqueta == "Persona 1 (vino)"
        assert r.personas[4].etiqueta == "Persona 5 (sin vino)"
        assert r.resumen_bebedores == "15,00 €"
        assert r.resumen_no_bebedores == "10,00 €"

        v1 = calcular_reparto("80", "20", 6, 2, MODO_MOURE_V1)
        assert v1.etiqueta_modo == "Moure V1 (borrador)"
        assert etiqueta_modo(MODO_MOURE_V1) == "Moure V1 (borrador)"


# ---------------------------------------------------------------------------
# Redondeo en V1: cada cuota se redondea por separado con ROUND_HALF_UP, sin
# reparto de céntimos residuales, así que el descuadre puede ser ≠ 0
# ---------------------------------------------------------------------------
class TestMoureV1Redondeo:
    def test_moure_v1_redondeo_a_la_baja_da_descuadre_negativo(self):
        # 50 €, vino 10 €, 3 comensales, 1 sin vino:
        # comida = 40 / 3 = 13,333... -> 13,33 (HALF_UP); 3 × 13,33 = 39,99 (−0,01)
        # vino   = 10 / 2 = 5,00 exacto
        r = calcular_reparto("50", "10", 3, 1, MODO_MOURE_V1)

        assert r.comida_por_persona == D("13.33")
        assert r.vino_por_bebedor == D("5.00")
        assert r.pago_bebedor == D("18.33")
        assert r.pago_no_bebedor == D("13.33")
        assert [p.importe for p in r.personas] == [D("18.33"), D("18.33"), D("13.33")]
        assert r.total_repartido == D("49.99")
        assert r.descuadre == D("-0.01")
        assert r.cuadra is False

        comida, vino = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("26.66"), D("13.33"))
        assert comida.diferencia_redondeo == D("-0.01")
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("10.00"), D("0.00"))
        assert vino.diferencia_redondeo == CERO
        assert sum(l.total for l in r.lineas) == r.total_repartido
        assert sum(l.diferencia_redondeo for l in r.lineas) == r.descuadre
        assert r.total_repartido == r.total_cuenta + r.descuadre

    def test_moure_v1_redondeo_half_up_da_descuadre_positivo(self):
        # 10,03 €, vino 10 €, 6 comensales, 2 sin vino:
        # comida = 0,03 / 6 = 0,005 -> 0,01 con ROUND_HALF_UP (half-even daría 0,00)
        # 6 × 0,01 = 0,06 frente a 0,03 de comida real (+0,03)
        r = calcular_reparto("10.03", "10", 6, 2, MODO_MOURE_V1)

        assert r.comida_por_persona == D("0.01")
        assert r.vino_por_bebedor == D("2.50")
        assert r.pago_bebedor == D("2.51")
        assert r.pago_no_bebedor == D("0.01")
        assert [p.importe for p in r.personas] == [
            D("2.51"), D("2.51"), D("2.51"), D("2.51"), D("0.01"), D("0.01"),
        ]
        assert r.total_repartido == D("10.06")
        assert r.descuadre == D("0.03")
        assert r.cuadra is False

        comida, vino = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("0.04"), D("0.02"))
        assert comida.diferencia_redondeo == D("0.03")
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("10.00"), D("0.00"))
        assert vino.diferencia_redondeo == CERO
        assert sum(l.diferencia_redondeo for l in r.lineas) == r.descuadre


# ---------------------------------------------------------------------------
# Invariantes del modo corregido con muchos casos (incluidos céntimos difíciles)
# ---------------------------------------------------------------------------
CASOS_CORREGIDO = [
    ("80", "20", 6, 2),
    ("50", "10", 3, 1),
    ("10", "9.99", 3, 1),
    ("10", "5", 6, 4),
    ("10.03", "5", 6, 4),
    ("100", "30", 10, 9),
    ("100", "0", 5, 2),
    ("40", "40", 4, 2),
    ("99.99", "33.33", 7, 3),
    ("0", "0", 2, 1),
    ("0.30", "0.10", 3, 1),
    ("1234.56", "234.56", 9, 4),
    ("80", "0.01", 6, 2),
    ("10.04", "0.01", 10, 1),
    ("7", "7", 1, 0),
    ("99999999.99", "0.01", 3, 1),
]


@pytest.mark.parametrize("total,vino,comensales,no_bebedores", CASOS_CORREGIDO)
def test_invariantes_corregido(total, vino, comensales, no_bebedores):
    r = calcular_reparto(total, vino, comensales, no_bebedores, MODO_CORREGIDO)
    total_d = r.total_cuenta
    bebedores = comensales - no_bebedores

    # Recuento de personas
    assert len(r.personas) == comensales
    assert sum(1 for p in r.personas if p.bebe_vino) == bebedores
    assert sum(1 for p in r.personas if not p.bebe_vino) == no_bebedores
    assert [p.numero for p in r.personas] == list(range(1, comensales + 1))

    # La suma de los pagos individuales es EXACTAMENTE la cuenta
    assert sum(p.importe for p in r.personas) == total_d
    assert r.total_repartido == total_d
    assert r.descuadre == CERO
    assert r.cuadra is True

    # Las líneas de desglose también cuadran
    assert sum(l.total for l in r.lineas) == total_d
    assert sum(l.diferencia_redondeo for l in r.lineas) == CERO

    # Composición de cada persona: comida (+ vino si bebe), todo a céntimos
    base_bebedor = r.comida_por_persona + r.vino_por_bebedor
    for p in r.personas:
        assert p.importe == p.comida + p.vino
        assert p.importe == p.importe.quantize(CENTIMO)
        assert p.ajuste in (CERO, CENTIMO, CENTIMO * 2)
        base = base_bebedor if p.bebe_vino else r.comida_por_persona
        assert p.importe - base == p.ajuste
        if p.bebe_vino:
            assert p.vino >= r.vino_por_bebedor
            assert p.vino - r.vino_por_bebedor in (CERO, CENTIMO)
        else:
            assert p.vino == CERO
        assert p.comida - r.comida_por_persona in (CERO, CENTIMO)

    # Nadie que beba vino paga menos que quien no bebe
    if bebedores and no_bebedores:
        assert min(p.importe for p in r.personas if p.bebe_vino) >= max(
            p.importe for p in r.personas if not p.bebe_vino
        )

    # Los importes de cada grupo coinciden con los resúmenes
    assert set(r.importes_bebedores) == {p.importe for p in r.personas if p.bebe_vino}
    assert set(r.importes_no_bebedores) == {p.importe for p in r.personas if not p.bebe_vino}


@pytest.mark.parametrize("total,vino,comensales,no_bebedores", CASOS_CORREGIDO)
def test_invariantes_moure_v1(total, vino, comensales, no_bebedores):
    r = calcular_reparto(total, vino, comensales, no_bebedores, MODO_MOURE_V1)
    bebedores = comensales - no_bebedores
    total_d = r.total_cuenta
    comida_total = total_d - r.precio_vino

    comida_persona = (comida_total / D(comensales)).quantize(CENTIMO, rounding=ROUND_HALF_UP)
    vino_bebedor = (r.precio_vino / D(bebedores)).quantize(CENTIMO, rounding=ROUND_HALF_UP)
    assert r.comida_por_persona == comida_persona
    assert r.vino_por_bebedor == vino_bebedor
    assert r.pago_bebedor == comida_persona + vino_bebedor
    assert r.pago_no_bebedor == comida_persona

    # Recuento de personas
    assert len(r.personas) == comensales
    assert sum(1 for p in r.personas if p.bebe_vino) == bebedores
    assert sum(1 for p in r.personas if not p.bebe_vino) == no_bebedores
    assert [p.numero for p in r.personas] == list(range(1, comensales + 1))

    # Composición de cada persona: comida (+ vino solo si bebe), sin ajustes
    for p in r.personas:
        vino_p = vino_bebedor if p.bebe_vino else CERO
        assert p.comida == comida_persona
        assert p.vino == vino_p
        assert p.importe == comida_persona + vino_p
        assert p.importe == p.comida + p.vino
        assert p.ajuste == CERO

    # Invariante contable genérica (el descuadre es solo de redondeo y puede
    # ser positivo, cero o negativo): total_repartido = total + descuadre.
    assert r.total_repartido == sum(p.importe for p in r.personas)
    assert r.total_repartido == total_d + r.descuadre
    assert r.descuadre == r.total_repartido - total_d
    assert r.cuadra is (r.descuadre == CERO)

    # Las líneas de desglose también reflejan el total y el descuadre
    assert sum(l.total for l in r.lineas) == r.total_repartido
    assert sum(l.diferencia_redondeo for l in r.lineas) == r.descuadre
    comida, vino_linea = r.lineas
    assert (comida.importe_bebedores, comida.importe_no_bebedores) == (
        comida_persona * bebedores,
        comida_persona * no_bebedores,
    )
    assert comida.diferencia_redondeo == comida_persona * comensales - comida_total
    assert (vino_linea.importe_bebedores, vino_linea.importe_no_bebedores) == (
        vino_bebedor * bebedores,
        CERO,
    )
    assert vino_linea.diferencia_redondeo == vino_bebedor * bebedores - r.precio_vino


# ---------------------------------------------------------------------------
# Céntimos residuales en el modo corregido
# ---------------------------------------------------------------------------
class TestCentimosResiduales:
    def test_comida_con_un_centimo_sobrante(self):
        # 3 comensales, 1 no bebedor, 50 €, vino 10 € -> comida 40 € / 3 = 13,333...
        r = calcular_reparto("50", "10", 3, 1, MODO_CORREGIDO)

        assert [p.importe for p in r.personas] == [D("18.34"), D("18.33"), D("13.33")]
        assert sum(p.importe for p in r.personas) == D("50.00")
        assert r.cuadra is True
        assert r.comida_por_persona == D("13.33")
        assert r.pago_bebedor == D("18.33")
        assert r.pago_no_bebedor == D("13.33")

        assert len(r.lineas) == 3
        comida, vino, ajuste = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("26.66"), D("13.33"))
        assert comida.diferencia_redondeo == D("-0.01")
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("10.00"), D("0.00"))
        assert vino.diferencia_redondeo == CERO
        assert ajuste.concepto == "Ajuste de céntimos residuales"
        assert (ajuste.importe_bebedores, ajuste.importe_no_bebedores) == (D("0.01"), D("0.00"))
        assert ajuste.diferencia_redondeo == D("0.01")
        assert [p.ajuste for p in r.personas] == [D("0.01"), CERO, CERO]

        assert r.resumen_bebedores == "18,33 € – 18,34 €"
        assert r.resumen_no_bebedores == "13,33 €"

    def test_sobrante_en_comida_y_vino_a_la_vez(self):
        # 10 €, vino 9,99 €, 3 comensales, 1 no bebedor
        # comida = 0,01 / 3 -> base 0,00 + 1 céntimo para la Persona 1
        # vino   = 9,99 / 2 -> base 4,99 + 1 céntimo para la Persona 1
        r = calcular_reparto("10", "9.99", 3, 1, MODO_CORREGIDO)

        assert [p.importe for p in r.personas] == [D("5.01"), D("4.99"), D("0.00")]
        assert [p.ajuste for p in r.personas] == [D("0.02"), CERO, CERO]
        assert r.personas[0].comida == D("0.01")
        assert r.personas[0].vino == D("5.00")
        assert sum(p.importe for p in r.personas) == D("10.00")

        comida, vino, ajuste = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("0.00"), D("0.00"))
        assert comida.diferencia_redondeo == D("-0.01")
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("9.98"), D("0.00"))
        assert vino.diferencia_redondeo == D("-0.01")
        assert (ajuste.importe_bebedores, ajuste.importe_no_bebedores) == (D("0.02"), D("0.00"))
        assert ajuste.diferencia_redondeo == D("0.02")

    def test_el_ajuste_tambien_llega_a_no_bebedores(self):
        # 10,03 €, vino 5 €, 6 comensales, 4 no bebedores -> comida 5,03 / 6
        # base 0,83 € y 5 céntimos sobrantes: Personas 1-5 reciben +0,01
        r = calcular_reparto("10.03", "5", 6, 4, MODO_CORREGIDO)

        assert [p.importe for p in r.personas] == [
            D("3.34"), D("3.34"), D("0.84"), D("0.84"), D("0.84"), D("0.83"),
        ]
        assert [p.ajuste for p in r.personas] == [
            D("0.01"), D("0.01"), D("0.01"), D("0.01"), D("0.01"), CERO,
        ]
        assert sum(p.importe for p in r.personas) == D("10.03")

        comida, vino, ajuste = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("1.66"), D("3.32"))
        assert comida.diferencia_redondeo == D("-0.05")
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("5.00"), D("0.00"))
        assert vino.diferencia_redondeo == CERO
        assert (ajuste.importe_bebedores, ajuste.importe_no_bebedores) == (D("0.02"), D("0.03"))
        assert ajuste.diferencia_redondeo == D("0.05")

        assert r.resumen_bebedores == "3,34 €"
        assert r.resumen_no_bebedores == "0,83 € – 0,84 €"

    def test_decimales_exactos_sin_artefactos_de_float(self):
        # 0,1 + 0,2 = 0,30 exacto; con float daría 0.30000000000000004
        r = calcular_reparto("0.30", "0.10", 3, 1, MODO_CORREGIDO)

        assert [p.importe for p in r.personas] == [D("0.12"), D("0.12"), D("0.06")]
        assert sum(p.importe for p in r.personas) == D("0.30")
        assert r.cuadra is True
        comida, vino, ajuste = r.lineas
        assert (comida.importe_bebedores, comida.importe_no_bebedores) == (D("0.12"), D("0.06"))
        assert comida.diferencia_redondeo == D("-0.02")
        assert (vino.importe_bebedores, vino.importe_no_bebedores) == (D("0.10"), D("0.00"))
        assert vino.diferencia_redondeo == CERO
        assert (ajuste.importe_bebedores, ajuste.importe_no_bebedores) == (D("0.02"), D("0.00"))
        assert ajuste.diferencia_redondeo == D("0.02")

    def test_sin_centimos_sobrantes_no_hay_linea_de_ajuste(self):
        r = calcular_reparto("80", "20", 6, 2, MODO_CORREGIDO)
        assert all(l.concepto != "Ajuste de céntimos residuales" for l in r.lineas)
        assert len(r.lineas) == 2


# ---------------------------------------------------------------------------
# Casos límite válidos
# ---------------------------------------------------------------------------
class TestCasosLimite:
    def test_todos_beben_vino(self):
        r = calcular_reparto("100", "20", 4, 0, MODO_CORREGIDO)
        assert r.num_bebedores == 4
        assert r.num_no_bebedores == 0
        assert [p.importe for p in r.personas] == [D("25.00")] * 4
        assert r.pago_no_bebedor == D("20.00")
        assert r.importes_no_bebedores == []
        assert r.resumen_no_bebedores == "—"
        assert sum(p.importe for p in r.personas) == D("100.00")
        # En V1, si todos beben vino y las divisiones son exactas, también cuadra:
        # 80 / 4 = 20 € de comida + 20 / 4 = 5 € de vino = 25 € cada uno
        v1 = calcular_reparto("100", "20", 4, 0, MODO_MOURE_V1)
        assert v1.cuadra is True
        assert [p.importe for p in v1.personas] == [D("25.00")] * 4
        assert v1.total_repartido == D("100.00")
        assert v1.descuadre == CERO

    def test_sin_vino(self):
        r = calcular_reparto("100", "0", 5, 2, MODO_CORREGIDO)
        assert r.num_bebedores == 3
        assert [p.importe for p in r.personas] == [D("20.00")] * 5
        assert r.vino_por_bebedor == CERO
        assert sum(p.importe for p in r.personas) == D("100.00")
        assert len(r.lineas) == 2
        # Sin vino, V1 coincide con el reparto correcto (comida = total)
        v1 = calcular_reparto("100", "0", 5, 2, MODO_MOURE_V1)
        assert v1.cuadra is True
        assert v1.descuadre == CERO
        assert [p.importe for p in v1.personas] == [D("20.00")] * 5

    def test_todo_el_importe_es_vino(self):
        r = calcular_reparto("40", "40", 4, 2, MODO_CORREGIDO)
        assert [p.importe for p in r.personas] == [D("20.00"), D("20.00"), D("0.00"), D("0.00")]
        assert r.comida_por_persona == CERO
        assert r.pago_no_bebedor == CERO
        assert sum(p.importe for p in r.personas) == D("40.00")
        # En V1 todo el importe es vino: 0 € de comida + 40 / 2 = 20 € de vino a cada bebedor
        v1 = calcular_reparto("40", "40", 4, 2, MODO_MOURE_V1)
        assert [p.importe for p in v1.personas] == [D("20.00"), D("20.00"), CERO, CERO]
        assert v1.total_repartido == D("40.00")
        assert v1.descuadre == CERO
        assert v1.cuadra is True

    def test_un_solo_bebedor(self):
        r = calcular_reparto("100", "30", 10, 9, MODO_CORREGIDO)
        assert r.num_bebedores == 1
        assert r.personas[0].importe == D("37.00")  # 7 € de comida + 30 € de vino
        assert all(p.importe == D("7.00") for p in r.personas[1:])
        assert sum(p.importe for p in r.personas) == D("100.00")
        # En V1 el único bebedor paga 70 / 10 = 7 € de comida + 30 € de vino = 37 €,
        # y el total cuadra con la cuenta
        v1 = calcular_reparto("100", "30", 10, 9, MODO_MOURE_V1)
        assert v1.personas[0].importe == D("37.00")
        assert [p.importe for p in v1.personas[1:]] == [D("7.00")] * 9
        assert v1.total_repartido == D("100.00")
        assert v1.descuadre == CERO
        assert v1.cuadra is True

    def test_un_solo_comensal(self):
        r = calcular_reparto("7", "7", 1, 0, MODO_CORREGIDO)
        assert len(r.personas) == 1
        assert r.personas[0].importe == D("7.00")
        assert r.personas[0].bebe_vino is True
        assert r.cuadra is True

    def test_cuenta_cero(self):
        r = calcular_reparto("0", "0", 2, 1, MODO_CORREGIDO)
        assert [p.importe for p in r.personas] == [D("0.00"), D("0.00")]
        assert r.cuadra is True
        assert all(l.total == CERO for l in r.lineas)

    def test_importe_maximo(self):
        r = calcular_reparto("99999999.99", "0.01", 3, 1, MODO_CORREGIDO)
        assert sum(p.importe for p in r.personas) == D("99999999.99")
        assert r.cuadra is True

    def test_muchos_comensales(self):
        r = calcular_reparto("500", "125", 500, 200, MODO_CORREGIDO)
        assert len(r.personas) == 500
        assert sum(p.importe for p in r.personas) == D("500.00")
        assert r.cuadra is True
        # comida: 375 / 500 = 0,75 € exactos; vino: 125 / 300 = 0,4166... -> base 0,41 €
        # y 2 € (200 céntimos) de ajuste para los 200 primeros bebedores
        assert r.pago_no_bebedor == D("0.75")
        assert r.pago_bebedor == D("1.16")
        assert r.importes_bebedores == [D("1.16"), D("1.17")]
        assert r.personas[199].importe == D("1.17")
        assert r.personas[200].importe == D("1.16")


# ---------------------------------------------------------------------------
# Validaciones
# ---------------------------------------------------------------------------
CASOS_INVALIDOS = [
    # (argumentos posicionales, fragmento esperado del error)
    (("80", "20", 0, 0), "al menos 1 comensal"),
    (("80", "20", 0, 2), "al menos 1 comensal"),
    (("-10", "0", 6, 2), "cuenta total no puede ser negativa"),
    (("80", "-1", 6, 2), "precio del vino no puede ser negativo"),
    (("80", "20", -3, 0), "comensales no puede ser negativo"),
    (("80", "20", 6, -1), "no bebedores no puede ser negativo"),
    (("80", "20", 4, 5), "no pueden superar a los comensales"),
    (("80", "20", 5, 6), "no pueden superar a los comensales"),
    (("80", "20", 5, 5), "al menos 1 bebedor"),
    (("80", "20", 1, 1), "al menos 1 bebedor"),
    (("80", "90", 6, 2), "no puede superar la cuenta total"),
    (("80", "80.01", 6, 2), "no puede superar la cuenta total"),
    (("", "20", 6, 2), "obligatorio"),
    (("80", "", 6, 2), "obligatorio"),
    (("80", "20", "", 2), "obligatorio"),
    (("80", "20", 6, ""), "obligatorio"),
    (("abc", "20", 6, 2), "importe válido"),
    (("80", "veinte", 6, 2), "importe válido"),
    (("80", "20", "dos", 2), "número entero"),
    (("80", "20", "2.5", 2), "número entero"),
    (("80", "20", 2.5, 0), "número entero"),
    (("80", "20", 6, "1,5"), "número entero"),
    (("NaN", "20", 6, 2), "importe válido"),
    (("80", "Infinity", 6, 2), "importe válido"),
    (("100000000", "20", 6, 2), "no puede superar"),
    (("80", "20", 501, 2), "no puede superar 500"),
    (("80", "20", 6, 2, "otro_modo"), "modo de cálculo no es válido"),
    (("80", "20", 6, 2, ""), "modo de cálculo no es válido"),
]


@pytest.mark.parametrize("args,fragmento", CASOS_INVALIDOS)
def test_validaciones(args, fragmento):
    with pytest.raises(ErrorReparto) as exc_info:
        calcular_reparto(*args)
    mensajes = exc_info.value.errores
    assert mensajes, "ErrorReparto debe incluir al menos un mensaje"
    assert any(fragmento in m for m in mensajes), f"Se esperaba «{fragmento}» en {mensajes}"
    # str(exc) contiene todos los mensajes
    for m in mensajes:
        assert m in str(exc_info.value)


def test_validaciones_se_acumulan_para_mostrarlas_juntas():
    with pytest.raises(ErrorReparto) as exc_info:
        calcular_reparto("-5", "20", 0, 0, "inventado")
    errores = exc_info.value.errores
    assert any("cuenta total no puede ser negativa" in e for e in errores)
    assert any("al menos 1 comensal" in e for e in errores)
    assert any("modo de cálculo no es válido" in e for e in errores)
    assert len(errores) == 3


def test_campos_vacios_se_reportan_todos():
    with pytest.raises(ErrorReparto) as exc_info:
        calcular_reparto("", "", "", "")
    assert len(exc_info.value.errores) == 4
    assert all("obligatorio" in e for e in exc_info.value.errores)


def test_error_reparto_acepta_cadena_suelta():
    exc = ErrorReparto("fallo concreto")
    assert exc.errores == ["fallo concreto"]
    assert str(exc) == "fallo concreto"


@pytest.mark.parametrize("modo", [MODO_CORREGIDO, MODO_MOURE_V1])
def test_las_validaciones_aplican_a_los_dos_modos(modo):
    with pytest.raises(ErrorReparto):
        calcular_reparto("80", "20", 0, 0, modo)
    with pytest.raises(ErrorReparto):
        calcular_reparto("80", "90", 6, 2, modo)


# ---------------------------------------------------------------------------
# Entradas: texto con coma o punto, miles, int, float, Decimal y redondeo
# ---------------------------------------------------------------------------
class TestEntradas:
    def test_coma_decimal_equivale_a_punto(self):
        con_coma = calcular_reparto("80,50", "20,25", "6", "2")
        con_punto = calcular_reparto(D("80.50"), D("20.25"), 6, 2)
        assert con_coma == con_punto

    def test_separador_de_miles_espanol(self):
        r = calcular_reparto("1.234,56", "234,56", 6, 2)
        assert r.total_cuenta == D("1234.56")
        assert r.precio_vino == D("234.56")
        assert r.cuadra is True

    def test_separador_de_miles_ingles(self):
        r = calcular_reparto("1,234.56", "234.56", 6, 2)
        assert r.total_cuenta == D("1234.56")
        assert r.cuadra is True

    def test_enteros_y_floats(self):
        r = calcular_reparto(80, 20, 6, 2)
        assert r.total_cuenta == D("80.00")
        assert r.cuadra is True

        r2 = calcular_reparto(80.5, 20.5, 6, 2)
        assert r2.total_cuenta == D("80.50")
        assert r2.precio_vino == D("20.50")
        assert r2.cuadra is True

    def test_redondeo_a_dos_decimales_mitad_hacia_arriba(self):
        r = calcular_reparto("80.005", "20.004", 6, 2)
        assert r.total_cuenta == D("80.01")
        assert r.precio_vino == D("20.00")
        assert r.cuadra is True
        # comida = 60,01 / 6 = 10,0016... -> base 10,00 y 1 céntimo extra para la Persona 1
        assert [p.importe for p in r.personas] == [
            D("15.01"), D("15.00"), D("15.00"), D("15.00"), D("10.00"), D("10.00"),
        ]

    def test_acepta_booleanos_como_invalidos(self):
        with pytest.raises(ErrorReparto):
            calcular_reparto(True, "20", 6, 2)

    def test_espacios_alrededor(self):
        r = calcular_reparto("  80,00  ", " 20,00 ", " 6 ", " 2 ")
        assert r.total_cuenta == D("80.00")
        assert r.cuadra is True

    def test_modo_se_normaliza(self):
        r = calcular_reparto("80", "20", 6, 2, "  MOURE_V1  ")
        assert r.modo == MODO_MOURE_V1
        r2 = calcular_reparto("80", "20", 6, 2, "Corregido")
        assert r2.modo == MODO_CORREGIDO


# ---------------------------------------------------------------------------
# Formato español de importes
# ---------------------------------------------------------------------------
class TestFormato:
    @pytest.mark.parametrize(
        "valor,esperado",
        [
            (D("15"), "15,00 €"),
            (D("15.5"), "15,50 €"),
            (D("0"), "0,00 €"),
            (D("-0.02"), "−0,02 €"),
            (D("1234.5"), "1.234,50 €"),
            (D("1234567.891"), "1.234.567,89 €"),
            (80, "80,00 €"),
        ],
    )
    def test_formatear_euros(self, valor, esperado):
        assert formatear_euros(valor) == esperado

    @pytest.mark.parametrize(
        "valor,esperado",
        [
            (D("19.98"), "+19,98 €"),
            (D("-0.02"), "−0,02 €"),
            (D("0"), "0,00 €"),
            (D("0.001"), "0,00 €"),
        ],
    )
    def test_formatear_euros_con_signo(self, valor, esperado):
        assert formatear_euros(valor, con_signo=True) == esperado

    def test_formatear_numero(self):
        assert formatear_numero(D("1234.5")) == "1.234,50"
        assert formatear_numero(D("-0.02")) == "−0,02"

    def test_formatear_rango(self):
        assert formatear_rango([]) == "—"
        assert formatear_rango([D("15.00"), D("15.00")]) == "15,00 €"
        assert formatear_rango([D("15.01"), D("15.00")]) == "15,00 € – 15,01 €"


# ---------------------------------------------------------------------------
# Propiedades de solo lectura y coherencia interna
# ---------------------------------------------------------------------------
def test_resultado_es_inmutable():
    r = calcular_reparto("80", "20", 6, 2)
    with pytest.raises(Exception):
        r.total_repartido = D("0")  # type: ignore[misc]
    with pytest.raises(Exception):
        r.lineas[0].concepto = "otro"  # type: ignore[misc]
