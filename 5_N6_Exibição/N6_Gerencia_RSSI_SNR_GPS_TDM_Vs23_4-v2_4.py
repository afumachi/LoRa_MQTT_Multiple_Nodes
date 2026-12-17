# Desenvolvimento de Soluções IoT com LoRa e LoRaWAN
# ======= Nível 6 - Gerência e Parâmetros LoRa ============
# Gráficos de RSSI, SNR, PSR, Taxa, GPS e Cadastro de End Devices (Leitura direta do CSV do N5)

import os
import webbrowser
import tkinter.messagebox as tkMessageBox
import tkinter.filedialog as tkFileDialog
import tkinter.ttk as ttk
from tkinter import *
from tkinter import messagebox
import matplotlib
matplotlib.use('TkAgg')
from matplotlib import style
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import pandas as pd

style.use("ggplot")

# =============================================================================
# DIRETÓRIOS E CONSTANTES
# =============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
dir_nivel4 = os.path.join(BASE_DIR, '../3_N4_Armazenamento/Parametros/')

arquivo_gw_gps = os.path.join(dir_nivel4, "gateway_gps.txt")
arquivo_parametros_propagacao = os.path.join(dir_nivel4, "parametros_propagacao.txt")

dir_dados = os.path.join(BASE_DIR, '../3_N4_Armazenamento/Dados_Processados/')
arquivo_gps_tmp = os.path.join(dir_dados, "gps.tmp")

# Caminho para o CSV de End Devices
arquivo_csv_end_devices = os.path.join(dir_nivel4, "end_devices_net_par.csv")

# Caminho para o arquivo do comando do ADR_LORA
arquivo_adr_lora = os.path.join(dir_nivel4, "ADR_LORA.txt")

# Valores de fallback padrão - GPS
GW_LAT_DEFAULT = -23.005380
GW_LON_DEFAULT = -46.835336
GW_ALT_DEFAULT = 770.0

# =============================================================================
# REFRESH DAS TELAS E CONFIGURAÇÕES
# =============================================================================
REFRESH_MS = 1000
MAX_PONTOS = 15000

cor_rssi_down = "#1f77b4"
cor_rssi_up = "#ff7f0e"
cor_snr_down = "#1f77b4"
cor_snr_up = "#ff7f0e"
cor_psr = "#2ca02c"
cor_pkt_perdidos = "#c0392b"
cor_taxa_teorica = "#9467bd"
cor_taxa_calculada = "#d62728"

# Atualiza arquivo de Parâmetros de Comando
pasta_parametros = os.path.join(dir_nivel4, 'PARAMETROS.txt')
os.makedirs(dir_nivel4, exist_ok=True)
with open(pasta_parametros, 'w') as parametros:
    parametros.write("0\n0\n12\n125\n8\n20\n8\n0\n0\n")

estado_lss = "0"

