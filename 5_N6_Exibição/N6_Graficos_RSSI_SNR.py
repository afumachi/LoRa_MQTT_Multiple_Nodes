# https://varun19299.github.io/ID4100-Wireless-Lab-IITM/posts/1-large-scale-fading/

import glob
import os
import tkinter as tk
from tkinter import filedialog, messagebox
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import norm

# ==============================================================================
# PASTAS E VALORES PADRÃO DO FRAMEWORK LORA
# ==============================================================================
PASTA_N4 = "../3_N4_Armazenamento"
PASTA_PARAMETROS = os.path.join(PASTA_N4, "Parametros")
PASTA_PROCESSADOS = os.path.join(PASTA_N4, "Dados_Processados")

DEFAULTS_MODELO = {
    "freq_mhz": 903.0,            # Frequência do canal em MHz (903 MHz)
    "ptx_dbm": 20.0,              # Potência de transmissão [dBm]
    "gtx_dbi": 7.0,               # Ganho da antena Tx [dBi]
    "grx_dbi": 7.0,               # Ganho da antena Rx [dBi]
    "perda_sistemica_db": 13.61,  # Perda sistêmica [dB]
    "d0_m": 1.0,                  # Distância de referência d0 [m]
    "sf": "SF12",                 # Spreading Factor (SF7..SF12)
    "bw_khz": "125",              # Bandwidth em kHz (125, 250, 500)
    "p_sens_rssi_dbm": -130.0,
}

LIMIAR_SNR_POR_SF = {
    "SF7": -7.5,
    "SF8": -10.0,
    "SF9": -12.5,
    "SF10": -15.0,
    "SF11": -17.5,
    "SF12": -20.0,
}


def obter_limiar_snr(sf: str) -> float:
    """Retorna limiar de referência de SNR [dB] conforme o SF (padrão SF12 -> -20.0 dB)."""
    sf_norm = str(sf).strip().upper()
    if not sf_norm.startswith("SF"):
        sf_norm = f"SF{sf_norm}"
    return LIMIAR_SNR_POR_SF.get(sf_norm, -20.0)


def calcular_margem_cascata_90(valores: np.ndarray) -> dict[str, float]:
    """
    Calcula MF_slow_90 (Large-Scale), MF_fast_90 (Small-Scale) e a soma
    MF_total_90 = MF_slow_90 + MF_fast_90 (Cascata 90%) a partir da série informada.
    """
    mm10 = pd.Series(valores).rolling(window=10, min_periods=1).mean().values
    x_n = valores - mm10

    mu_x, sigma_x = norm.fit(x_n)
    sigma_x = max(float(sigma_x), 1e-6)

    mu_slow, sigma_slow = norm.fit(mm10)
    sigma_slow = max(float(sigma_slow), 1e-6)

    q90_slow = float(norm.ppf(0.10, loc=mu_slow, scale=sigma_slow))
    mf_slow_90 = float(mu_slow - q90_slow)

    q90_fast_desvio = float(norm.ppf(0.10, loc=mu_x, scale=sigma_x))
    mf_fast_90 = float(mu_x - q90_fast_desvio)

    mf_total_90 = float(mf_slow_90 + mf_fast_90)

    return {
        "mf_slow_90": mf_slow_90,
        "mf_fast_90": mf_fast_90,
        "mf_total_90": mf_total_90,
    }


def _resolver_pasta_processados(pasta_script: str) -> str:
    """Resolve PASTA_PROCESSADOS a partir da pasta do script ou do diretório atual."""
    candidatos = [
        os.path.abspath(os.path.join(pasta_script, PASTA_PROCESSADOS)),
        os.path.abspath(PASTA_PROCESSADOS),
    ]
    for caminho in candidatos:
        if os.path.isdir(caminho):
            return caminho
    return candidatos[0]


def localizar_rodada_gerencia_csv(pasta_script: str) -> str | None:
    """Localiza automaticamente o arquivo Rodada_Gerencia_*.csv mais recente em Dados_Processados."""
    pasta_proc = _resolver_pasta_processados(pasta_script)
    padrao = os.path.join(pasta_proc, "Rodada_Gerencia_*.csv")
    arquivos = glob.glob(padrao)
    if not arquivos:
        return None
    arquivos.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return arquivos[0]


def _converter_coluna_numerica(serie: pd.Series) -> pd.Series:
    """Converte séries numéricas com vírgula decimal em float."""
    if serie.dtype == object:
        serie = serie.astype(str).str.strip().str.replace(",", ".", regex=False)
        serie = serie.replace({"": np.nan, "nan": np.nan, "None": np.nan})
    return pd.to_numeric(serie, errors="coerce")


def ler_csv_rodada_gerencia(caminho_arquivo: str) -> pd.DataFrame:
    """Lê RSSI_Uplink, SNR_Uplink e DISTANCIA_GW_M do arquivo CSV."""
    with open(caminho_arquivo, "r", encoding="utf-8-sig", errors="replace") as f:
        primeira_linha = f.readline()

    sep = ";" if primeira_linha.count(";") >= primeira_linha.count(",") else ","
    df_raw = pd.read_csv(caminho_arquivo, sep=sep)

    col_map = {c.strip().upper(): c for c in df_raw.columns}
    col_rssi = col_map.get("RSSI_UPLINK")
    col_snr = col_map.get("SNR_UPLINK")
    col_dist = col_map.get("DISTANCIA_GW_M")

    if col_rssi is not None and col_snr is not None:
        cols_leitura = [col_rssi, col_snr] + ([col_dist] if col_dist is not None else [])
        df = df_raw[cols_leitura].copy()
        renomear = {col_rssi: "RSSI_Uplink", col_snr: "SNR_Uplink"}
        if col_dist is not None:
            renomear[col_dist] = "DISTANCIA_GW_M"
        df = df.rename(columns=renomear)
    else:
        df = pd.read_csv(caminho_arquivo, sep=sep, usecols=[1, 3])
        df.columns = ["RSSI_Uplink", "SNR_Uplink"]

    if "DISTANCIA_GW_M" not in df.columns:
        df["DISTANCIA_GW_M"] = np.nan

    for col in ["RSSI_Uplink", "SNR_Uplink", "DISTANCIA_GW_M"]:
        df[col] = _converter_coluna_numerica(df[col])

    df = df.dropna(subset=["RSSI_Uplink", "SNR_Uplink"]).reset_index(drop=True)
    return df


