# Album Cover Spinner

Muestra en pantalla completa la tapa del disco que está sonando en Spotify, girando como un vinilo. Pensado para poner en un monitor extra mientras pasás música en un evento.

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
3. Abrí **http://localhost:8765** en el navegador.
4. Arrastrá la ventana al monitor extra y apretá **F** (o doble clic) para ponerla en pantalla completa.

Para cortar el servidor, apretá `Ctrl + C` en la Terminal.

### Primera vez (macOS)

macOS va a preguntar si la Terminal puede controlar Spotify. Hay que aceptar. Si lo rechazaste por error, activalo en
**Configuración del Sistema → Privacidad y seguridad → Automatización → Terminal → Spotify**.

En Linux no hay que dar ningún permiso.

## Teclas

| Tecla | Qué hace |
|-------|----------|
| `F` / doble clic | Entra o sale de pantalla completa |
| `T` | Oculta o muestra el nombre del tema y el artista (sin texto, el disco se agranda) |
| `↑` | El disco gira más rápido |
| `↓` | El disco gira más lento |

## Cómo funciona

- `server.py` le pregunta a Spotify qué está sonando (tema, artista, álbum y URL de la tapa) y lo devuelve en `/now`. En macOS lo hace por AppleScript; en Linux, por MPRIS (D-Bus) con `busctl`, que viene con systemd.
- `index.html` consulta ese dato cada 1,5 segundos y muestra la tapa girando con efecto de vinilo y la misma tapa desenfocada de fondo. Cuando cambia el tema, la tapa cambia con un fundido. Si pausás, el disco se frena.

## Consejos para el evento

- Desactivá el reposo y el protector de pantalla de la compu (en GNOME: Configuración → Energía y Privacidad → Bloqueo de pantalla).
- Si la página dice **"Sin conexión con server.py"**, el servidor no está corriendo: volvé a ejecutar el paso 2.
- Si dice **"Spotify está cerrado"**, abrí la app de Spotify.
- Si el puerto 8765 está ocupado, cambiá `PORT` en `server.py` y usá ese número en la URL.

## Créditos

- Fuentes: [Inter](https://rsms.me/inter/) y [Rubik](https://fonts.google.com/specimen/Rubik), las dos con SIL Open Font License. Van en `fonts/` para no depender de un CDN.
- El isotipo del centro del disco es el de [Cutback](https://cutback.surf).
