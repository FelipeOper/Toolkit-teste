#!/usr/bin/env python3
"""
Cortes automaticos de eFootball a partir das gravacoes do PS5 (ou VOD de live).

Como acha os lances: no eFootball, gol, chance clara, defesa dificil e bola na
trave fazem a torcida e o narrador "explodirem". O script mede o volume do audio
ao longo da partida, compara com o nivel normal daquele trecho e marca os
momentos em que o som sobe bem acima do normal. Opcionalmente (--cenas) tambem
procura as trocas de camera do replay, que quase sempre vem depois de um gol,
e da mais peso a esses lances.

Uso rapido:
    python cortes.py gravacao.mp4
    python cortes.py pasta_com_videos/ --formato ambos --compilacao
    python cortes.py gravacao.webm --previa             (so lista, nao corta)
    python cortes.py live.mp4 --marcas 12:30,47:05      (corta nos tempos que voce anotou)
    python cortes.py partida.mp4 --memes memes/         (meme no momento de cada lance)
    python cortes.py live.mp4 --marcas 12:30=uepa.mp3   (meme escolhido para o lance)

Precisa de: Python 3.9+, numpy e ffmpeg/ffprobe no PATH.
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

try:
    import numpy as np
except ImportError:  # mensagem amigavel em vez de traceback
    sys.exit("Falta o numpy. Instale com:  python -m pip install numpy")

EXTENSOES = {".mp4", ".webm", ".mkv", ".mov", ".m4v", ".ts"}
EXT_AUDIO = {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".opus", ".flac"}
TAXA_AUDIO = 8000  # Hz; suficiente para medir volume e leve de processar
JANELA = 0.25  # segundos por medicao de volume
MOLDURA_PADRAO = Path(__file__).resolve().parent / "marca" / "moldura_vertical.png"
# nomes dos arquivos que o proprio script gera (nao reprocessar)
GERADO_POR_MIM = re.compile(r"^(\d{2}_.+_(vertical|horizontal)|compilacao_(vertical|horizontal))\.mp4$")
CSV_CAMPOS = ["n", "lance", "corte_inicio", "corte_fim", "pontuacao",
              "trocas_camera", "provavel_gol", "meme", "divisao", "arquivos"]

# Saida no console do Windows nao quebra com o "™" do nome dos arquivos do PS5
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

def checar_ffmpeg() -> None:
    faltando = [p for p in ("ffmpeg", "ffprobe") if shutil.which(p) is None]
    if faltando:
        sys.exit(
            "Nao encontrei " + " e ".join(faltando) + " no PATH.\n"
            "Windows: abra o PowerShell e rode  winget install Gyan.FFmpeg  "
            "(depois feche e abra o terminal de novo)."
        )


def hms(seg: float) -> str:
    seg = max(0, int(round(seg)))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def hms_arquivo(seg: float) -> str:
    seg = max(0, int(round(seg)))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m:02d}m{s:02d}s"


def ler_tempo(txt: str) -> float:
    """Aceita 75, 1:15, 01:02:03 ou 1:02:03.5"""
    partes = txt.strip().split(":")
    try:
        valores = [float(p) for p in partes]
    except ValueError:
        raise argparse.ArgumentTypeError(f"tempo invalido: {txt!r}")
    total = 0.0
    for v in valores:
        total = total * 60 + v
    return total


def sondar(caminho: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height,color_transfer",
        "-of", "default=noprint_wrappers=1", str(caminho),
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace").stdout
    info = {"duracao": 0.0, "largura": 0, "altura": 0, "hdr": False, "tem_audio": False}
    tipo = None
    for linha in out.splitlines():
        if "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        if k == "codec_type":
            tipo = v
            if v == "audio":
                info["tem_audio"] = True
        elif k == "duration":
            try:
                info["duracao"] = float(v)
            except ValueError:
                pass
        elif tipo == "video" and k == "width" and v.isdigit() and not info["largura"]:
            info["largura"] = int(v)
        elif tipo == "video" and k == "height" and v.isdigit() and not info["altura"]:
            info["altura"] = int(v)
        elif tipo == "video" and k == "color_transfer" and v in ("smpte2084", "arib-std-b67"):
            info["hdr"] = True
    return info


def aspas_filtro(valor: str) -> str:
    """Valor de opcao de filtro do ffmpeg (ex.: caminho C:/... no Windows)."""
    valor = valor.replace("\\", "/").replace("'", "")
    return "'" + valor.replace(":", "\\:") + "'"


# --------------------------------------------------------------------------- #
# Deteccao de lances
# --------------------------------------------------------------------------- #

@dataclass
class Lance:
    inicio: float  # quando o som comeca a subir (o lance em si)
    fim: float
    pico: float
    pontuacao: float
    trocas_camera: int = 0
    origem: str = "audio"
    replay: bool = False  # vinheta de replay do jogo logo depois do lance
    rastro: tuple | None = None  # (inicio, posicoes do cursor a 10/s) usado pela edicao
    corte_ini: float = 0.0
    corte_fim: float = 0.0
    meme: Path | None = None
    meme_em: float = 0.0  # segundos depois do inicio do corte
    meme_dur: float = 0.0
    arquivos: list = field(default_factory=list)

    @property
    def provavel_gol(self) -> bool:
        return self.replay or self.trocas_camera >= 2


def volume_em_db(caminho: Path) -> np.ndarray:
    """Volume (dB) a cada JANELA segundos, lendo o audio em blocos."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(caminho), "-vn", "-sn",
           "-ac", "1", "-ar", str(TAXA_AUDIO), "-f", "s16le", "-"]
    passo = int(TAXA_AUDIO * JANELA)
    bytes_janela = passo * 2
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    blocos, resto = [], b""
    while True:
        buf = proc.stdout.read(bytes_janela * 4000)
        if not buf:
            break
        buf = resto + buf
        n = len(buf) // bytes_janela
        if n:
            a = np.frombuffer(buf[: n * bytes_janela], dtype="<i2").astype(np.float32)
            a = a.reshape(n, passo)
            blocos.append(np.sqrt(np.mean(a * a, axis=1)))
        resto = buf[n * bytes_janela:]
    erro = proc.stderr.read().decode(errors="replace")
    proc.wait()
    if not blocos:
        raise RuntimeError("nao consegui ler o audio. " + erro.strip()[-300:])
    rms = np.concatenate(blocos)
    return (20 * np.log10(rms / 32768.0 + 1e-6)).astype(np.float32)


