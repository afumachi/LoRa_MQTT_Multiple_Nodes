# Abstração | Gerência [RSSI, SNR, PSR, ToA, Taxa e GPS] | N5 | WissTek-IoT | Framework LoRa
# ====== Nível 5 - Gerência (DL/UL Multi-Nó + ToA/Taxa LUT + Estatísticas + LoRa ADR + UI Tkinter) ======

import math
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

import numpy as np
import pandas as pd

try:
    from scipy.stats import norm
    _HAS_SCIPY = True
except ImportError:
    _HAS_SCIPY = False

# Pastas e arquivos do Framework LoRa
dir_nivel4 = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "../3_N4_Armazenamento/Parametros/",
)
PASTA_N4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../3_N4_Armazenamento")
PASTA_BRUTOS = os.path.join(PASTA_N4, "Dados_Brutos")
PASTA_PARAMETROS = dir_nivel4
PASTA_PROCESSADOS = os.path.join(PASTA_N4, "Dados_Processados")

ARQUIVO_GW_GPS = os.path.join(dir_nivel4, "gateway_gps.txt")
ARQUIVO_PARAMETROS_PROPAGACAO = os.path.join(dir_nivel4, "parametros_propagacao.txt")
ARQUIVO_END_DEVICES = os.path.join(dir_nivel4, "end_devices_net_par.csv")
ARQUIVO_ADR_LORA = os.path.join(dir_nivel4, "ADR_LORA.txt")

COLUNAS_END_DEVICES = [
    "endereco_rede",
    "spreading_factor",
    "bandwidth",
    "coding_rate",
    "potencia_tx",
    "spreading_factor_new",
    "bandwidth_new",
    "coding_rate_new",
    "potencia_tx_new",
    "comando_radio",
    "comando_radio_st",
]

LIMIAR_SNR_SF = {
    7: -7.5,
    8: -10.0,
    9: -12.5,
    10: -15.0,
    11: -17.5,
    12: -20.0,
}

ADR_JANELA_TENDENCIA_MM_SNR = 20
ADR_MARGEM_SNR_DB = 5.0
PTX_MIN_DBM = 2
PTX_MAX_DBM = 20
SF_MIN = 7
SF_MAX = 12

EXTENSOES_SUPORTADAS = (".csv", ".txt")
TAMANHO_PACOTE = 30

RADIO_CONFIG_LUT = [
    (7, 125000, 5), (7, 125000, 6), (7, 125000, 7), (7, 125000, 8),
    (7, 250000, 5), (7, 250000, 6), (7, 250000, 7), (7, 250000, 8),
    (7, 500000, 5), (7, 500000, 6), (7, 500000, 7), (7, 500000, 8),
    (8, 125000, 5), (8, 125000, 6), (8, 125000, 7), (8, 125000, 8),
    (8, 250000, 5), (8, 250000, 6), (8, 250000, 7), (8, 250000, 8),
    (8, 500000, 5), (8, 500000, 6), (8, 500000, 7), (8, 500000, 8),
    (9, 125000, 5), (9, 125000, 6), (9, 125000, 7), (9, 125000, 8),
    (9, 250000, 5), (9, 250000, 6), (9, 250000, 7), (9, 250000, 8),
    (9, 500000, 5), (9, 500000, 6), (9, 500000, 7), (9, 500000, 8),
    (10, 125000, 5), (10, 125000, 6), (10, 125000, 7), (10, 125000, 8),
    (10, 250000, 5), (10, 250000, 6), (10, 250000, 7), (10, 250000, 8),
    (10, 500000, 5), (10, 500000, 6), (10, 500000, 7), (10, 500000, 8),
    (11, 125000, 5), (11, 125000, 6), (11, 125000, 7), (11, 125000, 8),
    (11, 250000, 5), (11, 250000, 6), (11, 250000, 7), (11, 250000, 8),
    (11, 500000, 5), (11, 500000, 6), (11, 500000, 7), (11, 500000, 8),
    (12, 125000, 5), (12, 125000, 6), (12, 125000, 7), (12, 125000, 8),
    (12, 250000, 5), (12, 250000, 6), (12, 250000, 7), (12, 250000, 8),
    (12, 500000, 5), (12, 500000, 6), (12, 500000, 7), (12, 500000, 8),
]

# Garante que as pastas existem
os.makedirs(PASTA_PROCESSADOS, exist_ok=True)
os.makedirs(PASTA_PARAMETROS, exist_ok=True)


def formatar_pt_br(valor):
    """Converte o ponto decimal em vírgula para o Excel em português e formata como string."""
    if valor == "" or valor is None:
        return ""
    return str(valor).replace(".", ",")


def ler_adr_lora_ativo():
    """Lê ADR_LORA.txt em dir_nivel4 e retorna True apenas se a última linha não vazia for '1'."""
    if not os.path.exists(ARQUIVO_ADR_LORA):
        return False
    try:
        with open(ARQUIVO_ADR_LORA, "r", encoding="utf-8", errors="ignore") as f:
            linhas = [ln.strip() for ln in f.read().splitlines() if ln.strip() != ""]
        return bool(linhas and linhas[-1] == "1")
    except Exception as e:
        print(f"[ADR] Aviso ao ler {ARQUIVO_ADR_LORA}: {e}")
        return False


