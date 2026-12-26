#!/usr/bin/env python3
"""La Yapa · publicador de redes (Instagram, Facebook y TikTok), al estilo de Marea.

  python layapa_redes.py --buffer-revisar           # comprueba la conexión con Buffer (TikTok), no publica
  python layapa_redes.py --pendiente                 # ¿toca publicar algo ahora? (escribe id=... en GITHUB_OUTPUT)
  python layapa_redes.py --texto ID                  # muestra el texto del post
  python layapa_redes.py --generar ID medios         # dibuja el reel / carrusel / historia en la carpeta
  python layapa_redes.py --publicar ID medios        # publica en Instagram (y TikTok si es reel)
  python layapa_redes.py --revisar                   # revisa token y cuenta sin publicar nada
  python layapa_redes.py --renovar-token             # renueva el token de Instagram (lo deja en IG_TOKEN_NUEVO_ARCHIVO)
  python layapa_redes.py --tiktok-url CLIENT_KEY     # enlace para conectar TikTok
  python layapa_redes.py --tiktok-canjear CODIGO     # cambia el código por un refresh token

Solo publica posts con "aprobado": true en contenido.json. Facebook recibe los posts con
"Compartir automáticamente en Facebook" activado en Instagram.
"""
import datetime
import buffer_tiktok
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
TZ = ZoneInfo('America/Santiago')
VER = os.environ.get('GRAPH_VERSION', 'v21.0')
TIKTOK_API = 'https://open.tiktokapis.com/v2'


def log(*a):
    print(*a, flush=True)


def contenido():
    with open(os.path.join(DIR, 'contenido.json'), encoding='utf-8') as f:
        return json.load(f)['publicaciones']


def destacadas():
    ruta = os.path.join(DIR, 'destacadas.json')
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding='utf-8') as f:
        return json.load(f)['historias']


def plan_nuevo():
    """Plan propuesto (plan-2027.json). Solo sirve para generar muestras: el Vigía nunca lo mira."""
    ruta = os.path.join(DIR, 'plan-2027.json')
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding='utf-8') as f:
        return json.load(f)['publicaciones']


def post(id_):
    for p in contenido() + destacadas() + plan_nuevo():
        if p['id'] == id_:
            return p
    raise SystemExit(f'No existe el post "{id_}" en contenido.json ni en destacadas.json')


def huella(texto):
    return hashlib.sha1(' '.join((texto or '').split()).encode()).hexdigest()[:12]


def texto_post(p, tema_musica=None):
    t = p.get('texto', '')
    if tema_musica:
        from voz import credito
        t = t.replace('\n\n#', '\n\n' + credito(tema_musica) + '\n\n#', 1) if '\n\n#' in t else t + '\n\n' + credito(tema_musica)
    return t


# ---------------------------------------------------------------- ¿toca?
def _get_json(url, timeout=20):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'layapa-redes'}), timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def ya_publicado(id_):
    base = os.environ.get('PUBLIC_URL', '').rstrip('/')
    if not base:
        return False
    r = _get_json(f'{base}/resultado-{id_}.json?t={int(time.time())}')
    return bool(r and r.get('ok'))


def pendiente():
    if en_pausa():
        log('En pausa (archivo PAUSA):', en_pausa())
        return None
    ahora = datetime.datetime.now(TZ)
    ventana = float(os.environ.get('VENTANA_HORAS', '4'))
    elegido = None
    for p in contenido():
        if p.get('aprobado') is not True:
            continue
        cuando = datetime.datetime.fromisoformat(f"{p['fecha']}T{p.get('hora', '12:00')}").replace(tzinfo=TZ)
        if cuando <= ahora < cuando + datetime.timedelta(hours=ventana) and not ya_publicado(p['id']):
            elegido = p
            break
    salida = os.environ.get('GITHUB_OUTPUT')
    if elegido:
        log(f"Toca publicar: {elegido['id']} ({elegido['tipo']}, {elegido['fecha']} {elegido.get('hora')})")
        if salida:
            with open(salida, 'a') as f:
                f.write(f"id={elegido['id']}\ntipo={elegido['tipo']}\n")
    else:
        log('Nada aprobado para publicar ahora.')
    return elegido


