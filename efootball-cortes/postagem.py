#!/usr/bin/env python3
"""
Fila de postagem: percebe os cortes novos, escreve titulo/legenda/hashtags de cada
rede e encaixa cada um no proximo horario livre da agenda.

    python postagem.py                    (confere a pasta de cortes uma vez)
    python postagem.py --vigiar           (fica rodando e pega todo corte novo)
    python postagem.py --horarios 12:00,19:00,21:30

Gera:
  fila_postagem.csv           a agenda (abre no Excel): quando postar o que e onde
  <corte>.txt (ao lado do video)  textos prontos para copiar e colar em cada rede

O coletar.py chama isto sozinho depois de cortar.
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
USUARIO = "FH_CWB"
HORARIOS = "12:00,18:30,21:00"  # horarios de Brasilia em que o publico gamer mais rola o feed
CAMPOS = ["id", "data", "hora", "tipo", "duracao_s", "redes", "titulo", "pergunta", "arquivo", "textos",
          "status"]

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

# --------------------------------------------------------------------------- #
# Textos
# --------------------------------------------------------------------------- #

# {div} so aparece quando a divisao da partida e conhecida (cortes.py --divisao)
TITULOS_GOL = [
    "Que golaço foi esse?! ⚽🔥", "Esse eu tive que postar 😮‍💨⚽", "Finalização de respeito 🎯",
    "Pintura no eFootball 🎨⚽", "Gol pra ver no repeat 🔁⚽", "Olha a frieza nesse gol 🥶⚽",
    "Esse gol merecia replay em câmera lenta 🎥",
    "Golaço na {div} 🔥", "Na {div} também sai pintura 🎨⚽",
]
TITULOS_LANCE = [
    "Que lance! 😱", "Olha essa jogada 👀", "Lance absurdo no eFootball ⚽",
    "Não acreditei nesse lance 🤯", "Essa jogada merecia gol 😮‍💨", "Que troca de passes 🔥",
    "Lance da {div} 🔥", "Na {div} o jogo é assim 😤",
]
TITULOS_COMP = [
    "Top {n} lances da rodada 🔥", "{n} lances do eFootball que você precisa ver ⚽",
    "Melhores momentos da semana no eFootball 🔥", "Só lance bom: {n} jogadas 😤",
    "{n} lances da {div} 🔥",
]
PERGUNTAS = [  # comentario puxa alcance: sempre termina com uma pergunta
    "Qual nota você dá? 0 a 10 👇", "Você faria diferente? 👇", "Foi talento ou sorte? 👇",
    "Comenta seu time no eFootball 👇", "Já fez um desses? 👇", "Qual o melhor dos lances? 👇",
    "Quem você coloca nesse ataque? 👇",
]
TAGS = {
    "youtube": "#eFootball #PS5 #futebol #gol #shorts",
    "tiktok": "#efootball #ps5 #futebol #gol #fyp",
    "instagram": "#efootball #ps5 #futebol #gol #reels #gamer #futebolvirtual",
    "kwai": "#efootball #ps5 #futebol #gol #kwai",
}


def sortear(rnd: random.Random, opcoes: list[str], evitar) -> str:
    """Sorteia entre as opcoes nao usadas; se todas foram, a usada ha mais tempo."""
    evitar = list(evitar)
    livres = [o for o in opcoes if o not in evitar]
    if livres:
        return rnd.choice(livres)
    return min(opcoes, key=lambda o: max(i for i, e in enumerate(evitar) if e == o))


def opcoes(lista: list[str], n: int, div: str) -> list[str]:
    div_txt = f"{div}ª Divisão" if div else ""
    return [t.format(n=n, div=div_txt) for t in lista if div or "{div}" not in t]


def gerar_textos(semente: str, tipo: str, gol: bool, n: int, usuario: str,
                 evitar: list[str] = (), div: str = "") -> dict:
    """evitar: titulos e perguntas dos posts recentes, para o perfil nao ficar repetitivo.
    div: divisao da partida ("1", "2" ou "3"), quando conhecida."""
    rnd = random.Random(semente)
    if tipo == "compilacao":
        titulo = sortear(rnd, opcoes(TITULOS_COMP, n, div), evitar)
    else:
        titulo = sortear(rnd, opcoes(TITULOS_GOL if gol else TITULOS_LANCE, n, div), evitar)
    partida = f" Partida da {div}ª Divisão." if div else ""
    pergunta = sortear(rnd, PERGUNTAS, evitar)
    yt_titulo = f"{titulo} #eFootball #shorts"[:100]
    return {
        "titulo": titulo,
        "pergunta": pergunta,
        "youtube_titulo": yt_titulo,
        "youtube_descricao": (
            f"{titulo}\n\n{pergunta}\n\n"
            f"Gols e lances do eFootball, direto do PS5.{partida} Tem live toda semana aqui no canal.\n"
            f"🔔 Se inscreve pra não perder os próximos lances.\n\n{TAGS['youtube']}"),
        "tiktok": f"{titulo} {pergunta}\n{TAGS['tiktok']}",
        "instagram": (f"{titulo}\n\n{pergunta}\n\nSegue @{usuario} pra mais lances do eFootball ⚽\n.\n"
                      f"{TAGS['instagram']}"),
        "kwai": f"{titulo} {pergunta}\n{TAGS['kwai']}",
    }


def escrever_txt(destino: Path, t: dict, redes: str, quando: str, duracao: float) -> None:
    aviso = ""
    if duracao and duracao <= 60:
        aviso = ("\n(No TikTok, so videos com MAIS de 1 minuto contam para o Creator Rewards. "
                 "Este serve para crescer seguidores; as compilacoes servem para ganhar.)\n")
    destino.write_text(
        f"POSTAR: {quando}  |  redes: {redes}\n{aviso}\n"
        f"===== YOUTUBE (Shorts) =====\nTitulo:\n{t['youtube_titulo']}\n\nDescricao:\n{t['youtube_descricao']}\n\n"
        f"===== TIKTOK =====\n{t['tiktok']}\n\n"
        f"===== INSTAGRAM (Reels) =====\n{t['instagram']}\n\n"
        f"===== KWAI =====\n{t['kwai']}\n",
        encoding="utf-8")


# --------------------------------------------------------------------------- #
# Fila e agenda
# --------------------------------------------------------------------------- #

def duracao(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def ler_fila(arq: Path) -> list[dict]:
    if not arq.exists():
        return []
    with open(arq, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def gravar_fila(arq: Path, fila: list[dict]) -> None:
    tmp = arq.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(fila)
    try:
        tmp.replace(arq)
    except PermissionError:
        sys.exit(f"Feche o {arq.name} no Excel e rode de novo.")


def proximos_horarios(ocupados: set[str], horarios: list[str], agora: datetime):
    dia = agora.date()
    while True:
        for h in horarios:
            hh, mm = map(int, h.split(":"))
            quando = datetime(dia.year, dia.month, dia.day, hh, mm)
            chave = quando.strftime("%Y-%m-%d %H:%M")
            # pelo menos 1 h de folga para dar tempo de subir o video
            if quando > agora + timedelta(hours=1) and chave not in ocupados:
                ocupados.add(chave)
                yield quando
        dia += timedelta(days=1)


def novos_cortes(pasta_cortes: Path, conhecidos: set[str]) -> list[dict]:
    """Cortes verticais ainda fora da fila, com dados do cortes.csv de cada partida."""
    itens = []
    for csv_arq in sorted(pasta_cortes.rglob("cortes.csv")):
        partida = csv_arq.parent
        info = {}
        n_linhas = 0
        with open(csv_arq, encoding="utf-8-sig", newline="") as f:
            for linha in csv.DictReader(f, delimiter=";"):
                n_linhas += 1
                for nome in (linha.get("arquivos") or "").split(" | "):
                    info[nome.strip()] = linha
        verticais = sorted(partida.glob("*_vertical.mp4"))
        # numero de lances: linhas do cortes.csv (a compilacao de clipes nao tem os cortes na pasta)
        n_cortes = max(n_linhas, sum(1 for v in verticais if not v.name.startswith("compilacao")))
        for v in verticais:
            rel = str(v.relative_to(pasta_cortes)).replace("\\", "/")
            if rel in conhecidos:
                continue
            comp = v.name.startswith("compilacao")
            linha = info.get(v.name, {})
            try:
                pont = float(linha.get("pontuacao") or 0)
            except ValueError:
                pont = 0.0
            itens.append({"video": v, "rel": rel, "tipo": "compilacao" if comp else "corte",
                          "gol": linha.get("provavel_gol") == "sim", "pontuacao": pont,
                          "div": (linha.get("divisao") or next(iter(info.values()), {}).get("divisao") or "").strip(),
                          "n": n_cortes})
    # melhores lances primeiro; compilacoes por ultimo
    itens.sort(key=lambda x: (x["tipo"] == "compilacao", -x["pontuacao"]))
    return itens


def atualizar(pasta_cortes: Path, arq_fila: Path | None = None, horarios: str = HORARIOS,
              usuario: str = USUARIO) -> int:
    pasta_cortes = Path(pasta_cortes)
    if not pasta_cortes.is_dir():
        return 0
    arq_fila = arq_fila or pasta_cortes.parent / "fila_postagem.csv"
    fila = ler_fila(arq_fila)
    conhecidos = {l["arquivo"] for l in fila}
    novos = novos_cortes(pasta_cortes, conhecidos)
    if not novos:
        return 0
    ocupados = {f"{l['data']} {l['hora']}" for l in fila if l.get("data")}
    lista_h = [h.strip() for h in horarios.split(",") if h.strip()]
    slots = proximos_horarios(ocupados, lista_h, datetime.now())
    prox_id = max([int(l["id"]) for l in fila if str(l.get("id", "")).isdigit()] or [0]) + 1
    print(f"\n{len(novos)} corte(s) novo(s) na fila de postagem:")
    for it in novos:
        quando = next(slots)
        dur = duracao(it["video"])
        if it["tipo"] == "compilacao":
            redes = "tiktok, youtube" if dur > 60 else "youtube, tiktok, instagram, kwai"
        else:
            redes = "youtube, tiktok, instagram, kwai"
        recentes = fila[-6:]
        evitar = [l["titulo"] for l in recentes] + [l.get("pergunta", "") for l in recentes[-4:]]
        t = gerar_textos(it["rel"], it["tipo"], it["gol"], it["n"], usuario, evitar, it["div"])
        txt = it["video"].with_suffix(".txt")
        escrever_txt(txt, t, redes, quando.strftime("%d/%m %H:%M"), dur)
        fila.append({"id": prox_id, "data": quando.strftime("%Y-%m-%d"), "hora": quando.strftime("%H:%M"),
                     "tipo": it["tipo"], "duracao_s": round(dur), "redes": redes, "titulo": t["titulo"],
                     "pergunta": t["pergunta"], "arquivo": it["rel"], "textos": str(txt.relative_to(pasta_cortes)).replace("\\", "/"),
                     "status": "pendente"})
        print(f"  #{prox_id:<3} {quando:%d/%m %H:%M}  {t['titulo']}  ({it['rel']})")
        prox_id += 1
    fila.sort(key=lambda l: (l.get("data") or "9999", l.get("hora") or ""))
    gravar_fila(arq_fila, fila)
    print(f"Agenda: {arq_fila}")
    return len(novos)


def main(argv=None) -> None:
    padrao = (Path.home() / "Videos" if (Path.home() / "Videos").is_dir() else Path.home()) / "eFootball"
    ap = argparse.ArgumentParser(description="Fila de postagem dos cortes (titulos, legendas e agenda).")
    ap.add_argument("--cortes", default=str(padrao / "cortes"), help="pasta com os cortes")
    ap.add_argument("--horarios", default=HORARIOS, help="horarios de postagem por dia (Brasilia)")
    ap.add_argument("--usuario", default=USUARIO)
    ap.add_argument("--vigiar", action="store_true", help="fica rodando e pega todo corte novo")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"\d{1,2}:\d{2}(,\s*\d{1,2}:\d{2})*", args.horarios.strip()):
        ap.error("horarios no formato 12:00,18:30,21:00")
    while True:
        n = atualizar(Path(args.cortes), horarios=args.horarios, usuario=args.usuario)
        if not args.vigiar:
            if not n:
                print("Nenhum corte novo.")
            return
        time.sleep(30)


if __name__ == "__main__":
    main()
