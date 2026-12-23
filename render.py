# La Yapa · dibujo de reels, carruseles e historias con el estilo de layapa.cl.
# Todo se dibuja con Pillow y se graba con ffmpeg: gratis, sin marca de agua y sin cuentas externas.
import math
import os
import subprocess
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DIR = os.path.dirname(os.path.abspath(__file__))
FUENTE = os.path.join(DIR, 'assets', 'PlusJakartaSans.ttf')
FPS = 30

# Colores del sitio
NOCHE = (11, 18, 32)        # fondo oscuro del encabezado
AZUL = (15, 27, 45)         # disco y textos oscuros
NARANJA = (228, 87, 46)     # ondas y botones
NARANJA_2 = (201, 74, 38)
CREMA = (245, 242, 236)     # fondo claro del sitio
BLANCO = (255, 255, 255)
GRIS = (176, 186, 202)

_cache = {}


def fuente(px, peso=800):
    k = (px, peso)
    if k not in _cache:
        f = ImageFont.truetype(FUENTE, px)
        f.set_variation_by_axes([peso])
        _cache[k] = f
    return _cache[k]


# ---------- logo (misma geometría que el SVG del sitio, viewBox 64x64) ----------
def _centro_arco(p1, p2, r):
    (x1, y1), (x2, y2) = p1, p2
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy)
    h = math.sqrt(max(r * r - (d / 2) ** 2, 0))
    ux, uy = -dy / d, dx / d
    for c in ((mx + ux * h, my + uy * h), (mx - ux * h, my - uy * h)):
        if (x1 - c[0]) * (y2 - c[1]) - (y1 - c[1]) * (x2 - c[0]) > 0:
            return c
    return (mx, my)


def _trazo(d, pts, w, col, s):
    R = w * s / 2
    for i in range(len(pts) - 1):
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        n = max(2, int(math.hypot(bx - ax, by - ay) * s / (R * 0.08)))
        for k in range(n + 1):
            x = (ax + (bx - ax) * k / n) * s
            y = (ay + (by - ay) * k / n) * s
            d.ellipse([x - R, y - R, x + R, y + R], fill=col)


def _arco(d, p1, p2, r, w, col, s):
    c = _centro_arco(p1, p2, r)
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
    if a2 < a1:
        a2 += 2 * math.pi
    pts = [(c[0] + r * math.cos(a1 + (a2 - a1) * i / 80), c[1] + r * math.sin(a1 + (a2 - a1) * i / 80)) for i in range(81)]
    _trazo(d, pts, w, col, s)


_logos = {}


def icono(size, disco=BLANCO, y=AZUL, ondas=NARANJA):
    k = (size, disco, y, ondas)
    if k in _logos:
        return _logos[k]
    S = max(size * 3, 192)
    s = S / 64
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([2 * s, 2 * s, 62 * s, 62 * s], fill=disco)
    _trazo(d, [(15, 21), (26, 34), (37, 21)], 6, y, s)
    _trazo(d, [(26, 34), (26, 49)], 6, y, s)
    _arco(d, (43.1, 20.5), (48.5, 31.1), 9, 4, ondas, s)
    _arco(d, (46.1, 14.2), (55.6, 33.4), 16, 4, ondas, s)
    _logos[k] = im.resize((size, size), Image.LANCZOS)
    return _logos[k]


def logo_horizontal(alto, oscuro=True):
    """oscuro=True: para fondo oscuro (disco blanco, texto blanco), como el encabezado del sitio."""
    ic = icono(alto) if oscuro else icono(alto, AZUL, BLANCO)
    f = fuente(int(alto * 0.62), 800)
    tw = int(f.getlength('La Yapa'))
    gap = int(alto * 0.28)
    im = Image.new('RGBA', (alto + gap + tw + int(alto * 0.1), alto), (0, 0, 0, 0))
    im.alpha_composite(ic, (0, 0))
    d = ImageDraw.Draw(im)
    b = d.textbbox((0, 0), 'La Yapa', font=f)
    d.text((alto + gap, (alto - (b[3] - b[1])) / 2 - b[1]), 'La Yapa', font=f, fill=BLANCO if oscuro else AZUL)
    return im


# ---------- fondo ----------
_fondos = {}


