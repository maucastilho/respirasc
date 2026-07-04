"""
coleta_datasus.py
=================
Coleta dados de internações hospitalares por doenças respiratórias (CID-10 J00–J99)
do Sistema de Informações Hospitalares do SUS (SIH-SUS) para Santa Catarina.

Fluxo resiliente:
  ETAPA 1 → Tenta API TabNet/DATASUS
  ETAPA 2 → Tenta download de arquivos DBC públicos + conversão via pysus
  ETAPA 3 → Utiliza dataset fallback já presente no repositório
"""

import os
import json
import csv
import logging
import requests
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuração de logging
# ---------------------------------------------------------------------------
LOG_DIR = Path(__file__).parent.parent / "data"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "coleta_datasus.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
ESTADO = "SC"
CID_RESPIRATORIO = "J"          # CID-10 J00–J99
ANOS = list(range(2020, datetime.now().year + 1))
DATA_DIR = Path(__file__).parent.parent / "data"
FALLBACK_CSV = DATA_DIR / "internacoes_sc.csv"

# URL base para consulta TabNet via POST (scraping estruturado)
TABNET_URL = "http://tabnet.datasus.gov.br/cgi/tabcgi.exe?sih/cnv/qisc.def"

# Mapeamento IBGE → nome município (amostra; completado pelo JSON de municípios)
MUNICIPIOS_SC = {
    "420005": "Abdon Batista",
    "420010": "Abelardo Luz",
    "420020": "Agrolândia",
    "420025": "Agronômica",
    "420030": "Água Doce",
    "420040": "Águas de Chapecó",
    "420045": "Águas Frias",
    "420050": "Águas Mornas",
    "420060": "Alfredo Wagner",
    "420065": "Alto Bela Vista",
    "420070": "Anchieta",
    "420075": "Angelina",
    "420080": "Anita Garibaldi",
    "420085": "Anitápolis",
    "420090": "Antônio Carlos",
    "420095": "Apiúna",
    "420097": "Arabutã",
    "420100": "Araquari",
    "420105": "Araranguá",
    "420110": "Armazém",
    "420115": "Arroio Trinta",
    "420117": "Arvoredo",
    "420120": "Ascurra",
    "420125": "Atalanta",
    "420130": "Aurora",
    "420132": "Balneário Arroio do Silva",
    "420135": "Balneário Camboriú",
    "420140": "Balneário Gaivota",
    "420145": "Bandeirante",
    "420150": "Barra Bonita",
    "420155": "Barra Velha",
    "420160": "Bela Vista do Toldo",
    "420165": "Belmonte",
    "420170": "Benedito Novo",
    "420175": "Biguaçu",
    "420180": "Blumenau",
    "420185": "Bocaina do Sul",
    "420190": "Bom Jardim da Serra",
    "420195": "Bom Jesus",
    "420200": "Bom Jesus do Oeste",
    "420205": "Bom Retiro",
    "420207": "Bombinhas",
    "420210": "Botuverá",
    "420215": "Braço do Norte",
    "420220": "Braço do Trombudo",
    "420225": "Brunópolis",
    "420230": "Brusque",
    "420235": "Caçador",
    "420240": "Caibi",
    "420245": "Calmon",
    "420250": "Camboriú",
    "420255": "Campo Alegre",
    "420260": "Campo Belo do Sul",
    "420265": "Campo Erê",
    "420270": "Campos Novos",
    "420275": "Canelinha",
    "420280": "Canoinhas",
    "420285": "Capinzal",
    "420290": "Capivari de Baixo",
    "420295": "Catanduvas",
    "420300": "Caxambu do Sul",
    "420305": "Celso Ramos",
    "420308": "Cerro Negro",
    "420310": "Chapadão do Lageado",
    "420315": "Chapecó",
    "420320": "Cocal do Sul",
    "420325": "Concórdia",
    "420330": "Cordilheira Alta",
    "420335": "Coronel Freitas",
    "420340": "Coronel Martins",
    "420345": "Corupá",
    "420350": "Correia Pinto",
    "420355": "Criciúma",
    "420360": "Cunha Porã",
    "420365": "Cunhataí",
    "420370": "Curitibanos",
    "420375": "Descanso",
    "420380": "Dionísio Cerqueira",
    "420385": "Dona Emma",
    "420390": "Doutor Pedrinho",
    "420395": "Entre Rios",
    "420398": "Ermo",
    "420400": "Erval Velho",
    "420405": "Faxinal dos Guedes",
    "420407": "Flor do Sertão",
    "420410": "Florianópolis",
    "420415": "Formosa do Sul",
    "420420": "Forquilhinha",
    "420425": "Fraiburgo",
    "420427": "Frei Rogério",
    "420430": "Galvão",
    "420435": "Garopaba",
    "420440": "Garuva",
    "420445": "Gaspar",
    "420450": "Governador Celso Ramos",
    "420455": "Grão Pará",
    "420460": "Gravatal",
    "420465": "Guabiruba",
    "420470": "Guaraciaba",
    "420475": "Guaramirim",
    "420480": "Guarujá do Sul",
    "420482": "Guatambú",
    "420485": "Herval d'Oeste",
    "420490": "Ibiam",
    "420495": "Ibicaré",
    "420500": "Ibirama",
    "420505": "Içara",
    "420510": "Ilhota",
    "420515": "Imaruí",
    "420520": "Imbituba",
    "420525": "Imbuia",
    "420530": "Indaial",
    "420535": "Iomerê",
    "420540": "Ipira",
    "420545": "Iporã do Oeste",
    "420550": "Ipuaçu",
    "420555": "Ipumirim",
    "420557": "Iraceminha",
    "420560": "Irani",
    "420562": "Irati",
    "420565": "Irineópolis",
    "420570": "Itá",
    "420575": "Itaiópolis",
    "420580": "Itajaí",
    "420585": "Itapema",
    "420590": "Itapiranga",
    "420595": "Itapoá",
    "420600": "Ituporanga",
    "420605": "Jaborá",
    "420610": "Jacinto Machado",
    "420615": "Jaguaruna",
    "420620": "Jaraguá do Sul",
    "420625": "Jardinópolis",
    "420630": "Joaçaba",
    "420635": "Joinville",
    "420640": "José Boiteux",
    "420645": "Jupiá",
    "420650": "Lacerdópolis",
    "420655": "Lages",
    "420660": "Laguna",
    "420665": "Lajeado Grande",
    "420670": "Laurentino",
    "420675": "Lauro Müller",
    "420680": "Lebon Régis",
    "420685": "Leoberto Leal",
    "420687": "Lindóia do Sul",
    "420690": "Lontras",
    "420695": "Luiz Alves",
    "420697": "Luzerna",
    "420700": "Macieira",
    "420705": "Mafra",
    "420710": "Major Gercino",
    "420715": "Major Vieira",
    "420720": "Maracajá",
    "420725": "Maravilha",
    "420730": "Marema",
    "420735": "Massaranduba",
    "420740": "Matos Costa",
    "420745": "Meleiro",
    "420747": "Mirim Doce",
    "420750": "Modelo",
    "420755": "Mondaí",
    "420760": "Monte Carlo",
    "420765": "Monte Castelo",
    "420770": "Morro da Fumaça",
    "420775": "Morro Grande",
    "420780": "Navegantes",
    "420785": "Nova Erechim",
    "420788": "Nova Itaberaba",
    "420790": "Nova Trento",
    "420795": "Nova Veneza",
    "420797": "Novo Horizonte",
    "420800": "Orleans",
    "420802": "Otacílio Costa",
    "420805": "Ouro",
    "420810": "Ouro Verde",
    "420815": "Paial",
    "420820": "Painel",
    "420825": "Palhoça",
    "420830": "Palma Sola",
    "420835": "Palmeira",
    "420840": "Palmitos",
    "420845": "Papanduva",
    "420855": "Passo de Torres",
    "420860": "Passos Maia",
    "420865": "Paulo Lopes",
    "420870": "Pedras Grandes",
    "420875": "Penha",
    "420880": "Peritiba",
    "420885": "Petrolândia",
    "420890": "Pinhalzinho",
    "420895": "Pinheiro Preto",
    "420900": "Piratuba",
    "420905": "Planalto Alegre",
    "420910": "Pomerode",
    "420915": "Ponte Alta",
    "420920": "Ponte Alta do Norte",
    "420925": "Ponte Serrada",
    "420930": "Porto Belo",
    "420935": "Porto União",
    "420940": "Pouso Redondo",
    "420945": "Praia Grande",
    "420950": "Presidente Castello Branco",
    "420955": "Presidente Getúlio",
    "420960": "Presidente Nereu",
    "420962": "Princesa",
    "420965": "Quilombo",
    "420970": "Rancho Queimado",
    "420975": "Rio das Antas",
    "420980": "Rio do Campo",
    "420985": "Rio do Oeste",
    "420990": "Rio do Sul",
    "420995": "Rio dos Cedros",
    "421000": "Rio Fortuna",
    "421005": "Rio Negrinho",
    "421007": "Rio Rufino",
    "421010": "Riqueza",
    "421015": "Rodeio",
    "421020": "Romelândia",
    "421025": "Salete",
    "421027": "Saltinho",
    "421030": "Salto Veloso",
    "421032": "Sangão",
    "421035": "Santa Cecília",
    "421040": "Santa Helena",
    "421045": "Santa Rosa de Lima",
    "421050": "Santa Rosa do Sul",
    "421053": "Santa Terezinha",
    "421055": "Santa Terezinha do Progresso",
    "421060": "Santiago do Sul",
    "421065": "Santo Amaro da Imperatriz",
    "421070": "São Bento do Sul",
    "421075": "São Bernardino",
    "421080": "São Bonifácio",
    "421085": "São Carlos",
    "421090": "São Cristóvão do Sul",
    "421095": "São Domingos",
    "421100": "São Francisco do Sul",
    "421105": "São João Batista",
    "421107": "São João do Itaperiú",
    "421110": "São João do Oeste",
    "421115": "São João do Sul",
    "421120": "São Joaquim",
    "421125": "São José",
    "421130": "São José do Cedro",
    "421135": "São José do Cerrito",
    "421140": "São Lourenço do Oeste",
    "421145": "São Ludgero",
    "421150": "São Martinho",
    "421155": "São Miguel da Boa Vista",
    "421157": "São Miguel do Oeste",
    "421160": "São Pedro de Alcântara",
    "421165": "Saudades",
    "421170": "Schroeder",
    "421175": "Seara",
    "421177": "Serra Alta",
    "421180": "Siderópolis",
    "421185": "Sombrio",
    "421187": "Sul Brasil",
    "421190": "Taió",
    "421195": "Tangará",
    "421197": "Tigrinhos",
    "421200": "Tijucas",
    "421205": "Timbé do Sul",
    "421210": "Timbó",
    "421215": "Timbó Grande",
    "421220": "Três Barras",
    "421225": "Treviso",
    "421230": "Treze de Maio",
    "421235": "Treze Tílias",
    "421240": "Trombudo Central",
    "421245": "Tubarão",
    "421250": "Tunápolis",
    "421255": "Turvo",
    "421260": "União do Oeste",
    "421265": "Urubici",
    "421267": "Urupema",
    "421270": "Urussanga",
    "421275": "Vargeão",
    "421280": "Vargem",
    "421283": "Vargem Bonita",
    "421285": "Vidal Ramos",
    "421290": "Videira",
    "421295": "Vitor Meireles",
    "421300": "Witmarsum",
    "421305": "Xanxerê",
    "421310": "Xavantina",
    "421315": "Xaxim",
    "421320": "Zortéa",
}


