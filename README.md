# pcounter

Cuenta regresiva de días para tus eventos, con ventana (tkinter) y línea de comandos.
Funciona en Linux, Windows y macOS. **Sin dependencias externas** (solo biblioteca estándar; SQLite viene con Python).

## Requisitos
- Python 3.10 o superior.
- Para la ventana en Linux: `sudo apt install python3-tk` (el CLI funciona sin esto).

## Uso
```
python -m pcounter                  # abre la ventana con tus contadores (vacía la primera vez)
python -m pcounter vacaciones       # cuántos días faltan (nombre exacto o prefijo único)
python -m pcounter --list           # todos los contadores, del más próximo al más lejano
python -m pcounter vacaciones --json
python -m pcounter --demo           # prueba la app con ejemplos en una base TEMPORAL (no toca tus datos)
```
`--list` muestra una fila por contador, con el formato `<contador> <tipo> <cuánto resta> <próxima ejecución>`
(los más próximos primero; si ya no quedan fechas, «—»). Ejemplo:
```
Cumpleaños de Sofi cada 12 meses        3 días  26/11/2026
Vencimiento ABL    cada 2 meses         12 días 05/12/2026
Feriados puente    3 fechas específicas 18 días 11/12/2026
Pago de tarjeta    cada mes             25 días 18/12/2026
Vacaciones         fecha única          47 días 09/01/2027
Service del auto   cada 180 días        90 días 21/02/2027
```
Para tener los comandos `pcounter` y `pcounter-gui` (este último sin consola en Windows): `pip install -e .`

## Primer uso
La primera vez que abrís la ventana todavía no hay contadores, y el panel de la derecha lo dice:
**«No hay contadores. Creá el primero usando el panel de la izquierda»**. Para crearlo:

1. Escribí el **nombre** del evento: solo letras y espacios (es lo único que se escribe a mano).
2. Elegí cómo se **repite** (fecha única, cada X días, cada X meses o fechas específicas) y la fecha en el calendario.
3. Apretá **Agregar**.

Aparece un chip con la cuenta regresiva, con color rojo, ámbar o verde según cuánto falte. Hacé clic en un chip para
editarlo (**Guardar**) o eliminarlo (**Eliminar**); **Descartar** cancela la edición. Una vez creado, también lo
consultás desde la consola: `python -m pcounter <nombre>`.

`--demo` es solo para mirar cómo se ve la app con datos: trabaja sobre una base temporal que se descarta al cerrar
(la ventana lo indica en el título), así que **nunca se mezcla con tus contadores reales**.

## Gestionar contadores desde la consola
Además de la ventana, se puede agregar, modificar y eliminar contadores con flags de acción sobre el nombre
(no son subcomandos, así que ningún nombre de contador queda «reservado»). **El nombre del contador va siempre
primero** y después las opciones: `pcounter NOMBRE --add ...`.
```
python -m pcounter "Vacaciones" --add --once 10/01/2027
python -m pcounter "Pago de tarjeta" --add --every-months 1 --start 15/12/2026
python -m pcounter "Service del auto" --add --every-days 180 --start hoy
python -m pcounter "Feriados puente" --add --dates 08/12/2026,25/12/2026,01/01/2027

python -m pcounter "Vacaciones" --edit --rename "Vacaciones de verano"
python -m pcounter "Vacaciones" --edit --once 20/01/2027
python -m pcounter "Vacaciones" --edit --start 30/11/2026   # solo cambia la fecha, conserva tipo e intervalo
python -m pcounter "Vacaciones" --delete            # pide confirmación; con --yes no
```
| Repetición | Opción |
|---|---|
| Fecha única | `--once FECHA` |
| Cada N días | `--every-days N --start FECHA` |
| Cada N meses | `--every-months N --start FECHA` |
| Fechas específicas | `--dates FECHA,FECHA,...` (separadas por comas, sin espacios) |

- Las fechas se escriben `DD/MM/AAAA`, `AAAA-MM-DD` o `hoy`. En `--dates` van separadas por **comas, sin espacios**
  (`--dates 08/12/2026,25/12/2026`), para no confundirlas con el nombre ni con `--start`.
- **Nombres:** solo letras del alfabeto español (`A-Z`, `Ñ`, vocales con tilde y `Ü`) y espacios entre palabras; no se
  aceptan números ni símbolos (`-`, `/`, `,`...). Así un nombre nunca se confunde con una opción ni con una fecha, y
  puede ir siempre primero. Si el nombre no es válido, el mensaje indica qué caracteres sobran.
- `--edit` acepta `--rename NUEVO`, `--start FECHA` y/o una repetición nueva, y completa lo que falte con lo que el
  contador ya tiene:
  - `--start FECHA` solo cambia la fecha (la de una fecha única, o la fecha inicial de un «cada N»), conservando tipo e
    intervalo.
  - `--every-days N` / `--every-months N` sin `--start` conservan la fecha actual: sirve para cambiar solo el intervalo
    o para convertir una fecha única en recurrente.
  - `--once` y `--dates` reemplazan la repetición por completo. Un contador de fechas específicas no tiene una fecha
    inicial: para cambiarlo usá `--dates` (o `--start` junto con `--every-days` / `--every-months`).
