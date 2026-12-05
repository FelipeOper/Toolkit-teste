#!/usr/bin/env python3
"""
Edicao automatica dos cortes verticais (o que o cortes.py usa por padrao no vertical).

Para cada lance:
  1. CAMERA NO JOGADOR: acha o cursor do seu jogador (o triangulo ciano que o eFootball
     desenha em cima dele) e move um recorte quadrado junto, suavizado como uma camera.
     Sem cursor (comemoracao, cena de cinema), a camera volta para o centro.
  2. GOL: zoom de impacto, tremida, flash, adesivo "GOOOL!" e som de impacto.
  3. REPLAY: os segundos do chute de novo, em camera lenta e mais perto do jogador.
  4. COMEMORACAO: o resto do lance, ate antes do replay do jogo.
  O meme (se tiver a pasta memes) entra logo depois do gol e o som do jogo abaixa.

Precisa de: numpy e pillow  (python -m pip install numpy pillow)
"""

from __future__ import annotations

import math
import random
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

try:
    from PIL import Image
except ImportError:  # avisado na hora de usar
    Image = None

AQUI = Path(__file__).resolve().parent
MARCA = AQUI / "marca"
EFEITOS = AQUI / "efeitos"

FPS = 60
LADO = 1080          # janela do jogo (quadrada) no video vertical
JANELA_Y = 360       # onde a janela fica na tela 1080x1920 (casa com moldura_edicao.png)
SRC_W, SRC_H = 1920, 1080

# --------------------------------------------------------------------------- #
# Efeitos sonoros (sintetizados aqui: sem direitos autorais)
# --------------------------------------------------------------------------- #

TAXA = 48000


def _salvar_wav(caminho: Path, sinal: np.ndarray) -> None:
    sinal = np.clip(sinal, -1, 1)
    if sinal.ndim == 1:
        sinal = np.stack([sinal, sinal], axis=1)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes((sinal * 32767).astype("<i2").tobytes())


def _impacto() -> np.ndarray:
    """Pancada grave (boom) para o momento do gol."""
    t = np.arange(int(TAXA * 1.6)) / TAXA
    freq = 32 + 70 * np.exp(-t * 9)                 # cai de ~100 Hz para 32 Hz
    fase = 2 * np.pi * np.cumsum(freq) / TAXA
    corpo = np.sin(fase) * np.exp(-t * 2.6)
    corpo = np.tanh(corpo * 3.2) * 0.8              # saturacao: soa "cheio"
    rnd = np.random.default_rng(7)
    estalo = rnd.standard_normal(len(t)) * np.exp(-t * 90) * 0.5
    return (corpo + estalo) * 0.9


def _vento(dur: float = 0.7, subindo: bool = True) -> np.ndarray:
    """Whoosh: ruido filtrado com o filtro abrindo, passando da esquerda para a direita."""
    n = int(TAXA * dur)
    rnd = np.random.default_rng(3 if subindo else 5)
    ruido = rnd.standard_normal(n)
    x = np.linspace(0, 1, n)
    corte = (0.02 + 0.25 * x ** 2) if subindo else (0.27 - 0.25 * x ** 0.5)
    saida = np.empty(n)
    y1 = y2 = 0.0
    for i in range(n):  # dois passa-baixas de 1 polo com corte variando
        a = corte[i]
        y1 += a * (ruido[i] - y1)
        y2 += a * (y1 - y2)
        saida[i] = y2
    env = np.sin(np.pi * x) ** 2
    saida = saida / (np.abs(saida).max() + 1e-9) * env * 0.85
    pan = x if subindo else 1 - x
    return np.stack([saida * (1 - pan * 0.7), saida * (0.3 + pan * 0.7)], axis=1)


def efeitos() -> dict[str, Path]:
    arqs = {"impacto": EFEITOS / "impacto.wav", "vento_entra": EFEITOS / "vento_entra.wav",
            "vento_sai": EFEITOS / "vento_sai.wav"}
    if not arqs["impacto"].exists():
        _salvar_wav(arqs["impacto"], _impacto())
    if not arqs["vento_entra"].exists():
        _salvar_wav(arqs["vento_entra"], _vento(0.7, True))
    if not arqs["vento_sai"].exists():
        _salvar_wav(arqs["vento_sai"], _vento(0.5, False))
    return arqs


# --------------------------------------------------------------------------- #
# Camera que segue o jogador
# --------------------------------------------------------------------------- #