# ---------------------------------------------------------------- generar
def generar(id_, carpeta):
    import render
    import voz
    p = post(id_)
    os.makedirs(carpeta, exist_ok=True)
    info = {'id': id_, 'tipo': p['tipo']}
    if p['tipo'] == 'reel' or (p['tipo'] == 'historia' and p.get('video')):
        tmp = os.path.join(carpeta, f'{id_}-tmp')
        os.makedirs(tmp, exist_ok=True)
        escenas = p['escenas']
        vs = voz.voces(escenas, tmp, log)
        dur = render.duraciones(escenas, vs)
        mudo = os.path.join(tmp, 'mudo.mp4')
        render.grabar_reel(escenas, mudo, dur)
        pistas, t = [], 0.0
        for v, d in zip(vs, dur):
            if v:
                pistas.append(dict(v, t=t + 0.3))
            t += d
        mus = voz.musica(p['fecha'], log)
        archivo = f'{id_}-reel.mp4' if p['tipo'] == 'reel' else f'{id_}-historia.mp4'
        voz.mezclar(mudo, os.path.join(carpeta, archivo), pistas, mus, log)
        if p['tipo'] == 'reel':
            info.update(archivos=[archivo], texto=texto_post(p, mus and mus['tema']))
            render.imagenes(escenas[:1], carpeta, f'{id_}-portada', 1080, 1920)
        else:
            info.update(archivos=[archivo])
    elif p['tipo'] == 'carrusel':
        info.update(archivos=render.imagenes(p['escenas'], carpeta, id_), texto=texto_post(p))
    elif p['tipo'] == 'historia':
        if p.get('de'):
            info.update(de=p['de'], archivos=[f"{p['de']}-reel.mp4"])  # el reel ya está en Pages
        else:
            info.update(archivos=render.imagenes(p['escenas'], carpeta, id_, 1080, 1920))
    else:
        raise SystemExit(f"Tipo desconocido: {p['tipo']}")
    with open(os.path.join(carpeta, f'{id_}.json'), 'w', encoding='utf-8') as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    log(f"Generado {id_}: {', '.join(info['archivos'])}")
    return info


# ---------------------------------------------------------------- Instagram
def _cfg():
    token = os.environ.get('IG_ACCESS_TOKEN', '')
    base = 'https://graph.facebook.com' if token.startswith('EAA') else os.environ.get('IG_API_BASE', 'https://graph.instagram.com').rstrip('/')
    return {'token': token, 'base': base, 'user': os.environ.get('IG_USER_ID', ''), 'url': os.environ.get('PUBLIC_URL', '').rstrip('/')}


TOPE_USO = float(os.environ.get('TOPE_USO_META', '75'))  # % de los límites de Meta en que el programa se detiene


class MetaFreno(RuntimeError):
    """Meta pidió frenar (límite de uso cerca o bloqueo). No se reintenta: se espera al próximo turno."""


def _uso(cabeceras):
    """Lee X-App-Usage y X-Business-Use-Case-Usage y devuelve el % más alto usado."""
    alto = 0.0
    for nombre in ('X-App-Usage', 'X-Business-Use-Case-Usage', 'X-Page-Usage'):
        crudo = cabeceras.get(nombre)
        if not crudo:
            continue
        try:
            datos = json.loads(crudo)
        except ValueError:
            continue
        grupos = [datos] if nombre != 'X-Business-Use-Case-Usage' else [x for v in datos.values() for x in v]
        for g in grupos:
            for k in ('call_count', 'total_cputime', 'total_time', 'acc_id_util_pct'):
                if isinstance(g.get(k), (int, float)):
                    alto = max(alto, float(g[k]))
            if g.get('estimated_time_to_regain_access'):
                alto = max(alto, 100.0)
    return alto


# Códigos de Meta que significan "para": límites de uso, bloqueo o restricción de la app/cuenta.
FRENAR = {4, 17, 32, 200, 368, 613, 80001, 80002, 80004, 80006}


def graph(url, datos=None):
    body = urllib.parse.urlencode(datos).encode() if datos is not None else None
    req = urllib.request.Request(url, data=body, method='POST' if body is not None else 'GET', headers={'User-Agent': 'layapa-redes'})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            uso = _uso(r.headers)
            if uso >= TOPE_USO:
                raise MetaFreno(f'Meta: uso al {uso:.0f}% del límite, se detiene hasta el próximo turno')
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode(errors='replace')
        try:
            codigo = json.loads(cuerpo).get('error', {}).get('code')
        except ValueError:
            codigo = None
        if codigo in FRENAR:
            raise MetaFreno(f'Meta pidió frenar ({e.code}, código {codigo}): {cuerpo[:300]}') from None
        raise RuntimeError(f'Instagram respondió {e.code}: {cuerpo[:400]}') from None


def en_pausa():
    """Archivo PAUSA en la raíz del repo: no se llama a Meta hasta borrarlo."""
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'PAUSA')
    return open(ruta, encoding='utf-8').read().strip() or 'en pausa' if os.path.exists(ruta) else ''


def _es_eaa(c):
    return c['token'].startswith('EAA')


