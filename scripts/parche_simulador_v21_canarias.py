"""Gemelo v21: el simulador pasa de Tenerife a toda Canarias (88 municipios, 1.392 secciones).

    python scripts/parche_simulador_v21_canarias.py simulador/index.html

Necesita el datos.json de anadir_islas.py (claves islas, municipios y pgi). Qué cambia:
  - Ámbito: toda Canarias (por defecto), una isla, Santa Cruz y La Laguna, o un municipio (agrupados por isla).
  - Cada isla con su PGI: crecimiento de población 2019-2049, su reparto entre secciones (tendencia relativa a la isla)
    y la pobreza de 2049 que escala el criterio socioeconómico.
  - Umbral de vulnerabilidad: de cada isla (por defecto; Tenerife conserva sus cifras), de toda Canarias o del ámbito.
    Con indicadores sueltos, los percentiles se calculan dentro de cada isla (o en toda Canarias con ese umbral).
  - Incertidumbre: la desviación del criterio socioeconómico se mide en cada isla.
  - Ciudad 3D: solo Tenerife por ahora; una sección de otra isla lo dice en lugar de cargar otra escena.
  - Textos: «Tenerife» pasa a la isla de la sección, al ámbito o a Canarias.
Idempotente no: aplicar una sola vez sobre la v20.
"""
import sys
from pathlib import Path

f = Path(sys.argv[1])
h = f.read_text(encoding="utf-8")
assert "pgi_tenerife" in h and "v21" not in h.split("<script>")[0][:200], "¿ya aplicado?"

