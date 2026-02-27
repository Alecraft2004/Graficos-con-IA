from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import pandas as pd
import json
import copy
import traceback
import requests as req
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pyodbc 
import warnings

warnings.filterwarnings('ignore', category=UserWarning, module='pandas')

N8N_URL = "https://infinitodhd.app.n8n.cloud/webhook/api/whatif"
N8N_TOKEN = "InfinitoDHD_whatif_XXXXX" 

# =========================================================
# ─── CONEXIÓN A DREMIO CLOUD VÍA DSN DE WINDOWS ───
# =========================================================
try:
    print("⏳ Conectando a Dremio vía DSN de Windows...")
    conexion = pyodbc.connect("DSN=DremioApp;", autocommit=True)
    
    df_fact = pd.read_sql('SELECT * FROM "Finanz"."fact_costos_produccion"', conexion)
    df_planta = pd.read_sql('SELECT * FROM "Finanz"."dim_planta"', conexion)
    df_producto = pd.read_sql('SELECT * FROM "Finanz"."dim_producto"', conexion)
    df_tiempo = pd.read_sql('SELECT * FROM "Finanz"."dim_tiempo"', conexion)
    
    conexion.close() 
    print("✅ ¡DATOS DE DREMIO EXTRAÍDOS CON ÉXITO!")

    df_fact.columns = df_fact.columns.str.lower().str.strip()
    df_planta.columns = df_planta.columns.str.lower().str.strip()
    df_producto.columns = df_producto.columns.str.lower().str.strip()
    df_tiempo.columns = df_tiempo.columns.str.lower().str.strip()

    df_full = (
        df_fact
        .merge(df_planta, on="planta_id", how="left")
        .merge(df_producto, on="producto_id", how="left")
        .merge(df_tiempo, on="fecha", how="left")
    )
    df_full.fillna(0, inplace=True)

except Exception as e:
    print("❌ ERROR DE CONEXIÓN A DREMIO:")
    print(e)
    df_full = pd.DataFrame({'mes':[], 'nombre_mes':[], 'costo_total':[], 'unidades_producidas':[], 'costo_materia_prima':[], 'costo_mano_obra':[], 'costo_overhead':[]})


# =========================================================
# ─── PREPARAR DATOS MATEMÁTICOS PARA GRÁFICOS Y JSON ───
# =========================================================
if not df_full.empty:
    df_mes = df_full.groupby(["mes", "nombre_mes"]).agg({
        "costo_total": "sum", "unidades_producidas": "sum",
        "costo_materia_prima": "sum", "costo_mano_obra": "sum", "costo_overhead": "sum"
    }).reset_index().sort_values("mes")
else:
    df_mes = pd.DataFrame()

df_sim = df_mes.copy()

if not df_sim.empty:
    df_sim['Base_Unit'] = [(tot / u) if u > 0 else 0 for tot, u in zip(df_sim['costo_total'], df_sim['unidades_producidas'])]
    df_sim['S1_MO'] = df_sim['costo_mano_obra'] * 1.2
    df_sim['S1_UP'] = df_sim['unidades_producidas'] * 1.1
    df_sim['S1_Tot'] = df_sim['costo_materia_prima'] + df_sim['S1_MO'] + df_sim['costo_overhead']
    df_sim['S1_Unit'] = [(tot / u) if u > 0 else 0 for tot, u in zip(df_sim['S1_Tot'], df_sim['S1_UP'])]
    df_sim['S2_MO'] = df_sim['costo_mano_obra'] * 0.8
    df_sim['S2_UP'] = df_sim['unidades_producidas'] * 0.85
    df_sim['S2_Tot'] = df_sim['costo_materia_prima'] + df_sim['S2_MO'] + df_sim['costo_overhead']
    df_sim['S2_Unit'] = [(tot / u) if u > 0 else 0 for tot, u in zip(df_sim['S2_Tot'], df_sim['S2_UP'])]
    df_sim['S3_MP'] = df_sim['costo_materia_prima'] * 1.15
    df_sim['S3_Tot'] = df_sim['S3_MP'] + df_sim['costo_mano_obra'] + df_sim['costo_overhead']
    df_sim['S3_Unit'] = [(tot / u) if u > 0 else 0 for tot, u in zip(df_sim['S3_Tot'], df_sim['unidades_producidas'])]

