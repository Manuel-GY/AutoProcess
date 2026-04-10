from flask import Flask, render_template, request, send_file, flash, jsonify, redirect, url_for
import requests
import pandas as pd
from datetime import datetime, timedelta
import os, sys, time, urllib3
import webbrowser
from threading import Timer, Thread
from concurrent.futures import ThreadPoolExecutor, as_completed
import uuid

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

app = Flask(__name__, template_folder=resource_path('templates'))
app.secret_key = "autoprocess_exe_terco_monto_barra"

TICKET = "6604069A-3DE0-4BA1-B86D-189FB71C6FF9"
EXCEL_PATH = os.path.join(os.path.expanduser('~'), 'Documents', 'AutoProcess_Reporte.xlsx')

# Diccionario para guardar el progreso en tiempo real
search_jobs = {}

def peticion_resistente(url, max_intentos=3, timeout_seg=12):
    for intento in range(max_intentos):
        try:
            res = requests.get(url, timeout=timeout_seg, verify=False)
            if res.status_code == 200: return res
            time.sleep(1)
        except: time.sleep(1.5)
    return None

def obtener_detalle_ocds(codigo_externo):
    url_ocds = f"https://api.mercadopublico.cl/APISOCDS/OCDS/record/{codigo_externo}"
    res = peticion_resistente(url_ocds, max_intentos=2, timeout_seg=6)
    if res:
        try:
            datos = res.json()
            if "records" in datos and len(datos["records"]) > 0:
                compilado = datos["records"][0].get("compiledRelease", {})
                comprador = compilado.get("buyer", {}).get("name", "N/A").split("|")[0].strip()
                region = "S/I"
                if "parties" in compilado and len(compilado["parties"]) > 0:
                    region = compilado["parties"][0].get("address", {}).get("region", "").strip()

                monto = "No Informado"
                if "tender" in compilado and "value" in compilado["tender"]:
                    val = compilado["tender"]["value"].get("amount")
                    moneda = compilado["tender"]["value"].get("currency", "")
                    if val is not None:
                        monto = f"${val:,.0f}".replace(",", ".") + f" {moneda}"
                elif "planning" in compilado and "budget" in compilado["planning"]:
                    presupuesto = compilado["planning"]["budget"].get("amount", {})
                    val = presupuesto.get("amount")
                    moneda = presupuesto.get("currency", "")
                    if val is not None:
                        monto = f"${val:,.0f}".replace(",", ".") + f" {moneda}"

                return comprador, region, monto
        except: pass
    return "VER EN FICHA", "S/I", "No Informado"

def procesar_licitacion(lic, palabras, hoy, f_limite_dt):
    nombre_base = str(lic.get("Nombre") or "").upper()
    desc_base = str(lic.get("Descripcion") or "").upper()
    codigo_externo = lic.get("CodigoExterno")

    if not any(p in (nombre_base + " " + desc_base).lower() for p in palabras):
        return None

    f_cierre_raw = lic.get('FechaCierre', '')
    try: f_cierre_obj = datetime.strptime(f_cierre_raw.split('.')[0][:10], '%Y-%m-%d')
    except: return None

    if not f_cierre_obj or f_cierre_obj < hoy: return None
    if f_limite_dt and f_cierre_obj > f_limite_dt: return None

    comprador_real, region_real, monto_real = obtener_detalle_ocds(codigo_externo)

    return {
        'RESPONSABLE': comprador_real.upper() if comprador_real else "N/A",
        'REGIÓN': region_real.upper() if region_real else "S/I",
        'MONTO': monto_real,
        'ID_LICITACION': codigo_externo,
        'NOMBRE_PROYECTO': nombre_base if len(nombre_base) > 10 else desc_base,
        'FECHA_CIERRE': f_cierre_obj.strftime('%d-%m-%Y'),
        'DIAS_RESTANTES': (f_cierre_obj - hoy).days,
        'Cierre_Obj': f_cierre_obj,
        'LINK_DIRECTO': f"https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?idLicitacion={codigo_externo}"
    }

