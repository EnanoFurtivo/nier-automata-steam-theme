# Tema NieR:Automata — tests, pulido visual y publicación en GitHub

Fecha: 2026-12-13 · Estado: aprobado por el usuario

## Intención

El tema de CSS Loader `NieR-Automata` (v1.0, en `~/homebrew/themes/NieR-Automata`) ya viste todo el
modo juego de Steam. El usuario quiere llevarlo a un desarrollo serio, con tests primero, para tener
confianza en que sigue andando después de cada actualización de Steam y poder tocarlo sin miedo a
romperlo. Además pidió una tanda de arreglos visuales, una revisión visual minuciosa hecha por varios
revisores en paralelo, y subirlo a GitHub como repo **público**.

## Objetivos

1. Suite de tests con la biblioteca estándar de Python (`unittest`), en dos niveles:
   - **Sin Steam** (corre siempre, rápido): el script de build, `theme.json`, el CSS generado.
   - **Contra el Steam real** (solo cuando se pide explícitamente): que las clases de Steam que usa
     el tema sigan existiendo y que las pantallas clave tengan los estilos esperados.
2. Arreglos visuales pedidos por el usuario (detalle abajo), cada uno con su test escrito antes.
3. Revisión visual minuciosa de todas las pantallas por varios revisores en paralelo, y corrección
   de los defectos que encuentren, también test primero.
4. Repo git en la carpeta del tema, subido a GitHub como repo público, sin nada personal.

## No-objetivos

- Rehacer el tema desde cero. El CSS existente se escribió antes que los tests y ya fue validado en
  la tele: se fija con tests de caracterización (que deben pasar de entrada) y todo cambio o arreglo
  nuevo va estrictamente test primero (rojo → verde).
- Comparación de capturas contra imágenes de referencia (opción C descartada: reloj, carátulas y
  novedades cambian a diario y darían falsas alarmas).
- Tematizar las notificaciones emergentes (ventana `notificationtoasts`) o el popin de volumen,
  salvo que la revisión visual lo marque como defecto.
- Publicar en la tienda de deckthemes: solo con permiso explícito.

## Anti-objetivos (sería un fracaso aunque "funcione")

- Tocar archivos de Steam o de otros plugins. Todo vive en la carpeta del tema; desactivarlo en
  CSS Loader deja Steam como antes.
- Tests que dejen el Steam del usuario en otro estado: cada test que cambie una opción del tema o
  navegue debe restaurar la opción y volver a la pantalla de inicio al terminar.
- Que entre al historial de git algo personal o con derechos de terceros (ver "Repo público").
- Instalar dependencias en el sistema (no hay pytest; no se instala).

## Restricciones y contexto técnico

- Máquina: CachyOS Handheld Edition, Steam en modo juego en una tele 4K (1500×844 px CSS a DPR 2,56).
  Los tests contra Steam y las capturas toman la pantalla. **Decisión del usuario:** alcanza con
  avisarle por mensaje y arrancar enseguida, sin esperar respuesta; la tele está disponible ya.
- Steam expone el depurador CEF en `http://localhost:8080`. Ventanas: `Modo Big Picture de Steam`,
  `QuickAccess_uid2`, `MainMenu_uid2`, `notificationtoasts_uid2`, `SharedJSContext`.
- Desde `SharedJSContext`: `DFL.Navigation.{Navigate, OpenMainMenu, OpenQuickAccessMenu,
  CloseSideMenus, OpenPowerMenu}`, `DFL.QuickAccessTab`, y el backend de CSS Loader vía
  `DeckyBackend.call('loader/call_legacy_plugin_method', 'CSS Loader', método, args)` con
  `reset`, `set_theme_state`, `set_patch_of_theme{themeName, patchName, value}`,
  `get_last_load_errors`. Teclado virtual: `SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager`.
  `OpenQuickAccessMenu(tab)` no siempre cambia de pestaña (Decky recuerda la última): navegar el
  riel con teclas en la ventana `QuickAccess_uid2`.
- Capturas compuestas: `gamescopectl screenshot <ruta>` (3840×2160). Las capturas por CDP solo ven
  una ventana.
- Hay herramientas de desarrollo prototipo (cliente CDP sin dependencias, volcado de DOM con nombres
  legibles, búsqueda hash→nombre, capturas, freeze de animaciones) en el scratchpad de la sesión;
  se migran al repo en `dev/tools/` sin rutas absolutas (host/puerto configurables, rutas relativas
  a la raíz del tema).
- CSS Loader: manifest 9; las opciones checkbox usan valores "Yes"/"No"; los dropdowns mapean cada
  valor a archivos e inyecciones por pestaña. Traduce `.modulo_Clase` y `[class*="..."]` (comillas
  dobles) a hashes; `[class~='...']` con comillas simples no se traduce.
