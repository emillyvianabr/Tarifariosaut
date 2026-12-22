"""Coleta o tarifário das atrações listadas em sites.yaml.

O robô navega como um visitante: abre a loja, escolhe a data no calendário
e lê os preços exibidos na tela.

Saídas:
  dados/historico.csv  - todas as coletas acumuladas
  docs/dados.json      - mesmo conteúdo, lido pelo painel (GitHub Pages)
"""
import csv
import json
import re
import sys
from datetime import datetime, timezone, timedelta, date
from pathlib import Path

import yaml
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).parent
HISTORICO = RAIZ / "dados" / "historico.csv"
JSON_PAINEL = RAIZ / "docs" / "dados.json"
EXTRAIR_JS = (RAIZ / "extrair.js").read_text(encoding="utf-8")
CAMPOS = ["data_coleta", "antecedencia", "data_visita", "atracao", "tipo_ingresso", "preco", "url", "status"]
BRT = timezone(timedelta(hours=-3))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
DIAS_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}


# ---------------------------------------------------------------- utilidades
def para_float(texto):
    texto = (texto or "").replace("\xa0", " ")
    m = re.search(r"R\$\s*([\d.]+(?:,\d{1,2})?)", texto) or re.search(r"([\d.]+,\d{2})", texto)
    if not m:
        return None
    v = float(m.group(1).replace(".", "").replace(",", "."))
    return v if v > 0 else None


def limpar(texto):
    return re.sub(r"\s+", " ", texto or "").strip()[:120]


def resolver_datas(regras, hoje):
    """'+7' = daqui a 7 dias; 'sabado' = próximo sábado; '2027-01-15' = data fixa."""
    datas = []
    for r in regras or ["+7"]:
        r = str(r).strip().lower()
        if r.startswith("+") or r.isdigit():
            d = hoje + timedelta(days=int(r.lstrip("+")))
        elif r in DIAS_SEMANA:
            d = hoje + timedelta(days=(DIAS_SEMANA[r] - hoje.weekday()) % 7 or 7)
        else:
            d = datetime.strptime(r, "%Y-%m-%d").date()
        if d not in [x for _, x in datas]:
            datas.append((r, d))
    return datas


def preencher(texto, d, fmt):
    """Troca marcadores pela data de visita."""
    if d is None or not isinstance(texto, str):
        return texto
    ts = int(datetime(d.year, d.month, d.day, tzinfo=BRT).timestamp() * 1000)
    trocas = {
        "{data}": d.strftime(fmt), "{dia}": str(d.day), "{dia2}": f"{d.day:02d}",
        "{mes}": str(d.month), "{mes2}": f"{d.month:02d}", "{mes0}": str(d.month - 1),
        "{ano}": str(d.year), "{ts}": str(ts),
    }
    for k, v in trocas.items():
        texto = texto.replace(k, v)
    return texto


def meses_ate(d, hoje):
    return (d.year - hoje.year) * 12 + d.month - hoje.month


# ---------------------------------------------------------------- navegação
def executar_passos(page, passos, d, fmt, hoje):
    for passo in passos or []:
        (acao, arg), = passo.items()
        arg = preencher(arg, d, fmt)
        if acao == "esperar":
            page.wait_for_timeout(int(arg))
        elif acao == "avancar_mes":
            for _ in range(max(0, meses_ate(d, hoje)) if d else 0):
                page.locator(arg).first.click(timeout=10000)
                page.wait_for_timeout(1500)
        elif acao in ("clicar", "clicar_se_existir"):
            try:
                page.locator(arg).first.click(timeout=15000)
                page.wait_for_timeout(2500)
            except Exception:
                if acao == "clicar":
                    raise RuntimeError(f"não encontrei '{arg}' (data indisponível ou layout mudou)")
        else:
            raise ValueError(f"passo desconhecido: {acao}")


def extrair(page, cfg, d, fmt):
    linhas = []
    if cfg.get("item"):
        for card in page.locator(preencher(cfg["item"], d, fmt)).all():
            if not card.is_visible():
                continue
            preco_el = card.locator(cfg["preco"]).first if cfg.get("preco") else card
            valor = para_float(preco_el.inner_text()) if preco_el.count() else None
            if valor is None:
                continue
            if cfg.get("tipo_fixo"):
                tipo = cfg["tipo_fixo"]
            elif cfg.get("tipo") and card.locator(cfg["tipo"]).count():
                tipo = limpar(card.locator(cfg["tipo"]).first.inner_text())
            else:
                tipo = "Ingresso"
            linhas.append((tipo, valor))
    else:
        for r in page.evaluate(EXTRAIR_JS):
            valor = para_float(r["valor"])
            if valor is None:
                continue
            partes = [p for p in (r["rotulo"], r["contexto"]) if p]
            if len(partes) == 2 and partes[1].lower() in partes[0].lower():
                partes = partes[:1]
            tipo = cfg.get("tipo_fixo") or limpar(" - ".join(partes)) or "Ingresso"
            linhas.append((tipo, valor))
    # remove duplicados mantendo a ordem
    return list(dict.fromkeys(linhas))


