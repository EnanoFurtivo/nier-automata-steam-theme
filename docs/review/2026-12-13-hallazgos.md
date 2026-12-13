# Revisión visual 2026-12-13 — hallazgos unificados y lotes de arreglo

Unifica las cuatro revisiones de la Task 13: R1 (Configuración), R2 (QAM, toasts, overlay en juego), R3 (biblioteca, página de juego, menús, teclado) y R4 (amigos y chat, opciones del tema, elementos globales). Cada ítem cita los ids originales (`R1-01`…) y las capturas. Las capturas están en `.shots/2026-12-13/<área>/` (no versionadas). Se citan como `área/NNN`, donde `NNN` es el prefijo numérico del archivo (por ejemplo, `configuracion/048` es `.shots/2026-12-13/configuracion/048-almacenamiento.jpg`).

## Cómo usar este documento

- **Defecto**: se arregla sin preguntar. También cuenta como defecto todo lo que solo lleva una superficie a la dirección de arte aprobada (paleta, foco con barra de tinta, cursor pod, sin marcos de foco).
- **Gusto**: necesita que el usuario elija. Esos ítems están en la sección [Gusto / para el usuario](#gusto--para-el-usuario) y no entran en los lotes.
- **Verificar**: no está claro que sea un fallo del tema. Primero se confirma y después, si corresponde, se arregla. Ver [Verificar / cobertura](#verificar--cobertura).
- Reglas que siguen vigentes en todos los lotes:
  - Visual primero (U14): se cambia `dev/src/*.css`, se corre `python3 dev/build.py`, se recarga con `steam.css_loader('reset')` y se verifica con capturas 4K. No se agregan tests vivos. La suite offline tiene que quedar en verde. Nunca se edita `css/` a mano.
  - Foco: barra de tinta, texto y ■ en crema, sombra `var(--nier-shadow)`. **Sin líneas finas por fuera ni marcos de foco extra** (U16).
  - Las carátulas enfocadas **no** vuelven a color: el filtro Sepia/Paleta NieR se mantiene también con foco (U15).
  - El rojo destructivo se queda en `--nier-red` (U18). Los acentos se usan solo en indicadores chicos (U18: "los acentos están bien así").
  - Las capturas de verificación se toman con `--privacy`. Nunca se publican capturas del recorrido tal cual, porque se ven nombres de amigos.
- Los selectores que figuran son los que dieron los revisores. Los marcados "(verificar por CDP)" son una suposición: hay que confirmar la clase real con la página abierta.

## Tokens de superficie (referencia para los lotes)

Correspondencia entre los roles de superficie y los tokens que ya existen en `dev/src/base.css`. Este documento no cambia ningún CSS: si hace falta un alias nuevo, se agrega en base.css dentro del lote que lo necesite.

| rol | uso | token(s) actuales | texto encima |
|---|---|---|---|
| **página = papel** | fondo de toda ruta de Big Picture y de toda ventana (Descargas, Multimedia, toasts, tienda embebida si se alcanza) | `--nier-paper` (#c9c5ac) + `--nier-pattern` / `--nier-pattern-size` + `--nier-vignette` | `--nier-ink`; secundario `--nier-ink-soft` |
| **panel / lateral = panel** | columnas laterales (menú principal, QAM, lista de amigos, submenú del juego en curso), tarjetas grandes (Comunidad, tarjetas de modo) | `--nier-panel` (#ccc8af) | `--nier-ink` / `--nier-ink-soft` |
| **hundido / pista** | rieles de sliders y barras de uso, cápsulas sin arte, avatares de grupo vacíos | `--nier-panel-deep` (#b9b49d) | `--nier-ink` |
| **fila / barra de opción (reposo)** | filas, tarjetas de lista, bandas de compatibilidad, tarjetas de miembro de Familia | `--nier-strip` (≈#aea995, más oscura que el papel); hover o página actual: `--nier-strip-hi` | `--nier-ink`; metadatos `--nier-ink-soft` |
| **elevado / campo = papel claro** | franja de ayuda, inputs (buscador, caja de chat), placa de toast | `--nier-paper-lt` (#d4ceb6), la única superficie más clara que el papel | `--nier-ink` |
| **barra activa = tinta** | opción enfocada, opción elegida en controles segmentados y radios, **chip de tecla** | `--nier-ink` (#4a4740) + `--nier-shadow` | `--nier-paper-hi` (#e9e4d0) |
| activo sin foco | ítem elegido de una columna que perdió el foco, ítem padre de un submenú abierto | `--nier-active` (#6e6a5c) + `--nier-cursor` al 35 % | `--nier-paper-hi` |
| títulos grandes | DialogHeader, títulos de página | `--nier-title` (#5d5b4e) con su fantasma | — |
| líneas | divisores, reglas, bordes de miniatura | `--nier-line`; reglas con marcas `--nier-ticks` | — |
| deshabilitado / decoración | estados vacíos **no** (ver G3), solo texto deshabilitado | `--nier-ink-mute` (#858170) | — |
| acentos (indicador chico: ■, punto, número) | salmón: descargas y avisos; amarillo: logros y novedades; menta: amigo en línea o en juego; rojo: destructivo | `--nier-salmon`, `--nier-yellow`, `--nier-mint`, `--nier-red` | — |

Decisión unificada sobre chips de tecla: los revisores propusieron dos variantes (R1-12 y R2 con papel claro y tinta; R3-13 y R4 con tinta y crema). Se adopta **chip de tinta con letra crema**, que es lo que la franja de ayuda ya busca y la regla "barra activa = tinta". Si el usuario prefiere la otra variante, se cambia en un solo lugar (C1).

## Resumen

- **Defectos: 89**, en 8 lotes (A–H).
- **Gusto: 12.**
- **Verificar / cobertura: 5.**

| lote | nombre | ítems | archivos principales |
|---|---|---|---|
| A | Amigos y chat | 10 | qam.css, base.css |
| B | Toasts, overlay en juego y restos del QAM | 21 | toasts.css (nuevo), theme.json, qam.css, mainmenu.css, controls.css |
| C | Chips de tecla, etiquetas, insignias y azul/verde global | 6 | base.css, shell.css, settings.css, library.css, dialogs.css |
| D | Configuración: páginas | 16 | settings.css, controls.css |
| E | Inicio, biblioteca, juego, búsqueda, descargas, multimedia y guardas | 13 | library.css, gamepage.css, shell.css, keyboard.css |
| F | Menú principal, menús contextuales, íconos, cursor y teclado virtual | 12 | mainmenu.css, dialogs.css, keyboard.css, opt/icons-steam.css |
| G | Tipografía, legibilidad y textura | 5 | controls.css, library.css, opt/font-zen.css, opt/scanlines-*.css |
| H | Diálogos: Propiedades, clave de producto, distribuciones, colores de pantalla | 6 | dialogs.css, settings.css |

Orden sugerido: **C** primero (los chips y enlaces globales aparecen en casi todas las capturas de los otros lotes), después A, B, D, H, E, F y por último G (los tamaños se ajustan mejor con las superficies ya arregladas).

---

## Lote A — Amigos y chat

Ventana `QuickAccess_uid2` (`.FriendsListAndChatsSteamDeck`). Archivo: **dev/src/qam.css**, en una sección "amigos y chat" nueva o ampliada. A10 va en **dev/src/base.css** porque las filas `.friend` también aparecen en Big Picture.

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| A1 | R4-01, R2-07 (fondo) | amigos/001–005, 007; acceso-rapido/003 | La columna de la lista lleva el degradado radial marino de Steam mientras no tiene foco. Debajo de la cabecera y al pie hay degradados oscuros sin clase. | `.friendlist.GamepadMode { background: transparent !important }`. `background-image: none !important` en los hijos directos de `.friendlist` y en `.friendListHeaderContainer`. Fondo de columna `var(--nier-panel)` si hace falta. |
| A2 | R4-02, R2-07 (estados) | amigos/001, 003, 005, 006 | Nombres y estados ilegibles en todos los estados. Offline: gris de Steam sobre papel. Online y en juego: tinta sobre fondo marino. | Primero A1. Después: `.friend .labelHolder.offline, .friend .labelHolder.offline * { color: var(--nier-ink-soft) !important }`. Línea de estado (`.richPresenceContainer`) en `--nier-ink-soft`. Online y en juego quedan en tinta. |
| A3 | R4-03 | amigos/001–007 | Cabecera del chat `.chatHeader.FriendChatHeaderSteamDeck` con degradado y borde azul. Botones `.FriendActionsButton` e `.inviteAnotherFriendButton` en pizarra. X blanca. | `.chatHeader { background: var(--nier-strip) !important }`, nombre en tinta, estado en `--nier-ink-soft`. Botones como chips de tinta (`background: var(--nier-ink); color: var(--nier-paper-hi)`). SVG con `fill: currentColor`. |
| A4 | R4-04, R2-07 (título, íconos) | amigos/001, 002, 005, 007; acceso-rapido/003 | Título `.TabPanelHeader` blanco. Íconos de filtro en grises de Steam. `.SVGIcon_PlusCircle` azul. (Las píldoras LB/RB blancas se arreglan en C1.) | Título con el estilo de título de sección del QAM (`--nier-title`, mayúsculas, tracking). Íconos (`.SVGIcon_FavoriteFriends`, `_FriendIcon`, `_Group`, `_RecentChats`, `_PlusCircle`): activo `--nier-ink`, inactivos `--nier-ink-mute`, `fill: currentColor`. |
| A5 | R4-05 | amigos/003, 004 | `.groupName` verde agua, invisible. `.groupCount` verde. Divisor azul. `.ChatRoomGroupAvatar` pizarra con iniciales en degradado. `.chatRoomName` claro. | `.groupName` en `--nier-ink-soft`, mayúsculas, con el ■ de subtítulo. `.groupCount` en `--nier-ink-mute`; la menta solo para el número de "Jugando". Divisor `var(--nier-line)`. Avatar de grupo con fondo `--nier-ink` e iniciales `--nier-paper-hi`, sin degradado. |
| A6 | R4-06 | amigos/001, 007 | Caja de entrada en pizarra translúcida con texto gris. Ícono de enviar gris azulado. Aviso "Mantén presionado…" ilegible. `.msg.timeDivision` y `.horizDivider` grises. `.FriendChatTypingNotification` con degradado marino. | Caja como input del tema: `var(--nier-paper-lt)`, texto tinta, borde de 2px de tinta al enfocar. Enviar en tinta. Aviso en `--nier-ink-soft` (el chip lo resuelve C1). Divisor de fecha en `--nier-ink-soft` con línea `var(--nier-line)`. Sin degradado en "escribiendo…". |
| A7 | R4-07 | amigos/006 | Fila enfocada: banda clara, texto doble (text-shadow) y sin pod. | `.friend.gpfocus` / `.quickAccessFriend.gpfocus`: `background: var(--nier-ink)`, nombre y estado en `--nier-paper-hi`, `box-shadow: var(--nier-shadow)`, `text-shadow: none`. Pod a la izquierda si cabe dentro del recorte del panel (mismo patrón que `.quickaccessmenu_TabGroupPanel .gamepaddialog_Field.gpfocuswithin::before`). Sin marco extra. |
| A8 | R4-08, R2-08 (ícono) | amigos/001, 003, 006; acceso-rapido/003 | Ícono de móvil `.SVGIcon_MobilePhone` azul (76,180,255) con fill blanco. | `.SVGIcon_MobilePhone, .SVGIcon_MobilePhone path { fill: var(--nier-ink-soft) !important }`; crema en la fila enfocada. |
| A9 | R4-09 | amigos/001, 003, 006 | Textos chicos para 3 m: estado 12px, `.groupCount` 12px, juego en favoritos 9px, divisor de fecha 10px. | En `.FriendsListAndChatsSteamDeck`: estado ≥14px, contadores y divisores ≥13px. Comprobar que la elipsis sigue entrando en la columna. |
| A10 | R2-09, R3-06 (amigo), R1-16 | juego-en-curso/004; juego/001, 002; configuracion/165–175 | Filas de amigo fuera de la lista (página de juego, vista previa de alias en Configuración): nombre en juego en verde Steam (#c0f8b0), nombre online en azul, estado diminuto, fila en gris frío. | Llevar la regla de qam.css (`.friend .labelHolder:is(.online,.ingame)` → tinta) a **base.css** para todas las ventanas. Estado en `--nier-ink-soft` ≥13px, fila `var(--nier-strip)`. "En juego" se marca con un ■ menta, no con texto verde. |

**Verificación (capturas nuevas):** lista de amigos con el foco fuera de la lista y con el foco dentro (equivalentes a amigos/001 y 006), chat abierto (amigos/007), grupos (amigos/004), página del juego en curso con un amigo (juego-en-curso/004), Configuración › Amigos y chat › alias (configuracion/166).

---

## Lote B — Toasts, overlay en juego y restos del QAM

Archivos:
- **dev/src/toasts.css (nuevo)**: va con su entrada en **theme.json**, inyectado en la ventana `notificationtoasts_uid2` (comprobar el nombre de pestaña que acepta CSS Loader; el crawler la abre como `^notificationtoasts_uid2$`).
- **dev/src/mainmenu.css**: submenú del juego en curso.
- **dev/src/qam.css**: QAM y plugins Decky.
- **dev/src/controls.css**: sliders y desplegables compartidos.

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| B1 | R2-05 | notificaciones/001, 002 | Toast sin tematizar: fondo marino (14,20,27), texto blanco y chico, miniatura a color. Tapa la guarda y queda pegado al borde derecho. | toasts.css: fondo `var(--nier-paper)` con trama, borde de tinta de 1px, `var(--nier-shadow)`, título en tinta, descripción en `--nier-ink-soft` (≥32px en 4K). ■ de acento por tipo (salmón para descarga, amarillo para logro, menta para amigo). Miniatura con el filtro de carátulas. Margen de unos 24px a la derecha y abajo. |
| B2 | R2-02 | acceso-rapido/001, 002; notificaciones/004; juego-en-curso/003 | Avisos del QAM: título en blanco puro y subtítulo o descripción invisibles. | `.quickaccesscontrols_QuickAccessNotifications`: título `var(--nier-ink)`, subtítulo y descripción `var(--nier-ink-soft)` con `!important` en los hijos (hoy qam.css solo colorea el contenedor y Steam pisa a los hijos). |
| B3 | R2-03 | notificaciones/004; juego-en-curso/003 | Punto de "no leído" verde Steam, pegado al borde derecho. | ■ de 7px en `var(--nier-yellow)` (o tinta), con unos 12px de margen derecho. |
| B4 | R2-04 | acceso-rapido/001, 002; notificaciones/004 | Marco de la miniatura de "Descarga completa" en amarillo saturado (#d8c858) de ~4px. | Marco de 1–2px de tinta. Si se quiere marcar la descarga, un ■ salmón en una esquina. |
| B5 | R2-12 | juego-en-curso/002 | Submenú del juego en curso (Reanudar, Configuración del control…) y panel "No hay controles conectados" sin tematizar: degradado azul gris, texto blanco, foco invisible, control dibujado en blanco. | Tratarlo como segunda columna del menú principal: fondo `--nier-panel`, opciones `--nier-strip` con ■, foco en barra de tinta con pod. Panel del control en papel con el dibujo en tinta (`stroke`/`fill: var(--nier-ink)`). Clases a verificar por CDP en `MainMenu_uid2`. |
| B6 | R2-11 | juego-en-curso/002 | Bajo el juego en curso enfocado hay una línea azul en degradado (indicador de Steam) que sobresale a la izquierda. Choca con U16. | Ocultarla y marcar "en curso" dentro de la barra con un ■ menta (o ▶ en tinta). |
| B7 | R2-13 | juego-en-curso/003 | QAM en juego: cabecera marina con reloj blanco y franja inferior negra con chip "Entrar" blanco. | En la pestaña QuickAccess, reutilizar las reglas de cabecera y franja de ayuda de shell.css: cabecera en papel con texto tinta; franja en `--nier-paper-lt` con doble barra y ■ en la esquina. Probablemente haga falta copiar o mover esas reglas a un archivo que se inyecte en QuickAccess. |
| B8 | R2-15 | juego-en-curso/003 | Botón de teclado del riel con marco fino propio (U16). | Sin borde. Igual que las pestañas del riel: ícono en tinta y barra de tinta con foco. |
| B9 | R2-01 | acceso-rapido/018, 019, 021, 029, 042, 048 | Cabecera de panel de plugin Decky ("← STEAMGRIDDB", "← PROTONDB BADGES") transparente: al hacer scroll, el contenido pasa por encima del título. | `.quickaccessmenu_Title` y el contenedor de título de Decky (el que lleva volver): `background-color: var(--nier-paper)` + `var(--nier-pattern)` + la regla actual, `position: sticky` o `relative`, `z-index: 2`, sombra o borde inferior en el corte. Hoy qam.css pone `background: transparent`. |
| B10 | R2-28 | acceso-rapido/057–063 | Cabecera de CSS Loader: el título se parte en 2 líneas, la regla se duplica (una corta y otra del panel) y hay un fantasma "C" recortado. | Si `.quickaccessmenu_Title` contiene botones: sin `width/max-width: 300px`, una sola regla (en el contenedor externo), `white-space: nowrap`, unos 15px de letra, y fantasma con `overflow: visible` en el padre (o sin fantasma). |
| B11 | R2-16 | acceso-rapido/005, 016, 062 | La barra de foco llega al borde derecho de la pantalla (x=1600); las filas sin foco terminan en ~1585. | La barra de foco respeta el margen derecho de las filas: `.quickaccessmenu_TabGroupPanel .gamepaddialog_Field.gpfocuswithin { margin-right: 14px }` o el padding del contenedor, sin margen negativo. |
| B12 | R2-17 | acceso-rapido/005, 007, 011, 016, 019, 021, 042, 051, 056 | La distancia entre el pod y la barra varía: pegado en toggles, ~26px en botones, ~150px en los desplegables de Audio Loader, y centrado en el Field entero en 019. | Anclar el pod al control enfocado (`.DialogButton.gpfocus`, `.DropDownControlButton.gpfocus`) o usar un `top` fijo en la línea principal en vez de 50 %. Separación uniforme de 8–10px. |
| B13 | R2-18 | acceso-rapido/009 | "Buscar bandas sonoras" es el único botón con el texto centrado, sin sangría y sin pod. | La misma `margin-left: 22px` y `text-align: left` de los botones Decky (regla de qam.css), también fuera de `TabGroupPanel`. |
| B14 | R2-19 | acceso-rapido/031, 034, 042, 048, 051, 054, 056 | Valores de desplegables cortados a 3–4 letras ("Reg···", "NieR···"). Con la fila sin etiqueta, el lado izquierdo queda vacío. | `.quickaccessmenu_TabGroupPanel .DropDownControlButton { min-width: 0; max-width: none; flex: 1 1 auto; letter-spacing: 0.02em }`. Si la `.gamepaddialog_FieldLabel` está vacía, el control ocupa el 100 %. |
| B15 | R2-20, R2-21 | acceso-rapido/004, 005, 013–021, 031–042, 051 | La columna de texto mide ~150px: descripciones de 6–9 líneas y etiquetas de 2–3. El título de sección de escala de pantalla (con el nombre del monitor) se parte en 2 líneas con el ■ centrado entre ambas. | `.gamepaddialog_FieldDescription` a todo el ancho de la fila, debajo del control (`grid-column: 1 / -1` o `width: 100%`); el ancho del toggle solo se reserva en la línea de la etiqueta. `.quickaccesscontrols_PanelSectionTitle { align-items: flex-start }` con el ■ en `margin-top: 0.45em` y tracking de ~0.14em en el QAM. |
| B16 | R2-22, R2-27 | acceso-rapido/004, 021, 029 | Separador bajo la última fila del grupo ("Bluetooth") sin sangría: no conecta con los demás. Textos sueltos (créditos de traducción de SteamGridDB) alineados con el título de sección y no con el contenido. | Misma `margin-left: 22px` para la variante `…_WithBottomSeparatorStandard`/`Thick` de la última fila y para `.quickaccesscontrols_PanelSectionRow > div` sin Field. |
| B17 | R2-24 (sin el chip) | acceso-rapido/013–018 | Tutorial de SteamGridDB: barra de progreso del video azul #1a9fff, y un rectangulito recortado asoma sobre el borde del video. | Barra en tinta sobre `--nier-panel-deep`. Revisar el elemento recortado (¿etiqueta del video con `overflow` del marco?). El chip F9 va en C1. |
| B18 | R2-25 | acceso-rapido/021–029 | Enlaces con QR: con la etiqueta en 2 líneas, el botón QR se corta o desaparece. Asoma una tira clara entre el enlace y el QR, y los botones van pegados. | QR con `flex: 0 0 40px` y etiqueta con `min-width: 0`. El QR con el mismo fondo de franja. 4–6px de separación vertical entre enlaces. |
| B19 | R2-26 | acceso-rapido/021–029 | Íconos de marca a todo color (Discord, Patreon, Ko-fi, Bluesky…) y Crowdin blanco sobre papel. | Pasarlos a tinta: `filter: grayscale(1) brightness(0.45) sepia(0.3)` (el mismo que los íconos del riel en qam.css) o `fill: currentColor`. |
| B20 | R2-29 | acceso-rapido/057–063 | Bajo "NieR:Automata" en CSS Loader hay una franja completa con solo "▾", sin texto: parece un control roto. | Botón chico con el triángulo centrado, alineado a la derecha de la fila del tema, o con el texto "Opciones". |
| B21 | R2-23, R2-33 (pulgar) | acceso-rapido/004–007, 018 | Slider "Nivel de rendimiento": "INACTIVO" se sale por la izquierda y los segmentos se ven desvaídos, como deshabilitados. Pulgar más alto que la pista y pegado al último segmento. | `padding-left` en la fila de `.SliderNotchLabel`. Segmentos vacíos en `var(--nier-panel-deep)` en vez de la opacidad de deshabilitado. Pulgar como ■ de tinta de la altura de la pista, a 3px del último segmento. (Tamaño de las etiquetas: G1.) |

**Verificación:** disparar un toast de descarga, uno de logro y uno de amigo (notificaciones/001–003). Bandeja de avisos del QAM (notificaciones/004). Con un juego liviano en curso (U4; salir después y volver a /library/home): menú principal sobre el juego y QAM sobre el juego (juego-en-curso/002, 003). QAM: configuraciones rápidas (004, 005), rendimiento (006), bandas sonoras (009), Decky SteamGridDB con scroll (018, 019, 021), ProtonDB (031, 042), Audio Loader (051), CSS Loader (057, 062).

---

## Lote C — Chips de tecla, etiquetas, insignias y azul/verde global

Archivos: **dev/src/base.css** (reglas que valen en todas las ventanas), **dev/src/shell.css** (franja de ayuda), **dev/src/settings.css** (chips en descripciones, la regla actual de "glyph chips") y **dev/src/library.css** (pestañas y etiquetas de inicio).

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| C1 | R1-12, R1-22, R1-23 (chips), R2-24 (F9), R3-13, R2-07 y R4-04 (LB/RB), R4-06 (chip), R1-06 (chip STEAM), R3-01 (glifo STEAM) | configuracion/001, 061–085, 237; biblioteca/001–011; juego/009; teclado/003; acceso-rapido/003, 013–018; amigos/001, 007; multimedia/001; configuracion/226–230 | **Una sola causa**: Steam dibuja los glifos de tecla como chips blancos (F6/F7, F4 inline, F9, L1/R1, LB/RB, STEAM). El filtro actual de la franja (`grayscale…brightness(0.42)`) los deja en gris (#6a665d) con letra negra pura, con un contraste de ~3,4:1. | Un tratamiento único para todo glifo de tecla o botón, en base.css: **chip de tinta con letra crema** (ver "Tokens"). Si es `img`, buscar un filtro que invierta a tinta y crema (medir sobre 4K); si es DOM, `background: var(--nier-ink); color: var(--nier-paper-hi); border: 0`. Selectores a cubrir (verificar por CDP): `.actionbuttonlegenditem_ActionButtonGlyph`, `[class*="KeyboardGlyph"]`, `[class*="ControllerGlyph"]`, `.gamepadtabbedpage_Glyphs`, glifos en `.gamepaddialog_FieldDescription` y `.DialogBody`, LB/RB de amigos, L1/R1 del teclado de emojis y el chip STEAM. Quitar las reglas parciales que hoy están repartidas (shell.css, settings.css, library.css). |
| C2 | R3-14 | biblioteca/001, 006, 011 | Los chips F6/F7 se superponen a la primera y la última pestaña cuando la tira desborda ("BANDAS SO" queda cortado bajo F7). | `padding-inline` en el contenedor de pestañas igual al ancho del chip + 16px, o fundido a papel en los extremos (`mask-image: linear-gradient(...)`). |
| C3 | conocido (brief, ledger T7) | sin captura en el recorrido (inicio desenfocado) | Etiquetas "NUEVO" en azul y descuentos "50%" en verde bajo las cápsulas de las filas de inicio/recomendados. | "NUEVO": ■ o texto en `--nier-yellow` sobre tinta (indicador chico). Descuento: tinta con texto crema (o `--nier-salmon`). Sin azul ni verde de Steam. Clases a verificar por CDP con el inicio abierto. |
| C4 | conocido (T5) | sin captura (fondo desenfocado en apagado/001) | Bloque azul rgb(0,86,214) en las tarjetas de juego con el menú de apagado abierto. | Pasarlo a tinta translúcida o quitarlo. Confirmar la clase por CDP con el menú abierto sobre el inicio. |
| C5 | R1-11, R1-07 (insignia "Yo") | configuracion/041–047, 127–135, 209–215 | Tildes verdes de Steam (89,191,64) en "Conexión cableada 2" y en el video de inicio elegido; insignia "Yo" verde. | Tildes con `fill`/`color: var(--nier-mint)` (o tinta). Insignia "Yo" en `--nier-paper-lt` con texto de tinta (o menta). |
| C6 | R3-12, R1-05 (enlace), R1-09 (ícono ⓘ) | biblioteca/005; juego/009; configuracion/184–194, 243 | Enlaces azules #1a9fff ("19.07 MB disponibles") o grises subrayados. Ícono ⓘ azul. | Regla global en base.css: `a, [class*="Link"] { color: var(--nier-ink) !important; text-decoration: underline 1px var(--nier-line) }` (hoy solo existe `.DialogBody a`). Íconos informativos `fill`/`color: var(--nier-ink)`. |

**Verificación:**
- Configuración › Sistema (configuracion/001): franja de ayuda.
- Pantalla › Resolución máxima (configuracion/061): F4 inline.
- Biblioteca › Todos los juegos y Bandas sonoras (biblioteca/006, 011): F6/F7 y desborde.
- Teclado de emojis (teclado/003), lista de amigos (amigos/001), QAM SteamGridDB (acceso-rapido/014) y Propiedades › General (biblioteca/005).
- **Nueva:** inicio con foco en la fila de recomendados (C3).
- **Nueva:** menú de apagado abierto con las tarjetas visibles (C4).

---

## Lote D — Configuración: páginas

Archivos: **dev/src/settings.css** (páginas) y **dev/src/controls.css** (controles compartidos: segmentado, radio, slider, desplegable).

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| D1 | R1-01 | configuracion/048–057 | Almacenamiento sin tematizar: pestaña de unidad en píldora blanca, barra de uso con los colores de Steam, metadatos azulados, fila enfocada pizarra (#3d4450) sin pod. | Clases `storage*`/`StorageDevice*` (verificar por CDP). Pestañas: reposo `--nier-strip` con tinta, foco tinta con `--nier-paper-hi`. Barra de uso: segmentos tinta / `--nier-ink-soft` / `--nier-ink-mute` / salmón ("No de Steam"), riel `--nier-panel-deep`. Leyenda y metadatos en `--nier-ink-soft`. Filas con foco en barra de tinta y pod. |
| D2 | R1-02 | configuracion/001, 010, 011 | Zona horaria: control de 3 líneas con colores invertidos. En reposo, crema sobre papel claro; con foco, casi negro sobre tinta. La lista abierta tiene el mismo problema. | Hijos de texto dentro de `.DialogDropDown` (y de los ítems de la lista): `var(--nier-ink)` en reposo y `--nier-paper-hi` con foco. Líneas secundarias en `--nier-ink-soft` (y `color-mix(paper-hi 70%)` con foco). |
| D3 | R1-03 | configuracion/015–040, 104–126, 127–132 | Valores de solo lectura (SO, kernel, CPU, GPU, "Disposición actual"…) y descripción de sección de Personalización en el gris azulado de Steam (#7a7f84). La descripción va pegada al borde izquierdo. | `.gamepaddialog_LabelFieldValue` y el texto de descripción de sección: `var(--nier-ink-soft) !important`, `--nier-paper-hi` con foco. Descripción con `padding-left: 22px` como `.gamepaddialog_FieldDescription`. |
| D4 | R1-04 | configuracion/164, 183 | Control segmentado de Steam: opción activa en azul #1a9fff y el resto en marino. Etiqueta sin ■. | `*SegmentedControl*`/`*Segment*` (verificar por CDP): riel `--nier-strip`, elegida en tinta con `--nier-paper-hi`, resto en tinta, foco con barra de tinta y pod. Etiqueta con ■ como `FieldLabel`. |
| D5 | R1-05 | configuracion/184–194 | Descargas › "Tiempo de actualización del juego": recuadro marino (#23262e) a todo el ancho, título invisible, texto blanco. El desplegable aparece como caja gris vacía en reposo. | Tratarlo como fila: `--nier-strip`, título como `FieldLabel` con ■, texto `--nier-ink-soft`, desplegable con el estilo de `.DialogDropDown`. Buscar por CDP el contenedor que pinta el fondo. (El enlace va en C6.) |
| D6 | R1-06 | configuracion/226–230 | Grabación de partidas: tarjetas de modo marinas con radio azul. Foco apenas visible y sin pod. "Selecciona tu modo…" suelto. | Tarjetas como filas `--nier-strip`. Elegida con ■ relleno de tinta (radio cuadrado). Foco en barra de tinta con pod, títulos y descripción en `--nier-paper-hi`. Encabezado como `SettingsDialogSubHeader`. (Chip STEAM en C1.) |
| D7 | R1-07 | configuracion/209–215 | Familia: nombre del grupo en azul claro invisible. Tarjetas de miembro casi blancas con nombres en azul o crema invisible y estado en azul. "ADULTO" en blanco. Foco sin barra ni pod. | Tarjeta `--nier-strip`, foco en barra de tinta con pod. Nombre en tinta, estado en `--nier-ink-soft` (en línea: ■ o barrita menta), "ADULTO" en `--nier-ink-soft`. Nombre del grupo en tinta como subtítulo. (Insignia "Yo" en C5; avatares en "Verificar" V1.) |
| D8 | R1-08 | configuracion/182, 211, 225, 231, 246–258 | Páginas web abiertas desde Configuración (preferencias de cuenta, familia, grabación, FAQ de ayuda): azul de la tienda; fondo azul vacío durante la carga. En este modo falta la guarda inferior y "VOLVER" queda a ~13px del borde, sin el ■ final. | Si CSS Loader puede apuntar a la pestaña del navegador de la tienda: hoja mínima (fondo papel, texto y enlaces en tinta, casillas cuadradas de tinta). Si no, papel en el contenedor del navegador durante la carga. En todo caso, la franja de ayuda en modo navegador conserva el margen derecho y el ■ (shell.css). |
| D9 | R1-10 | configuracion/152–164 | Notificaciones: encabezados de columna "MOSTRAR NOTIFICACIÓN VISUAL / REPRODUCIR UN SONIDO" en crema sobre papel. El segundo se parte con un interlineado enorme. | `color: var(--nier-ink-soft)`, `line-height: 1.2`, `white-space: nowrap` o ancho de columna = toggle + margen. |
| D10 | R1-21 | configuracion/152–164 | Filas con dos toggles: con foco, no se sabe cuál recibe el A. | Marcar el toggle con foco (`.gamepaddialog_Toggle.gpfocus`) con un subrayado de 2px `--nier-paper-hi` **dentro** de la barra (no es un marco exterior; respeta U16). |
| D11 | R1-13 | configuracion/072, 076, 082, 094, 118, 143 | Sliders con foco: los bloques vacíos desaparecen sobre la tinta. | `.gamepaddialog_Field.gpfocus .gamepadslider_SliderTrack { background: color-mix(in srgb, currentColor 40%, transparent) !important }` (hoy es 24 % en todos los estados). |
| D12 | R1-14 | configuracion/074, 105 | Foco sobre desplegables deshabilitados ("21:00", "Tema predeterminado"): no se resalta nada. | Desplegable deshabilitado con `.gpfocus`: barra de tinta con texto `color-mix(in srgb, var(--nier-paper-hi) 60%, transparent)`. |
| D13 | R1-15 | configuracion/127–140, 165–175 | Filas con miniatura (videos de inicio, vista previa de amigo): ■ centrado en la fila de 2 líneas y título con sangría extra (x≈230 contra ≈214). Miniaturas de relleno en tinta que desaparecen con foco. Miniatura "Inicio" en negro puro (3,3,3). | ■ alineado con la primera línea (`align-self: flex-start` + `margin-top`), sin sangría extra en el título. Miniaturas de relleno en `--nier-panel-deep`, con borde de 2px `--nier-paper-hi` con foco. |
| D14 | R1-17 | configuracion/101 | Siluetas de mandos en "Agregar un control nuevo" en gris #dddddd. | `fill`/`filter` a `--nier-paper-hi` o `--nier-panel-deep` con contorno de tinta. |
| D15 | R1-19 | configuracion/232–238 | Página de inicio: el "110" resaltado en blanco y la fila informativa ⓘ en crema, invisibles en reposo. | Resaltado en tinta y negrita (o un chip chico en `--nier-yellow`). Texto informativo en `--nier-ink-soft`. |
| D16 | R1-28 | configuracion/196, 205 | Al desplazar la columna de páginas, un separador queda cortado justo bajo la guarda superior. | `scroll-padding-top`/`padding-top` en `PagedSettingsDialog_PageList` igual al alto de la guarda (mismo cálculo que shell.css). |

**Verificación:** Sistema (001, 011 con la lista de zonas abierta), Acerca de (015), Pantalla (072 slider con foco, 074), Teclado (105), Notificaciones (152, 164), Amigos y chat (166, 183), Descargas (184, 189), Almacenamiento (048, 049, 051), Familia (209, 212), Grabación (226, 228), Página de inicio (232, 238), Control (101), videos de inicio (131), columna desplazada (205). Todas son capturas nuevas de las mismas pantallas, con el foco a la derecha.

---

## Lote E — Inicio, biblioteca, juego, búsqueda, descargas, multimedia y guardas

Archivos: **dev/src/library.css** (inicio, biblioteca, búsqueda, cápsulas), **dev/src/gamepage.css** (pestañas de la página de juego), **dev/src/shell.css** (reserva de guardas), **dev/src/keyboard.css** (buscador de la cabecera) y **dev/src/opt/art*.css** (filtros de carátulas en imágenes nuevas). Descargas y Multimedia pueden ir en library.css o en un `pages.css` nuevo inyectado en `bigpicture` (si es nuevo, va también en theme.json).

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| E1 | R3-01, R4-21 | multimedia/001 | Multimedia sin tematizar: fondo pizarra #23262e, textos blancos, "¡NOVEDAD!" azul, botón cian #00bbff con marco blanco. Las guardas quedan como bandas de papel sobre un fondo oscuro. | Contenedor de la ruta /media (`[class*="mediapage"]`/`[class*="gamerecording"]`, verificar por CDP) con fondo transparente (se ve el papel), texto tinta. "¡NOVEDAD!" en tinta con ■ amarillo. Botón con el estilo de `DialogButton` del tema, sin marco blanco. (Glifo STEAM en C1.) |
| E2 | R3-02, R4-21 | descargas/001 | Descargas sin tematizar: fondo casi negro, fila #2f3439, títulos blancos, tilde verde y una franja vacía oscura arriba (y≈70–255). | `[class*="downloads_"]`/`[class*="downloadpage"]` con fondo transparente. Encabezados ("A continuación", "Completada") como `appdetailssectionheader` (■ + regla). Fila `--nier-strip` con tinta. Tilde y "COMPLETADO" en tinta con un ■ salmón. Franja de arriba en papel o colapsada. |
| E3 | R3-03 | juego/003 | TUS COSAS: panel de logros pizarra con barra e ícono azules, logro destacado en #3d4450, insignia de cromos que se sale del panel, "¡FELICITACIONES!" en azul, cromos a color con marco azul, tira de íconos cortada. La regla amarilla de gamepage.css no alcanza el componente del 100 %. | Ampliar a `[class*="appdetailsachievementssection_"]`: fondo `--nier-strip`, texto tinta, barra amarilla con borde de tinta. Tarjetas (`[class*="tradingcards"]`/`[class*="Badge"]`): `--nier-strip`, sin margen negativo en la insignia, cromos con el filtro de carátulas, felicitación en tinta. |
| E4 | R3-04 | juego/004 | COMUNIDAD: tarjetas pizarra con texto blanco, imágenes y emojis a color. | Tarjetas `--nier-panel` con borde `var(--nier-line)` y texto de tinta. Imágenes con el filtro de carátulas (opción art). "GUÍA DE LA COMUNIDAD" como etiqueta chica de tinta. |
| E5 | R3-05 | juego/005 | INFORMACIÓN DEL JUEGO: descripción #dcdedf ilegible, enlaces casi blancos, lista de funciones ilegible, banda de compatibilidad #23262e, botones pizarra, "Se encuentra en estas colecciones" en blanco, "Steam Play" en gris frío. | Todo el texto en `--nier-ink` / `--nier-ink-soft` (incluidos enlaces e íconos de funciones). Banda de compatibilidad `--nier-strip`. Botones como `DialogButton` del tema. "Se encuentra en estas colecciones" como encabezado de sección. |
| E6 | R3-06 (feed) | juego/001, 002 | ACTIVIDAD: nombres y descripciones de logros en crema sobre fila clara, fecha tenue, "Ver las últimas novedades" gris azulado, filas en grises fríos (#b6b4a3). | `[class*="appactivity"]`/`[class*="activityfeed"]`: texto tinta y `--nier-ink-soft`, fechas en `--nier-ink-soft` con tracking, filas `--nier-strip`. (El nombre del amigo va en A10.) |
| E7 | R3-07 | busqueda/004 | Búsqueda › AMIGOS: fondos de perfil a todo color y degradado gris de Steam en los perfiles sin fondo. | Filtro de carátulas también en esas miniaturas, sin excepción para el foco (U15). Fondo por defecto `var(--nier-panel-deep)`. |
| E8 | R3-08 | busqueda/006; teclado/001–003 | Cápsulas sin arte en degradado marino (#113d62→#072540) con nombre gris azulado: son la mayoría de la grilla de Herramientas. | `[class*="FallbackArt"]`/`[class*="CapsuleFallback"]` (verificar por CDP): fondo `--nier-panel-deep`, nombre en tinta con tracking, ■ chico arriba a la izquierda. |
| E9 | R3-15 | biblioteca/009 | Tile de colección enfocado con tinte gris azulado, marco claro #dfddd4 y texto blanco. No usa los corchetes de las cápsulas. | Mismo foco que las cápsulas (corchetes de tinta y marco interior crema). Sin overlay azulado; el filtro de carátulas se mantiene con foco (U15). Nombre en crema sobre una franja de tinta translúcida. |
| E10 | R1-23 (encabezado) | configuracion/237 | Colección "OCULTO": encabezado blanco sobre papel. | Encabezado de colección en tinta con ■, como `SettingsDialogSubHeader`. |
| E11 | R3-22 | busqueda/001–006 | No se ve dónde está el foco. El buscador de la cabecera no tiene estado de foco. | Foco del input de la cabecera: borde inferior de tinta de 3px y ■ de tinta a la izquierda (o barra de tinta con texto crema). |
| E12 | R4-10 | opciones-tema/001, 004, …, 043; juego-en-curso/005 | Inicio: la cabecera "■ JUGADOS RECIENTEMENTE" aparece cortada por arriba, bajo la guarda superior. Pasa en todas las capturas del inicio. | Buscar por CDP el ancestro con `overflow: hidden` y darle `padding-top` (≈ 1 línea) o bajar la cabecera hasta que entre entera bajo la guarda (cálculo de reserva de shell.css). |
| E13 | R3-30, R2-10 | juego/001; juego-en-curso/004 | Un □ hueco suelto a la izquierda de JUGAR / REANUDAR: es un resto del marcador viejo, no el pod. | Ubicar el `::before`/`::after` del PlaySection / AppActionButton en gamepage.css. Quitarlo, o reemplazarlo por el pod solo con foco. |

**Verificación:** Multimedia (multimedia/001), Descargas con un ítem completado (descargas/001), página de juego en sus cinco pestañas (juego/001–005), búsqueda en las pestañas amigos y herramientas con foco en el campo (busqueda/001, 004, 006), colecciones con foco (biblioteca/009), Oculto (configuracion/237), **inicio sin menús abiertos** (cabecera de recientes; se compara con opciones-tema/001) y página del juego en curso (juego-en-curso/004).

---

## Lote F — Menú principal, menús contextuales, íconos, cursor y teclado virtual

Archivos: **dev/src/mainmenu.css**, **dev/src/dialogs.css** (menús contextuales y apagado), **dev/src/keyboard.css** y **dev/src/opt/icons-steam.css**.

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| F1 | R3-28, R4-18 | menu-principal/001–008; opciones-tema/002, 005 | El pod del menú principal queda a ~12px (4K) del borde de la pantalla y puede cortarse con el overscan. En Configuración queda a ~24px. | `padding-left` de unos 24–32px en el panel del menú principal (o `left` +16px del pod). El borde izquierdo del pod tiene que quedar a ≥32px del borde de la pantalla. |
| F2 | R4-19 | opciones-tema/002 vs 003 | El ■ del título "MENÚ" está alineado arriba y el de "PANTALLA"/"SISTEMA" está centrado. | Unificar con Configuración: centrar el ■ en el título del menú principal (`align-self: center` o el mismo `margin-top`). |
| F3 | R4-11 | opciones-tema/035 (vs 032, 036) | Con "Íconos de Steam", los íconos sin foco del menú principal quedan en el gris azulado de Steam: `.mainmenu_ItemIcon` hereda el `color` de Steam. | opt/icons-steam.css: `.mainmenu_Item .mainmenu_ItemIcon { color: var(--nier-ink) !important }`; con foco, `var(--nier-paper-hi)`. |
| F4 | R4-12 | opciones-tema/035 | Con íconos, "Encender/Apagar" queda a ~7px (4K) del borde derecho de la barra. En otro idioma desborda. | `margin-right` del ícono a 10px y ancho del ícono igual al del ■, o `padding-right` mínimo en la barra con `text-overflow: ellipsis`. |
| F5 | R3-09 | apagado/001 | Menú de apagado: cinco de siete ítems con texto rojo #b0483a sobre fila atenuada (≈2:1, ilegible). Cambiar de cuenta y Cambiar a Escritorio no son destructivos. | Texto en tinta. El rojo `--nier-red` queda solo en el ■ interior de los ítems destructivos (Apagar, Reiniciar, Cerrar sesión). El rojo se conserva, como pidió U18. Con foco: barra de tinta con texto crema. Ver Gusto 1 (texto rojo o no). |
| F6 | R3-16 | biblioteca/003, 004; juego/007, 008 | Con un submenú abierto, el ítem padre ("Agregar a", "Administrar") se ve igual que los demás. | Ítem padre (`[aria-expanded="true"]` o la clase activa del MenuItem, verificar por CDP): fondo `var(--nier-active)`, texto crema y `::before` con `var(--nier-cursor)` al 35 % (la regla de la columna que perdió el foco de la dirección de arte). |
| F7 | R3-23 | biblioteca/002–004; juego/006–008; apagado/001 | Título flotante del menú contextual en crema sobre el fondo atenuado (≈3,9:1), chico y sin superficie propia. | Placa: fondo `var(--nier-ink)`, `padding: 0.3em 1em`, texto crema, pegada al borde superior del marco del menú (o 1,2× de tamaño). |
| F8 | R3-17 | teclado/001, 002 | La tecla enfocada lleva marco interior crema y borde exterior oscuro: un marco de foco extra (U16). | keyboard.css: sin `box-shadow`/`outline` doble en la tecla con `.gpfocus`. Solo fondo de tinta, letra crema y `var(--nier-shadow)`. |
| F9 | R3-18 | teclado/001–003 | La fila inferior del teclado queda cortada por el borde de la pantalla (flechas recortadas). | `padding-bottom` de ≈1,5vh en el contenedor del teclado (o subirlo con `bottom`/`transform`). |
| F10 | R3-19 | teclado/001, 002 | La barra espaciadora no tiene superficie de tecla ("INGLÉS (QWERTY)" flota) y el glifo Y queda suelto. | Darle a la tecla Space el fondo y el borde de las demás, con el glifo Y adentro, a la izquierda. |
| F11 | R3-20 | teclado/002 | En la capa de mayúsculas, el símbolo secundario y el número se pisan ("!" sobre "1"). | `line-height` fijo y separación (`gap: 0.2em` o `padding-top`) entre las dos etiquetas, o la etiqueta secundaria al 75 %. |
| F12 | R3-21 | teclado/003 | Teclado de emojis: en la categoría seleccionada, el ícono es tinta sobre tinta y no se ve; la quinta pestaña aparece vacía. | Ícono de la pestaña seleccionada con `fill: var(--nier-paper-hi)`. Revisar la quinta (¿imagen o emoji invisible por el filtro?) y darle `fill: var(--nier-ink)`. |

**Verificación:** menú principal con Inicio y Encender/Apagar enfocados (menu-principal/001, 008) en cuadrados e íconos de Steam (opciones-tema/032, 035), menú de apagado (apagado/001), menú contextual con submenú abierto (biblioteca/003; juego/007), teclado en letras, mayúsculas y emojis (teclado/001–003).

---

## Lote G — Tipografía, legibilidad y textura

Archivos: **dev/src/controls.css** (sliders, estados vacíos), **dev/src/library.css** (contadores de pestañas), **dev/src/opt/font-zen.css** y **dev/src/opt/scanlines-bigpicture.css / scanlines-menus.css / scanlines-strong.css**.

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| G1 | R1-26, R2-23 (tamaño) | configuracion/061, 064, 072, 076, 078, 118, 142; acceso-rapido/006, 007 | Las etiquetas de los extremos y las marcas de los sliders (MÁS PEQUEÑO/MÁS GRANDE, INACTIVO 1 2 3 4…) miden ~9–10px a 1600: ilegibles a 3 m. | `.gamepadslider_SliderNotchLabel { font-size: max(0.8em, 14px) }` (≥12px a 1600). |
| G2 | R3-26 | biblioteca/001; busqueda/001 | Los contadores de las pestañas (678, 3, 5…) son muy chicos y claros. | `font-size` ≈0,85em del rótulo (hoy ≈0,65em), `--nier-ink-soft`; en la pestaña activa, crema al 80 %. |
| G3 | R1-20 | configuracion/041–047, 093–098, 216–224 | Los estados vacíos ("No hay dispositivos disponibles"…) en `--nier-ink-mute` se leen mal. | Subir a `--nier-ink-soft`. Opcional: cursiva o ■ hueco como marca de vacío. |
| G4 | R4-16 | opciones-tema/040–042 | Con Zen Kaku Gothic, el reloj queda en trazo pelo y el texto de las barras cae 3–4px (4K) por debajo del ■. | opt/font-zen.css: `font-weight: 500` en el reloj y en las etiquetas de barra. Compensar la línea base (`position: relative; top: -2px` o `line-height` propio). |
| G5 | R4-14 | opciones-tema/020 | Hay una costura en la cuadrícula entre el panel lateral (`.mainmenu_Menu::after`) y Big Picture (`body::after`). El período 100vh/170 ≈ 12,7px no es entero y deja líneas de 2 y 3px. | `background-attachment: fixed` en ambos pseudoelementos. Período entero: `round(down, calc(100vh / 170), 1px)` o un valor fijo en px por resolución. |

**Verificación:** Configuración › Pantalla (072, 078), QAM › Rendimiento (acceso-rapido/006), biblioteca con contadores (biblioteca/001), Bluetooth vacío (configuracion/216), Zen en el menú y en Configuración (opciones-tema/040–042), recorte del borde del panel con Cuadrícula "Marcadas" (opciones-tema/020).

---

## Lote H — Diálogos: Propiedades, clave de producto, distribuciones, colores de pantalla

Archivos: **dev/src/dialogs.css** y **dev/src/settings.css** (el diálogo de Propiedades usa la maquetación de `PagedSettingsDialog`).

| # | ids | capturas | problema | propuesta |
|---|---|---|---|---|
| H1 | R3-10 | biblioteca/005; juego/009 | Propiedades: "Versiones y betas del juego" desborda la barra y toca el divisor de la columna. | Columna más ancha o `letter-spacing: 0.02em` en esa lista; si no alcanza, `text-overflow: ellipsis; overflow: hidden; white-space: nowrap`. |
| H2 | R3-11 | biblioteca/005; juego/009 | Título del juego en Propiedades en blanco puro, con otro peso y sin tracking. | `var(--nier-title)`, `var(--nier-track)`, mayúsculas y ■ delante, como los demás títulos. |
| H3 | R3-24, R3-25 | biblioteca/005; juego/009 | Las reglas de los encabezados (RESOLUCIÓN MÁXIMA, STEAM CLOUD…) terminan ~27px antes que las filas. Los textos auxiliares van chicos y sin tracking. | Sin `margin-right` en el `::after` del encabezado de sección de ese diálogo. Descripciones (`.DialogFieldDescription`) con `var(--nier-track)` y `--nier-ink-soft`. |
| H4 | R1-09 | configuracion/243 | Diálogo "Introduce la clave de producto": viñeta y regla dobles (■ ■) y título que se sale del diálogo por la derecha. (El ícono ⓘ va en C6.) | Un solo encabezado (`.DialogHeader .DialogHeader::before { display: none }` o equivalente). Título con `overflow-wrap: anywhere` o más chico en diálogos angostos. |
| H5 | R1-18 | configuracion/114 | Diálogo "Seleccionar distribuciones del teclado": la hoja sigue por debajo de la guarda inferior, sin borde inferior y con la última fila cortada. Sin pod en las filas. | `max-height: calc(100% - alto de las guardas)` con margen inferior. Pod también en las filas de `.ModalPosition`. |
| H6 | R1-24 | configuracion/064 | "Ajustar los colores de la pantalla": panel inferior marino con texto blanco (conocido). El texto "Controla la gama…" queda cortado por la guarda. | Panel en `--nier-paper` o `--nier-strip`, texto tinta y margen inferior igual a la guarda. |

**Verificación:** Propiedades › General de un juego (biblioteca/005), clave de producto (configuracion/243), distribuciones de teclado con scroll hasta el final (configuracion/114), ajustar colores (configuracion/064).

---

## Gusto / para el usuario

No entran en los lotes hasta que el usuario elija.

| # | ids | capturas | pregunta | opciones |
|---|---|---|---|---|
| 1 | R3-09 (parte) | apagado/001 | En el menú de apagado, ¿el texto de Apagar/Reiniciar va en rojo o solo el ■? | a) solo el ■ rojo (es lo que aplica F5); b) también el texto en rojo en Apagar y Reiniciar. |
| 2 | R4-13 | opciones-tema/013–021 | ¿Se renombra la opción "Scanlines" a "Cuadrícula"? Ya dibuja una cuadrícula. | a) renombrar (theme.json, README y config del usuario con `set_patch_of_theme`); b) dejar el nombre. |
| 3 | R1-27 | configuracion/026, 063, 077, 216–218, 224 | En las filas que solo tienen un botón a la derecha, el pod queda lejos del botón. | a) la fila entera toma la barra de tinta con foco; b) el pod se mueve junto al botón (`:has(> button.gpfocus)`); c) dejarlo. |
| 4 | R3-29 | menu-principal/008 | En el menú principal, la página actual solo tiene un subrayado fino. | a) fondo `--nier-strip-hi` con ■ crema; b) pod desvanecido al 35 %; c) dejarlo. |
| 5 | R3-27 | biblioteca/001–011; busqueda/*; teclado/* | El buscador de la cabecera (#d4ceb6) corta en seco antes del globo y forma dos tonos. | a) input transparente con solo la regla inferior; b) extenderlo hasta el globo con borde derecho. |
| 6 | R3-31 | biblioteca/001, 006; juego/001–004 | Los bordes de la fila siguiente de cápsulas asoman sobre la guarda inferior. | a) fundido de 2–3vh a papel encima de la guarda; b) dejarlo. |
| 7 | R3-32 | busqueda/005 | Tienda con 0 resultados: grilla vacía sin mensaje. | a) estado vacío "■ SIN DATOS" con `--nier-ticks` (ver Detalles 3); b) dejarlo. |
| 8 | R3-33, R1-25 | biblioteca/001 (cabecera) | El avatar de la cabecera ya tiene filete menta (el azul conocido está resuelto). ¿Franja o indicador chico? | a) ■ menta de 6px en la esquina; b) franja actual. |
| 9 | R2-30 | acceso-rapido/012 | Decky: doble regla bajo cada botón de plugin. | a) sin separador en las filas que solo tienen un botón, con 6px entre botones; b) dejarlo. |
| 10 | R2-31 | acceso-rapido/035, 037, 043, 052, 055, 060 | Las opciones sin foco de los desplegables tienen un halo difuso. | a) `box-shadow: none` sin foco, con la sombra nítida solo en la enfocada; b) dejarlo. |
| 11 | R2-32 | acceso-rapido/005, 016 | El toggle encendido dentro de la barra enfocada se ve como un rectángulo blanquecino con trama. | a) riel `--nier-paper-hi` sin trama y con borde crema de 1px; b) dejarlo (es el diseño U12). |
| 12 | R4-15, R4-17 | opciones-tema/001–006, 025, 028 | Trama y cuadrícula forman dos retículas que compiten. Con "Paleta NieR", el arte claro se funde con la página. | Trama: a) puntos en las intersecciones cada 4 celdas; b) más opacidad solo sin cuadrícula; c) dejarla. Carátulas: a) filete de tinta de 2px (`outline-offset: -2px`) con la opción activa; b) dejarlas. |

## Verificar / cobertura

Estos puntos no se cuentan como defectos: primero hay que confirmarlos.

| # | ids | capturas | qué verificar | acción |
|---|---|---|---|---|
| V1 | R1-07 (avatares), R2-08, R1-15 (avatar de la vista previa) | configuracion/209–215, 165–175; acceso-rapido/003; juego-en-curso/004 | Los avatares salen como cuadrados de tinta lisos. **El recorrido corrió con `--privacy`, que enmascara los avatares**: lo más probable es que sean la máscara y no un fallo del tema. | Mirar una captura sin privacidad (sin publicarla). Si siguen tapados, buscar el `background` o el filtro del tema sobre el `img`. En el QAM, la fila que tiene solo el ícono de móvil y no muestra nombre se revisa en la misma pasada. |
| V2 | R2-06 | notificaciones/003 | El toast de "amigo conectado" no quedó capturado. | Repetir con demora antes de disparar, o sostener el toast. Se hace junto con B1. |
| V3 | R2-14 | juego-en-curso/003 | La ventana del QAM en juego está pintada de papel también fuera del panel (x>652). Si esa zona es transparente en el juego real, taparía el juego. | Comprobar con un juego en curso. Si tapa: papel solo en `.quickaccessmenu_QuickAccessMenu` y `body`/root transparentes. |
| V4 | R2-33 (brillo) | acceso-rapido/018 | El slider "brillo de la cápsula" de SteamGridDB dice "NADA" con la pista llena. | Si el slider es inverso por diseño del plugin, no hay nada que hacer desde el tema. |
| V5 | R4-20 | opciones-tema/007–012, 025–031 | Glitch al enfocar y Carátulas en el menú y en Configuración no quedaron probados. No hay ninguna captura con combinaciones. | En el crawler: capturar unos 80ms después de un cambio de foco (glitch), capturar carátulas en biblioteca y página de juego, y una captura de peor caso (Zen + Marcadas + Trama + Paleta) en Configuración y en inicio. |

## Detalles propuestos (objetivo 5, gusto)

Los seis mejores, unificados entre los cuatro revisores.

1. **Toast como "transmisión YoRHa" con foto de archivo** (R2 d1 + d6). Placa de papel con una barra de título fina de tinta ("AVISO", "LOGRO", "UNIDAD EN LÍNEA") en versalitas espaciadas, ■ de acento del tipo a la izquierda y entrada en escalón (`steps(3)`) de izquierda a derecha, que reutiliza `--nier-glitch` si está activo. La miniatura va en sepia con marco de tinta de 1px y dos escuadras de 6px en las esquinas. Se monta sobre B1, B4 y B3.
2. **Placa "ARCHIVO SIN IMAGEN"** (R3 d1). Para cápsulas sin arte (E8) y perfiles sin fondo (E7): panel `--nier-panel-deep` con el nombre en tinta, ■ arriba a la izquierda y un código "NO.0042" en `--nier-ink-soft` abajo a la derecha, como las fichas del archivo de NieR.
3. **Estados vacíos con voz de Pod / "SIN DATOS"** (R1 d6 + R3 d5). En Bluetooth, Remote Play, la tienda sin resultados y Multimedia sin capturas, un "■ SIN DATOS" con tracking amplio y la regla `--nier-ticks` debajo, o el texto de Steam precedido de "Pod 042:" en `--nier-ink-soft`. Con la opción glitch activa, el ■ parpadea lento (opacidad 1→0,6 cada 2s).
4. **Amigos como unidades** (R4 d1 + R2 d5). Cada amigo es una barra de opción con ■ y su estado en mayúsculas chicas tipo terminal ("EN LÍNEA", "JUGANDO: …"): ■ menta para en línea y ■ menta con `steps(2)` muy lento para en juego. El mismo ■ menta marca el "juego en curso" en el menú principal (reemplaza la línea azul de B6).
5. **Medidores con regla de marcas** (R1 d2 + R3 d3). La barra de uso de Almacenamiento y la de progreso de Descargas como medidores NieR: bloques como los sliders, la parte usada en tinta (o salmón en descargas), la libre hueca, `--nier-ticks` cada 10 % debajo y porcentaje en números tabulares.
6. **Contador de posición en listas largas** (R1 d3). En los desplegables largos (zona horaria, región de descarga, resoluciones), un "023/148" chico en la esquina de la hoja, como los listados de objetos de NieR. Además dice dónde estás, que hoy no se ve.