def _escrever_ultima_linha_adr(valor_str: str) -> None:
    """Grava valor_str ('1' ou '0') na última linha de ADR_LORA.txt."""
    os.makedirs(dir_nivel4, exist_ok=True)
    linhas = []
    if os.path.exists(arquivo_adr_lora):
        try:
            with open(arquivo_adr_lora, "r", encoding="utf-8") as f:
                linhas = [ln.rstrip("\r\n") for ln in f.readlines()]
        except Exception as e:
            print(f"[ADR] Aviso ao ler ADR_LORA.txt: {e}")

    # Remove linhas vazias finais para que a última linha seja de fato o valor de controle
    while linhas and linhas[-1].strip() == "":
        linhas.pop()

    if not linhas:
        linhas = [str(valor_str)]
    else:
        linhas[-1] = str(valor_str)

    with open(arquivo_adr_lora, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")


def adr_lora_esta_ativo() -> bool:
    """Retorna True apenas se a última linha não vazia de ADR_LORA.txt for '1'."""
    if not os.path.exists(arquivo_adr_lora):
        return False
    try:
        with open(arquivo_adr_lora, "r", encoding="utf-8") as f:
            linhas = [ln.strip() for ln in f.read().splitlines() if ln.strip() != ""]
        return bool(linhas and linhas[-1] == "1")
    except Exception:
        return False


def _parse_float_pt(val):
    """Converte strings com vírgula ou ponto decimal em float; retorna None se vazio/inválido."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    s = str(val).strip()
    if not s or s.lower() in ("none", "nan", "null", "--"):
        return None
    s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def ler_end_devices():
    """Lê a lista de End Devices cadastrados no CSV para popular o Dropdown."""
    end_devices = []
    if os.path.exists(arquivo_csv_end_devices):
        try:
            df_devices = pd.read_csv(arquivo_csv_end_devices)
            if "endereco_rede" in df_devices.columns:
                for val in df_devices["endereco_rede"]:
                    val_str = str(val).strip()
                    if val_str.startswith("0x") or val_str.startswith("0X"):
                        end_devices.append(int(val_str, 16))
                    elif val_str:
                        end_devices.append(int(float(val_str)))
        except Exception as e:
            print(f"[ERRO] Falha ao ler CSV de End Devices: {e}")

    # Também inclui IDs encontrados nos CSVs processados pelo N5
    if os.path.exists(dir_dados):
        for arq in os.listdir(dir_dados):
            if arq.lower().endswith(".csv") and "_" in arq:
                prefixo = arq.split("_", 1)[0].strip()
                if prefixo.isdigit():
                    end_devices.append(int(prefixo))

    if not end_devices:
        end_devices = [1]
    return sorted(list(set(end_devices)))


def localizar_csv_n5_mais_recente(dev_id=None):
    """Localiza o arquivo CSV gerado pelo N5 (<dev_id>_*.csv) mais recente em Dados_Processados."""
    if dev_id is None:
        try:
            dev_id = end_device_selecionado.get().strip()
        except Exception:
            dev_id = "1"

    if not os.path.exists(dir_dados):
        return None

    candidatos = []
    for nome in os.listdir(dir_dados):
        if not nome.lower().endswith(".csv"):
            continue
        if nome.lower() == "end_devices_net_par.csv":
            continue
        if dev_id and not nome.startswith(f"{dev_id}_"):
            continue
        caminho = os.path.join(dir_dados, nome)
        if os.path.isfile(caminho):
            try:
                mtime = os.path.getmtime(caminho)
            except OSError:
                mtime = 0.0
            candidatos.append((mtime, nome.lower(), caminho))

    if not candidatos:
        return None

    candidatos.sort()
    return candidatos[-1][2]


def carregar_df_n5(dev_id=None):
    """Carrega o DataFrame do CSV gerado pelo N5 (separador ';' e vírgula decimal)."""
    caminho_csv = localizar_csv_n5_mais_recente(dev_id)
    if not caminho_csv or not os.path.exists(caminho_csv):
        return None, None
    try:
        df = pd.read_csv(caminho_csv, sep=";", encoding="utf-8", dtype=str)
        if df.empty:
            return caminho_csv, None
        return caminho_csv, df
    except Exception as e:
        print(f"[N6] Erro ao ler CSV do N5 '{caminho_csv}': {e}")
        return caminho_csv, None


def _ultimo_valido(serie_floats):
    """Retorna o último valor numérico não-None de uma lista."""
    for v in reversed(serie_floats):
        if v is not None:
            return v
    return None


def get_tmp_path(nome_base):
    """Mantém compatibilidade para caminhos baseados no End Device selecionado."""
    dev_id = end_device_selecionado.get()
    return os.path.join(dir_dados, f"{dev_id}_{nome_base}")


# =============================================================================
# FUNÇÕES DE LEITURA (GPS)
# =============================================================================
def ler_gateway_gps():
    gw_lat, gw_lon, gw_alt = GW_LAT_DEFAULT, GW_LON_DEFAULT, GW_ALT_DEFAULT
    if os.path.exists(arquivo_gw_gps):
        try:
            with open(arquivo_gw_gps, "r", encoding="utf-8") as f:
                for linha in f:
                    if "=" in linha and not linha.strip().startswith("#"):
                        k, v = linha.split("=", 1)
                        k = k.strip().upper()
                        val = _parse_float_pt(v)
                        if val is not None:
                            if k in ("GW_LAT", "LATITUDE"):
                                gw_lat = val
                            elif k in ("GW_LON", "LONGITUDE"):
                                gw_lon = val
                            elif k in ("GW_ALT", "ALTITUDE"):
                                gw_alt = val
        except Exception:
            pass
    return gw_lat, gw_lon, gw_alt


def ler_ultimo_gps_por_id(dev_id):
    _, df = carregar_df_n5(str(dev_id))
    if df is not None and "DISTANCIA_GW_M" in df.columns:
        vals = [_parse_float_pt(x) for x in df["DISTANCIA_GW_M"]]
        return _ultimo_valido(vals)
    return None


def ler_ultimo_gps():
    """Lê a última posição GPS válida (LATITUDE, LONGITUDE, ALTITUDE, DISTANCIA_GW_M, TIMESTAMP, CONTADOR) do CSV do N5."""
    caminho_csv, df = carregar_df_n5()
    nome_arq = os.path.basename(caminho_csv) if caminho_csv else "--"
    if df is not None and all(c in df.columns for c in ("LATITUDE", "LONGITUDE", "ALTITUDE")):
        lats = [_parse_float_pt(x) for x in df["LATITUDE"]]
        lons = [_parse_float_pt(x) for x in df["LONGITUDE"]]
        alts = [_parse_float_pt(x) for x in df["ALTITUDE"]]
        dists = [_parse_float_pt(x) for x in df["DISTANCIA_GW_M"]] if "DISTANCIA_GW_M" in df.columns else [None] * len(df)
        ts_list = [str(x).strip() if pd.notna(x) else "" for x in df["TIMESTAMP"]] if "TIMESTAMP" in df.columns else [""] * len(df)
        cnt_list = [str(x).strip() if pd.notna(x) else "" for x in df["CONTADOR"]] if "CONTADOR" in df.columns else [""] * len(df)

        for idx in range(len(df) - 1, -1, -1):
            if lats[idx] is not None and lons[idx] is not None and alts[idx] is not None:
                return (lats[idx], lons[idx], alts[idx], dists[idx], ts_list[idx], cnt_list[idx], nome_arq)
    return None


def ler_parametros_propagacao_arquivo():
    p_tx, g_tx, g_rx, c, f_freq, lamb, s_rx, nrssi, nsnr = (
        17.0, 0.0, 0.0, 299792458.0, 903000000.0, 0.3319961, -136.0, 10, 10
    )
    if os.path.exists(arquivo_parametros_propagacao):
        try:
            with open(arquivo_parametros_propagacao, "r", encoding="utf-8") as f:
                for linha in f:
                    if "=" in linha and not linha.strip().startswith("#"):
                        k, v = linha.split("=", 1)
                        k = k.strip().upper()
                        val = _parse_float_pt(v)
                        if val is not None:
                            if k == "NRSSI_MED":
                                nrssi = max(1, int(val))
                            elif k == "NSNR_MED":
                                nsnr = max(1, int(val))
        except Exception:
            pass
    return p_tx, g_tx, g_rx, c, f_freq, lamb, s_rx, nrssi, nsnr


def salvar_parametros_propagacao_arquivo(nrssi_val, nsnr_val):
    p_tx, g_tx, g_rx, c, f_freq, lamb, s_rx, _, _ = ler_parametros_propagacao_arquivo()
    os.makedirs(dir_nivel4, exist_ok=True)
    try:
        with open(arquivo_parametros_propagacao, "w", encoding="utf-8") as f:
            f.write(
                f"P_TX = {p_tx}\nG_TX = {g_tx}\nG_RX = {g_rx}\nC = {c}\n"
                f"F = {f_freq}\nLAMBDA = {lamb}\nS_RX = {s_rx}\n"
                f"NRSSI_MED = {int(nrssi_val)}\nNSNR_MED = {int(nsnr_val)}\n"
            )
    except Exception:
        pass


# ===================== ATUALIZA GRÁFICOS (LORA - VIA CSV N5) =====================
def atualizar_grafico(ax_rssi_dl, ax_rssi_ul, ax_snr_dl, ax_snr_ul,
                      ax3, ax4, canvas_rssi, canvas_snr, canvas3, canvas4,
                      raiz, label_down, label_up, label_snr_down, label_snr_up,
                      label_psr, label_pkt_perdidos, label_taxa_teorica, label_taxa_calculada):

    rssi_down, rssi_up, snr_down, snr_up = [], [], [], []
    mm_rssi_down, mm_rssi_up, mm_snr_down, mm_snr_up = [], [], [], []
    std_r_dl, std_r_up, std_s_dl, std_s_up = [], [], [], []
    psr, pkt_perdidos, taxa_teorica, taxa_calculada = [], [], [], []

    _, df = carregar_df_n5()
    if df is not None:
        if "Pacotes_Perdidos" in df.columns:
            pkt_perdidos = [_parse_float_pt(x) for x in df["Pacotes_Perdidos"]]

        if len(df) > MAX_PONTOS:
            df = df.iloc[-MAX_PONTOS:]

        rssi_down = [_parse_float_pt(x) for x in df["RSSI_Downlink"]] if "RSSI_Downlink" in df.columns else []
        rssi_up = [_parse_float_pt(x) for x in df["RSSI_Uplink"]] if "RSSI_Uplink" in df.columns else []
        snr_down = [_parse_float_pt(x) for x in df["SNR_Downlink"]] if "SNR_Downlink" in df.columns else []
        snr_up = [_parse_float_pt(x) for x in df["SNR_Uplink"]] if "SNR_Uplink" in df.columns else []

        mm_rssi_down = [_parse_float_pt(x) for x in df["RSSI_DL_MM"]] if "RSSI_DL_MM" in df.columns else []
        mm_rssi_up = [_parse_float_pt(x) for x in df["RSSI_UL_MM"]] if "RSSI_UL_MM" in df.columns else []
        mm_snr_down = [_parse_float_pt(x) for x in df["SNR_DL_MM"]] if "SNR_DL_MM" in df.columns else []
        mm_snr_up = [_parse_float_pt(x) for x in df["SNR_UL_MM"]] if "SNR_UL_MM" in df.columns else []

        std_r_dl = [_parse_float_pt(x) for x in df["RSSI_DL_DesvPad"]] if "RSSI_DL_DesvPad" in df.columns else []
        std_r_up = [_parse_float_pt(x) for x in df["RSSI_UL_DesvPad"]] if "RSSI_UL_DesvPad" in df.columns else []
        std_s_dl = [_parse_float_pt(x) for x in df["SNR_DL_DesvPad"]] if "SNR_DL_DesvPad" in df.columns else []
        std_s_up = [_parse_float_pt(x) for x in df["SNR_UL_DesvPad"]] if "SNR_UL_DesvPad" in df.columns else []

        psr = [_parse_float_pt(x) for x in df["PSR_Acumulada"]] if "PSR_Acumulada" in df.columns else []
        taxa_teorica = [_parse_float_pt(x) for x in df["Taxa_Teorica_bps"]] if "Taxa_Teorica_bps" in df.columns else []
        taxa_calculada = [_parse_float_pt(x) for x in df["Taxa_Calculada_bps"]] if "Taxa_Calculada_bps" in df.columns else []

    ult_r_dl = _ultimo_valido(rssi_down)
    ult_r_up = _ultimo_valido(rssi_up)
    ult_mm_r_dl = _ultimo_valido(mm_rssi_down)
    ult_mm_r_up = _ultimo_valido(mm_rssi_up)
    ult_std_r_dl = _ultimo_valido(std_r_dl)
    ult_std_r_up = _ultimo_valido(std_r_up)

    ult_s_dl = _ultimo_valido(snr_down)
    ult_s_up = _ultimo_valido(snr_up)
    ult_mm_s_dl = _ultimo_valido(mm_snr_down)
    ult_mm_s_up = _ultimo_valido(mm_snr_up)
    ult_std_s_dl = _ultimo_valido(std_s_dl)
    ult_std_s_up = _ultimo_valido(std_s_up)

    ult_psr = _ultimo_valido(psr)
    ult_pkt_perdidos = _ultimo_valido(pkt_perdidos)
    ult_taxa_teor = _ultimo_valido(taxa_teorica)
    ult_taxa_calc = _ultimo_valido(taxa_calculada)

    label_down.config(
        text=(
            f"RSSI DL: {f'{ult_r_dl:.2f}' if ult_r_dl is not None else '--'} dBm     |     "
            f"Média Móvel: {f'{ult_mm_r_dl:.2f}' if ult_mm_r_dl is not None else '--'}     |     "
            f"Desvio Padrão: {f'{ult_std_r_dl:.2f}' if ult_std_r_dl is not None else '--'}"
        )
    )
    label_up.config(
        text=(
            f"RSSI UL: {f'{ult_r_up:.2f}' if ult_r_up is not None else '--'} dBm     |     "
            f"Média Móvel: {f'{ult_mm_r_up:.2f}' if ult_mm_r_up is not None else '--'}     |      "
            f"Desvio Padrão: {f'{ult_std_r_up:.2f}' if ult_std_r_up is not None else '--'}"
        )
    )

    label_snr_down.config(
        text=(
            f"SNR DL: {f'{ult_s_dl:.2f}' if ult_s_dl is not None else '--'} dB    |    "
            f"Média Móvel: {f'{ult_mm_s_dl:.2f}' if ult_mm_s_dl is not None else '--'}     |      "
            f"Desvio Padrão: {f'{ult_std_s_dl:.2f}' if ult_std_s_dl is not None else '--'}"
        )
    )
    label_snr_up.config(
        text=(
            f"SNR UL: {f'{ult_s_up:.2f}' if ult_s_up is not None else '--'} dB    |  "
            f"Média Móvel: {f'{ult_mm_s_up:.2f}' if ult_mm_s_up is not None else '--'}     |      "
            f"Desvio Padrão: {f'{ult_std_s_up:.2f}' if ult_std_s_up is not None else '--'}"
        )
    )

    label_psr.config(text=f"PSR atual: {round(ult_psr, 2)} %" if ult_psr is not None else "PSR atual: --")
    label_pkt_perdidos.config(
        text=f"Pacotes Perdidos: {int(round(ult_pkt_perdidos))}" if ult_pkt_perdidos is not None else "Pacotes Perdidos: --"
    )
    label_taxa_teorica.config(text=f"Taxa Teórica atual: {round(ult_taxa_teor, 3)} bps" if ult_taxa_teor is not None else "Taxa Teórica atual: --")
    label_taxa_calculada.config(text=f"Taxa Real atual: {round(ult_taxa_calc, 3)} bps" if ult_taxa_calc is not None else "Taxa Real atual: --")

    # =========================================================================
    # PLOTAGEM DE RSSI (DOWNLINK E UPLINK MAXIMIZADOS - 2 SUBPLOTS)
    # =========================================================================
    ax_rssi_dl.clear()
    ax_rssi_ul.clear()

    if rssi_down:
        valid_dl = [(i, v) for i, v in enumerate(rssi_down) if v is not None]
        if valid_dl:
            idx_r, vals_r = zip(*valid_dl)
            ax_rssi_dl.plot(idx_r, vals_r, label="RSSI DL", color=cor_rssi_down, linewidth=1.2)
        valid_mm_dl = [(i, v) for i, v in enumerate(mm_rssi_down) if v is not None]
        if valid_mm_dl:
            idx_mm, vals_mm = zip(*valid_mm_dl)
            ax_rssi_dl.plot(idx_mm, vals_mm, label="MM RSSI DL", linestyle="--", color="black")
        ax_rssi_dl.legend(loc='upper right', fontsize=8)
        ax_rssi_dl.set_title("RSSI Downlink & Média Móvel", fontsize=10, fontweight="bold")

    if rssi_up:
        valid_ul = [(i, v) for i, v in enumerate(rssi_up) if v is not None]
        if valid_ul:
            idx_r, vals_r = zip(*valid_ul)
            ax_rssi_ul.plot(idx_r, vals_r, label="RSSI UL", color=cor_rssi_up, linewidth=1.2)
        valid_mm_ul = [(i, v) for i, v in enumerate(mm_rssi_up) if v is not None]
        if valid_mm_ul:
            idx_mm, vals_mm = zip(*valid_mm_ul)
            ax_rssi_ul.plot(idx_mm, vals_mm, label="MM RSSI UL", linestyle="--", color="black")
        ax_rssi_ul.legend(loc='upper right', fontsize=8)
        ax_rssi_ul.set_title("RSSI Uplink & Média Móvel", fontsize=10, fontweight="bold")

    # =========================================================================
    # PLOTAGEM DE SNR (DOWNLINK E UPLINK MAXIMIZADOS - 2 SUBPLOTS)
    # =========================================================================
    ax_snr_dl.clear()
    ax_snr_ul.clear()

    if snr_down:
        valid_sdl = [(i, v) for i, v in enumerate(snr_down) if v is not None]
        if valid_sdl:
            idx_s, vals_s = zip(*valid_sdl)
            ax_snr_dl.plot(idx_s, vals_s, label="SNR DL", color=cor_snr_down, linewidth=1.2)
        valid_mms_dl = [(i, v) for i, v in enumerate(mm_snr_down) if v is not None]
        if valid_mms_dl:
            idx_mm, vals_mm = zip(*valid_mms_dl)
            ax_snr_dl.plot(idx_mm, vals_mm, label="MM SNR DL", linestyle="--", color="black")
        ax_snr_dl.legend(loc='upper right', fontsize=8)
        ax_snr_dl.set_title("SNR Downlink & Média Móvel", fontsize=10, fontweight="bold")

    if snr_up:
        valid_sul = [(i, v) for i, v in enumerate(snr_up) if v is not None]
        if valid_sul:
            idx_s, vals_s = zip(*valid_sul)
            ax_snr_ul.plot(idx_s, vals_s, label="SNR UL", color=cor_snr_up, linewidth=1.2)
        valid_mms_ul = [(i, v) for i, v in enumerate(mm_snr_up) if v is not None]
        if valid_mms_ul:
            idx_mm, vals_mm = zip(*valid_mms_ul)
            ax_snr_ul.plot(idx_mm, vals_mm, label="MM SNR UL", linestyle="--", color="black")
        ax_snr_ul.legend(loc='upper right', fontsize=8)
        ax_snr_ul.set_title("SNR Uplink & Média Móvel", fontsize=10, fontweight="bold")

    ax3.clear()
    ax4.clear()
    valid_psr = [(i, v) for i, v in enumerate(psr) if v is not None]
    if valid_psr:
        idx_p, vals_p = zip(*valid_psr)
        ax3.plot(idx_p, vals_p, label="PSR (%)", color=cor_psr)
        ax3.legend(loc='upper right', fontsize=8)
    ax3.set_title("Packet Success Rate - PSR", fontsize=9)

    valid_tt = [(i, v) for i, v in enumerate(taxa_teorica) if v is not None]
    valid_tc = [(i, v) for i, v in enumerate(taxa_calculada) if v is not None]
    if valid_tt:
        idx_t, vals_t = zip(*valid_tt)
        ax4.plot(idx_t, vals_t, label="Taxa Teórica", color=cor_taxa_teorica)
    if valid_tc:
        idx_c, vals_c = zip(*valid_tc)
        ax4.plot(idx_c, vals_c, label="Taxa Real", color=cor_taxa_calculada)
    if valid_tt or valid_tc:
        ax4.legend(loc='upper right', fontsize=8)
    ax4.set_title("Taxa de Canal LoRa", fontsize=9)

    canvas_rssi.draw()
    canvas_snr.draw()
    canvas3.draw()
    canvas4.draw()
    raiz.after(1500, atualizar_grafico, ax_rssi_dl, ax_rssi_ul,
               ax_snr_dl, ax_snr_ul, ax3, ax4,
               canvas_rssi, canvas_snr, canvas3, canvas4, raiz,
               label_down, label_up, label_snr_down, label_snr_up,
               label_psr, label_pkt_perdidos, label_taxa_teorica, label_taxa_calculada)


def salvar(fig_rssi, fig_snr, fig_psr=None, fig_taxa=None):
    arquivo = tkFileDialog.asksaveasfilename(defaultextension=".png")
    if arquivo:
        fig_rssi.savefig(arquivo.replace(".png", "_rssi.png"))
        fig_snr.savefig(arquivo.replace(".png", "_snr.png"))
        if fig_psr:
            fig_psr.savefig(arquivo.replace(".png", "_psr.png"))
        if fig_taxa:
            fig_taxa.savefig(arquivo.replace(".png", "_taxa.png"))


# =============================================================================
# INTERFACE PRINCIPAL
# =============================================================================
raiz = Tk()
raiz.title("LoRa - SURVEY DE REDE")
raiz.geometry("1350x980")
try:
    raiz.state('zoomed')
except Exception:
    pass

end_device_selecionado = StringVar(value="1")
lista_ids = [str(dev) for dev in ler_end_devices()]
_, _, _, _, _, _, _, nrssi_init, nsnr_init = ler_parametros_propagacao_arquivo()

notebook = ttk.Notebook(raiz)
notebook.pack(fill=BOTH, expand=True, padx=5, pady=5)

# =============================================================================
# ABA 1: RSSI (MAXIMIZADO COM 2 SUBPLOTS)
# =============================================================================
aba_gerencia_rssi = Frame(notebook, bg="#F0F0F0")
notebook.add(aba_gerencia_rssi, text="  📶 Survey LoRa - RSSI  ")

frame_ctrl_rssi = Frame(aba_gerencia_rssi, bg="#F0F0F0")
frame_ctrl_rssi.pack(fill="x", padx=10, pady=(5, 0))

Label(frame_ctrl_rssi, text="End Device (Nó Sensor):", font=("Arial", 9, "bold"), bg="#F0F0F0").pack(side="left", padx=(5, 3))
combo_devices_rssi = ttk.Combobox(
    frame_ctrl_rssi,
    textvariable=end_device_selecionado,
    values=lista_ids,
    state="readonly",
    width=8,
    font=("Arial", 9)
)
combo_devices_rssi.pack(side="left", padx=(0, 15))
if lista_ids:
    combo_devices_rssi.current(0)

Label(frame_ctrl_rssi, text="Janela Móvel RSSI (NRSSI_MED):", font=("Arial", 9, "bold"), bg="#F0F0F0").pack(side="left", padx=5)
entry_nrssi_med = Entry(frame_ctrl_rssi, width=6, font=("Arial", 10))
entry_nrssi_med.pack(side="left", padx=5)
entry_nrssi_med.insert(0, str(nrssi_init))
Button(frame_ctrl_rssi, text="💾 Salvar Janela RSSI", font=("Arial", 9), command=lambda: salvar_parametros_propagacao_arquivo(int(entry_nrssi_med.get()), nsnr_init)).pack(side="left", padx=5)

frame_labels_rssi = Frame(aba_gerencia_rssi, bg="#F0F0F0")
frame_labels_rssi.pack(fill="x", padx=10, pady=(5, 2))
label_down = Label(frame_labels_rssi, text="RSSI DL atual: --", font=("Arial", 9, "bold"), bg=cor_rssi_down, fg="white", relief="ridge", bd=3, pady=2)
label_down.pack(side="left", padx=5, fill="x", expand=True)
label_up = Label(frame_labels_rssi, text="RSSI UL atual: --", font=("Arial", 9, "bold"), bg=cor_rssi_up, fg="white", relief="ridge", bd=3, pady=2)
label_up.pack(side="left", padx=5, fill="x", expand=True)
Button(frame_labels_rssi, text="Salvar Gráficos RSSI", command=lambda: salvar(fig_rssi, fig_snr)).pack(side="right", padx=5)

frame_rssi_sub = Frame(aba_gerencia_rssi)
frame_rssi_sub.pack(fill="both", expand=True, padx=10, pady=2)
fig_rssi = Figure(figsize=(10, 6))
ax_rssi_dl = fig_rssi.add_subplot(211)
ax_rssi_ul = fig_rssi.add_subplot(212, sharex=ax_rssi_dl)
fig_rssi.tight_layout()
canvas_rssi = FigureCanvasTkAgg(fig_rssi, master=frame_rssi_sub)
canvas_rssi.get_tk_widget().pack(fill="both", expand=True)

# =============================================================================
# ABA 2: SNR (MAXIMIZADO COM 2 SUBPLOTS)
# =============================================================================
aba_gerencia_snr = Frame(notebook, bg="#F0F0F0")
notebook.add(aba_gerencia_snr, text="  Survey LoRa - SNR  ")

frame_ctrl_snr = Frame(aba_gerencia_snr, bg="#F0F0F0")
frame_ctrl_snr.pack(fill="x", padx=10, pady=(5, 0))

Label(frame_ctrl_snr, text="End Device (Nó Sensor):", font=("Arial", 9, "bold"), bg="#F0F0F0").pack(side="left", padx=(5, 3))
combo_devices_snr = ttk.Combobox(
    frame_ctrl_snr,
    textvariable=end_device_selecionado,
    values=lista_ids,
    state="readonly",
    width=8,
    font=("Arial", 9)
)
combo_devices_snr.pack(side="left", padx=(0, 15))
if lista_ids:
    combo_devices_snr.current(0)

Label(frame_ctrl_snr, text="Janela Móvel SNR (NSNR_MED):", font=("Arial", 9, "bold"), bg="#F0F0F0").pack(side="left", padx=5)
entry_nsnr_med = Entry(frame_ctrl_snr, width=6, font=("Arial", 10))
entry_nsnr_med.pack(side="left", padx=5)
entry_nsnr_med.insert(0, str(nsnr_init))
Button(frame_ctrl_snr, text="💾 Salvar Janela SNR", font=("Arial", 9), command=lambda: salvar_parametros_propagacao_arquivo(nrssi_init, int(entry_nsnr_med.get()))).pack(side="left", padx=5)

frame_labels_snr = Frame(aba_gerencia_snr, bg="#F0F0F0")
frame_labels_snr.pack(fill="x", padx=10, pady=(5, 2))
label_snr_down = Label(frame_labels_snr, text="SNR DL atual: --", font=("Arial", 9, "bold"), bg=cor_snr_down, fg="white", relief="ridge", bd=3, pady=2)
label_snr_down.pack(side="left", padx=5, fill="x", expand=True)
label_snr_up = Label(frame_labels_snr, text="SNR UL atual: --", font=("Arial", 9, "bold"), bg=cor_snr_up, fg="white", relief="ridge", bd=3, pady=2)
label_snr_up.pack(side="left", padx=5, fill="x", expand=True)
Button(frame_labels_snr, text="Salvar Gráficos SNR", command=lambda: salvar(fig_rssi, fig_snr)).pack(side="right", padx=5)

frame_snr_sub = Frame(aba_gerencia_snr)
frame_snr_sub.pack(fill="both", expand=True, padx=10, pady=2)
fig_snr = Figure(figsize=(10, 6))
ax_snr_dl = fig_snr.add_subplot(211)
ax_snr_ul = fig_snr.add_subplot(212, sharex=ax_snr_dl)
fig_snr.tight_layout()
canvas_snr = FigureCanvasTkAgg(fig_snr, master=frame_snr_sub)
canvas_snr.get_tk_widget().pack(fill="both", expand=True)

# =============================================================================
# ABA 3: PSR - Data rate
# =============================================================================
aba_taxas = Frame(notebook, bg="#F0F0F0")
notebook.add(aba_taxas, text="  📊 PSR - Data rate  ")

frame_ctrl_psr = Frame(aba_taxas, bg="#F0F0F0")
frame_ctrl_psr.pack(fill="x", padx=10, pady=(5, 0))

Label(frame_ctrl_psr, text="End Device (Nó Sensor):", font=("Arial", 9, "bold"), bg="#F0F0F0").pack(side="left", padx=(5, 3))
combo_devices_psr = ttk.Combobox(
    frame_ctrl_psr,
    textvariable=end_device_selecionado,
    values=lista_ids,
    state="readonly",
    width=8,
    font=("Arial", 9)
)
combo_devices_psr.pack(side="left", padx=(0, 15))
if lista_ids:
    combo_devices_psr.current(0)

frame_label_psr = Frame(aba_taxas, bg="#F0F0F0")
frame_label_psr.pack(fill="x", padx=10, pady=(5, 5))
label_psr = Label(frame_label_psr, text="PSR atual: --", font=("Arial", 9, "bold"), bg=cor_psr, fg="white", relief="ridge", bd=3, width=18, pady=4)
label_psr.pack(side="left", padx=5)
label_pkt_perdidos = Label(frame_label_psr, text="Pacotes Perdidos: --", font=("Arial", 9, "bold"), bg=cor_pkt_perdidos, fg="white", relief="ridge", bd=3, width=22, pady=4)
label_pkt_perdidos.pack(side="left", padx=5)
Button(frame_label_psr, text="Salvar Gráficos", command=lambda: salvar(fig_rssi, fig_snr, fig3, fig4)).pack(side="right", pady=5)

frame_psr = Frame(aba_taxas)
frame_psr.pack(fill="both", expand=True, padx=10, pady=5)
fig3 = Figure(figsize=(10, 1.8))
ax3 = fig3.add_subplot(111)
canvas3 = FigureCanvasTkAgg(fig3, master=frame_psr)
canvas3.get_tk_widget().pack(fill="both", expand=True)

frame_labels_taxa = Frame(aba_taxas, bg="#F0F0F0")
frame_labels_taxa.pack(fill="x", padx=10, pady=(10, 5))
label_taxa_teorica = Label(frame_labels_taxa, text="Taxa Teórica atual: --", font=("Arial", 9, "bold"), bg=cor_taxa_teorica, fg="white", relief="ridge", bd=3, width=25, pady=4)
label_taxa_teorica.pack(side="left", padx=5)
label_taxa_calculada = Label(frame_labels_taxa, text="Taxa Real atual: --", font=("Arial", 9, "bold"), bg=cor_taxa_calculada, fg="white", relief="ridge", bd=3, width=25, pady=4)
label_taxa_calculada.pack(side="left", padx=5)

frame_taxa = Frame(aba_taxas)
frame_taxa.pack(fill="both", expand=True, padx=10, pady=5)
fig4 = Figure(figsize=(10, 1.8))
ax4 = fig4.add_subplot(111)
canvas4 = FigureCanvasTkAgg(fig4, master=frame_taxa)
canvas4.get_tk_widget().pack(fill="both", expand=True)

# =============================================================================
# ABA 4: Configurador do Gateway LoRa (Painel Esquerdo + GPS & Gateway à Direita)
# =============================================================================
aba_gerencia = Frame(notebook, bg="#F0F0F0")
notebook.add(aba_gerencia, text="  📡 Configurador do Gateway LoRa ")

reg_parametrizacao = Frame(master=aba_gerencia, borderwidth=1, relief='sunken', bg="#F0F0F0")
reg_parametrizacao.place(x=10, y=10, width=300, height=115)

Label(reg_parametrizacao, font=("Arial", 14, "bold"), text="Rede LoRa", padx=5, pady=5, bg="#F0F0F0").pack(side=TOP, anchor="n")

status_texto_ger = StringVar()
status_texto_ger.set("LoRa Site Survey - COMANDO PARADO")
label_status_ger = Label(reg_parametrizacao, textvariable=status_texto_ger, font=("Arial", 10, "bold"), fg="red", bg="#F0F0F0")
label_status_ger.place(x=15, y=50)

status_texto_ger2 = StringVar()
status_texto_ger2.set("LoRa Site Survey - ESTADO PARADO")
label_status_ger2 = Label(reg_parametrizacao, textvariable=status_texto_ger2, font=("Arial", 10, "bold"), fg="red", bg="#F0F0F0")
label_status_ger2.place(x=15, y=78)

reg_estatisticas = Frame(master=aba_gerencia, borderwidth=1, relief='sunken', bg="#F0F0F0")
reg_estatisticas.place(x=10, y=135, width=300, relheight=1.0, height=-145)

Label(reg_estatisticas, font=("Arial", 12, "bold"), text="RSSI / SNR / PSR (DL / UL)", bg="#F0F0F0").pack(side=TOP, anchor="n", pady=(6, 4))
texto_estatisticas = Text(reg_estatisticas, font=("Consolas", 9), bg="white", fg="black", wrap="none", relief="flat", state="disabled")
texto_estatisticas.pack(side=TOP, fill="both", expand=True, padx=6, pady=(0, 6))


def _fmt(valor, unidade=""):
    return ("{:.2f}".format(valor) + (" " + unidade if unidade else "")) if valor is not None else "--"


def atualizar_texto_estatisticas():
    _, df = carregar_df_n5()

    rssi_dl_at = rssi_ul_at = snr_dl_at = snr_ul_at = None
    rssi_dl_min = rssi_dl_max = rssi_ul_min = rssi_ul_max = None
    rssi_dl_mm = rssi_ul_mm = rssi_dl_std = rssi_ul_std = None
    snr_dl_min = snr_dl_max = snr_ul_min = snr_ul_max = None
    snr_dl_mm = snr_ul_mm = snr_dl_std = snr_ul_std = None
    psr_atual = None
    taxa_calc_atual = None

    if df is not None and not df.empty:
        if "RSSI_Downlink" in df.columns:
            rssi_dl_at = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_Downlink"]])
        if "RSSI_Uplink" in df.columns:
            rssi_ul_at = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_Uplink"]])
        if "SNR_Downlink" in df.columns:
            snr_dl_at = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_Downlink"]])
        if "SNR_Uplink" in df.columns:
            snr_ul_at = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_Uplink"]])

        if "RSSI_DL_Min" in df.columns:
            rssi_dl_min = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_DL_Min"]])
        if "RSSI_DL_Max" in df.columns:
            rssi_dl_max = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_DL_Max"]])
        if "RSSI_DL_MM" in df.columns:
            rssi_dl_mm = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_DL_MM"]])
        if "RSSI_DL_DesvPad" in df.columns:
            rssi_dl_std = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_DL_DesvPad"]])

        if "RSSI_UL_Min" in df.columns:
            rssi_ul_min = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_UL_Min"]])
        if "RSSI_UL_Max" in df.columns:
            rssi_ul_max = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_UL_Max"]])
        if "RSSI_UL_MM" in df.columns:
            rssi_ul_mm = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_UL_MM"]])
        if "RSSI_UL_DesvPad" in df.columns:
            rssi_ul_std = _ultimo_valido([_parse_float_pt(x) for x in df["RSSI_UL_DesvPad"]])

        if "SNR_DL_Min" in df.columns:
            snr_dl_min = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_DL_Min"]])
        if "SNR_DL_Max" in df.columns:
            snr_dl_max = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_DL_Max"]])
        if "SNR_DL_MM" in df.columns:
            snr_dl_mm = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_DL_MM"]])
        if "SNR_DL_DesvPad" in df.columns:
            snr_dl_std = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_DL_DesvPad"]])

        if "SNR_UL_Min" in df.columns:
            snr_ul_min = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_UL_Min"]])
        if "SNR_UL_Max" in df.columns:
            snr_ul_max = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_UL_Max"]])
        if "SNR_UL_MM" in df.columns:
            snr_ul_mm = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_UL_MM"]])
        if "SNR_UL_DesvPad" in df.columns:
            snr_ul_std = _ultimo_valido([_parse_float_pt(x) for x in df["SNR_UL_DesvPad"]])

        if "PSR_Acumulada" in df.columns:
            psr_atual = _ultimo_valido([_parse_float_pt(x) for x in df["PSR_Acumulada"]])
        if "Taxa_Calculada_bps" in df.columns:
            taxa_calc_atual = _ultimo_valido([_parse_float_pt(x) for x in df["Taxa_Calculada_bps"]])

    linhas_texto = [
        f"Nó Sensor selecionado: {end_device_selecionado.get()}",
        "",
        "=== RSSI (dBm) ===",
        "Downlink:",
        f"  atual {_fmt(rssi_dl_at):>10}",
        f"  min   {_fmt(rssi_dl_min):>10}   max {_fmt(rssi_dl_max):>10}",
        f"  média {_fmt(rssi_dl_mm):>10}   std {_fmt(rssi_dl_std):>10}",
        "Uplink:",
        f"  atual {_fmt(rssi_ul_at):>10}",
        f"  min   {_fmt(rssi_ul_min):>10}   max {_fmt(rssi_ul_max):>10}",
        f"  média {_fmt(rssi_ul_mm):>10}   std {_fmt(rssi_ul_std):>10}",
        "",
        "=== SNR (dB) ===",
        "Downlink:",
        f"  atual {_fmt(snr_dl_at):>10}",
        f"  min   {_fmt(snr_dl_min):>10}   max {_fmt(snr_dl_max):>10}",
        f"  média {_fmt(snr_dl_mm):>10}   std {_fmt(snr_dl_std):>10}",
        "Uplink:",
        f"  atual {_fmt(snr_ul_at):>10}",
        f"  min   {_fmt(snr_ul_min):>10}   max {_fmt(snr_ul_max):>10}",
        f"  média {_fmt(snr_ul_mm):>10}   std {_fmt(snr_ul_std):>10}",
        "",
        "=== PSR atual === " f"    {_fmt(psr_atual, '%'):>10}",
        "",
        "=== Taxa Real atual ===" f"  {_fmt(taxa_calc_atual, 'bps'):>10}"
    ]

    texto_estatisticas.config(state="normal")
    texto_estatisticas.delete("1.0", "end")
    texto_estatisticas.insert("1.0", "\n".join(linhas_texto))
    texto_estatisticas.config(state="disabled")

    path_param = os.path.join(dir_nivel4, 'cmd_lora.txt')
    if os.path.exists(path_param):
        try:
            with open(path_param, 'r', encoding="utf-8") as f:
                linhas = [linha.strip() for linha in f.readlines()]
            cmd_lss = linhas[0] if len(linhas) > 0 else "0"
            estado_lss = linhas[1] if len(linhas) > 1 else "0"
            mensagens_cmd = {
                "0": ("TESTE PARADO", "red"),
                "1": ("CMD CONFIG RADIO", "blue"),
                "3": ("CMD TESTE ENLACE", "blue"),
                "4": ("LSS EM ANDAMENTO", "green"),
                "5": ("ENVIA ÚLTIMO PKT", "green"),
                "10": ("CMD GATEWAY MAX", "blue"),
            }
            if cmd_lss in mensagens_cmd:
                status_texto_ger.set(f"LoRa Site Survey - {mensagens_cmd[cmd_lss][0]}")
                label_status_ger.config(fg=mensagens_cmd[cmd_lss][1])
            mensagens_est = {
                "0": ("ESTADO PARADO", "red"),
                "1": ("ERRO CONFIG RADIO", "blue"),
                "3": ("RADIO CONFIGURADO", "blue"),
                "4": ("TESTE ENLACE OK", "blue"),
                "5": ("ÚLTIMO PKT UL OK", "green"),
                "6": ("PACOTE UL RECEBIDO", "green"),
                "10": ("GATEWAY MAX OK", "blue"),
            }
            if estado_lss in mensagens_est:
                status_texto_ger2.set(f"LoRa Site Survey - {mensagens_est[estado_lss][0]}")
                label_status_ger2.config(fg=mensagens_est[estado_lss][1])
        except Exception:
            pass
    raiz.after(REFRESH_MS, atualizar_texto_estatisticas)


atualizar_texto_estatisticas()


# =============================================================================
# ÁREA DIREITA DA 4ª ABA: GPS & GATEWAY
# =============================================================================
class PainelGPSGateway:
    def __init__(self, parent, raiz):
        self.parent = parent
        self.root = raiz
        self.node_lat, self.node_lon, self.node_alt, self.distancia = None, None, None, None
        self.container = Frame(master=parent, borderwidth=1, relief='sunken', bg="#F0F0F0")
        self.container.place(x=320, y=10, relwidth=1.0, width=-330, relheight=1.0, height=-20)
        self.criar_widgets()
        self.carregar_dados_gateway_iniciais()
        self.atualizar_dados_loop()

    def criar_widgets(self):
        Label(
            self.container,
            font=("Arial", 14, "bold"),
            text="GPS & Posição do Gateway",
            bg="#F0F0F0"
        ).pack(side=TOP, anchor="w", padx=15, pady=(12, 4))

        self.lbl_origem_gps = Label(
            self.container,
            text="Fonte de dados: aguardando CSV do N5...",
            font=("Arial", 9),
            fg="gray30",
            bg="#F0F0F0"
        )
        self.lbl_origem_gps.pack(side=TOP, anchor="w", padx=15, pady=(0, 8))

        frame_gw = ttk.LabelFrame(self.container, text=" Configuração do Gateway Fixo ", padding=12)
        frame_gw.pack(fill="x", padx=15, pady=8)
        grid_gw = ttk.Frame(frame_gw)
        grid_gw.pack(fill="x")

        ttk.Label(grid_gw, text="Latitude:").grid(row=0, column=0, sticky="w", pady=3)
        self.entry_gw_lat = ttk.Entry(grid_gw, width=24)
        self.entry_gw_lat.grid(row=0, column=1, sticky="w", padx=8, pady=3)

        ttk.Label(grid_gw, text="Longitude:").grid(row=1, column=0, sticky="w", pady=3)
        self.entry_gw_lon = ttk.Entry(grid_gw, width=24)
        self.entry_gw_lon.grid(row=1, column=1, sticky="w", padx=8, pady=3)

        ttk.Label(grid_gw, text="Altitude (m):").grid(row=2, column=0, sticky="w", pady=3)
        self.entry_gw_alt = ttk.Entry(grid_gw, width=24)
        self.entry_gw_alt.grid(row=2, column=1, sticky="w", padx=8, pady=3)

        ttk.Button(frame_gw, text="💾 Salvar Gateway", command=self.salvar_gateway).pack(anchor="e", pady=(8, 0))

        frame_node = ttk.LabelFrame(self.container, text=" Nó Sensor (Última Posição Válida) ", padding=12)
        frame_node.pack(fill="x", padx=15, pady=8)
        self.lbl_node_lat = ttk.Label(frame_node, text="Latitude: --", font=("Arial", 10))
        self.lbl_node_lat.pack(anchor="w", pady=2)
        self.lbl_node_lon = ttk.Label(frame_node, text="Longitude: --", font=("Arial", 10))
        self.lbl_node_lon.pack(anchor="w", pady=2)
        self.lbl_node_alt = ttk.Label(frame_node, text="Altitude: --", font=("Arial", 10))
        self.lbl_node_alt.pack(anchor="w", pady=2)
        self.lbl_node_meta = ttk.Label(frame_node, text="Última leitura válida: --", font=("Arial", 9))
        self.lbl_node_meta.pack(anchor="w", pady=(4, 0))

        frame_dist = ttk.LabelFrame(self.container, text=" Enlace ", padding=10)
        frame_dist.pack(fill="x", padx=15, pady=8)
        self.lbl_distancia = ttk.Label(
            frame_dist,
            text="Distância de Enlace: --",
            font=("Arial", 12, "bold"),
            foreground="#0055A5"
        )
        self.lbl_distancia.pack(anchor="center")

        frame_botoes = ttk.Frame(self.container, padding=10)
        frame_botoes.pack(fill="x", padx=15, pady=8)
        ttk.Button(frame_botoes, text="🗺️ Abrir no Google Maps", command=self.abrir_maps).pack(
            side="left", expand=True, fill="x", padx=5
        )
        ttk.Button(frame_botoes, text="🔄 Recarregar Dados", command=self.recarregar_tudo).pack(
            side="right", expand=True, fill="x", padx=5
        )

    def carregar_dados_gateway_iniciais(self):
        gw_lat, gw_lon, gw_alt = ler_gateway_gps()
        self.entry_gw_lat.delete(0, END)
        self.entry_gw_lat.insert(0, f"{gw_lat:.6f}")
        self.entry_gw_lon.delete(0, END)
        self.entry_gw_lon.insert(0, f"{gw_lon:.6f}")
        self.entry_gw_alt.delete(0, END)
        self.entry_gw_alt.insert(0, f"{gw_alt:.1f}")

    def salvar_gateway(self):
        try:
            lat = float(self.entry_gw_lat.get().strip().replace(",", "."))
            lon = float(self.entry_gw_lon.get().strip().replace(",", "."))
            alt = float(self.entry_gw_alt.get().strip().replace(",", "."))
            os.makedirs(dir_nivel4, exist_ok=True)
            with open(arquivo_gw_gps, "w", encoding="utf-8") as f:
                f.write(f"GW_LAT = {lat:.6f}\nGW_LON = {lon:.6f}\nGW_ALT = {alt:.1f}\n")
            messagebox.showinfo("Sucesso", f"Coordenadas do Gateway salvas em:\n{arquivo_gw_gps}")
        except ValueError:
            messagebox.showerror("Erro de Validação", "Insira valores numéricos válidos.")

    def atualizar_dados_loop(self):
        dados_node = ler_ultimo_gps()
        if dados_node:
            self.node_lat, self.node_lon, self.node_alt, self.distancia, ts_v, cnt_v, nome_arq = dados_node
            self.lbl_origem_gps.config(text=f"Fonte de dados: {nome_arq}")
            self.lbl_node_lat.config(text=f"Latitude: {self.node_lat:.6f}°")
            self.lbl_node_lon.config(text=f"Longitude: {self.node_lon:.6f}°")
            self.lbl_node_alt.config(text=f"Altitude: {self.node_alt:.1f} m")
            meta_txt = f"Contador: {cnt_v or '--'} | Timestamp: {ts_v or '--'}"
            self.lbl_node_meta.config(text=f"Última leitura válida: {meta_txt}")
            self.lbl_distancia.config(
                text=f"Distância de Enlace: {self.distancia:.2f} m" if self.distancia is not None else "Distância de Enlace: N/A"
            )
        else:
            caminho_csv, _ = carregar_df_n5()
            self.lbl_origem_gps.config(
                text=f"Fonte de dados: {os.path.basename(caminho_csv)}" if caminho_csv else "Fonte de dados: aguardando CSV do N5..."
            )
        self.root.after(2000, self.atualizar_dados_loop)

    def recarregar_tudo(self):
        self.carregar_dados_gateway_iniciais()
        self.atualizar_dados_loop()

    def abrir_maps(self):
        try:
            gw_lat = float(self.entry_gw_lat.get().replace(",", "."))
            gw_lon = float(self.entry_gw_lon.get().replace(",", "."))
            if self.node_lat is not None and self.node_lon is not None:
                webbrowser.open(
                    f"https://www.google.com/maps/dir/?api=1&origin={gw_lat},{gw_lon}&destination={self.node_lat},{self.node_lon}"
                )
        except ValueError:
            pass


painel_gps_aba4 = PainelGPSGateway(aba_gerencia, raiz)

# =============================================================================
# ABA 5: CADASTRO DE END DEVICES E PARÂMETROS DE RÁDIO
# =============================================================================
aba_end_devices = Frame(notebook, bg="#F0F0F0")
notebook.add(aba_end_devices, text="  💻 Nó Sensores (End Devices)  ")

ultima_modificacao_csv = 0

frame_tabela_ed = Frame(aba_end_devices, bg="#F0F0F0")
frame_tabela_ed.pack(side=LEFT, fill=BOTH, expand=True, padx=20, pady=20)

Label(frame_tabela_ed, text="End Devices Cadastrados no CSV", font=("Arial", 14, "bold"), bg="#F0F0F0").pack(pady=(0, 10))

colunas_ed = (
    "endereco_rede", "spreading_factor", "bandwidth", "coding_rate", "potencia_tx",
    "spreading_factor_new", "bandwidth_new", "coding_rate_new", "potencia_tx_new",
    "comando_radio", "comando_radio_st"
)
tabela_ed = ttk.Treeview(frame_tabela_ed, columns=colunas_ed, show="headings", height=20)

tabela_ed.heading("endereco_rede", text="ID da Rede")
tabela_ed.heading("spreading_factor", text="Spreading Factor")
tabela_ed.heading("bandwidth", text="Bandwidth KHz")
tabela_ed.heading("coding_rate", text="Coding Rate")
tabela_ed.heading("potencia_tx", text="Potência Tx")
tabela_ed.heading("spreading_factor_new", text="Config SF")
tabela_ed.heading("bandwidth_new", text="Config BW KHz")
tabela_ed.heading("coding_rate_new", text="Config CR")
tabela_ed.heading("potencia_tx_new", text="Config P TX")
tabela_ed.heading("comando_radio", text="Cmd LoRa")
tabela_ed.heading("comando_radio_st", text="St Cmd LoRa")

for col in colunas_ed:
    tabela_ed.column(col, anchor="center", width=60)

tabela_ed.pack(side=LEFT, fill=BOTH, expand=True)

scroll_ed = ttk.Scrollbar(frame_tabela_ed, orient="vertical", command=tabela_ed.yview)
tabela_ed.configure(yscrollcommand=scroll_ed.set)
scroll_ed.pack(side=RIGHT, fill=Y)

frame_controles_ed = Frame(aba_end_devices, bg="#F0F0F0", width=350)
frame_controles_ed.pack(side=RIGHT, fill=Y, padx=20, pady=20)

Label(frame_controles_ed, text="Gerenciar End Devices", font=("Arial", 14, "bold"), bg="#F0F0F0").pack(pady=(0, 10))


def criar_campo(texto):
    Label(frame_controles_ed, text=texto, bg="#F0F0F0", font=("Arial", 10, "bold")).pack(anchor="w", pady=(3, 0))
    entry = Entry(frame_controles_ed, font=("Arial", 11))
    entry.pack(fill=X, pady=(0, 3))
    return entry


entry_ed_id = criar_campo("Endereço de Rede (ID Nó Sensor): *")


def adicionar_ed():
    novo_id = entry_ed_id.get().strip()
    sf, bw, cr, ptx = 12, 125, 8, 20
    sf_new, bw_new, cr_new, ptx_new = 12, 125, 8, 20
    cmd_lora, st_cmd_lora = 4, 4

    if novo_id:
        tabela_ed.insert("", "end", values=(novo_id, sf, bw, cr, ptx, sf_new, bw_new, cr_new, ptx_new, cmd_lora, st_cmd_lora))
        entry_ed_id.delete(0, END)
        salvar_ed(silencioso=True)
    else:
        messagebox.showwarning("Aviso", "O Endereço de Rede (ID) é obrigatório.")


def excluir_ed():
    selecionados = tabela_ed.selection()
    if not selecionados:
        messagebox.showwarning("Aviso", "Selecione um End Device na tabela para excluir.")
        return
    for item in selecionados:
        tabela_ed.delete(item)
    salvar_ed(silencioso=True)


def salvar_ed(silencioso=False):
    global ultima_modificacao_csv
    dados_para_salvar = []

    for item in tabela_ed.get_children():
        valores = tabela_ed.item(item, 'values')
        dados_para_salvar.append({
            "endereco_rede": valores[0],
            "spreading_factor": valores[1],
            "bandwidth": valores[2],
            "coding_rate": valores[3],
            "potencia_tx": valores[4],
            "spreading_factor_new": valores[5],
            "bandwidth_new": valores[6],
            "coding_rate_new": valores[7],
            "potencia_tx_new": valores[8],
            "comando_radio": valores[9],
            "comando_radio_st": valores[10]
        })

    df_salvar = pd.DataFrame(dados_para_salvar, columns=colunas_ed)
    try:
        df_salvar.to_csv(arquivo_csv_end_devices, index=False)
        if os.path.exists(arquivo_csv_end_devices):
            ultima_modificacao_csv = os.path.getmtime(arquivo_csv_end_devices)

        if not silencioso:
            messagebox.showinfo("Sucesso", f"End Devices salvos com sucesso em:\n{arquivo_csv_end_devices}")

        lista_atualizada = [str(dev) for dev in ler_end_devices()]
        combo_devices_rssi['values'] = lista_atualizada
        combo_devices_snr['values'] = lista_atualizada
        combo_devices_psr['values'] = lista_atualizada
        if lista_atualizada and end_device_selecionado.get() not in lista_atualizada:
            combo_devices_rssi.current(0)
            combo_devices_snr.current(0)
            combo_devices_psr.current(0)
    except Exception as e:
        if not silencioso:
            messagebox.showerror("Erro", f"Erro ao salvar arquivo CSV: {e}")


Button(frame_controles_ed, text="➕ Adicionar à Lista", font=("Arial", 11), command=adicionar_ed).pack(fill=X, pady=3)
Button(frame_controles_ed, text="❌ Excluir Selecionado", font=("Arial", 11), command=excluir_ed).pack(fill=X, pady=3)

Label(frame_controles_ed, text="----------------------------------------", bg="#F0F0F0", fg="gray").pack(pady=5)
Button(frame_controles_ed, text="💾 Salvar Alterações no Arquivo", font=("Arial", 11, "bold"), bg="#4CAF50", fg="white", command=lambda: salvar_ed(silencioso=False)).pack(fill=X, pady=5)
Label(frame_controles_ed, text="----------------------------------------", bg="#F0F0F0", fg="gray").pack(pady=5)

Label(frame_controles_ed, text="Modificar os Parâmetros de Rádio LoRa", bg="#F0F0F0", fg="black", font=(None, 11, "bold")).pack(pady=5)

entry_ed_sf = criar_campo("Spreading Factor [7 a 12] (SF):")
entry_ed_sf.insert(0, "12")
entry_ed_bw = criar_campo("Bandwidth [125 | 250 | 500 KHz] (BW):")
entry_ed_bw.insert(0, "125")
entry_ed_cr = criar_campo("Coding Rate [5 a 8] (CR):")
entry_ed_cr.insert(0, "8")
entry_ed_ptx = criar_campo("Potência TX [2 a 20 dBm]:")
entry_ed_ptx.insert(0, "14")


def modificar_radio_lora():


    if adr_lora_esta_ativo():
        atualizar_estado_botoes_radio()
        return
    
    selecionados = tabela_ed.selection()
    if not selecionados:
        messagebox.showwarning("Aviso", "Selecione um End Device na tabela para reconfigurar.")
        return

    sf_str = entry_ed_sf.get().strip()
    bw_str = entry_ed_bw.get().strip()
    cr_str = entry_ed_cr.get().strip()
    ptx_str = entry_ed_ptx.get().strip()

    if not (sf_str and bw_str and cr_str and ptx_str):
        messagebox.showwarning("Aviso", "Preencha todos os campos de parâmetro de Rádio.")
        return

    try:
        sf_val, bw_val, cr_val, ptx_val = int(sf_str), int(bw_str), int(cr_str), int(ptx_str)
        if not (7 <= sf_val <= 12):
            messagebox.showerror("Valor Invalido", "O Spreading Factor (SF) deve estar entre 7 e 12.")
            return
        if bw_val not in (125, 250, 500):
            messagebox.showerror("Valor Invalido", "O Bandwidth (BW) deve ser exatamente 125, 250 ou 500 KHz.")
            return
        if not (5 <= cr_val <= 8):
            messagebox.showerror("Valor Invalido", "O Coding Rate (CR) deve estar entre 5 e 8.")
            return
        if not (2 <= ptx_val <= 20):
            messagebox.showerror("Valor Invalido", "A Potência TX deve estar entre 2 e 20 dBm.")
            return
    except ValueError:
        messagebox.showerror("Erro de Formato", "Todos os campos de rádio devem conter valores numéricos inteiros.")
        return

    for item in selecionados:
        vals = list(tabela_ed.item(item, 'values'))
        vals[5], vals[6], vals[7], vals[8], vals[9] = str(sf_val), str(bw_val), str(cr_val), str(ptx_val), 1
        tabela_ed.item(item, values=tuple(vals))

    salvar_ed(silencioso=False)


btn_modificar_radio = Button(frame_controles_ed, text="📡 Modificar Rádio LoRa", font=("Arial", 11, "bold"), bg="#2196F3", fg="white", state="disabled", command=modificar_radio_lora)
btn_modificar_radio.pack(fill=X, pady=8)


def recuperar_enlace_lrc():
    selecionados = tabela_ed.selection()
    if not selecionados:
        messagebox.showwarning("Aviso", "Selecione um End Device na tabela para recuperar o enlace.")
        return

    for item in selecionados:
        vals = list(tabela_ed.item(item, 'values'))
        vals[1] = "12"
        vals[2] = "125"
        vals[3] = "8"
        vals[4] = "14"
        vals[5] = "12"
        vals[6] = "125"
        vals[7] = "8"
        vals[8] = "14"
        vals[9] = "1"
        tabela_ed.item(item, values=tuple(vals))

    salvar_ed(silencioso=False)
    messagebox.showinfo("Sucesso", "Enlace LRC recuperado com sucesso para o(s) nó(s) selecionado(s)!")


btn_recuperar_lrc = Button(frame_controles_ed, text="🔄 Recuperar Enlace LRC", font=("Arial", 11, "bold"), bg="#FF9800", fg="white", state="disabled", command=recuperar_enlace_lrc)
btn_recuperar_lrc.pack(fill=X, pady=8)

adr_habilitado_var = BooleanVar(value=adr_lora_esta_ativo())


def atualizar_estado_botoes_radio(event=None):
    tem_selecao = bool(tabela_ed.selection())
    adr_ativo = adr_lora_esta_ativo()
    adr_habilitado_var.set(adr_ativo)

    if tem_selecao and not adr_ativo:
        btn_modificar_radio.config(state="normal")
    else:
        btn_modificar_radio.config(state="disabled")

    btn_recuperar_lrc.config(state="normal" if tem_selecao else "disabled")

    if adr_ativo:
        btn_habilitar_adr.config(text="✅ ADR LoRa Habilitado", bg="#2E7D32")
    else:
        btn_habilitar_adr.config(text="⚙️ Habilitar ADR LoRa", bg="#607D8B")


def alternar_adr_lora():
    try:
        novo_valor = "0" if adr_lora_esta_ativo() else "1"
        _escrever_ultima_linha_adr(novo_valor)
        atualizar_estado_botoes_radio()
    except Exception as e:
        messagebox.showerror("Erro", f"Falha ao atualizar ADR_LORA.txt:\n{e}")


def ao_selecionar_tabela(event=None):
    atualizar_estado_botoes_radio(event)


btn_habilitar_adr = Button(
    frame_controles_ed,
    text="⚙️ Habilitar ADR LoRa",
    font=("Arial", 10, "bold"),
    bg="#607D8B",
    fg="white",
    pady=4,
    command=alternar_adr_lora,
)
btn_habilitar_adr.pack(fill=X, pady=(4, 6))

tabela_ed.bind("<<TreeviewSelect>>", ao_selecionar_tabela)


def carregar_tabela_ed():
    global ultima_modificacao_csv
    selecionados = tabela_ed.selection()
    id_selecionado = tabela_ed.item(selecionados[0], 'values')[0] if selecionados else None

    for item in tabela_ed.get_children():
        tabela_ed.delete(item)

    if os.path.exists(arquivo_csv_end_devices):
        try:
            ultima_modificacao_csv = os.path.getmtime(arquivo_csv_end_devices)
            df_devices = pd.read_csv(arquivo_csv_end_devices)
            for col in colunas_ed:
                if col not in df_devices.columns:
                    df_devices[col] = ""

            item_para_selecionar = None
            for _, row in df_devices.iterrows():
                novo_item = tabela_ed.insert("", "end", values=(
                    row["endereco_rede"], row["spreading_factor"], row["bandwidth"], row["coding_rate"], row["potencia_tx"],
                    row["spreading_factor_new"], row["bandwidth_new"], row["coding_rate_new"], row["potencia_tx_new"],
                    row["comando_radio"], row["comando_radio_st"]
                ))
                if id_selecionado is not None and str(row["endereco_rede"]) == str(id_selecionado):
                    item_para_selecionar = novo_item
            if item_para_selecionar:
                tabela_ed.selection_set(item_para_selecionar)
            atualizar_estado_botoes_radio() # 17-12-26
        except Exception as e:
            print(f"Erro ao carregar CSV na tabela: {e}")


def monitorar_atualizacao_csv():
    global ultima_modificacao_csv
    if os.path.exists(arquivo_csv_end_devices):
        try:
            mtime = os.path.getmtime(arquivo_csv_end_devices)
            if mtime > ultima_modificacao_csv:
                carregar_tabela_ed()
        except Exception:
            pass
    raiz.after(2000, monitorar_atualizacao_csv)


carregar_tabela_ed()
atualizar_estado_botoes_radio()
monitorar_atualizacao_csv()

# =============================================================================
# INICIALIZAÇÃO DE GRÁFICOS E CALLBACK DE FECHAMENTO
# =============================================================================
atualizar_grafico(ax_rssi_dl, ax_rssi_ul, ax_snr_dl, ax_snr_ul, ax3, ax4,
                  canvas_rssi, canvas_snr, canvas3, canvas4, raiz,
                  label_down, label_up, label_snr_down, label_snr_up,
                  label_psr, label_pkt_perdidos, label_taxa_teorica, label_taxa_calculada)


def callback():
    if tkMessageBox.askokcancel("Sair", "Tem certeza que deseja sair?"):
        with open(os.path.join(dir_nivel4, 'PARAMETROS.txt'), 'w') as s:
            s.write("0\n0\n12\n125\n8\n20\n8\n0\n")
        raiz.destroy()


raiz.protocol("WM_DELETE_WINDOW", callback)
raiz.mainloop()