- El Steam instalado (rama estable) va atrasado respecto de `css_translations.json`: algunas clases
  usan el penúltimo hash. `dev/build.py` ya emite `:is(.nombre,[class~='hashAnterior'])`.
- Clases de plugins de terceros que el tema estiliza: ProtonDB Badges (`.protondb-grid-dot` con
  `data-status` = `working` | `not_working` | `unknown` y estilos inline; `.protondb-decky-indicator`
  con variantes por nivel, `-info-button`, `-submit-button`). Los estilos inline solo se pisan con
  `!important`.

## Enfoques considerados

**Alcance de los tests contra Steam** (lo eligió el usuario):
- A. Solo tests sin Steam. Rápidos, pero no detectan que una actualización de Steam rompió el tema.
- **B. A + tests contra el Steam real a pedido. Elegido**: detecta lo que de verdad rompe un tema
  (clases renombradas) y verifica estilos clave, sin el ruido de comparar imágenes.
- C. B + comparación de capturas. Descartado por falsas alarmas.

**Modo "Paleta NieR" de carátulas:**
- **Filtro SVG en una URL `data:` (`feColorMatrix` a luminancia + `feComponentTransfer` con tabla de
  colores de la paleta). Elegido**: verificado en la tele (prueba temporal ya retirada), da un mapa
  de gradiente real con varios tonos y se aplica con una sola propiedad `filter`.
- Capas con `mix-blend-mode` sobre el contenedor de la imagen: más frágil (requiere pseudo-elementos
  en contenedores que Steam ya usa) y solo aproxima una rampa de dos tonos.

**Revisión visual en paralelo:**
- **Captura centralizada + revisores que solo miran. Elegido**: hay un solo Steam; varios agentes
  navegando a la vez se pisarían.
- Revisores que navegan por su cuenta: descartado por lo anterior.

## Lo decidido

### 1. Tests sin Steam

- Ubicación: `tests/` en la raíz del tema; se corren con `python3 -m unittest` desde la raíz.
- `dev/build.py`: tests de unidad sobre la transformación de selectores (traducción a
  `:is(.nombre,[class~='hashAnterior'])` solo cuando corresponde, que no toque declaraciones ni
  reglas `@`, eliminación de comentarios, aviso de nombres con forma de clase de Steam que no están
  en las traducciones). El build debe poder recibir rutas de entrada/salida y de traducciones para
  testearlo con datos de prueba (refactor permitido con los tests de caracterización en verde).
- `theme.json`: es JSON válido, manifest 9; cada archivo en `inject` y en cada valor de opción
  existe; las pestañas usadas son nombres válidos de CSS Loader o grupos definidos en `tabs`; cada
  `default` está entre los valores; los checkbox tienen exactamente "Yes"/"No".
- CSS generado: `css/` coincide byte a byte con lo que produciría el build desde `dev/src/` (detecta
  "edité `css/` a mano" o "olvidé correr el build"); llaves balanceadas; todo `url(...)` apunta a un
  archivo existente dentro del tema; no quedan nombres sin traducir.
- Si el archivo de traducciones de CSS Loader no está en la máquina, los tests que lo necesitan se
  saltean con un mensaje claro (para que el repo sea usable por terceros).

### 2. Tests contra Steam (solo a pedido)

- Se activan con una variable de entorno (p. ej. `NIER_LIVE=1`); sin ella se saltean.
- **Salud del tema**: CSS Loader reporta el tema activo y `get_last_load_errors` vacío.
- **Clases vigentes**: por cada `modulo_Clase` que usan los fuentes, al menos uno de sus hashes
  (último o anterior) existe en las hojas de estilo que Steam tiene cargadas en las ventanas
  relevantes. No navega. Si algún módulo carga su CSS de forma diferida, ese caso se resuelve
  comprobando presencia en el DOM durante el recorrido de pantallas.
- **Recorrido de pantallas** con aserciones de estilos computados: menú principal, acceso rápido
  (configuración rápida y Decky), inicio, biblioteca, página de juego, configuración, búsqueda con
  teclado virtual, menú contextual, diálogo de información (F4 en Configuración → Pantalla) y menú
  de apagado. Por pantalla: fondo de papel, opción enfocada en tinta con texto claro, sin azules de
  Steam en los elementos clave, y lo específico de cada arreglo nuevo.
- Para estados que no se pueden provocar a demanda (p. ej. conexión por cable vs. Wi-Fi, estados de
  ProtonDB) se insertan elementos sintéticos en el documento de Big Picture durante el test y se
  quitan al final.
