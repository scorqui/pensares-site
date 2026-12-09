"""v20: calidad del aire medida (estación de la EEA más cercana) como peligro y como indicadores.
Necesita simulador/datos.json con los campos aire_* (scripts/aire_por_seccion.py)."""
import sys
F = sys.argv[1]
h = open(F, encoding="utf-8").read()


def rep(old, new, n=1):
    global h
    c = h.count(old)
    assert c == n, (c, old[:90])
    h = h.replace(old, new)


# controles
rep('''        <label class="chk"><input type="checkbox" id="rm">''',
    '''        <label class="chk"><input type="checkbox" id="aes">Calidad del aire medida (estación de la EEA más cercana, media 2019–2023)</label>
        <label for="aec">Aire: contaminante y referencia</label>
        <select id="aec"><option value="no2:20" selected>NO₂ por encima del valor límite UE 2030 (20 µg/m³)</option><option value="no2:10">NO₂ por encima de la guía OMS 2021 (10 µg/m³)</option><option value="pm10:20">PM10 por encima del valor límite UE 2030 (20 µg/m³)</option><option value="pm10:15">PM10 por encima de la guía OMS 2021 (15 µg/m³)</option><option value="pm25:10">PM2,5 por encima del valor límite UE 2030 (10 µg/m³)</option><option value="pm25:5">PM2,5 por encima de la guía OMS 2021 (5 µg/m³)</option></select>
        <div class="row"><label for="aed">Aire: distancia máxima a la estación</label><output id="o_aed"></output></div><input type="range" id="aed" min="1" max="15" step="0.5" value="5">
        <p class="note" id="aenota"></p>
        <label class="chk"><input type="checkbox" id="rm">''')
rep("const RNG=['zari','fwiu','pima','arpsi','geo','calsol','calsvfu','calpct','rmu','nmin',",
    "const RNG=['zari','fwiu','pima','arpsi','geo','calsol','calsvfu','calpct','rmu','aed','nmin',")
rep("...['zari','fwiu','pima','arpsi','geo','calsol','calsvfu','calpct','rmu','nmin',",
    "'aes','aec',...['zari','fwiu','pima','arpsi','geo','calsol','calsvfu','calpct','rmu','aed','nmin',")
rep("o.uncd=$('uncd').checked;", "o.uncd=$('uncd').checked;o.aes=$('aes').checked;o.aec=$('aec').value;")
rep("DEF.uncd=false;", "DEF.uncd=false;DEF.aes=false;DEF.aec='no2:20';")
rep("k==='zari'||k==='geo'||k==='rmu'||k==='calpct'?o[k]+' %'", "k==='aed'?String(o[k]).replace('.',',')+' km':k==='zari'||k==='geo'||k==='rmu'||k==='calpct'?o[k]+' %'")
# peligro
rep("geo:'Geotecnia T3',rm:'RIESGOMAP'};", "geo:'Geotecnia T3',aire:'Calidad del aire (EEA)',rm:'RIESGOMAP'};\nconst AEN={no2:'NO₂',pm10:'PM10',pm25:'PM2,5',o3:'O₃'},aeq=q=>{const[c,u]=String(q.aec||'no2:20').split(':');return{c,u:+u}};")
rep("""    if(q.rm&&['VOL','SIS','LAD','IF','INUF','INUC'].some(k=>hz*(s['rm_RT_'+k+'_pct_alto']??0)>q.rmu))h.push('rm');""",
    """    if(q.rm&&['VOL','SIS','LAD','IF','INUF','INUC'].some(k=>hz*(s['rm_RT_'+k+'_pct_alto']??0)>q.rmu))h.push('rm');
    if(q.aes){const{c,u}=aeq(q),v=s['aire_'+c],d=s['aire_'+c+'_km'];if(v!=null&&d!=null&&d<=q.aed&&hz*v>u)h.push('aire')}""")
rep("(k!=='rm'||o.rm)&&", "(k!=='rm'||o.rm)&&(k!=='aire'||o.aes)&&")
rep("  if(q.rm){const m=Math.max(", """  if(q.aes){const{c,u}=aeq(q),v=s['aire_'+c],d=s['aire_'+c+'_km'],e=s['aire_'+c+'_est'];add('aire',v==null?'sin dato':`${AEN[c]} ${F1(v)} µg/m³ (estación ${e}, a ${F1(d)} km)`,`> ${u} µg/m³, estación a ≤ ${F1(q.aed)} km`,v!=null&&d<=q.aed&&v>u,v!=null&&d>q.aed&&v>u?'supera la referencia, pero la estación está demasiado lejos para representar la sección':'')}
  if(q.rm){const m=Math.max(""")
# tema «Calidad del aire»
rep("aire:['Calidad del aire: polvo y calima',['aire']]", "aire:['Calidad del aire: contaminación, polvo y calima',['aire']]")
rep("aire:'Solo los avisos de AEMET por polvo en suspensión (calima), que afectan a la salud, sobre todo de mayores, niños y personas con enfermedades respiratorias o cardíacas. Solo hay datos para «Hoy»: no hay proyecciones de calima para 2049.'",
    "aire:'La calidad del aire medida en la estación de la EEA más cercana (activa la casilla en «Umbrales de peligro») y, hoy, los avisos de AEMET por polvo en suspensión (calima). Afecta a la salud, sobre todo de mayores, niños y personas con enfermedades respiratorias o cardíacas. En 2049 se mantienen los niveles medidos en 2019–2023: no hay proyecciones por sección.'")
# nota dinámica y controles activos
rep("""  $('modo').disabled=o.pol==='base';""",
    """  $('aec').disabled=!o.aes;$('aed').disabled=!o.aes;
  {const{c,u}=aeq(o),n=S.filter((s,i)=>IN[i]&&s['aire_'+c]!=null&&s['aire_'+c+'_km']<=o.aed&&s['aire_'+c]>u).length,lej=S.filter((s,i)=>IN[i]&&s['aire_'+c+'_km']>o.aed).length;
   $('aenota').textContent=`${o.aes?'Cuenta':'Contaría'} como peligro en ${n} secciones de ${ambNom()}: su estación más cercana supera ${u} µg/m³ de ${AEN[c]} (media 2019–2023) y está a ${String(o.aed).replace('.',',')} km o menos. ${lej} secciones tienen la estación más lejos y no cuentan. Es la estación más cercana, no un mapa interpolado.`}
  $('modo').disabled=o.pol==='base';""")
# indicadores
rep("\n ['Criterios de vulnerabilidad (0 a 1)',[[",
    "\n ['Calidad del aire (EEA, estación más cercana, 2019–2023)',[['aire_no2','Dióxido de nitrógeno (NO₂), media anual','µg/m³',1,1,'EEA, estación más cercana'],['aire_pm10','Partículas PM10, media anual','µg/m³',1,1,'EEA, estación más cercana'],['aire_pm25','Partículas PM2,5, media anual','µg/m³',1,1,'EEA, estación más cercana'],['aire_o3','Ozono (O₃), media anual','µg/m³',1,1,'EEA, estación más cercana'],['aire_no2_km','Distancia a la estación de NO₂','km',1,0,'EEA']]],\n ['Criterios de vulnerabilidad (0 a 1)',[[")
open(F, "w", encoding="utf-8").write(h)
print("ok", len(h))
