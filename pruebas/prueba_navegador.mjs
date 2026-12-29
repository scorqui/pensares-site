// Prueba automática del gemelo en un navegador sin pantalla (v46).
// Uso:  node pruebas/prueba_navegador.mjs [carpeta simulador] [--en] [--sombra fichero.json] [--capturas carpeta]
//   - sirve la carpeta con un servidor local (python3 -m http.server), sin tocar nada;
//   - recorre las pestañas, la pestaña «A pie» (resumen, una zona, escenario de medidas), «Mi sección» con la zona de Pasea,
//     el 3D de Santa Cruz y La Laguna y el de una escena de otra isla, con los árboles de Pasea;
//   - falla (código 1) si la consola da algún error o si algo no aparece.
// Necesita Node y Playwright con Chromium (npm i playwright; npx playwright install chromium).
import { spawn } from 'node:child_process';
import { readFileSync, mkdirSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args.splice(i, 2)[1] : null };
const EN = args.includes('--en'); if (EN) args.splice(args.indexOf('--en'), 1);
const SOMBRA = opt('--sombra'), CAPT = opt('--capturas');
const SIM = resolve(args[0] || 'simulador'), PUERTO = 8000 + Math.floor(Math.random() * 900);
const fallos = [], avisos = [], vistos = new Map(), ok = m => console.log('  ok  ' + m), mal = m => { fallos.push(m); const n = (vistos.get(m) || 0) + 1; vistos.set(m, n); if (n === 1) console.log('  MAL ' + m); else if (n === 2) console.log('      (se repite)') };
if (CAPT) mkdirSync(CAPT, { recursive: true });