def fondo(W, H, claro=False):
    k = (W, H, claro)
    if k in _fondos:
        return _fondos[k].copy()
    if claro:
        im = Image.new('RGB', (W, H), CREMA)
    else:
        im = Image.new('RGB', (W, H), NOCHE)
        glow = Image.new('L', (W, H), 0)
        g = ImageDraw.Draw(glow)
        g.ellipse([W * 0.35, -H * 0.25, W * 1.45, H * 0.45], fill=150)
        glow = glow.filter(ImageFilter.GaussianBlur(W * 0.16))
        im = Image.composite(Image.new('RGB', (W, H), (150, 62, 36)), im, glow)
        glow2 = Image.new('L', (W, H), 0)
        ImageDraw.Draw(glow2).ellipse([-W * 0.5, H * 0.55, W * 0.5, H * 1.2], fill=70)
        glow2 = glow2.filter(ImageFilter.GaussianBlur(W * 0.18))
        im = Image.composite(Image.new('RGB', (W, H), (40, 60, 95)), im, glow2)
    _fondos[k] = im
    return im.copy()


# ---------- texto con *resaltado* en naranja ----------
def _tokens(texto):
    """Devuelve [(palabra, naranja, pegada)]; pegada=True si va junto a la anterior sin espacio (ej. '*celular*.')."""
    out, nar, hubo_espacio = [], False, True
    for parte in texto.split('*'):
        for i, pal in enumerate(parte.split(' ')):
            if pal:
                out.append((pal, nar, i == 0 and not hubo_espacio and bool(out)))
        if parte:
            hubo_espacio = parte.endswith(' ')
        nar = not nar
    return out


def texto_bloque(d, xy, texto, px, ancho, color=BLANCO, peso=800, interlinea=1.12, alfa=255, centrado=False):
    """Escribe texto con salto de línea automático. Devuelve el alto usado."""
    f = fuente(px, peso)
    esp = f.getlength(' ')
    lineas, actual, w = [], [], 0
    for pal, nar, pegada in _tokens(texto.replace('\n', ' \n ')):
        if pal == '\n':
            lineas.append(actual)
            actual, w = [], 0
            continue
        lw = f.getlength(pal)
        if pegada and actual:
            actual.append((pal, nar, lw, True))
            w += lw
            continue
        if actual and w + esp + lw > ancho:
            # si la palabra anterior tenía algo pegado, se mueve junta
            cola = []
            while actual and actual[-1][3]:
                cola.insert(0, actual.pop())
            if actual and cola:
                cola.insert(0, actual.pop())
            lineas.append(actual)
            actual = cola
            w = sum(x[2] for x in actual) + esp * sum(1 for x in actual[1:] if not x[3])
        actual.append((pal, nar, lw, False))
        w += (esp if len(actual) > 1 else 0) + lw
    if actual:
        lineas.append(actual)
    x0, y = xy
    alto_linea = int(px * interlinea)
    for ln in lineas:
        if ln and ln[0][3]:
            ln[0] = (*ln[0][:3], False)
        tot = sum(x[2] for x in ln) + esp * sum(1 for x in ln[1:] if not x[3])
        x = x0 + (ancho - tot) / 2 if centrado else x0
        for j, (pal, nar, lw, pegada) in enumerate(ln):
            if j and not pegada:
                x += esp
            c = NARANJA if nar else color
            d.text((x, y), pal, font=f, fill=(*c[:3], alfa))
            x += lw
        y += alto_linea
    return y - xy[1]


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


# ---------- piezas ----------
def tarjeta(W, nombre, negocio, puntos, total, premio, llenos):
    """Tarjeta de puntos como la del sitio. llenos puede ser decimal (animación)."""
    w, h = int(W), int(W * 0.66)
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    grad = Image.new('RGB', (w, h))
    gd = ImageDraw.Draw(grad)
    for y in range(h):
        t = y / h
        gd.line([(0, y), (w, y)], fill=(int(214 - 60 * t), int(82 - 28 * t), int(42 - 6 * t)))
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(w * 0.07), fill=255)
    im.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(im)
    m = int(w * 0.07)
    d.text((m, m), nombre.upper(), font=fuente(int(w * 0.035), 700), fill=(255, 225, 210))
    d.text((m, m + w * 0.05), negocio, font=fuente(int(w * 0.06), 800), fill=BLANCO)
    d.text((m, h * 0.42), 'PUNTOS', font=fuente(int(w * 0.03), 700), fill=(255, 225, 210))
    d.text((m, h * 0.47), str(int(round(min(llenos, total)))), font=fuente(int(w * 0.13), 800), fill=BLANCO)
    r = w * 0.042
    gap = (w - 2 * m - 2 * r * total) / max(total - 1, 1)
    cy = h * 0.78
    for i in range(total):
        cx = m + r + i * (2 * r + gap)
        lleno = max(0.0, min(1.0, llenos - i))
        if lleno > 0:
            rr = r * (0.55 + 0.45 * _ease(lleno))
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(255, 255, 255, int(255 * _ease(lleno))))
        if lleno < 1:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 235, 225), width=max(2, int(r * 0.12)))
    d.text((m, h * 0.88), premio, font=fuente(int(w * 0.032), 600), fill=(255, 235, 225))
    return im


