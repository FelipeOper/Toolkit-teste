#!/usr/bin/env python3
"""
Coleta automatica das gravacoes do eFootball e (opcional) corte na sequencia.

O PS5 nao deixa o PC puxar os videos pela rede. Os caminhos que da para
automatizar sao dois:

  1) PEN DRIVE  - voce copia os videos para o pen drive no PS5 (Galeria de Midia)
                  e espeta no PC. O script percebe, copia so o que e novo e corta.
        python coletar.py pendrive --vigiar --cortar

  2) LIVE       - voce transmite do PS5 para o YouTube/Twitch (a live vira video
                  no canal). O script baixa as lives novas e corta. Da para
                  agendar para rodar todo dia sozinho.
        python coletar.py live https://www.youtube.com/@SEUCANAL/streams --cortar

Tudo vai para a pasta --destino (padrao: Videos/eFootball):
    gravacoes/   videos coletados
    cortes/      cortes prontos (com --cortar)
    coletados.txt  o que ja foi pego (nao baixa nem copia de novo)
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import cortes  # noqa: E402  (mesmo diretorio)
import postagem  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


def destino_padrao() -> Path:
    videos = Path.home() / "Videos"
    return (videos if videos.is_dir() else Path.home()) / "eFootball"


# --------------------------------------------------------------------------- #
# Registro do que ja foi coletado
# --------------------------------------------------------------------------- #

class Registro:
    def __init__(self, pasta: Path):
        self.arq = pasta / "coletados.txt"
        self.itens = set()
        if self.arq.exists():
            self.itens = set(self.arq.read_text(encoding="utf-8").splitlines())

    def tem(self, chave: str) -> bool:
        return chave in self.itens

    def add(self, chave: str) -> None:
        self.itens.add(chave)
        with open(self.arq, "a", encoding="utf-8") as f:
            f.write(chave + "\n")


# --------------------------------------------------------------------------- #
# Pen drive
# --------------------------------------------------------------------------- #

def raizes_candidatas() -> list[Path]:
    if os.name == "nt":
        import ctypes
        mascara = ctypes.windll.kernel32.GetLogicalDrives()
        return [Path(f"{l}:\\") for i, l in enumerate(string.ascii_uppercase)
                if mascara >> i & 1 and l not in "AC"]
    raizes = []
    for base in ("/Volumes", "/media", "/run/media", "/mnt"):
        b = Path(base)
        if not b.is_dir():
            continue
        for p in b.iterdir():
            raizes.append(p)
            if p.is_dir() and base in ("/media", "/run/media"):  # /media/<usuario>/<disco>
                try:
                    raizes += [q for q in p.iterdir() if q.is_dir()]
                except PermissionError:
                    pass
    return raizes


def pasta_ps5(raiz: Path) -> Path | None:
    """A pasta PS5 que o console cria no pen drive ao copiar capturas."""
    try:
        for p in raiz.iterdir():
            if p.is_dir() and p.name.upper() == "PS5":
                return p
    except (PermissionError, OSError):
        pass
    return None


def copiar_com_progresso(origem: Path, destino: Path) -> None:
    total = origem.stat().st_size
    parcial = destino.with_name(destino.name + ".parcial")
    feito, ultimo = 0, -1
    with open(origem, "rb") as fo, open(parcial, "wb") as fd:
        while True:
            bloco = fo.read(8 * 1024 * 1024)
            if not bloco:
                break
            fd.write(bloco)
            feito += len(bloco)
            pct = int(feito * 100 / total) if total else 100
            if pct // 10 != ultimo:
                ultimo = pct // 10
                print(f"\r    {pct:3d}%  ({feito / 1e9:.2f} de {total / 1e9:.2f} GB)", end="", flush=True)
    print()
    if parcial.stat().st_size != total:
        parcial.unlink()
        raise RuntimeError("copia incompleta (o pen drive foi removido?)")
    shutil.copystat(origem, parcial)
    os.replace(parcial, destino)


def coletar_da_pasta(origem: Path, gravacoes: Path, reg: Registro) -> list[Path]:
    novos = []
    videos = sorted(p for p in origem.rglob("*")
                    if p.is_file() and p.suffix.lower() in cortes.EXTENSOES
                    and not p.name.startswith("._")  # lixo do macOS
                    and "cortes" not in p.parts and not cortes.GERADO_POR_MIM.match(p.name))
    for v in videos:
        chave = f"usb|{v.name}|{v.stat().st_size}"
        if reg.tem(chave):
            continue
        destino = gravacoes / v.name
        n = 2
        while destino.exists():
            destino = gravacoes / f"{v.stem}_{n}{v.suffix}"
            n += 1
        print(f"  copiando {v.name}")
        copiar_com_progresso(v, destino)
        reg.add(chave)
        novos.append(destino)
    return novos


def modo_pendrive(args, gravacoes: Path, reg: Registro) -> None:
    def varrer(vistos: set[Path]) -> list[Path]:
        novos = []
        if args.origem:
            fontes = [Path(args.origem)]
        else:
            fontes = []
            for raiz in raizes_candidatas():
                ps5 = pasta_ps5(raiz)
                if ps5 and raiz not in vistos:
                    fontes.append(ps5)
                    vistos.add(raiz)
        for f in fontes:
            print(f"\nPen drive encontrado: {f}")
            achados = coletar_da_pasta(f, gravacoes, reg)
            print(f"  {len(achados)} video(s) novo(s)" + (". Ja pode tirar o pen drive." if achados else ""))
            novos += achados
        return novos

    vistos: set[Path] = set()
    if not args.vigiar:
        novos = varrer(vistos)
        if not vistos and not args.origem:
            print("Nenhum pen drive com a pasta PS5 encontrado.\n"
                  "No PS5: Galeria de Midia > selecione os videos > ... > Copiar para unidade USB.")
        cortar(novos, args)
        return

    print("Vigiando pen drives (Ctrl+C para parar). Espete o pen drive com as gravacoes do PS5.")
    try:
        while True:
            novos = varrer(vistos)
            cortar(novos, args)
            # esquece pen drives removidos, para pegar de novo quando voltarem
            vistos = {r for r in vistos if pasta_ps5(r)}
            if args.origem:
                return
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nparado.")


# --------------------------------------------------------------------------- #
# Lives (YouTube / Twitch) via yt-dlp
# --------------------------------------------------------------------------- #

def comando_ytdlp() -> list[str]:
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        pass
    if shutil.which("yt-dlp"):
        return ["yt-dlp"]
    sys.exit("Falta o yt-dlp. Instale com:  python -m pip install -U yt-dlp")


def modo_live(args, gravacoes: Path, reg: Registro) -> None:
    arquivo_reg = reg.arq.with_name("lives_baixadas.txt")
    cmd = comando_ytdlp() + [
        "--download-archive", str(arquivo_reg),
        "--playlist-end", str(args.ultimas),
        # so lives que ja terminaram e ja foram processadas pela plataforma
        "--match-filter", "live_status!=?is_live & live_status!=?is_upcoming & live_status!=?post_live",
        "-f", f"bv*[height<={args.altura}]+ba/b[height<={args.altura}]/b",
        "--merge-output-format", "mp4",
        "-o", str(gravacoes / "%(upload_date>%Y-%m-%d)s_%(title).70B_%(id)s.%(ext)s"),
        "--no-progress", "--print", "after_move:filepath", "--no-simulate",
        "--ignore-errors",
    ] + args.links
    print("Procurando lives novas...")
    r = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, errors="replace")
    novos = [Path(l.strip()) for l in r.stdout.splitlines() if l.strip() and Path(l.strip()).is_file()]
    print(f"  {len(novos)} live(s) nova(s) baixada(s)")
    for n in novos:
        print(f"    {n.name}")
    cortar(novos, args)


# --------------------------------------------------------------------------- #
# Corte
# --------------------------------------------------------------------------- #

def cortar(videos: list[Path], args) -> None:
    if not videos or not args.cortar:
        return
    extra = shlex.split(args.opcoes or "", posix=(os.name != "nt"))
    extra = [e.strip('"') for e in extra]
    if "--memes" not in extra and (AQUI / "memes").is_dir() and any((AQUI / "memes").iterdir()):
        extra += ["--memes", str(AQUI / "memes")]
    if "-o" not in extra and "--saida" not in extra:
        extra += ["-o", str(Path(args.destino) / "cortes")]
    # compilacao > 1 min e o formato que conta para o Creator Rewards do TikTok
    if "--sem-compilacao" in extra:
        extra.remove("--sem-compilacao")
    elif "--compilacao" not in extra:
        extra.append("--compilacao")
    print("\nCortando os videos novos...")
    cortes.main([str(v) for v in videos] + extra)
    pasta = Path(extra[extra.index("-o") + 1]) if "-o" in extra else Path(extra[extra.index("--saida") + 1])
    postagem.atualizar(pasta, Path(args.destino) / "fila_postagem.csv")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Coleta as gravacoes do eFootball (pen drive ou lives).")
    ap.add_argument("--destino", default=str(destino_padrao()), help="pasta onde tudo fica guardado")
    ap.add_argument("--cortar", action="store_true", help="roda os cortes nos videos novos")
    ap.add_argument("--opcoes", default="",
                    help='opcoes extras para o cortes.py, ex.: "--formato ambos --cenas"')
    sub = ap.add_subparsers(dest="modo", required=True)

    pd = sub.add_parser("pendrive", help="copia do pen drive do PS5")
    pd.add_argument("--vigiar", action="store_true", help="fica rodando e pega sempre que espetar o pen drive")
    pd.add_argument("--origem", help="pasta especifica (em vez de procurar o pen drive)")

    lv = sub.add_parser("live", help="baixa as lives do seu canal")
    lv.add_argument("links", nargs="+", help="link do canal/aba de lives (YouTube ou Twitch) ou de uma live")
    lv.add_argument("--ultimas", type=int, default=3, help="quantas lives mais recentes conferir")
    lv.add_argument("--altura", type=int, default=1080, help="qualidade maxima (1080 = Full HD)")

    # aceita as opcoes gerais tambem depois do modo (coletar.py pendrive --cortar)
    for p in (pd, lv):
        p.add_argument("--destino", default=argparse.SUPPRESS)
        p.add_argument("--cortar", action="store_true", default=argparse.SUPPRESS)
        p.add_argument("--opcoes", default=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    cortes.checar_ffmpeg()
    destino = Path(args.destino)
    gravacoes = destino / "gravacoes"
    gravacoes.mkdir(parents=True, exist_ok=True)
    reg = Registro(destino)
    print(f"Pasta: {destino}")
    if args.modo == "pendrive":
        modo_pendrive(args, gravacoes, reg)
    else:
        modo_live(args, gravacoes, reg)


if __name__ == "__main__":
    main()