def tarea_busqueda(task_id, datos):
    try:
        hoy = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        f_inicio = datetime.strptime(datos['fecha_inicio'], '%Y-%m-%d')
        f_fin = datetime.strptime(datos['fecha_fin'], '%Y-%m-%d')
        f_limite_input = datos.get('fecha_cierre_max')
        f_limite_dt = datetime.strptime(f_limite_input, '%Y-%m-%d') if f_limite_input else None

        p_raw = datos['palabras'].split(',')
        palabras = [p.strip().lower() for p in p_raw if p.strip()]

        total_dias = (f_fin - f_inicio).days + 1
        licitaciones_candidatas = []
        fecha_actual = f_inicio

        # FASE 1: Buscar en el calendario (30% de la barra)
        for i in range(total_dias):
            fecha_str = fecha_actual.strftime('%d%m%Y')
            search_jobs[task_id]['msg'] = f"Escaneando listas del día {fecha_str}..."
            search_jobs[task_id]['progress'] = int((i / total_dias) * 30)

            url = f"https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json?fecha={fecha_str}&ticket={TICKET}"
            response = peticion_resistente(url, max_intentos=3, timeout_seg=12)
            if response:
                try: licitaciones_candidatas.extend(response.json().get("Listado", []))
                except: pass

            time.sleep(0.5)
            fecha_actual += timedelta(days=1)

        # FASE 2: Extracción Profunda OCDS (70% de la barra)
        resultados = []
        total_candidatas = len(licitaciones_candidatas)

        if total_candidatas == 0:
            search_jobs[task_id]['progress'] = 100
            search_jobs[task_id]['done'] = True
            return

        completados = 0
        with ThreadPoolExecutor(max_workers=3) as executor:
            futuros = [executor.submit(procesar_licitacion, lic, palabras, hoy, f_limite_dt) for lic in licitaciones_candidatas]
            for futuro in as_completed(futuros):
                res = futuro.result()
                if res: resultados.append(res)
                
                completados += 1
                prog = 30 + int((completados / total_candidatas) * 65)
                search_jobs[task_id]['progress'] = prog
                search_jobs[task_id]['msg'] = f"Extrayendo datos OCDS de {completados} de {total_candidatas} licitaciones..."

        # FASE 3: Crear Excel
        search_jobs[task_id]['msg'] = "Generando Excel y ordenando tabla..."
        search_jobs[task_id]['progress'] = 98

        if resultados:
            resultados.sort(key=lambda x: x['Cierre_Obj'])
            df = pd.DataFrame(resultados).drop(columns=['Cierre_Obj'])
            df.to_excel(EXCEL_PATH, index=False)

        search_jobs[task_id]['results'] = resultados
        search_jobs[task_id]['progress'] = 100
        search_jobs[task_id]['msg'] = "¡Proceso Completado!"
        search_jobs[task_id]['done'] = True

    except Exception as e:
        search_jobs[task_id]['error'] = str(e)
        search_jobs[task_id]['done'] = True

# RUTAS DE LA APLICACIÓN
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/iniciar', methods=['POST'])
def iniciar():
    datos = request.json
    task_id = str(uuid.uuid4())
    search_jobs[task_id] = {'progress': 0, 'msg': 'Iniciando sistema...', 'results': [], 'done': False, 'error': ''}
    thread = Thread(target=tarea_busqueda, args=(task_id, datos))
    thread.start()
    return jsonify({'task_id': task_id})

@app.route('/estado/<task_id>')
def estado(task_id):
    return jsonify(search_jobs.get(task_id, {'error': 'Tarea no encontrada'}))

@app.route('/resultados/<task_id>')
def resultados(task_id):
    job = search_jobs.get(task_id)
    if not job or job.get('error'):
        flash(f"Error: {job.get('error', 'Desconocido') if job else 'No existe'}", "danger")
        return render_template('index.html')
    
    res = job.get('results', [])
    if not res: flash("Búsqueda finalizada sin coincidencias.", "info")
    return render_template('index.html', resultados=res)

@app.route('/descargar')
def descargar():
    if os.path.exists(EXCEL_PATH): return send_file(EXCEL_PATH, as_attachment=True)
    return redirect(url_for('index'))

def abrir_navegador():
    webbrowser.open_new('http://127.0.0.1:5000/')

if __name__ == '__main__':
    Timer(1.5, abrir_navegador).start()
    app.run(debug=False, port=5000)