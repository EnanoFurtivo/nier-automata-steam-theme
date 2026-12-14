# Tema NieR:Automata — tests, pulido y repo público · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Poner el tema bajo tests (sin Steam y contra el Steam real), aplicar los seis arreglos visuales, rehacer el glitch, unificar colores, revisar el 100% de la UI con revisores en paralelo y publicarlo en un repo público sin nada personal.

**Architecture:** El tema sigue siendo CSS generado por `dev/build.py` desde `dev/src/`. Se agregan `tests/` (unittest, sin Steam) y `tests/live/` (contra el depurador CEF, solo con `NIER_LIVE=1`), y `dev/tools/` (cliente CDP, helpers de Steam, crawler de cobertura, control de privacidad). Cada cambio visual se escribe primero como test vivo que falla.

**Tech Stack:** Python 3.14 stdlib (`unittest`, `json`, `socket`, `http.client`), CSS para CSS Loader (manifest 9), SVG inline en `data:` URL, `gamescopectl`, `gh`, git.

**Spec:** `docs/superpowers/specs/2026-12-13-tests-y-pulido-design.md` (leerlo antes de cada tarea).

## Global Constraints

- Todo cambio vive en `~/homebrew/themes/NieR-Automata` (raíz del repo, en adelante `$T`). Nunca tocar archivos de Steam, de Decky ni de otros plugins (sí leerlos).
- Nada se instala en el sistema; solo stdlib de Python.
- `css/` se genera con `python3 dev/build.py`; nunca editar `css/` a mano. Después de cambiar `dev/src/` o `theme.json`: build + recargar con el método `reset` de CSS Loader.
- Paleta: papel `#d3cfb9`, papel claro `#dad4bb`, panel `#c8c3ac`, panel hondo `#bcb7a0`, tinta `#4e4b42`, tinta suave `#57534a`, tinta apagada `#858170`, rojo `#b0483a`.
- Opciones nuevas por defecto: Scanlines = **Marcadas**; Carátulas = **Paleta NieR**.
- Tests vivos: avisar al usuario por mensaje y arrancar sin esperar (decisión del usuario). Restaurar opciones y volver a `/library/home` en `tearDown`/`finally`, aunque fallen.
- Entre tareas, el tema cargado en la tele queda en el último estado con todos los tests en verde.
- Repo **público**: nunca commitear `config_USER.json`, audio, el correo personal del usuario, rutas absolutas de su máquina (`/home/…`, `/tmp/claude-…`), ni capturas fuera del modo privacidad. Firma de commits: `EnanoFurtivo <31115763+EnanoFurtivo@users.noreply.github.com>` (configurada solo en este repo; `gh` ya está logueado).
- Mensajes de commit con las líneas de atribución que indique la sesión.
- Comandos de test: `python3 -m unittest discover -s tests -t .` (sin Steam) y `NIER_LIVE=1 python3 -m unittest discover -s tests/live -t .` (vivo), siempre desde `$T`.
- Prototipos de las herramientas (`cdp.py`, `dom.py`, `classcheck.py`): el controlador indica su ubicación local en la tarea que los necesita; son referencia, no se copian rutas absolutas.

## Review Focus

1. Un test vivo que falla a mitad de camino deja una opción del tema cambiada o un menú abierto → debe restaurar todo igual.
2. El crawler, al abrir un desplegable, podría elegir un valor con A/Enter por error → solo abre con Enter sobre el desplegable y cierra con Esc; un test con un desplegable sintético verifica que el valor no cambia.
3. Steam actualiza y un módulo carga su CSS de forma diferida → el test de clases vigentes no debe dar falso rojo: cae a presencia en DOM tras el recorrido.
4. El control de privacidad debe mirar el historial completo, no solo el árbol actual.
5. Con "Glitch al enfocar" en No, ninguna animación nueva puede seguir corriendo.

---

### Task 1: Repo, licencia y línea base

**Files:** Create `$T/.gitignore`, `$T/LICENSE`. Modify `$T/README.md` (quitar las imágenes; sección Licencia).

