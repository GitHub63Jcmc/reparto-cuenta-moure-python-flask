"""Lógica de reparto de la cuenta (ejercicio «Reparto de cuenta · Moure v2»).

El problema
-----------
Un grupo de ``num_comensales`` personas cena y paga ``total_cuenta`` €.
``precio_vino`` € de esa cuenta corresponden al vino, que solo beben
``num_bebedores = num_comensales - num_no_bebedores`` personas.

Modos de cálculo
----------------
``moure_v1``
    Borrador V1: resta el vino al total antes de repartir la comida y
    reparte el vino solo entre los bebedores::

        comida_total   = total_cuenta - precio_vino
        comida_persona = comida_total / num_comensales
        vino_persona   = precio_vino / num_bebedores
        bebedor        = comida_persona + vino_persona
        no_bebedor     = comida_persona

    Cada cuota se redondea a 2 decimales con ``ROUND_HALF_UP``. No se
    reparten los céntimos residuales, así que el descuadre puede ser
    distinto de cero (positivo o negativo) cuando las divisiones no son
    exactas.

``corregido``
    Reparto exacto, sin duplicar importes y con la misma idea::

        comida_total   = total_cuenta - precio_vino
        comida_persona = comida_total / num_comensales
        vino_bebedor   = precio_vino / num_bebedores
        bebedor        = comida_persona + vino_bebedor
        no_bebedor     = comida_persona

    Cada importe se trunca a céntimos y los céntimos sobrantes se reparten
    de uno en uno (primero los de la comida y después los del vino,
    empezando por las primeras personas) para que la suma de los pagos
    individuales sea exactamente ``total_cuenta``.

Convención
----------
Las primeras ``num_bebedores`` personas (Persona 1 .. Persona B) beben vino
y el resto no. Todos los cálculos usan :class:`decimal.Decimal`; nunca float.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP

CENTIMO = Decimal("0.01")
CERO = Decimal("0.00")
MAX_IMPORTE = Decimal("99999999.99")  # DECIMAL(10,2) en MySQL
MAX_COMENSALES = 500

MODO_MOURE_V1 = "moure_v1"
MODO_CORREGIDO = "corregido"
MODOS = (MODO_CORREGIDO, MODO_MOURE_V1)
MODO_POR_DEFECTO = MODO_CORREGIDO

ETIQUETAS_MODO = {
    MODO_MOURE_V1: "Moure V1 (borrador)",
    MODO_CORREGIDO: "Corregido",
}

MAX_TITULO = 120
MAX_NOTAS = 500


# ---------------------------------------------------------------------------
# Errores
# ---------------------------------------------------------------------------
class ErrorReparto(ValueError):
    """Error de validación del reparto.

    ``errores`` contiene todos los mensajes encontrados (en español) para
    poder mostrarlos juntos en la interfaz.
    """

    def __init__(self, errores: str | list[str]):
        if isinstance(errores, str):
            errores = [errores]
        self.errores: list[str] = list(errores)
        super().__init__(" ".join(self.errores))


# ---------------------------------------------------------------------------
# Estructuras de resultado
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LineaDesglose:
    """Una línea del desglose por conceptos (se guarda en ``desglose_cenas``).

    - ``importe_bebedores`` / ``importe_no_bebedores``: lo que paga cada grupo.
    - ``diferencia_redondeo``: lo cobrado en esa línea menos lo que ese
      concepto aporta realmente a la cuenta (positiva = se cobra de más,
      negativa = de menos). La suma de esta columna en todas las líneas es
      el descuadre del reparto: 0,00 € en el modo corregido y, en el
      borrador V1, el efecto del redondeo de las cuotas.
    """

    concepto: str
    importe_bebedores: Decimal
    importe_no_bebedores: Decimal
    diferencia_redondeo: Decimal

    @property
    def total(self) -> Decimal:
        return self.importe_bebedores + self.importe_no_bebedores


@dataclass(frozen=True)
class Persona:
    """Lo que paga una persona concreta y cómo se compone su importe."""

    numero: int
    bebe_vino: bool
    importe: Decimal
    comida: Decimal
    vino: Decimal
    ajuste: Decimal = CERO

    @property
    def etiqueta(self) -> str:
        return f"Persona {self.numero} ({'vino' if self.bebe_vino else 'sin vino'})"


@dataclass(frozen=True)
class ResultadoReparto:
    """Resultado completo de un reparto (resumen, conceptos y personas)."""

    modo: str
    total_cuenta: Decimal
    precio_vino: Decimal
    num_comensales: int
    num_no_bebedores: int
    num_bebedores: int
    comida_por_persona: Decimal
    vino_por_bebedor: Decimal
    pago_bebedor: Decimal
    pago_no_bebedor: Decimal
    total_repartido: Decimal
    descuadre: Decimal
    lineas: tuple[LineaDesglose, ...]
    personas: tuple[Persona, ...]

    @property
    def cuadra(self) -> bool:
        """True si la suma de los pagos individuales coincide con la cuenta."""
        return self.descuadre == CERO

    @property
    def etiqueta_modo(self) -> str:
        return etiqueta_modo(self.modo)

    @property
    def importes_bebedores(self) -> list[Decimal]:
        """Importes distintos que pagan las personas que beben vino."""
        return sorted({p.importe for p in self.personas if p.bebe_vino})

    @property
    def importes_no_bebedores(self) -> list[Decimal]:
        """Importes distintos que pagan las personas que no beben vino."""
        return sorted({p.importe for p in self.personas if not p.bebe_vino})

    @property
    def resumen_bebedores(self) -> str:
        return formatear_rango(self.importes_bebedores)

    @property
    def resumen_no_bebedores(self) -> str:
        return formatear_rango(self.importes_no_bebedores)


# ---------------------------------------------------------------------------
# Formato de importes (es-ES)
# ---------------------------------------------------------------------------
def formatear_numero(valor) -> str:
    """Devuelve ``1234.5`` como ``'1.234,50'`` (sin símbolo de euro)."""
    numero = Decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)
    signo = "−" if numero < 0 else ""
    entero, decimales = f"{abs(numero):.2f}".split(".")
    entero_con_miles = f"{int(entero):,}".replace(",", ".")
    return f"{signo}{entero_con_miles},{decimales}"


def formatear_euros(valor, con_signo: bool = False) -> str:
    """Devuelve ``1234.5`` como ``'1.234,50 €'`` (y ``'+1.234,50 €'`` con signo)."""
    numero = Decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)
    texto = formatear_numero(numero)
    if con_signo and numero > 0:
        texto = "+" + texto
    return f"{texto} €"


def formatear_rango(valores) -> str:
    """Formatea un conjunto de importes: ``'15,00 €'`` o ``'15,00 € – 15,01 €'``."""
    distintos = sorted({Decimal(v).quantize(CENTIMO) for v in valores})
    if not distintos:
        return "—"
    if len(distintos) == 1:
        return formatear_euros(distintos[0])
    return f"{formatear_euros(distintos[0])} – {formatear_euros(distintos[-1])}"


def etiqueta_modo(modo: str) -> str:
    return ETIQUETAS_MODO.get(modo, modo)


# ---------------------------------------------------------------------------
# Conversión y validación de entradas
# ---------------------------------------------------------------------------
def _a_decimal(valor, nombre: str) -> Decimal:
    """Convierte un importe (``'80,50'``, ``'80.50'``, ``'1.234,56'``, int, Decimal...)."""
    invalido = f"El campo «{nombre}» debe ser un importe válido (ejemplo: 80,50)."
    if valor is None:
        raise ErrorReparto(f"El campo «{nombre}» es obligatorio.")
    if isinstance(valor, bool):
        raise ErrorReparto(invalido)
    if isinstance(valor, Decimal):
        numero = valor
    elif isinstance(valor, int):
        numero = Decimal(valor)
    elif isinstance(valor, float):
        numero = Decimal(str(valor))
    elif isinstance(valor, str):
        texto = valor.strip().replace("\u00a0", "").replace(" ", "")
        if not texto:
            raise ErrorReparto(f"El campo «{nombre}» es obligatorio.")
        if "," in texto and "." in texto:
            # Formato español (1.234,56) o inglés (1,234.56): manda el último separador.
            if texto.rfind(",") > texto.rfind("."):
                texto = texto.replace(".", "").replace(",", ".")
            else:
                texto = texto.replace(",", "")
        else:
            texto = texto.replace(",", ".")
        try:
            numero = Decimal(texto)
        except InvalidOperation:
            raise ErrorReparto(invalido) from None
    else:
        raise ErrorReparto(invalido)

    if not numero.is_finite():
        raise ErrorReparto(invalido)
    if abs(numero) > MAX_IMPORTE:
        raise ErrorReparto(
            f"El campo «{nombre}» no puede superar {formatear_euros(MAX_IMPORTE)}."
        )
    return numero.quantize(CENTIMO, rounding=ROUND_HALF_UP)


def _a_entero(valor, nombre: str) -> int:
    """Convierte un contador entero (acepta int, cadenas numéricas y Decimal enteros)."""
    invalido = f"El campo «{nombre}» debe ser un número entero."
    if valor is None:
        raise ErrorReparto(f"El campo «{nombre}» es obligatorio.")
    if isinstance(valor, bool):
        raise ErrorReparto(invalido)
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        if valor.is_integer():
            return int(valor)
        raise ErrorReparto(invalido)
    if isinstance(valor, Decimal):
        if valor.is_finite() and valor == valor.to_integral_value():
            return int(valor)
        raise ErrorReparto(invalido)
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            raise ErrorReparto(f"El campo «{nombre}» es obligatorio.")
        if any(c in texto for c in ".,"):
            raise ErrorReparto(invalido)
        try:
            return int(texto)
        except ValueError:
            raise ErrorReparto(invalido) from None
    raise ErrorReparto(invalido)


def _normalizar(
    total_cuenta,
    precio_vino,
    num_comensales,
    num_no_bebedores,
    modo,
) -> tuple[Decimal, Decimal, int, int, str]:
    """Convierte y valida todas las entradas. Lanza ``ErrorReparto`` con todos los fallos."""
    errores: list[str] = []
    total = vino = None
    comensales = no_bebedores = None

    try:
        total = _a_decimal(total_cuenta, "cuenta total")
    except ErrorReparto as exc:
        errores.extend(exc.errores)
    try:
        vino = _a_decimal(precio_vino, "precio del vino")
    except ErrorReparto as exc:
        errores.extend(exc.errores)
    try:
        comensales = _a_entero(num_comensales, "número de comensales")
    except ErrorReparto as exc:
        errores.extend(exc.errores)
    try:
        no_bebedores = _a_entero(num_no_bebedores, "número de no bebedores")
    except ErrorReparto as exc:
        errores.extend(exc.errores)

    # Importes negativos
    if total is not None and total < 0:
        errores.append("La cuenta total no puede ser negativa.")
    if vino is not None and vino < 0:
        errores.append("El precio del vino no puede ser negativo.")

    # Comensales
    if comensales is not None:
        if comensales < 0:
            errores.append("El número de comensales no puede ser negativo.")
        elif comensales == 0:
            errores.append("Debe haber al menos 1 comensal (ahora hay 0).")
        elif comensales > MAX_COMENSALES:
            errores.append(
                f"El número de comensales no puede superar {MAX_COMENSALES}."
            )

    # No bebedores y bebedores
    if no_bebedores is not None and no_bebedores < 0:
        errores.append("El número de no bebedores no puede ser negativo.")
    if (
        comensales is not None
        and no_bebedores is not None
        and comensales >= 0
        and no_bebedores >= 0
    ):
        if no_bebedores > comensales:
            errores.append(
                f"Los no bebedores ({no_bebedores}) no pueden superar a los "
                f"comensales ({comensales})."
            )
        elif comensales > 0 and no_bebedores == comensales:
            errores.append(
                "Debe haber al menos 1 bebedor de vino: todos los comensales "
                "son no bebedores."
            )

    # El vino forma parte de la cuenta total
    if total is not None and vino is not None and total >= 0 and vino >= 0 and vino > total:
        errores.append(
            f"El precio del vino ({formatear_euros(vino)}) no puede superar la "
            f"cuenta total ({formatear_euros(total)})."
        )

    # Modo de cálculo
    modo_normalizado = modo.strip().lower() if isinstance(modo, str) else ""
    if modo_normalizado not in MODOS:
        errores.append(
            "El modo de cálculo no es válido: elige «corregido» o «moure_v1»."
        )

    if errores:
        raise ErrorReparto(errores)

    # mypy/lectores: a estas alturas todos los valores están informados.
    assert total is not None and vino is not None
    assert comensales is not None and no_bebedores is not None
    return total, vino, comensales, no_bebedores, modo_normalizado


# ---------------------------------------------------------------------------
# Reparto de céntimos
# ---------------------------------------------------------------------------
def _repartir(total: Decimal, partes: int) -> tuple[Decimal, int]:
    """Divide ``total`` entre ``partes`` truncando a céntimos.

    Devuelve ``(base, centimos_sobrantes)``, donde ``base`` es la cuota en
    céntimos exactos y ``centimos_sobrantes`` (0 <= sobrantes < partes) indica
    cuántas partes reciben un céntimo adicional.
    """
    base = (total / Decimal(partes)).quantize(CENTIMO, rounding=ROUND_DOWN)
    resto = total - base * partes
    centimos = int((resto * 100).to_integral_value(rounding=ROUND_HALF_UP))
    if not 0 <= centimos < partes:  # salvaguarda: no debería ocurrir nunca
        raise ErrorReparto("No se ha podido repartir el importe en céntimos exactos.")
    return base, centimos


# ---------------------------------------------------------------------------
# Modos de cálculo
# ---------------------------------------------------------------------------
def _calcular_corregido(
    total: Decimal, vino: Decimal, comensales: int, no_bebedores: int
) -> ResultadoReparto:
    bebedores = comensales - no_bebedores
    comida_total = total - vino

    comida_base, comida_extra = _repartir(comida_total, comensales)
    vino_base, vino_extra = _repartir(vino, bebedores)

    personas: list[Persona] = []
    ajuste_bebedores = CERO
    ajuste_no_bebedores = CERO

    for numero in range(1, comensales + 1):
        bebe = numero <= bebedores
        extra_comida = CENTIMO if numero <= comida_extra else CERO
        extra_vino = CENTIMO if (bebe and numero <= vino_extra) else CERO

        comida_persona = comida_base + extra_comida
        vino_persona = (vino_base + extra_vino) if bebe else CERO
        ajuste = extra_comida + extra_vino

        if bebe:
            ajuste_bebedores += ajuste
        else:
            ajuste_no_bebedores += ajuste

        personas.append(
            Persona(
                numero=numero,
                bebe_vino=bebe,
                importe=comida_persona + vino_persona,
                comida=comida_persona,
                vino=vino_persona,
                ajuste=ajuste,
            )
        )

    sobrante_comida = CENTIMO * comida_extra
    sobrante_vino = CENTIMO * vino_extra
    sobrante_total = sobrante_comida + sobrante_vino

    lineas: list[LineaDesglose] = [
        LineaDesglose(
            concepto="Comida (reparto entre todos)",
            importe_bebedores=comida_base * bebedores,
            importe_no_bebedores=comida_base * no_bebedores,
            diferencia_redondeo=-sobrante_comida if comida_extra else CERO,
        ),
        LineaDesglose(
            concepto="Vino (solo entre bebedores)",
            importe_bebedores=vino_base * bebedores,
            importe_no_bebedores=CERO,
            diferencia_redondeo=-sobrante_vino if vino_extra else CERO,
        ),
    ]
    if sobrante_total > CERO:
        lineas.append(
            LineaDesglose(
                concepto="Ajuste de céntimos residuales",
                importe_bebedores=ajuste_bebedores,
                importe_no_bebedores=ajuste_no_bebedores,
                diferencia_redondeo=sobrante_total,
            )
        )

    total_repartido = sum((p.importe for p in personas), CERO)

    return ResultadoReparto(
        modo=MODO_CORREGIDO,
        total_cuenta=total,
        precio_vino=vino,
        num_comensales=comensales,
        num_no_bebedores=no_bebedores,
        num_bebedores=bebedores,
        comida_por_persona=comida_base,
        vino_por_bebedor=vino_base,
        pago_bebedor=comida_base + vino_base,
        pago_no_bebedor=comida_base,
        total_repartido=total_repartido,
        descuadre=total_repartido - total,
        lineas=tuple(lineas),
        personas=tuple(personas),
    )


def _calcular_moure_v1(
    total: Decimal, vino: Decimal, comensales: int, no_bebedores: int
) -> ResultadoReparto:
    """Borrador V1: comida = (total − vino) / comensales y vino = vino / bebedores.

    Cada cuota se redondea a 2 decimales con ``ROUND_HALF_UP``; sin reparto de
    céntimos residuales, por lo que el descuadre puede no ser cero.
    """
    bebedores = comensales - no_bebedores
    comida_total = total - vino
    comida_persona = (comida_total / Decimal(comensales)).quantize(CENTIMO, rounding=ROUND_HALF_UP)
    vino_persona = (vino / Decimal(bebedores)).quantize(CENTIMO, rounding=ROUND_HALF_UP)

    personas: list[Persona] = []
    for numero in range(1, comensales + 1):
        bebe = numero <= bebedores
        vino_p = vino_persona if bebe else CERO
        importe = comida_persona + vino_p
        personas.append(
            Persona(
                numero=numero,
                bebe_vino=bebe,
                importe=importe,
                comida=comida_persona,
                vino=vino_p,
                ajuste=CERO,
            )
        )

    total_repartido = sum((p.importe for p in personas), CERO)

    lineas = [
        LineaDesglose(
            concepto="Comida sin vino (reparto borrador V1)",
            importe_bebedores=comida_persona * bebedores,
            importe_no_bebedores=comida_persona * no_bebedores,
            diferencia_redondeo=(comida_persona * comensales) - comida_total,
        ),
        LineaDesglose(
            concepto="Vino (solo bebedores, borrador V1)",
            importe_bebedores=vino_persona * bebedores,
            importe_no_bebedores=CERO,
            diferencia_redondeo=(vino_persona * bebedores) - vino,
        ),
    ]

    return ResultadoReparto(
        modo=MODO_MOURE_V1,
        total_cuenta=total,
        precio_vino=vino,
        num_comensales=comensales,
        num_no_bebedores=no_bebedores,
        num_bebedores=bebedores,
        comida_por_persona=comida_persona,
        vino_por_bebedor=vino_persona,
        pago_bebedor=comida_persona + vino_persona,
        pago_no_bebedor=comida_persona,
        total_repartido=total_repartido,
        descuadre=total_repartido - total,
        lineas=lineas,
        personas=tuple(personas),
    )


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def calcular_reparto(
    total_cuenta,
    precio_vino,
    num_comensales,
    num_no_bebedores=0,
    modo: str = MODO_POR_DEFECTO,
) -> ResultadoReparto:
    """Valida los datos y calcula el reparto en el modo indicado.

    Parámetros
    ----------
    total_cuenta, precio_vino:
        Importes en euros (``Decimal``, ``int`` o texto como ``'80,50'``).
    num_comensales, num_no_bebedores:
        Contadores enteros (también se aceptan como texto).
    modo:
        ``'corregido'`` (por defecto) o ``'moure_v1'``.

    Lanza
    -----
    ErrorReparto
        Con la lista completa de validaciones incumplidas en ``.errores``.
    """
    total, vino, comensales, no_bebedores, modo_norm = _normalizar(
        total_cuenta, precio_vino, num_comensales, num_no_bebedores, modo
    )
    if modo_norm == MODO_MOURE_V1:
        return _calcular_moure_v1(total, vino, comensales, no_bebedores)
    return _calcular_corregido(total, vino, comensales, no_bebedores)