def _cursor(q: np.ndarray) -> tuple[float, float] | None:
    """Triangulo ciano do jogador controlado, num quadro 960x540. Devolve (x, y) em 1920x1080."""
    q = q[25:425].astype(np.int16)  # sem a faixa de cima nem o placar/radar de baixo
    r, g, b = q[..., 0], q[..., 1], q[..., 2]
    ciano = (r < 110) & (g > 170) & (b > 170) & (np.abs(g - b) < 60)
    grama = (g > r + 20) & (g > b + 20)
    d = 8  # o cursor fica em cima do gramado: grama dos lados e em cima
    ok = np.zeros_like(ciano)
    ok[d:-d, d:-d] = (ciano[d:-d, d:-d] & grama[d:-d, :-2 * d] & grama[d:-d, 2 * d:]
                      & grama[:-2 * d, d:-d])
    ys, xs = np.nonzero(ok)
    if len(xs) < 3:
        return None
    mx, my = np.median(xs), np.median(ys)
    perto = (np.abs(xs - mx) < 20) & (np.abs(ys - my) < 20)
    if perto.sum() < 3:
        return None
    return float(xs[perto].mean()) * 2, float(ys[perto].mean() + 25) * 2


def rastrear(origem: Path, ini: float, fim: float, hdr: bool, fps: int = 10) -> list:
    """Posicao do cursor a cada 1/fps s entre ini e fim (None quando nao aparece)."""
    from cortes import cadeia_hdr
    w, h = 960, 540
    vf = (cadeia_hdr() if hdr else "") + f"fps={fps},scale={w}:{h}"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{ini:.3f}", "-i", str(origem),
           "-t", f"{fim - ini:.3f}", "-an", "-sn", "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    tam = w * h * 3
    pontos = []
    while True:
        buf = proc.stdout.read(tam)
        if len(buf) < tam:
            break
        pontos.append(_cursor(np.frombuffer(buf, np.uint8).reshape(h, w, 3)))
    proc.wait()
    return pontos


def achar_gol(pontos: list, t0: float, fps: int, palpite: float) -> float | None:
    """Depois do gol o jogo para e o cursor do jogador some de vez. O gol e ~0,6 s antes.

    Procura, perto do palpite do audio, o ultimo quadro com cursor seguido de 2 s quase
    sem cursor. Sem isso (defesa, bola na trave), devolve None e vale o audio.
    """
    tem = np.array([p is not None for p in pontos], dtype=bool)
    janela = 2 * fps
    for i in range(len(tem)):
        t = t0 + i / fps
        if t < palpite - 3.5:
            continue
        if t > palpite + 5.0:
            break
        if not tem[i]:
            continue
        depois = tem[i + 1:i + 1 + janela]
        if len(depois) >= fps and depois.mean() <= 0.3 and not depois[:3].any():
            return max(t0, t + 1 / fps - 0.6)
    return None


def _suavizar(x: np.ndarray, tau: float, fps: float) -> np.ndarray:
    """Media exponencial ida e volta (sem atraso): a camera antecipa um pouco o movimento."""
    a = 1 - math.exp(-1 / (tau * fps))
    y = x.astype(float).copy()
    for i in range(1, len(y)):
        y[i] = y[i - 1] + a * (y[i] - y[i - 1])
    for i in range(len(y) - 2, -1, -1):
        y[i] = y[i + 1] + a * (y[i] - y[i + 1])
    return y


def caminho_camera(pontos: list, fps_rastro: int, n_saida: int, zoom_jogo: float):
    """Centro (x, y) e zoom da camera para cada quadro de saida (FPS)."""
    n = len(pontos)
    if n == 0:
        um = np.ones(n_saida)
        return um * SRC_W / 2, um * SRC_H / 2, um
    tem = np.array([p is not None for p in pontos])
    xs = np.array([p[0] if p else np.nan for p in pontos])
    ys = np.array([p[1] + 70 if p else np.nan for p in pontos])  # jogador fica abaixo do cursor
    # buracos curtos (<= 1 s): liga os pontos; longos (comemoracao/cinema): centro e zoom 1
    zoom = np.full(n, zoom_jogo)
    i = 0
    while i < n:
        if tem[i]:
            i += 1
            continue
        j = i
        while j < n and not tem[j]:
            j += 1
        curto = (j - i) <= fps_rastro and i > 0 and j < n
        if curto:
            xs[i:j] = np.linspace(xs[i - 1], xs[j], j - i + 2)[1:-1]
            ys[i:j] = np.linspace(ys[i - 1], ys[j], j - i + 2)[1:-1]
        else:
            xs[i:j], ys[i:j], zoom[i:j] = SRC_W / 2, SRC_H / 2, 1.0
        i = j
    xs = _suavizar(xs, 0.45, fps_rastro)
    ys = _suavizar(ys, 0.6, fps_rastro)
    zoom = _suavizar(zoom, 0.35, fps_rastro)
    t_r = np.arange(n) / fps_rastro
    t_s = np.arange(n_saida) / FPS
    return np.interp(t_s, t_r, xs), np.interp(t_s, t_r, ys), np.interp(t_s, t_r, zoom)