# Este JSON controla los gráficos (NO TOCAR)
json_general = df_sim.to_dict(orient="list")
estado_graficos = {
    "g1": copy.deepcopy(json_general), "g2": copy.deepcopy(json_general),
    "g3": copy.deepcopy(json_general), "g4": copy.deepcopy(json_general), "g5": copy.deepcopy(json_general)
}

# =========================================================
# ─── NUEVO: CONTEXTO EXCLUSIVO PARA LA IA (RESUMEN) ───
# =========================================================
if not df_full.empty:
    totales = {
        "costo_total_global": float(df_full["costo_total"].sum()),
        "materia_prima_global": float(df_full["costo_materia_prima"].sum()),
        "mano_obra_global": float(df_full["costo_mano_obra"].sum()),
        "unidades_globales": float(df_full["unidades_producidas"].sum())
    }
    
    detalle_mensual = df_full.groupby('nombre_mes').agg({
        'costo_total': 'sum',
        'costo_materia_prima': 'sum',
        'costo_mano_obra': 'sum',
        'unidades_producidas': 'sum'
    }).reset_index().to_dict(orient='records')
    
    contexto_ia = {
        "resumen_ejecutivo": totales,
        "datos_detallados": detalle_mensual
    }
else:
    contexto_ia = {"resumen_ejecutivo": {}, "datos_detallados": []}

# =========================================================
# ─── FUNCIONES GENERADORAS DE GRÁFICOS (PLOTLY) ───
# =========================================================
config_pl = {'displayModeBar': False, 'responsive': True}
color_base, color_s1, color_s2, color_s3, color_barras = '#2ca02c', '#d62728', '#ff7f0e', '#000000', '#002060'

def estilo_referencia(fig, titulo):
    fig.update_layout(
        title=dict(text=titulo, font=dict(family="Arial", size=15, color="#222"), x=0, y=0.98),
        plot_bgcolor="white", paper_bgcolor="white", margin=dict(t=50, b=30, l=40, r=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="center", x=0.5, font=dict(size=11, family="Arial")),
        font=dict(family="Arial", size=11, color="#333"), hovermode="x unified", height=420 
    )
    fig.update_xaxes(showgrid=False, linecolor='black', linewidth=1, title="", tickfont=dict(color='black'))
    fig.update_yaxes(showgrid=True, gridcolor='#d0d0d0', linecolor='black', linewidth=1, title="", tickfont=dict(color='black'))
    return fig

def generar_g1(serie, titulo="Producción y Costos (Escenario Base)"):
    g = make_subplots(specs=[[{"secondary_y": True}]])
    if serie and 'nombre_mes' in serie and len(serie['nombre_mes']) > 0:
        g.add_trace(go.Bar(x=serie.get('nombre_mes', []), y=serie.get('unidades_producidas', []), name='Unidades Prod.', marker_color=color_barras, width=0.3), secondary_y=False)
        g.add_trace(go.Scatter(x=serie.get('nombre_mes', []), y=serie.get('costo_total', []), mode='lines+markers', name='Costo Total', line=dict(color=color_s1, width=3), marker=dict(size=8)), secondary_y=True)
    g = estilo_referencia(g, titulo)
    g.update_yaxes(showgrid=True, gridcolor='#d0d0d0', linecolor='black', secondary_y=False)
    g.update_yaxes(showgrid=False, linecolor='black', secondary_y=True)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g2(serie, titulo="Proyección Costo Total (S/.)"):
    g = go.Figure()
    if serie and 'nombre_mes' in serie and len(serie['nombre_mes']) > 0:
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_total'], mode='lines+markers', name='Base / Simulación', line=dict(color=color_base, width=3.5), marker=dict(size=7)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S1_Tot'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S2_Tot'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S3_Tot'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2), marker=dict(size=5)))
    g = estilo_referencia(g, titulo)
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g3(serie, titulo="Costo Unitario Promedio (S/.)"):
    g = go.Figure()
    if serie and 'nombre_mes' in serie and len(serie['nombre_mes']) > 0:
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['Base_Unit'], mode='lines+markers', name='Base / Simulación', line=dict(color=color_base, width=3.5), marker=dict(size=7)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S1_Unit'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S2_Unit'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S3_Unit'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2), marker=dict(size=5)))
    g = estilo_referencia(g, titulo)
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g4(serie, titulo="Costo Mano de Obra (S/.)"):
    g = go.Figure()
    if serie and 'nombre_mes' in serie and len(serie['nombre_mes']) > 0:
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_mano_obra'], mode='lines+markers', name='Base / Simulación', line=dict(color=color_base, width=3.5), marker=dict(size=7)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S1_MO'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S2_MO'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_mano_obra'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2, dash='dash'), marker=dict(size=5)))
    g = estilo_referencia(g, titulo)
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g5(serie, titulo="Costo Materia Prima (S/.)"):
    g = go.Figure()
    if serie and 'nombre_mes' in serie and len(serie['nombre_mes']) > 0:
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_materia_prima'], mode='lines+markers', name='Base / Simulación', line=dict(color=color_base, width=3.5), marker=dict(size=7)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_materia_prima'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2, dash='dash'), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_materia_prima'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2, dash='dash'), marker=dict(size=5)))
        g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S3_MP'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2), marker=dict(size=5)))
    g = estilo_referencia(g, titulo)
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