def _usuario(c):
    """ID de la cuenta de Instagram. Con token IG lo da /me; con token EAA (usuario del sistema de
    Meta Business) se busca en las páginas que tiene asignadas, o se pone en la variable IG_USER_ID."""
    if c['user']:
        return c['user']
    tk = urllib.parse.quote(c['token'])
    if _es_eaa(c):
        buscado = os.environ.get('IG_USUARIO', 'layapausiv').lstrip('@').lower()
        r = graph(f"{c['base']}/{VER}/me/accounts?fields=name,instagram_business_account%7Bid,username%7D&limit=50&access_token={tk}")
        cuentas = [x['instagram_business_account'] for x in r.get('data', []) if x.get('instagram_business_account')]
        elegida = next((x for x in cuentas if (x.get('username') or '').lower() == buscado), cuentas[0] if len(cuentas) == 1 else None)
        if not elegida:
            vistas = ', '.join('@' + (x.get('username') or '?') for x in cuentas) or 'ninguna'
            raise RuntimeError('No encontré la cuenta de Instagram con este token (cuentas vistas: ' + vistas + '). '
                               'Asigna la página de Facebook al usuario del sistema, o pon el ID en la variable IG_USER_ID.')
        c['user'] = str(elegida['id'])
        log(f"Cuenta de Instagram: @{elegida.get('username')} ({c['user']})")
        return c['user']
    r = graph(f"{c['base']}/{VER}/me?fields=user_id,username&access_token={tk}")
    c['user'] = str(r.get('user_id') or r.get('id'))
    log(f"Cuenta de Instagram: @{r.get('username')} ({c['user']})")
    return c['user']


def revisar():
    """Revisa que el token sirva, sin publicar nada: cuenta, tipo de token y cupo de publicaciones."""
    c = _cfg()
    if not c['token']:
        raise SystemExit('Falta el secreto IG_ACCESS_TOKEN')
    log('Token:', 'usuario del sistema de Meta (EAA, no caduca)' if _es_eaa(c) else 'Instagram (IG, se renueva cada lunes)')
    u = _usuario(c)
    tk = urllib.parse.quote(c['token'])
    r = graph(f"{c['base']}/{VER}/{u}?fields=username,name,media_count,followers_count&access_token={tk}")
    log(f"Cuenta: @{r.get('username')} · {r.get('media_count', 0)} publicaciones · {r.get('followers_count', 0)} seguidores")
    try:
        cupo = graph(f"{c['base']}/{VER}/{u}/content_publishing_limit?fields=quota_usage,config&access_token={tk}")
        d = (cupo.get('data') or [{}])[0]
        log(f"Permiso para publicar OK · usadas {d.get('quota_usage', 0)} de {(d.get('config') or {}).get('quota_total', '?')} en 24 h")
    except Exception as e:
        raise SystemExit(f'El token lee la cuenta pero no tiene permiso para publicar (instagram_content_publish): {e}')
    if _es_eaa(c):
        try:
            perm = graph(f"{c['base']}/{VER}/me/permissions?access_token={tk}")
            dados = sorted(p['permission'] for p in perm.get('data', []) if p.get('status') == 'granted')
            log('Permisos del token: ' + ', '.join(dados))
            log('Publicar en la página de Facebook: ' + ('SÍ (pages_manage_posts)' if 'pages_manage_posts' in dados else 'NO, falta pages_manage_posts'))
        except Exception as e:
            log(f'No pude leer los permisos: {e}')
        try:
            pags = graph(f"{c['base']}/{VER}/me/accounts?fields=name,id,tasks&access_token={tk}")
            for p in pags.get('data', []):
                log(f"Página: {p.get('name')} (ID {p.get('id')}) · tareas: {', '.join(p.get('tasks') or [])}")
        except Exception as e:
            log(f'No pude leer las páginas: {e}')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(f"### Conexión con Instagram ✅\n\n@{r.get('username')} (ID {u}). No se publicó nada.\n")
    log('Conexión lista. No se publicó nada.')