def refinar_gol(origem: Path, lance, hdr: bool, antes: float) -> None:
    """Acerta o instante do gol pelo cursor e guarda o rastro para a edicao reusar."""
    pontos = rastrear(origem, lance.corte_ini, lance.corte_fim, hdr)
    lance.rastro = (lance.corte_ini, pontos)
    gol = achar_gol(pontos, lance.corte_ini, 10, lance.inicio)
    if gol is None:
        return
    lance.inicio = lance.pico = gol
    lance.replay = lance.replay or lance.origem == "clipe"
    lance.corte_ini = max(lance.corte_ini, gol - antes)  # nao estica para tras


def _caixa(cx: float, cy: float, zoom: float) -> tuple[float, float, float, float]:
    lado = min(SRC_H, SRC_H / max(zoom, 1.0))
    x0 = min(max(cx - lado / 2, 0), SRC_W - lado)
    y0 = min(max(cy - lado / 2, 0), SRC_H - lado)
    return x0, y0, x0 + lado, y0 + lado


# --------------------------------------------------------------------------- #
# Montagem
# --------------------------------------------------------------------------- #

def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


class Leitor:
    """Le os quadros 1920x1080 de um trecho do video (ffmpeg -> pipe)."""

    def __init__(self, origem: Path, ini: float, dur: float, hdr: bool):
        from cortes import cadeia_hdr
        vf = (cadeia_hdr() if hdr else "") + \
            f"scale={SRC_W}:{SRC_H}:force_original_aspect_ratio=disable,fps={FPS}"
        self.tam = SRC_W * SRC_H * 3
        self.proc = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{ini:.3f}", "-i", str(origem),
             "-t", f"{dur:.3f}", "-an", "-sn", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.ultimo = None

    def proximo(self):
        buf = self.proc.stdout.read(self.tam)
        if len(buf) == self.tam:
            self.ultimo = Image.frombuffer("RGB", (SRC_W, SRC_H), buf, "raw", "RGB", 0, 1)
        return self.ultimo  # fim do arquivo: repete o ultimo quadro

    def fechar(self):
        self.proc.stdout.close()
        self.proc.wait()


def _carregar(nome: str):
    p = MARCA / nome
    return Image.open(p).convert("RGBA") if p.is_file() else None


