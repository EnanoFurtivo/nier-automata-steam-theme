# Publicar en la tienda de CSS Loader (DeckThemes)

La tienda que usa CSS Loader es [deckthemes.com](https://deckthemes.com). Este documento dice
qué pide, cómo cumple el tema y los pasos exactos para mandarlo. Nada de esto se hace solo:
el envío lo hacés vos, con tu cuenta.

## Requisitos (fuentes primarias, revisadas en diciembre de 2026)

Fuentes: [docs.deckthemes.com/Submission](https://docs.deckthemes.com/Submission/),
[docs.deckthemes.com/CSSLoader/Features](https://docs.deckthemes.com/CSSLoader/Features/),
el código del sitio ([DeckThemes/DeckThemes](https://github.com/DeckThemes/DeckThemes),
`components/Submit/`, `.env`), el del backend que valida los envíos
([DeckThemes/CssLoader-ThemeApi](https://github.com/DeckThemes/CssLoader-ThemeApi):
`ValidateCssThemeTask.cs`, `CssManifestV1…V9Validator.cs`, `SubmissionService.cs`,
`appsettings.example.json`) y el de CSS Loader
([DeckThemes/SDH-CssLoader](https://github.com/DeckThemes/SDH-CssLoader), `css_theme.py`:
`CSS_LOADER_VER = 9`).

| Requisito | Cómo está el tema |
|---|---|
| Tema descomprimido ≤ 10 MiB (el backend lo mide y lo rechaza si pasa) y zip ≤ 10 MiB | 7,2 MiB / 7,0 MiB. Las tipografías pasaron de TTF a WOFF (sin pérdida: todas las tablas quedan idénticas byte a byte); con TTF eran 12,4 MiB y la tienda lo rechazaba |
| `manifest_version` 1–9 | 9 (lo máximo que aceptan CSS Loader y la tienda; `display_name` necesita 9) |
| `name` sin `/`, ≤ 100 caracteres, no usado por otro tema | `NieR-Automata` (en la tienda no hay otro tema CSS con ese nombre) |
| `author` ≤ 100, `version` ≤ 16, `description` ≤ 1000 | `EnanoFurtivo`, `v1.0`, descripción en inglés de 221 caracteres |
| `target` válido y marcado bien | `System-Wide` (el tema viste todo el modo juego) |
| Opciones (`patches`) con `values` y el `default` dentro; tipos `dropdown`/`checkbox`/`slider`/`none` | Sí (lo revisan `dev/package.py` y los tests) |
| Cada archivo de `inject` existe y es `.css` | Sí |
| Tema system-wide que toca el teclado: el teclado tiene que poder apagarse | Nueva opción **Teclado en pantalla** (Sí por defecto). La búsqueda universal pasó a `css/search.css` para que no se apague con el teclado |
| Variables CSS propias con prefijo único | Todas son `--nier-*`; las demás (`--radius-*`, `--keycap-*`, …) son de Steam y el tema solo las pisa |
| `*` y `!important` solo si hace falta | Se usan para ganarle a los estilos en línea de Steam; no se tocó el CSS visual |
| No incluir otros temas; usar `dependencies` | No incluye ni depende de otros temas |
| Autor original o permiso; derechos del contenido del autor o atribuidos | Tema propio (MIT). Tipografías SIL OFL 1.1 e ícono de red LGPL (KDE Breeze), con sus licencias en el zip y atribución en `NOTICE.txt` |
| Apto para todo público | Sí |
| Funciona en SteamOS estable y beta, Decky Loader y CSS Loader actuales | Probado en CachyOS (Steam estable). **Pendiente:** probarlo en el canal beta de Steam antes de mandarlo |
| Imágenes: 1 a 5, JPG o PNG, ≤ 1 MiB cada una; sin texto agregado salvo para explicar opciones | 5 capturas en modo privacidad (dist/imagenes/). La de carátulas tiene rótulos con los nombres de la opción, que es lo permitido |

Propiedad intelectual: NieR:Automata es de Square Enix (desarrollado por PlatinumGames). El
tema no usa assets del juego: `art/backdrop.svg` es un dibujo propio (círculos y líneas a 45°
que imitan la geometría del fondo del juego) y el único ícono externo es el de red de KDE
Breeze. La descripción y `NOTICE.txt` lo aclaran.

## Armar el paquete

Desde la raíz del repo:

```sh
python3 dev/build.py      # si cambiaste algo en dev/src/
python3 dev/package.py    # revisa todo y escribe dist/
```

Sale `dist/NieR-Automata-v1.0.zip` (el tema en la raíz del zip: `theme.json`, `css/`,
`fonts/`, `art/`, `icons/`, `LICENSE`, `NOTICE.txt`) y `dist/imagenes/` con las 5
capturas numeradas en el orden de subida. `dist/` lo ignora git. `python3 dev/package.py
--check` solo revisa. Si algo no cumple, termina con código 1 y dice qué.

Antes de mandar: `python3 -m dev.tools.privacy_check` tiene que decir `limpio`.

## Pasos para enviarlo

1. Entrá a [deckthemes.com](https://deckthemes.com) e iniciá sesión (la cuenta se crea con
   Discord). Si querés, agregá un correo de contacto cuando lo pida.
2. Abrí [deckthemes.com/submit](https://deckthemes.com/submit) y elegí **CSS Loader** como tipo.
3. Método: **Zip**. Subí `dist/NieR-Automata-v1.0.zip`.
   (Git no sirve con este repo tal cual: el backend copia la subcarpeta entera y la raíz
   del repo pesa más de 10 MiB por las capturas y `dev/`.)
4. Metadatos:
   - **Theme Target:** `Use JSON Value` (usa `System-Wide` del `theme.json`).
   - **Images:** subí las 5 de `dist/imagenes/` en orden (la primera es la portada).
   - **Description:** pegá la descripción de abajo (si lo dejás vacío usa la del `theme.json`).
5. Leé los términos, esperá los 10 segundos y marcá la casilla. Enviá.
6. La tienda valida el zip (manifiesto, tamaño y un validador de CSS cuyos avisos ve el
   revisor) y lo deja **pendiente de revisión** manual. Podés tener hasta 2 envíos activos;
   si reenviás el mismo nombre, el pendiente anterior se rechaza solo.
7. Para actualizarlo después: subí `version` en `theme.json` (no puede repetir la publicada),
   `python3 dev/package.py` y mandá el zip nuevo con el mismo `name`.

Ayuda de la tienda: su [Discord](https://discord.gg/HsU72Kfnpf).

## Textos para la tienda

**Nombre visible:** NieR:Automata (`display_name`; la carpeta queda `NieR-Automata`).

**Target:** System-Wide.

**Descripción** (inglés; la tienda acepta hasta 1000 caracteres y esta tiene 920):

```
Paper, ink and squares: Steam's game mode dressed as the NieR:Automata menus.

Beige paper with a fine grid, dark ink, option bars with a solid square, the focused option inverted with the NieR cursor, dotted borders, ghosted titles and a short glitch as you move. Covers the main menu, Quick Access (Decky included), home, library, game pages, settings, on-screen keyboard, search, context menus, dialogs and notifications.

Options: background pattern, focus glitch, grid (off / soft / strong), artwork (original / sepia / NieR palette), menu icons (squares or Steam's), on-screen keyboard on/off, typeface (M PLUS 1p / Zen Kaku Gothic / Motiva Sans) and an HDR adjustment.

Unofficial fan theme. NieR:Automata belongs to Square Enix; this theme is not affiliated with them and uses no game assets. Fonts: M PLUS 1p and Zen Kaku Gothic New (SIL OFL 1.1). Source (MIT): github.com/EnanoFurtivo/nier-automata-steam-theme
```

**Imágenes** (en este orden): menú principal, inicio, biblioteca, acceso rápido y la
comparación de la opción Carátulas.
