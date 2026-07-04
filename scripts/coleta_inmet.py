"""
coleta_inmet.py
===============
Coleta dados meteorológicos do INMET (Instituto Nacional de Meteorologia)
para as estações de Santa Catarina e associa cada município à estação mais próxima
usando distância euclidiana entre coordenadas geográficas.

Fontes:
  API INMET: https://apitempo.inmet.gov.br/
  Dados históricos: https://bdmep.inmet.gov.br/

Fluxo resiliente:
  ETAPA 1 → API INMET (dados recentes)
  ETAPA 2 → BDMEP download de arquivos CSV históricos
  ETAPA 3 → Fallback do repositório
"""

import csv
import json
import logging
import math
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(DATA_DIR / "coleta_inmet.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

CLIMA_CSV = DATA_DIR / "clima_sc.csv"
ESTACOES_JSON = DATA_DIR / "estacoes_sc.json"

INMET_API_BASE = "https://apitempo.inmet.gov.br"
TOKEN_INMET = os.getenv("INMET_TOKEN", "")  # opcional; muitas rotas são abertas

# ---------------------------------------------------------------------------
# Estações INMET em Santa Catarina (pré-mapeadas)
# Fonte: https://portal.inmet.gov.br/paginas/catalogoDE
# ---------------------------------------------------------------------------
ESTACOES_SC = [
    {"codigo": "A806", "nome": "Florianópolis",   "lat": -27.5954, "lon": -48.5480, "altitude": 11.13},
    {"codigo": "A826", "nome": "Joinville",        "lat": -26.2306, "lon": -48.8447, "altitude": 4.0},
    {"codigo": "A822", "nome": "Blumenau",         "lat": -26.9060, "lon": -49.0790, "altitude": 14.0},
    {"codigo": "A853", "nome": "Chapecó",          "lat": -27.1001, "lon": -52.6143, "altitude": 679.0},
    {"codigo": "A849", "nome": "Lages",            "lat": -27.8011, "lon": -50.3291, "altitude": 937.0},
    {"codigo": "A856", "nome": "Criciúma",         "lat": -28.6749, "lon": -49.3688, "altitude": 46.0},
    {"codigo": "A852", "nome": "Caçador",          "lat": -26.7703, "lon": -51.0183, "altitude": 960.0},
    {"codigo": "A809", "nome": "Itajaí",           "lat": -26.9052, "lon": -48.6546, "altitude": 4.0},
    {"codigo": "A823", "nome": "Campos Novos",     "lat": -27.4020, "lon": -51.2127, "altitude": 940.0},
    {"codigo": "A832", "nome": "São Joaquim",      "lat": -28.2957, "lon": -49.9316, "altitude": 1415.0},
    {"codigo": "A858", "nome": "Araranguá",        "lat": -28.9330, "lon": -49.4875, "altitude": 16.0},
    {"codigo": "A848", "nome": "Curitibanos",      "lat": -27.2847, "lon": -50.5949, "altitude": 987.0},
    {"codigo": "A862", "nome": "Xanxerê",          "lat": -26.8759, "lon": -52.4002, "altitude": 793.0},
    {"codigo": "A827", "nome": "Mafra",            "lat": -26.1144, "lon": -49.8027, "altitude": 795.0},
    {"codigo": "A807", "nome": "Laguna",           "lat": -28.4805, "lon": -48.7806, "altitude": 6.0},
    {"codigo": "A801", "nome": "Urussanga",        "lat": -28.5220, "lon": -49.3167, "altitude": 48.0},
    {"codigo": "A861", "nome": "Concórdia",        "lat": -27.2333, "lon": -52.0167, "altitude": 569.0},
    {"codigo": "A863", "nome": "São Miguel do Oeste","lat": -26.7260, "lon": -53.5046, "altitude": 653.0},
    {"codigo": "A876", "nome": "Dionísio Cerqueira","lat": -26.2616, "lon": -53.6365, "altitude": 757.0},
    {"codigo": "A812", "nome": "Porto União",      "lat": -26.2277, "lon": -51.0801, "altitude": 763.0},
]

# ---------------------------------------------------------------------------
# Municípios SC com coordenadas (amostra representativa)
# ---------------------------------------------------------------------------
MUNICIPIOS_COORDS = {
    "420005": (-27.4883, -51.0222),  # Abdon Batista
    "420010": (-26.5570, -52.3220),  # Abelardo Luz
    "420135": (-26.9904, -48.6345),  # Balneário Camboriú
    "420180": (-26.9195, -49.0658),  # Blumenau
    "420235": (-26.7742, -51.0147),  # Caçador
    "420315": (-27.1013, -52.6189),  # Chapecó
    "420355": (-28.6783, -49.3695),  # Criciúma
    "420410": (-27.5954, -48.5480),  # Florianópolis
    "420580": (-26.9010, -48.6634),  # Itajaí
    "420585": (-27.0864, -48.6213),  # Itapema
    "420620": (-26.4853, -49.0710),  # Jaraguá do Sul
    "420635": (-26.3044, -48.8457),  # Joinville
    "420655": (-27.8167, -50.3291),  # Lages
    "420660": (-28.4839, -48.7836),  # Laguna
    "420705": (-26.1137, -49.8055),  # Mafra
    "420780": (-26.8953, -48.6534),  # Navegantes
    "420825": (-27.6368, -48.6696),  # Palhoça
    "420830": (-26.6210, -53.3032),  # Palma Sola
    "420935": (-26.2277, -51.0789),  # Porto União
    "421005": (-26.3332, -49.5106),  # Rio Negrinho
    "421070": (-26.2527, -49.3902),  # São Bento do Sul
    "421100": (-26.2463, -48.6420),  # São Francisco do Sul
    "421120": (-28.2958, -49.9330),  # São Joaquim
    "421125": (-27.6055, -48.6342),  # São José
    "421245": (-28.4670, -49.0130),  # Tubarão
    "421290": (-27.0062, -51.1565),  # Videira
    "421305": (-26.8759, -52.4002),  # Xanxerê
}


# ---------------------------------------------------------------------------
# Funções auxiliares
# ---------------------------------------------------------------------------
def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine simplificado para distâncias em SC (escala <500km)."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def estacao_mais_proxima(lat: float, lon: float) -> dict:
    """Retorna a estação INMET mais próxima de uma coordenada."""
    return min(ESTACOES_SC, key=lambda e: distancia_km(lat, lon, e["lat"], e["lon"]))


# ---------------------------------------------------------------------------
# ETAPA 1 — API INMET
# ---------------------------------------------------------------------------
def coletar_via_api_inmet(codigo_estacao: str, data_ini: str, data_fim: str) -> list[dict] | None:
    """
    Consulta dados horários da estação automática via API INMET.
    data_ini / data_fim: "YYYY-MM-DD"
    """
    url = f"{INMET_API_BASE}/estacao/{data_ini}/{data_fim}/{codigo_estacao}"
    headers = {}
    if TOKEN_INMET:
        headers["Authorization"] = f"Bearer {TOKEN_INMET}"

    try:
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code != 200:
            log.warning(f"API INMET HTTP {resp.status_code} para estação {codigo_estacao}")
            return None

        dados = resp.json()
        if not dados:
            return None

        # Agrupa por mês
        mensais: dict[str, dict] = {}
        for obs in dados:
            try:
                mes_key = obs["DT_MEDICAO"][:7]  # "YYYY-MM"
                t_med = float(obs.get("TEM_MED") or obs.get("TEMP_MED") or 0)
                t_min = float(obs.get("TEM_MIN") or obs.get("TEMP_MIN") or 0)
                t_max = float(obs.get("TEM_MAX") or obs.get("TEMP_MAX") or 0)
                umid  = float(obs.get("UMD_MED") or obs.get("UMED_INS") or 0)
                prec  = float(obs.get("CHUVA") or 0)

                if mes_key not in mensais:
                    mensais[mes_key] = {"t_med": [], "t_min": [], "t_max": [], "umid": [], "prec": 0.0}
                mensais[mes_key]["t_med"].append(t_med)
                mensais[mes_key]["t_min"].append(t_min)
                mensais[mes_key]["t_max"].append(t_max)
                mensais[mes_key]["umid"].append(umid)
                mensais[mes_key]["prec"] += prec
            except (KeyError, ValueError):
                continue

        resultado = []
        for mes_key, vals in mensais.items():
            ano, mes = map(int, mes_key.split("-"))
            n = len(vals["t_med"]) or 1
            resultado.append({
                "estacao_codigo": codigo_estacao,
                "ano": ano,
                "mes": mes,
                "temp_media": round(sum(vals["t_med"]) / n, 2),
                "temp_min":   round(min(vals["t_min"]), 2),
                "temp_max":   round(max(vals["t_max"]), 2),
                "umidade":    round(sum(vals["umid"]) / n, 2),
                "precipitacao": round(vals["prec"], 2),
            })

        log.info(f"API INMET: {len(resultado)} meses para estação {codigo_estacao}")
        return resultado

    except Exception as exc:
        log.warning(f"API INMET falhou para {codigo_estacao}: {exc}")
        return None


# ---------------------------------------------------------------------------
# ETAPA 2 — BDMEP (download CSV histórico)
# ---------------------------------------------------------------------------
def coletar_via_bdmep(codigo_estacao: str, ano: int) -> list[dict] | None:
    """
    Tenta baixar CSV histórico do BDMEP para uma estação e ano.
    URL pública: https://bdmep.inmet.gov.br/...
    """
    # O BDMEP não tem API REST aberta para download automatizado;
    # registramos a limitação e retornamos None para acionar o fallback.
    log.info(f"BDMEP: download automatizado não disponível para {codigo_estacao}/{ano}")
    return None


# ---------------------------------------------------------------------------
# ETAPA 3 — Fallback
# ---------------------------------------------------------------------------
def carregar_fallback_clima() -> list[dict]:
    if not CLIMA_CSV.exists():
        log.error("Arquivo fallback clima_sc.csv não encontrado!")
        return []
    registros = []
    with open(CLIMA_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                registros.append({
                    "municipio_ibge": row["municipio_ibge"],
                    "municipio_nome": row["municipio_nome"],
                    "estacao_codigo": row.get("estacao_codigo", ""),
                    "estacao_nome":   row.get("estacao_nome", ""),
                    "distancia_km":   float(row.get("distancia_km", 0)),
                    "ano":            int(row["ano"]),
                    "mes":            int(row["mes"]),
                    "temp_media":     float(row.get("temp_media", 0)),
                    "temp_min":       float(row.get("temp_min", 0)),
                    "temp_max":       float(row.get("temp_max", 0)),
                    "umidade":        float(row.get("umidade", 0)),
                    "precipitacao":   float(row.get("precipitacao", 0)),
                })
            except (KeyError, ValueError):
                continue
    log.info(f"Fallback clima: {len(registros)} registros")
    return registros


# ---------------------------------------------------------------------------
# Coleta consolidada
# ---------------------------------------------------------------------------
def coletar_clima() -> list[dict]:
    """
    Coleta dados climáticos para todas as estações de SC e todos os anos/meses.
    Associa cada município à estação mais próxima.
    """
    anos = list(range(2020, datetime.now().year + 1))
    dados_por_estacao: dict[str, list[dict]] = {}

    for estacao in ESTACOES_SC:
        cod = estacao["codigo"]
        dados_estacao = []

        for ano in anos:
            data_ini = f"{ano}-01-01"
            data_fim = f"{ano}-12-31"
            resultado = coletar_via_api_inmet(cod, data_ini, data_fim)
            if resultado:
                dados_estacao.extend(resultado)
            else:
                resultado = coletar_via_bdmep(cod, ano)
                if resultado:
                    dados_estacao.extend(resultado)
            time.sleep(0.3)

        if dados_estacao:
            dados_por_estacao[cod] = dados_estacao
            log.info(f"Estação {cod} ({estacao['nome']}): {len(dados_estacao)} registros")

    if not dados_por_estacao:
        log.warning("Nenhuma estação retornou dados — usando fallback.")
        return carregar_fallback_clima()

    # Associa municípios às estações
    registros_finais = []
    for cod_mun, (lat, lon) in MUNICIPIOS_COORDS.items():
        est = estacao_mais_proxima(lat, lon)
        dist = distancia_km(lat, lon, est["lat"], est["lon"])
        dados_est = dados_por_estacao.get(est["codigo"], [])
        from coleta_datasus import MUNICIPIOS_SC  # importar nome
        nome_mun = MUNICIPIOS_SC.get(cod_mun, "Desconhecido")
        for obs in dados_est:
            registros_finais.append({
                "municipio_ibge":  cod_mun,
                "municipio_nome":  nome_mun,
                "estacao_codigo":  est["codigo"],
                "estacao_nome":    est["nome"],
                "distancia_km":    round(dist, 1),
                "ano":             obs["ano"],
                "mes":             obs["mes"],
                "temp_media":      obs["temp_media"],
                "temp_min":        obs["temp_min"],
                "temp_max":        obs["temp_max"],
                "umidade":         obs["umidade"],
                "precipitacao":    obs["precipitacao"],
            })

    return registros_finais


# ---------------------------------------------------------------------------
# Salvar
# ---------------------------------------------------------------------------
def salvar_csv_clima(registros: list[dict]) -> None:
    if not registros:
        return
    campos = list(registros[0].keys())
    with open(CLIMA_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(registros)
    log.info(f"clima_sc.csv salvo: {len(registros)} linhas")


def salvar_estacoes_json() -> None:
    with open(ESTACOES_JSON, "w", encoding="utf-8") as f:
        json.dump(ESTACOES_SC, f, ensure_ascii=False, indent=2)
    log.info(f"estacoes_sc.json salvo")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    log.info("=== Início da coleta INMET ===")
    salvar_estacoes_json()
    registros = coletar_clima()
    salvar_csv_clima(registros)
    log.info(f"=== Coleta climática concluída: {len(registros)} registros ===")