def medir():
    """Solo lectura: alcance y reproducciones de cada publicación de Instagram (feed, reels e historias activas).
    Escribe una tabla en el resumen de Actions y una línea ::notice:: por publicación. No publica nada."""
    c = _cfg()
    if not c['token']:
        raise SystemExit('Falta el secreto IG_ACCESS_TOKEN')
    u = _usuario(c)
    tk = urllib.parse.quote(c['token'])
    filas = []

    def metricas(mid, listas):
        for lista in listas:
            try:
                r = graph(f"{c['base']}/{VER}/{mid}/insights?metric={lista}&access_token={tk}")
                return {m['name']: (m.get('values') or [{}])[0].get('value', m.get('total_value', {}).get('value')) for m in r.get('data', [])}
            except MetaFreno:
                raise
            except Exception as e:
                ultimo = str(e)[:160]
        return {'error': ultimo}

    cuenta = graph(f"{c['base']}/{VER}/{u}?fields=followers_count,media_count&access_token={tk}")
    medios = graph(f"{c['base']}/{VER}/{u}/media?fields=id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count&limit=50&access_token={tk}")
    for m in medios.get('data', []):
        tipo = m.get('media_product_type') or m.get('media_type')
        if tipo == 'REELS':
            listas = ['reach,views,saved,shares,total_interactions,ig_reels_avg_watch_time', 'reach,views,saved,shares,total_interactions', 'reach,plays,saved,shares']
        else:
            listas = ['reach,views,saved,shares,total_interactions', 'reach,impressions,saved', 'reach']
        filas.append({'tipo': tipo, 'fecha': m.get('timestamp', '')[:16], 'tema': (m.get('caption') or '').split('\n')[0][:60],
                      'me_gusta': m.get('like_count'), 'comentarios': m.get('comments_count'), 'link': m.get('permalink'), **metricas(m['id'], listas)})
    try:
        hist = graph(f"{c['base']}/{VER}/{u}/stories?fields=id,timestamp,permalink&access_token={tk}")
        for h in hist.get('data', []):
            filas.append({'tipo': 'HISTORIA', 'fecha': h.get('timestamp', '')[:16], 'tema': '(historia activa)', 'link': h.get('permalink'),
                          **metricas(h['id'], ['reach,views,replies,shares,total_interactions', 'reach,impressions,replies', 'reach'])})
    except MetaFreno:
        raise
    except Exception as e:
        log(f'No pude leer historias activas: {e}')
    log(f"Seguidores: {cuenta.get('followers_count')} · publicaciones: {cuenta.get('media_count')}")
    print(f"::notice title=cuenta::seguidores={cuenta.get('followers_count')} publicaciones={cuenta.get('media_count')}")
    for f in filas:
        print('::notice title=medida::' + json.dumps(f, ensure_ascii=False).replace('%', '%25').replace('\n', ' '))
    with open(os.path.join(os.environ.get('RUNNER_TEMP', '.'), 'medidas.json'), 'w', encoding='utf-8') as fh:
        json.dump({'cuenta': cuenta, 'publicaciones': filas}, fh, ensure_ascii=False, indent=1)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write('### Medidas de Instagram (solo lectura)\n\n| tipo | fecha | tema | alcance | vistas | guardados | compartidos |\n|---|---|---|---|---|---|---|\n')
            for x in filas:
                f.write(f"| {x['tipo']} | {x['fecha']} | {x['tema']} | {x.get('reach', '')} | {x.get('views', x.get('plays', ''))} | {x.get('saved', '')} | {x.get('shares', '')} |\n")
    log('Medición lista. No se publicó nada.')


def buscar_lugar(q):
    """Solo lectura: busca páginas de lugar en Facebook para usar como ubicación (location_id) en Instagram."""
    c = _cfg()
    tk = urllib.parse.quote(c['token'])
    for url in (f"{c['base']}/{VER}/pages/search?q={urllib.parse.quote(q)}&fields=id,name,location,link&limit=15&access_token={tk}",):
        try:
            r = graph(url)
            for x in r.get('data', []):
                print('::notice title=lugar::' + json.dumps(x, ensure_ascii=False))
        except Exception as e:
            print('::notice title=lugar-error::' + str(e)[:300])


def descubrir(archivo):
    """Solo lectura: revisa cuentas de Instagram de negocios (business_discovery) para armar la lista de locales a seguir.
    No sigue a nadie ni publica nada."""
    c = _cfg()
    u = _usuario(c)
    tk = urllib.parse.quote(c['token'])
    campos = 'username,name,biography,website,followers_count,media_count,media.limit(1){timestamp}'
    for loc in json.load(open(archivo, encoding='utf-8')):
        for h in loc['h']:
            try:
                r = graph(f"{c['base']}/{VER}/{u}?fields=business_discovery.username({h}){{{campos}}}&access_token={tk}")
            except MetaFreno:
                raise
            except Exception:
                continue
            b = r.get('business_discovery', {})
            ult = ((b.get('media') or {}).get('data') or [{}])[0].get('timestamp', '')
            print('CUENTA ' + json.dumps({'local': loc['n'], 'handle': b.get('username'), 'nombre': b.get('name'),
                  'bio': (b.get('biography') or '')[:160].replace('\n', ' '), 'web': b.get('website'), 'seguidores': b.get('followers_count'),
                  'publicaciones': b.get('media_count'), 'ultima': ult[:10]}, ensure_ascii=False).replace('%', '%25'))
            time.sleep(1)


def _esperar(c, cont, que, intentos=20, seg=20):
    for _ in range(intentos):
        r = graph(f"{c['base']}/{VER}/{cont}?fields=status_code&access_token={urllib.parse.quote(c['token'])}")
        if r.get('status_code') == 'FINISHED':
            return
        if r.get('status_code') == 'ERROR':
            raise RuntimeError(f'Instagram no pudo procesar {que}: {r}')
        time.sleep(seg)
    raise RuntimeError(f'Instagram tardó demasiado en procesar {que}')


