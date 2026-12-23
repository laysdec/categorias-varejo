"""E-mail de meio de mês para os supervisores: categorias da equipe que estão caindo contra a média.

Compara o mês em andamento, do dia 1 até o último dia da base, com o mesmo pedaço dos 3 meses anteriores
(média). Entram as categorias com venda C.ALERTA_QUEDA ou mais abaixo da média e perda de pelo menos
C.ALERTA_PERDA_MIN reais. Cada supervisor recebe só a própria equipe; quem estiver em cópia recebe todos.

Nos Secrets do Streamlit (nada disso vai para o código, porque o repositório é público):
    [email]
    remetente = "endereco@empresa.com.br"   # conta Google que envia
    senha_app = "xxxx xxxx xxxx xxxx"       # senha de app da conta Google
    nome = "Categorias DecMinas"            # opcional: nome que aparece como remetente
    copia = ["pessoa@empresa.com.br"]       # opcional: em cópia em todos os e-mails

    [supervisores]
    "Nome curto da equipe" = "email@empresa.com.br"
"""
from __future__ import annotations

import html
import json
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path

import pandas as pd

import config as C
import dados as D

ARQ_ENVIOS = D.PASTA / "alertas.json"
MESES_LONGOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


# --------------------------------------------------------------------------- configuração
def _secrets(chave, padrao=None):
    try:
        import streamlit as st
        v = st.secrets.get(chave)
        return v if v is not None else padrao
    except Exception:
        return padrao


def config_email() -> dict:
    e = dict(_secrets("email", {}) or {})
    return {"remetente": str(e.get("remetente", "") or ""), "senha": str(e.get("senha_app", "") or ""),
            "nome": str(e.get("nome", "") or "Categorias DecMinas"),
            "copia": [str(x).strip() for x in (e.get("copia") or []) if str(x).strip()]}


def supervisores() -> dict[str, str]:
    return {str(k): str(v).strip() for k, v in dict(_secrets("supervisores", {}) or {}).items() if str(v).strip()}


def pronto() -> tuple[bool, str]:
    cfg = config_email()
    if not cfg["remetente"] or not cfg["senha"]:
        return False, "Faltam remetente e senha_app na seção [email] dos Secrets."
    if not supervisores():
        return False, "Falta a seção [supervisores] com o e-mail de cada equipe nos Secrets."
    return True, ""


