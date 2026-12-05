#!/usr/bin/env python3
"""
Baixa audios do myinstants.com para a pasta de memes.

    python baixar_memes.py https://www.myinstants.com/pt/instant/uepa-12345/
    python baixar_memes.py "https://www.myinstants.com/pt/search/?name=meme" --max 15
    python baixar_memes.py https://www.myinstants.com/media/sounds/uepa.mp3

- Link de um som (/instant/...): baixa aquele som.
- Link de busca ou de lista: baixa os sons da pagina (ate --max).
- Link direto de .mp3: baixa o arquivo.
Arquivos que ja existem na pasta sao pulados.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) cortes-efootball/1.0"
SOM = re.compile(r"""/media/sounds/[^'"\s<>)]+?\.(?:mp3|wav|ogg|m4a)""", re.I)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


def baixar(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def nome_seguro(txt: str) -> str:
    txt = urllib.parse.unquote(txt)
    txt = re.sub(r"[^\w\-. ]+", "_", txt, flags=re.UNICODE).strip(" ._")
    return txt[:80] or "meme"


def sons_da_pagina(url: str) -> list[tuple[str, str]]:
    """(url_do_audio, nome_sugerido) encontrados na pagina."""
    html = baixar(url).decode("utf-8", errors="replace")
    vistos, sons = set(), []
    for caminho in SOM.findall(html):
        absoluto = urllib.parse.urljoin(url, caminho)
        if absoluto not in vistos:
            vistos.add(absoluto)
            sons.append((absoluto, Path(urllib.parse.urlparse(absoluto).path).stem))
    if "/instant/" in urllib.parse.urlparse(url).path and sons:
        # pagina de um som: o primeiro e o principal (os outros sao "relacionados")
        return sons[:1]
    return sons


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Baixa audios do myinstants para a pasta de memes.")
    ap.add_argument("links", nargs="+")
    ap.add_argument("-o", "--pasta", default=str(Path(__file__).with_name("memes")))
    ap.add_argument("--max", type=int, default=20, help="maximo de sons por pagina de busca")
    args = ap.parse_args(argv)

    pasta = Path(args.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    total = 0
    for link in args.links:
        link = link.strip()
        try:
            if SOM.search(urllib.parse.urlparse(link).path):
                sons = [(link, Path(urllib.parse.urlparse(link).path).stem)]
            else:
                sons = sons_da_pagina(link)[: args.max]
        except Exception as e:
            print(f"! nao consegui abrir {link}: {e}")
            continue
        if not sons:
            print(f"! nenhum audio encontrado em {link}")
            continue
        for url_som, nome in sons:
            ext = Path(urllib.parse.urlparse(url_som).path).suffix.lower() or ".mp3"
            destino = pasta / (nome_seguro(nome) + ext)
            if destino.exists():
                print(f"  ja existe: {destino.name}")
                continue
            try:
                dados = baixar(url_som)
            except Exception as e:
                print(f"! falhou {url_som}: {e}")
                continue
            destino.write_bytes(dados)
            total += 1
            print(f"  baixado: {destino.name}")
            time.sleep(0.5)  # sem pressa: nao sobrecarrega o site
    print(f"\n{total} audio(s) novo(s) em {pasta}")


if __name__ == "__main__":
    main()
