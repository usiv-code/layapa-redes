"""TikTok a través de Buffer, igual que Marea (publicación automática y pública).
TikTok no aprueba apps que solo publican en la cuenta de su dueño; Buffer ya tiene su integración aprobada.
Se activa con el secreto BUFFER_API_KEY (permisos account, posts y assets, lectura y escritura).
Si la cuenta de Buffer tiene más de un TikTok (p. ej. Marea y La Yapa), usa el canal cuyo nombre
coincide con BUFFER_CANAL_NOMBRE (por defecto layapausiv) o el de BUFFER_CANAL_ID."""
import base64, datetime, json, os, time, urllib.error, urllib.request
from zoneinfo import ZoneInfo

API = os.environ.get('BUFFER_API', 'https://api.buffer.com')
SUBIDAS = os.environ.get('BUFFER_SUBIDAS', 'https://uploads.buffer.com/uploads')
ESPERA = int(os.environ.get('BUFFER_ESPERA_S', '5'))
TZ = ZoneInfo('America/Santiago')


def _clave():
    return os.environ.get('BUFFER_API_KEY', '').strip()


def activo():
    return bool(_clave())


def _b64(x):
    return base64.b64encode(x.encode()).decode()


def _norm(t):
    return ' '.join((t or '').split())


def _dia(iso):
    return datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(TZ).date()