# --------------------------------------------------------------------------- registro de envios
def envios() -> dict:
    try:
        return json.loads(ARQ_ENVIOS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def registrar_envio(periodo: int, dia: int, enviados: list[str], fechamento: bool = False) -> Path:
    reg = envios()
    reg[("fech_" if fechamento else "") + str(periodo)] = {"dia": dia, "equipes": enviados,
                         "em": datetime.now(_fuso()).strftime("%d/%m/%Y %H:%M")}
    D.PASTA.mkdir(parents=True, exist_ok=True)
    ARQ_ENVIOS.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    return ARQ_ENVIOS


def _fuso():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Sao_Paulo")
    except Exception:
        return None


def dia_de_hoje() -> int:
    return datetime.now(_fuso()).day


def mes_atual() -> int:
    hoje = datetime.now(_fuso())
    return hoje.year * 100 + hoje.month


def situacao(vendas: pd.DataFrame) -> dict:
    """Diz se a base permite o e-mail do mês e se ele deve sair agora (sozinho, ao enviar a base)."""
    and_ = D.mes_em_andamento(vendas)
    if and_ is None:
        return {"pode": False, "motivo": "A base não tem um mês em andamento com a data da venda (DATAVENDA)."}
    periodo, dia = and_
    _, cortou = D.ate_o_dia(vendas, periodo, dia)
    if not cortou:
        return {"pode": False, "periodo": periodo, "dia": dia,
                "motivo": "Os 3 meses de comparação ainda não têm a data da venda. Envie a base com DATAVENDA."}
    ja = envios().get(str(periodo))
    automatico = (periodo == mes_atual() and dia_de_hoje() >= C.ALERTA_DIA and not ja)
    return {"pode": True, "periodo": periodo, "dia": dia, "ja": ja, "automatico": automatico}


def situacao_fechamento(vendas: pd.DataFrame) -> dict:
    """E-mail de fechamento: a primeira base enviada em cada mês manda o resumo do mês anterior, uma vez."""
    periodo = D.soma_meses(mes_atual(), -1)
    dia = pd.Period(f"{periodo // 100}-{periodo % 100:02d}").days_in_month
    ja = envios().get(f"fech_{periodo}")
    tem = vendas is not None and bool((vendas["PERIODO"] == periodo).any())
    return {"periodo": periodo, "dia": dia, "ja": ja, "tem": tem,
            "automatico": periodo >= C.FECHAMENTO_DESDE and tem and not ja}


# --------------------------------------------------------------------------- cálculo
def _clientes(df: pd.DataFrame) -> pd.DataFrame:
    """Clientes distintos com compra (venda líquida positiva) por mês e categoria."""
    por = df.groupby(["PERIODO", df["CATEGORIA"].astype(str), "COD_CLIENTE"], observed=True)["VALOR"].sum()
    return (por > 0).groupby(level=[0, 1]).sum().unstack(fill_value=0)


def calcular(vendas: pd.DataFrame, periodo: int, dia: int) -> dict[str, dict]:
    """Resumo de cada equipe para o e-mail. vendas já passou por marcar_top (todos os clientes e canais)."""
    refs = [D.soma_meses(periodo, -i) for i in range(C.MESES_MEDIA, 0, -1)]
    base, _ = D.ate_o_dia(vendas[vendas["PERIODO"].isin(refs + [periodo])], periodo, dia)
    out = {}
    for equipe in C.EQUIPES_CURTAS:
        df = base[base["EQUIPE"].astype(str) == equipe]
        if df.empty:
            continue
        df = df.assign(CAT=df["CATEGORIA"].astype(str))
        venda = df.groupby(["PERIODO", "CAT"])["VALOR"].sum().unstack(fill_value=0)
        venda = venda.reindex(refs + [periodo]).fillna(0)
        cli = _clientes(df).reindex(refs + [periodo]).fillna(0)
        t = pd.DataFrame({"atual": venda.loc[periodo], "media": venda.loc[refs].mean(),
                          "cli": cli.loc[periodo] if periodo in cli.index else 0,
                          "cli_media": cli.loc[refs].mean()}).fillna(0)
        t = t[~t.index.isin(C.CATEGORIAS_FORA | {"SEM CATEGORIA"})]
        t["perda"] = t["atual"] - t["media"]
        t["cli_dif"] = t["cli"] - t["cli_media"]
        por_valor = equipe in C.ALERTA_POR_VALOR
        if por_valor:
            t["var"] = [(a / m - 1) if m > 0 else float("nan") for a, m in zip(t["atual"], t["media"])]
            quedas = t[(t["var"] <= -C.ALERTA_QUEDA) & (t["perda"] <= -C.ALERTA_PERDA_MIN)].sort_values("perda")
            bons = t[(t["var"] > 0) & (t["perda"] >= C.ALERTA_PERDA_MIN)]
        else:
            t["var"] = [(a / m - 1) if m > 0 else float("nan") for a, m in zip(t["cli"], t["cli_media"])]
            quedas = t[(t["var"] <= -C.ALERTA_QUEDA) & (t["cli_dif"] <= -C.ALERTA_CLI_MIN)].sort_values("cli_dif")
            bons = t[(t["var"] > 0) & (t["cli_dif"] >= C.ALERTA_CLI_MIN)]
        bons = bons.sort_values("var", ascending=False).head(3)

        itens = []
        for cat in quedas.index:
            x = df[df["CAT"] == cat]
            if por_valor:
                it = x.groupby(["PERIODO", x["ITEM"].astype(str)])["VALOR"].sum().unstack(fill_value=0)
            else:
                pc = x.groupby(["PERIODO", x["ITEM"].astype(str), "COD_CLIENTE"])["VALOR"].sum()
                it = (pc > 0).groupby(level=[0, 1]).sum().unstack(fill_value=0)
            it = it.reindex(refs + [periodo]).fillna(0)
            d = (it.loc[periodo] - it.loc[refs].mean()).sort_values()
            itens.append(str(d.index[0]) if len(d) and d.iloc[0] < 0 else "")
        quedas = quedas.assign(item=itens)

        tot_a, tot_m = float(t["atual"].sum()), float(t["media"].sum())
        pc = df.groupby(["PERIODO", "COD_CLIENTE"])["VALOR"].sum()
        cli_eq = (pc > 0).groupby(level=0).sum().reindex(refs + [periodo]).fillna(0)
        c_a, c_m = float(cli_eq.loc[periodo]), float(cli_eq.loc[refs].mean())
        out[equipe] = {
            "modo": "valor" if por_valor else "clientes",
            "venda": tot_a, "media": tot_m,
            "clientes": c_a, "clientes_media": c_m,
            "var": ((tot_a / tot_m - 1) if tot_m else None) if por_valor else ((c_a / c_m - 1) if c_m else None),
            "perda": float(quedas["perda"].sum()), "cli_perda": float(quedas["cli_dif"].sum()),
            "quedas": [{"cat": c, **r} for c, r in quedas.to_dict("index").items()],
            "bons": [{"cat": c, **r} for c, r in bons.to_dict("index").items()],
        }
    return out


# --------------------------------------------------------------------------- e-mail
def _moeda(v: float, sinal: bool = False) -> str:
    """R$ 2,18 mi / R$ 303,2 mil / R$ 950 (com uma casa em mil, como no modelo aprovado)."""
    s = ("+" if v > 0 else "−" if v < 0 else "") if sinal else ("−" if v < 0 else "")
    a = abs(v)
    if a >= 1e6:
        t = f"{a / 1e6:,.2f} mi"
    elif a >= 1e3:
        t = f"{a / 1e3:,.1f} mil"
    else:
        t = f"{a:,.0f}"
    t = t.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s}R$ {t}"