- [ ] **Step 1:** `git init -b main` en `$T`; `git config user.name EnanoFurtivo` y `git config user.email 31115763+EnanoFurtivo@users.noreply.github.com`, solo en este repo.
- [ ] **Step 2:** `.gitignore` con: `config_USER.json`, `__pycache__/`, `*.pyc`, `screenshots/`, `.shots/`, `*.mp3`, `*.ogg`, `*.wav`, `*.flac`. (`screenshots/` se des-ignora en la Task 16 con `!screenshots/*.jpg` cuando existan las de modo privacidad.)
- [ ] **Step 3:** `LICENSE` MIT, `Copyright (c) 2026 EnanoFurtivo`. README: quitar imágenes, agregar “Licencia: MIT; tipografías OFL; ícono de red LGPL (KDE Breeze)”.
- [ ] **Step 4:** Verificar: `git status --porcelain` no lista `config_USER.json` ni `screenshots/`; no hay rutas `/home/…` ni datos personales en archivos versionados.
- [ ] **Step 5:** Commit en `main` (“Tema NieR:Automata v1.0”). Crear rama `tests-y-pulido`.

### Task 2: Build testeable + tests de caracterización

**Files:** Modify `dev/build.py`. Create `tests/__init__.py`, `tests/helpers.py`, `tests/test_build.py`, `tests/fixtures/translations.json`.

**Interfaces — Produces:**
- `dev/build.py`: `load_lists(path: str) -> dict[str, list[str]]`, `previous_hash(vals: list[str]) -> str | None`, `transform(css: str, by_name: dict, used: set, unknown: set) -> str`, `build(src: str, out: str, translations: str) -> BuildResult` con `BuildResult(files: int, used: set[str], unknown: set[str])`; `main()` sigue funcionando sin argumentos con las rutas actuales. Constante `DEFAULT_TRANSLATIONS` = `../css_translations.json` relativo a la raíz del tema.
- `tests/helpers.py`: `THEME: Path`, `TRANSLATIONS: Path` (la real), `require_translations(testcase)` que llama `skipTest("css_translations.json de CSS Loader no está instalado")` si falta.

- [ ] **Step 1: Tests (deben pasar con el código actual tras exponer `build`)** en `tests/test_build.py` usando el fixture (lista `["_uidA_Item","mainmenu_Item","_2w9TpQwxU7vcwaAbf3KGv_","_3TbvLZfoYI3lK7T5Ry3D1y"]` y otra de un solo valor):
  - `test_emits_previous_hash_fallback`: `.mainmenu_Item{}` → contiene `:is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_'])`.
  - `test_no_fallback_when_single_value`.
  - `test_declarations_untouched`: `a{background:url(x.mainmenu_Item.png);transition:.5s}` sale igual en la declaración.
  - `test_at_rules_untouched`: prelude de `@media` y `@keyframes` no se transforma.
  - `test_comments_stripped`.
  - `test_unknown_steamlike_name_reported`: `.foo_Bar{}` → `unknown == {"foo_Bar"}`; `.Panel` no se reporta.
  - `test_previous_hash_rejects_friendly_and_readable_forms`: `previous_hash` devuelve `None` para `mainmenu_Item` y `mainmenu_Item_2w9Tp` como penúltimo.
- [ ] **Step 2:** Correr; esperado FAIL solo por `build`/firmas nuevas inexistentes.
- [ ] **Step 3:** Refactor de `build.py` a las firmas de Interfaces sin cambiar la salida.
- [ ] **Step 4:** `python3 -m unittest tests.test_build -v` PASS, y `python3 dev/build.py && git diff --exit-code css/` (salida byte a byte idéntica).
- [ ] **Step 5:** Commit.

### Task 3: Tests de manifiesto y de CSS generado

**Files:** Create `tests/test_manifest.py`, `tests/test_css_output.py`.

**Interfaces — Consumes:** `build()` (Task 2), `tests/helpers.py`.