def _criar_conjunto_figuras_metrica(
    valores: np.ndarray,
    prefixo_arquivo: str,
    nome_metrica: str,
    rotulo_curto: str,
    unidade_bruta: str,
    unidade_var: str,
    limiar_falha: float,
    cor_principal: str,
    cor_media: str,
    cor_fast: str,
    tag_config: str,
) -> dict[str, plt.Figure]:
    """Gera os 8 gráficos de fading e margem (90%) para uma métrica (RSSI ou SNR)."""
    n_amostras = len(valores)
    amostras = np.arange(1, n_amostras + 1)

    mm10 = pd.Series(valores).rolling(window=10, min_periods=1).mean().values
    x_n = valores - mm10

    figs: dict[str, plt.Figure] = {}

    # 1. Série temporal + Média Móvel (k = 10)
    fig1, ax1 = plt.subplots(figsize=(12, 5))
    ax1.plot(amostras, valores, color=cor_principal, alpha=0.65, linewidth=0.9, label=f"{nome_metrica} [{unidade_bruta}]")
    ax1.plot(amostras, mm10, color=cor_media, linewidth=1.8, label=f"Média Móvel {rotulo_curto} [{unidade_bruta}] (k = 10)")
    ax1.set_title(f"Gráfico 1 ({rotulo_curto}) - {nome_metrica} [{unidade_bruta}] e Média Móvel (k = 10) | {tag_config}", fontsize=11.5, fontweight="bold")
    ax1.set_xlabel("Amostras [n]", fontsize=10)
    ax1.set_ylabel(f"{rotulo_curto} [{unidade_bruta}]", fontsize=10)
    ax1.legend(loc="best")
    fig1.tight_layout()
    figs[f"{prefixo_arquivo}_1_MediaMovel.png"] = fig1

    # 2. Fast Fading X[n]
    fig2, ax2 = plt.subplots(figsize=(12, 5))
    ax2.plot(amostras, x_n, color=cor_fast, linewidth=0.8, label=rf"$X[n] = {rotulo_curto}[n] - \overline{{{rotulo_curto}}}[n]$")
    ax2.axhline(0, color="black", linestyle="--", linewidth=1, alpha=0.7)
    ax2.set_title(f"Gráfico 2 ({rotulo_curto}) - Componente de Variação Rápida (Fast Fading) X[n] | {tag_config}", fontsize=11.5, fontweight="bold")
    ax2.set_xlabel("Amostras [n]", fontsize=10)
    ax2.set_ylabel(f"Amplitude X[n] [{unidade_var}]", fontsize=10)
    ax2.legend(loc="best")
    fig2.tight_layout()
    figs[f"{prefixo_arquivo}_2_FastFading_Xn.png"] = fig2

    # 3. Histograma de X[n] e Ajuste Normal
    fig3, ax3 = plt.subplots(figsize=(10, 5.5))
    mu_x, sigma_x = norm.fit(x_n)
    sigma_x = max(float(sigma_x), 1e-6)

    ax3.hist(
        x_n, bins=45, density=True,
        color="#2ecc71", edgecolor="#1e8449", alpha=0.85,
        label="Dados (X[n])"
    )
    span_x = max(float(np.max(x_n) - np.min(x_n)), 1.0)
    eixo_x = np.linspace(np.min(x_n) - 0.1 * span_x, np.max(x_n) + 0.1 * span_x, 500)
    pdf_x = norm.pdf(eixo_x, mu_x, sigma_x)
    ax3.plot(
        eixo_x, pdf_x, "r--", linewidth=2.2,
        label=f"Ajuste Normal ($\\mu \\approx {mu_x:.2f}$, $\\sigma = {sigma_x:.2f}$ {unidade_var})"
    )
    texto_box = (
        f"$\\mathbf{{\\sigma = {sigma_x:.2f}\\ {unidade_var}}}$\n"
        f"(estimado)\n"
        f"────────────────\n"
        f"$\\mu \\approx {mu_x:.2f}\\ {unidade_var}$"
    )
    ax3.text(
        0.96, 0.85, texto_box, transform=ax3.transAxes,
        fontsize=11, verticalalignment="top", horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.6", facecolor="#eafaf1", edgecolor="#a9dfbf", linewidth=1.2)
    )
    ax3.set_title(f"Gráfico 3 ({rotulo_curto}) - Histograma da Variável Aleatória X[n] (Fast Fading)", fontsize=12, fontweight="bold")
    ax3.set_xlabel(f"X[n] ({unidade_var})", fontsize=11)
    ax3.set_ylabel("Probabilidade (Densidade)", fontsize=11)
    ax3.legend(loc="upper left", frameon=True)
    fig3.tight_layout()
    figs[f"{prefixo_arquivo}_3_Histograma_Xn.png"] = fig3

    # 4. Painel de 5 Subgráficos
    std_n10 = pd.Series(x_n).rolling(window=10, min_periods=1).std().fillna(0).values
    std_n50 = pd.Series(x_n).rolling(window=50, min_periods=1).std().fillna(0).values
    std_n200 = pd.Series(x_n).rolling(window=200, min_periods=1).std().fillna(0).values

    fig4, axes = plt.subplots(5, 1, figsize=(13, 12), sharex=True)
    axes[0].plot(amostras, valores, color=cor_principal, linewidth=0.7, label="Sinal bruto")
    axes[0].plot(amostras, mm10, color=cor_media, linewidth=1.3, label="Média móvel (variações lentas)")
    axes[0].set_title("1. Sinal bruto (variações lentas + rápidas)", loc="left", fontsize=10, fontweight="bold")
    axes[0].set_ylabel(f"Amplitude\n({unidade_bruta})", fontsize=9)
    axes[0].legend(loc="upper right", fontsize=8)

    axes[1].plot(amostras, x_n, color=cor_fast, linewidth=0.7, label="X[n] = Sinal bruto - Média móvel")
    axes[1].axhline(0, color="gray", linestyle=":", linewidth=0.8)
    axes[1].set_title("2. Variável aleatória (componente de variação rápida)", loc="left", fontsize=10, fontweight="bold")
    axes[1].set_ylabel(f"Amplitude\n({unidade_var})", fontsize=9)
    axes[1].legend(loc="upper right", fontsize=8)

    axes[2].plot(amostras, std_n10, color="#d62728", linewidth=0.9)
    axes[2].set_title("3. Desvio padrão móvel de X[n] - Janela N = 10", loc="left", fontsize=10, fontweight="bold")
    axes[2].set_ylabel(f"Desvio padrão\n({unidade_var})", fontsize=9)

    axes[3].plot(amostras, std_n50, color="#2ca02c", linewidth=1.1)
    axes[3].set_title("4. Desvio padrão móvel de X[n] - Janela N = 50", loc="left", fontsize=10, fontweight="bold")
    axes[3].set_ylabel(f"Desvio padrão\n({unidade_var})", fontsize=9)

    axes[4].plot(amostras, std_n200, color="#0000cc", linewidth=1.3)
    axes[4].set_title("5. Desvio padrão móvel de X[n] - Janela N = 200", loc="left", fontsize=10, fontweight="bold")
    axes[4].set_ylabel(f"Desvio padrão\n({unidade_var})", fontsize=9)
    axes[4].set_xlabel("Tempo (amostras)", fontsize=10)

    fig4.suptitle(f"Gráfico 4 ({rotulo_curto}) - Decomposição de Variações Lentas/Rápidas e Desvio Padrão Móvel", fontsize=13, fontweight="bold", y=0.995)
    fig4.tight_layout()
    figs[f"{prefixo_arquivo}_4_DesviosPadroes_5Paineis.png"] = fig4

    # 5. Histograma e CDF
    mu_val, sigma_val = norm.fit(valores)
    sigma_val = max(float(sigma_val), 1e-6)
    prob_falha = norm.cdf(limiar_falha, loc=mu_val, scale=sigma_val) * 100.0
    z_p = 2.33
    margem_fading = z_p * sigma_val

    fig5, (ax5_top, ax5_bot) = plt.subplots(2, 1, figsize=(11, 9))
    span_v = max(float(np.max(valores) - np.min(valores)), 1.0)
    eixo_v = np.linspace(np.min(valores) - 0.1 * span_v, np.max(valores) + 0.1 * span_v, 500)
    pdf_v = norm.pdf(eixo_v, mu_val, sigma_val)

    ax5_top.hist(
        valores, bins=35, density=True,
        color="#85c1e9", edgecolor="#2e86c1", alpha=0.85,
        label="Histograma (medidas)"
    )
    ax5_top.plot(eixo_v, pdf_v, color="#d62728", linewidth=2, label="Ajuste normal (gaussiana)")
    ax5_top.axvline(mu_val, color="black", linestyle="--", linewidth=1.5, label=f"Média $\\mu = {mu_val:.2f}$ {unidade_bruta}")
    ax5_top.axvline(limiar_falha, color="#1e8449", linestyle="--", linewidth=1.5, label=f"Limiar ${limiar_falha:.1f}$ {unidade_bruta}")
    ax5_top.set_title(f"Gráfico 5A ({rotulo_curto}) - Histograma de {rotulo_curto}", fontsize=12, fontweight="bold")
    ax5_top.set_xlabel(f"{rotulo_curto} ({unidade_bruta})", fontsize=10)
    ax5_top.set_ylabel("Densidade de probabilidade", fontsize=10)
    ax5_top.legend(loc="upper right", fontsize=9)

    val_ordenado = np.sort(valores)
    cdf_empirica = np.arange(1, len(val_ordenado) + 1) / len(val_ordenado)
    cdf_teorica = norm.cdf(eixo_v, mu_val, sigma_val)

    ax5_bot.plot(val_ordenado, cdf_empirica, color="#2e86c1", linewidth=1.5, alpha=0.8, label="CDF Empírica (medidas)")
    ax5_bot.plot(eixo_v, cdf_teorica, color="#d62728", linewidth=2.2, label="CDF Teórica (Ajuste Normal)")
    ax5_bot.axvline(mu_val, color="black", linestyle="--", linewidth=1.5)
    ax5_bot.axvline(limiar_falha, color="#1e8449", linestyle="--", linewidth=1.5)

    ax5_bot.annotate(
        f"$P({rotulo_curto} < {limiar_falha:.1f}) = {prob_falha:.2f}\\%$",
        xy=(limiar_falha, norm.cdf(limiar_falha, mu_val, sigma_val)),
        xytext=(limiar_falha - 0.12 * span_v, 0.25),
        color="#1e8449", fontweight="bold", fontsize=10,
        arrowprops=dict(arrowstyle="->", color="#1e8449", lw=1.5)
    )

    texto_cdf = (
        f"Probabilidade abaixo do limiar:\n"
        f"$P({rotulo_curto} < {limiar_falha:.1f}) = {prob_falha:.2f}\\%$\n\n"
        f"Margem de fading (MF):\n"
        f"$MF = z_p \\cdot \\sigma$\n\n"
        f"Exemplo ($p = 1\\%$):\n"
        f"$z_p = 2,33$\n"
        f"$MF = 2,33 \\cdot {sigma_val:.2f} = {margem_fading:.2f}\\ {unidade_var}$"
    )
    ax5_bot.text(
        0.98, 0.52, texto_cdf, transform=ax5_bot.transAxes,
        fontsize=9.5, verticalalignment="center", horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.6", facecolor="#fdedec", edgecolor="#f5b7b1", linewidth=1.2)
    )
    ax5_bot.set_title(f"Gráfico 5B ({rotulo_curto}) - Função de Distribuição Acumulada (CDF)", fontsize=12, fontweight="bold")
    ax5_bot.set_xlabel(f"{rotulo_curto} ({unidade_bruta})", fontsize=10)
    ax5_bot.set_ylabel(f"Probabilidade $P({rotulo_curto} \\leq x)$", fontsize=10)
    ax5_bot.set_ylim(-0.02, 1.05)
    ax5_bot.legend(loc="upper left", fontsize=9)
    fig5.tight_layout()
    figs[f"{prefixo_arquivo}_5_Histograma_CDF.png"] = fig5

    # 6. Histograma com MF_90 e Quantil 10%
    q_90 = norm.ppf(0.10, loc=mu_val, scale=sigma_val)
    mf_90 = mu_val - q_90

    fig6, ax6 = plt.subplots(figsize=(8.5, 5.5))
    fig6.patch.set_facecolor("#fdf2f2")
    ax6.hist(
        valores, bins=25, density=True,
        color="#f59b9b", edgecolor="#e06666", alpha=0.75,
        label=f"Histograma {rotulo_curto}"
    )
    ax6.plot(eixo_v, pdf_v, color="#e60000", linewidth=2.5, label="Curva Normal Ajustada")

    ymax_6 = max(float(np.max(pdf_v)), 1e-4) * 1.35
    ax6.vlines(mu_val, 0, ymax_6 * 0.92, color="black", linestyle="--", linewidth=2.2)
    ax6.text(
        mu_val + (sigma_val * 0.15), ymax_6 * 0.82,
        r"$\mathbf{\mu}$" + f"\n({mu_val:.1f} {unidade_bruta})",
        color="black", fontsize=12, fontweight="bold", verticalalignment="center"
    )
    ax6.vlines(q_90, 0, ymax_6 * 0.72, color="#1e8449", linestyle="--", linewidth=2.2)
    ax6.text(
        q_90, ymax_6 * 0.76,
        r"$\mathbf{Q_{90}}$" + f"\n({q_90:.1f} {unidade_bruta})",
        color="#1e8449", fontsize=12, fontweight="bold",
        horizontalalignment="center", verticalalignment="bottom"
    )
    ax6.text(
        0.5, 1.08,
        f"$\\mathbf{{MF_{{90}} = {mf_90:.1f}\\ {unidade_var}}}$",
        transform=ax6.transAxes,
        fontsize=15, fontweight="bold", color="#1a1a1a",
        horizontalalignment="center", verticalalignment="center",
        bbox=dict(boxstyle="round,pad=0.45", facecolor="#fadbd8", edgecolor="#f1948a", linewidth=1.5)
    )
    ax6.set_ylim(0, ymax_6)
    ax6.set_xlabel(f"{rotulo_curto} ({unidade_bruta})", fontsize=11, fontweight="bold")
    ax6.set_ylabel("Densidade de probabilidade", fontsize=11, fontweight="bold")
    ax6.grid(True, linestyle=":", alpha=0.4)
    fig6.tight_layout()
    figs[f"{prefixo_arquivo}_6_Histograma_MF90.png"] = fig6

    # 7. Histogramas Cascateados Slow + Fast Fading (90%)
    cascata = calcular_margem_cascata_90(valores)
    mf_slow_90 = cascata["mf_slow_90"]
    mf_fast_90 = cascata["mf_fast_90"]
    mf_total_90 = cascata["mf_total_90"]

    mu_slow, sigma_slow = norm.fit(mm10)
    sigma_slow = max(float(sigma_slow), 1e-6)
    q90_slow = norm.ppf(0.10, loc=mu_slow, scale=sigma_slow)
    q90_total = mu_slow - mf_total_90

    fig7, (ax7_slow, ax7_fast) = plt.subplots(2, 1, figsize=(11.5, 8.5), sharex=True)
    eixo_cascata = np.linspace(q90_total - 4 * sigma_x, np.max(mm10) + 4 * sigma_slow, 600)
    pdf_slow = norm.pdf(eixo_cascata, mu_slow, sigma_slow)

    ax7_slow.hist(
        mm10, bins=30, density=True,
        color="#5dade2", edgecolor="#2874a6", alpha=0.75,
        label=rf"Histograma Slow Fading ($\overline{{{rotulo_curto}}}[n]$)"
    )
    ax7_slow.plot(eixo_cascata, pdf_slow, color="#1b4f72", linewidth=2.2, label=f"Ajuste Normal ($\\sigma_{{slow}} = {sigma_slow:.2f}$ {unidade_var})")
    x_fill_slow = eixo_cascata[eixo_cascata <= q90_slow]
    ax7_slow.fill_between(x_fill_slow, 0, norm.pdf(x_fill_slow, mu_slow, sigma_slow), color="#e74c3c", alpha=0.45, label="Prob. Falha 10% (Confiabilidade 90%)")

    ymax_s = max(float(np.max(pdf_slow)), 1e-4) * 1.32
    ax7_slow.axvline(mu_slow, color="black", linestyle="--", linewidth=1.8)
    ax7_slow.axvline(q90_slow, color="#d35400", linestyle="--", linewidth=2.0)
    ax7_slow.text(mu_slow + 0.25, ymax_s * 0.85, f"Média Slow\n$\\mu_{{slow}} = {mu_slow:.1f}$ {unidade_bruta}", fontsize=9.5, fontweight="bold")
    ax7_slow.text(q90_slow - 0.25, ymax_s * 0.85, f"$Q_{{90,slow}} = {q90_slow:.1f}$ {unidade_bruta}", fontsize=9.5, fontweight="bold", color="#d35400", ha="right")
    ax7_slow.annotate("", xy=(q90_slow, ymax_s * 0.65), xytext=(mu_slow, ymax_s * 0.65), arrowprops=dict(arrowstyle="<->", color="#d35400", lw=2.0))
    ax7_slow.text((mu_slow + q90_slow) / 2, ymax_s * 0.68, f"$MF_{{slow,90}} = {mf_slow_90:.2f}$ {unidade_var}", ha="center", va="bottom", fontsize=10, fontweight="bold", color="#d35400", bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="#d35400", alpha=0.9))
    ax7_slow.set_ylim(0, ymax_s)
    ax7_slow.set_title(f"Gráfico 7A ({rotulo_curto}) - Slow Fading (Large-Scale) - Probabilidade 90%", fontsize=11.5, fontweight="bold")
    ax7_slow.set_ylabel("Densidade de Probabilidade", fontsize=10)
    ax7_slow.legend(loc="upper left", fontsize=8.5)

    fast_deslocado = q90_slow + x_n
    mu_fast_ancorado = q90_slow + mu_x
    pdf_fast = norm.pdf(eixo_cascata, mu_fast_ancorado, sigma_x)

    ax7_fast.hist(
        fast_deslocado, bins=35, density=True,
        color="#58d68d", edgecolor="#1e8449", alpha=0.75,
        label=rf"Histograma Fast Fading ($Q_{{90,slow}} + X[n]$)"
    )
    ax7_fast.plot(eixo_cascata, pdf_fast, color="#145a32", linewidth=2.2, label=f"Ajuste Small-Scale ($\\sigma_{{fast}} = {sigma_x:.2f}$ {unidade_var})")
    x_fill_fast = eixo_cascata[eixo_cascata <= q90_total]
    ax7_fast.fill_between(x_fill_fast, 0, norm.pdf(x_fill_fast, mu_fast_ancorado, sigma_x), color="#e74c3c", alpha=0.45, label="Prob. Falha 10% (Confiabilidade 90%)")

    ymax_f = max(float(np.max(pdf_fast)), 1e-4) * 1.35
    ax7_fast.axvline(q90_slow, color="#d35400", linestyle="--", linewidth=2.0)
    ax7_fast.axvline(q90_total, color="#1e8449", linestyle="--", linewidth=2.2)
    ax7_fast.text(q90_slow + 0.25, ymax_f * 0.85, f"Referência Slow\n$Q_{{90,slow}} = {q90_slow:.1f}$ {unidade_bruta}", fontsize=9.5, fontweight="bold", color="#d35400")
    ax7_fast.text(q90_total - 0.25, ymax_f * 0.85, f"$Q_{{90,total}} = {q90_total:.1f}$ {unidade_bruta}", fontsize=9.5, fontweight="bold", color="#1e8449", ha="right")
    ax7_fast.annotate("", xy=(q90_total, ymax_f * 0.65), xytext=(q90_slow, ymax_f * 0.65), arrowprops=dict(arrowstyle="<->", color="#1e8449", lw=2.0))
    ax7_fast.text((q90_slow + q90_total) / 2, ymax_f * 0.68, f"$MF_{{fast,90}} = {mf_fast_90:.2f}$ {unidade_var}", ha="center", va="bottom", fontsize=10, fontweight="bold", color="#1e8449", bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="#1e8449", alpha=0.9))

    resumo_cascata = (
        f"Somatória das Margens (90%):\n"
        f"$MF_{{slow,90}} = {mf_slow_90:.2f}\\ {unidade_var}$  (Large-Scale)\n"
        f"$MF_{{fast,90}} = {mf_fast_90:.2f}\\ {unidade_var}$  (Small-Scale)\n"
        f"──────────────────────────\n"
        f"$MF_{{total,90}} = {mf_total_90:.2f}\\ {unidade_var}$\n"
        f"$Q_{{min}}(90\\%) = {q90_total:.2f}\\ {unidade_bruta}$"
    )
    ax7_fast.text(
        0.02, 0.52, resumo_cascata, transform=ax7_fast.transAxes,
        fontsize=9.5, verticalalignment="center", horizontalalignment="left",
        bbox=dict(boxstyle="round,pad=0.55", facecolor="#fef9e7", edgecolor="#f7dc6f", linewidth=1.3)
    )
    ax7_fast.set_ylim(0, ymax_f)
    ax7_fast.set_title(f"Gráfico 7B ({rotulo_curto}) - Fast Fading (Small-Scale) - Somatória de Margens (90%)", fontsize=11.5, fontweight="bold")
    ax7_fast.set_xlabel(f"{nome_metrica} ({unidade_bruta})", fontsize=10.5, fontweight="bold")
    ax7_fast.set_ylabel("Densidade de Probabilidade", fontsize=10)
    ax7_fast.legend(loc="upper right", fontsize=8.5)
    fig7.tight_layout()
    figs[f"{prefixo_arquivo}_7_Slow_Fast_Fading_Cascata_90.png"] = fig7

    # 8. Diagrama Analítico de Margens (90%)
    fig8, ax8 = plt.subplots(figsize=(10, 8))
    ax8.axhline(y=mu_val, xmin=0.1, xmax=0.9, color="black", linestyle=":", linewidth=1.2)
    ax8.text(0.02, mu_val, f"Média ({rotulo_curto})\n($\\mu = {mu_val:.1f}$ {unidade_bruta})", fontsize=10, va="center", fontweight="bold")

    ax8.axhline(y=q90_slow, xmin=0.1, xmax=0.9, color="#d35400", linestyle="--", linewidth=1.5)
    ax8.text(0.02, q90_slow, f"Limiar Slow Fading\n($Q_{{90,slow}} = {q90_slow:.1f}$ {unidade_bruta})", fontsize=10, va="center", color="#d35400", fontweight="bold")

    ax8.axhline(y=q90_total, xmin=0.1, xmax=0.9, color="#1e8449", linestyle="--", linewidth=1.5)
    ax8.text(0.02, q90_total, f"Limiar Total (90%)\n($Q_{{90,total}} = {q90_total:.1f}$ {unidade_bruta})", fontsize=10, va="center", color="#1e8449", fontweight="bold")

    y_vals_slow = np.linspace(mu_val - 2 * sigma_slow, mu_val + 2 * sigma_slow, 200)
    x_curve_slow = 0.35 + 0.25 * norm.pdf(y_vals_slow, mu_val, sigma_slow) / max(norm.pdf(mu_val, mu_val, sigma_slow), 1e-6)
    ax8.plot(x_curve_slow, y_vals_slow, color="#2980b9", linewidth=2.5)
    ax8.fill_betweenx(y_vals_slow, 0.35, x_curve_slow, color="#85c1e9", alpha=0.3)
    ax8.text(0.62, mu_val - 0.5, "Large-scale fading\n(Slow Fading)", fontsize=9.5, color="#1b4f72", fontweight="bold", va="center")

    y_vals_fast = np.linspace(q90_slow - 2 * sigma_x, q90_slow + 2 * sigma_x, 200)
    x_curve_fast = 0.35 + 0.25 * norm.pdf(y_vals_fast, q90_slow, sigma_x) / max(norm.pdf(q90_slow, q90_slow, sigma_x), 1e-6)
    ax8.plot(x_curve_fast, y_vals_fast, color="#27ae60", linewidth=2.5)
    ax8.fill_betweenx(y_vals_fast, 0.35, x_curve_fast, color="#a9dfbf", alpha=0.3)
    ax8.text(0.62, q90_slow - 0.5, "Small-scale fading\n(Fast Fading X[n])", fontsize=9.5, color="#145a32", fontweight="bold", va="center")

    ax8.annotate("", xy=(0.28, q90_slow), xytext=(0.28, mu_val), arrowprops=dict(arrowstyle="<->", color="#d35400", lw=2.0))
    ax8.text(
        0.24, (mu_val + q90_slow) / 2,
        f"Large-Scale Margin\n$MF_{{slow,90}} = {mf_slow_90:.2f}$ {unidade_var}",
        ha="right", va="center", fontsize=9.5, fontweight="bold", color="#d35400",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#d35400", alpha=0.9)
    )

    ax8.annotate("", xy=(0.28, q90_total), xytext=(0.28, q90_slow), arrowprops=dict(arrowstyle="<->", color="#1e8449", lw=2.0))
    ax8.text(
        0.24, (q90_slow + q90_total) / 2,
        f"Small-Scale Margin\n$MF_{{fast,90}} = {mf_fast_90:.2f}$ {unidade_var}",
        ha="right", va="center", fontsize=9.5, fontweight="bold", color="#1e8449",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#1e8449", alpha=0.9)
    )

    resumo_grafico8 = (
        f"Somatória das Margens (90%):\n"
        f"• Large-Scale (Slow): {mf_slow_90:.2f} {unidade_var}\n"
        f"• Small-Scale (Fast): {mf_fast_90:.2f} {unidade_var}\n"
        f"─────────────────────────────\n"
        f"• Margem Total ($MF_{{total}}$): {mf_total_90:.2f} {unidade_var}"
    )
    ax8.text(
        0.72, 0.15, resumo_grafico8, transform=ax8.transAxes,
        fontsize=10, verticalalignment="bottom", horizontalalignment="center",
        bbox=dict(boxstyle="round,pad=0.6", facecolor="#fef9e7", edgecolor="#f7dc6f", linewidth=1.5)
    )

    margem_y = max(abs(mf_total_90) * 0.25 + 3.0, 4.0)
    ax8.set_xlim(0.0, 1.0)
    ax8.set_ylim(min(q90_total, mu_val) - margem_y, max(q90_total, mu_val) + margem_y)
    ax8.set_ylabel(f"Nível de {rotulo_curto} ({unidade_bruta})", fontsize=11, fontweight="bold")
    ax8.set_title(f"Gráfico 8 ({rotulo_curto}) - Modelo Analítico com Somatória de Margens (90%)", fontsize=12, fontweight="bold", pad=15)
    ax8.get_xaxis().set_visible(False)
    fig8.tight_layout()
    figs[f"{prefixo_arquivo}_8_LinkBudget_Calculado.png"] = fig8

    return figs