def _gql(query, variables=None):
    req = urllib.request.Request(API, data=json.dumps({'query': query, 'variables': variables or {}}).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {_clave()}', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            j, status = json.loads(r.read().decode() or '{}'), r.status
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            j = json.loads(e.read().decode() or '{}')
        except ValueError:
            j = {}
    if status == 401:
        raise RuntimeError('Buffer: la clave no es válida; crea otra en publish.buffer.com/settings/api y actualiza BUFFER_API_KEY')
    if status >= 400 or j.get('errors'):
        raise RuntimeError('Buffer: ' + ('; '.join(e.get('message', '') for e in j.get('errors') or []) or f'HTTP {status}'))
    return j['data']


def canal():
    """Organización y canal de TikTok de La Yapa conectado en Buffer."""
    canales = []
    for o in _gql('query { account { organizations { id name } } }')['account']['organizations']:
        ch = _gql('query($id: OrganizationId!) { channels(input: { organizationId: $id }) { id name service isQueuePaused } }', {'id': o['id']})['channels']
        canales += [dict(c, org=o['id']) for c in ch if c['service'] == 'tiktok']
    pid, nombre = os.environ.get('BUFFER_CANAL_ID'), os.environ.get('BUFFER_CANAL_NOMBRE', 'layapausiv').lower()
    elegido = next((c for c in canales if c['id'] == pid), None) if pid else \
        next((c for c in canales if nombre in (c['name'] or '').lower()), None) or (canales[0] if len(canales) == 1 else None)
    if not elegido:
        raise RuntimeError('Buffer: no encontré el TikTok de La Yapa; conéctalo en publish.buffer.com/settings/channels'
                           + (' o define BUFFER_CANAL_ID con uno de: ' + ', '.join(f"{c['name']}={c['id']}" for c in canales) if canales else ''))
    return elegido


def _ya_enviado(c, texto):
    """Post de hoy con el mismo texto (control de duplicados)."""
    posts = _gql('''query($org: OrganizationId!, $canal: ChannelId!) {
      posts(input: { organizationId: $org, sort: [{ field: createdAt, direction: desc }], filter: { channelIds: [$canal] } }) {
        edges { node { id text status createdAt externalLink } } } }''', {'org': c['org'], 'canal': c['id']})['posts']['edges']
    hoy = datetime.datetime.now(TZ).date()
    return next((p['node'] for p in posts if p['node']['status'] not in ('error', 'draft')
                 and _dia(p['node']['createdAt']) == hoy and _norm(p['node']['text']) == _norm(texto)), None)


def _subir(archivo, org, log):
    with open(archivo, 'rb') as f:
        buf = f.read()
    if len(buf) > 100 * 1024 * 1024:
        raise RuntimeError('Buffer: el video pesa más de 100 MB')
    for i in range(1, 4):
        req = urllib.request.Request(SUBIDAS, data=buf, method='POST', headers={
            'Authorization': f'Bearer {_clave()}', 'Tus-Resumable': '1.0.0', 'Content-Type': 'application/offset+octet-stream',
            'Upload-Length': str(len(buf)), 'Upload-Metadata': f'filename {_b64(os.path.basename(archivo))},organizationId {_b64(org)}'})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                a = json.loads(r.read().decode())
            log(f"Buffer: video subido ({len(buf) / 1048576:.1f} MB, {a.get('status')})")
            return a
        except urllib.error.HTTPError as e:
            if (e.code < 500 and e.code != 429) or i == 3:
                raise RuntimeError(f'Buffer: rechazó el video (HTTP {e.code}): {e.read().decode()[:200]}')
        except (urllib.error.URLError, TimeoutError) as e:
            if i == 3:
                raise RuntimeError(f'Buffer: no se pudo subir el video: {e}')
        log('Buffer: la subida falló, reintento')
        time.sleep(ESPERA * 2 * i)


def _esperar_asset(a, org):
    estado = a.get('status')
    for _ in range(36):
        if estado == 'ready':
            return
        if estado == 'failed':
            raise RuntimeError('Buffer: no pudo procesar el video')
        time.sleep(ESPERA)
        edges = _gql('query($org: OrganizationId!, $ids: [AssetId!]!) { assets(input: { organizationId: $org, ids: $ids }) { edges { node { id status } } } }',
                     {'org': org, 'ids': [a['id']]})['assets']['edges']
        estado = edges[0]['node']['status'] if edges else None
    raise RuntimeError('Buffer: el video no terminó de procesarse')


def _seguir(pid, log):
    p = {'status': 'sending'}
    for _ in range(48):
        try:
            p = _gql('query($id: PostId!) { post(input: { id: $id }) { id status externalLink error { message } } }', {'id': pid})['post']
        except RuntimeError as e:
            log(str(e))
        if p.get('status') == 'sent':
            break
        if p.get('status') == 'error':
            raise RuntimeError('Buffer: TikTok rechazó el video: ' + ((p.get('error') or {}).get('message') or 'sin detalle'))
        time.sleep(ESPERA)
    return {'modo': 'buffer', 'publish_id': pid, 'estado': p.get('status'), 'link': p.get('externalLink') or ''}


def publicar(archivo, titulo, log=print):
    """Publica un mp4 en el TikTok de La Yapa vía Buffer. Devuelve {modo: 'buffer', publish_id, estado, link}."""
    texto = titulo.replace('(link en la bio)', '(link en mi perfil)')[:2200]
    c = canal()
    previo = _ya_enviado(c, texto)
    if previo:
        log(f"Buffer: ya se había enviado hoy ({previo['id']}), no se repite")
        return _seguir(previo['id'], log)
    a = _subir(archivo, c['org'], log)
    _esperar_asset(a, c['org'])
    entrada = {'channelId': c['id'], 'text': texto, 'schedulingType': 'automatic', 'mode': 'shareNow',
               'assets': [{'video': {'id': a['id'], 'metadata': {'thumbnailOffset': 1500}}}],
               # La voz es sintética: TikTok pide marcar el audio realista hecho con IA. TIKTOK_IA=no lo quita.
               'metadata': {'tiktok': {'isAiGenerated': os.environ.get('TIKTOK_IA', 'si') != 'no'}}}
    try:
        res = _gql('''mutation($input: CreatePostInput!) { createPost(input: $input) {
          ... on PostActionSuccess { post { id } } ... on MutationError { message } } }''', {'input': entrada})['createPost']
    except RuntimeError:
        time.sleep(ESPERA)  # si se cortó la respuesta, el post pudo quedar creado
        creado = _ya_enviado(c, texto)
        if not creado:
            raise
        res = {'post': creado}
    if not res.get('post'):
        raise RuntimeError('Buffer: ' + (res.get('message') or 'no creó la publicación'))
    log(f"Buffer: publicación creada ({res['post']['id']})")
    return _seguir(res['post']['id'], log)


def revisar():
    """Solo lectura: comprueba la clave y el canal, no publica."""
    c = canal()
    print(f"Buffer conectado ✅ Canal de TikTok: {c['name']} ({c['id']})" + (' · OJO: la cola está en pausa' if c.get('isQueuePaused') else ''))