def calcular_mf_total_90_snr(valores_snr, janela_mm=10):
    """Calcula MF_total_90 (Slow + Fast 90%) para a série de SNR do nó."""
    if len(valores_snr) < 5:
        return None
    arr = np.asarray(valores_snr, dtype=float)
    mm = pd.Series(arr).rolling(window=max(1, int(janela_mm)), min_periods=1).mean().values
    xn = arr - mm

    if _HAS_SCIPY:
        mu_x, sigma_x = norm.fit(xn)
        sigma_x = max(float(sigma_x), 1e-6)
        mu_slow, sigma_slow = norm.fit(mm)
        sigma_slow = max(float(sigma_slow), 1e-6)

        q90_slow = float(norm.ppf(0.10, loc=mu_slow, scale=sigma_slow))
        q90_fast = float(norm.ppf(0.10, loc=mu_x, scale=sigma_x))
        mf_slow_90 = float(mu_slow - q90_slow)
        mf_fast_90 = float(mu_x - q90_fast)
        return mf_slow_90 + mf_fast_90

    # Fallback estatístico empírico caso scipy não esteja instalado
    mu_x = float(np.mean(xn))
    sigma_x = max(float(np.std(xn, ddof=1)) if len(xn) > 1 else 0.0, 1e-6)
    mu_slow = float(np.mean(mm))
    sigma_slow = max(float(np.std(mm, ddof=1)) if len(mm) > 1 else 0.0, 1e-6)
    z10 = -1.2815515655446004
    mf_slow_90 = mu_slow - (mu_slow + z10 * sigma_slow)
    mf_fast_90 = mu_x - (mu_x + z10 * sigma_x)
    return float(mf_slow_90 + mf_fast_90)


def _parse_int_seguro(val, padrao):
    if val is None or str(val).strip() == "":
        return padrao
    try:
        s = str(val).strip().replace(",", ".")
        if s.lower().startswith("0x"):
            return int(s, 16)
        return int(float(s))
    except (ValueError, TypeError):
        return padrao


def _decidir_ajuste_radio_adr(serie_mm_snr_ul, mf_total_90_snr, sf_atual, bw_atual, cr_atual, ptx_atual):
    """
    Compara a tendência das últimas 20 médias móveis de SNR uplink com mf_total_90_snr
    e o limiar do SF atual para decidir ajuste de Potência TX ou Spreading Factor.
    Retorna (novo_sf, novo_bw, novo_cr, novo_ptx, motivo_str).
    """
    sf_val = max(SF_MIN, min(SF_MAX, _parse_int_seguro(sf_atual, 12)))
    bw_val = _parse_int_seguro(bw_atual, 125)
    if bw_val not in (125, 250, 500):
        bw_val = 125
    cr_val = max(5, min(8, _parse_int_seguro(cr_atual, 8)))
    ptx_val = max(PTX_MIN_DBM, min(PTX_MAX_DBM, _parse_int_seguro(ptx_atual, 14)))

    if not serie_mm_snr_ul or mf_total_90_snr is None or not math.isfinite(mf_total_90_snr):
        return sf_val, bw_val, cr_val, ptx_val, "sem dados suficientes"

    ultimas_20_mm = [float(x) for x in serie_mm_snr_ul[-ADR_JANELA_TENDENCIA_MM_SNR:] if x is not None and math.isfinite(float(x))]
    if not ultimas_20_mm:
        return sf_val, bw_val, cr_val, ptx_val, "sem série MM SNR UL"

    mm_atual = ultimas_20_mm[-1]
    mm_20_media = float(np.mean(ultimas_20_mm))

    # Tendência linear (variação por amostra) ao longo das últimas 20 médias móveis
    n_pts = len(ultimas_20_mm)
    if n_pts >= 2:
        x_idx = np.arange(n_pts, dtype=float)
        y_arr = np.asarray(ultimas_20_mm, dtype=float)
        var_x = float(np.var(x_idx))
        inclinacao_20 = float(np.cov(x_idx, y_arr, bias=True)[0, 1] / var_x) if var_x > 0 else 0.0
    else:
        inclinacao_20 = 0.0

    limiar_base = LIMIAR_SNR_SF.get(sf_val, -7.5)
    margem_90 = max(float(mf_total_90_snr), 0.5)
    snr_alvo_minimo = limiar_base + ADR_MARGEM_SNR_DB + margem_90
    snr_folga_reducao = snr_alvo_minimo + max(3.0, margem_90)

    # Tendência desfavorável (caindo nas últimas 20 médias móveis) ou SNR abaixo do alvo com margem MF_total_90
    queda_acentuada_20 = (inclinacao_20 < -0.15) and (mm_atual < (limiar_base + margem_90 + 2.0))
    if mm_atual < snr_alvo_minimo or mm_20_media < snr_alvo_minimo or queda_acentuada_20:
        if ptx_val < PTX_MAX_DBM:
            novo_ptx = min(PTX_MAX_DBM, ptx_val + 2)
            return (
                sf_val,
                bw_val,
                cr_val,
                novo_ptx,
                f"SNR_UL_MM={mm_atual:.2f}dB < alvo {snr_alvo_minimo:.2f}dB (MF90={margem_90:.2f}, incl20={inclinacao_20:.3f}) -> PTX {ptx_val}->{novo_ptx}dBm",
            )
        if sf_val < SF_MAX:
            novo_sf = min(SF_MAX, sf_val + 1)
            return (
                novo_sf,
                bw_val,
                cr_val,
                ptx_val,
                f"PTX no máx ({ptx_val}dBm) e SNR_UL_MM={mm_atual:.2f}dB < alvo {snr_alvo_minimo:.2f}dB -> SF {sf_val}->{novo_sf}",
            )
        return sf_val, bw_val, cr_val, ptx_val, "já em máxima robustez (PTX máx / SF12)"

    # Margem confortável acima do limiar + MF_total_90 e tendência das 20 médias móveis não está caindo
    if mm_atual > snr_folga_reducao and mm_20_media > snr_folga_reducao and inclinacao_20 >= -0.10:
        if ptx_val > PTX_MIN_DBM:
            novo_ptx = max(PTX_MIN_DBM, ptx_val - 2)
            return (
                sf_val,
                bw_val,
                cr_val,
                novo_ptx,
                f"folga SNR_UL_MM={mm_atual:.2f}dB > {snr_folga_reducao:.2f}dB (MF90={margem_90:.2f}, incl20={inclinacao_20:.3f}) -> PTX {ptx_val}->{novo_ptx}dBm",
            )
        if sf_val > SF_MIN:
            novo_sf = max(SF_MIN, sf_val - 1)
            novo_limiar = LIMIAR_SNR_SF.get(novo_sf, -7.5)
            if mm_atual > (novo_limiar + ADR_MARGEM_SNR_DB + margem_90):
                return (
                    novo_sf,
                    bw_val,
                    cr_val,
                    ptx_val,
                    f"PTX no mín ({ptx_val}dBm) e folga para SF{novo_sf} -> SF {sf_val}->{novo_sf}",
                )

    return sf_val, bw_val, cr_val, ptx_val, "dentro da faixa estável"