def _pct(v, sinal=True) -> str:
    if v is None or pd.isna(v):
        return "—"
    s = ("+" if v > 0 else "−" if v < 0 else "") if sinal else ""
    casas = 1 if abs(v) < 0.1 else 0
    return f"{s}{abs(v) * 100:.{casas}f}%".replace(".", ",")


def _num(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def _cli_txt(d: float) -> str:
    k = int(round(d))
    if k == 0:
        return "mesmos clientes"
    return f"{abs(k)} cliente{'s' if abs(k) != 1 else ''} a {'mais' if k > 0 else 'menos'}"


def _titulo(nome: str) -> str:
    t = " ".join(p if p in {"&"} else p.capitalize() for p in str(nome).lower().split())
    return t.replace("Oral-b", "Oral-B")


def _mes_fechado(periodo: int, dia: int) -> bool:
    import calendar
    return dia >= calendar.monthrange(periodo // 100, periodo % 100)[1]


def assunto(equipe: str, info: dict, periodo: int, dia: int, fechamento: bool = False) -> str:
    """Ex.: Categorias P&G - sua equipe em NOV - 3 categorias em queda (no fechamento: ... em NOV - fechamento - ...)."""
    q = len(info["quedas"])
    fim = f"{q} categoria{'s' if q != 1 else ''} em queda" if q else "nenhuma categoria em queda"
    meio = " - fechamento" if fechamento else ""
    return f"Categorias P&G - sua equipe em {MESES_LONGOS[periodo % 100 - 1].upper()}{meio} - {fim}"


def corpo_html(equipe: str, info: dict, periodo: int, dia: int) -> str:
    """HTML do e-mail, com tabelas e estilos em linha para abrir bem no Gmail e no Outlook."""
    refs = [D.soma_meses(periodo, -i) for i in range(C.MESES_MEDIA, 0, -1)]
    nomes_ref = [MESES_LONGOS[p % 100 - 1] for p in refs]
    ref_txt = ", ".join(nomes_ref[:-1]) + " e " + nomes_ref[-1]
    mm = f"{periodo % 100:02d}"
    q = len(info["quedas"])
    esc = html.escape

    F = "font-family:Inter,Segoe UI,Arial,sans-serif;"
    por_valor = info.get("modo") == "valor"
    mes = MESES_LONGOS[periodo % 100 - 1]
    fechado = _mes_fechado(periodo, dia)
    quando = mes.upper() if fechado else f"01 a {dia:02d}/{mm}"
    media_rot = f"Média {nomes_ref[0]}–{nomes_ref[-1]}" + ("" if fechado else f" até dia {dia}")
    sub = (f"{mes.capitalize()} comparado com a média de {ref_txt}" if fechado
           else f"De 01 a {dia:02d}/{mm}, comparado com os mesmos dias de {ref_txt} (média)")
    pl, ver = ("s", "perderam") if q != 1 else ("", "perdeu")
    lim = _pct(C.ALERTA_QUEDA, sinal=False)
    if por_valor:
        titulo = (f"{esc(equipe)}, {q} categoria{pl} {'caíram' if q != 1 else 'caiu'} em venda" if q
                  else f"{esc(equipe)}, nenhuma categoria caiu em venda")
        intro = f"Categorias que venderam {lim} ou mais abaixo da média:" if q else ""
    else:
        titulo = (f"{esc(equipe)}, {q} categoria{pl} {ver} clientes" if q
                  else f"{esc(equipe)}, nenhuma categoria perdeu clientes")
        intro = f"Categorias que compraram com {lim} ou mais clientes a menos que a média:" if q else ""

    def caixa(rot, val, cor="#1d1d3a", extra=""):
        ex = f' <span style="font-size:13px;font-weight:600;">{extra}</span>' if extra else ""
        return (f'<td width="33%" valign="top" style="padding:0 5px;"><div style="background:#F3F2F8;border:1px solid #E4E3EE;'
                f'border-radius:10px;padding:10px 12px;"><div style="{F}font-size:11px;color:#777;'
                f'text-transform:uppercase;letter-spacing:.05em;">{rot}</div><div style="{F}font-size:18px;'
                f'font-weight:700;color:{cor};margin-top:2px;white-space:nowrap;">{val}{ex}</div></div></td>')

    var = info["var"]
    cor_var = "#B42318" if (var or 0) < 0 else "#067647"
    if por_valor:
        dif = info["venda"] - info["media"]
        caixas = (caixa(f"Venda {quando}", _moeda(info["venda"])) + caixa(media_rot, _moeda(info["media"]))
                  + caixa("Diferença", _moeda(dif, sinal=True).replace(",0 mil", " mil"), cor_var, f"({_pct(var)})"))
    else:
        dif = info["clientes"] - info["clientes_media"]
        caixas = (caixa(f"Clientes {quando}", _num(info["clientes"])) + caixa(media_rot, _num(info["clientes_media"]))
                  + caixa("Diferença", f"{'+' if dif > 0 else '−' if dif < 0 else ''}{_num(abs(dif))}",
                          cor_var, f"({_pct(var)})"))

    def detalhe(c):
        if por_valor:
            return (f'Vendeu {_moeda(c["atual"])} · média {_moeda(c["media"])} · <b style="color:#B42318;">'
                    f'{_moeda(-c["perda"])} a menos</b>')
        return (f'{_num(c["cli"])} clientes compraram · média {_num(c["cli_media"])} · <b style="color:#B42318;">'
                f'{_num(-c["cli_dif"])} clientes a menos</b>')

    cats = ""
    for c in info["quedas"]:
        item = (f'<div style="{F}font-size:12px;color:#777;margin-top:4px;">{"Item que mais caiu" if por_valor else "Item que mais perdeu clientes"}: '
                f'{esc(c["item"])}</div>') if c["item"] else ""
        cats += (f'<div style="background:#fff;border:1px solid #E4E3EE;border-left:4px solid #B42318;'
                 f'border-radius:10px;padding:12px 14px;margin-bottom:10px;">'
                 f'<table width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td style="{F}font-weight:700;font-size:15px;color:#1d1d3a;">{esc(_titulo(c["cat"]))}</td>'
                 f'<td align="right" style="{F}font-weight:700;font-size:15px;color:#B42318;">{_pct(c["var"])}</td>'
                 f'</tr></table><div style="{F}font-size:13px;color:#444;margin-top:4px;">{detalhe(c)}</div>{item}</div>')
    bloco_quedas = (f'<div style="{F}font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:#000080;'
                    f'font-weight:700;margin:6px 0 10px;">▼ {"Caíram" if por_valor else "Perderam clientes"}</div>{cats}') if q else ""
    bons = ""
    if info["bons"]:
        if por_valor:
            lista = " · ".join(f"{esc(_titulo(b['cat']))} {_moeda(b['perda'], sinal=True)}" for b in info["bons"])
        else:
            lista = " · ".join(f"{esc(_titulo(b['cat']))} +{_num(b['cli_dif'])} clientes" for b in info["bons"])
        bons = (f'<div style="background:#fff;border:1px solid #E4E3EE;border-left:4px solid #067647;'
                f'border-radius:10px;padding:10px 14px;{F}font-size:13px;color:#1d1d3a;margin-top:14px;">'
                f'<b style="color:#067647;">▲ {"Cresceram" if por_valor else "Ganharam clientes"}:</b> {lista}</div>')

    return (f'<!DOCTYPE html><html><body style="margin:0;padding:0;background:#EAE9F2;">'
            f'<table width="100%" cellpadding="0" cellspacing="0" style="background:#EAE9F2;"><tr><td align="center" '
            f'style="padding:28px 10px;"><table width="640" cellpadding="0" cellspacing="0" style="max-width:640px;'
            f'width:100%;background:#fff;border-radius:12px;overflow:hidden;">'
            f'<tr><td style="background:#000080;padding:22px 26px;color:#fff;">'
            f'<div style="font-family:Consolas,monospace;font-size:11px;letter-spacing:.12em;color:#C9CCF2;">'
            f'ANÁLISE DE CATEGORIAS P&amp;G · {"FECHAMENTO DE " + mes.upper() if fechado else "METADE DO MÊS"}</div>'
            f'<div style="{F}font-size:22px;font-weight:700;margin:6px 0 2px;color:#fff;">{titulo}</div>'
            f'<div style="{F}font-size:13px;color:#DADCF5;">{sub}</div></td></tr>'
            f'<tr><td style="padding:22px 26px;">'
            f'<table width="100%" cellpadding="0" cellspacing="0" style="margin:0 -5px 18px;"><tr>{caixas}</tr></table>'
            + (f'<p style="{F}font-size:14px;line-height:1.5;margin:0 0 10px;color:#1d1d3a;">{intro}</p>' if intro else "")
            + f'{bloco_quedas}{bons}</td></tr></table></td></tr></table></body></html>')


def enviar(para: str, assunto_txt: str, corpo: str, copia: bool = True) -> None:
    cfg = config_email()
    if not copia:
        cfg["copia"] = []
    msg = MIMEText(corpo, "html", "utf-8")
    msg["Subject"] = assunto_txt
    msg["From"] = formataddr((cfg["nome"], cfg["remetente"]))
    msg["To"] = para
    if cfg["copia"]:
        msg["Cc"] = ", ".join(cfg["copia"])
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(cfg["remetente"], cfg["senha"].replace(" ", ""))
        s.sendmail(cfg["remetente"], [para] + cfg["copia"], msg.as_string())


def enviar_todos(vendas: pd.DataFrame, periodo: int, dia: int,
                 fechamento: bool = False) -> tuple[list[str], list[str]]:
    """Manda um e-mail para cada supervisor com e-mail nos Secrets. Devolve (enviados, erros)."""
    dados_eq = calcular(vendas, periodo, dia)
    emails = supervisores()
    feitos, erros = [], []
    for equipe, info in dados_eq.items():
        para = emails.get(equipe)
        if not para:
            continue
        try:
            enviar(para, assunto(equipe, info, periodo, dia, fechamento), corpo_html(equipe, info, periodo, dia))
            feitos.append(equipe)
        except Exception as e:
            erros.append(f"{equipe}: {e}")
    return feitos, erros