def _criar_figuras_esp_reconstruido(
    rssi: np.ndarray,
    snr: np.ndarray,
    distancia: np.ndarray,
    params: dict,
    dist_max_m: float = 500.0,
) -> tuple[dict[str, plt.Figure], dict[str, float | str]]:
    """
    Calcula o ESP Reconstruído (RSSI + SNR) e gera os gráficos comparativos
    com RSSI compensado e Curva Modelo ESP filtrando outliers de distância.
    """
    # Compensação de RSSI conforme aba UPLINK_LRC: =IF(SNR>=0, 1.0666*(157+RSSI)-157, RSSI+SNR)
    rssi_comp = np.where(snr >= 0.0, (1.0666 * (157.0 + rssi)) - 157.0, rssi + snr)
    esp_rec = rssi + snr - 10.0 * np.log10(1.0 + 10.0 ** (snr / 10.0))

    cascata_rssi = calcular_margem_cascata_90(rssi_comp)
    mf_slow_90 = cascata_rssi["mf_slow_90"]
    mf_fast_90 = cascata_rssi["mf_fast_90"]
    mf_total_90 = cascata_rssi["mf_total_90"]

    freq_hz = float(params["freq_mhz"]) * 1_000_000.0
    ptx_dbm = float(params["ptx_dbm"])
    gtx_dbi = float(params["gtx_dbi"])
    grx_dbi = float(params["grx_dbi"])
    perda_sist_db = float(params["perda_sistemica_db"])
    d0_m = float(params["d0_m"])
    sf_str = str(params["sf"]).strip().upper()
    bw_str = str(params["bw_khz"]).strip()
    tag_config = f"{sf_str}/BW{bw_str} kHz | {float(params['freq_mhz']):.1f} MHz"

    lamb = 300_000_000.0 / freq_hz
    prx_d0 = (
        ptx_dbm
        + gtx_dbi
        + grx_dbi
        - perda_sist_db
        - mf_total_90
        - 20.0 * np.log10((4.0 * np.pi * d0_m) / lamb)
    )

    mascara_d = (
        np.isfinite(distancia)
        & (distancia > 0)
        & (distancia <= dist_max_m)
        & np.isfinite(esp_rec)
    )

    d_val = distancia[mascara_d]
    rssi_val = rssi_comp[mascara_d]
    esp_val = esp_rec[mascara_d]
    log10_d = np.log10(d_val)

    x_reg = 10.0 * log10_d
    y_reg = prx_d0 - esp_val
    denom = float(np.sum(x_reg ** 2))
    beta_esp = float(np.sum(x_reg * y_reg) / denom) if denom > 0 else np.nan

    curva_amostras = prx_d0 - beta_esp * 10.0 * log10_d
    rmse_esp = float(np.sqrt(np.mean((esp_val - curva_amostras) ** 2)))
    ss_res = float(np.sum((esp_val - curva_amostras) ** 2))
    ss_tot = float(np.sum((esp_val - np.mean(esp_val)) ** 2))
    r2_esp = float(1.0 - (ss_res / ss_tot)) if ss_tot > 0 else np.nan

    # Ordena por distância para plotar a curva modelo de forma contínua
    ordem = np.argsort(d_val)
    d_ord = d_val[ordem]
    curva_ord = curva_amostras[ordem]

    fig_esp1, ax_e1 = plt.subplots(figsize=(11.5, 6.0))
    ax_e1.scatter(d_val, rssi_val, s=12, alpha=0.65, color="#1f77b4", edgecolors="none", label="RSSI Uplink Compensado [dBm]")
    ax_e1.scatter(d_val, esp_val, s=12, alpha=0.65, color="#2ecc71", edgecolors="none", label="ESP Reconstruído (RSSI + SNR) [dBm]")
    ax_e1.plot(d_ord, curva_ord, color="#e60000", linewidth=2.2, label=f"Curva Modelo ESP ($\\beta_{{ESP}} = {beta_esp:.4f}$)")

    caixa_modelo = (
        f"$\\widehat{{ESP}}(d) = {prx_d0:.2f} - 10 \\cdot ({beta_esp:.4f}) \\cdot \\log_{{10}}(d)$\n"
        f"$\\beta_{{ESP}} = {beta_esp:.4f}$ | $N = {len(d_val)}$ amostras\n"
        f"$MF_{{total,90}} = {mf_total_90:.2f}\\text{{ dB}}$ | $P_{{rx}}(d_0) = {prx_d0:.2f}\\text{{ dBm}}$\n"
        f"$\\text{{RMSE}}_{{ESP}} = {rmse_esp:.2f}\\text{{ dB}}$ | $R^2 = {r2_esp:.4f}$"
    )
    ax_e1.text(
        0.98, 0.96, caixa_modelo, transform=ax_e1.transAxes,
        fontsize=9.0, verticalalignment="top", horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#fef9e7", edgecolor="#f39c12", linewidth=1.2)
    )

    ax_e1.set_title(f"Dispersão ESP Reconstruído e Curva Modelo ESP vs. Distância | {tag_config}", fontsize=11.5, fontweight="bold")
    ax_e1.set_xlabel("Distância ao Gateway [m]", fontsize=10.5)
    ax_e1.set_ylabel("Potência Recebida / ESP [dBm]", fontsize=10.5)
    ax_e1.legend(loc="lower left", fontsize=9.0)
    fig_esp1.tight_layout()

    return {"Grafico_ESP_1_Dispersao_CurvaModelo.png": fig_esp1}, {
        "beta_esp": beta_esp,
        "prx_d0": prx_d0,
        "rmse_esp": rmse_esp,
        "r2_esp": r2_esp,
        "mf_slow_90": mf_slow_90,
        "mf_fast_90": mf_fast_90,
        "mf_total_90": mf_total_90,
        "n_filtrados": int(len(d_val)),
        "equacao": f"ESP_modelo(d) = {prx_d0:.2f} - 10 · {beta_esp:.4f} · log10(d)",
    }


