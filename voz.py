# La Yapa · voz y música para los reels (igual que Marea).
# Voz: edge-tts con es-CL-CatalinaNeural (gratis, sin cuenta). Si falla, Azure Speech gratis (F0) si hay clave.
# Música: Kevin MacLeod (incompetech.com, CC BY 4.0). El crédito se agrega solo al texto del post.
# La música baja sola cuando habla la voz (sidechaincompress de ffmpeg).
import datetime
import json
import os
import subprocess
import tempfile
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

TEMAS = ['Carefree', 'Easy Lemon', 'Wholesome', 'Life of Riley', 'Bossa Antigua', 'Daily Beetle', 'Amazing Plan', 'Island Meet and Greet']
VOZ = os.environ.get('VOZ_NEURAL', 'es-CL-CatalinaNeural')
RITMO = os.environ.get('VOZ_RITMO', '+6%')


def credito(tema):
    return f'🎵 Música: “{tema}”, Kevin MacLeod (incompetech.com) · CC BY 4.0'


def duracion(archivo):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', archivo], capture_output=True, text=True, check=True)
    return float(json.loads(r.stdout)['format']['duration'])


def _edge(texto, archivo):
    binario = os.environ.get('EDGE_TTS_BIN', 'edge-tts')
    subprocess.run([binario, '--voice', VOZ, f'--rate={RITMO}', '--text', texto, '--write-media', archivo], check=True, capture_output=True, timeout=60)
    if not os.path.exists(archivo) or os.path.getsize(archivo) < 1000:
        raise RuntimeError('edge-tts no generó audio')


def _azure(texto, archivo):
    key, region = os.environ.get('AZURE_SPEECH_KEY'), os.environ.get('AZURE_SPEECH_REGION')
    if not key or not region:
        raise RuntimeError('sin AZURE_SPEECH_KEY / AZURE_SPEECH_REGION')
    if len(texto) > int(os.environ.get('AZURE_MAX_CARACTERES', '1500')):
        raise RuntimeError('texto muy largo para Azure gratis')
    ssml = f'<speak version="1.0" xml:lang="es-CL"><voice name="{VOZ}"><prosody rate="{RITMO}">{escape(texto)}</prosody></voice></speak>'
    req = urllib.request.Request(f'https://{region}.tts.speech.microsoft.com/cognitiveservices/v1', data=ssml.encode(), method='POST', headers={
        'Ocp-Apim-Subscription-Key': key, 'Content-Type': 'application/ssml+xml',
        'X-Microsoft-OutputFormat': 'audio-24khz-96kbitrate-mono-mp3', 'User-Agent': 'layapa-redes'})
    with urllib.request.urlopen(req, timeout=60) as r, open(archivo, 'wb') as f:
        f.write(r.read())


def voces(escenas, carpeta, log=print):
    """Graba la voz de cada escena que tenga 'voz'. Devuelve una lista (None si la escena no habla)."""
    if os.environ.get('VOZ', 'si') == 'no':
        return [None] * len(escenas)
    out = []
    for i, e in enumerate(escenas):
        texto = (e.get('voz') or '').strip()
        if not texto:
            out.append(None)
            continue
        archivo = os.path.join(carpeta, f'voz-{i + 1}.mp3')
        hecho = False
        for nombre, fn in (('edge-tts', _edge), ('Azure', _azure)):
            try:
                fn(texto, archivo)
                hecho = True
                break
            except Exception as ex:  # se prueba la siguiente
                log(f'Voz con {nombre} falló: {ex}')
        out.append({'archivo': archivo, 'dur': duracion(archivo)} if hecho else None)
    if not any(out):
        log('Sin voz: el reel sale solo con música.')
    return out


def musica(fecha, log=print):
    if os.environ.get('MUSICA', 'si') == 'no':
        return None
    dia = (datetime.date.fromisoformat(fecha) - datetime.date(1970, 1, 1)).days
    tema = TEMAS[dia % len(TEMAS)]
    cache = os.path.join(os.environ.get('MUSICA_CACHE', tempfile.gettempdir()), 'layapa-musica')
    os.makedirs(cache, exist_ok=True)
    archivo = os.path.join(cache, ''.join(c if c.isalnum() else '_' for c in tema) + '.mp3')
    if not os.path.exists(archivo):
        try:
            url = 'https://incompetech.com/music/royalty-free/mp3-royaltyfree/' + urllib.parse.quote(tema) + '.mp3'
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'layapa-redes'}), timeout=60) as r, open(archivo, 'wb') as f:
                f.write(r.read())
        except Exception as ex:
            log(f'Sin música (no se pudo descargar): {ex}')
            return None
    return {'tema': tema, 'archivo': archivo}


def mezclar(video_in, video_out, pistas, mus, log=print):
    """pistas: [{'archivo', 'dur', 't'}] con t = segundo en que empieza cada frase."""
    v_dur = duracion(video_in)
    fin, ps = 0.0, []
    for p in pistas:
        ini = max(p['t'], fin + 0.15)
        ps.append(dict(p, ini=ini))
        fin = ini + p['dur']
    total = max(v_dur, fin + 0.8)
    args = ['ffmpeg', '-y', '-loglevel', 'error', '-i', video_in]
    for p in ps:
        args += ['-i', p['archivo']]
    if mus:
        args += ['-stream_loop', '-1', '-i', mus['archivo']]
    f = []
    extra = total - v_dur
    alargar = extra > 0.05
    if alargar:
        f.append(f'[0:v]tpad=stop_mode=clone:stop_duration={extra:.2f}[v]')
    for i, p in enumerate(ps):
        ms = round(p['ini'] * 1000)
        f.append(f'[{i + 1}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.35[a{i}]')
    if ps:
        f.append(''.join(f'[a{i}]' for i in range(len(ps))) + f'amix=inputs={len(ps)}:normalize=0:duration=longest,apad=whole_dur={total:.2f}[voz]')
    if mus:
        m = len(ps) + 1
        f.append(f'[{m}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total:.2f},volume=0.32,afade=t=in:d=0.6,afade=t=out:st={total - 1.2:.2f}:d=1.2[mus]')
        if ps:
            f += ['[voz]asplit=2[voz1][voz2]', '[mus][voz2]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=350[duck]',
                  '[duck][voz1]amix=inputs=2:normalize=0:duration=first[aout]']
        else:
            f.append('[mus]anull[aout]')
    elif ps:
        f.append('[voz]anull[aout]')
    else:
        os.replace(video_in, video_out)
        return
    args += ['-filter_complex', ';'.join(f), '-map', '[v]' if alargar else '0:v', '-map', '[aout]',
             '-c:v', 'libx264' if alargar else 'copy'] + (['-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p'] if alargar else []) + \
            ['-c:a', 'aac', '-b:a', '160k', '-t', f'{total:.2f}', '-movflags', '+faststart', video_out]
    subprocess.run(args, check=True)
    log(f'Audio listo: {len(ps)} frases de voz' + (f' + “{mus["tema"]}”' if mus else '') + f' ({total:.1f} s)')
