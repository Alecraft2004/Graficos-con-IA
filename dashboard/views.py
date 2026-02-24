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

N8N_URL = "https://infinitodhd.app.n8n.cloud/webhook/api/whatif"
N8N_TOKEN = "InfinitoDHD_whatif_XXXXX" 

# ─── DATOS BASE (Simulando lo que tenías en Colab) ───
datos_mock = {
    'mes': [1, 2, 3],
    'nombre_mes': ['Enero', 'Febrero', 'Marzo'],
    'costo_total': [100000, 83000, 64000],
    'unidades_producidas': [12000, 9200, 7500],
    'costo_materia_prima': [50000, 40000, 32000],
    'costo_mano_obra': [30000, 23000, 19000],
    'costo_overhead': [20000, 20000, 13000],
    'nombre_planta': ['Planta A', 'Planta B', 'Planta C'],
    'nombre_producto': ['Prod X', 'Prod Y', 'Prod Z']
}
df_full = pd.DataFrame(datos_mock)
df_full.fillna(0, inplace=True)

df_mes = df_full.groupby(["mes", "nombre_mes"]).agg({
    "costo_total": "sum", "unidades_producidas": "sum",
    "costo_materia_prima": "sum", "costo_mano_obra": "sum", "costo_overhead": "sum"
}).reset_index().sort_values("mes")

df_sim = df_mes.copy()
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

json_general = df_sim.to_dict(orient="list")
estado_graficos = {
    "g1": copy.deepcopy(json_general), "g2": copy.deepcopy(json_general),
    "g3": copy.deepcopy(json_general), "g4": copy.deepcopy(json_general), "g5": copy.deepcopy(json_general)
}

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

def generar_g1(serie):
    g = make_subplots(specs=[[{"secondary_y": True}]])
    g.add_trace(go.Bar(x=serie['nombre_mes'], y=serie['unidades_producidas'], name='Unidades Prod.', marker_color=color_barras, width=0.3), secondary_y=False)
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_total'], mode='lines+markers', name='Costo Total', line=dict(color=color_s1, width=3), marker=dict(size=8)), secondary_y=True)
    g = estilo_referencia(g, "Producción y Costos (Escenario Base)")
    g.update_yaxes(showgrid=True, gridcolor='#d0d0d0', linecolor='black', secondary_y=False)
    g.update_yaxes(showgrid=False, linecolor='black', secondary_y=True)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g2(serie):
    g = go.Figure()
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_total'], mode='lines+markers', name='Base', line=dict(color=color_base, width=2.5), marker=dict(size=6)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S1_Tot'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S2_Tot'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S3_Tot'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2), marker=dict(size=5)))
    g = estilo_referencia(g, "Proyección Costo Total (S/.)")
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g3(serie):
    g = go.Figure()
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['Base_Unit'], mode='lines+markers', name='Base', line=dict(color=color_base, width=2.5), marker=dict(size=6)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S1_Unit'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S2_Unit'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S3_Unit'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2), marker=dict(size=5)))
    g = estilo_referencia(g, "Costo Unitario Promedio (S/.)")
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g4(serie):
    g = go.Figure()
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_mano_obra'], mode='lines+markers', name='Base', line=dict(color=color_base, width=2.5), marker=dict(size=6)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S1_MO'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S2_MO'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_mano_obra'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2, dash='dash'), marker=dict(size=5)))
    g = estilo_referencia(g, "Costo Mano de Obra (S/.)")
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

def generar_g5(serie):
    g = go.Figure()
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_materia_prima'], mode='lines+markers', name='Base', line=dict(color=color_base, width=2.5), marker=dict(size=6)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_materia_prima'], mode='lines+markers', name='Aum. Personal', line=dict(color=color_s1, width=2, dash='dash'), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['costo_materia_prima'], mode='lines+markers', name='Red. Personal', line=dict(color=color_s2, width=2, dash='dash'), marker=dict(size=5)))
    g.add_trace(go.Scatter(x=serie['nombre_mes'], y=serie['S3_MP'], mode='lines+markers', name='Inflación Mat.Prima', line=dict(color=color_s3, width=2), marker=dict(size=5)))
    g = estilo_referencia(g, "Costo Materia Prima (S/.)")
    g.update_layout(showlegend=False)
    return g.to_html(full_html=False, include_plotlyjs=False, config=config_pl, default_height="420px", default_width="100%")

# ─── VISTA PRINCIPAL (PÁGINA WEB) ───
def index(request):
    ct = float(df_full["costo_total"].sum())
    up = float(df_full["unidades_producidas"].sum())
    cu = ct / up if up > 0 else 0
    mp = float(df_full["costo_materia_prima"].sum())
    mo = float(df_full["costo_mano_obra"].sum())
    
    # Generar tabla
    tabla_rows = ""
    for _, row in df_full.iterrows():
        tabla_rows += f"<tr><td>{row.get('nombre_planta','-')}</td><td>{row.get('nombre_producto','-')}</td><td>{row.get('nombre_mes','-')}</td><td>{row.get('unidades_producidas',0):,.0f}</td><td>${row.get('costo_materia_prima',0):,.0f}</td><td>${row.get('costo_mano_obra',0):,.0f}</td><td>${row.get('costo_overhead',0):,.0f}</td><td><strong>${row.get('costo_total',0):,.0f}</strong></td></tr>"

    context = {
        'ct': f"{ct:,.0f}", 'up': f"{up:,.0f}", 'cu': f"{cu:,.2f}",
        'mp': f"{mp:,.0f}", 'mo': f"{mo:,.0f}",
        'html_g1': generar_g1(estado_graficos["g1"]),
        'html_g2': generar_g2(estado_graficos["g2"]),
        'html_g3': generar_g3(estado_graficos["g3"]),
        'html_g4': generar_g4(estado_graficos["g4"]),
        'html_g5': generar_g5(estado_graficos["g5"]),
        'tabla_rows': tabla_rows
    }
    return render(request, 'dashboard/index.html', context)

# ─── API PARA LOS BOTONES NUMÉRICOS ───
@csrf_exempt
def api_simulate(request):
    if request.method == "POST":
        try:
            body = json.loads(request.body)
            chart_id = body.get("chart_id")
            action = body.get("action")
            
            if chart_id:
                global estado_graficos
                if action == "reset":
                    estado_graficos[chart_id] = copy.deepcopy(json_general)
                    serie = estado_graficos[chart_id]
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
                    mensaje = f"Simulación matemática aplicada: {signo}{valor_ingresado}%"

                generador = globals()[f"generar_{chart_id}"]
                html_nuevo = generador(serie)
                return JsonResponse({"error": False, "message": mensaje, "update_charts": {chart_id: html_nuevo}})
        except Exception as e:
            traceback.print_exc()
            return JsonResponse({"error": True, "message": f"Fallo interno: {str(e)}"})

# ─── API PARA CHAT GENERAL DE N8N ───
@csrf_exempt
def api_chat(request):
    if request.method == "POST":
        try:
            body = json.loads(request.body)
            payload = {"modelo": json_general, "input_usuario": body.get("input_usuario", "")}
            r = req.post(N8N_URL, headers={"Content-Type": "application/json", "X-N8N-TOKEN": N8N_TOKEN}, json=payload, timeout=90)
            return JsonResponse(r.json())
        except Exception as e:
            return JsonResponse({"message": "Error de conexión con n8n: " + str(e)})