def mediana_movel(x: np.ndarray, n: int) -> np.ndarray:
    h = n // 2
    if len(x) <= n:
        return np.full_like(x, np.median(x))
    pad = np.pad(x, (h, h), mode="reflect")  # espelha: a borda nao vira referencia falsa
    janelas = np.lib.stride_tricks.sliding_window_view(pad, 2 * h + 1)
    return np.median(janelas, axis=1).astype(np.float32)


def media_movel(x: np.ndarray, n: int) -> np.ndarray:
    if n <= 1 or len(x) <= n:
        return x
    h = n // 2
    pad = np.pad(x, (h, n - 1 - h), mode="edge")  # repete a borda (dB e negativo; zero criaria pico falso)
    return np.convolve(pad, np.ones(n, dtype=np.float32) / n, mode="valid")


def detectar_lances(db: np.ndarray, limiar: float, base_seg: float = 45.0,
                    min_dur: float = 1.0, juntar_seg: float = 2.0) -> list[Lance]:
    base = mediana_movel(db, int(base_seg / JANELA))
    db_s = media_movel(db, int(1.0 / JANELA))
    exc = db_s - base
    piso = np.percentile(db_s, 50)  # ignora "picos" em trechos quase mudos (menu)
    acima = (exc > limiar) & (db_s > piso)

    # trechos continuos acima do limiar
    regioes = []
    i, n = 0, len(acima)
    while i < n:
        if acima[i]:
            j = i
            while j < n and acima[j]:
                j += 1
            regioes.append([i, j])
            i = j
        else:
            i += 1
    # junta trechos muito proximos (a torcida respira no meio do grito)
    juntas: list[list[int]] = []
    for r in regioes:
        if juntas and (r[0] - juntas[-1][1]) * JANELA < juntar_seg:
            juntas[-1][1] = r[1]
        else:
            juntas.append(r)

    lances = []
    for a, b in juntas:
        if (b - a) * JANELA < min_dur:
            continue
        trecho = exc[a:b]
        k = int(np.argmax(trecho))
        pont = float(np.clip(trecho - limiar, 0, None).sum() * JANELA + trecho[k])
        lances.append(Lance(inicio=a * JANELA, fim=b * JANELA,
                            pico=(a + k) * JANELA, pontuacao=round(pont, 1)))
    return lances