R = [
    # --- HTML ---
    ("<title>Gemelo digital multivulnerabilidad de Tenerife · PENSARes</title>",
     "<title>Gemelo digital multivulnerabilidad de Canarias · PENSARes</title>"),
    ("los 31 municipios de Tenerife (toda la isla, el área metropolitana o un municipio)",
     "los 88 municipios de Canarias (todo el archipiélago, una isla, el área metropolitana de Tenerife o un municipio)"),
    ("· Gemelo digital multivulnerabilidad de Tenerife</p>", "· Gemelo digital multivulnerabilidad de Canarias</p>"),
    ('<h1 id="titulo">Gemelo digital de Tenerife: simulación a 2049</h1>',
     '<h1 id="titulo">Gemelo digital de Canarias: simulación a 2049</h1>'),
    ('<p class="sub" id="lead">599 secciones censales de Tenerife,', '<p class="sub" id="lead">1.392 secciones censales de Canarias,'),
    ('<select id="vref"><option value="isla" selected>Toda Tenerife</option><option value="amb">Solo el ámbito elegido</option></select>',
     '<select id="vref"><option value="isla" selected>Cada isla</option>'
     '<option value="can">Toda Canarias</option><option value="amb">Solo el ámbito elegido</option></select>'),
    ("Cada uno se pasa a su percentil en Tenerife, en el sentido en que es desfavorable, y se hace la media.",
     "Cada uno se pasa a su percentil en su isla (en Canarias, si el umbral es de toda Canarias), en el sentido en que es "
     "desfavorable, y se hace la media."),
    ("<legend>Escenario PGI (Tenerife)</legend>", "<legend>Escenario PGI (cada isla)</legend>"),
    ("29,9 % es Canarias en el año base del PGI; el de Tenerife no está publicado.",
     "29,9 % es Canarias en el año base del PGI; el de cada isla no está publicado. La pobreza de 2049 es la de cada "
     "isla en el PGI."),
    ("en las secciones de Tenerife (desviación medida en los datos)", "en las secciones de su isla (desviación medida en los datos)"),
    ("La ciudad 3D tiene los edificios de los 31 municipios de Tenerife (Catastro).",
     "La ciudad 3D tiene, por ahora, los edificios de los 31 municipios de Tenerife (Catastro); las otras islas llegarán."),
    # --- estado y escenarios ---
    ("let MUN={'38038':'Santa Cruz','38023':'La Laguna'},IN=[],BASEA=[],AMB='TF';",
     "let MUN={'38038':'Santa Cruz','38023':'La Laguna'},IN=[],BASEA=[],AMB='CAN',ISN=['Tenerife'],ISL=[];\n"
     "// v21: islas (código del ámbito -> nombre)\n"
     "const IC={TF:'Tenerife',GC:'Gran Canaria',LZ:'Lanzarote',FV:'Fuerteventura',LP:'La Palma',LG:'La Gomera',EH:'El Hierro'},"
     "ICR=Object.fromEntries(Object.entries(IC).map(([k,v])=>[v,k]));"),
    ("d:'Tenerife sigue como hasta ahora (más población, pobreza del 24 %) con clima SSP5-8.5 y mar extremo en 2050.'",
     "d:'Cada isla sigue como hasta ahora según el PGI (más población; pobreza del 24 % al 29 %, según la isla) con clima "
     "SSP5-8.5 y mar extremo en 2050.'"),
    ("Política «Finanzas locales con REF Verde» del PGI (pobreza del 13 %)",
     "Política «Finanzas locales con REF Verde» del PGI (pobreza del 10 % al 19 %, según la isla)"),
    # --- PGI por isla ---
    ("function pgiRow(o){if(o.pol==='base')return{poblacion:0,pobreza:o.pb,paro:null};return P.find(r=>r.politica===o.pol&&r.modo===o.modo)}",
     "function pgiRow(o,n='Tenerife'){if(o.pol==='base')return{poblacion:0,pobreza:o.pb,paro:null};"
     "return P.find(r=>r.politica===o.pol&&r.modo===o.modo&&(r.isla||'Tenerife')===n)}\n"
     "const ISA=()=>ISN.filter(n=>S.some((s,i)=>IN[i]&&ISL[i]===n));\n"
     "function pgiTxt(o){if(o.pol==='base')return'Sin proyección: población 2024 y pobreza del año base.';"
     "const f=x=>x.toFixed(1).replace('.',','),sg=x=>(x>0?'+':'')+f(x),is=ISA();"
     "if(is.length===1){const p=pgiRow(o,is[0]);return`${is[0]} 2019→2049: población ${sg(p.poblacion)} %, pobreza ${f(p.pobreza)} %, paro ${f(p.paro)} %.`}"
     "return'2019→2049, población y pobreza: '+is.map(n=>{const p=pgiRow(o,n);return`${n} ${sg(p.poblacion)} % y ${f(p.pobreza)} %`}).join(' · ')+'.'}"),
    # --- incertidumbre por isla ---
    ("let SDSOC=null;function sdSoc(){if(SDSOC==null){const d=S.map(s=>s['crit_socioeconómico_24']-s['crit_socioeconómico']).filter(x=>!isNaN(x)),m=d.reduce((a,b)=>a+b,0)/d.length;SDSOC=Math.sqrt(d.reduce((a,b)=>a+(b-m)**2,0)/(d.length-1))}return SDSOC}",
     "let SDSOC=null;function sdSoc(){if(SDSOC==null){SDSOC={};for(const n of ISN){const d=S.filter((s,i)=>ISL[i]===n).map(s=>s['crit_socioeconómico_24']-s['crit_socioeconómico']).filter(x=>!isNaN(x)),m=d.reduce((a,b)=>a+b,0)/d.length;SDSOC[n]=d.length>1?Math.sqrt(d.reduce((a,b)=>a+(b-m)**2,0)/(d.length-1)):0}}return SDSOC}"),
    ("function ruido(r){const sd=sdSoc();return S.map(()=>{const v=[sd*gauss(r)];",
     "function ruido(r){const sd=sdSoc();return S.map((s,i)=>{const v=[sd[ISL[i]]*gauss(r)];"),
    # --- percentiles por isla ---
    ("// Cada indicador se pasa a su percentil (rango medio) entre las secciones de Tenerife con dato, orientado para que",
     "// Cada indicador se pasa a su percentil (rango medio) entre las secciones de su isla con dato (v21; o de toda Canarias\n"
     "// si el umbral es de Canarias), orientado para que"),
    ("// percentil del deslizador, sobre Tenerife o sobre el ámbito.", "// percentil del deslizador, en cada isla, en Canarias o en el ámbito."),
    ("function rango(v){if(RKC.has(v.id))return RKC.get(v.id);const xs=S.map(s=>vval(v,s)),ok=xs.filter(x=>x!=null).sort((a,b)=>a-b),n=ok.length;\n"
     "  const r=xs.map(x=>{if(x==null)return null;let lo=0,hi=n;while(lo<hi){const m=(lo+hi)>>1;if(ok[m]<x)lo=m+1;else hi=m}let e=lo;while(e<n&&ok[e]===x)e++;const p=(lo+e)/2/n;return v.dir===-1?1-p:p});\n"
     "  RKC.set(v.id,r);return r}",
     "const RKM=q=>q&&q.vref==='can'?'can':'isla';\n"
     "function rango(v,q){const md=RKM(q),k=v.id+'|'+md;if(RKC.has(k))return RKC.get(k);const xs=S.map(s=>vval(v,s)),r=xs.map(()=>null),ix=S.map((s,i)=>i);\n"
     "  for(const g of md==='can'?[ix]:ISN.map(n=>ix.filter(i=>ISL[i]===n))){const ok=g.map(i=>xs[i]).filter(x=>x!=null).sort((a,b)=>a-b),n=ok.length;\n"
     "    for(const i of g){const x=xs[i];if(x==null)continue;let lo=0,hi=n;while(lo<hi){const m=(lo+hi)>>1;if(ok[m]<x)lo=m+1;else hi=m}let e=lo;while(e<n&&ok[e]===x)e++;const p=(lo+e)/2/n;r[i]=v.dir===-1?1-p:p}}\n"
     "  RKC.set(k,r);return r}"),
    ("  const k=vs.map(v=>v.id).join(',');if(VSC.has(k))return VSC.get(k);const R=vs.map(rango);",
     "  const k=vs.map(v=>v.id).join(',')+'|'+RKM(q);if(VSC.has(k))return VSC.get(k);const R=vs.map(v=>rango(v,q));"),
    ("function umbral(q){const sc=vscore(q);return sc?pctl(sc.filter((x,i)=>x!=null&&(q.vref!=='amb'||IN[i])),q.pct):pctl(q.vref==='amb'?BASEA:base,q.pct)}",
     "// v21: el umbral es un valor por sección: el de su isla (por defecto), el de toda Canarias o el del ámbito\n"
     "function umbral(q){const v=vscore(q)||base,ok=(x,i,f)=>x!=null&&f(i);\n"
     "  if(q.vref==='amb'||q.vref==='can'){const t=pctl(v.filter((x,i)=>ok(x,i,j=>q.vref!=='amb'||IN[j])),q.pct);return S.map(()=>t)}\n"
     "  const T={};for(const n of ISN){const a=v.filter((x,i)=>ok(x,i,j=>ISL[j]===n));T[n]=a.length?pctl(a,q.pct):Infinity}return S.map((s,i)=>T[ISL[i]])}\n"
     "const UMN=(q,i)=>q.vref==='amb'?ambNom():q.vref==='can'?'toda Canarias':ISL[i]||'su isla',RKN=(q,i)=>q.vref==='can'?'Canarias':ISL[i]||'su isla';"),
    # --- simulación ---
    ("  const q=eff(pol?{...o,pol}:o),p=pgiRow(q),g=p.poblacion/100,FL=FOCO[q.foco]?.[1];if((q.anyos||'2024')!==BY)setBase(q.anyos);\n"
     "  const r_amb=S.reduce((a,s)=>a+s.pob16_2024,0)/S.reduce((a,s)=>a+(s.pob16_2021||s.pob16_2024),0);\n"
     "  let pob=S.map(s=>{const r=s.pob16_2021?s.pob16_2024/s.pob16_2021:1;const rel=Math.min(2,Math.max(.5,(r/r_amb)**(q.alfa*25/3)));return s.pob16_2024*(1+g)*(q.pol==='base'?1:rel)});\n"
     "  const tot=S.reduce((a,s)=>a+s.pob16_2024,0)*(1+g),sum=pob.reduce((a,b)=>a+b,0);pob=pob.map(v=>v*tot/sum);\n"
     "  const f=(p.pobreza/q.pb)**q.eps,um=umbral(q),SC=vscore(q);",
     "  const q=eff(pol?{...o,pol}:o),FL=FOCO[q.foco]?.[1];if((q.anyos||'2024')!==BY)setBase(q.anyos);\n"
     "  // v21: cada isla con su PGI (crecimiento, reparto entre sus secciones según la tendencia relativa a la isla, y pobreza)\n"
     "  const GI={};for(const n of ISN){const p=pgiRow(q,n)||pgiRow(q);GI[n]={g:p.poblacion/100,f:(p.pobreza/q.pb)**q.eps,a:0,b:0,t:0}}\n"
     "  S.forEach((s,i)=>{const G=GI[ISL[i]];G.a+=s.pob16_2024;G.b+=s.pob16_2021||s.pob16_2024});\n"
     "  let pob=S.map((s,i)=>{const G=GI[ISL[i]],r=s.pob16_2021?s.pob16_2024/s.pob16_2021:1;const rel=Math.min(2,Math.max(.5,(r/(G.a/G.b))**(q.alfa*25/3)));return s.pob16_2024*(1+G.g)*(q.pol==='base'?1:rel)});\n"
     "  pob.forEach((v,i)=>GI[ISL[i]].t+=v);for(const G of Object.values(GI))G.T=G.a*(1+G.g);pob=pob.map((v,i)=>{const G=GI[ISL[i]];return v*G.T/G.t});\n"
     "  const UM=umbral(q),SC=vscore(q);"),
    ("Math.min(1,Math.max(0,SOC(s,q)+(z?z[0]:0))*f),s.crit_riesgos", "Math.min(1,Math.max(0,SOC(s,q)+(z?z[0]:0))*GI[ISL[i]].f),s.crit_riesgos"),
    ("    const V=comp!=null&&comp>=um,", "    const V=comp!=null&&comp>=UM[i],"),
    # --- textos que dependen del ámbito ---
    ("'Población y pobreza de Tenerife en 2049 según el modelo PGI,", "'Población y pobreza de cada isla en 2049 según el modelo PGI,"),
    ("  const p=pgiRow(o);\n"
     "  $('pgiv').textContent=hoy?'':o.pol==='base'?'Sin proyección: población 2024 y pobreza del año base.':`Tenerife 2019→2049: población ${p.poblacion>0?'+':''}${p.poblacion.toFixed(1).replace('.',',')} %, pobreza ${p.pobreza.toFixed(1).replace('.',',')} %, paro ${p.paro.toFixed(1).replace('.',',')} %.`;",
     "  $('pgiv').textContent=hoy?'':pgiTxt(o);"),
    ("function ambNom(){return AMB==='TF'?'Tenerife':AMB==='SC_LL'?'Santa Cruz y La Laguna':MUN[AMB]||AMB}\n"
     "const cobN=k=>{const c=D?.cobertura?.[k]||['38038','38023'];return c.map(x=>MUN[x]).join(' y ')};",
     "function ambNom(){return AMB==='CAN'?'Canarias':IC[AMB]?IC[AMB]:AMB==='SC_LL'?'Santa Cruz y La Laguna':MUN[AMB]||AMB}\n"
     "const cobN=k=>{const c=D?.cobertura?.[k]||['38038','38023'],tf=D?.islas?.Tenerife;return tf&&tf.every(x=>c.includes(x))&&c.every(x=>tf.includes(x))?'Tenerife':c.map(x=>MUN[x]).join(' y ')};"),
    ("function setAmb(){AMB=$('amb').value||'TF';const cs=AMB==='TF'?null:AMB==='SC_LL'?['38038','38023']:[AMB];",
     "function setAmb(){AMB=$('amb').value||'CAN';const cs=AMB==='CAN'?null:IC[AMB]?(D?.islas?.[IC[AMB]]||null):AMB==='SC_LL'?['38038','38023']:[AMB];"),
    ("    +'Umbral sobre Tenerife: el mismo corte en cada municipio. Sobre el ámbito: lo más vulnerable dentro de él.';",
     "    +'Umbral de cada isla: cada sección se compara con las de su isla. De toda Canarias: un mismo corte para el archipiélago. Del ámbito: lo más vulnerable dentro de él.';"),
    ("const o=par(),q=eff(o),r=res[FI],s=r.s,um=umbral(q),FL=", "const o=par(),q=eff(o),r=res[FI],s=r.s,um=umbral(q)[FI],FL="),
    ("dnd=`percentil ${q.pct} del año base ${q.vref==='amb'?'en '+esc(ambNom()):'en toda Tenerife'}`;",
     "dnd=`percentil ${q.pct} del año base en ${esc(UMN(q,FI))}`;"),
    ("(sobre 100: parte de las secciones de Tenerife en mejor situación", "(sobre 100: parte de las secciones de ${esc(RKN(q,FI))} en mejor situación"),
    ("el umbral ${F1(um,3)} (percentil ${q.pct} del año base ${q.vref==='amb'?'en '+esc(ambNom()):'en toda Tenerife'})`\n",
     "el umbral ${F1(um,3)} (percentil ${q.pct} del año base en ${esc(UMN(q,FI))})`\n"),
    ("el umbral ${F1(um,3)} (percentil ${q.pct} del año base ${q.vref==='amb'?'en '+esc(ambNom()):'en toda Tenerife'})`;",
     "el umbral ${F1(um,3)} (percentil ${q.pct} del año base en ${esc(UMN(q,FI))})`;"),
    ("return vs.map(v=>{const r=rango(v),x=vval(v,S[i])", "return vs.map(v=>{const r=rango(v,q),x=vval(v,S[i])"),
    ("<p class=\"note\">Barra: percentil en Tenerife en el sentido desfavorable", "<p class=\"note\">Barra: percentil en ${esc(RKN(q,i))} en el sentido desfavorable"),
    ("<th>Percentil en Tenerife</th>", "<th>Percentil en su isla</th>"),
    ("const all=S.map(t=>vval(v,t)).filter(y=>y!=null);", "const all=S.filter((t,j)=>ISL[j]===ISL[i]).map(t=>vval(v,t)).filter(y=>y!=null);"),
    ("Percentil: parte de las ${S.length} secciones de Tenerife con un valor más bajo.",
     "Percentil: parte de las secciones de ${esc(ISL[i]||'la isla')} con un valor más bajo."),
    ("'# Gemelo digital PENSARes de Tenerife: indicadores por sección censal ('", "'# Gemelo digital PENSARes de Canarias: indicadores por sección censal ('"),
    ("(par().vref==='amb'?' (umbral de vulnerabilidad del ámbito)':' (umbral de vulnerabilidad de Tenerife)')",
     "(par().vref==='amb'?' (umbral de vulnerabilidad del ámbito)':par().vref==='can'?' (umbral de vulnerabilidad de toda Canarias)':' (umbral de vulnerabilidad de cada isla)')"),
    # --- carga de datos y selector de ámbito ---
    ("D=d;S=d.secciones;P=d.pgi_tenerife;I=d.infra||[];if(d.municipios)MUN=d.municipios;",
     "D=d;S=d.secciones;P=d.pgi||(d.pgi_tenerife||[]).map(r=>({...r,isla:'Tenerife'}));I=d.infra||[];if(d.municipios)MUN=d.municipios;\n"
     "  {const IS=d.islas||{Tenerife:Object.keys(MUN)},MI={};for(const[n,ms]of Object.entries(IS))for(const m of ms)MI[m]=n;ISN=Object.keys(IS);ISL=S.map(s=>MI[s.CUSEC.slice(0,5)]||'Tenerife')}"),
    ("  $('amb').innerHTML=(cods.length>2?`<option value=\"TF\">Toda Tenerife (${cods.length} municipios)</option>`:'')+'<option value=\"SC_LL\">Santa Cruz y La Laguna</option>'+(cods.length>2?'<optgroup label=\"Un municipio\">'+cods.map(c=>`<option value=\"${c}\">${esc(MUN[c])}</option>`).join('')+'</optgroup>':'');",
     "  $('amb').innerHTML=d.islas?`<option value=\"CAN\">Toda Canarias (${cods.length} municipios)</option><optgroup label=\"Una isla\">`+ISN.map(n=>`<option value=\"${ICR[n]}\">${esc(n)} (${d.islas[n].length} municipios)</option>`).join('')+'</optgroup><option value=\"SC_LL\">Santa Cruz y La Laguna (Tenerife)</option>'\n"
     "    +ISN.map(n=>`<optgroup label=\"Municipios de ${esc(n)}\">`+cods.filter(c=>d.islas[n].includes(c)).map(c=>`<option value=\"${c}\">${esc(MUN[c])}</option>`).join('')+'</optgroup>').join('')\n"
     "    :(cods.length>2?`<option value=\"TF\">Toda Tenerife (${cods.length} municipios)</option>`:'')+'<option value=\"SC_LL\">Santa Cruz y La Laguna</option>'+(cods.length>2?'<optgroup label=\"Un municipio\">'+cods.map(c=>`<option value=\"${c}\">${esc(MUN[c])}</option>`).join('')+'</optgroup>':'');"),
    # --- mapa: con todo el archipiélago, puntos de infraestructura más pequeños ---
    ('r="${W<500?3:4}" fill="${CAT[p[2]][1]}"', 'r="${AMB===\'CAN\'?1.5:W<500?3:4}" fill="${CAT[p[2]][1]}"'),
    # --- 3D: solo Tenerife ---
    ("async function cambia3(){if(cargando3)return;const k=esc3(sec3());if(k===ESC3)return;",
     "const fuera3=i=>{const m=S[i]?.CUSEC.slice(0,5);return!!(m&&D?.islas?.Tenerife&&!D.islas.Tenerife.includes(m))};\n"
     "let N3='';const nota3=()=>{const i=sec3();if(fuera3(i))$('n3cob').textContent=`${zona(i)} está en ${ISL[i]}: la ciudad 3D aún solo tiene Tenerife. Se sigue viendo ${escNom(ESC3)}.`;else if(N3)$('n3cob').textContent=N3};\n"
     "async function cambia3(){if(cargando3)return;if(fuera3(sec3())){nota3();return}const k=esc3(sec3());if(k===ESC3){nota3();return}"),
    ("+(BLD.some(b=>b.sol!=null)?'':' Sin horas de sol ni apertura al cielo en este municipio.');",
     "+(BLD.some(b=>b.sol!=null)?'':' Sin horas de sol ni apertura al cielo en este municipio.');N3=$('n3cob').textContent;"),
    ("let rafp=0;function pinta3(){if(!DK||rafp||cargando3)return;if(esc3(sec3())!==ESC3){cambia3();return}",
     "let rafp=0;function pinta3(){if(!DK||rafp||cargando3)return;if(esc3(sec3())!==ESC3){cambia3();return}nota3();"),
    ("    if(esc3(sec3())!==ESC3)cambia3();", "    if(esc3(sec3())!==ESC3||fuera3(sec3()))cambia3();"),
    ("const esc3=i=>{const m=S[i]?.CUSEC.slice(0,5);return!m||", "const esc3=i=>{const m=S[i]?.CUSEC.slice(0,5);if(m&&D?.islas?.Tenerife&&!D.islas.Tenerife.includes(m))return ESC3||'SC_LL';return!m||"),
]
for a, b in R:
    n = h.count(a)
    assert n == 1, (n, a[:90])
    h = h.replace(a, b)
f.write_text(h, encoding="utf-8")
print("ok", len(h))