def lugar_id():
    """Ubicación para reels y carruseles (página de lugar de Facebook, p. ej. Colina). Variable IG_LOCATION_ID
    o "ubicacion_id" en contenido.json. Vacío = sin ubicación."""
    v = os.environ.get('IG_LOCATION_ID', '').strip()
    if not v:
        with open(os.path.join(DIR, 'contenido.json'), encoding='utf-8') as f:
            v = str(json.load(f).get('ubicacion_id') or '').strip()
    return v


def _crear_con_lugar(url, datos):
    """Crea el contenedor con ubicación; si Instagram rechaza la ubicación, lo crea sin ella (no deja de publicar)."""
    lid = lugar_id()
    if lid:
        try:
            return graph(url, dict(datos, location_id=lid))['id']
        except MetaFreno:
            raise
        except Exception as e:
            log(f'Instagram no aceptó la ubicación {lid}, publico sin ella: {e}')
    return graph(url, datos)['id']


def _publicar_ig(c, info):
    u = _usuario(c)
    base = f"{c['base']}/{VER}/{u}"
    tk = c['token']
    url = lambda a: f"{c['url']}/{a}"
    if info['tipo'] == 'reel':
        cont = _crear_con_lugar(f'{base}/media', {'media_type': 'REELS', 'video_url': url(info['archivos'][0]), 'caption': info['texto'],
                                       'share_to_feed': 'true', 'thumb_offset': os.environ.get('PORTADA_MS', '1500'), 'access_token': tk})
        _esperar(c, cont, 'el reel')
    elif info['tipo'] == 'carrusel':
        hijos = []
        for a in info['archivos']:
            h = graph(f'{base}/media', {'image_url': url(a), 'is_carousel_item': 'true', 'access_token': tk})['id']
            _esperar(c, h, 'una imagen', 30, 3)
            hijos.append(h)
        cont = _crear_con_lugar(f'{base}/media', {'media_type': 'CAROUSEL', 'children': ','.join(hijos), 'caption': info['texto'], 'access_token': tk})
        _esperar(c, cont, 'el carrusel', 30, 3)
    else:  # historia
        a = info['archivos'][0]
        clave = 'video_url' if a.endswith('.mp4') else 'image_url'
        cont = graph(f'{base}/media', {'media_type': 'STORIES', clave: url(a), 'access_token': tk})['id']
        _esperar(c, cont, 'la historia')
    pub = graph(f'{base}/media_publish', {'creation_id': cont, 'access_token': tk})
    perma = graph(f"{c['base']}/{VER}/{pub['id']}?fields=permalink&access_token={urllib.parse.quote(tk)}").get('permalink')
    return {'id': pub['id'], 'permalink': perma}


def _pagina_fb(c):
    """La página de Facebook unida a la cuenta de Instagram (o la de FB_PAGE_ID), con su token de página."""
    u = _usuario(c)
    tk = urllib.parse.quote(c['token'])
    pags = graph(f"{c['base']}/{VER}/me/accounts?fields=id,name,access_token,instagram_business_account&access_token={tk}").get('data', [])
    quiero = os.environ.get('FB_PAGE_ID')
    pag = next((p for p in pags if quiero and p['id'] == quiero), None) \
        or next((p for p in pags if (p.get('instagram_business_account') or {}).get('id') == u), None)
    if not pag:
        raise RuntimeError('no encontré la página de Facebook unida a la cuenta de Instagram (o define FB_PAGE_ID)')
    return pag


def portada_fb(url_imagen):
    """Pone la foto de portada de la página de Facebook (sin publicar una noticia en el muro).
    Necesita pages_manage_metadata y pages_manage_posts en el token."""
    if en_pausa():
        raise SystemExit(f'En pausa (archivo PAUSA): {en_pausa()}')
    c = _cfg()
    pag = _pagina_fb(c)
    ptk = pag['access_token']
    base = f"{c['base']}/{VER}/{pag['id']}"
    foto = graph(f'{base}/photos', {'url': url_imagen, 'published': 'false', 'no_story': 'true', 'access_token': ptk})['id']
    graph(base, {'cover': foto, 'no_feed_story': 'true', 'access_token': ptk})
    r = graph(f"{base}?fields=name,cover&access_token={urllib.parse.quote(ptk)}")
    log('Portada puesta en', r.get('name'), '·', (r.get('cover') or {}).get('source', '(sin portada)'))