# =========================================================
# ─── VISTA PRINCIPAL (PÁGINA WEB) ───
# =========================================================
def index(request):
    ct = float(df_full["costo_total"].sum()) if not df_full.empty else 0
    up = float(df_full["unidades_producidas"].sum()) if not df_full.empty else 0
    cu = ct / up if up > 0 else 0
    mp = float(df_full["costo_materia_prima"].sum()) if not df_full.empty else 0
    mo = float(df_full["costo_mano_obra"].sum()) if not df_full.empty else 0
    
    tabla_rows = ""
    if not df_full.empty:
        for _, row in df_full.iterrows():
            tabla_rows += f"<tr><td>{row.get('nombre_planta','-')}</td><td>{row.get('nombre_producto','-')}</td><td>{row.get('nombre_mes','-')}</td><td>{row.get('unidades_producidas',0):,.0f}</td><td>${row.get('costo_materia_prima',0):,.0f}</td><td>${row.get('costo_mano_obra',0):,.0f}</td><td>${row.get('costo_overhead',0):,.0f}</td><td><strong>${row.get('costo_total',0):,.0f}</strong></td></tr>"
    else:
        tabla_rows = "<tr><td colspan='8' style='color:red;'>⚠️ No hay datos disponibles. Revisa la consola de Python.</td></tr>"

    context = {
        'ct': f"{ct:,.0f}", 'up': f"{up:,.0f}", 'cu': f"{cu:,.2f}",
        'mp': f"{mp:,.0f}", 'mo': f"{mo:,.0f}",
        'html_g1': generar_g1(estado_graficos["g1"], estado_graficos["g1"].get("titulo_actual", "Producción y Costos (Escenario Base)")),
        'html_g2': generar_g2(estado_graficos["g2"], estado_graficos["g2"].get("titulo_actual", "Proyección Costo Total (S/.)")),
        'html_g3': generar_g3(estado_graficos["g3"], estado_graficos["g3"].get("titulo_actual", "Costo Unitario Promedio (S/.)")),
        'html_g4': generar_g4(estado_graficos["g4"], estado_graficos["g4"].get("titulo_actual", "Costo Mano de Obra (S/.)")),
        'html_g5': generar_g5(estado_graficos["g5"], estado_graficos["g5"].get("titulo_actual", "Costo Materia Prima (S/.)")),
        'tabla_rows': tabla_rows
    }
    return render(request, 'dashboard/index.html', context)