# ---------------------------------------------------------------------------
# ETAPA 1 — Coleta via TabNet DATASUS
# ---------------------------------------------------------------------------
def coletar_via_tabnet(ano: int, mes: int) -> list[dict] | None:
    """
    Tenta realizar consulta ao TabNet DATASUS via POST.
    Retorna lista de dicts {municipio_ibge, municipio_nome, ano, mes, internacoes}
    ou None em caso de falha.
    """
    try:
        # Parâmetros de consulta ao TabNet (SIH/SC, CID J, agrupado por município/mês)
        params = {
            "Linha": "Município",
            "Coluna": "Mês",
            "Incremento": "Internações",
            "Pesqmes1": "Capítulo CID-10",
            "SMarca1": f"J",
            "Pesqmes2": "Ano proc.",
            "SMarca2": str(ano),
            "pesqmes3": "UF da internação",
            "SMarca3": "42",  # código SC
            "formato": "prn",
            "mostre": "Mostra",
        }
        resp = requests.post(TABNET_URL, data=params, timeout=30)
        if resp.status_code != 200:
            log.warning(f"TabNet retornou HTTP {resp.status_code} para {ano}/{mes:02d}")
            return None

        # Parse do texto PRN retornado
        linhas = resp.text.splitlines()
        registros = []
        for linha in linhas:
            partes = linha.split(";")
            if len(partes) < 3:
                continue
            cod_mun = partes[0].strip()
            if cod_mun not in MUNICIPIOS_SC:
                continue
            try:
                internacoes = int(partes[mes].strip().replace(".", ""))
            except (ValueError, IndexError):
                continue
            registros.append({
                "municipio_ibge": cod_mun,
                "municipio_nome": MUNICIPIOS_SC[cod_mun],
                "ano": ano,
                "mes": mes,
                "internacoes": internacoes,
            })
        log.info(f"TabNet: {len(registros)} registros para {ano}/{mes:02d}")
        return registros if registros else None

    except Exception as exc:
        log.warning(f"TabNet falhou para {ano}/{mes:02d}: {exc}")
        return None