- [ ] **Step 1: Tests**
  - manifest: `test_valid_json_and_manifest_9`; `test_inject_files_exist`; `test_patch_files_exist` (todo archivo de cada valor de cada opción y de `components`); `test_tabs_valid` (cada pestaña ∈ {`bigpicture`,`QuickAccess`,`MainMenu`,`notificationtoasts`,`bigpictureoverlay`} ∪ claves de `tabs`); `test_defaults_in_values`; `test_checkbox_values_yes_no` (tipo `checkbox` ⇒ valores exactamente `{"Yes","No"}`).
  - css: `test_css_up_to_date` (build a un `TemporaryDirectory` y comparar byte a byte con `css/`); `test_braces_balanced`; `test_urls_resolve` (cada `url(...)` no `data:` que empiece con `/themes_custom/NieR-Automata/` existe en el tema); `test_no_unknown_names` (`BuildResult.unknown` vacío).
- [ ] **Step 2:** Correr; esperado PASS (caracterización). Si algo falla, es un defecto real: arreglarlo en esta tarea.
- [ ] **Step 3:** Commit.

### Task 4: Herramientas de desarrollo y base de tests vivos

**Files:** Create `dev/tools/__init__.py`, `dev/tools/cdp.py`, `dev/tools/steam.py`, `dev/tools/names.py`, `tests/live/__init__.py`, `tests/live/base.py`, `tests/live/test_harness.py`.

**Interfaces — Produces:**
- `cdp.py`: `targets(host="localhost", port=8080) -> list[dict]`; `class Page(title_rx: str)` con `.eval(js: str, await_promise=False) -> Any` (lanza `CDPError` si la evaluación tira excepción), `.key(name: str)` (`up,down,left,right,enter,esc,tab,f3,f4,f9`), `.screenshot(path: str, scale=1)`; cliente WebSocket propio sin dependencias (basado en el prototipo).
- `steam.py`: `BP="Modo Big Picture de Steam"`, `SHARED="SharedJSContext"`, `QAM="QuickAccess_uid2"`, `MAINMENU="MainMenu_uid2"`; `navigate(path)`, `open_main_menu()`, `open_qam()`, `close_side_menus()`, `css_loader(method: str, **args) -> dict`, `reload_theme()`, `get_patch(name) -> str` (lee `config_USER.json`), `patch(name, value)` context manager que fija una opción y restaura la anterior al salir, `wait_for(page, js, timeout=5) -> Any`, `gamescope_shot(path)` (4K) y `focused(page) -> dict` (clase, texto, rect del `.gpfocus`).
- `names.py`: `hashes_for(friendly: str) -> list[str]` (último y anterior) y `selector(friendly_css: str) -> str` (traduce `.modulo_Clase` a `:is(.h1,.h2)` para `querySelector` en vivo).
- `tests/live/base.py`: `class LiveTestCase(unittest.TestCase)`: se saltea sin `NIER_LIVE=1` o si `targets()` falla; `setUpClass` exige tema activo; `tearDown` cierra menús, Esc×2, `navigate("/library/home")`. Helpers `computed(page, friendly_selector, props) -> list[dict]` y `assertColorClose(rgb_str, hex, tol=6)`.

- [ ] **Step 1: Test** `tests/live/test_harness.py::test_theme_loaded_without_errors`: `css_loader("get_last_load_errors")["fails"] == []` y el tema `NieR-Automata` figura activo.
- [ ] **Step 2:** Sin `NIER_LIVE` → “skipped”; con `NIER_LIVE=1` antes de escribir las herramientas → error de import.
- [ ] **Step 3:** Implementar las herramientas.
- [ ] **Step 4:** Avisar al usuario; `NIER_LIVE=1 python3 -m unittest tests.live.test_harness -v` PASS; suite sin Steam sigue en verde.
- [ ] **Step 5:** Commit.

### Task 5: Tests vivos de caracterización (clases vigentes y pantallas)

**Files:** Create `tests/live/test_classes.py`, `tests/live/test_screens.py`.

**Interfaces — Consumes:** Task 4.