# ---------------------------------------------------------------- lojas Gramado Parks
def ler_gramado_parks(page, d):
    """Abre cada produto da loja e lê o preço de cada tipo de ingresso.

    A tela principal só mostra "a partir de R$ ..."; o valor real de cada
    tipo (adulto, criança...) aparece na janela de seleção de quantidades.
    """
    abrir = 'button[\\@click^="openModal("]:visible'
    combos = 'button[\\@click="openSelector = true"]:visible'
    page.wait_for_selector(abrir, timeout=20000)
    endereco = page.url
    linhas = []

    for i in range(page.locator(abrir).count()):
        botao = page.locator(abrir).nth(i)
        produto = re.findall(r"'([^']*)'", botao.get_attribute("@click"))[-1]
        botao.click()
        nomes = page.locator('span[x-text="product.name"]:visible')
        nomes.first.wait_for(timeout=15000)
        for n in nomes.all():
            linha = n.locator("xpath=..")
            preco = linha.locator('span[x-text*="product.price_formatted"]').inner_text()
            # nome + faixa etária, sem os preços
            rotulo = limpar(re.sub(r"(De:\s*)?-?\s*R\$\s*[\d.,]+", "", linha.inner_text())).strip(" -")
            valor = para_float(preco)
            if valor:
                linhas.append((limpar(f"{produto} - {rotulo}"), valor))
        page.goto(endereco, wait_until="domcontentloaded")  # fecha a janela
        page.wait_for_selector(abrir, timeout=20000)
        page.wait_for_timeout(1500)

    if page.locator(combos).count():
        page.locator(combos).first.click()
        lista = page.locator('[x-show="openSelector"]:visible').first
        lista.wait_for(timeout=15000)
        nome = None
        precos = []
        for t in (x.strip() for x in lista.inner_text().split("\n") if x.strip()):
            if t.lower().startswith("combo "):
                nome, precos = t, []
            elif t.startswith("R$"):
                precos.append(para_float(t))
            elif t.upper() == "SELECIONAR INGRESSOS" and nome and precos:
                linhas.append((nome, precos[-1]))  # o último é o preço com desconto
                nome = None
    return linhas


def coletar_pagina(ctx, cfg, url, agora, regra, d, hoje):
    fmt = cfg.get("formato_data", "%Y-%m-%d")
    url = preencher(url, d, fmt)
    dv = d.isoformat() if d else ""
    base = [agora, regra, dv, cfg["nome"]]
    page = ctx.new_page()
    # pop-up de propaganda que cobre os botões em algumas lojas
    page.route(re.compile(r"getsitecontrol|getsitectrl"), lambda rota: rota.abort())
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        page.wait_for_timeout(int(cfg.get("espera_inicial", 3000)))
        titulo = page.title().lower()
        if any(k in titulo for k in ("um momento", "verificando", "just a moment", "attention required", "verificação")):
            raise RuntimeError("site bloqueou o acesso automático (verificação anti-robô)")
        executar_passos(page, cfg.get("passos"), d, fmt, hoje)
        if cfg.get("loja") == "gramado_parks":
            if f"date={dv}" not in page.url:
                raise RuntimeError("a loja não aceitou a data de visita pedida")
            if "Nenhum produto disponível" in page.inner_text("body"):
                raise RuntimeError("a loja não está vendendo ingresso para esta data")
            linhas = list(dict.fromkeys(ler_gramado_parks(page, d)))
            if not linhas:
                return [base + ["", "", url, "sem_precos"]]
            return [base + [t, f"{v:.2f}", url, "ok"] for t, v in linhas]
        if not cfg.get("item"):
            try:
                page.wait_for_function("document.body.innerText.includes('R$')", timeout=15000)
            except Exception:
                pass
        page.wait_for_timeout(1500)
        linhas = extrair(page, cfg, d, fmt)
        if not linhas:
            return [base + ["", "", url, "sem_precos"]]
        return [base + [t, f"{v:.2f}", url, "ok"] for t, v in linhas]
    except Exception as e:
        msg = limpar(str(e).splitlines()[0])[:100]
        print(f"    erro: {msg}")
        return [base + ["", "", url, "erro: " + msg]]
    finally:
        page.close()


# ---------------------------------------------------------------- principal
def main():
    config = yaml.safe_load((RAIZ / "sites.yaml").read_text(encoding="utf-8"))
    agora_dt = datetime.now(BRT)
    hoje = agora_dt.date()
    agora = agora_dt.strftime("%Y-%m-%d %H:%M")
    regras_padrao = config.get("datas_visita", ["+7"])
    filtro = sys.argv[1].lower() if len(sys.argv) > 1 else None  # ex.: python coletor.py snowland

    novas = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(locale="pt-BR", user_agent=UA, viewport={"width": 1366, "height": 900})
        for cfg in config.get("atracoes", []):
            if cfg.get("ativo") is False or (filtro and filtro not in cfg["nome"].lower()):
                continue
            urls = cfg["url"] if isinstance(cfg["url"], list) else [cfg["url"]]
            if cfg.get("usa_data", True):
                datas = resolver_datas(cfg.get("datas_visita", regras_padrao), hoje)
            else:
                datas = [("sem data", None)]
            for regra, d in datas:
                for url in urls:
                    print(f"{cfg['nome']} | visita {d or '-'} ({regra}) | {url}")
                    r = coletar_pagina(ctx, cfg, url, agora, regra, d, hoje)
                    print(f"    {sum(1 for x in r if x[-1] == 'ok')} preços")
                    novas.extend(r)
        browser.close()

    if filtro:  # modo teste: não grava
        for n in novas:
            print(n)
        return 0

    HISTORICO.parent.mkdir(exist_ok=True)
    novo = not HISTORICO.exists()
    with HISTORICO.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(CAMPOS)
        w.writerows(novas)
    with HISTORICO.open(encoding="utf-8") as f:
        todos = list(csv.DictReader(f))
    JSON_PAINEL.parent.mkdir(exist_ok=True)
    JSON_PAINEL.write_text(json.dumps({"atualizado_em": agora, "registros": todos}, ensure_ascii=False),
                           encoding="utf-8")
    falhas = [n for n in novas if n[-1] != "ok"]
    print(f"\n{len(novas) - len(falhas)} preços coletados, {len(falhas)} consultas com problema.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
