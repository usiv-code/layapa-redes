/**
 * layapa-reloj · Worker de Cloudflare que dispara "Publicar" (publicar.yml) a la hora de cada post.
 *
 * Por qué: los cron de GitHub Actions no son puntuales (a Marea le llegaron con ~13 horas de atraso),
 * los de Cloudflare sí. Cada media hora mira contenido.json: si hay un post APROBADO cuya hora ya
 * llegó (hasta 4 horas atrás) y todavía no tiene resultado-<id>.json con "ok": true en GitHub Pages,
 * le pide a GitHub que lo publique. Los cron de GitHub quedan de respaldo y el robot no duplica.
 *
 * Secreto necesario: GH_TOKEN (token fine-grained de GitHub con permiso "Actions: Read and write"
 * solo sobre usiv-code/layapa-redes).  Configurar en esta carpeta:  npx wrangler secret put GH_TOKEN
 *
 * GET /          → estado (sin datos sensibles).   GET /?probar=1 → prueba el token sin publicar.
 */
const REPO = 'usiv-code/layapa-redes';
const WORKFLOW = 'publicar.yml';
const PAGINAS = 'https://usiv-code.github.io/layapa-redes';
const CONTENIDO = `https://raw.githubusercontent.com/${REPO}/main/contenido.json`;
const VENTANA_MIN = 240;
const TZ = 'America/Santiago';

const parte = (d, o) => new Intl.DateTimeFormat('en-CA', { timeZone: TZ, ...o }).format(d);
const fechaChile = (d) => parte(d, { year: 'numeric', month: '2-digit', day: '2-digit' });
const minutosChile = (d) => Number(parte(d, { hour: '2-digit', hourCycle: 'h23' })) * 60 + Number(parte(d, { minute: '2-digit' }));
const gh = (env) => ({ authorization: `Bearer ${env.GH_TOKEN}`, accept: 'application/vnd.github+json', 'user-agent': 'layapa-reloj', 'x-github-api-version': '2022-11-28' });

async function yaPublicado(id) {
  try {
    const r = await fetch(`${PAGINAS}/resultado-${id}.json?t=${Date.now()}`, { cf: { cacheTtl: 0 } });
    return r.ok && (await r.json()).ok === true;
  } catch { return false; }
}

async function pendiente(t) {
  const r = await fetch(`${CONTENIDO}?t=${Date.now()}`, { cf: { cacheTtl: 0 } });
  if (!r.ok) throw new Error(`contenido.json respondió ${r.status}`);
  const { publicaciones = [] } = await r.json();
  const hoy = fechaChile(t), ahora = minutosChile(t);
  for (const p of publicaciones) {
    if (p.aprobado !== true || String(p.fecha).slice(0, 10) !== hoy) continue;
    const [hh, mm] = String(p.hora || '00:00').split(':').map(Number);
    const atraso = ahora - (hh * 60 + mm);
    if (atraso < 0 || atraso > VENTANA_MIN) continue;
    if (await yaPublicado(p.id)) continue;
    return p.id;
  }
  return '';
}

async function disparar(env, id) {
  if (!env.GH_TOKEN) throw new Error('Falta el secreto GH_TOKEN');
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: 'POST', headers: gh(env), body: JSON.stringify({ ref: 'main', inputs: { id, modo: 'publicar' } }),
  });
  if (r.status !== 204) throw new Error(`GitHub respondió ${r.status}: ${(await r.text()).slice(0, 300)}`);
}

export default {
  async scheduled(ev, env, ctx) {
    const t = new Date(ev.scheduledTime);
    ctx.waitUntil(pendiente(t).then(async (id) => {
      if (!id) return;
      await disparar(env, id);
      console.log(`layapa-reloj: ${id} disparado`);
    }).catch((e) => console.log('layapa-reloj:', e.message)));
  },
  async fetch(req, env) {
    const cabeceras = { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' };
    if (new URL(req.url).searchParams.has('probar')) {
      let estado = 'sin token';
      if (env.GH_TOKEN) {
        const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}`, { headers: gh(env) });
        estado = r.status === 200 ? 'token válido' : `GitHub respondió ${r.status}`;
        // Permiso de escritura sin efectos: despacho a una rama inexistente → 422 si puede lanzar, 403 si no.
        const w = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, { method: 'POST', headers: gh(env), body: JSON.stringify({ ref: 'rama-que-no-existe-diagnostico' }) });
        estado += ` · permiso para lanzar: ${w.status === 422 ? 'sí' : `NO (GitHub ${w.status})`}`;
      }
      return new Response(JSON.stringify({ servicio: 'layapa-reloj', token: estado }, null, 2), { headers: cabeceras });
    }
    let siguiente = '';
    try { siguiente = await pendiente(new Date()); } catch (e) { siguiente = `error: ${e.message}`; }
    return new Response(JSON.stringify({ servicio: 'layapa-reloj', tokenConfigurado: Boolean(env.GH_TOKEN), pendienteAhora: siguiente || 'nada' }, null, 2), { headers: cabeceras });
  },
};