- [ ] **Step 1: Tests**
  - `test_classes.py::test_every_used_class_exists_in_steam_css`: para cada nombre de `BuildResult.used`, algún hash de `hashes_for` aparece en el texto de selectores de las hojas de estilo de `BP`, `QAM` o `MAINMENU`. Los que falten se reintentan contra el DOM tras `test_screens`; solo falla si tampoco aparecen ahí (lista de faltantes en el mensaje).
  - `test_screens.py`, una prueba por pantalla de la spec §2 (menú principal, acceso rápido en Configuración rápida y Decky, inicio, biblioteca, página de juego `/library/app/<primer juego instalado>`, Configuración→Pantalla, búsqueda con teclado, menú contextual F9, diálogo F4, menú de apagado): fondo de la superficie principal ≈ papel o panel; `.gpfocus` con fondo ≈ tinta y color ≈ papel claro; ningún elemento visible del área con fondo `rgb(26,159,255)` ni blanco puro.
- [ ] **Step 2:** Avisar; correr vivo; esperado PASS. Fallos = defectos reales: anotarlos para la Task 13 (no arreglar acá salvo que sea trivial).
- [ ] **Step 3:** Commit.

### Task 6: Indicador de ProtonDB y ícono de control en carátulas

**Files:** Modify `dev/src/library.css`, `dev/src/gamepage.css`. Create `tests/live/test_badges.py`.

- [ ] **Step 1: Tests** (elementos sintéticos insertados en `BP` y quitados en `tearDown`; la estructura copia la real del plugin: `div.protondb-grid-dot[data-status]` con el `style` inline del plugin y su SVG):
  - `test_grid_dot_is_square_paper_chip`: `border-radius == 0px`, fondo ≈ papel claro, borde 1px ≈ tinta, átomo (`circle`, `ellipse`) con `fill`/`stroke` ≈ tinta para `working`.
  - `test_grid_dot_status_colors`: `not_working` → átomo ≈ rojo; `unknown` → ≈ tinta apagada.
  - `test_controller_icon_chip`: en una carátula real de `/library` con `appportrait_ControllerSupportIcon`, su SVG con `fill` ≈ tinta y el ícono de compatibilidad (`_LnXLZIZz_SteamDeckCompatIcon`) sin azul `rgb(26,159,255)`; contenedor `appportrait_SteamDeckCompatIcon` con fondo ≈ papel claro y radio 0.
  - `test_game_page_tier_badge`: `.protondb-decky-indicator` sintético: radio 0, fondo ≈ papel claro, texto ≈ tinta.
- [ ] **Step 2:** Avisar; correr; esperado FAIL (radio 20px, fondo negro, verde).
- [ ] **Step 3:** CSS con `!important` sobre los estilos inline; atributos `[data-status="…"]`.
- [ ] **Step 4:** Build, reload, correr; PASS. Captura 4K de `/library` para mirar.
- [ ] **Step 5:** Commit.

### Task 7: Scanlines que escalan (dropdown No / Suaves / Marcadas)

**Files:** Modify `theme.json`, `dev/src/opt/scanlines-bigpicture.css`, `dev/src/opt/scanlines-menus.css`; Create `dev/src/opt/scanlines-strong.css`. Create `tests/live/test_scanlines.py`; extend `tests/test_manifest.py`.

- [ ] **Step 1: Tests**
  - manifest: `test_scanlines_dropdown`: opción `Scanlines` tipo `dropdown`, valores `["No","Suaves","Marcadas"]`, default `"Marcadas"`.
  - vivo, con `patch("Scanlines", v)`: `test_line_thickness_scales_with_height`: con `Marcadas` y `Suaves`, el grosor de línea en px físicos (`grosor_css * devicePixelRatio`) ≥ 4 en 4K y período ≈ `innerHeight / N` (N constante entre 180 y 240) ±1px; `test_strong_darker_than_soft` (alfa Marcadas > Suaves); `test_off_has_no_overlay`.
- [ ] **Step 2:** Correr; FAIL.
- [ ] **Step 3:** Período/grosor con `calc(100vh / N)` vía variables `--nier-scan-period` / `--nier-scan-line` / `--nier-scan-alpha`; Suaves = la base, Marcadas = archivo extra que sube el alfa. Valores finales afinados mirando una captura 4K a escala 1:1.
- [ ] **Step 4:** PASS; captura 4K recortada 1:1 para el usuario.
- [ ] **Step 5:** Commit.

### Task 8: Interruptores consistentes

