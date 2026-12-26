# La Yapa · redes automáticas

Publica en Instagram, Facebook y TikTok lo que está aprobado en `contenido.json`, igual que Marea:
reels con voz chilena y música, carruseles e historias dibujados con la marca de layapa.cl.
Todo gratis: GitHub Actions, GitHub Pages, voz de Edge (es-CL-CatalinaNeural) y música CC BY de Kevin MacLeod.

## Cómo funciona

1. `contenido.json` tiene cada post con fecha, hora, escenas, voz y texto. **Solo sale lo que tenga `"aprobado": true`.**
2. Cada 30 minutos, el flujo **Publicar** revisa si toca algo aprobado (hora de Chile). Si GitHub llega más de 4 horas tarde, no publica.
3. Dibuja el reel, carrusel o historia (`render.py` + `voz.py`) y lo sube a la rama `medios`, que GitHub Pages deja en línea.
4. Lo publica en Instagram por la API oficial. Facebook lo recibe con "compartir automáticamente" de Instagram.
5. Los reels también van a TikTok, a la bandeja de la app (modo borrador): ahí lo publicas con un toque y puedes ponerle música en tendencia.
6. Guarda `resultado-<id>.json` en `medios` (así nunca publica dos veces) y avisa por correo.

## Probar sin publicar

Actions → **Publicar** → Run workflow → escribe el id (por ejemplo `r01-que-es-la-yapa`) y deja modo **prueba**.
Al terminar, el video o las imágenes quedan para descargar al final del resumen del flujo. No se publica nada.

En tu computador: `pip install -r requirements.txt` (y ffmpeg), luego `python layapa_redes.py --generar r01-que-es-la-yapa medios`.

## Puesta en marcha (una vez)

1. **Repositorio público** (GitHub Pages gratis necesita repo público). No hay nada secreto en el código: los tokens van como secretos.
2. **GitHub Pages:** después de la primera publicación existe la rama `medios`. Settings → Pages → Deploy from a branch → `medios` / root.
   Para que exista antes, corre una vez Publicar en modo publicar con un post de prueba, o crea la rama a mano con la carpeta `paginas/`.
3. **Token de Instagram (`IG_ACCESS_TOKEN`).** Sirven dos tipos:
   - **Usuario del sistema de Meta Business (empieza con `EAA`, no caduca).** Es el que Meta da a las apps nuevas.
     En business.facebook.com, portafolio La Yapa → Configuración → Usuarios → Usuarios del sistema → Agregar.
     Asígnale la app, la página de Facebook y la cuenta de Instagram, y genera el token con los permisos
     `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement` y `business_management`,
     caducidad "Nunca". El programa encuentra solo la cuenta @layapausiv a través de la página; si no, pon su ID en la variable `IG_USER_ID`.
   - **Instagram login (empieza con `IG`, dura 60 días).** Solo en apps antiguas con *API setup with Instagram login*.
     Se renueva solo cada lunes y para eso necesita el secreto `GH_PAT`.
   Después corre Actions → **Revisar conexión con Instagram**: muestra la cuenta y si hay permiso para publicar, sin publicar nada.
4. **Secreto `GH_PAT` (solo con token IG o TikTok):** token de GitHub (fine-grained) con permiso *Secrets: read and write* sobre este repo.
5. **Correo (opcional):** `GMAIL_USER` = layapausiv@gmail.com y `GMAIL_APP_PASSWORD` = una contraseña de aplicación de esa cuenta.
6. **TikTok (opcional):** en developers.tiktok.com, una app con *Content Posting API* y los permisos `user.info.basic`, `video.upload`, `video.publish`.
   Redirect URI: `https://<usuario>.github.io/<repo>/tiktok/`. Guarda `TIKTOK_CLIENT_KEY` y `TIKTOK_CLIENT_SECRET`, abre
   `https://<usuario>.github.io/<repo>/tiktok/?client_key=TU_CLIENT_KEY`, autoriza con @layapausiv y corre **Conectar TikTok** con el código.
   La app de TikTok de Marea también sirve si le agregas esa Redirect URI.

Los secretos los pegas tú directo en GitHub (Settings → Secrets and variables → Actions). Nunca van en el código ni por chat.

## Archivos

| Archivo | Qué hace |
|---|---|
| `contenido.json` | Plan de publicaciones (4 semanas desde el 21-12-2026) |
| `layapa_redes.py` | Decide qué toca, genera y publica (Instagram y TikTok), renueva el token |
| `render.py` | Dibuja reels (1080×1920), carruseles (1080×1350) e historias con la marca |
| `voz.py` | Voz (edge-tts, respaldo Azure gratis) y música con baja automática bajo la voz |
| `assets/` | Fuente Plus Jakarta Sans (licencia OFL) |
| `paginas/` | Página para conectar TikTok, publicada en la rama `medios` |
| `.github/workflows/publicar.yml` | Cada 30 min: publica lo aprobado que toque |
| `.github/workflows/renovar-token.yml` | Cada lunes: renueva el token IG (el EAA no caduca) |
| `.github/workflows/revisar-conexion.yml` | A mano: revisa token y cuenta sin publicar |
| `.github/workflows/conectar-tiktok.yml` | Una vez al año: conecta TikTok |

## Escenas disponibles en `contenido.json`