def chip(texto, px, fondo_c=(255, 255, 255, 34), color=BLANCO):
    f = fuente(px, 700)
    tw = f.getlength(texto)
    pad = px * 0.7
    im = Image.new('RGBA', (int(tw + pad * 2), int(px * 2.1)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=im.height // 2, fill=fondo_c)
    d.text((pad, px * 0.45), texto, font=f, fill=color)
    return im


def _pegar(base, capa, xy, alfa=1.0):
    if alfa <= 0:
        return
    if alfa < 1:
        capa = capa.copy()
        a = capa.getchannel('A').point(lambda v: int(v * alfa))
        capa.putalpha(a)
    base.alpha_composite(capa, (int(xy[0]), int(xy[1])))


# ---------- capturas reales de la app (como Marea: pantallas de verdad dentro de un celular) ----------
_capturas = {}


def _captura(nombre, ancho):
    k = (nombre, ancho)
    if k not in _capturas:
        im = Image.open(os.path.join(DIR, 'capturas', nombre)).convert('RGB')
        _capturas[k] = im.resize((ancho, int(im.height * ancho / im.width)), Image.LANCZOS)
    return _capturas[k]


def celular(esc, t, W, H, alto_max, estatico=False):
    """Celular con la captura dentro. Si la captura es más alta que la pantalla, baja despacio (scroll)
    desde 'desde' hasta 'hasta' (0 = arriba, 1 = abajo). 'toque': [x, y] relativos a la captura, marca un toque."""
    borde = int(W * 0.022)
    ancho = int(W * esc.get('ancho', 0.66))
    pant_w = ancho - 2 * borde
    img = _captura(esc['captura'], pant_w)
    pant_h = min(img.height, alto_max - 2 * borde)
    dur = esc.get('_dur', 4)
    k = 1.0 if estatico else _ease((t - 0.6) / max(1.0, dur - 1.4))
    desde, hasta = esc.get('desde', 0.0), esc.get('hasta', 1.0)
    rango = img.height - pant_h
    y0 = int(rango * (desde + (hasta - desde) * k)) if rango > 0 else 0
    pant = img.crop((0, y0, pant_w, y0 + pant_h)).convert('RGBA')
    if esc.get('toque') and not estatico:
        tx, ty = esc['toque']
        cx, cy = tx * pant_w, ty * img.height - y0
        fase = ((t - esc.get('toque_t', 1.2)) % 1.4) / 1.4 if t > esc.get('toque_t', 1.2) else -1
        if 0 <= fase and 0 <= cy <= pant_h:
            capa = Image.new('RGBA', pant.size, (0, 0, 0, 0))
            dd = ImageDraw.Draw(capa)
            r = pant_w * (0.05 + 0.08 * fase)
            dd.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(*NARANJA, int(255 * (1 - fase))), width=int(pant_w * 0.018))
            r2 = pant_w * 0.035
            dd.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], fill=(255, 255, 255, int(170 * (1 - fase))))
            pant.alpha_composite(capa)
    marco = Image.new('RGBA', (ancho, pant_h + 2 * borde), (0, 0, 0, 0))
    md = ImageDraw.Draw(marco)
    md.rounded_rectangle([0, 0, ancho - 1, pant_h + 2 * borde - 1], radius=int(W * 0.07), fill=(6, 10, 18, 255), outline=(70, 82, 104, 255), width=3)
    masc = Image.new('L', (pant_w, pant_h), 0)
    ImageDraw.Draw(masc).rounded_rectangle([0, 0, pant_w - 1, pant_h - 1], radius=int(W * 0.052), fill=255)
    marco.paste(pant, (borde, borde), masc)
    # sombra
    sombra = Image.new('RGBA', (ancho + 120, marco.height + 120), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([60, 70, ancho + 60, marco.height + 70], radius=int(W * 0.07), fill=(0, 0, 0, 150))
    sombra = sombra.filter(ImageFilter.GaussianBlur(28))
    sombra.alpha_composite(marco, (60, 60))
    return sombra


def qr(enlace, px):
    import segno
    q = segno.make(enlace, error='m')
    m = q.matrix
    n = len(m) + 4
    cel = max(1, px // n)
    im = Image.new('RGBA', (n * cel, n * cel), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    for y, fila in enumerate(m):
        for x, v in enumerate(fila):
            if v:
                d.rectangle([(x + 2) * cel, (y + 2) * cel, (x + 3) * cel - 1, (y + 3) * cel - 1], fill=(*AZUL, 255))
    return im


# ---------- escena ----------
def dibujar(esc, t, W=1080, H=1920, estatico=False, n=None, total_n=None):
    """Dibuja una escena en el instante t (segundos desde que empieza). estatico=True: estado final."""
    claro = esc.get('claro', False)
    base = fondo(W, H, claro).convert('RGBA')
    capa = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    color = AZUL if claro else BLANCO
    M = int(W * 0.085)
    an = W - 2 * M
    vertical = H / W > 1.5
    T = 99 if estatico else t
    ap = lambda k: _ease((T - 0.18 * k) / 0.45)  # aparición escalonada

    # cabecera y pie
    _pegar(capa, logo_horizontal(int(W * 0.065), oscuro=not claro), (M, H * (0.055 if vertical else 0.05)))
    if n and total_n:
        d.text((W - M - 90, H * 0.062), f'{n}/{total_n}', font=fuente(int(W * 0.03), 700), fill=(*(GRIS if not claro else (90, 100, 120)), 255))
    d.text((M, H - H * 0.075), 'layapa.cl', font=fuente(int(W * 0.034), 700), fill=(*(GRIS if not claro else (90, 100, 120)), 255))

    tipo = esc.get('tipo', 'texto')
    y = H * (0.27 if vertical else 0.2)
    k = 1.15 if vertical else 1.0  # letras más grandes en 9:16
    sube = lambda k: (1 - ap(k)) * 60

    if esc.get('etiqueta'):
        _pegar(capa, chip(esc['etiqueta'], int(W * 0.03), (228, 87, 46, 60) if not claro else (228, 87, 46, 40), NARANJA if claro else (255, 214, 196)), (M, y - H * 0.06 + sube(0)), ap(0))

    if tipo in ('texto', 'gancho'):
        px = int(W * k * (0.115 if tipo == 'gancho' else 0.085))
        h1 = texto_bloque(ImageDraw.Draw(tmp := Image.new('RGBA', (W, H))), (M, y), esc['titulo'], px, an, color)
        _pegar(capa, tmp, (0, sube(0)), ap(0))
        if esc.get('texto'):
            tmp2 = Image.new('RGBA', (W, H))
            texto_bloque(ImageDraw.Draw(tmp2), (M, y + h1 + H * 0.03), esc['texto'], int(W * k * 0.045), an, GRIS if not claro else (70, 80, 100), peso=500, interlinea=1.35)
            _pegar(capa, tmp2, (0, sube(1)), ap(1))

    elif tipo == 'tarjeta':
        h1 = 0
        if esc.get('titulo'):
            tmp = Image.new('RGBA', (W, H))
            h1 = texto_bloque(ImageDraw.Draw(tmp), (M, y), esc['titulo'], int(W * k * 0.075), an, color)
            _pegar(capa, tmp, (0, sube(0)), ap(0))
        tot = esc.get('total', 8)
        ini = esc.get('desde', 0)
        fin = esc.get('puntos', tot - 1)
        llenos = fin if estatico else ini + (fin - ini) * _ease((t - 0.5) / max(0.8, 0.25 * (fin - ini)))
        tj = tarjeta(int(an if vertical else an * 0.8), esc.get('club', 'Club de tu barrio'), esc.get('negocio', 'Tu negocio'), fin, tot, esc.get('premio', ''), llenos)
        ang = -4
        tj = tj.rotate(ang, resample=Image.BICUBIC, expand=True)
        _pegar(capa, tj, (M - 10, y + h1 + H * 0.04 + sube(1)), ap(1))
        if esc.get('texto'):
            tmp2 = Image.new('RGBA', (W, H))
            texto_bloque(ImageDraw.Draw(tmp2), (M, y + h1 + H * 0.04 + tj.height + H * 0.03), esc['texto'], int(W * k * 0.045), an, GRIS if not claro else (70, 80, 100), peso=500, interlinea=1.35)
            _pegar(capa, tmp2, (0, sube(2)), ap(2))

    elif tipo == 'pasos':
        h1 = 0
        if esc.get('titulo'):
            tmp = Image.new('RGBA', (W, H))
            h1 = texto_bloque(ImageDraw.Draw(tmp), (M, y), esc['titulo'], int(W * k * 0.075), an, color)
            _pegar(capa, tmp, (0, sube(0)), ap(0))
        yy = y + h1 + H * 0.035
        for i, p in enumerate(esc['pasos']):
            orden = i + 1
            if not estatico:
                orden = 1 + i * max(1.0, (esc.get('_dur', 4) - 1) / max(len(esc['pasos']), 1) / 0.18)
            a = ap(orden)
            tmp = Image.new('RGBA', (W, H))
            td = ImageDraw.Draw(tmp)
            rr = W * 0.045
            td.ellipse([M, yy, M + 2 * rr, yy + 2 * rr], fill=NARANJA)
            num = str(i + 1)
            fnum = fuente(int(rr * 1.1), 800)
            td.text((M + rr - fnum.getlength(num) / 2, yy + rr * 0.38), num, font=fnum, fill=BLANCO)
            hh = texto_bloque(td, (M + 2 * rr + W * 0.035, yy + rr * 0.25), p, int(W * k * 0.05), an - 2 * rr - W * 0.035, color, peso=700, interlinea=1.25)
            _pegar(capa, tmp, (0, (1 - a) * 40), a)
            yy += max(hh, 2 * rr) + H * 0.028

    elif tipo == 'chips':
        h1 = 0
        if esc.get('titulo'):
            tmp = Image.new('RGBA', (W, H))
            h1 = texto_bloque(ImageDraw.Draw(tmp), (M, y), esc['titulo'], int(W * k * 0.075), an, color)
            _pegar(capa, tmp, (0, sube(0)), ap(0))
        x, yy = M, y + h1 + H * 0.04
        for i, c in enumerate(esc['chips']):
            ch = chip(c, int(W * k * 0.042), (255, 255, 255, 30) if not claro else (15, 27, 45, 18), color)
            if x + ch.width > W - M:
                x, yy = M, yy + ch.height + W * 0.03
            a = ap(1 + i * 0.9)
            _pegar(capa, ch, (x, yy + (1 - a) * 30), a)
            x += ch.width + W * 0.03

    elif tipo == 'numero':
        tmp = Image.new('RGBA', (W, H))
        td = ImageDraw.Draw(tmp)
        px = int(W * 0.32)
        while px > 40 and fuente(px, 800).getlength(esc['numero']) > an:
            px -= 8
        f = fuente(px, 800)
        td.text((M, y + (int(W * 0.32) - px) * 0.6), esc['numero'], font=f, fill=NARANJA)
        _pegar(capa, tmp, (0, sube(0)), ap(0))
        tmp2 = Image.new('RGBA', (W, H))
        texto_bloque(ImageDraw.Draw(tmp2), (M, y + W * 0.38), esc['titulo'], int(W * 0.07), an, color)
        _pegar(capa, tmp2, (0, sube(1)), ap(1))

    elif tipo == 'captura':
        yt = H * 0.13
        h1 = 0
        if esc.get('titulo'):
            tmp = Image.new('RGBA', (W, H))
            h1 = texto_bloque(ImageDraw.Draw(tmp), (M, yt), esc['titulo'], int(W * 0.07), an, color)
            _pegar(capa, tmp, (0, sube(0)), ap(0))
        ytel = yt + h1 + H * 0.025
        alto = int(H * 0.86 - ytel - (H * 0.06 if esc.get('texto') else 0))
        tel = celular(esc, t, W, H, alto, estatico)
        _pegar(capa, tel, ((W - tel.width) / 2, ytel - 60 + (1 - ap(1)) * 80), ap(1))
        if esc.get('texto'):
            tmp2 = Image.new('RGBA', (W, H))
            texto_bloque(ImageDraw.Draw(tmp2), (M, ytel + tel.height - 110), esc['texto'], int(W * 0.04), an, GRIS if not claro else (70, 80, 100), peso=600, interlinea=1.3, centrado=True)
            _pegar(capa, tmp2, (0, sube(2)), ap(2))

    elif tipo == 'cierre':
        ic = icono(int(W * 0.3))
        cy = H * (0.28 if vertical else 0.2)
        _pegar(capa, ic, ((W - ic.width) / 2, cy + sube(0)), ap(0))
        tmp = Image.new('RGBA', (W, H))
        td = ImageDraw.Draw(tmp)
        hh = texto_bloque(td, (M, cy + ic.height + H * 0.04), esc.get('titulo', 'Que tus clientes *vuelvan* por la yapa.'), int(W * 0.075), an, color, centrado=True)
        _pegar(capa, tmp, (0, sube(1)), ap(1))
        boton = esc.get('boton', 'Mira la demo en layapa.cl')
        fb = fuente(int(W * 0.045), 800)
        bw = fb.getlength(boton) + W * 0.12
        bh = W * 0.12
        bx = (W - bw) / 2
        by = cy + ic.height + H * 0.06 + hh
        tmp3 = Image.new('RGBA', (W, H))
        t3 = ImageDraw.Draw(tmp3)
        t3.rounded_rectangle([bx, by, bx + bw, by + bh], radius=int(bh * 0.28), fill=NARANJA_2)
        t3.text((bx + W * 0.06, by + bh * 0.27), boton, font=fb, fill=BLANCO)
        _pegar(capa, tmp3, (0, sube(2)), ap(2))
        if esc.get('qr'):
            cq = qr(esc['qr'], int(W * 0.26))
            _pegar(capa, cq, ((W - cq.width) / 2, by + bh + H * 0.03 + sube(3)), ap(3))
            by += cq.height + H * 0.03
        if esc.get('texto'):
            tmp4 = Image.new('RGBA', (W, H))
            texto_bloque(ImageDraw.Draw(tmp4), (M, by + bh + H * 0.03), esc['texto'], int(W * 0.036), an, GRIS if not claro else (70, 80, 100), peso=500, interlinea=1.35, centrado=True)
            _pegar(capa, tmp4, (0, sube(3)), ap(3))

    base.alpha_composite(capa)
    return base.convert('RGB')


# ---------- salidas ----------
def duraciones(escenas, voces=None):
    """Duración de cada escena: lo que dura su voz + respiro, o una estimación por largo de texto."""
    out = []
    for i, e in enumerate(escenas):
        if voces and voces[i]:
            out.append(voces[i]['dur'] + 0.55)
        else:
            largo = len((e.get('voz') or e.get('titulo') or '') + ' ' + ' '.join(e.get('pasos', [])))
            out.append(max(2.6, min(7.0, 1.2 + largo / 15)))
    return out


def grabar_reel(escenas, archivo, dur, W=1080, H=1920):
    """Graba las escenas en un mp4 mudo (h264, 30 fps). La voz y la música se mezclan después."""
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', archivo]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i, e in enumerate(escenas):
            e = dict(e, _dur=dur[i])
            n = int(round(dur[i] * FPS))
            ultimo = None
            congelar = 3.2  # desde aquí la animación ya terminó y se repite el cuadro
            if e.get('tipo') == 'pasos':
                np_ = len(e['pasos'])
                paso = max(1.0, (dur[i] - 1) / max(np_, 1) / 0.18)
                congelar = 0.18 * (1 + (np_ - 1) * paso) + 0.6
            for f in range(n):
                t = f / FPS
                # cuando la animación ya terminó, se repite el cuadro (mucho más rápido)
                fundido = i < len(escenas) - 1 and f >= n - 6
                if ultimo is not None and t > congelar and not fundido and e.get('tipo') not in ('tarjeta', 'captura'):
                    p.stdin.write(ultimo)
                    continue
                img = dibujar(e, t, W, H)
                # transición suave al final de cada escena
                if fundido:
                    k = (f - (n - 6)) / 6
                    img = Image.blend(img, Image.new('RGB', (W, H), CREMA if e.get('claro') else NOCHE), k * 0.6)
                    p.stdin.write(img.tobytes())
                    continue
                ultimo = img.tobytes()
                p.stdin.write(ultimo)
    finally:
        p.stdin.close()
        p.wait()
    if p.returncode:
        raise RuntimeError('ffmpeg no pudo grabar el reel')


def imagenes(escenas, carpeta, prefijo, W=1080, H=1350):
    os.makedirs(carpeta, exist_ok=True)
    archivos = []
    for i, e in enumerate(escenas):
        nombre = f'{prefijo}-{i + 1}.jpg'
        dibujar(e, 0, W, H, estatico=True, n=i + 1 if len(escenas) > 1 else None, total_n=len(escenas)).save(os.path.join(carpeta, nombre), quality=92)
        archivos.append(nombre)
    return archivos