def trocas_de_camera(caminho: Path, sensibilidade: float = 0.4) -> list[float]:
    """Instantes com corte seco de imagem (entrada/saida de replay)."""
    filtro = f"fps=5,scale=320:-2,select='gt(scene,{sensibilidade})',showinfo"
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(caminho),
           "-an", "-sn", "-vf", filtro, "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True, errors="replace").stderr
    return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", err)]


def vinhetas_replay(caminho: Path, hdr: bool = False, fps: int = 10) -> list[float]:
    """Instantes da vinheta verde-limao que o eFootball passa antes do replay.

    Ela aparece depois de gol: a tela fica quase toda verde-limao por uns 0,3 s.
    Le o video em miniatura (32x18), entao e rapido mesmo em partida longa.
    """
    w, h = 32, 18
    tam = w * h * 3
    vf = (cadeia_hdr() if hdr else "") + f"fps={fps},scale={w}:{h}"
    cmd = ["ffmpeg", "-v", "error", "-i", str(caminho), "-an", "-sn", "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    cobertura, resto = [], b""
    while True:
        buf = proc.stdout.read(tam * 600)
        if not buf:
            break
        buf = resto + buf
        n = len(buf) // tam
        if n:
            q = np.frombuffer(buf[: n * tam], np.uint8).reshape(n, h, w, 3).astype(np.int16)
            r, g, b = q[..., 0], q[..., 1], q[..., 2]
            # limao: vermelho e verde altos, verde >= vermelho (amarelo de camisa tem mais
            # vermelho), quase sem azul
            lima = (r > 150) & (g > 160) & (b < 80) & (g >= r - 12)
            cobertura.append(lima.mean(axis=(1, 2)))
        resto = buf[n * tam:]
    proc.wait()
    if not cobertura:
        return []
    c = np.concatenate(cobertura)
    vinhetas, i = [], 0
    while i < len(c):
        if c[i] > 0.35:
            j = i
            while j < len(c) and c[j] > 0.35:
                j += 1
            # a vinheta e rapida e cobre a tela quase toda; menu/tela parada nao conta
            if (j - i) / fps <= 1.5 and c[i:j].max() > 0.8:
                vinhetas.append(i / fps)
            i = j
        else:
            i += 1
    return vinhetas


def lance_do_clipe(db: np.ndarray, duracao: float, vinhetas: list[float],
                   antes: float) -> Lance:
    """Clipe curto (ex.: 'salvar jogabilidade recente'): ja e o lance. Acha o momento
    do gol e corta da construcao da jogada ate antes do replay."""
    fim = duracao
    depois_do_inicio = [v for v in vinhetas if v > 4.0]
    if depois_do_inicio:
        fim = depois_do_inicio[0] - 0.8  # o logo da vinheta entra ~0,5 s antes do verde
    s = media_movel(db, int(1.0 / JANELA))
    a = int(2.0 / JANELA)  # o primeiro segundo do clipe costuma ter um estalo
    b = max(a + 1, min(len(s), int(fim / JANELA)))
    trecho = s[a:b]
    base = float(np.median(trecho))
    k = int(np.argmax(trecho))
    i = k
    while i > 0 and trecho[i - 1] > base + 2.5:  # volta ate a torcida comecar a subir
        i -= 1
    inicio, pico = (a + i) * JANELA, (a + k) * JANELA
    l = Lance(inicio=inicio, fim=fim, pico=pico, pontuacao=round(float(trecho[k] - base), 1),
              origem="clipe", replay=bool(depois_do_inicio))
    l.corte_ini = max(0.0, inicio - antes)
    if l.corte_ini < 1.5:
        l.corte_ini = 0.0
    l.corte_fim = fim
    return l


# --------------------------------------------------------------------------- #
# Exportacao
# --------------------------------------------------------------------------- #

def cadeia_hdr() -> str:
    return ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")


def fonte_padrao() -> str | None:
    candidatos = [
        "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ]
    return next((c for c in candidatos if os.path.exists(c)), None)


def filtro_texto(arquivo_texto: str, fonte: str | None, tamanho: int, y: str) -> str:
    partes = [f"textfile={aspas_filtro(arquivo_texto)}"]
    if fonte:
        partes.append(f"fontfile={aspas_filtro(fonte)}")
    partes += [f"fontsize={tamanho}", "fontcolor=white@0.9", "borderw=3",
               "bordercolor=black@0.7", "x=(w-tw)/2", f"y={y}"]
    return "drawtext=" + ":".join(partes)


def montar_filtro(formato: str, hdr: bool, zoom: float, texto: str | None,
                  fonte: str | None, moldura: str | None = None) -> str:
    pre = cadeia_hdr() if hdr else ""
    if formato == "horizontal":
        g = f"[0:v]{pre}scale='min(1920,iw)':-2:flags=lanczos"
        if texto:
            g += "," + filtro_texto(texto, fonte, 40, "h-th-40")
        return g + ",format=yuv420p[v]"

    # vertical 1080x1920: jogo no meio, fundo desfocado do proprio jogo
    lf = int(round(1080 * max(zoom, 1.0) / 2) * 2)
    fg = f"scale={lf}:-2:flags=lanczos"
    if lf > 1080:
        fg += ",crop=1080:ih"
    g = (f"[0:v]{pre}split[a][b];"
         f"[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
         f"scale=270:480,boxblur=10:2,scale=1080:1920,eq=brightness=-0.12[bg];"
         f"[b]{fg}[fg];"
         f"[bg][fg]overlay=(W-w)/2:(H-h)/2")
    if moldura:  # PNG 1080x1920 com a marca do canal e o centro transparente
        g += (f"[comp];movie={aspas_filtro(moldura)},format=rgba[mold];"
              f"[comp][mold]overlay=0:0:eof_action=repeat")
    if texto:
        g += "," + filtro_texto(texto, fonte, 56, "h*0.80")
    return g + ",format=yuv420p[v]"


def filtro_meme(tem_audio: bool, comprimento: float, em: float, dur: float,
                volume: float, jogo_volume: float) -> str:
    """Mistura o meme sobre o audio do jogo, abaixando o jogo enquanto ele toca."""
    estereo = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    atraso = int(round(em * 1000))
    m = f"[1:a]{estereo},volume={volume}"
    fade_em = comprimento - em - 0.4  # meme cortado no fim do clipe: some suave
    if fade_em < dur:
        m += f",afade=t=out:st={max(fade_em, 0):.2f}:d=0.4"
    m += f",adelay={atraso}:all=1,apad"
    if not tem_audio:
        return f"{m}[a]"
    fim = em + dur
    return (f"[0:a:0]{estereo},volume={jogo_volume}:enable='between(t,{em:.2f},{fim:.2f})'[jogo];"
            f"{m}[m];[jogo][m]amix=inputs=2:duration=first:normalize=0,"
            f"alimiter=limit=0.95:level=false[a]")


def exportar(origem: Path, ini: float, fim: float, destino: Path, formato: str,
             hdr: bool, zoom: float, texto: str | None, fonte: str | None,
             tem_audio: bool, crf: int, lance: Lance | None = None,
             meme_volume: float = 1.0, jogo_volume: float = 0.35,
             moldura: str | None = None) -> None:
    filtro = montar_filtro(formato, hdr, zoom, texto, fonte,
                           moldura if formato == "vertical" else None)
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{ini:.3f}", "-i", str(origem)]
    meme = lance.meme if lance else None
    if meme:
        cmd += ["-i", str(meme)]
        filtro += ";" + filtro_meme(tem_audio, fim - ini, lance.meme_em, lance.meme_dur,
                                    meme_volume, jogo_volume)
    cmd += ["-t", f"{fim - ini:.3f}", "-filter_complex", filtro, "-map", "[v]"]
    if meme or tem_audio:
        cmd += ["-map", "[a]" if meme else "0:a:0",
                "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-r", "60", "-fps_mode", "cfr", "-movflags", "+faststart", str(destino)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-800:])


def compilar(clipes: list[Path], destino: Path) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as f:
        for c in clipes:
            f.write("file '" + str(c.resolve()).replace("'", "'\\''") + "'\n")
        lista = f.name
    try:
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
               "-i", lista, "-c", "copy", "-movflags", "+faststart", str(destino)]
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[-800:])
    finally:
        os.unlink(lista)