def _publicar_fb(c, info):
    """Publica en la página de Facebook (lo que sale por la API en Instagram no se comparte solo).
    Necesita que el token tenga pages_manage_posts. Las historias no van a Facebook."""
    if info['tipo'] == 'historia':
        return {'omitido': 'las historias no se publican en Facebook'}
    u = _usuario(c)
    tk = urllib.parse.quote(c['token'])
    perm = graph(f"{c['base']}/{VER}/me/permissions?access_token={tk}").get('data', [])
    if not any(p.get('permission') == 'pages_manage_posts' and p.get('status') == 'granted' for p in perm):
        return {'omitido': 'el token aún no tiene pages_manage_posts'}
    pag = _pagina_fb(c)
    ptk = pag['access_token']
    base = f"{c['base']}/{VER}/{pag['id']}"
    url = lambda a: f"{c['url']}/{a}"
    if info['tipo'] == 'reel':
        r = graph(f'{base}/videos', {'file_url': url(info['archivos'][0]), 'description': info['texto'], 'access_token': ptk})
        return {'id': r['id'], 'permalink': f"https://www.facebook.com/{r['id']}"}
    fotos = [graph(f'{base}/photos', {'url': url(a), 'published': 'false', 'access_token': ptk})['id'] for a in info['archivos']]
    datos = {'message': info['texto'], 'access_token': ptk}
    for i, fid in enumerate(fotos):
        datos[f'attached_media[{i}]'] = json.dumps({'media_fbid': fid})
    r = graph(f'{base}/feed', datos)
    return {'id': r['id'], 'permalink': f"https://www.facebook.com/{r['id']}"}


def _ya_en_instagram(c, texto):
    """Evita duplicados si un intento anterior publicó pero no alcanzó a guardar el resultado."""
    if not texto:
        return None
    try:
        u = _usuario(c)
        r = graph(f"{c['base']}/{VER}/{u}/media?fields=id,caption,permalink,timestamp&limit=10&access_token={urllib.parse.quote(c['token'])}")
        for m in r.get('data', []):
            if huella(m.get('caption')) == huella(texto):
                return {'id': m['id'], 'permalink': m.get('permalink'), 'ya_estaba': True}
    except Exception as e:
        log('No se pudo revisar si ya estaba publicado:', e)
    return None


def solo_fb(id_):
    """Publica en la página de Facebook un post que ya salió en Instagram (sin volver a publicarlo allá)."""
    if en_pausa():
        raise SystemExit(f'En pausa (archivo PAUSA): {en_pausa()}')
    p = post(id_)
    if p.get('aprobado') is not True:
        raise SystemExit(f'El post "{id_}" no está aprobado')
    c = _cfg()
    if p['tipo'] == 'reel':
        archivos = [f'{id_}-reel.mp4']
    else:
        archivos = [f'{id_}-{i}.jpg' for i in range(1, len(p.get('laminas', p.get('diapositivas', []))) + 1)]
    r = _publicar_fb(c, {'tipo': p['tipo'], 'archivos': archivos, 'texto': texto_post(p)})
    log('Facebook:', json.dumps(r, ensure_ascii=False))
    if 'omitido' in r:
        raise SystemExit(1)


def publicar(id_, carpeta):
    p = post(id_)
    if p.get('aprobado') is not True and '--forzar' not in sys.argv:
        raise SystemExit(f'El post "{id_}" no está aprobado en contenido.json')
    with open(os.path.join(carpeta, f'{id_}.json'), encoding='utf-8') as f:
        info = json.load(f)
    if en_pausa():
        raise SystemExit(f'En pausa (archivo PAUSA): {en_pausa()}')
    c = _cfg()
    salida = {'id': id_, 'tipo': p['tipo'], 'fecha': datetime.datetime.now(TZ).isoformat(timespec='seconds'), 'ok': False}
    errores = []
    try:
        if not c['token'] or not c['url']:
            raise RuntimeError('Faltan IG_ACCESS_TOKEN o PUBLIC_URL')
        ig = _ya_en_instagram(c, info.get('texto')) or _publicar_ig(c, info)
        salida['instagram'] = ig
        salida['ok'] = True
        log(f"Instagram listo: {ig.get('permalink')}" + (' (ya estaba publicado)' if ig.get('ya_estaba') else ''))
    except Exception as e:
        errores.append(f'Instagram: {e}')
    if 'facebook' in p.get('redes', []) and c['token'] and _es_eaa(c) and os.environ.get('FACEBOOK_DIRECTO', 'si') != 'no':
        try:
            salida['facebook'] = _publicar_fb(c, info)
            log(f"Facebook: {salida['facebook']}")
        except Exception as e:
            errores.append(f'Facebook: {e}')
    if p['tipo'] == 'reel' and 'tiktok' in p.get('redes', []) and (buffer_tiktok.activo() or tiktok_activo()):
        try:
            video = os.path.join(carpeta, info['archivos'][0])
            salida['tiktok'] = buffer_tiktok.publicar(video, info['texto'], log) if buffer_tiktok.activo() else tiktok_subir(video, info['texto'])
            log(f"TikTok: {salida['tiktok']}")
        except Exception as e:
            errores.append(f'TikTok: {e}')
    salida['errores'] = errores
    salida['correo'] = {
        'asunto': ('✅ La Yapa publicó' if salida['ok'] else '⚠️ La Yapa no pudo publicar') + f": {p.get('tema', id_)}",
        'texto': '\n'.join([f"Post: {p.get('tema', id_)} ({p['tipo']})",
                            f"Instagram: {(salida.get('instagram') or {}).get('permalink') or 'no publicado'}",
                            f"Facebook: {(salida.get('facebook') or {}).get('permalink') or (salida.get('facebook') or {}).get('omitido') or ('no va (las historias salen solo en Instagram)' if p['tipo'] == 'historia' else 'no publicado')}",
                            *([f"TikTok: {(salida.get('tiktok') or {}).get('link') or 'enviado por Buffer'}"] if (salida.get('tiktok') or {}).get('modo') == 'buffer' else []),
                            *([f"TikTok: quedó en la bandeja de la app, publícalo desde ahí."] if (salida.get('tiktok') or {}).get('modo') == 'borrador' else []),
                            *(['', 'Para subirlo a TikTok:',
                               f"1. Descarga el video: {c['url']}/{info['archivos'][0]}",
                               '2. En TikTok toca +, elige el video y pega el texto de abajo.',
                               '3. Si quieres, cámbiale la música por una en tendencia y publica.',
                               '', 'Texto:', info.get('texto', '')] if p['tipo'] == 'reel' and (salida.get('tiktok') or {}).get('modo') not in ('borrador', 'buffer') else []),
                            *(['', 'Errores:', *errores] if errores else [])])}
    with open(os.path.join(carpeta, f'resultado-{id_}.json'), 'w', encoding='utf-8') as f:
        json.dump(salida, f, ensure_ascii=False, indent=1)
    for e in errores:
        log('ERROR', e)
    if not salida['ok']:
        sys.exit(1)