- `--edit` y `--delete` exigen el **nombre exacto** (sin distinguir mayúsculas): no aceptan prefijos, para no tocar el
  contador equivocado (si te equivocás, sugiere el nombre correcto). Consultar sí acepta un prefijo único.
- `--delete` pregunta `[s/N]`. Sin terminal interactiva (por ejemplo en un script) no borra a menos que pases `--yes`.
- Si la ventana está abierta, los cambios hechos desde la consola (altas, bajas y modificaciones) aparecen solos en
  alrededor de un segundo. Si justo estabas editando el contador que se eliminó, la ventana descarta la edición y te
  avisa.

### Contadores de fechas específicas: ver, agregar y quitar una fecha
En la ventana se agrega o quita una fecha con un clic («+» y «Quitar seleccionada»). En la consola es lo mismo, sin
tener que volver a escribir la lista completa:
```
python -m pcounter "Feriados puente" --full                       # ver todas sus fechas
python -m pcounter --list --full                                  # todos los contadores, con todas sus fechas
python -m pcounter "Feriados puente" --edit --adddate 05/01/2027  # agrega UNA fecha
python -m pcounter "Feriados puente" --edit --deldate 25/12/2026  # quita UNA fecha
python -m pcounter "Feriados puente" --edit --deldate 25/12/2026 --adddate 26/12/2026   # mueve una fecha
python -m pcounter "Feriados puente" --edit --dates 08/12/2026,25/12/2026               # reemplaza TODAS
```
- `--full` agrega las fechas al final de cada fila (separadas por comas, **listas para pegar en `--dates`**) o a la
  consulta de un solo contador; con `--json` suma el campo `dates`. Los demás tipos de contador no cambian.
- `--adddate` y `--deldate` reciben **una** fecha cada uno y se pueden usar juntos (primero quita, después agrega).
  Se pueden combinar con `--rename`, pero no con `--dates`, `--once`, `--every-days`, `--every-months` ni `--start`.
- Funcionan igual que la ventana: agregar una fecha que ya estaba no hace nada (avisa «Sin cambios»), y no se puede
  dejar al contador sin fechas (para eso está `--delete`). Quitar una fecha que no existe es un error que lista las
  que sí tiene.
- Solo sirven con contadores de fechas específicas; en otros tipos el error indica usar `--dates` para cambiar de tipo.

## Códigos de salida
`0` ok · `1` no encontrado/datos inválidos/operación cancelada · `2` uso incorrecto (opciones mal combinadas, fecha
ilegible) · `3` error de almacenamiento · `4` sin entorno gráfico.

## Dónde se guardan los datos
En un único archivo SQLite:
`~/.local/share/pcounter/` (Linux) · `%APPDATA%\pcounter\` (Windows) · `~/Library/Application Support/pcounter/` (macOS).
Se puede cambiar con la variable `PCOUNTER_HOME` o con `--db RUTA`.

Junto al título, la ventana indica qué base estás usando: **«Mis contadores - default»** para la base por defecto,
o el nombre del archivo (sin carpeta ni extensión) si elegiste otra con `--db`, por ejemplo
**«Mis contadores - trabajo»** con `--db ~/trabajo.db`. Con `--demo` muestra «demo».

### Empezar de cero
Para volver al estado de primer uso, cerrá la app y borrá el archivo de datos (y sus auxiliares `-wal` / `-shm`):
```
rm ~/.local/share/pcounter/pcounter.db*          # Linux
del "%APPDATA%\pcounter\pcounter.db*"            # Windows (cmd)
```

## Arquitectura
```
presentation  ──►  application  ──►  domain  ◄──  infrastructure
(CLI, GUI/MVP)     (EventService)    (reglas)     (SQLite, rutas)
```
La flecha indica "depende de": el dominio no importa nada de las demás capas. `bootstrap.py` es la
única raíz de composición que conoce las clases concretas.

| Patrón | Dónde |
|---|---|
| Repository (puerto + adaptador) | `domain/repository.py` · `infrastructure/sqlite_repository.py` |
| Strategy | `domain/recurrence.py` (una clase por tipo de repetición) |
| Factory | `RecurrenceFactory` |
| Service layer / casos de uso | `application/service.py` |
| Dependency Injection | `bootstrap.py`, constructores con interfaces |
| MVP (vista pasiva) | `presentation/gui/presenter.py` + `main_window.py` |
| Value Object / Entity inmutable | `Countdown`, `Event`, `RuleParts`, `RagPolicy` |
| Clock abstraction | `application/clock.py` |
| Migraciones versionadas | `infrastructure/migrations.py` (`PRAGMA user_version`) |

## Tests
```
python -m unittest discover -s tests -t .
```
Los repositorios se prueban con un mismo contrato contra la versión en memoria y la de SQLite.
El test de la ventana se omite solo si no hay entorno gráfico.