# ---------------------------------------------------------------------------
# ETAPA 2 — Download de arquivos DBC públicos
# ---------------------------------------------------------------------------
def coletar_via_ftp_datasus(ano: int) -> list[dict] | None:
    """
    Tenta baixar arquivo RD (SIH reduzido) do FTP público do DATASUS.
    Requer pysus instalado (pip install pysus).
    """
    try:
        from pysus.online_data.SIH import download
        import pandas as pd

        log.info(f"Baixando SIH via pysus para SC {ano}...")
        # download retorna DataFrame com todas as AIH do estado/ano
        df = download(state="SC", year=ano, month=list(range(1, 13)), group="RD")
        if df is None or df.empty:
            return None

        # Filtrar CID J
        df = df[df["DIAG_PRINC"].str.startswith("J", na=False)]
        df["mes"] = pd.to_datetime(df["DT_INTER"], format="%Y%m%d").dt.month
        df["municipio_ibge"] = df["MUNIC_RES"].astype(str)
        df["ano"] = ano

        agg = (
            df.groupby(["municipio_ibge", "ano", "mes"])
            .size()
            .reset_index(name="internacoes")
        )

        registros = []
        for _, row in agg.iterrows():
            cod = row["municipio_ibge"]
            registros.append({
                "municipio_ibge": cod,
                "municipio_nome": MUNICIPIOS_SC.get(cod, "Desconhecido"),
                "ano": int(row["ano"]),
                "mes": int(row["mes"]),
                "internacoes": int(row["internacoes"]),
            })

        log.info(f"pysus: {len(registros)} registros para {ano}")
        return registros if registros else None

    except ImportError:
        log.warning("pysus não instalado — ETAPA 2 indisponível")
        return None
    except Exception as exc:
        log.warning(f"pysus falhou para {ano}: {exc}")
        return None


