# Publicar en la tienda de CSS Loader (DeckThemes)

La tienda que usa CSS Loader es [deckthemes.com](https://deckthemes.com). Este documento dice
qué pide, cómo cumple el tema y los pasos exactos para mandarlo. Nada de esto se hace solo:
el envío lo hacés vos, con tu cuenta.

## Requisitos (fuentes primarias, revisadas en diciembre de 2026)

La lista completa, requisito por requisito con cita, fuente, estado y evidencia, está en
[`COMPLIANCE.md`](COMPLIANCE.md) (en inglés). Esta tabla es el resumen.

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
| Tema descomprimido ≤ 10 MiB (el backend lo mide y lo rechaza si pasa) y zip ≤ 10 MiB | 5,1 MiB / 4,9 MiB. Las tipografías van en WOFF2 (sin pérdida: cada glifo y cada tabla quedan idénticos al descomprimir; solo se cae la firma DSIG); con TTF eran 12,4 MiB y la tienda lo rechazaba. La conversión la hizo una vez `dev/tools/fonts_woff2.py`, que necesita `brotli` |
| `manifest_version` 1–9 | 9 (lo máximo que aceptan CSS Loader y la tienda; `display_name` necesita 9) |
| `name` sin `/`, ≤ 100 caracteres, no usado por otro tema | `NieR-Automata` (en la tienda no hay otro tema CSS con ese nombre) |
| `author` ≤ 100, `version` ≤ 16, `description` ≤ 1000 | `EnanoFurtivo`, `v1.0.0` (semver, como recomienda la documentación), descripción en inglés de 221 caracteres |
| `target` válido y marcado bien | `System-Wide` (el tema viste todo el modo juego) |
| Opciones (`patches`) con `values` y el `default` dentro; tipos `dropdown`/`checkbox`/`slider`/`none` | Sí (lo revisan `dev/package.py` y los tests) |
| Cada archivo de `inject` existe y es `.css` | Sí |
| Tema system-wide que toca el teclado: el teclado tiene que poder apagarse | Nueva opción **Teclado en pantalla** (Sí por defecto). La búsqueda universal pasó a `css/search.css` para que no se apague con el teclado |
| Variables CSS propias con prefijo único | Todas son `--nier-*`; las demás (`--radius-*`, `--keycap-*`, …) son de Steam y el tema solo las pisa |
| `*` y `!important` solo si hace falta | Se usan para ganarle a los estilos en línea de Steam; no se tocó el CSS visual |
| No incluir otros temas; usar `dependencies` | No incluye ni depende de otros temas |
| Autor original o permiso; derechos del contenido del autor o atribuidos | Tema propio (MIT). Tipografías SIL OFL 1.1, con sus licencias en el zip y atribución en `NOTICE.txt` |
| Apto para todo público | Sí |
| Funciona en SteamOS estable y beta, Decky Loader y CSS Loader actuales | Probado en CachyOS (Steam estable). **Pendiente:** probarlo en el canal beta de Steam antes de mandarlo |
| Imágenes: 1 a 5, JPG o PNG, ≤ 1 MiB cada una; sin texto agregado salvo para explicar opciones | 5 capturas en modo privacidad (dist/imagenes/). La de carátulas tiene rótulos con los nombres de la opción, que es lo permitido |

Propiedad intelectual: NieR:Automata es de Square Enix (desarrollado por PlatinumGames). El
tema no usa assets del juego: `art/backdrop.svg` es un dibujo propio (círculos y líneas a 45°
que imitan la geometría del fondo del juego) y no hay íconos externos: los de Steam se
pintan con CSS. La descripción y `NOTICE.txt` lo aclaran.

## Armar el paquete

Desde la raíz del repo:

```sh
python3 dev/build.py      # si cambiaste algo en dev/src/
python3 dev/package.py    # revisa todo y escribe dist/
```

Sale `dist/NieR-Automata-v1.0.0.zip` (el tema en la raíz del zip: `theme.json`, `css/`,
`fonts/`, `art/`, `LICENSE`, `NOTICE.txt`) y `dist/imagenes/` con las 5
capturas numeradas en el orden de subida. `dist/` lo ignora git. `python3 dev/package.py
--check` solo revisa. Si algo no cumple, termina con código 1 y dice qué.

Antes de mandar: `python3 -m dev.tools.privacy_check` tiene que decir `limpio`.

## Pasos para enviarlo (método Git, con la rama `store`)

La tienda clona el repo cuando apretás enviar y toma una carpeta; no vuelve a mirar el repo
sola. La raíz de `main` no sirve (pesa más de 10 MiB por las capturas y `dev/`), así que hay
una rama aparte, `store`, cuya raíz es exactamente el tema empaquetado (lo mismo que el zip).
La arma `dev/store_branch.py` con comandos internos de git: no toca tu carpeta de trabajo ni
la rama en la que estás, y cada commit de `store` solo tiene de padre al anterior de `store`.

### Cada versión

1. Con todo commiteado (si no, el script se niega), desde la raíz del repo:

   ```sh
   python3 -m unittest discover -s tests -t .   # tests offline
   python3 dev/store_branch.py --version v1.1.0   # la primera vez, sin --version (queda v1.0.0)
   ```

   `--version` escribe la versión en `theme.json` y la commitea sola ("Versión v1.1.0"); tiene
   que ser mayor que la anterior, porque la tienda rechaza una actualización con la misma
   versión. Después corre las revisiones de `dev/package.py`, regenera `store` ("Tienda:
   v1.1.0") e imprime los tres valores para pegar. `--dry-run` muestra qué entraría sin cambiar
   nada.
2. `python3 -m dev.tools.privacy_check` tiene que decir `limpio`. Después subí la rama (y la
   tuya, si querés): `git push origin store`. La tienda solo ve lo que está en GitHub.
3. Entrá a [deckthemes.com](https://deckthemes.com) (la cuenta se crea con Discord), abrí
   [deckthemes.com/submit](https://deckthemes.com/submit), elegí **CSS Loader** y el método
   **Git**, y pegá:
   - **Repo URL:** `https://github.com/EnanoFurtivo/nier-automata-steam-theme`
   - **Commit ID:** el SHA que imprimió el script (sin él, la tienda usaría la rama
     principal, que es demasiado grande)
   - **Subfolder:** vacío
4. Metadatos:
   - **Theme Target:** `Use JSON Value` (usa `System-Wide` del `theme.json`).
   - **Images:** el formulario pide al menos una en cada envío. Subí las 5 de
     `dist/imagenes/` en orden (`python3 dev/package.py` las deja ahí; la primera es la
     portada).
   - **Description:** pegá siempre la de abajo. Si queda vacía, la tienda usa la corta del
     `theme.json` y reemplaza la larga.
5. Leé los términos, esperá los 10 segundos, marcá la casilla y enviá.
6. La tienda clona ese commit, valida (manifiesto, tamaño y un validador de CSS cuyos avisos
   ve el revisor) y deja el envío **pendiente de revisión** manual, también en las
   actualizaciones. Podés tener hasta 2 envíos pendientes; si reenviás el mismo nombre, el
   pendiente anterior se rechaza solo. El estado se ve en tu perfil de deckthemes.com.

El método **Zip** sigue sirviendo como alternativa: mismos pasos, pero subiendo
`dist/NieR-Automata-<versión>.zip` (de `python3 dev/package.py`) en vez de pegar los tres
valores.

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