'''
def _criar_figuras_esp_reconstruido(
    rssi: np.ndarray,
    snr: np.ndarray,
    distancia: np.ndarray,
    params: dict,
) -> tuple[dict[str, plt.Figure], dict[str, float | str]]:
    """
    Calcula o ESP Reconstruído (RSSI + SNR), usa MF_total_90 = MF_slow_90 + MF_fast_90
    na referência PRx(d0), obtém Beta ESP e gera os gráficos de dispersão e curva modelo.
    """
    esp_rec = rssi + snr - 10.0 * np.log10(1.0 + 10.0 ** (snr / 10.0))
    amostras = np.arange(1, len(rssi) + 1)

    cascata_rssi = calcular_margem_cascata_90(rssi)
    mf_slow_90 = cascata_rssi["mf_slow_90"]
    mf_fast_90 = cascata_rssi["mf_fast_90"]
    mf_total_90 = cascata_rssi["mf_total_90"]

    freq_hz = float(params["freq_mhz"]) * 1_000_000.0
    ptx_dbm = float(params["ptx_dbm"])
    gtx_dbi = float(params["gtx_dbi"])
    grx_dbi = float(params["grx_dbi"])
    perda_sist_db = float(params["perda_sistemica_db"])
    d0_m = float(params["d0_m"])
    sf_str = str(params["sf"]).strip().upper()
    bw_str = str(params["bw_khz"]).strip()
    tag_config = f"{sf_str}/BW{bw_str} kHz | {float(params['freq_mhz']):.1f} MHz"

    lamb = 300_000_000.0 / freq_hz
    prx_d0 = (
        ptx_dbm
        + gtx_dbi
        + grx_dbi
        - perda_sist_db
        - mf_total_90
        - 20.0 * np.log10((4.0 * np.pi * d0_m) / lamb)
    )

    mascara_d = np.isfinite(distancia) & (distancia > 0) & np.isfinite(esp_rec)
    figs: dict[str, plt.Figure] = {}

    fig_esp2, ax_e2 = plt.subplots(figsize=(12, 5.2))
    ax_e2.plot(amostras, rssi, color="#1f77b4", alpha=0.65, linewidth=0.9, label="RSSI_Uplink [dBm]")
    ax_e2.plot(amostras, esp_rec, color="#8e44ad", alpha=0.8, linewidth=1.0, label="ESP Reconstruído (RSSI + SNR) [dBm]")
    ax_e2.set_title(f"ESP Reconstruído (RSSI + SNR) vs. RSSI Uplink [dBm] | {tag_config}", fontsize=11.5, fontweight="bold")
    ax_e2.set_xlabel("Amostras [n]", fontsize=10)
    ax_e2.set_ylabel("Potência [dBm]", fontsize=10)
    ax_e2.legend(loc="best")
    fig_esp2.tight_layout()
    figs["Grafico_ESP_2_RSSI_vs_ESP_Reconstruido.png"] = fig_esp2

    if np.count_nonzero(mascara_d) < 2:
        fig_esp1, ax_e1 = plt.subplots(figsize=(10.5, 6))
        ax_e1.scatter(amostras, esp_rec, s=14, alpha=0.65, color="#8e44ad", label="ESP Reconstruído (RSSI + SNR)")
        ax_e1.set_title(f"Dispersão ESP Reconstruído (Sem DISTANCIA_GW_M > 0) | {tag_config}", fontsize=11.5, fontweight="bold")
        ax_e1.set_xlabel("Amostras [n]", fontsize=10)
        ax_e1.set_ylabel("ESP Reconstruído [dBm]", fontsize=10)
        ax_e1.legend(loc="best")
        fig_esp1.tight_layout()
        figs["Grafico_ESP_1_Dispersao_CurvaModelo.png"] = fig_esp1
        return figs, {
            "beta_esp": np.nan,
            "mf_slow_90": mf_slow_90,
            "mf_fast_90": mf_fast_90,
            "mf_total_90": mf_total_90,
            "equacao": "Indisponível (sem distância válida > 0)",
        }

    d_val = distancia[mascara_d]
    esp_val = esp_rec[mascara_d]
    log10_d = np.log10(d_val)

    x_reg = 10.0 * log10_d
    y_reg = prx_d0 - esp_val
    denom = float(np.sum(x_reg ** 2))
    beta_esp = float(np.sum(x_reg * y_reg) / denom) if denom > 0 else np.nan

    curva_amostras = prx_d0 - beta_esp * 10.0 * log10_d
    rmse_esp = float(np.sqrt(np.mean((esp_val - curva_amostras) ** 2)))
    ss_res = float(np.sum((esp_val - curva_amostras) ** 2))
    ss_tot = float(np.sum((esp_val - np.mean(esp_val)) ** 2))
    r2_esp = float(1.0 - (ss_res / ss_tot)) if ss_tot > 0 else np.nan

    d_grid = np.geomspace(np.min(d_val), np.max(d_val), 300)
    esp_curva_grid = prx_d0 - beta_esp * 10.0 * np.log10(d_grid)

    equacao_txt = f"ESP_modelo(d) = {prx_d0:.2f} - 10 · {beta_esp:.4f} · log10(d)"

    fig_esp1, ax_e1 = plt.subplots(figsize=(11, 6.2))
    ax_e1.scatter(
        d_val, esp_val, s=16, alpha=0.6, color="#2980b9", edgecolors="none",
        label="Dispersão ESP Reconstruído (RSSI + SNR)"
    )
    ax_e1.plot(
        d_grid, esp_curva_grid, color="#d62728", linewidth=2.4,
        label=f"Curva Modelo ESP ($\\beta_{{ESP}} = {beta_esp:.4f}$)"
    )

    caixa_modelo = (
        f"Equação da Curva Modelo ESP:\n"
        f"$\\widehat{{ESP}}(d) = {prx_d0:.2f} - 10 \\cdot ({beta_esp:.4f}) \\cdot \\log_{{10}}(d)$\n"
        f"───────────────────────────────\n"
        f"$\\beta_{{ESP}} = {beta_esp:.4f}$ | {tag_config}\n"
        f"$MF_{{total,90}} = {mf_slow_90:.2f} + {mf_fast_90:.2f} = {mf_total_90:.2f}\\text{{ dB}}$\n"
        f"$P_{{rx}}(d_0 = {d0_m:g}\\text{{ m}}) = {prx_d0:.2f}\\text{{ dBm}}$\n"
        f"$\\text{{RMSE}}_{{ESP}} = {rmse_esp:.2f}\\text{{ dB}}$ | $R^2 = {r2_esp:.4f}$"
    )
    ax_e1.text(
        0.97, 0.96, caixa_modelo, transform=ax_e1.transAxes,
        fontsize=9.2, verticalalignment="top", horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.55", facecolor="#fef9e7", edgecolor="#f39c12", linewidth=1.3)
    )

    ax_e1.set_title(f"Dispersão ESP Reconstruído e Curva Modelo ESP vs. Distância | {tag_config}", fontsize=11.5, fontweight="bold")
    ax_e1.set_xlabel("Distância ao Gateway [m]", fontsize=10.5)
    ax_e1.set_ylabel("ESP Reconstruído / Modelo [dBm]", fontsize=10.5)
    ax_e1.legend(loc="lower left", fontsize=9.5)
    fig_esp1.tight_layout()
    figs["Grafico_ESP_1_Dispersao_CurvaModelo.png"] = fig_esp1

    return figs, {
        "beta_esp": beta_esp,
        "prx_d0": prx_d0,
        "rmse_esp": rmse_esp,
        "r2_esp": r2_esp,
        "mf_slow_90": mf_slow_90,
        "mf_fast_90": mf_fast_90,
        "mf_total_90": mf_total_90,
        "equacao": equacao_txt,
    }


'''
def gerar_calculos_e_figuras(
    caminho_arquivo: str,
    pasta_saida: str,
    params: dict | None = None,
) -> dict[str, float | str]:
    """Executa todos os cálculos e gera as figuras de RSSI, SNR e ESP Reconstruído."""
    cfg = {**DEFAULTS_MODELO, **(params or {})}
    sf_str = str(cfg["sf"]).strip().upper()
    bw_str = str(cfg["bw_khz"]).strip()
    tag_config = f"{sf_str}/BW{bw_str} kHz | {float(cfg['freq_mhz']):.1f} MHz"
    limiar_snr = obter_limiar_snr(sf_str)
    p_sens_rssi = float(cfg["p_sens_rssi_dbm"])

    plt.close("all")

    df = ler_csv_rodada_gerencia(caminho_arquivo)
    rssi = df["RSSI_Uplink"].values
    snr = df["SNR_Uplink"].values
    distancia = df["DISTANCIA_GW_M"].values

    n_amostras = len(rssi)
    if n_amostras == 0:
        raise ValueError("Nenhuma amostra válida encontrada no arquivo.")

    plt.rcParams["axes.grid"] = True
    plt.rcParams["grid.alpha"] = 0.3
    plt.rcParams["grid.linestyle"] = "--"

    todas_figuras: dict[str, plt.Figure] = {}

    figs_rssi = _criar_conjunto_figuras_metrica(
        valores=rssi,
        prefixo_arquivo="Grafico",
        nome_metrica="RSSI Uplink",
        rotulo_curto="RSSI",
        unidade_bruta="dBm",
        unidade_var="dB",
        limiar_falha=p_sens_rssi,
        cor_principal="#1f77b4",
        cor_media="#d62728",
        cor_fast="#1b7837",
        tag_config=tag_config,
    )
    mapeamento_rssi = {
        "Grafico_1_MediaMovel.png": "Grafico_1_RSSI_MediaMovel.png",
        "Grafico_2_FastFading_Xn.png": "Grafico_2_FastFading_Xn.png",
        "Grafico_3_Histograma_Xn.png": "Grafico_3_Histograma_Xn.png",
        "Grafico_4_DesviosPadroes_5Paineis.png": "Grafico_4_DesviosPadroes_5Paineis.png",
        "Grafico_5_Histograma_CDF.png": "Grafico_5_Histograma_CDF_RSSI.png",
        "Grafico_6_Histograma_MF90.png": "Grafico_6_Histograma_MF90.png",
        "Grafico_7_Slow_Fast_Fading_Cascata_90.png": "Grafico_7_Slow_Fast_Fading_Cascata_90.png",
        "Grafico_8_LinkBudget_Calculado.png": "Grafico_8_LinkBudget_Calculado.png",
    }
    for chave_gerada, nome_final in mapeamento_rssi.items():
        todas_figuras[nome_final] = figs_rssi[chave_gerada]

    figs_snr = _criar_conjunto_figuras_metrica(
        valores=snr,
        prefixo_arquivo="Grafico_SNR",
        nome_metrica="SNR Uplink",
        rotulo_curto="SNR",
        unidade_bruta="dB",
        unidade_var="dB",
        limiar_falha=limiar_snr,
        cor_principal="#0e6655",
        cor_media="#e67e22",
        cor_fast="#2874a6",
        tag_config=tag_config,
    )
    todas_figuras.update(figs_snr)

    figs_esp, info_esp = _criar_figuras_esp_reconstruido(rssi, snr, distancia, cfg)
    todas_figuras.update(figs_esp)

    os.makedirs(pasta_saida, exist_ok=True)
    for nome_arquivo, figura in todas_figuras.items():
        figura.savefig(os.path.join(pasta_saida, nome_arquivo), dpi=300)

    mu_rssi, sigma_rssi = norm.fit(rssi)
    mu_snr, sigma_snr = norm.fit(snr)

    print(f"Arquivo processado: {caminho_arquivo} ({tag_config})")
    print(f"Total de amostras válidas: {n_amostras}")
    print(f"RSSI Médio: {mu_rssi:.2f} dBm | Desvio Padrão RSSI: {sigma_rssi:.2f} dB")
    print(f"SNR Médio:  {mu_snr:.2f} dB  | Desvio Padrão SNR:  {sigma_snr:.2f} dB")
    print(
        f"Cascata 90% RSSI: MF_slow={info_esp['mf_slow_90']:.2f} dB + "
        f"MF_fast={info_esp['mf_fast_90']:.2f} dB = MF_total={info_esp['mf_total_90']:.2f} dB"
    )
    print(f"Beta ESP:   {info_esp['beta_esp']:.4f} | Equação: {info_esp['equacao']}")

    plt.show()
    return info_esp