- Restauran opciones y pantalla al terminar, aunque el test falle.

### 3. Arreglos visuales pedidos (cada uno test primero)

1. **Indicador rápido de ProtonDB** en carátulas: de círculo negro con átomo verde a cuadrado de
   papel con marco de tinta y átomo en tinta; `not_working` en rojo de la paleta (`--nier-red`),
   `unknown` en tinta apagada. Misma familia visual para la insignia de nivel de la página del juego
   (`.protondb-decky-indicator` y sus botones).
2. **Ícono de compatibilidad con control dentro de las carátulas**
   (`appportrait_ControllerSupportIcon`, `appportrait_SteamDeckCompatIcon` /
   `_LnXLZIZz_SteamDeckCompatIcon`): ficha en tinta legible sobre cualquier carátula, sin el azul.
3. **Scanlines que escalan con la resolución**: período y grosor proporcionales a la altura de la
   pantalla (unidades `vh` o equivalente), de modo que en 4K las líneas tengan varios píxeles físicos
   de grosor; más opacas que ahora. La opción pasa de checkbox a **dropdown No / Suaves / Marcadas**
   (**por defecto Marcadas**, decisión del usuario: más notables que ahora). Test: grosor de línea en píxeles físicos ≥ un mínimo
   a la DPR actual y proporcional al alto de la ventana.
4. **Interruptores consistentes**: el mismo marco completo y el mismo cuadrado sólido en ambos estados;
   solo cambian la posición del cuadrado y el relleno del riel, como en los sliders:
   apagado `[■    ]`, encendido `[▒▒▒▒■]`. Con foco se invierten igual que el resto de la fila.
   Aplica a Configuración, acceso rápido y Decky. Test: mismo tamaño de marco y de cuadrado en on/off,
   cuadrado del mismo color, riel lleno solo en on.
5. **Modo Paleta NieR**: la opción "Carátulas en sepia" pasa a **dropdown Carátulas: Color original /
   Sepia / Paleta NieR**, **por defecto Paleta NieR** (decisión del usuario). Paleta = mapa de gradiente a
   tinta `#4e4b42` → tinta suave → panel → papel claro `#dad4bb`. En ambos modos la carátula enfocada
   vuelve a color. Mismos lugares que el sepia actual (carátulas de inicio y biblioteca, búsqueda,
   novedades, carrusel de tienda, cabecera de la página de juego).
6. **Ícono de red por cable**: si el ícono de red del encabezado (y del acceso rápido, si aparece) es
   el de cable (SVG de Steam con un solo `path`; el de Wi-Fi tiene cuatro), se reemplaza por el ícono
   `network-wired-activated` de KDE Breeze, en tinta (invertido con foco), con la técnica de máscara
   que usa el tema "Ethernet Icon" del usuario. El SVG se copia al tema (`icons/`) con su licencia
   LGPL y atribución. Wi-Fi no cambia.

### 4. Revisión visual minuciosa

**Cobertura del 100% (pedido explícito del usuario: "no se te puede pasar nada").** Un recorrido
automático (`dev/tools/`) navega todo y saca capturas 4K (más copia reducida para lectura), con y
sin foco, y con cada opción del tema en sus valores:

- cada entrada del menú principal;
- cada página de Configuración y, dentro de cada página, **cada desplegable abierto** con su lista
  visible;
- cada pestaña del acceso rápido y el panel de cada plugin de Decky (SteamGridDB, ProtonDB Badges,
  Audio Loader, CSS Loader), con sus desplegables y subpáginas;
- cada pestaña de la biblioteca y de la página de juego; cada submenú de los menús contextuales;
- el teclado virtual en sus modos (letras, símbolos, emojis), búsqueda, Multimedia, Descargas,
  Amigos y chat, menú de apagado.

**Los cinco objetivos de la revisión** (pedido del usuario):
1. **Nada sin tematizar**: ningún elemento con el estilo original de Steam (fondos oscuros, azules,
   blancos puros, bordes redondeados, sombras modernas).
2. **Errores obvios**: líneas o reglas que no se conectan, textos que se salen de botones o se
   cortan, superposiciones, elementos desalineados.
3. **Coherencia de color**: hoy hay paneles amarillentos, otros blancos y otros grises. Todo debe
   salir de la paleta del tema (papel, papel claro, panel, tinta, tinta suave, rojo de alerta) con
   reglas claras de qué tono usa cada tipo de superficie; se documentan en `base.css` y se aplican
   en todo el tema.