# --------------------------------------------------------------------------- #
# Fluxo principal
# --------------------------------------------------------------------------- #

def escolher_cortes(lances: list[Lance], duracao: float, antes: float,
                    depois: float, maximo: int, unir: bool = False) -> list[Lance]:
    for l in lances:
        l.corte_ini = max(0.0, l.inicio - antes)
        l.corte_fim = min(duracao, l.inicio + depois) if duracao else l.inicio + depois
    if unir:  # marcas manuais: lances colados viram um corte so, nada e descartado
        unidos: list[Lance] = []
        for l in sorted(lances, key=lambda x: x.corte_ini):
            if unidos and l.corte_ini <= unidos[-1].corte_fim:
                unidos[-1].corte_fim = max(unidos[-1].corte_fim, l.corte_fim)
            else:
                unidos.append(l)
        return unidos
    # melhores primeiro; descarta quem cair dentro de um corte ja escolhido
    escolhidos: list[Lance] = []
    for l in sorted(lances, key=lambda x: -x.pontuacao):
        if any(l.corte_ini < e.corte_fim and e.corte_ini < l.corte_fim for e in escolhidos):
            continue
        escolhidos.append(l)
        if maximo and len(escolhidos) >= maximo:
            break
    return sorted(escolhidos, key=lambda x: x.corte_ini)