**Files:** Modify `dev/src/controls.css`. Create `tests/live/test_toggles.py`.

- [ ] **Step 1: Tests** sobre Configuración→Pantalla (hay toggles en ambos estados) y Configuración rápida del acceso rápido:
  - `test_rail_same_box_on_and_off`: `gamepaddialog_ToggleRail` mismo ancho/alto y borde completo (4 lados, mismo grosor y color) en on y off.
  - `test_knob_identical`: `gamepaddialog_ToggleSwitch` mismo tamaño, fondo ≈ color del texto de la fila, sin borde visible distinto entre estados.
  - `test_knob_position`: off → knob pegado a la izquierda del riel; on → a la derecha.
  - `test_fill_only_when_on`: `ToggleRail::before` con ancho 0/transparente en off y relleno tramado (alfa < 1) en on.
  - `test_focused_row_inverts_consistently`: con el foco en una fila con toggle on y en otra off, colores de riel y knob ≈ papel claro.
- [ ] **Step 2:** FAIL (hoy el knob on es hueco y el borde del riel se corta).
- [ ] **Step 3:** CSS. Respetar `--nier-row-bg`.
- [ ] **Step 4:** PASS + captura.
- [ ] **Step 5:** Commit.

### Task 9: Modo de carátulas (dropdown Color original / Sepia / Paleta NieR)

**Files:** Modify `theme.json`, `dev/src/library.css`, `dev/src/gamepage.css`, `dev/src/keyboard.css` (búsqueda); rename `dev/src/opt/sepia-art.css` → `dev/src/opt/art-sepia.css`; Create `dev/src/opt/art-palette.css`. Tests: extend `tests/test_manifest.py`; Create `tests/live/test_art_modes.py`.

- [ ] **Step 1: Tests**
  - manifest: opción `Carátulas`, `dropdown`, valores `["Color original","Sepia","Paleta NieR"]`, default `"Paleta NieR"`; ya no existe `Carátulas en sepia`.
  - vivo: `test_palette_filter_applied` (carátula no enfocada de inicio y biblioteca: `filter` empieza con `url("data:image/svg+xml`); `test_sepia_filter_applied`; `test_original_has_no_filter`; `test_focused_card_in_color` (en los dos modos, carátula enfocada `filter: none`); `test_hero_follows_mode` (cabecera de página de juego).
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** `--nier-art-filter` / `--nier-hero-filter` definidos por cada archivo de opción. Filtro paleta: `feColorMatrix` a luminancia (0.299/0.587/0.114) + `feComponentTransfer` con tablas que recorren tinta → tinta suave → panel → papel claro (valores de la paleta en 0–1), `color-interpolation-filters='sRGB'`, URL-encoded en `data:`.
- [ ] **Step 4:** PASS + captura de inicio y biblioteca.
- [ ] **Step 5:** Commit.

### Task 10: Ícono de red por cable (KDE Breeze)

**Files:** Create `icons/network-wired.svg` (copia de `/usr/share/icons/breeze/status/22/network-wired-activated.svg`, sin el bloque `<style>` de color), `icons/LICENSE-breeze.txt` (LGPL-3.0-or-later, atribución a KDE Breeze Icons). Modify `dev/src/shell.css`, `dev/src/qam.css`. Create `tests/live/test_network_icon.py`.

- [ ] **Step 1: Tests** (con un clon sintético del ícono del encabezado: `div.header_HeaderItem.header_WirelessIcon > svg` con 1 `path` y otro con 4):
  - `test_wired_icon_replaced`: el SVG de 1 path tiene `mask-image` que contiene `/themes_custom/NieR-Automata/icons/network-wired.svg`, `background-color` ≈ tinta, y su `path` con `display: none`.
  - `test_wifi_untouched`: el de 4 paths sin `mask-image`, paths visibles.
  - `test_focus_inverts`: con `.gpfocuswithin` en el ítem, `background-color` ≈ papel claro.
  - offline (`tests/test_css_output.py` ya cubre `url()` existentes).
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** CSS con `:has(> :last-child:nth-child(1))` como el tema Ethernet Icon, con nombres amigables.
- [ ] **Step 4:** PASS; mirar el ícono real en el encabezado (la conexión actual es por cable).
- [ ] **Step 5:** Commit.