def renovar_token():
    """Los tokens de Instagram duran 60 días; se renuevan cada semana y quedan en el secreto."""
    tk = os.environ.get('IG_ACCESS_TOKEN', '')
    if not tk:
        raise SystemExit('Falta IG_ACCESS_TOKEN')
    if tk.startswith('EAA'):
        log('El token es de usuario del sistema de Meta y no caduca: no hay nada que renovar.')
        return
    r = graph('https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=' + urllib.parse.quote(tk))
    nuevo = r.get('access_token')
    if not nuevo:
        raise SystemExit(f'Instagram no entregó token nuevo: {r}')
    if os.environ.get('GITHUB_ACTIONS'):
        print(f'::add-mask::{nuevo}')
    with open(os.environ.get('IG_TOKEN_NUEVO_ARCHIVO', '/tmp/ig-token'), 'w') as f:
        f.write(nuevo)
    os.chmod(os.environ.get('IG_TOKEN_NUEVO_ARCHIVO', '/tmp/ig-token'), 0o600)
    log(f"Token renovado, vence en {round(r.get('expires_in', 0) / 86400)} días.")


# ---------------------------------------------------------------- TikTok (Content Posting API)
def tiktok_activo():
    return all(os.environ.get(k) for k in ('TIKTOK_CLIENT_KEY', 'TIKTOK_CLIENT_SECRET', 'TIKTOK_REFRESH_TOKEN'))


def _tk_redirect():
    return os.environ.get('TIKTOK_REDIRECT_URI') or (os.environ.get('PUBLIC_URL', '').rstrip('/') + '/tiktok/')