def abrir_tela_graficos(pasta_script: str) -> None:
    """Abre tela com parâmetros do modelo, busca automática em Dados_Processados e botão Rodar Modelo."""
    pasta_proc = _resolver_pasta_processados(pasta_script)
    arquivo_auto = localizar_rodada_gerencia_csv(pasta_script)

    root = tk.Tk()
    root.title("Gerador de Gráficos e Ajuste ESP - Framework LoRa")
    root.geometry("710x420")
    root.resizable(False, False)

    lbl_titulo = tk.Label(
        root,
        text="Análise de Fading e Ajuste do Modelo ESP (Rodada_Gerencia_*.csv)",
        font=("Segoe UI", 11, "bold"),
        pady=8,
    )
    lbl_titulo.pack()

    caminho_selecionado_var = tk.StringVar(value=arquivo_auto or "")
    status_var = tk.StringVar(
        value=(
            f"Arquivo detectado: {os.path.basename(arquivo_auto)}"
            if arquivo_auto
            else f"Nenhum Rodada_Gerencia_*.csv encontrado em:\n{pasta_proc}"
        )
    )
    lbl_status = tk.Label(
        root,
        textvariable=status_var,
        font=("Segoe UI", 9),
        wraplength=670,
        justify="center",
        pady=4,
    )
    lbl_status.pack()

    frame_params = tk.LabelFrame(root, text="Parâmetros do Modelo / Rodada", font=("Segoe UI", 9, "bold"), padx=10, pady=8)
    frame_params.pack(fill="x", padx=16, pady=6)

    entradas: dict[str, tk.Entry] = {}

    def _add_campo(parent, row: int, col: int, rotulo: str, chave: str, valor_inicial: str, width: int = 12):
        tk.Label(parent, text=rotulo, font=("Segoe UI", 9)).grid(row=row, column=col * 2, sticky="e", padx=(6, 3), pady=4)
        ent = tk.Entry(parent, width=width, font=("Segoe UI", 9))
        ent.insert(0, valor_inicial)
        ent.grid(row=row, column=col * 2 + 1, sticky="w", padx=(0, 10), pady=4)
        entradas[chave] = ent

    _add_campo(frame_params, 0, 0, "Freq. Canal [MHz]:", "freq_mhz", f"{DEFAULTS_MODELO['freq_mhz']}")
    _add_campo(frame_params, 1, 0, "Spreading Factor (ex. SF12):", "sf", f"{DEFAULTS_MODELO['sf']}")
    _add_campo(frame_params, 2, 0, "BW [kHz] (ex. 125):", "bw_khz", f"{DEFAULTS_MODELO['bw_khz']}")

    _add_campo(frame_params, 0, 1, "PTx [dBm]:", "ptx_dbm", f"{DEFAULTS_MODELO['ptx_dbm']}")
    _add_campo(frame_params, 1, 1, "GTx [dBi]:", "gtx_dbi", f"{DEFAULTS_MODELO['gtx_dbi']}")
    _add_campo(frame_params, 2, 1, "GRx [dBi]:", "grx_dbi", f"{DEFAULTS_MODELO['grx_dbi']}")

    _add_campo(frame_params, 0, 2, "Perda Sist. [dB]:", "perda_sistemica_db", f"{DEFAULTS_MODELO['perda_sistemica_db']}")
    _add_campo(frame_params, 1, 2, "d0 [m]:", "d0_m", f"{DEFAULTS_MODELO['d0_m']}")

    margem_cascata_var = tk.StringVar(value="Calculada do CSV (Slow+Fast 90%)")
    tk.Label(frame_params, text="MF Cascata 90 [dB]:", font=("Segoe UI", 9, "bold")).grid(row=2, column=4, sticky="e", padx=(6, 3), pady=4)
    lbl_mf_cascata = tk.Label(frame_params, textvariable=margem_cascata_var, font=("Segoe UI", 9), fg="#1b4f72")
    lbl_mf_cascata.grid(row=2, column=5, sticky="w", padx=(0, 6), pady=4)

    def _atualizar_preview_cascata(caminho_csv: str) -> None:
        if not caminho_csv or not os.path.isfile(caminho_csv):
            margem_cascata_var.set("Calculada do CSV (Slow+Fast 90%)")
            return
        try:
            df_prev = ler_csv_rodada_gerencia(caminho_csv)
            if len(df_prev) > 0:
                c = calcular_margem_cascata_90(df_prev["RSSI_Uplink"].values)
                margem_cascata_var.set(f"{c['mf_total_90']:.2f} ({c['mf_slow_90']:.2f}+{c['mf_fast_90']:.2f})")
        except Exception:
            margem_cascata_var.set("Calculada do CSV")

    if arquivo_auto:
        _atualizar_preview_cascata(arquivo_auto)

    def _ler_parametros_da_tela() -> dict:
        def _parse_float(chave: str) -> float:
            return float(entradas[chave].get().strip().replace(",", "."))

        freq_mhz = _parse_float("freq_mhz")
        ptx_dbm = _parse_float("ptx_dbm")
        gtx_dbi = _parse_float("gtx_dbi")
        grx_dbi = _parse_float("grx_dbi")
        perda_sist = _parse_float("perda_sistemica_db")
        d0_m = _parse_float("d0_m")
        sf_val = entradas["sf"].get().strip().upper()
        bw_val = entradas["bw_khz"].get().strip()

        if freq_mhz <= 0 or d0_m <= 0:
            raise ValueError("Frequência do Canal e d0 [m] devem ser maiores que zero.")
        if not sf_val or not bw_val:
            raise ValueError("Informe SF e BW da rodada.")

        return {
            "freq_mhz": freq_mhz,
            "ptx_dbm": ptx_dbm,
            "gtx_dbi": gtx_dbi,
            "grx_dbi": grx_dbi,
            "perda_sistemica_db": perda_sist,
            "d0_m": d0_m,
            "sf": sf_val,
            "bw_khz": bw_val,
        }

    def executar_modelo() -> None:
        caminho_csv = caminho_selecionado_var.get().strip()
        if not caminho_csv or not os.path.isfile(caminho_csv):
            messagebox.showwarning("Arquivo CSV", "Selecione ou localize um arquivo *.csv válido antes de rodar o modelo.")
            return
        try:
            params = _ler_parametros_da_tela()
            status_var.set(f"Rodando modelo em: {os.path.basename(caminho_csv)}...")
            root.update_idletasks()
            info = gerar_calculos_e_figuras(caminho_csv, pasta_script, params=params)
            margem_cascata_var.set(
                f"{info['mf_total_90']:.2f} ({info['mf_slow_90']:.2f}+{info['mf_fast_90']:.2f})"
            )
            status_var.set(
                f"Concluído: {os.path.basename(caminho_csv)} | β_ESP = {info['beta_esp']:.4f} | "
                f"MF_total,90 = {info['mf_total_90']:.2f} dB"
            )
        except Exception as exc:
            status_var.set("Erro ao rodar o modelo.")
            messagebox.showerror("Erro", f"Falha ao executar:\n{exc}")

    def importar_csv_manual() -> None:
        inicial = pasta_proc if os.path.isdir(pasta_proc) else pasta_script
        caminho_selecionado = filedialog.askopenfilename(
            title="Selecionar arquivo *.csv",
            initialdir=inicial,
            filetypes=[("Arquivos CSV", "*.csv"), ("Todos os arquivos", "*.*")],
        )
        if caminho_selecionado:
            caminho_selecionado_var.set(caminho_selecionado)
            status_var.set(f"Arquivo selecionado: {os.path.basename(caminho_selecionado)}")
            _atualizar_preview_cascata(caminho_selecionado)

    def carregar_automatico() -> None:
        arq = localizar_rodada_gerencia_csv(pasta_script)
        if arq:
            caminho_selecionado_var.set(arq)
            status_var.set(f"Arquivo automático: {os.path.basename(arq)}")
            _atualizar_preview_cascata(arq)
        else:
            messagebox.showinfo("Busca automática", "Nenhum Rodada_Gerencia_*.csv encontrado automaticamente.")

    frame_botoes = tk.Frame(root, pady=12)
    frame_botoes.pack()

    btn_importar = tk.Button(
        frame_botoes,
        text="Importar *.csv",
        font=("Segoe UI", 10),
        width=16,
        height=2,
        command=importar_csv_manual,
    )
    btn_importar.pack(side=tk.LEFT, padx=6)

    btn_auto = tk.Button(
        frame_botoes,
        text="Buscar automático",
        font=("Segoe UI", 10),
        width=16,
        height=2,
        command=carregar_automatico,
    )
    btn_auto.pack(side=tk.LEFT, padx=6)

    btn_rodar = tk.Button(
        frame_botoes,
        text="Rodar Modelo",
        font=("Segoe UI", 10, "bold"),
        width=18,
        height=2,
        command=executar_modelo,
    )
    btn_rodar.pack(side=tk.LEFT, padx=6)

    root.mainloop()


if __name__ == "__main__":
    pasta_script_atual = os.path.dirname(os.path.abspath(__file__))
    abrir_tela_graficos(pasta_script_atual)