### Task 11: Glitch nuevo

**Files:** Modify `dev/src/base.css` (keyframes), `dev/src/opt/glitch.css`, todos los `animation: var(--nier-glitch) …` (`grep -rn "nier-glitch" dev/src`). Create `tests/live/test_glitch.py`.

**Interfaces — Produces:** variables `--nier-glitch` (nombre de keyframes o `none`), `--nier-glitch-time` (duración), `--nier-glitch-text`; todo uso pasa a `animation: var(--nier-glitch) var(--nier-glitch-time) steps(1,end) 1`.

- [ ] **Step 1: Tests**
  - `test_glitch_fast`: en el ítem enfocado del menú principal, `animationName == "nier-glitch"` y `animationDuration` ≤ `0.16s`.
  - `test_glitch_richer`: la regla `@keyframes nier-glitch` (leída de `document.styleSheets`) tiene ≥ 8 pasos y usa `clip-path` y `translate`; existe separación de color (`text-shadow` en `nier-glitch-text` con un tono rojo y uno frío) que dura ≤ la animación.
  - `test_glitch_off`: con `patch("Glitch al enfocar","No")`, en ítem enfocado de menú, acceso rápido, carátula y fila de Configuración `animationName == "none"`.
- [ ] **Step 2:** FAIL (240ms, 6 pasos).
- [ ] **Step 3:** Keyframes nuevos: cortes por franjas horizontales que saltan rápido (clip-path inset + desplazamiento en x de 2–6px), un parpadeo de separación de color en el texto, cierre limpio. Nada que mueva el layout.
- [ ] **Step 4:** PASS; capturar 3 cuadros con el freeze (`animation-play-state` + `animation-delay` negativo inline) para mostrarle al usuario.
- [ ] **Step 5:** Commit.

### Task 12: Crawler de cobertura del 100%

**Files:** Create `dev/tools/crawl.py`, `dev/tools/privacy_mode.css`, `tests/live/test_crawl_safety.py`.

**Interfaces — Produces:** `python3 -m dev.tools.crawl --out .shots/<fecha> [--privacy] [--only <área>]` → capturas 4K + reducidas (1600) nombradas `<área>/<nn>-<slug>[-foco|-abierto].png`, y `coverage.json` + `coverage.md` con `{visited: [{area, item, shot}], skipped: [{area, item, reason}]}`. `--privacy` inyecta `privacy_mode.css` en `BP`/`QAM`/`MAINMENU` (oculta avatar propio y de amigos con un cuadrado de tinta) y lo quita al terminar.

- [ ] **Step 1: Test de seguridad** `test_dropdown_opened_without_changing_value`: abrir con el crawler un desplegable real de Configuración (p. ej. Pantalla → Resolución), verificar que aparece la lista y, tras Esc, que el valor mostrado es el mismo; `test_never_presses_blocklisted`: la función que decide si activar un control rechaza botones cuyo texto coincide con la lista negra (Apagar, Reiniciar, Suspender, Formatear, Buscar actualizaciones, Cerrar sesión, Cambiar a Escritorio, Desinstalar, Eliminar, Restablecer, Borrar, Reparar…).
- [ ] **Step 2:** FAIL (no existe).
- [ ] **Step 3:** Recorrido (spec §4): menú principal (cada entrada), cada página de Configuración (lista completa leída del DOM) y en cada página: cada fila enfocada, cada `DialogDropDown` abierto con Enter y cerrado con Esc, cada botón que abre un diálogo con “Cancelar” abierto y cancelado; acceso rápido: cada pestaña del riel (navegando con teclas en `QAM`) y cada panel de plugin de Decky con sus desplegables; biblioteca: cada pestaña; página de juego: cada pestaña y cada submenú del menú contextual; teclado en letras, símbolos y emojis; búsqueda; Multimedia; Descargas; Amigos y chat; menú de apagado (solo abrir/cerrar). La Tienda → `skipped` “página web, fuera de alcance”. Cada opción del tema en sus valores sobre inicio, menú y Configuración.
- [ ] **Step 4:** Tests PASS; avisar al usuario (toma la tele 15–30 min); corrida completa; `coverage.md` sin entradas “desconocido”.
- [ ] **Step 5:** Commit (`.shots/` está ignorado).