def _colar_adesivo(img, adesivo, t: float, dur: float, y_centro: int):
    """Adesivo entra 'estourando' (0,4 -> 1,12 -> 1,0) e some no fim."""
    if adesivo is None or t < 0 or t > dur:
        return
    if t < 0.12:
        esc = 0.4 + (1.12 - 0.4) * _ease(t / 0.12)
    elif t < 0.24:
        esc = 1.12 - 0.12 * _ease((t - 0.12) / 0.12)
    else:
        esc = 1.0
    alfa = 1.0 if t < dur - 0.2 else max(0.0, (dur - t) / 0.2)
    larg = int(adesivo.width * esc * min(1.0, 980 / adesivo.width))
    alt = int(adesivo.height * larg / adesivo.width)
    a = adesivo.resize((larg, alt), Image.BILINEAR)
    if alfa < 1:
        a.putalpha(a.getchannel("A").point(lambda v: int(v * alfa)))
    img.paste(a, ((LADO - larg) // 2, y_centro - alt // 2), a)


def _flash(img, forca: float):
    if forca <= 0.01:
        return img
    return Image.blend(img, Image.new("RGB", img.size, (255, 255, 255)), min(forca, 1.0))


def montar_audio(origem: Path, tem_audio: bool, partes: list[tuple[float, float, float]],
                 eventos: list[tuple[Path, float, float]], meme, meme_em: float, meme_dur: float,
                 meme_volume: float, jogo_volume: float, total: float, saida: Path) -> None:
    """partes: (ini, dur, velocidade) do audio do jogo; eventos: (arquivo, quando, volume)."""
    estereo = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    filtros, rotulos = [], []
    k = 0
    if tem_audio:
        base = max(min(p[0] for p in partes) - 1.0, 0.0)  # pula direto para perto do corte
        cmd += ["-ss", f"{base:.3f}", "-i", str(origem)]
        for i, (ini, dur, vel) in enumerate(partes):
            f = (f"[0:a:0]atrim=start={ini - base:.3f}:duration={dur:.3f},"
                 f"asetpts=PTS-STARTPTS,{estereo}")
            if vel != 1.0:
                f += f",atempo={vel},volume=0.7"
            filtros.append(f + f"[p{i}]")
        filtros.append("".join(f"[p{i}]" for i in range(len(partes)))
                       + f"concat=n={len(partes)}:v=0:a=1,"
                       # a gravacao do PS5 vem baixa (~-40 dB): traz para o volume das redes
                       "loudnorm=I=-16:TP=-2:LRA=9,aresample=48000[jogo0]")
        jogo = "[jogo0]"
        if meme is not None:
            filtros.append(f"{jogo}volume={jogo_volume}:enable='between(t,{meme_em:.2f},"
                           f"{meme_em + meme_dur:.2f})'[jogo1]")
            jogo = "[jogo1]"
        rotulos.append(jogo)
        k = 1
    for arq, quando, vol in eventos + ([(meme, meme_em, meme_volume)] if meme is not None else []):
        cmd += ["-i", str(arq)]
        filtros.append(f"[{k}:a]{estereo},volume={vol},adelay={int(max(quando, 0) * 1000)}:all=1[e{k}]")
        rotulos.append(f"[e{k}]")
        k += 1
    filtros.append("".join(rotulos) + f"amix=inputs={len(rotulos)}:duration=longest:normalize=0,"
                   f"apad,atrim=duration={total:.3f},afade=t=out:st={max(total - 0.4, 0):.2f}:d=0.4,"
                   "alimiter=limit=0.95:level=false[a]")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[a]", "-ac", "2", "-ar", "48000",
            "-c:a", "pcm_s16le", str(saida)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError("audio da edicao: " + r.stderr.strip()[-600:])


def exportar_editado(origem: Path, lance, destino: Path, hdr: bool, tem_audio: bool,
                     crf: int, moldura: str | None, zoom_jogo: float = 1.25,
                     meme_volume: float = 1.0, jogo_volume: float = 0.35,
                     semente: str = "", replay: bool = True) -> None:
    if Image is None:
        raise RuntimeError("falta o pillow para a edicao: python -m pip install pillow "
                           "(ou use --simples)")
    ini, fim = lance.corte_ini, lance.corte_fim
    gol = min(max(lance.inicio, ini), fim)
    rnd = random.Random(semente or destino.name)

    # linha do tempo: A (jogada + gol) -> B (replay lento) -> C (comemoracao)
    fim_a = min(fim, gol + 1.6)
    r_ini = max(ini, gol - 2.4)   # o chute sai ~0,5 s antes do gol
    r_fim = min(fim_a, gol + 0.8)  # ate a bola na rede
    tem_replay = replay and r_fim - r_ini >= 1.0
    lento = 0.55
    n_a = int(round((fim_a - ini) * FPS))
    n_b = int(round((r_fim - r_ini) * FPS / lento)) if tem_replay else 0
    n_c = int(round((fim - fim_a) * FPS))
    total = (n_a + n_b + n_c) / FPS

    # camera: um rastro so para o trecho todo (reaproveita o do refinar_gol)
    if getattr(lance, "rastro", None):
        t0, pts = lance.rastro
        pontos = [pts[int(round((ini + k / 10 - t0) * 10))]
                  if 0 <= int(round((ini + k / 10 - t0) * 10)) < len(pts) else None
                  for k in range(int((fim - ini) * 10))]
    else:
        pontos = rastrear(origem, ini, fim, hdr)
    n_fonte = int(round((fim - ini) * FPS)) + 1
    cxs, cys, zs = caminho_camera(pontos, 10, n_fonte, zoom_jogo)
    def cam(t_fonte: float):
        i = min(max(int(round((t_fonte - ini) * FPS)), 0), n_fonte - 1)
        return cxs[i], cys[i], zs[i]

    eh_gol = lance.provavel_gol or lance.origem in ("clipe", "marca")
    adesivo = _carregar(f"adesivo_gol{rnd.randint(1, 3)}.png" if eh_gol else "adesivo_lance.png")
    selo = _carregar("adesivo_replay.png")

    tmp = Path(tempfile.mkdtemp(prefix="edicao_"))
    audio = tmp / "audio.wav"
    fx = efeitos()
    t_gol = gol - ini
    eventos = [(fx["impacto"], t_gol - 0.05, 0.45)]
    if tem_replay:
        eventos += [(fx["vento_entra"], n_a / FPS - 0.35, 0.4),
                    (fx["vento_sai"], (n_a + n_b) / FPS - 0.2, 0.35)]
    partes = [(ini, n_a / FPS, 1.0)]
    if tem_replay:
        partes.append((r_ini, r_fim - r_ini, lento))
    if n_c:
        partes.append((fim_a, n_c / FPS, 1.0))
    meme = lance.meme
    montar_audio(origem, tem_audio, partes, eventos, meme, lance.meme_em, lance.meme_dur,
                 meme_volume, jogo_volume, total, audio)

    # encoder: janela do jogo (pipe) + fundo desfocado + moldura + audio
    filtro = ("[0:v]split[a][b];"
              "[a]scale=1920:1920,crop=1080:1920,scale=270:480,boxblur=10:2,scale=1080:1920,"
              "eq=brightness=-0.15[bg];"
              f"[bg][b]overlay=0:{JANELA_Y}")
    entradas = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LADO}x{LADO}", "-r", str(FPS),
                "-i", "-", "-i", str(audio)]
    if moldura:
        entradas += ["-loop", "1", "-i", str(moldura)]
        filtro += "[comp];[comp][2:v]overlay=0:0:shortest=1"
    filtro += ",format=yuv420p[v]"
    enc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-y", "-v", "error"] + entradas +
        ["-filter_complex", filtro, "-map", "[v]", "-map", "1:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-r", str(FPS),
         "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(destino)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def escrever(img):
        enc.stdin.write(img.tobytes())

    def quadro(fonte_img, t_fonte, zoom_extra=1.0, tremor=(0.0, 0.0), zoom_fixo=None):
        cx, cy, z = cam(t_fonte)
        z = zoom_fixo if zoom_fixo else z * zoom_extra
        x0, y0, x1, y1 = _caixa(cx + tremor[0], cy + tremor[1], z)
        return fonte_img.resize((LADO, LADO), Image.BILINEAR, box=(x0, y0, x1, y1))

    try:
        # A: jogada e gol
        leitor = Leitor(origem, ini, fim_a - ini + 0.5, hdr)
        for n in range(n_a):
            t = ini + n / FPS
            d = t - gol  # segundos desde o gol
            soco = 1.0 + 0.28 * _ease((d + 0.1) / 0.25) if d > -0.1 else 1.0
            tremor = (0.0, 0.0)
            if 0 <= d < 0.6:
                amp = 16 * (1 - d / 0.6)
                tremor = (rnd.uniform(-amp, amp), rnd.uniform(-amp, amp))
            img = quadro(leitor.proximo(), t, soco, tremor)
            if 0 <= d < 0.18:
                img = _flash(img, 0.55 * (1 - d / 0.18))
            _colar_adesivo(img, adesivo, d - 0.05, fim_a - gol - 0.05, 820)
            escrever(img)
        leitor.fechar()

        # B: replay em camera lenta, mais perto do jogador
        if tem_replay:
            leitor = Leitor(origem, r_ini, r_fim - r_ini + 0.5, hdr)
            img_fonte = leitor.proximo()
            lidos = 1
            for n in range(n_b):
                t = r_ini + n * lento / FPS
                while lidos <= n * lento:  # cada quadro da fonte vale 1/lento quadros
                    img_fonte = leitor.proximo()
                    lidos += 1
                prog = n / max(n_b - 1, 1)
                img = quadro(img_fonte, t, zoom_fixo=1.75 + 0.2 * prog)  # bem mais perto
                if n < 8:
                    img = _flash(img, 0.6 * (1 - n / 8))
                if selo is not None:
                    img.paste(selo, (24, 24), selo)
                escrever(img)
            leitor.fechar()

        # C: comemoracao
        if n_c:
            leitor = Leitor(origem, fim_a, fim - fim_a + 0.5, hdr)
            for n in range(n_c):
                t = fim_a + n / FPS
                img = quadro(leitor.proximo(), t)
                if tem_replay and n < 8:
                    img = _flash(img, 0.5 * (1 - n / 8))
                escrever(img)
            leitor.fechar()
        enc.stdin.close()
        erro = enc.stderr.read().decode(errors="replace")
        if enc.wait() != 0:
            raise RuntimeError(erro.strip()[-800:])
    finally:
        if enc.poll() is None:
            enc.kill()
        for p in tmp.iterdir():
            p.unlink()
        tmp.rmdir()
