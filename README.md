# NieR:Automata para el modo juego de Steam

Tema para [CSS Loader](https://docs.deckthemes.com/) (Decky) que viste el modo juego de Steam
(Big Picture / SteamOS) como los menús de NieR:Automata: papel beige con trama de puntos,
diagonales tenues y viñeta, tinta gris oscura, barras de opción con un cuadrado sólido
delante, la opción enfocada invertida con el cursor de NieR a la izquierda, la guarda de
puntos arriba y abajo, títulos con su copia "fantasma", un glitch corto al moverse y una
cuadrícula fina que escala con la resolución.

Es un tema de fan, sin assets del juego: la tipografía es M PLUS 1p (o Zen Kaku Gothic New),
las dos libres bajo SIL Open Font License e incluidas en `fonts/`.

Hecho y probado en CachyOS Handheld Edition, con un televisor 4K por HDMI.

## Qué cubre

Menú principal, acceso rápido (incluido Decky), inicio, biblioteca, página de juego, configuración, teclado en pantalla, búsqueda, menús contextuales y diálogos.

## Capturas

Tomadas en un televisor 4K con el modo privacidad (los avatares son cuadrados de tinta y el
modelo de la pantalla está tapado).

| | |
|---|---|
| ![Inicio](screenshots/01-inicio.jpg) Inicio | ![Biblioteca](screenshots/02-biblioteca.jpg) Biblioteca |
| ![Página de juego](screenshots/03-juego.jpg) Página de juego | ![Menú principal](screenshots/04-menu.jpg) Menú principal |
| ![Configuración › Pantalla](screenshots/05-configuracion.jpg) Configuración › Pantalla | ![Acceso rápido](screenshots/06-acceso-rapido.jpg) Acceso rápido |
| ![Menú contextual](screenshots/07-menu-contextual.jpg) Menú contextual | ![Propiedades del juego](screenshots/08-propiedades.jpg) Propiedades del juego |
| ![Teclado en pantalla](screenshots/09-teclado.jpg) Teclado en pantalla | ![Notificación](screenshots/10-toast.jpg) Notificación (detalle) |

![Carátulas: Color original, Sepia y Paleta NieR](screenshots/11-caratulas.jpg)
Opción Carátulas: Color original, Sepia y Paleta NieR.

## Opciones

Todas se cambian desde CSS Loader (menú de acceso rápido → CSS Loader → NieR:Automata):

| Opción | Valores | Por defecto |
|---|---|---|
| Trama de fondo | Sí / No | No |
| Glitch al enfocar | Sí / No | Sí |
| Cuadrícula | No / Suaves / Marcadas: una cuadrícula fina (líneas horizontales y verticales) sobre la pantalla; el grosor y la separación escalan con la altura de la pantalla | Marcadas |
| Carátulas | Color original / Sepia / Paleta NieR (un mapa de gradiente lleva cada imagen a la paleta del menú: tinta en las sombras, papel en las luces). Vale para todas las imágenes de juegos y los avatares, en todas las pantallas, el menú de acceso rápido y el overlay dentro del juego, también lo enfocado | Sepia |
| Íconos del menú | Cuadrados / Íconos de Steam | Cuadrados |
| Tipografía | M PLUS 1p / Zen Kaku Gothic / Steam (Motiva Sans) | M PLUS 1p |
| Ajuste para HDR | No / Suave / Medio / Fuerte: para usar Steam con HDR activado, donde la conversión SDR→HDR de gamescope deja el papel lavado y más blanco. Oscurece y desatura la familia del papel (≈ −6 %, −12 % y −18 % de luminosidad; Medio y Fuerte también −15 % y −25 % de saturación) manteniendo el tono y el contraste con la tinta. Solo cambia colores del tema: las carátulas no se tocan | No |

## Instalar

1. Instalá Decky Loader y, desde su tienda, CSS Loader.
2. Copiá esta carpeta a `~/homebrew/themes/NieR-Automata`.
3. Menú de acceso rápido (botón `…`) → ícono del enchufe → CSS Loader → activá **NieR:Automata**.

## Desactivar (o si algo se rompe)

El tema solo inyecta CSS: no toca archivos de Steam ni de otros plugins.

- **Normal:** CSS Loader → apagá **NieR:Automata**. Steam vuelve a verse como siempre al instante.
- **Si no podés llegar al menú:** cambiá a escritorio, abrí
  `~/homebrew/themes/NieR-Automata/config_USER.json` y poné `"active": false`,
  o mové la carpeta `NieR-Automata` fuera de `~/homebrew/themes/`. Volvé al modo juego.
- **Último recurso:** desactivá CSS Loader en Decky (Ajustes de Decky → Plugins).

## Cómo está hecho

- `theme.json`: manifiesto de CSS Loader (versión 9), qué CSS va a qué ventana y las opciones.
- `css/`: lo que inyecta CSS Loader. **Se genera**, no se edita a mano.
- `dev/src/`: las fuentes CSS, una por zona (`base`, `shell`, `mainmenu`, `qam`, `controls`,
  `library`, `gamepage`, `settings`, `keyboard`, `dialogs`, y `opt/` para las opciones).
- `dev/build.py`: genera `css/` desde `dev/src/`. Usa los nombres de clase estables de CSS Loader
  (`mainmenu_Item`, `gamepaddialog_Field`, …), así el tema sobrevive a las actualizaciones de
  Steam. Si la versión instalada de Steam todavía usa el hash anterior de una clase, agrega ese
  hash como respaldo (`:is(.nombre, [class~='hashAnterior'])`) solo para las clases listadas en `dev/prev_hash_needed.txt` (el respaldo en todas hacía el
  recálculo de estilos 4-7 veces más lento); tras una actualización de Steam: `python3 dev/build.py --detect-prev-hash`.

Después de editar algo en `dev/src/`:

```sh
python3 dev/build.py
```

y recargá los temas desde CSS Loader.

## Privacidad

El repositorio es público. Antes de cada `git push`, desde la raíz del repo:

```sh
python3 -m dev.tools.privacy_check
```

Tiene que terminar con `limpio` (código 0); si no, no publiques. Revisa los archivos que se
commitearían, todo el historial (`git log -p --all`, mensajes incluidos) y las firmas de autor y
committer. Busca `config_USER.json`, audio, rutas reales de la máquina (`/home/<usuario>/…`,
`/tmp/claude-<uid>/…`), correos que no sean noreply y capturas JPEG sin el marcador de modo
privacidad (`Comment=nier-privacy`).

Tus datos personales (correo, nombre, rutas propias) van en `dev/tools/privacy_denylist.local`,
uno por línea (`#` para comentarios). Ese archivo lo ignora git y el control nunca muestra su
contenido: solo dice dónde apareció cada dato y una pista enmascarada. Sin ese archivo solo
revisa los patrones genéricos y avisa.

## Licencia

MIT (ver `LICENSE`). Las tipografías conservan su licencia SIL OFL 1.1 y el ícono de red su licencia LGPL (KDE Breeze Icons).

## Créditos

- Tipografías: [M PLUS 1p](https://fonts.google.com/specimen/M+PLUS+1p) y
  [Zen Kaku Gothic New](https://fonts.google.com/specimen/Zen+Kaku+Gothic+New), SIL OFL 1.1
  (licencias en `fonts/`).
- Ícono de red por cable: [KDE Breeze Icons](https://invent.kde.org/frameworks/breeze-icons),
  LGPL-3.0-or-later (`icons/LICENSE-breeze.txt`).
- NieR:Automata es de Square Enix / PlatinumGames. Este tema no está afiliado ni usa assets del juego.
