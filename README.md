# Album Cover Spinner

Muestra en pantalla completa la tapa del disco que está sonando en Spotify, girando como un vinilo. Pensado para poner en un proyector o un monitor extra mientras pasás música en un evento, con una segunda ventana para manejar lo que se ve: video de fondo, placas y una botonera de sonidos.

![Album Cover Spinner: tapa del disco girando como un vinilo en pantalla completa](screenshot.jpg)

## Requisitos

- macOS o Linux con la **app de escritorio de Spotify** (no funciona con el reproductor web)
- Python 3 (no hace falta instalar nada más)
- Internet (las tapas se bajan de Spotify)

## Uso

1. Abrí Spotify y poné algo a sonar.
2. En la Terminal:
   ```
   cd album_cover_spinner
   python3 server.py
   ```
3. Abrí la **pantalla** en **http://localhost:8765** y el **control** en **http://localhost:8765/control** (o con el botón «Abrir pantalla» del control).
4. Arrastrá la ventana de la pantalla al proyector y apretá **F** (o doble clic) para ponerla en pantalla completa. El control queda en la pantalla de la compu.

Para cortar el servidor, apretá `Ctrl + C` en la Terminal.

### Primera vez (macOS)

macOS va a preguntar si la Terminal puede controlar Spotify. Hay que aceptar. Si lo rechazaste por error, activalo en
**Configuración del Sistema → Privacidad y seguridad → Automatización → Terminal → Spotify**.

En Linux no hay que dar ningún permiso.

## El control

Todo lo que se toca en el control se ve en la pantalla en menos de un segundo.

| Sección | Qué hace |
|---------|----------|
| **Ahora suena** | Muestra el tema y permite ocultar o mostrar el tema y el artista en la pantalla |
| **Fondo** | Elige qué va detrás del disco: la tapa desenfocada (el fondo de siempre), un archivo de video o un video de YouTube, en loop y sin sonido. Con un video de fondo aparece una miniatura que sigue a la pantalla, con una barra y botones para adelantarlo o atrasarlo |
| **Placas** | Tapa la pantalla con un cartel de título y bajada. Hay placas guardadas y se puede escribir una en el momento; «Guardar» la suma a la lista |
| **Sonidos** | Botonera de efectos. Suenan en la ventana del control, así que salen por el mismo audio que la música |

### Videos y sonidos

Se suben desde el control («Subir video», «Subir sonido») o se copian a mano a las carpetas `videos/` y `sounds/`; aparecen solos en unos segundos.

- Videos: `.mp4`, `.m4v`, `.mov`, `.webm`
- Sonidos: `.mp3`, `.wav`, `.ogg`, `.m4a`

Esas carpetas no van al repo: los archivos hay que llevarlos a la compu que se use en el evento. Las placas guardadas sí viajan, en `placas.json`.

### Video de YouTube

En **Fondo**, pegá el link y tocá «Poner de fondo». Con YouTube de fondo el video pasa a ser lo principal: el disco se achica y va abajo a la derecha. Si el link trae el momento (`&t=90s`), arranca desde ahí. Dos cosas a saber:

- Necesita internet todo el tiempo, y YouTube puede pasar publicidad antes del video.
- No todos los videos se dejan: hay dueños que no permiten reproducirlos fuera de YouTube. En ese caso el control dice «Este video no se puede insertar» y la pantalla se queda con la tapa de fondo. Conviene probar el link antes del evento.

## Teclas

En la pantalla:

| Tecla | Qué hace |
|-------|----------|
| `F` / doble clic | Entra o sale de pantalla completa |
| `T` | Oculta o muestra el nombre del tema y el artista (sin texto, el disco se agranda) |
| `↑` | El disco gira más rápido |
| `↓` | El disco gira más lento |

En el control:

| Tecla | Qué hace |
|-------|----------|
| `1` a `9` | Dispara los primeros nueve sonidos |
| `Esc` | Corta los sonidos |

## Cómo funciona

- `server.py` le pregunta a Spotify qué está sonando (tema, artista, álbum y URL de la tapa) y lo devuelve en `/now`. En macOS lo hace por AppleScript; en Linux, por MPRIS (D-Bus) con `busctl`, que viene con systemd.
- También guarda lo que eligió el control (el video de fondo, la placa y si se ve el tema) y lo devuelve en `/state`, junto con la posición del video, que la pantalla le manda una vez por segundo a `/progress`.
- `index.html` es la pantalla: consulta `/now` cada 1,5 segundos y `/state` dos veces por segundo. Muestra la tapa girando con efecto de vinilo; cuando cambia el tema, la tapa cambia con un fundido, y si pausás, el disco se frena.
- `control.html` es el control: le manda los cambios al servidor y reproduce los sonidos.
- El servidor escucha sólo en esta compu (`127.0.0.1`): la pantalla y el control se abren en el mismo equipo.

El cartel de arriba a la izquierda dice «Surf Meetup»: para otro evento, cambiá el texto de `.tag` en `index.html`.

## Consejos para el evento

- Desactivá el reposo y el protector de pantalla de la compu (en GNOME: Configuración → Energía y Privacidad → Bloqueo de pantalla).
- Probá los videos antes: un `.mov` con un códec raro puede no reproducirse en el navegador. Si no arranca, queda la tapa de fondo.
- Si la página dice **"Sin conexión con server.py"**, el servidor no está corriendo: volvé a ejecutar el paso 2.
- Si dice **"Spotify está cerrado"**, abrí la app de Spotify.
- Si el puerto 8765 está ocupado, cambiá `PORT` en `server.py` y usá ese número en la URL.

## Créditos

- Fuentes: [Inter](https://rsms.me/inter/) y [Rubik](https://fonts.google.com/specimen/Rubik), las dos con SIL Open Font License. Van en `fonts/` para no depender de un CDN.
- El wordmark del cartel es el de [Cutback](https://cutback.surf).