const srv = spawn('python3', ['-m', 'http.server', String(PUERTO), '--bind', '127.0.0.1', '--directory', SIM], { stdio: 'ignore' });
await new Promise(r => setTimeout(r, 1200));
const navegador = await chromium.launch({ args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--ignore-gpu-blocklist'] });
try {
  const ctx = await navegador.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  const pag = await ctx.newPage();
  pag.on('console', m => { const t = m.text(); if (t.startsWith('DEPURA')) console.log(t.slice(0, 600)); if (m.type() === 'error') { if (!/favicon|GL_|WebGL|GPU stall|swiftshader/i.test(t)) mal('consola: ' + t.slice(0, 300)) } else if (m.type() === 'warning') avisos.push(t.slice(0, 200)) });
  pag.on('pageerror', e => mal('error de página: ' + e.message.slice(0, 300)));
  pag.on('requestfailed', r => { if (!/favicon/.test(r.url())) avisos.push('petición fallida: ' + r.url()) });
  if (SOMBRA) await pag.route('**/sombra.json*', r => r.fulfill({ body: readFileSync(SOMBRA), contentType: 'application/json' }));
  const url = `http://127.0.0.1:${PUERTO}/${EN ? 'en/' : ''}index.html`;
  if (process.env.DEPURA) await pag.addInitScript(() => { const sa = Element.prototype.setAttribute; Element.prototype.setAttribute = function (k, v) { if (this.tagName === 'circle' && k === 'r' && /Inf|NaN/.test(String(v))) console.log('DEPURA setAttribute', this.parentNode?.id, new Error().stack.split('\n').slice(1, 5).join(' / ')); return sa.call(this, k, v) }; new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) { const cs = n.querySelectorAll ? [n, ...n.querySelectorAll('circle')] : []; for (const c of cs) if (c.tagName === 'circle' && /Inf|NaN/.test(c.getAttribute('r'))) console.log('DEPURA', c.parentNode?.id || c.parentNode?.parentNode?.id, c.outerHTML.slice(0, 160), new Error().stack.split('\n').slice(1, 4).join(' / ')) } }).observe(document, { childList: true, subtree: true }) });
  await pag.goto(url + '#resumen', { waitUntil: 'load' });
  await pag.waitForFunction(() => document.querySelectorAll('#map path').length > 100, null, { timeout: 60000 });
  ok('carga ' + url);
  const VD = await pag.evaluate(() => [...document.scripts].map(s => s.textContent.match(/const VD='([^']+)'/)).find(Boolean)?.[1]);
  VD ? ok('versión de datos ' + VD) : mal('sin VD');

  // todas las pestañas
  const tabs = await pag.$$eval('[role=tab][id^=tab-]', a => a.map(x => x.id.slice(4)));
  for (const t of tabs) {
    await pag.click('#tab-' + t); await pag.waitForTimeout(400);
    const vis = await pag.$eval('#p-' + t, e => !e.hidden && e.offsetHeight > 0);
    vis ? ok('pestaña ' + t) : mal('pestaña ' + t + ' no se ve');
  }
  if (!tabs.includes('a-pie')) mal('falta la pestaña a-pie');

  // A pie: resumen de las 29 zonas, una zona, escenario
  await pag.click('#tab-a-pie');
  await pag.waitForFunction(() => document.querySelectorAll('#pzsel option').length > 20, null, { timeout: 20000 });
  await pag.selectOption('#pzsel', '-1'); await pag.waitForTimeout(300);
  const nres = await pag.$$eval('#pzb table.pzt tbody tr', r => r.length);
  nres === 29 ? ok('resumen con 29 zonas') : mal('resumen con ' + nres + ' zonas');
  const nzon = await pag.$$eval('#map #pz2 path.pzc', r => r.length);
  nzon === 29 ? ok('29 recuadros en el mapa 2D') : mal(nzon + ' recuadros en el mapa 2D');
  const idx = await pag.$eval('#pzsel', s => [...s.options].find(o => o.textContent.includes('Ofra'))?.value);
  await pag.selectOption('#pzsel', idx); await pag.waitForTimeout(800);
  const ntr = await pag.$$eval('#pztr tbody tr', r => r.length);
  ntr === 10 ? ok('zona Ofra con 10 tramos') : mal('Ofra con ' + ntr + ' tramos');
  const rojos = await pag.$$eval('#map #pz2 path.pztr', r => r.length);
  rojos === 10 ? ok('10 tramos en el mapa') : mal(rojos + ' tramos en el mapa');
  const antes = await pag.$eval('#pzres', e => e.textContent);
  await pag.click('#pzning'); await pag.waitForTimeout(200);
  await pag.check('#pztr tbody tr:first-child input'); await pag.waitForTimeout(200);
  const despues = await pag.$eval('#pzres', e => e.textContent);
  (antes !== despues && /1 (de|of) 10/.test(despues)) ? ok('escenario con un tramo: ' + despues.slice(0, 120)) : mal('el escenario no cambia: ' + despues.slice(0, 160));
  const dia = await pag.$eval('#pzdia', e => e.textContent);
  /UTCI/.test(dia) ? ok('calor de hoy en la zona') : (SOMBRA ? mal('sin calor de hoy: ' + dia.slice(0, 120)) : ok('sin calor de hoy (sombra.json aún sin «calor»): ' + dia.slice(0, 80)));
  if (CAPT) { await pag.screenshot({ path: join(CAPT, `a_pie${EN ? '_en' : ''}.png`), fullPage: false }); await pag.locator('#mapa').screenshot({ path: join(CAPT, `mapa_ofra${EN ? '_en' : ''}.png`) }) }

  // Mi sección: bloque de la zona
  await pag.click('#pzb [data-pzs]'); await pag.waitForTimeout(1500);
  const fi = await pag.$('#pzfi');
  fi ? ok('«Mi sección» con la zona de Pasea') : mal('«Mi sección» sin bloque de Pasea');

  // 3D: Santa Cruz y La Laguna (zona Ofra) y otra isla (Arrecife)
  const ve3d = async (nombre, re) => {
    await pag.click('#tab-a-pie');
    const i = await pag.$eval('#pzsel', (s, n) => [...s.options].find(o => o.textContent.includes(n))?.value, nombre);
    await pag.selectOption('#pzsel', i); await pag.waitForTimeout(300);
    await pag.click('#pz3d');
    try {
      await pag.waitForFunction(r => new RegExp(r).test(document.getElementById('n3cob')?.textContent || '') && getComputedStyle(document.getElementById('load3')).display === 'none', re, { timeout: 120000 });
      const t = await pag.$eval('#n3cob', e => e.textContent);
      /Pasea/.test(t) ? ok(`3D ${nombre}: ${t.match(/(Árboles|Pasea tu clima trees)[^:]*/)?.[0]}`) : mal(`3D ${nombre} sin árboles de Pasea: ${t.slice(0, 200)}`);
      await pag.waitForTimeout(4000);
      if (CAPT) await pag.locator('#mapa').screenshot({ path: join(CAPT, `3d_${nombre}${EN ? '_en' : ''}.png`) });
    } catch (e) { mal(`3D ${nombre}: ${e.message.split('\n')[0]}`) }
  };
  await ve3d('Ofra', 'Santa Cruz');
  await ve3d('Arrecife', 'Arrecife');
  await pag.click('#v2d').catch(() => {});

  // Hoy: calor sentido por municipio
  await pag.click('#tab-hoy'); await pag.waitForTimeout(500);
  const hoy = await pag.$eval('#pzhoy', e => e.hidden ? '' : e.textContent);
  hoy ? ok('«Hoy» con el calor en la calle') : (SOMBRA ? mal('«Hoy» sin calor en la calle') : ok('«Hoy» sin calor en la calle (sombra.json aún sin «calor»)'));
  // Método: qué es real
  await pag.click('#tab-metodo');
  (await pag.$('#realidad')) ? ok('«Método» con qué es real y qué es verosímil') : mal('falta #realidad');
} finally {
  await navegador.close(); srv.kill();
}
if (avisos.length) console.log(`  (${avisos.length} avisos de consola; primeros: ${[...new Set(avisos)].slice(0, 5).join(' | ')})`);
console.log(fallos.length ? `\n${fallos.length} FALLOS` : '\nTodo bien');
process.exit(fallos.length ? 1 : 0);