def aplicar_adr_lora_automatico(dados_dev, nsnr_med):
    """
    Quando ADR_LORA.txt tem '1' na última linha, avalia para cada nó sensor
    a tendência das 20 últimas médias móveis de SNR uplink frente a mf_total_90_snr
    e atualiza end_devices_net_par.csv seguindo a lógica de parâmetros de rádio do N6.
    """
    if not ler_adr_lora_ativo():
        return []

    if not os.path.exists(ARQUIVO_END_DEVICES):
        return []

    try:
        df_ed = pd.read_csv(ARQUIVO_END_DEVICES, dtype=str).fillna("")
    except Exception as e:
        print(f"[ADR] Erro ao ler {ARQUIVO_END_DEVICES}: {e}")
        return []

    if df_ed.empty or "endereco_rede" not in df_ed.columns:
        return []

    for col in COLUNAS_END_DEVICES:
        if col not in df_ed.columns:
            df_ed[col] = ""

    alteracoes_log = []
    houve_mudanca_csv = False

    for idx, row in df_ed.iterrows():
        dev_id = _parse_int_seguro(row.get("endereco_rede", ""), -1)
        if dev_id < 0 or dev_id not in dados_dev:
            continue

        reg = dados_dev[dev_id]
        valores_snr_ul = reg.get("buf_snr_ul", [])
        serie_mm_snr_ul = reg.get("serie_mm_snr_ul", [])

        mf_90 = calcular_mf_total_90_snr(valores_snr_ul, janela_mm=nsnr_med)
        sf_atual = row.get("spreading_factor_new") or row.get("spreading_factor") or 12
        bw_atual = row.get("bandwidth_new") or row.get("bandwidth") or 125
        cr_atual = row.get("coding_rate_new") or row.get("coding_rate") or 8
        ptx_atual = row.get("potencia_tx_new") or row.get("potencia_tx") or 14

        novo_sf, novo_bw, novo_cr, novo_ptx, motivo = _decidir_ajuste_radio_adr(
            serie_mm_snr_ul=serie_mm_snr_ul,
            mf_total_90_snr=mf_90,
            sf_atual=sf_atual,
            bw_atual=bw_atual,
            cr_atual=cr_atual,
            ptx_atual=ptx_atual,
        )

        sf_ant_cfg = _parse_int_seguro(row.get("spreading_factor_new", ""), _parse_int_seguro(sf_atual, 12))
        bw_ant_cfg = _parse_int_seguro(row.get("bandwidth_new", ""), _parse_int_seguro(bw_atual, 125))
        cr_ant_cfg = _parse_int_seguro(row.get("coding_rate_new", ""), _parse_int_seguro(cr_atual, 8))
        ptx_ant_cfg = _parse_int_seguro(row.get("potencia_tx_new", ""), _parse_int_seguro(ptx_atual, 14))
        cmd_atual = str(row.get("comando_radio", "")).strip()

        if (
            novo_sf != sf_ant_cfg
            or novo_bw != bw_ant_cfg
            or novo_cr != cr_ant_cfg
            or novo_ptx != ptx_ant_cfg
        ) and cmd_atual != "1":
            df_ed.at[idx, "spreading_factor_new"] = str(novo_sf)
            df_ed.at[idx, "bandwidth_new"] = str(novo_bw)
            df_ed.at[idx, "coding_rate_new"] = str(novo_cr)
            df_ed.at[idx, "potencia_tx_new"] = str(novo_ptx)
            df_ed.at[idx, "comando_radio"] = "1"
            houve_mudanca_csv = True
            alteracoes_log.append(
                f"Nó {dev_id}: SF={novo_sf}, BW={novo_bw}, CR={novo_cr}, PTX={novo_ptx}dBm, Cmd=1 ({motivo})"
            )

    if houve_mudanca_csv:
        sucesso = False
        tentativas = 5
        while not sucesso and tentativas > 0:
            try:
                df_ed[COLUNAS_END_DEVICES].to_csv(ARQUIVO_END_DEVICES, index=False)
                sucesso = True
            except PermissionError:
                tentativas -= 1
                time.sleep(0.05)

    return alteracoes_log


def ler_end_devices():
    """Lê os endereços dos nós sensores cadastrados em end_devices_net_par.csv (opcional)."""
    end_devices = []
    if os.path.exists(ARQUIVO_END_DEVICES):
        try:
            with open(ARQUIVO_END_DEVICES, "r", encoding="utf-8", errors="ignore") as f:
                cabecalho = f.readline().strip().split(",")
                idx_col = cabecalho.index("endereco_rede") if "endereco_rede" in cabecalho else -1
                if idx_col >= 0:
                    for linha in f:
                        partes = linha.strip().split(",")
                        if len(partes) > idx_col and partes[idx_col].strip():
                            val_str = partes[idx_col].strip()
                            if val_str.lower().startswith("0x"):
                                end_devices.append(int(val_str, 16))
                            else:
                                end_devices.append(int(float(val_str)))
        except Exception as e:
            print(f"[N5] Aviso ao ler {ARQUIVO_END_DEVICES}: {e}")
    return sorted(list(set(end_devices)))