`gancho` (frase grande), `texto` (título + texto), `tarjeta` (tarjeta de puntos animada), `pasos` (lista numerada),
`chips` (etiquetas), `numero` (número grande + título) y `cierre` (logo + botón a la demo).
Las palabras entre `*asteriscos*` salen en naranja. `"claro": true` usa fondo claro. `"voz"` es lo que dice la locutora.

## Límites que conviene saber

- La API de Instagram no pone encuestas, stickers de enlace ni música de su biblioteca. Las historias de pregunta piden respuesta por mensaje.
- Si "compartir automáticamente en Facebook" no toma los posts hechos por API, se agrega la publicación directa en la página de Facebook.
- GitHub a veces atrasa los flujos programados (horas). La carpeta `reloj/` es un Worker de Cloudflare, como el de Marea, que dispara cada post a su hora:
  en `reloj/`, `npx wrangler deploy` y `npx wrangler secret put GH_TOKEN` (token fine-grained de usiv-code con *Actions: Read and write* solo sobre este repo).
  Revisa que funcione abriendo `https://layapa-reloj.<tu-subdominio>.workers.dev/?probar=1`.

## Facebook (directo en la página)

Lo que se publica en Instagram por la API **no** se comparte solo en Facebook, aunque las cuentas estén unidas. Por eso el robot publica también directo en la página La Yapa: reels como video y carruseles como post con fotos. Las historias quedan solo en Instagram.

Necesita que el token del usuario del sistema tenga el permiso **pages_manage_posts**. Mientras no lo tenga, el robot se lo salta sin error y el correo dice "el token aún no tiene pages_manage_posts". Para activarlo: business.facebook.com → Configuración → Usuarios del sistema → tu usuario → **Generar token**, app *La Yapa Redes*, marca los mismos permisos de antes **más pages_manage_posts**, y reemplaza el secreto `IG_ACCESS_TOKEN` en GitHub. Compruébalo con Actions → *Revisar conexión con Instagram* (debe decir "Publicar en la página de Facebook: SÍ"). Para apagarlo: variable `FACEBOOK_DIRECTO=no`.

## Correo después de cada publicación (lo envía GitHub)

Igual que Marea: al publicar llega un correo con los enlaces y, en los reels, el enlace para descargar el video y el texto para subirlo a TikTok. Se configura una vez:

1. Entra a myaccount.google.com con **layapausiv@gmail.com**, activa la **Verificación en 2 pasos** y en **myaccount.google.com/apppasswords** crea una contraseña de aplicación *La Yapa GitHub*.
2. En GitHub → layapa-redes → Settings → Secrets and variables → Actions, crea los secretos `GMAIL_USER` = `layapausiv@gmail.com`, `GMAIL_APP_PASSWORD` = las 16 letras sin espacios, y `CORREO_AVISO` = el correo donde quieres recibirlo.

## Historias destacadas del perfil

Instagram **no permite crear destacadas por API**. Por eso se arman en dos partes:

1. **GitHub publica las historias.** Están en `destacadas.json` (4 grupos: Cómo funciona y Demo como videos con voz; Rubros y Preguntas como imágenes). Ve a **Actions → Historias para destacadas → Run workflow**, elige el grupo y `prueba` para descargarlas, o `publicar` para subirlas. Solo publica las que tienen `"aprobado": true`, y no entran al calendario.
2. **En la app de Instagram, se agrupan una vez por destacada.** Ve a **Perfil → + Nuevo**, marca las historias del grupo, toca **Siguiente**, ponle el nombre y en **Editar portada** elige la imagen de `perfil/` (destacada-como-funciona.png, destacada-demo.png, destacada-rubros.png, destacada-preguntas.png). Las historias duran 24 horas, pero dentro de una destacada quedan para siempre.

## Ubicación en reels y carruseles

El programa pone una ubicación (por ejemplo Colina) en cada reel y carrusel si hay un número de ubicación en la variable `IG_LOCATION_ID` (Settings → Secrets and variables → Actions → Variables) o en `"ubicacion_id"` de `contenido.json`. El número es el de la ubicación en Instagram: busca "Colina" en la pestaña Lugares de Instagram, abre la ubicación y copia el número que sale en su enlace (`instagram.com/explore/locations/NÚMERO/...`). Si Instagram no acepta la ubicación, publica igual sin ella. Sin número, publica sin ubicación.

## TikTok por Buffer (como Marea)

TikTok no aprueba apps que solo publican en la cuenta de su dueño, por eso con la app propia los reels quedan en la bandeja de la app. Con Buffer salen solos y en público, igual que en Marea.

1. En **publish.buffer.com/settings/channels**, conecta el TikTok **@layapausiv** (puede ser la misma cuenta de Buffer de Marea).
2. En **publish.buffer.com/settings/api**, crea una clave con lectura y escritura de `account`, `posts` y `assets` (o usa la de Marea si es la misma cuenta).
3. En GitHub → **layapa-redes → Settings → Secrets and variables → Actions**, guárdala como `BUFFER_API_KEY`.
4. **Actions → Probar TikTok por Buffer** comprueba la conexión sin publicar.

Si la cuenta de Buffer tiene varios TikTok, se usa el que se llama `layapausiv` (o el de la variable `BUFFER_CANAL_ID`). Sin `BUFFER_API_KEY` se sigue usando la bandeja de la app. Los videos se marcan como hechos con IA por la voz sintética (`TIKTOK_IA=no` lo quita).
