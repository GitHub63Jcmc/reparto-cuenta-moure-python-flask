# Reparto de cuenta · Moure v2

Aplicación web en **Flask + Jinja2 + Tailwind CSS + MySQL/MariaDB** para repartir una cuenta de restaurante entre comensales que beben vino y comensales que no, comparar el modo **Moure V1 · Ajustado V1** con el reparto **corregido** que cuadra al céntimo, y guardar cada cena en un historial persistente.

> Ejercicio «Reparto de cuenta · Versión 2»: un grupo cena y paga `total_cuenta` €, de los cuales `precio_vino` € corresponden al vino que solo beben `num_comensales − num_no_bebedores` personas. El resultado debe mostrar el desglose de cada persona y sumar exactamente la cuenta.

---

## Índice

- [Moure V1 (Ajustado V1) frente a corregido](#moure-v1-ajustado-v1-frente-a-corregido)
- [Puesta en marcha](#puesta-en-marcha)
- [Cómo se usa la web](#cómo-se-usa-la-web)
- [Reglas de cálculo y validaciones](#reglas-de-cálculo-y-validaciones)
- [Base de datos](#base-de-datos)
- [Rutas HTTP](#rutas-http)
- [Exportación CSV](#exportación-csv)
- [Si MySQL no está disponible](#si-mysql-no-está-disponible)
- [Tests](#tests)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Solución de problemas](#solución-de-problemas)
- [Seguridad y notas para producción](#seguridad-y-notas-para-producción)
- [Sobre la interpretación de `moure_v1`](#sobre-la-interpretación-de-moure_v1)

---

## Moure V1 (Ajustado V1) frente a corregido

Caso por defecto de la aplicación: **6 comensales, 2 no bebedores (4 beben vino), cuenta 80 €, vino 20 €**.

### Modo `moure_v1` (Moure V1 · Ajustado V1)

```
comida_total   = total_cuenta − precio_vino        = 80 − 20 = 60 €
comida_persona = comida_total / num_comensales     = 60 / 6  = 10,00 €
vino_bebedor   = precio_vino / num_bebedores       = 20 / 4  = 5,00 €
bebedor        = comida_persona + vino_bebedor     = 15,00 €
no_bebedor     = comida_persona                    = 10,00 €
```

Cada cuota se redondea a 2 decimales (`ROUND_HALF_UP`) y no se reparten los céntimos sobrantes.

| Concepto | Bebedores (4) | No bebedores (2) | Diferencia | Total línea |
|---|---:|---:|---:|---:|
| Comida sin vino (ajuste V1) | 40,00 € | 20,00 € | 0,00 € | 60,00 € |
| Vino (solo bebedores · V1) | 20,00 € | 0,00 € | 0,00 € | 20,00 € |
| **Total repartido** | | | **0,00 €** | **80,00 €** |

- Cada bebedor paga **15,00 €** y cada no bebedor **10,00 €**.
- En este caso las divisiones son exactas y la suma de todos los pagos coincide con la cuenta: **descuadre 0,00 €**.
- Cuando las divisiones no son exactas, cada cuota se redondea a 2 decimales sin repartir los céntimos sobrantes, por lo que puede aparecer un pequeño descuadre de redondeo (positivo o negativo). Ejemplo: 3 comensales, 1 no bebedor (2 beben vino), cuenta 50 € y vino 10 € → comida 40 / 3 = 13,33 €, vino 10 / 2 = 5,00 €; bebedor 18,33 €, no bebedor 13,33 €; total repartido 49,99 € → descuadre −0,01 €.

### Modo `corregido` (reparto exacto)

```
comida_total   = total_cuenta − precio_vino        = 80 − 20 = 60 €
comida_persona = comida_total / num_comensales     = 60 / 6  = 10,00 €
vino_bebedor   = precio_vino / num_bebedores       = 20 / 4  = 5,00 €
bebedor        = comida_persona + vino_bebedor     = 15,00 €
no_bebedor     = comida_persona                    = 10,00 €
```

| Persona | Grupo | Comida | Vino | Total |
|---|---|---:|---:|---:|
| Persona 1 | vino | 10,00 € | 5,00 € | **15,00 €** |
| Persona 2 | vino | 10,00 € | 5,00 € | **15,00 €** |
| Persona 3 | vino | 10,00 € | 5,00 € | **15,00 €** |
| Persona 4 | vino | 10,00 € | 5,00 € | **15,00 €** |
| Persona 5 | sin vino | 10,00 € | — | **10,00 €** |
| Persona 6 | sin vino | 10,00 € | — | **10,00 €** |
| **Suma** | | **60,00 €** | **20,00 €** | **80,00 €** |

La suma de los pagos individuales coincide exactamente con la cuenta: **descuadre 0,00 €**.

> **Descuadre** = total repartido − total de la cuenta. En el modo corregido siempre es 0,00 € porque los céntimos sobrantes se reparten hasta cuadrar. En `moure_v1` es solo el error de redondeo de las cuotas (positivo o negativo).

Ambos modos aparecen siempre en la tarjeta **«Comparativa: Moure V1 vs corregido»**, calculados con los mismos datos, para poder auditar la diferencia.

---

## Puesta en marcha

### 1. Requisitos

- **Python 3.10 o superior** (probado con Python 3.14).
- **MySQL 8 o MariaDB 10.4+** (probado con MariaDB 10.4.32 de XAMPP en `127.0.0.1:3308`).
- Un navegador moderno con conexión a internet la primera vez (Tailwind CSS y la fuente Inter se cargan por CDN).
- Opcional: **phpMyAdmin** para gestionar la base de datos.

### 2. Entorno virtual e instalación

Desde la carpeta del proyecto, en **Windows (PowerShell)**:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación del entorno:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

En Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Dependencias (`requirements.txt`): `Flask`, `PyMySQL`, `python-dotenv`, `cryptography` (necesaria si MySQL 8 usa `caching_sha2_password`) y `pytest`.

### 3. Base de datos

El proyecto incluye `schema.sql`, que **crea la base de datos `reparto_cuenta_moure` y sus dos tablas** (`cenas` y `desglose_cenas`) de forma idempotente: se puede ejecutar varias veces sin perder datos.

#### Opción A — phpMyAdmin (recomendada)

1. Abre phpMyAdmin (en XAMPP, `http://localhost/phpmyadmin`).
2. Pestaña **Importar** → **Elegir archivo** → selecciona `schema.sql`.
3. Pulsa **Continuar**. No hace falta crear antes la base de datos: el script la crea.
4. A la izquierda debe aparecer `reparto_cuenta_moure` con las tablas `cenas` y `desglose_cenas`.

#### Opción B — Consola

Con el cliente de MySQL/MariaDB (en XAMPP, `D:\xampp\mysql\bin\mysql.exe`):

```powershell
D:\xampp\mysql\bin\mysql.exe -h 127.0.0.1 -P 3308 -u root --default-character-set=utf8mb4 < schema.sql
```

Si `mysql` está en el `PATH`, basta:

```bash
mysql -h 127.0.0.1 -P 3308 -u root --default-character-set=utf8mb4 < schema.sql
```

> **Importante:** incluye siempre `--default-character-set=utf8mb4` al importar desde consola. Sin esa opción, el cliente puede interpretar el archivo con `latin1` y guardar el título por defecto `Cena sin título` con los acentos mal codificados (`Cena sin tÃ­tulo`). La importación desde phpMyAdmin no tiene este problema. Si ya lo importaste sin la opción, vuelve a ejecutar el comando con `utf8mb4` o corrige el valor por defecto en phpMyAdmin.

### 4. Variables de entorno (`.env`)

Copia el archivo de ejemplo y ajusta los valores:

```powershell
Copy-Item .env.example .env
```

```ini
DB_HOST=127.0.0.1
DB_PORT=3308
DB_USER=root
DB_PASSWORD=
DB_NAME=reparto_cuenta_moure

SECRET_KEY=cambia-esta-clave-por-una-aleatoria-larga
```

| Variable | Por defecto | Descripción |
|---|---|---|
| `DB_HOST` | `127.0.0.1` | Servidor MySQL/MariaDB |
| `DB_PORT` | `3308` | Puerto (XAMPP suele usar 3308; el MySQL/MariaDB estándar, 3306) |
| `DB_USER` | `root` | Usuario |
| `DB_PASSWORD` | *(vacío)* | Contraseña |
| `DB_NAME` | `reparto_cuenta_moure` | Base de datos |
| `DB_POOL_SIZE` | `5` | Conexiones máximas en el pool |
| `DB_CONNECT_TIMEOUT` | `5` | Segundos de espera al conectar |
| `DB_READ_TIMEOUT` | `10` | Segundos de espera al leer |
| `HISTORIAL_MAX` | `50` | Nº máximo de cenas que se cargan en el historial y en el CSV |
| `SECRET_KEY` | clave de desarrollo | Firma las cookies de sesión (mensajes flash). Genera una con `py -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `PORT` | `5000` | Puerto del servidor de desarrollo |
| `FLASK_DEBUG` | `0` | `1` activa el modo debug y la recarga automática de plantillas |

Si no existe `.env`, la aplicación usa directamente los valores por defecto (que ya coinciden con el entorno del ejercicio), salvo la `SECRET_KEY` de desarrollo.

### 5. Arrancar la aplicación

```powershell
py app.py
```

Abre **http://127.0.0.1:5000**. Para desarrollo con recarga automática:

```powershell
$env:FLASK_DEBUG = "1"; py app.py
```

También funciona con el servidor de desarrollo de Flask:

```powershell
py -m flask --app app run --port 5000
```

---

## Cómo se usa la web

- **Formulario precargado** con el caso del ejercicio: 6 comensales, 2 no bebedores, 80 € de cuenta y 20 € de vino. Puedes escribir importes con coma o punto (`80`, `80,50`, `1.234,56`, `1,234.56`).
- **Bebedores de vino** se calcula en vivo a medida que escribes: `comensales − no bebedores`.
- **Modo de cálculo**: *Corregido* (recomendado) o *Moure V1 · Ajustado V1*.
- **Casos límite y pruebas**: botones que rellenan el formulario y calculan al instante (sin guardar en el historial). Los verdes son casos válidos y los rojos lanzan las validaciones.
- **Resultado**: resumen por grupo, aviso de «Cuadra al céntimo» o «Descuadre de X €», tabla de desglose por conceptos, desglose individual (`Persona 1 (vino): 15,00 €`, `Persona 5 (sin vino): 10,00 €`, etc.) y comparativa Moure V1 vs corregido.
- **Guardar la cena en el historial**: si marcas la casilla, al calcular se guarda en MySQL la cena y sus líneas de desglose y se redirige a `/?ver=<id>#resultado` (patrón PRG, para no duplicar al recargar).
- **Historial**: tabla con las últimas `HISTORIAL_MAX` cenas, su desglose guardado desplegable, botón **Ver** (recarga la cena en el resultado y el formulario) y **Eliminar** (POST con confirmación; borra el desglose en cascada).
- **Exportar CSV**: descarga todo el historial en un CSV para Excel/Calc.

---

## Reglas de cálculo y validaciones

Todo el cálculo vive en `services/reparto.py` y funciona con `decimal.Decimal` y redondeo `ROUND_HALF_UP`; **nunca con `float`**.

### Entrada admitida

- Importes: `Decimal`, `int`, `float`, o texto con coma o punto decimal y separador de miles opcional (`"80"`, `"80,50"`, `"1.234,56"`, `"1,234.56"`). Se redondean a 2 decimales.
- Contadores: enteros o texto entero (`"6"`, `6`).
- Modo: `corregido` (por defecto) o `moure_v1`.

### Convención de personas

Las **primeras `num_bebedores`** personas (Persona 1 … Persona B) beben vino; el resto (Persona B+1 … Persona N) no.

### Redondeo y céntimos residuales (`corregido`)

1. La comida (`total − vino`) se divide entre todos los comensales **truncando** a céntimos (`ROUND_DOWN`): cuota base.
2. El vino se divide entre los bebedores del mismo modo: cuota base.
3. Los céntimos que sobran se reparten **de uno en uno** empezando por las primeras personas: primero los de la comida (Persona 1, 2, …) y después los del vino (Persona 1, 2, … entre los bebedores).
4. Cada persona tiene un `ajuste` (0, 0,01 o 0,02 €) que aparece indicado en su fila.

Así, la suma de los pagos individuales es **siempre exactamente `total_cuenta`**, también con casos como 3 comensales, 1 sin vino, 50 € y 10 € de vino:

| Persona | Comida | Vino | Ajuste | Total |
|---|---:|---:|---:|---:|
| Persona 1 (vino) | 13,34 € | 5,00 € | +0,01 € | **18,34 €** |
| Persona 2 (vino) | 13,33 € | 5,00 € | — | **18,33 €** |
| Persona 3 (sin vino) | 13,33 € | — | — | **13,33 €** |
| **Suma** | 40,00 € | 10,00 € | | **50,00 €** |

### Validaciones

Todas las validaciones se acumulan: si hay varios fallos, se muestran todos juntos en una lista (`ErrorReparto.errores`). Si algo es inválido **no se calcula ni se guarda nada** y la respuesta HTTP es **400** conservando lo escrito en el formulario.

- La cuenta total y el precio del vino deben ser importes válidos y **no negativos**.
- Debe haber **al menos 1 comensal** (`0` es error).
- Debe haber **al menos 1 bebedor de vino** (`no bebedores = comensales` es error).
- Los **no bebedores no pueden superar** a los comensales.
- El **precio del vino no puede superar** la cuenta total (el vino forma parte de la cuenta).
- El modo de cálculo debe ser `corregido` o `moure_v1`.
- Al guardar: el título admite hasta **120 caracteres** (si está vacío se guarda `Cena sin título`) y las notas hasta **500**.

### Límites

| Límite | Valor |
|---|---|
| Importe máximo (cuenta o vino) | `99.999.999,99 €` |
| Comensales máximo | `500` |
| Título | `120` caracteres |
| Notas | `500` caracteres |

Los mismos límites están reforzados en la base de datos con tipos `DECIMAL(10,2)`, `VARCHAR` y restricciones `CHECK`.

### Desglose por conceptos y `diferencia_redondeo`

Cada línea de `desglose_cenas` tiene `importe_bebedores`, `importe_no_bebedores` y `diferencia_redondeo`:

- **`diferencia_redondeo`** = lo cobrado en esa línea − lo que ese concepto aporta realmente a la cuenta.
  - En `corregido`, la comida cobra `base × comensales` (la base truncada); si sobran céntimos, la diferencia es negativa (`−0,01` o `−0,02`) y desaparece con la línea **«Ajuste de céntimos residuales»**, cuya diferencia es positiva por el mismo importe.
  - En `moure_v1`, la línea «Comida sin vino (ajuste V1)» refleja el error de redondeo de la cuota de comida (`comida_persona × comensales − comida_total`) y la línea «Vino (solo bebedores · V1)» el de la cuota de vino (`vino_persona × bebedores − precio_vino`).
- La **suma de las diferencias de todas las líneas es siempre el descuadre** (`total_repartido − total_cuenta`).
- La **suma de los totales de las líneas** (`importe_bebedores + importe_no_bebedores`) es `total_repartido`, igual a la suma de los pagos individuales.

Líneas que se guardan:

| Modo | Conceptos |
|---|---|
| `corregido` | `Comida (reparto entre todos)`, `Vino (solo entre bebedores)` y, solo si hay céntimos sobrantes, `Ajuste de céntimos residuales` |
| `moure_v1` | `Comida sin vino (ajuste V1)`, `Vino (solo bebedores · V1)` |

---

## Base de datos

Base de datos `reparto_cuenta_moure`, `utf8mb4` / `utf8mb4_unicode_ci`, motor InnoDB.

### `cenas`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | `INT UNSIGNED AUTO_INCREMENT` | PK |
| `titulo` | `VARCHAR(120)` | Por defecto `Cena sin título` |
| `total_cuenta` | `DECIMAL(10,2)` | `>= 0` |
| `precio_vino` | `DECIMAL(10,2)` | `>= 0` y `<= total_cuenta` |
| `num_comensales` | `SMALLINT UNSIGNED` | `>= 1` |
| `num_no_bebedores` | `SMALLINT UNSIGNED` | `< num_comensales` (siempre al menos 1 bebedor) |
| `modo_calculo` | `ENUM('moure_v1','corregido')` | Por defecto `corregido` |
| `notas` | `VARCHAR(500)` | Nulo o texto |
| `creado_en` | `TIMESTAMP` | `CURRENT_TIMESTAMP` |

### `desglose_cenas`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | `INT UNSIGNED AUTO_INCREMENT` | PK |
| `cena_id` | `INT UNSIGNED` | FK a `cenas.id` con `ON DELETE CASCADE` |
| `concepto` | `VARCHAR(100)` | Nombre de la línea |
| `importe_bebedores` | `DECIMAL(10,2)` | Parte pagada por el grupo de bebedores |
| `importe_no_bebedores` | `DECIMAL(10,2)` | Parte pagada por el grupo de no bebedores |
| `diferencia_redondeo` | `DECIMAL(10,2)` | Cobrado de más/menos frente al coste real del concepto |

`db.py` usa **PyMySQL** con un pool propio de conexiones (`DB_POOL_SIZE`), *ping* perezoso con reconexión y descarte de conexiones rotas, y **consultas parametrizadas** en todas las operaciones (nada de SQL interpolado con datos del usuario).

---

## Rutas HTTP

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/` | Página principal: formulario precargado, comparativa, casos límite e historial. Admite `?ver=<id>` para cargar una cena guardada en el resultado y en el formulario. |
| `POST` | `/calcular` | Calcula el reparto. Campos: `titulo`, `total_cuenta`, `precio_vino`, `num_comensales`, `num_no_bebedores`, `modo_calculo`, `notas`, `guardar` (`1`/`on` para guardar). |
| `POST` | `/cenas/<id>/eliminar` | Borra una cena del historial (y su desglose en cascada) y redirige a `/#historial` con un aviso flash. |
| `GET` | `/api/export.csv` | Descarga el historial completo en CSV. |

Comportamiento de `/calcular`:

- Cálculo correcto sin guardar → **200** con el resultado en la misma página.
- Cálculo correcto con `guardar` → crea la cena y redirige con **302** a `/?ver=<id>#resultado`.
- Error de validación → **400** con la lista de errores, sin resultado ni guardado (si el error es solo del título/notas al guardar, el cálculo sí se muestra).
- Error de base de datos al guardar → **200** con el resultado calculado, el aviso de BD y un flash indicando que no se ha guardado.

Ejemplo con `curl` (Windows: usa `curl.exe` para no llamar al alias de PowerShell):

```bash
curl.exe -X POST http://127.0.0.1:5000/calcular \
  -d "titulo=Cena de equipo" -d "total_cuenta=80" -d "precio_vino=20" \
  -d "num_comensales=6" -d "num_no_bebedores=2" -d "modo_calculo=corregido" \
  -d "guardar=1"
```

```bash
curl.exe -X POST http://127.0.0.1:5000/calcular \
  -d "total_cuenta=80" -d "precio_vino=20" -d "num_comensales=0" -d "num_no_bebedores=0"
# → HTTP 400 con "Debe haber al menos 1 comensal (ahora hay 0)."
```

No hay tokens CSRF a propósito para que estos POST sencillos funcionen (ver [Seguridad](#seguridad-y-notas-para-producción)).

---

## Exportación CSV

`GET /api/export.csv` genera un CSV con:

- Codificación **UTF-8 con BOM** (`\ufeff`), para que Excel reconozca los acentos.
- Separador **`;`**, salto de línea `\r\n` y **coma decimal** (`15,00`), formato habitual en Excel en español.
- Cabecera:

```text
id;titulo;creado_en;modo_calculo;total_cuenta;precio_vino;num_comensales;num_bebedores;num_no_bebedores;comida_por_persona;vino_por_bebedor;pago_bebedor;pago_no_bebedor;total_repartido;descuadre;notas
```

- `creado_en` en formato `dd/mm/aaaa hh:mm`.
- Las columnas calculadas (`comida_por_persona`, `vino_por_bebedor`, `pago_bebedor`, `pago_no_bebedor`, `total_repartido`, `descuadre`) se recalculan con `calcular_reparto` a partir de los datos guardados, de modo que el CSV siempre es coherente con la lógica actual. Si una fila se editó a mano en phpMyAdmin y ya no cumple las validaciones, esas columnas quedan vacías sin romper la exportación.
- `Content-Disposition: attachment; filename="historial_reparto_cuenta_AAAAMMDD_HHMMSS.csv"` y `Cache-Control: no-store`.
- Si MySQL no está disponible, **no** devuelve un CSV roto ni un 500: devuelve la página con el aviso de base de datos y estado **503**.

---

## Si MySQL no está disponible

La aplicación trata cualquier fallo de MySQL/MariaDB como un estado esperado, nunca como un error 500 crudo:

- **La calculadora y la comparativa siguen funcionando** (son cálculo puro en Python).
- En la parte superior aparece un aviso claro **«Base de datos no disponible»** con el mensaje traducido al español (`No se puede conectar con MySQL/MariaDB en 127.0.0.1:3308`, `La base de datos «…» no existe`, `El esquema de la base de datos «…» no está actualizado o falta una tabla`, credenciales incorrectas, etc.), el detalle técnico plegable y tres pasos para resolverlo (arrancar el servicio, importar `schema.sql`, revisar `.env`).
- El historial muestra un estado explicativo en lugar de una tabla vacía o rota.
- Al intentar guardar se muestra el resultado igualmente y un aviso de que no se ha podido guardar.
- Al eliminar o cargar una cena (`?ver=`) se redirige o renderiza con un aviso amable.
- `GET /api/export.csv` devuelve **503** con la página de aviso.

Errores cubiertos en `db.py`: conexión rechazada / servidor caído (2002, 2003, `OSError`), timeout (2005/2013), conexión perdida (2006), acceso denegado (1045), base de datos no accesible (1044), base de datos inexistente (1049), tabla/columna inexistente (1054, 1146) y un mensaje genérico para el resto.

---

## Tests

```powershell
py -m pytest -q
```

**109 tests** en `tests/test_reparto.py` (no necesitan MySQL; prueban la lógica pura):

- Caso por defecto en ambos modos (resultados, líneas y diferencias).
- Fórmula literal de Moure V1 (Ajustado V1) y documentos de ejemplo.
- Invariantes sobre 16 combinaciones de datos en los dos modos: la suma de las personas es `total_repartido`, la suma de las líneas es `total_repartido`, la suma de las diferencias es `descuadre`, en `corregido` el descuadre es 0 y los pagos por grupo son coherentes.
- Céntimos residuales, orden de asignación y línea de ajuste.
- Casos límite: todos beben vino, vino 0, vino = cuenta, un solo bebedor, un solo comensal, cuenta 0, importe máximo y 500 comensales.
- 28 casos de entrada inválida, acumulación de errores, límites, modo desconocido y mensajes en español.
- Análisis de importes (`"80,50"`, `"1.234,56"`, `"1,234.56"`, etc.), formatos de salida (`15,00 €`, `+19,98 €`, `−0,02 €` con signo menos tipográfico) e inmutabilidad de los resultados.

---

## Estructura del proyecto

```text
reparto-cuenta-moure-python-flask/
├── app.py                 # Aplicación Flask: rutas, filtros Jinja, CSV, manejo de errores
├── config.py              # Configuración (variables de entorno / .env) y ConfigPruebas
├── db.py                  # Capa de datos: pool PyMySQL, CRUD y traducción de errores
├── services/
│   ├── __init__.py
│   └── reparto.py         # Lógica de cálculo con Decimal (V1 y corregido)
├── templates/
│   ├── base.html          # Plantilla base: Tailwind por CDN, cabecera, navegación, flash
│   ├── index.html         # Calculadora, resultado, comparativa, casos límite e historial
│   └── error.html         # Páginas 404 / 405 / 500
├── tests/
│   ├── __init__.py
│   └── test_reparto.py    # 109 tests de la lógica de reparto
├── schema.sql             # Base de datos, tablas, restricciones y ejemplo opcional
├── requirements.txt       # Flask, PyMySQL, python-dotenv, cryptography, pytest
├── .env.example           # Plantilla de configuración
├── .env                   # Configuración local (no se versiona; está en .gitignore)
├── .gitignore
└── README.md
```

No hay archivos JavaScript ni CSS propios: Tailwind se carga por CDN y el único script (contador de bebedores y botones de casos límite) va incrustado en `templates/index.html`.

---

## Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| Aviso «No se puede conectar con MySQL/MariaDB en 127.0.0.1:3308» | MySQL/MariaDB apagado o en otro puerto | Arranca MySQL en XAMPP o ajusta `DB_PORT` en `.env` |
| «La base de datos `reparto_cuenta_moure` no existe» | No se ha importado el esquema | Importa `schema.sql` (phpMyAdmin o consola) |
| «El esquema … no está actualizado o falta una tabla» | Faltan `cenas` o `desglose_cenas` | Vuelve a importar `schema.sql` con `--default-character-set=utf8mb4` |
| «Acceso denegado para el usuario …» | Usuario/contraseña incorrectos | Revisa `DB_USER` y `DB_PASSWORD` en `.env` |
| Acentos mal guardados (`Cena sin tÃ­tulo`) | `schema.sql` importado desde consola sin `utf8mb4` | Reimporta con `--default-character-set=utf8mb4` o corrige el valor por defecto en phpMyAdmin |
| `RuntimeError: cryptography is required for sha256_password…` | MySQL 8 con `caching_sha2_password` | `py -m pip install -r requirements.txt` (incluye `cryptography`) |
| `Port 5000 is already in use` | Otro proceso usa el puerto | Usa `PORT=5001` en `.env` o `py -m flask --app app run --port 5001` |
| `No se puede cargar el archivo … porque la ejecución de scripts está deshabilitada` (PowerShell) | Política de ejecución | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` y reintenta la activación del venv |
| `python` no se reconoce | En Windows el lanzador es `py` | Usa `py` o `py -3` en todos los comandos |
| El estilo de la página no carga | Sin conexión a internet o CDN bloqueada | Tailwind y la fuente se piden a `cdn.tailwindcss.com` y `fonts.googleapis.com`; para uso sin red, compila Tailwind localmente |

---

## Seguridad y notas para producción

- **Sin CSRF a propósito**: los POST (`/calcular`, `/cenas/<id>/eliminar`) no llevan token para poder probarlos con `curl` o formularios sencillos. Si publicas la aplicación en internet, añade `Flask-WTF`/`CSRFProtect` o protección equivalente.
- **No hay autenticación**: cualquiera que alcance la aplicación puede ver, exportar y eliminar el historial. Protégela con autenticación o red interna si la despliegas fuera de tu equipo.
- **Tailwind por CDN**: ideal para desarrollo y para un único archivo; el propio CDN avisa de que no es para producción. Para producción, compila Tailwind a un CSS estático.
- **Servidor de desarrollo**: `py app.py` usa el servidor de Flask. En producción sirve `app:app` con un servidor WSGI como Waitress (Windows) o Gunicorn (Linux/macOS) y pon `FLASK_DEBUG=0`.
- **`SECRET_KEY`**: cambia la de `.env.example` por una aleatoria y no la versiones.
- **XSS**: todas las variables de plantilla se escapan con Jinja2 (título, notas, etc. se muestran como texto). Las consultas SQL usan parámetros (`%s`), nunca interpolación de cadenas.
- **`.env` está en `.gitignore`**; no se versiona.

---

## Sobre la interpretación de `moure_v1`

El enunciado original de Brais Moure no se ha localizado como fuente pública; por eso `moure_v1` es una **interpretación documentada y razonable** del mismo: se resta el vino al total antes de repartir la comida entre todos los comensales y se reparte el vino solo entre los bebedores, redondeando cada cuota a 2 decimales (`ROUND_HALF_UP`) sin repartir los céntimos sobrantes. Está implementada de forma aislada en `_calcular_moure_v1()` dentro de `services/reparto.py` y cubierta por tests; si se conoce una fórmula V1 distinta, solo hay que cambiar esa función y sus tests, sin tocar el modo corregido ni la interfaz.

El modo **`corregido`** parte de la misma idea (comida entre todos, vino solo entre bebedores), pero trunca cada cuota a céntimos y reparte los céntimos sobrantes de uno en uno hasta que la suma coincida exactamente con la cuenta (descuadre 0,00 €).