### Task 13: Revisión visual en paralelo y tríage

**Files:** Create `docs/review/2026-12-13-hallazgos.md`.

- [ ] **Step 1:** Despachar 4 revisores en paralelo (zonas de la spec §4) con: la carpeta de capturas de su zona, `coverage.md`, la paleta, los cinco objetivos de la spec (sin tematizar, errores obvios, coherencia de color, legibilidad 3 m y márgenes, detalles que den vida) y permiso de leer DOM/estilos por CDP sin navegar. Formato de hallazgo: `id, captura, lugar, objetivo (1–5), qué está mal, severidad, defecto|gusto, propuesta`.
- [ ] **Step 2:** Unificar y deduplicar en `docs/review/2026-12-13-hallazgos.md`; definir en `base.css` los tokens de superficie (página = papel, panel/lateral = panel, elevado/campo = papel claro, barra activa = tinta) como parte del objetivo 3.
- [ ] **Step 3:** Mandar al usuario la lista de “gusto” y la propuesta de detalles (objetivo 5) para que elija; los “defecto” siguen sin esperar.
- [ ] **Step 4:** Commit del documento.

### Task 14: Corrección de defectos (iterativa, una tarea por grupo)

**Files:** según hallazgo. Tests: `tests/live/test_review_fixes.py` (o archivos por zona).

- [ ] Por cada grupo de hallazgos “defecto” de una misma zona: test vivo que reproduce el defecto (FAIL) → CSS → PASS → commit. Incluye `test_palette_coherence`: en cada pantalla del recorrido, todo fondo opaco visible pertenece a la paleta (tol. 8) — el test que formaliza el objetivo 3.
- [ ] Luego, los ítems de “gusto” y “detalles” que elija el usuario, con el mismo ciclo.

### Task 15: Verificación final

- [ ] **Step 1:** Suite sin Steam y viva completas en verde (pegar resumen).
- [ ] **Step 2:** Crawler completo de nuevo; un revisor nuevo compara contra `hallazgos.md` y confirma cada defecto cerrado.
- [ ] **Step 3:** Commit de cualquier ajuste.

### Task 16: Capturas públicas, control de privacidad y publicación

**Files:** Create `dev/tools/privacy_check.py`, `tests/test_privacy.py`, `screenshots/*.jpg`. Modify `.gitignore`, `README.md`.

**Interfaces — Produces:** `python3 -m dev.tools.privacy_check` → exit 0 si limpio; revisa árbol + historial completo (`git log -p --all`, autores y committers). Los datos personales a buscar (correo real, nombre, rutas de la máquina) se leen de `dev/tools/privacy_denylist.local` (ignorado por git, uno por línea) y nunca se escriben en archivos versionados; los patrones genéricos (`config_USER.json`, audio, `/home/`, `/tmp/claude-`, autor no-noreply) sí van en el código.

- [ ] **Step 1: Tests** `tests/test_privacy.py` sobre un repo temporal: detecta `config_USER.json`, un `.mp3`, una cadena de una denylist de prueba (correo ficticio), `/home/<usuario>`, `/tmp/claude-`, autor no-noreply, y capturas sin el marcador de modo privacidad (metadato `Comment=nier-privacy` en el JPEG).
- [ ] **Step 2:** FAIL → implementar → PASS.
- [ ] **Step 3:** Capturas del README con `crawl --privacy` (mismas 12 vistas que el README actual), JPEG con el comentario marcador; `.gitignore` → `!screenshots/*.jpg`; README con imágenes de nuevo.
- [ ] **Step 4:** `privacy_check` exit 0 (todas las firmas deben ser la noreply).
- [ ] **Step 5:** Integrar `tests-y-pulido` a `main`; `gh repo create nier-automata-steam-theme --public --source . --push --description "…"`; volver a correr `privacy_check` sobre el remoto clonado en un directorio temporal. Informar la URL.