# ---------------------------------------------------------------------------
# ETAPA 3 — Fallback: dataset existente no repositório
# ---------------------------------------------------------------------------
def carregar_fallback() -> list[dict]:
    """Carrega CSV de fallback já presente no repositório."""
    if not FALLBACK_CSV.exists():
        log.error("Arquivo fallback internacoes_sc.csv não encontrado!")
        return []

    registros = []
    with open(FALLBACK_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            registros.append({
                "municipio_ibge": row.get("municipio_ibge", ""),
                "municipio_nome": row.get("municipio_nome", ""),
                "ano": int(row.get("ano", 0)),
                "mes": int(row.get("mes", 0)),
                "internacoes": int(row.get("internacoes", 0)),
            })

    log.info(f"Fallback carregado: {len(registros)} registros de {FALLBACK_CSV}")
    return registros


# ---------------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------------
def coletar_internacoes() -> list[dict]:
    """
    Executa o fluxo de coleta resiliente.
    Retorna lista consolidada de registros de internações.
    """
    todos = []

    for ano in ANOS:
        # Tenta pysus (mais confiável que scraping TabNet)
        resultado = coletar_via_ftp_datasus(ano)
        if resultado:
            todos.extend(resultado)
            continue

        # Tenta TabNet mês a mês
        for mes in range(1, 13):
            resultado = coletar_via_tabnet(ano, mes)
            if resultado:
                todos.extend(resultado)
                time.sleep(0.5)  # cortesia ao servidor público

    if not todos:
        log.warning("Todas as etapas de coleta falharam — usando fallback.")
        todos = carregar_fallback()

    return todos


# ---------------------------------------------------------------------------
# Salvar resultados
# ---------------------------------------------------------------------------
def salvar_csv(registros: list[dict]) -> None:
    campos = ["municipio_ibge", "municipio_nome", "ano", "mes", "internacoes"]
    with open(FALLBACK_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(registros)
    log.info(f"CSV salvo: {FALLBACK_CSV} ({len(registros)} linhas)")


def registrar_log(sucesso: bool, fonte: str, n_registros: int) -> None:
    log_path = DATA_DIR / "logs.json"
    entrada = {
        "timestamp": datetime.now().isoformat(),
        "coleta": "datasus",
        "sucesso": sucesso,
        "fonte": fonte,
        "registros": n_registros,
    }
    historico = []
    if log_path.exists():
        with open(log_path, encoding="utf-8") as f:
            try:
                historico = json.load(f)
            except json.JSONDecodeError:
                historico = []
    historico.append(entrada)
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(historico[-200:], f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    log.info("=== Início da coleta DATASUS ===")
    registros = coletar_internacoes()
    fonte = "api" if registros else "fallback"
    salvar_csv(registros)
    registrar_log(bool(registros), fonte, len(registros))
    log.info(f"=== Coleta concluída: {len(registros)} registros ===")
