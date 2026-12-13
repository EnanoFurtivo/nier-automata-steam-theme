# Extras (fuera del tema)

Cosas opcionales que viven **fuera** de la carpeta del tema. No las instala CSS Loader: se copian a mano.

## nier-desktop-mute: sin música de menú en el escritorio

Audio Loader (plugin de Decky), con sus funciones legacy activadas, reproduce la música de menú de NieR desde el `SharedJSContext` de Steam. Decky también corre cuando Steam está abierto en el escritorio de KDE, así que la música sigue sonando ahí.

`nier-desktop-mute` corre solo en la sesión de escritorio. Espera al depurador CEF de Steam (`localhost:8080`, el puerto que abre Decky) y deja en `SharedJSContext` un pequeño guardián que llama a `window.AUDIOLOADER_MENUMUSIC.pause()` cada 2 s. Hace falta repetirlo porque Audio Loader vuelve a arrancar la música cuando se cierra un juego o cuando se recarga el plugin, y `pause()` sobre una música ya pausada no hace nada. Si Steam se reinicia, el script vuelve a instalar el guardián. No toca archivos de Steam ni de Audio Loader.

No hace nada en el modo juego: sale si la sesión no es KDE y no inyecta nada mientras el proceso `steam` pertenezca a gamescope.

Instalación:

```sh
install -Dm755 dev/extras/nier-desktop-mute ~/.local/bin/nier-desktop-mute
mkdir -p ~/.config/autostart && sed "s|@HOME@|$HOME|" dev/extras/nier-desktop-mute.desktop > ~/.config/autostart/nier-desktop-mute.desktop
```

Comprobación (en el escritorio, con Steam abierto): la música de menú deja de sonar a los pocos segundos de que Steam termina de cargar. A mano: `~/.local/bin/nier-desktop-mute --once` imprime `instalado` (o `ya estaba`). Si cerrás un juego en el escritorio, la música puede asomar hasta 2 s y vuelve a pausarse.

Desinstalación: borrá los dos archivos y ejecutá `pkill -f nier-desktop-mute`. La música vuelve a sonar en el escritorio al siguiente arranque de Steam (o al instante con `window.AUDIOLOADER_MENUMUSIC.play()` desde el depurador).