def ler_parametros_propagacao():
    """Lê NRSSI_MED e NSNR_MED de parametros_propagacao.txt (conforme N5_Processamento_Gerencia_TDM_Vs9.py)."""
    nrssi_med = 10
    nsnr_med = 10
    if os.path.exists(ARQUIVO_PARAMETROS_PROPAGACAO):
        try:
            with open(ARQUIVO_PARAMETROS_PROPAGACAO, "r", encoding="utf-8") as f:
                conteudo = f.read()
            for linha in conteudo.splitlines():
                if "=" in linha and not linha.strip().startswith("#"):
                    chave, val = linha.split("=", 1)
                    chave = chave.strip().upper()
                    val = val.strip().replace(",", ".")
                    if chave == "NRSSI_MED":
                        nrssi_med = max(1, int(float(val)))
                    elif chave == "NSNR_MED":
                        nsnr_med = max(1, int(float(val)))
        except Exception as e:
            print(f"[N5] Erro ao ler parametros_propagacao.txt: {e}")
    return nrssi_med, nsnr_med


def ler_gw_gps():
    """Lê GW_LAT, GW_LON e GW_ALT (ou LATITUDE/LONGITUDE/ALTITUDE) do Gateway."""
    gw_lat = None
    gw_lon = None
    gw_alt = 0.0
    if os.path.exists(ARQUIVO_GW_GPS):
        try:
            with open(ARQUIVO_GW_GPS, "r", encoding="utf-8") as f:
                for linha in f:
                    if "=" in linha and not linha.strip().startswith("#"):
                        chave, val = linha.strip().split("=", 1)
                        chave = chave.strip().upper()
                        val = val.strip().replace(",", ".")
                        if chave in ("LATITUDE", "GW_LAT"):
                            gw_lat = float(val)
                        elif chave in ("LONGITUDE", "GW_LON"):
                            gw_lon = float(val)
                        elif chave in ("ALTITUDE", "GW_ALT"):
                            gw_alt = float(val)
        except Exception as e:
            print(f"[N5] Aviso ao ler gateway_gps.txt: {e}")
    return gw_lat, gw_lon, gw_alt


def calcula_toa_taxa_canal(
    spreading_factor,
    bandwidth_khz,
    coding_rate,
    tamanho_pacote=TAMANHO_PACOTE,
    n_preambulo=8,
    header_impl=False,
    crc_on=True,
    low_dr_opt=None,
):
    """Calcula o LoRa Time on Air (ms) e a taxa teórica do canal (bps)."""
    bandwidth_hz = bandwidth_khz * 1000
    tempo_simbolo = (2 ** spreading_factor) / bandwidth_hz
    tempo_preambulo = (n_preambulo + 4.25) * tempo_simbolo
    if low_dr_opt is None:
        low_dr_opt = 1 if tempo_simbolo > 0.016 else 0
    valor_cr = coding_rate
    ih = 1 if header_impl else 0
    crc = 1 if crc_on else 0
    de = 1 if low_dr_opt else 0
    n_pacote = (
        8 * tamanho_pacote
        - 4 * spreading_factor
        + 28
        + 16 * crc
        - 20 * ih
    ) / (4 * (spreading_factor - 2 * de))
    n_payload_simbolo = 8 + max(math.ceil(n_pacote) * (valor_cr + 4), 0)
    toa_s = tempo_preambulo + (n_payload_simbolo * tempo_simbolo)
    cr = 4 / (4 + valor_cr)
    taxa_teorica = spreading_factor * (bandwidth_hz / (2 ** spreading_factor)) * cr
    return round(toa_s * 1000, 3), round(taxa_teorica, 3)


def calcula_taxa_canal(spreading_factor, bandwidth_khz, coding_rate, psr_percentual, tamanho_pacote=TAMANHO_PACOTE):
    """Calcula ToA (ms), Taxa Teórica (bps) e Taxa Calculada efetiva com base na PSR (%)."""
    toa_ms, taxa_teorica = calcula_toa_taxa_canal(
        spreading_factor, bandwidth_khz, coding_rate, tamanho_pacote=tamanho_pacote
    )
    taxa_calculada = round((taxa_teorica * psr_percentual) / 100.0, 3)
    return toa_ms, taxa_teorica, taxa_calculada


def gps_valido(lat, lon, alt):
    """Verifica se as coordenadas GPS do nó sensor (Latitude, Longitude, Altitude) são válidas."""
    if lat == "" or lon == "" or alt == "" or lat is None or lon is None or alt is None:
        return False
    try:
        lat_f = float(lat)
        lon_f = float(lon)
        alt_f = float(alt)
    except (ValueError, TypeError):
        return False

    if not (math.isfinite(lat_f) and math.isfinite(lon_f) and math.isfinite(alt_f)):
        return False
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return False
    if lat_f == 0.0 and lon_f == 0.0:
        return False
    if not (-500.0 <= alt_f <= 9000.0):
        return False
    return True