# =========================================================
# ─── API PARA LOS BOTONES NUMÉRICOS (EL CEREBRO WHAT-IF) ───
# =========================================================
@csrf_exempt
def api_simulate(request):
    if request.method == "POST":
        try:
            body = json.loads(request.body)
            chart_id = body.get("chart_id")
            action = body.get("action")
            
            if chart_id:
                global estado_graficos
                
                titulos_default = {
                    "g1": "Producción y Costos (Escenario Base)",
                    "g2": "Proyección Costo Total (S/.)",
                    "g3": "Costo Unitario Promedio (S/.)",
                    "g4": "Costo Mano de Obra (S/.)",
                    "g5": "Costo Materia Prima (S/.)"
                }

                if action == "reset":
                    estado_graficos[chart_id] = copy.deepcopy(json_general)
                    serie = estado_graficos[chart_id]
                    titulo_final = titulos_default[chart_id]
                    serie["titulo_actual"] = titulo_final
                    mensaje = "Gráfico original restaurado."
                else:
                    valor_ingresado = float(body.get("valor_porcentaje", 0))
                    tipo = body.get("tipo_variable", "")
                    factor = 1.0 + (valor_ingresado / 100.0)
                    
                    serie = estado_graficos[chart_id]
                    
                    if tipo == "produccion":
                        serie['unidades_producidas'] = [x * factor for x in json_general['unidades_producidas']]
                        serie['costo_total'] = [x * factor for x in json_general['costo_total']]
                    elif tipo == "mano_obra":
                        serie['costo_mano_obra'] = [x * factor for x in json_general['costo_mano_obra']]
                        serie['S1_MO'] = [x * factor for x in json_general['costo_mano_obra']]
                        serie['S2_MO'] = [x * factor for x in json_general['costo_mano_obra']]
                        serie['costo_total'] = [mp + mo + oh for mp, mo, oh in zip(json_general['costo_materia_prima'], serie['costo_mano_obra'], json_general['costo_overhead'])]
                        serie['S1_Tot'] = [mp + mo + oh for mp, mo, oh in zip(json_general['costo_materia_prima'], serie['S1_MO'], json_general['costo_overhead'])]
                        serie['S2_Tot'] = [mp + mo + oh for mp, mo, oh in zip(json_general['costo_materia_prima'], serie['S2_MO'], json_general['costo_overhead'])]
                    elif tipo == "materia_prima":
                        serie['costo_materia_prima'] = [x * factor for x in json_general['costo_materia_prima']]
                        serie['S3_MP'] = [x * factor for x in json_general['costo_materia_prima']]
                        serie['costo_total'] = [mp + mo + oh for mp, mo, oh in zip(serie['costo_materia_prima'], json_general['costo_mano_obra'], json_general['costo_overhead'])]
                        serie['S3_Tot'] = [mp + mo + oh for mp, mo, oh in zip(serie['S3_MP'], json_general['costo_mano_obra'], json_general['costo_overhead'])]
                    
                    serie['Base_Unit'] = [(tot / up) if up > 0 else 0 for tot, up in zip(serie['costo_total'], serie['unidades_producidas'])]
                    serie['S1_Unit'] = [(tot / up) if up > 0 else 0 for tot, up in zip(serie['S1_Tot'], json_general['S1_UP'])]
                    serie['S2_Unit'] = [(tot / up) if up > 0 else 0 for tot, up in zip(serie['S2_Tot'], json_general['S2_UP'])]
                    serie['S3_Unit'] = [(tot / up) if up > 0 else 0 for tot, up in zip(serie['S3_Tot'], json_general['unidades_producidas'])]
                    
                    signo = "+" if valor_ingresado >= 0 else ""
                    nombres_vars = {"produccion": "Producción", "mano_obra": "Mano de Obra", "materia_prima": "Materia Prima"}
                    nom = nombres_vars.get(tipo, tipo)
                    
                    titulos_base = {
                        "g1": "Producción y Costos", "g2": "Proyección Costo Total",
                        "g3": "Costo Unitario Promedio", "g4": "Costo Mano de Obra", "g5": "Costo Materia Prima"
                    }
                    
                    titulo_final = f"{titulos_base[chart_id]} (Simulación: {signo}{valor_ingresado}% {nom})"
                    serie["titulo_actual"] = titulo_final
                    mensaje = f"Simulación matemática aplicada: {signo}{valor_ingresado}%"

                generador = globals()[f"generar_{chart_id}"]
                html_nuevo = generador(serie, titulo_final)
                return JsonResponse({"error": False, "message": mensaje, "update_charts": {chart_id: html_nuevo}})
        except Exception as e:
            traceback.print_exc()
            return JsonResponse({"error": True, "message": f"Fallo interno: {str(e)}"})

# =========================================================
# ─── API PARA CHAT GENERAL DE N8N (CON ESTADO EN VIVO) ───
# =========================================================
@csrf_exempt
def api_chat(request):
    if request.method == "POST":
        try:
            body = json.loads(request.body)
            mensaje_usuario = body.get("input_usuario", "")

            # NUEVO: Empaquetamos la información en vivo para que la IA no se quede en el pasado
            paquete_ia = {
                "resumen_general_original": contexto_ia["resumen_ejecutivo"],
                # Al enviarle 'estado_graficos', la IA verá las listas exactas con el +50% aplicado
                "graficos_en_vivo": estado_graficos 
            }

            payload = {
                "input_usuario": mensaje_usuario,
                "modelo": paquete_ia
            }

            r = req.post(
                N8N_URL, 
                headers={"Content-Type": "application/json", "X-N8N-TOKEN": N8N_TOKEN}, 
                json=payload, 
                timeout=90
            )
            
            return JsonResponse(r.json())
        except Exception as e:
            return JsonResponse({"message": f"Error al conectar con el cerebro de IA: {str(e)}"})