def listar_memes(caminho: str | None) -> list[Path]:
    if not caminho:
        return []
    p = Path(caminho)
    if p.is_dir():
        return sorted(x for x in p.rglob("*") if x.suffix.lower() in EXT_AUDIO)
    if p.is_file():
        return [p]
    sys.exit(f"Nao encontrei os memes em: {caminho}")


def achar_meme(nome: str, pasta: str | None) -> Path:
    candidatos = [Path(nome)]
    if pasta and Path(pasta).is_dir():
        candidatos += [Path(pasta) / nome] + [Path(pasta) / (nome + e) for e in EXT_AUDIO]
    for c in candidatos:
        if c.is_file():
            return c
    raise argparse.ArgumentTypeError(f"meme nao encontrado: {nome}")


_dur_cache: dict[Path, float] = {}


def duracao_audio(caminho: Path) -> float:
    if caminho not in _dur_cache:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(caminho)],
                             capture_output=True, text=True, errors="replace").stdout
        try:
            _dur_cache[caminho] = float(out.strip())
        except ValueError:
            raise RuntimeError(f"nao consegui ler o audio do meme {caminho.name}")
    return _dur_cache[caminho]


def encaixar_memes(escolhidos: list[Lance], memes: list[Path], duracao: float,
                   semente: str, atraso: float, estender_max: float = 10.0) -> None:
    """Sorteia memes (sem repetir ate acabar a pasta) e cabe cada um no seu corte."""
    fila: list[Path] = []
    rnd = random.Random(semente)
    for l in escolhidos:
        if l.meme is None and memes:
            if not fila:
                fila = memes[:]
                rnd.shuffle(fila)
            l.meme = fila.pop()
        if l.meme is None:
            continue
        l.meme_dur = duracao_audio(l.meme)
        l.meme_em = max(0.0, l.inicio - l.corte_ini + atraso)
        # estica o corte para o meme terminar (ate 10 s a mais)
        precisa = l.corte_ini + l.meme_em + l.meme_dur + 0.5
        novo_fim = min(precisa, l.corte_fim + estender_max)
        if duracao:
            novo_fim = min(novo_fim, duracao)
        l.corte_fim = max(l.corte_fim, novo_fim)