def calcula_distancia_enlace(gw_lat, gw_lon, gw_alt, lat, lon, alt):
    """Calcula a distância 3D em metros entre o nó sensor e o Gateway (Haversine + altitude)."""
    if None in (gw_lat, gw_lon, gw_alt, lat, lon, alt):
        return None
    r_terra = 6371000.0
    phi1 = math.radians(gw_lat)
    phi2 = math.radians(lat)
    dphi = math.radians(lat - gw_lat)
    dlambda = math.radians(lon - gw_lon)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(dlambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    dist_2d = r_terra * c

    dist_3d = math.sqrt(dist_2d ** 2 + (alt - gw_alt) ** 2)
    return round(dist_3d, 2)


def calcular_estatisticas_janela(buffer_valores, janela, conversao_linear=False):
    """
    Calcula estatísticas na janela deslizante usando NRSSI_MED / NSNR_MED:
      - Média Móvel (dBm -> mW -> Média -> dBm se conversao_linear=True; aritmética caso contrário)
      - Desvio Padrão Convencional (amostral em dBm/dB)
      - Máximo e Mínimo da janela
    """
    if not buffer_valores:
        return "", "", "", ""

    amostras = buffer_valores[-janela:]
    n = len(amostras)

    if conversao_linear:
        valores_mw = [10.0 ** (v / 10.0) for v in amostras]
        media_mw = sum(valores_mw) / n
        media = round(10.0 * math.log10(media_mw), 2) if media_mw > 0 else 0.0
    else:
        media = round(sum(amostras) / n, 2)

    media_arit = sum(amostras) / n
    if n < 2:
        desvio = 0.0
    else:
        variancia = sum((x - media_arit) ** 2 for x in amostras) / (n - 1)
        desvio = round(math.sqrt(max(0.0, variancia)), 2)

    maximo = round(max(amostras), 2)
    minimo = round(min(amostras), 2)
    return media, desvio, maximo, minimo


def obter_ultimo_arquivo_bruto(pasta_brutos):
    """Retorna o caminho do último arquivo .csv ou .txt em Dados_Brutos pela data de modificação/nome."""
    if not os.path.exists(pasta_brutos):
        return ""
    candidatos = []
    for nome in os.listdir(pasta_brutos):
        caminho = os.path.join(pasta_brutos, nome)
        if os.path.isfile(caminho) and nome.lower().endswith(EXTENSOES_SUPORTADAS):
            try:
                mtime = os.path.getmtime(caminho)
            except OSError:
                mtime = 0.0
            candidatos.append((mtime, nome.lower(), caminho))

    if not candidatos:
        return ""

    candidatos.sort()
    return candidatos[-1][2]


def novo_registro_dispositivo():
    """Inicializa a estrutura de armazenamento e estatísticas para um nó sensor (End Device)."""
    return {
        "total_pacotes": 0,
        "pacotes_recebidos": 0,
        "pacotes_perdidos": 0,
        "buf_rssi_dl": [],
        "buf_rssi_ul": [],
        "buf_snr_dl": [],
        "buf_snr_ul": [],
        "serie_mm_snr_ul": [],
        "linhas_csv": [],
    }


def processar_arquivo_entrada(arquivo_entrada, pasta_saida, nrssi_med, nsnr_med, gw_lat, gw_lon, gw_alt):
    """
    Lê o arquivo bruto (CSV/TXT), separa os pacotes por nó sensor (dev_id = partes[10]),
    calcula métricas de DL/UL usando as janelas NRSSI_MED e NSNR_MED de parametros_propagacao.txt,
    PSR, ToA, Taxa Teórica/Calculada, GPS/Distância e estatísticas, salvando um CSV individual por nó:
        <dev_id>_<nome_arquivo_entrada>.csv
    """
    with open(arquivo_entrada, "r", encoding="utf-8", errors="ignore") as arquivo:
        linhas = arquivo.readlines()

    nome_base_entrada = os.path.splitext(os.path.basename(arquivo_entrada))[0]

    dispositivos_cadastrados = ler_end_devices()
    dados_dev = {dev_id: novo_registro_dispositivo() for dev_id in dispositivos_cadastrados}

    for i in range(1, len(linhas)):
        linha_raw = linhas[i].strip()
        if not linha_raw:
            continue

        partes = [p.strip() for p in linha_raw.split(",")]
        try:
            dev_id = int(partes[10])
        except (IndexError, ValueError):
            continue

        if dev_id not in dados_dev:
            dados_dev[dev_id] = novo_registro_dispositivo()

        reg = dados_dev[dev_id]
        reg["total_pacotes"] += 1

        ts_linha = partes[0] if len(partes) > 0 else ""
        cnt_linha = partes[1] if len(partes) > 1 else ""
        bytes_n2_str = " ".join(partes[2:]) if len(partes) > 2 else ""

        pacote_recebido = 0
        try:
            if len(partes) > 41:
                ul_b8 = int(partes[30])
                ul_b19 = int(partes[41])
                for j in range(15):
                    if (int(partes[25 + j]) != 9) and (ul_b8 == 0) and (ul_b19 == 1):
                        pacote_recebido = 1
                        break
            else:
                for j in range(10):
                    if int(partes[23 + j]) != 9:
                        pacote_recebido = 1
                        break
        except (IndexError, ValueError):
            pacote_recebido = 0

        if pacote_recebido == 1:
            reg["pacotes_recebidos"] += 1

            ul_b0 = int(partes[22])
            if ul_b0 == 127:
                rssi_dl = -10.5
            elif ul_b0 > 128:
                rssi_dl = ((ul_b0 - 256) / 2.0) - 74
            else:
                rssi_dl = (ul_b0 / 2.0) - 74

            ul_b1 = int(partes[23])
            snr_dl = round(((ul_b1 / 4.0) - 30), 2)

            ul_b2 = int(partes[24])
            if ul_b2 == 127:
                rssi_ul = -10.5
            elif ul_b2 > 128:
                rssi_ul = ((ul_b2 - 256) / 2.0) - 74
            else:
                rssi_ul = (ul_b2 / 2.0) - 74

            ul_b3 = int(partes[25])
            snr_ul = round(((ul_b3 / 4.0) - 30), 2)

            rssi_dl_dbm = round(rssi_dl, 2)
            rssi_ul_dbm = round(rssi_ul, 2)

            reg["buf_rssi_dl"].append(rssi_dl_dbm)
            reg["buf_rssi_ul"].append(rssi_ul_dbm)
            reg["buf_snr_dl"].append(snr_dl)
            reg["buf_snr_ul"].append(snr_ul)

            try:
                lat_raw = (
                    (int(partes[42]) << 24)
                    | (int(partes[43]) << 16)
                    | (int(partes[44]) << 8)
                    | int(partes[45])
                )
                if lat_raw & 0x80000000:
                    lat_raw -= 0x100000000
                lat_calc = lat_raw / 1e6

                lon_raw = (
                    (int(partes[46]) << 24)
                    | (int(partes[47]) << 16)
                    | (int(partes[48]) << 8)
                    | int(partes[49])
                )
                if lon_raw & 0x80000000:
                    lon_raw -= 0x100000000
                lon_calc = lon_raw / 1e6

                alt_raw = (int(partes[50]) << 8) | int(partes[51])
                if alt_raw & 0x8000:
                    alt_raw -= 0x10000
                alt_calc = float(alt_raw)

                if gps_valido(lat_calc, lon_calc, alt_calc):
                    g_lat = round(lat_calc, 6)
                    g_lon = round(lon_calc, 6)
                    g_alt = int(round(alt_calc, 0))
                    if gw_lat is not None and gw_lon is not None:
                        dist_calc = calcula_distancia_enlace(
                            gw_lat, gw_lon, gw_alt, lat_calc, lon_calc, alt_calc
                        )
                        g_dist = dist_calc if dist_calc is not None else ""
                    else:
                        g_dist = ""
                else:
                    g_lat, g_lon, g_alt, g_dist = "", "", "", ""
            except (IndexError, ValueError):
                g_lat, g_lon, g_alt, g_dist = "", "", "", ""
        else:
            reg["pacotes_perdidos"] += 1
            rssi_dl_dbm = ""
            rssi_ul_dbm = ""
            snr_dl = ""
            snr_ul = ""
            g_lat, g_lon, g_alt, g_dist = "", "", "", ""

        psr_atual = round((reg["pacotes_recebidos"] / reg["total_pacotes"]) * 100.0, 2)

        try:
            lut_index = int(partes[2])
            if 0 <= lut_index < len(RADIO_CONFIG_LUT):
                sf_p, bw_hzp, cr_denp = RADIO_CONFIG_LUT[lut_index]
                toa_ms, taxa_teorica, taxa_calculada = calcula_taxa_canal(
                    sf_p, bw_hzp // 1000, cr_denp - 4, psr_atual
                )
            else:
                sf_p, bw_hzp, cr_denp = "", "", ""
                toa_ms, taxa_teorica, taxa_calculada = "", "", ""
        except (ValueError, ZeroDivisionError, IndexError):
            sf_p, bw_hzp, cr_denp = "", "", ""
            toa_ms, taxa_teorica, taxa_calculada = "", "", ""

        # Estatísticas Móveis usando NRSSI_MED e NSNR_MED de parametros_propagacao.txt
        mm_r_dl, std_r_dl, max_r_dl, min_r_dl = calcular_estatisticas_janela(
            reg["buf_rssi_dl"], nrssi_med, conversao_linear=True
        )
        mm_r_ul, std_r_ul, max_r_ul, min_r_ul = calcular_estatisticas_janela(
            reg["buf_rssi_ul"], nrssi_med, conversao_linear=True
        )
        mm_s_dl, std_s_dl, max_s_dl, min_s_dl = calcular_estatisticas_janela(
            reg["buf_snr_dl"], nsnr_med, conversao_linear=False
        )
        mm_s_ul, std_s_ul, max_s_ul, min_s_ul = calcular_estatisticas_janela(
            reg["buf_snr_ul"], nsnr_med, conversao_linear=False
        )

        if mm_s_ul != "":
            reg["serie_mm_snr_ul"].append(float(mm_s_ul))

        # Estatísticas Globais (Acumuladas) de Máximo e Mínimo de RSSI e SNR (DL e UL)
        glob_max_r_dl = round(max(reg["buf_rssi_dl"]), 2) if reg["buf_rssi_dl"] else ""
        glob_min_r_dl = round(min(reg["buf_rssi_dl"]), 2) if reg["buf_rssi_dl"] else ""
        glob_max_r_ul = round(max(reg["buf_rssi_ul"]), 2) if reg["buf_rssi_ul"] else ""
        glob_min_r_ul = round(min(reg["buf_rssi_ul"]), 2) if reg["buf_rssi_ul"] else ""

        glob_max_s_dl = round(max(reg["buf_snr_dl"]), 2) if reg["buf_snr_dl"] else ""
        glob_min_s_dl = round(min(reg["buf_snr_dl"]), 2) if reg["buf_snr_dl"] else ""
        glob_max_s_ul = round(max(reg["buf_snr_ul"]), 2) if reg["buf_snr_ul"] else ""
        glob_min_s_ul = round(min(reg["buf_snr_ul"]), 2) if reg["buf_snr_ul"] else ""

        campos_linha = [
            dev_id,
            formatar_pt_br(rssi_dl_dbm),
            formatar_pt_br(rssi_ul_dbm),
            formatar_pt_br(snr_dl),
            formatar_pt_br(snr_ul),
            formatar_pt_br(psr_atual),
            reg["total_pacotes"],
            reg["pacotes_recebidos"],
            reg["pacotes_perdidos"],
            # RSSI Downlink
            formatar_pt_br(mm_r_dl),
            formatar_pt_br(std_r_dl),
            formatar_pt_br(max_r_dl),
            formatar_pt_br(min_r_dl),
            formatar_pt_br(glob_max_r_dl),
            formatar_pt_br(glob_min_r_dl),
            # RSSI Uplink
            formatar_pt_br(mm_r_ul),
            formatar_pt_br(std_r_ul),
            formatar_pt_br(max_r_ul),
            formatar_pt_br(min_r_ul),
            formatar_pt_br(glob_max_r_ul),
            formatar_pt_br(glob_min_r_ul),
            # SNR Downlink
            formatar_pt_br(mm_s_dl),
            formatar_pt_br(std_s_dl),
            formatar_pt_br(max_s_dl),
            formatar_pt_br(min_s_dl),
            formatar_pt_br(glob_max_s_dl),
            formatar_pt_br(glob_min_s_dl),
            # SNR Uplink
            formatar_pt_br(mm_s_ul),
            formatar_pt_br(std_s_ul),
            formatar_pt_br(max_s_ul),
            formatar_pt_br(min_s_ul),
            formatar_pt_br(glob_max_s_ul),
            formatar_pt_br(glob_min_s_ul),
            # Parâmetros de Rádio, ToA e Taxas do Canal
            sf_p,
            bw_hzp,
            f"4/{cr_denp}" if cr_denp != "" else "",
            formatar_pt_br(toa_ms),
            formatar_pt_br(taxa_teorica),
            formatar_pt_br(taxa_calculada),
            # Coordenadas GPS e Distância do Enlace
            formatar_pt_br(g_lat),
            formatar_pt_br(g_lon),
            formatar_pt_br(g_alt),
            formatar_pt_br(g_dist),
            # Rastreabilidade N2
            ts_linha,
            cnt_linha,
            bytes_n2_str,
        ]
        reg["linhas_csv"].append(";".join(str(c) for c in campos_linha))

    # Executa decisão ADR automática se ADR_LORA.txt == '1'
    alteracoes_adr = aplicar_adr_lora_automatico(dados_dev, nsnr_med)

    cabecalho = (
        "End_Device_ID;RSSI_Downlink;RSSI_Uplink;SNR_Downlink;SNR_Uplink;PSR_Acumulada;"
        "Total_Pacotes;Pacotes_Recebidos;Pacotes_Perdidos;"
        "RSSI_DL_MM;RSSI_DL_DesvPad;RSSI_DL_MM_Max;RSSI_DL_MM_Min;RSSI_DL_Max;RSSI_DL_Min;"
        "RSSI_UL_MM;RSSI_UL_DesvPad;RSSI_UL_MM_Max;RSSI_UL_MM_Min;RSSI_UL_Max;RSSI_UL_Min;"
        "SNR_DL_MM;SNR_DL_DesvPad;SNR_DL_MM_Max;SNR_DL_MM_Min;SNR_DL_Max;SNR_DL_Min;"
        "SNR_UL_MM;SNR_UL_DesvPad;SNR_UL_MM_Max;SNR_UL_MM_Min;SNR_UL_Max;SNR_UL_Min;"
        "SF;BW_Hz;CR;LoRa_ToA_ms;Taxa_Teorica_bps;Taxa_Calculada_bps;"
        "LATITUDE;LONGITUDE;ALTITUDE;DISTANCIA_GW_M;"
        "TIMESTAMP;CONTADOR;BYTES_N2"
    )

    arquivos_gerados = []
    resumo_nos = {}

    for dev_id in sorted(dados_dev.keys()):
        reg = dados_dev[dev_id]
        if reg["total_pacotes"] == 0:
            continue

        nome_csv_no = f"{dev_id}_{nome_base_entrada}.csv"
        caminho_csv_no = os.path.join(pasta_saida, nome_csv_no)

        sucesso_gravacao = False
        tentativas = 5
        while not sucesso_gravacao and tentativas > 0:
            try:
                with open(caminho_csv_no, "w", encoding="utf-8") as f_excel:
                    print(cabecalho, file=f_excel)
                    for linha_csv in reg["linhas_csv"]:
                        print(linha_csv, file=f_excel)
                sucesso_gravacao = True
            except PermissionError:
                tentativas -= 1
                time.sleep(0.05)

        arquivos_gerados.append(caminho_csv_no)
        resumo_nos[dev_id] = (
            reg["total_pacotes"],
            reg["pacotes_recebidos"],
            reg["pacotes_perdidos"],
            caminho_csv_no,
        )

    return arquivos_gerados, resumo_nos, alteracoes_adr


class GerenciaN5App:
    """Interface Tkinter para monitoramento automático ou importação manual de CSV/TXT por nó sensor."""

    def __init__(self, root):
        self.root = root
        self.root.title("N5 - Gerência LoRa DL/UL Multi-Nó [RSSI, SNR, PSR, ToA, Taxa e GPS]")
        self.root.geometry("820x460")
        self.root.minsize(680, 380)

        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.ui_queue = queue.Queue()

        self.modo_manual = False
        self.arquivo_manual = ""
        self.ultimo_arquivo_entrada = ""

        self._construir_ui()
        self._agendar_fila_ui()

        self.worker_thread = threading.Thread(target=self._loop_gerencia, daemon=True)
        self.worker_thread.start()

        self.root.protocol("WM_DELETE_WINDOW", self._ao_fechar)

    def _construir_ui(self):
        frame_topo = tk.Frame(self.root, padx=10, pady=8)
        frame_topo.pack(fill=tk.X)

        self.btn_importar = tk.Button(
            frame_topo,
            text="Importar CSV / TXT...",
            command=self.importar_arquivo_manual,
            width=20,
        )
        self.btn_importar.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_auto = tk.Button(
            frame_topo,
            text="Modo Automático (Dados_Brutos)",
            command=self.ativar_modo_automatico,
            width=28,
            state=tk.DISABLED,
        )
        self.btn_auto.pack(side=tk.LEFT)

        frame_info = tk.LabelFrame(self.root, text="Status do Processamento", padx=10, pady=6)
        frame_info.pack(fill=tk.X, padx=10, pady=(0, 8))

        self.var_modo = tk.StringVar(value="Modo: Automático (monitorando ../3_N4_Armazenamento/Dados_Brutos)")
        self.var_entrada = tk.StringVar(value="Arquivo de entrada: Aguardando...")
        self.var_saida = tk.StringVar(value="CSVs exportados por nó: Nenhum ainda")
        self.var_janelas = tk.StringVar(value="Janelas (parametros_propagacao.txt): NRSSI_MED = 10 | NSNR_MED = 10 | ADR: OFF")

        tk.Label(frame_info, textvariable=self.var_modo, anchor="w").pack(fill=tk.X)
        tk.Label(frame_info, textvariable=self.var_entrada, anchor="w").pack(fill=tk.X)
        tk.Label(frame_info, textvariable=self.var_saida, anchor="w").pack(fill=tk.X)
        tk.Label(frame_info, textvariable=self.var_janelas, anchor="w").pack(fill=tk.X)

        frame_log = tk.LabelFrame(self.root, text="Log de Execução", padx=10, pady=6)
        frame_log.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.txt_log = scrolledtext.ScrolledText(frame_log, height=12, state=tk.DISABLED, wrap=tk.WORD)
        self.txt_log.pack(fill=tk.BOTH, expand=True)

    def _log(self, mensagem):
        self.ui_queue.put(("log", mensagem))

    def _atualizar_info(self, modo=None, entrada=None, saida=None, janelas=None):
        self.ui_queue.put(("info", (modo, entrada, saida, janelas)))

    def importar_arquivo_manual(self):
        caminho = filedialog.askopenfilename(
            title="Selecionar arquivo CSV ou TXT",
            initialdir=PASTA_BRUTOS if os.path.exists(PASTA_BRUTOS) else os.getcwd(),
            filetypes=[
                ("Arquivos CSV e TXT", "*.csv *.txt"),
                ("Arquivos CSV", "*.csv"),
                ("Arquivos TXT", "*.txt"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not caminho:
            return

        if not caminho.lower().endswith(EXTENSOES_SUPORTADAS):
            messagebox.showwarning(
                "Formato não suportado",
                "Selecione um arquivo com extensão .csv ou .txt.",
            )
            return

        with self.lock:
            self.modo_manual = True
            self.arquivo_manual = caminho
            self.ultimo_arquivo_entrada = ""

        self.btn_auto.config(state=tk.NORMAL)
        self._atualizar_info(
            modo="Modo: Manual (arquivo selecionado pelo usuário)",
            entrada=f"Arquivo de entrada: {caminho}",
        )
        self._log(f"[MANUAL] Arquivo selecionado: {caminho}")

    def ativar_modo_automatico(self):
        with self.lock:
            self.modo_manual = False
            self.arquivo_manual = ""
            self.ultimo_arquivo_entrada = ""

        self.btn_auto.config(state=tk.DISABLED)
        self._atualizar_info(
            modo="Modo: Automático (monitorando ../3_N4_Armazenamento/Dados_Brutos)",
        )
        self._log("[AUTO] Retornou ao monitoramento automático da pasta Dados_Brutos.")

    def _agendar_fila_ui(self):
        while not self.ui_queue.empty():
            tipo, payload = self.ui_queue.get_nowait()
            if tipo == "log":
                self.txt_log.config(state=tk.NORMAL)
                self.txt_log.insert(tk.END, payload + "\n")
                self.txt_log.see(tk.END)
                self.txt_log.config(state=tk.DISABLED)
            elif tipo == "info":
                modo, entrada, saida, janelas = payload
                if modo is not None:
                    self.var_modo.set(modo)
                if entrada is not None:
                    self.var_entrada.set(entrada)
                if saida is not None:
                    self.var_saida.set(saida)
                if janelas is not None:
                    self.var_janelas.set(janelas)

        if not self.stop_event.is_set():
            self.root.after(200, self._agendar_fila_ui)

    def _loop_gerencia(self):
        while not self.stop_event.is_set():
            nrssi_med, nsnr_med = ler_parametros_propagacao()
            gw_lat, gw_lon, gw_alt = ler_gw_gps()
            adr_ativo = ler_adr_lora_ativo()

            self._atualizar_info(
                janelas=(
                    f"Janelas (parametros_propagacao.txt): NRSSI_MED = {nrssi_med} | "
                    f"NSNR_MED = {nsnr_med} | ADR_LORA = {'ON (1)' if adr_ativo else 'OFF (0)'}"
                )
            )

            with self.lock:
                modo_manual = self.modo_manual
                arquivo_manual = self.arquivo_manual

            if modo_manual:
                arquivo_entrada = arquivo_manual
            else:
                arquivo_entrada = obter_ultimo_arquivo_bruto(PASTA_BRUTOS)

            if not arquivo_entrada or not os.path.exists(arquivo_entrada):
                self._atualizar_info(entrada="Arquivo de entrada: Nenhum CSV/TXT encontrado.")
                self.stop_event.wait(1.0)
                continue

            with self.lock:
                if arquivo_entrada != self.ultimo_arquivo_entrada:
                    self.ultimo_arquivo_entrada = arquivo_entrada
                    msg = f"[NOVO ARQUIVO DETECTADO] Processando nós sensores de: {os.path.basename(arquivo_entrada)}"
                    print("\n" + msg)
                    self._log(msg)

            try:
                arquivos_gerados, resumo_nos, alteracoes_adr = processar_arquivo_entrada(
                    arquivo_entrada,
                    PASTA_PROCESSADOS,
                    nrssi_med,
                    nsnr_med,
                    gw_lat,
                    gw_lon,
                    gw_alt,
                )

                for alt_msg in alteracoes_adr:
                    log_adr = f"[ADR AUTO] {alt_msg}"
                    print(log_adr)
                    self._log(log_adr)

                nomes_saida = ", ".join(os.path.basename(p) for p in arquivos_gerados) if arquivos_gerados else "Nenhum nó encontrado"
                detalhes_nos = " | ".join(
                    f"Nó {dev_id}: {rec}/{tot} (Perd: {perd})"
                    for dev_id, (tot, rec, perd, _) in sorted(resumo_nos.items())
                )
                msg = (
                    f"--- [N5 ATUALIZADO] Fonte: {os.path.basename(arquivo_entrada)} | "
                    f"NRSSI_MED={nrssi_med}, NSNR_MED={nsnr_med} | "
                    f"Arquivos: [{nomes_saida}] | {detalhes_nos} ---"
                )
                print(msg)
                self._atualizar_info(
                    entrada=f"Arquivo de entrada: {arquivo_entrada}",
                    saida=f"CSVs exportados ({len(arquivos_gerados)}): {nomes_saida}",
                )
                self._log(msg)
            except Exception as e:
                err_msg = f"[N5 ERRO] Falha ao processar '{os.path.basename(arquivo_entrada)}': {e}"
                print(err_msg)
                self._log(err_msg)

            self.stop_event.wait(1.0)

    def _ao_fechar(self):
        self.stop_event.set()
        self.root.destroy()


def main():
    root = tk.Tk()
    GerenciaN5App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