4. **Legibilidad en la tele** (4K a unos 3 m) y **márgenes/paddings** coherentes tras tantos cambios.
5. **Detalles que den vida**: agregar los detalles propios de la UI de NieR que faltan (a definir
   por la revisión y proponer al usuario), y **rehacer las animaciones de glitch**: hoy se ven
   lentas; deben ser más rápidas, más nítidas y más ricas (desplazamiento por franjas, separación de
   color breve), sin molestar al navegar rápido con el control y respetando la opción
   "Glitch al enfocar".

Reglas de seguridad (es el Steam real del usuario):
- los desplegables se abren y se cierran con B/Esc sin elegir nada; ningún valor ni interruptor
  cambia;
- los botones que abren un diálogo con "Cancelar" se abren y se cancelan;
- los botones que actúan en el acto (buscar actualizaciones, apagar, formatear, etc.) no se tocan;
- la Tienda es una página web dentro de Steam y queda fuera de alcance del tema.

El recorrido genera un **informe de cobertura**: todo lo visitado (con su captura) y todo lo que no
se abrió, con el motivo. Ese informe es parte de lo que se entrega.

- Entre tandas de trabajo, la carpeta del tema (que es el tema vivo) queda siempre en el último
  estado con todos los tests en verde, recargado en CSS Loader: la tele nunca queda mostrando un
  estado a medio hacer. *(decisión de quien diseña)*
- Cuatro revisores en paralelo (subagentes), cada uno con una zona: (a) menú principal y acceso
  rápido, (b) inicio, biblioteca y búsqueda, (c) página de juego, menús contextuales y diálogos,
  (d) configuración y teclado. Solo miran las capturas (pueden leer DOM y estilos por CDP, sin
  navegar). Lista de control: colores de Steam sin cambiar (azul, blanco, negro), textos cortados o
  superpuestos, alineación y márgenes, coherencia de cuadrados/cursor/separadores/reglas, íconos poco
  visibles, contraste y legibilidad a 3 m en 4K, estados de foco claros, efecto de cada opción.
- Cada hallazgo: captura, lugar, qué está mal, severidad, y si es **defecto** o **gusto**. Los
  defectos se corrigen test primero; los de gusto se le listan al usuario para que decida.
- Después de corregir, se recaptura y un revisor nuevo verifica.

### 5. Repo y GitHub (pensado para ser público)

- Repo git en la propia carpeta del tema (CSS Loader la sigue leyendo). Primer commit: el estado
  actual v1.0 más `.gitignore`, **sin la carpeta `screenshots/` actual** (muestra el avatar del
  usuario y de sus amigos); el README queda sin imágenes hasta que se rehacen en modo privacidad.
  *(decisión de quien diseña)* El trabajo va en una rama y se integra a `main` al final.
- `.gitignore`: `config_USER.json`, `__pycache__/`, capturas crudas y temporales.
- Nunca al repo: música o sonidos (packs de Audio Loader), assets del juego, datos del usuario.
- Capturas del README sacadas en "modo privacidad": el script inyecta temporalmente un estilo que
  oculta el avatar del usuario y los de sus amigos (no forma parte del tema). Las carátulas de la
  biblioteca sí se ven.
- Licencias: el tema sale con **licencia MIT** (decisión del usuario), archivo `LICENSE` en la raíz;
  tipografías OFL (ya incluidas) e ícono de KDE LGPL con atribución, cada uno con su licencia.
- Firma de los commits (decisión del usuario): usuario de GitHub con el correo privado de GitHub
  (`…@users.noreply.github.com`), configurados solo en este repo. Se obtienen con `gh` después de
  `gh auth login`; hasta entonces se usa una firma provisoria local que se reescribe antes del
  primer push (nada se publica antes).
- Subida con `gh` como repo **público desde el inicio** (decisión del usuario; nombre
  `nier-automata-steam-theme`, cuenta del usuario). Por eso, antes de **cada** push corre una
  verificación de privacidad automática que falla si encuentra: `config_USER.json`, audio
  (`.mp3`, `.ogg`, `.wav`, `.flac`), el correo personal del usuario o rutas absolutas de su máquina
  en cualquier archivo o en el historial, firmas de commit que no sean la noreply, o capturas que no
  vengan del modo privacidad. Publicarlo en la tienda de deckthemes, solo con permiso explícito.

## Lo que queda a criterio de quien lo construya

- Estructura interna de los tests y de `dev/tools/`, nombres de archivos y de la variable de entorno.
- Valores exactos (períodos y opacidades de scanlines, tamaños de fichas, umbrales de los tests),
  ajustados mirando capturas 4K reales.
- Cómo comprobar "clases vigentes" frente a CSS cargado de forma diferida.
- Mensajes de commit y granularidad de los commits.

## Pendiente del usuario

- Correr `gh auth login` en algún momento antes de subir el repo.