def processar(video: Path, args) -> None:
    print(f"\n=== {video.name}")
    info = sondar(video)
    dur = info["duracao"]
    if not dur:
        print("  ! nao consegui ler a duracao; o arquivo esta completo?")
    print(f"  {info['largura']}x{info['altura']}, {hms(dur)}"
          + (", HDR (vai ser convertido para cores normais)" if info["hdr"] else ""))

    curto = not args.marcas and args.clipe_ate and dur and dur <= args.clipe_ate
    if curto:
        if not info["tem_audio"]:
            print("  ! este clipe nao tem audio; vai inteiro")
            l = Lance(inicio=0.0, fim=dur, pico=0.0, pontuacao=0.0, origem="clipe")
            l.corte_ini, l.corte_fim = 0.0, dur
        else:
            print("  clipe curto: vira um corte so, da jogada ate antes do replay")
            l = lance_do_clipe(volume_em_db(video), dur, vinhetas_replay(video, info["hdr"]),
                               args.antes)
        escolhidos = [l]
    elif args.marcas:
        lances = [Lance(inicio=t, fim=t, pico=t, pontuacao=0.0, origem="marca", meme=m)
                  for t, m in args.marcas]
        escolhidos = escolher_cortes(lances, dur, args.antes, args.depois, 0, unir=True)
    else:
        if not info["tem_audio"]:
            print("  ! este video nao tem audio; use --marcas para cortar manualmente")
            return
        print("  analisando o audio...")
        db = volume_em_db(video)
        lances = detectar_lances(db, args.limiar)
        print(f"  {len(lances)} momentos de empolgacao encontrados")
        if args.cenas and lances:
            print("  procurando replays (trocas de camera)... pode demorar")
            cortes = trocas_de_camera(video)
            vinhetas = vinhetas_replay(video, info["hdr"])
            for l in lances:
                l.trocas_camera = sum(1 for t in cortes if l.pico <= t <= l.pico + 30)
                l.replay = any(l.pico - 2 <= t <= l.pico + 30 for t in vinhetas)
                if l.provavel_gol:
                    l.pontuacao = round(l.pontuacao * 1.5, 1)
        escolhidos = escolher_cortes(lances, dur, args.antes, args.depois, args.max)

    if not escolhidos:
        print(f"  nenhum lance passou do limiar. Tente --limiar {max(2, args.limiar - 1.5):g} (mais sensivel).")
        return
    if not args.simples and args.formato != "horizontal" and not args.marcas:
        import edicao
        print("  acertando o momento do gol pelo cursor do jogador...")
        for l in escolhidos:
            edicao.refinar_gol(video, l, info["hdr"], args.antes)
    encaixar_memes(escolhidos, args.lista_memes, dur, video.name, args.meme_atraso)

    saida = Path(args.saida) / video.stem if args.saida else video.parent / "cortes" / video.stem
    saida.mkdir(parents=True, exist_ok=True)

    print(f"\n  {'#':>2}  {'lance':>8}  {'corte':>15}  {'pontos':>6}  obs")
    for n, l in enumerate(escolhidos, 1):
        obs = "provavel gol (replay)" if l.provavel_gol else ("marcado" if l.origem == "marca" else "")
        if l.meme:
            obs = (obs + "  " if obs else "") + f"meme: {l.meme.name}"
        print(f"  {n:>2}  {hms(l.inicio):>8}  {hms(l.corte_ini) + '-' + hms(l.corte_fim):>15}"
              f"  {l.pontuacao:>6}  {obs}")

    formatos = ["vertical", "horizontal"] if args.formato == "ambos" else [args.formato]
    texto_arq = None
    if args.assinatura:
        tf = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
        tf.write(args.assinatura)
        tf.close()
        texto_arq = tf.name
    fonte = args.fonte or fonte_padrao()

    try:
        if not args.previa:
            print()
            for n, l in enumerate(escolhidos, 1):
                for fmt in formatos:
                    nome = f"{n:02d}_{hms_arquivo(l.inicio)}_{fmt}.mp4"
                    destino = saida / nome
                    print(f"  exportando {nome} ...", flush=True)
                    if fmt == "vertical" and not args.simples:
                        import edicao
                        edicao.exportar_editado(
                            video, l, destino, info["hdr"], info["tem_audio"], args.crf,
                            args.moldura_edicao, args.zoom or 1.25, args.meme_volume,
                            args.jogo_volume, semente=f"{video.name}{n}",
                            replay=not args.sem_replay)
                    else:
                        exportar(video, l.corte_ini, l.corte_fim, destino, fmt, info["hdr"],
                                 args.zoom or 1.0, texto_arq, fonte, info["tem_audio"], args.crf,
                                 l, args.meme_volume, args.jogo_volume, args.moldura)
                    l.arquivos.append(destino)
            if args.compilacao and len(escolhidos) >= 2:
                for i, fmt in enumerate(formatos):
                    clipes = [l.arquivos[i] for l in escolhidos]
                    destino = saida / f"compilacao_{fmt}.mp4"
                    print(f"  juntando {destino.name} ...")
                    compilar(clipes, destino)
    finally:
        if texto_arq:
            os.unlink(texto_arq)

    with open(saida / "cortes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(CSV_CAMPOS)
        for n, l in enumerate(escolhidos, 1):
            w.writerow([n, hms(l.inicio), hms(l.corte_ini), hms(l.corte_fim), l.pontuacao,
                        l.trocas_camera, "sim" if l.provavel_gol else "",
                        l.meme.name if l.meme else "", args.divisao or "",
                        " | ".join(p.name for p in l.arquivos)])
    print(f"\n  pronto -> {saida}")
    if curto and escolhidos[0].arquivos:
        args.clipes_curtos.append((video, escolhidos[0]))


def compilar_clipes(clipes: list[tuple[Path, Lance]], args) -> None:
    """Varios clipes curtos (um gol cada) viram uma compilacao so, na pasta propria."""
    from datetime import datetime
    base = Path(args.saida) if args.saida else clipes[0][0].parent / "cortes"
    pasta = base / f"juntos_{datetime.now():%Y-%m-%d_%Hh%M}"
    pasta.mkdir(parents=True, exist_ok=True)
    formatos = ["vertical", "horizontal"] if args.formato == "ambos" else [args.formato]
    print(f"\n=== {len(clipes)} clipes curtos -> uma compilacao")
    nomes = []
    for i, fmt in enumerate(formatos):
        destino = pasta / f"compilacao_{fmt}.mp4"
        print(f"  juntando {destino.name} ...")
        compilar([l.arquivos[i] for _, l in clipes], destino)
        nomes.append(destino.name)
    with open(pasta / "cortes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(CSV_CAMPOS)
        for n, (video, l) in enumerate(clipes, 1):
            w.writerow([n, f"{video.name} {hms(l.inicio)}", hms(l.corte_ini), hms(l.corte_fim),
                        l.pontuacao, l.trocas_camera, "sim" if l.provavel_gol else "",
                        l.meme.name if l.meme else "", args.divisao or "", " | ".join(nomes)])
    print(f"  pronto -> {pasta}")


def listar_videos(entradas: list[str]) -> list[Path]:
    videos = []
    for e in entradas:
        p = Path(e)
        if p.is_dir():
            videos += sorted(x for x in p.rglob("*")
                             if x.suffix.lower() in EXTENSOES and "cortes" not in x.parts
                             and not GERADO_POR_MIM.match(x.name))
        elif p.is_file():
            videos.append(p)
        else:
            print(f"! nao encontrei: {e}")
    return videos


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        description="Cortes automaticos de eFootball (gravacoes do PS5 / VOD de live).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("entradas", nargs="+", help="arquivos de video ou pastas")
    ap.add_argument("-o", "--saida", help="pasta de saida (padrao: ./cortes ao lado do video)")
    ap.add_argument("--formato", choices=["vertical", "horizontal", "ambos"], default="vertical",
                    help="vertical = Shorts/TikTok/Reels 1080x1920; horizontal = YouTube 16:9")
    ap.add_argument("--max", type=int, default=10, help="maximo de cortes por video (0 = todos)")
    ap.add_argument("--antes", type=float, default=12, help="segundos antes do lance (a jogada)")
    ap.add_argument("--depois", type=float, default=8, help="segundos depois do lance (comemoracao)")
    ap.add_argument("--limiar", type=float, default=4.5,
                    help="dB acima do normal para contar como lance (menor = mais cortes)")
    ap.add_argument("--clipe-ate", type=float, default=90,
                    help="videos com ate S segundos sao clipes ja escolhidos (ex.: 'salvar "
                         "jogabilidade recente'): viram um corte so. 0 = desliga")
    ap.add_argument("--cenas", action="store_true",
                    help="tambem detecta replays para priorizar gols (mais lento)")
    ap.add_argument("--marcas",
                    help="tempos do lance separados por virgula, ex.: 12:30,1:02:10 (pula a "
                         "deteccao). Meme especifico: 12:30=uepa.mp3")
    ap.add_argument("--memes", help="pasta (ou arquivo) com audios de meme; um por corte, sorteado")
    ap.add_argument("--meme-atraso", type=float, default=0.5,
                    help="segundos depois do lance para o meme comecar (negativo = antes)")
    ap.add_argument("--meme-volume", type=float, default=1.0, help="volume do meme (1 = original)")
    ap.add_argument("--jogo-volume", type=float, default=0.35,
                    help="volume do jogo enquanto o meme toca (1 = nao abaixa)")
    ap.add_argument("--zoom", type=float, default=None,
                    help="no vertical, aumenta o jogo (padrao: 1.25 na edicao, 1.0 no --simples)")
    ap.add_argument("--simples", action="store_true",
                    help="vertical sem edicao: jogo inteiro no meio, sem camera no jogador, "
                         "adesivo nem replay")
    ap.add_argument("--sem-replay", action="store_true",
                    help="na edicao, nao repete o gol em camera lenta")
    ap.add_argument("--assinatura", help="texto no video, ex.: @seucanal")
    ap.add_argument("--fonte", help="arquivo .ttf para a assinatura")
    ap.add_argument("--moldura", default=str(MOLDURA_PADRAO) if MOLDURA_PADRAO.is_file() else None,
                    help="PNG 1080x1920 por cima do corte vertical (padrao: marca/moldura_vertical.png)")
    ap.add_argument("--sem-moldura", action="store_true", help="nao usa a moldura do canal")
    ap.add_argument("--divisao", type=int, choices=[1, 2, 3],
                    help="divisao da partida: poe o emblema no corte e cita a divisao nos titulos")
    ap.add_argument("--compilacao", action="store_true", help="tambem junta todos os cortes num video")
    ap.add_argument("--previa", action="store_true", help="so lista os lances, sem exportar")
    ap.add_argument("--crf", type=int, default=20, help="qualidade x264 (menor = melhor/maior)")
    args = ap.parse_args(argv)
    if args.divisao and args.moldura == str(MOLDURA_PADRAO):
        # moldura com o emblema da divisao da partida, se existir
        mdiv = MOLDURA_PADRAO.with_name(f"moldura_div{args.divisao}.png")
        if mdiv.is_file():
            args.moldura = str(mdiv)
    # moldura da edicao (jogo quadrado maior); --moldura propria vale para os dois
    args.moldura_edicao = args.moldura
    if args.moldura and Path(args.moldura).parent == MOLDURA_PADRAO.parent \
            and Path(args.moldura).name.startswith("moldura_"):
        nome = f"moldura_edicao_div{args.divisao}.png" if args.divisao else "moldura_edicao.png"
        if (MOLDURA_PADRAO.parent / nome).is_file():
            args.moldura_edicao = str(MOLDURA_PADRAO.parent / nome)
    if args.sem_moldura:
        args.moldura = args.moldura_edicao = None
    args.lista_memes = listar_memes(args.memes)
    if args.marcas:
        marcas = []
        for item in args.marcas.split(","):
            if not item.strip():
                continue
            tempo, _, meme = item.partition("=")
            try:
                marcas.append((ler_tempo(tempo), achar_meme(meme.strip(), args.memes)
                               if meme.strip() else None))
            except argparse.ArgumentTypeError as e:
                ap.error(str(e))
        args.marcas = marcas

    checar_ffmpeg()
    videos = listar_videos(args.entradas)
    if not videos:
        sys.exit("Nenhum video encontrado.")
    args.clipes_curtos = []
    for v in videos:
        try:
            processar(v, args)
        except Exception as e:  # um arquivo ruim nao para o lote
            print(f"  ! erro em {v.name}: {e}")
    if args.compilacao and len(args.clipes_curtos) >= 2:
        try:
            compilar_clipes(args.clipes_curtos, args)
        except Exception as e:
            print(f"  ! erro na compilacao: {e}")


if __name__ == "__main__":
    main()