def _tk_token(params):
    datos = dict(client_key=os.environ.get('TIKTOK_CLIENT_KEY', ''), client_secret=os.environ.get('TIKTOK_CLIENT_SECRET', ''), **params)
    req = urllib.request.Request(f'{TIKTOK_API}/oauth/token/', data=urllib.parse.urlencode(datos).encode(), method='POST',
                                 headers={'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        j = json.loads(e.read().decode() or '{}')
    if not j.get('access_token'):
        raise RuntimeError(f"TikTok no entregó token: {j.get('error')} {j.get('error_description', '')}")
    if os.environ.get('GITHUB_ACTIONS'):
        print(f"::add-mask::{j['access_token']}")
    nuevo = j.get('refresh_token')
    archivo = os.environ.get('TIKTOK_REFRESH_NUEVO_ARCHIVO')
    if nuevo and archivo and nuevo != os.environ.get('TIKTOK_REFRESH_TOKEN'):
        if os.environ.get('GITHUB_ACTIONS'):
            print(f'::add-mask::{nuevo}')
        with open(archivo, 'w') as f:
            f.write(nuevo)
        os.chmod(archivo, 0o600)
    return j


def _tk_api(ruta, at, body=None):
    req = urllib.request.Request(f'{TIKTOK_API}{ruta}', data=json.dumps(body or {}).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {at}', 'Content-Type': 'application/json; charset=UTF-8'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        j = json.loads(e.read().decode() or '{}')
    err = j.get('error') or {}
    if err.get('code') and err['code'] != 'ok':
        raise RuntimeError(f"{ruta} → {err['code']}: {err.get('message')}")
    return j.get('data') or {}


def tiktok_subir(archivo, titulo):
    """Modo 'borrador' (por defecto): el video llega a la bandeja de la app y se publica con un toque."""
    at = _tk_token({'grant_type': 'refresh_token', 'refresh_token': os.environ['TIKTOK_REFRESH_TOKEN']})['access_token']
    size = os.path.getsize(archivo)
    MAX = 64 * 1024 * 1024
    chunk = size if size <= MAX else 10 * 1024 * 1024
    total = 1 if size <= MAX else size // chunk
    source = {'source': 'FILE_UPLOAD', 'video_size': size, 'chunk_size': chunk, 'total_chunk_count': total}
    modo = os.environ.get('TIKTOK_MODO', 'borrador').lower()
    if modo == 'directo':
        niveles = _tk_api('/post/publish/creator_info/query/', at).get('privacy_level_options', [])
        privacidad = 'PUBLIC_TO_EVERYONE' if 'PUBLIC_TO_EVERYONE' in niveles else (niveles[0] if niveles else 'SELF_ONLY')
        data = _tk_api('/post/publish/video/init/', at, {'post_info': {'title': titulo[:2200], 'privacy_level': privacidad, 'video_cover_timestamp_ms': 1500}, 'source_info': source})
    else:
        modo = 'borrador'
        data = _tk_api('/post/publish/inbox/video/init/', at, {'source_info': source})
    with open(archivo, 'rb') as f:
        buf = f.read()
    for i in range(total):
        ini = i * chunk
        fin = size - 1 if i == total - 1 else ini + chunk - 1
        req = urllib.request.Request(data['upload_url'], data=buf[ini:fin + 1], method='PUT', headers={
            'Content-Type': 'video/mp4', 'Content-Length': str(fin - ini + 1), 'Content-Range': f'bytes {ini}-{fin}/{size}'})
        urllib.request.urlopen(req, timeout=300).read()
    for _ in range(24):
        try:
            st = _tk_api('/post/publish/status/fetch/', at, {'publish_id': data['publish_id']})
        except Exception:
            st = {}
        if st.get('status') == 'FAILED':
            raise RuntimeError('TikTok no pudo procesar el video: ' + str(st.get('fail_reason')))
        if st.get('status') in ('SEND_TO_USER_INBOX', 'PUBLISH_COMPLETE'):
            return {'modo': modo, 'publish_id': data['publish_id'], 'estado': st['status']}
        time.sleep(5)
    return {'modo': modo, 'publish_id': data['publish_id'], 'estado': 'PROCESSING'}


def tiktok_url(client_key):
    q = urllib.parse.urlencode({'client_key': client_key, 'scope': 'user.info.basic,video.upload,video.publish', 'response_type': 'code',
                                'redirect_uri': _tk_redirect(), 'state': 'layapa'})
    return f'https://www.tiktok.com/v2/auth/authorize/?{q}'


# ---------------------------------------------------------------- CLI
if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == '--buffer-revisar':
        buffer_tiktok.revisar()
    elif a[0] == '--pendiente':
        pendiente()
    elif a[0] == '--texto':
        print(texto_post(post(a[1])))
    elif a[0] == '--generar':
        generar(a[1], a[2] if len(a) > 2 else 'medios')
    elif a[0] == '--publicar':
        publicar(a[1], a[2] if len(a) > 2 else 'medios')
    elif a[0] == '--renovar-token':
        renovar_token()
    elif a[0] == '--revisar':
        revisar()
    elif a[0] == '--medir':
        medir()
    elif a[0] == '--descubrir':
        descubrir(a[1])
    elif a[0] == '--buscar-lugar':
        buscar_lugar(a[1] if len(a) > 1 else 'Colina')
    elif a[0] == '--solo-fb':
        solo_fb(a[1])
    elif a[0] == '--portada-fb':
        portada_fb(a[1])
    elif a[0] == '--tiktok-url':
        print(tiktok_url(a[1] if len(a) > 1 else os.environ.get('TIKTOK_CLIENT_KEY', '')))
    elif a[0] == '--tiktok-canjear':
        j = _tk_token({'code': urllib.parse.unquote((a[1] if len(a) > 1 else os.environ.get('TIKTOK_CODE', '')).strip()),
                       'grant_type': 'authorization_code', 'redirect_uri': _tk_redirect()})
        print(f"TikTok conectado. Refresh token válido {round(j.get('refresh_expires_in', 0) / 86400)} días.")
    else:
        print(__doc__)
