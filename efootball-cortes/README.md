# Cortes automáticos de eFootball

Você joga e grava no PS5. O script assiste às gravações por você, acha os melhores lances
(gols, chances, defesas, bola na trave) e exporta cada um pronto para postar:

- **vertical 1080×1920** (Shorts / TikTok / Reels): o jogo no meio e o fundo desfocado do próprio jogo. Feito para live sem câmera.
- **horizontal 1920×1080** (YouTube normal)
- **compilação** opcional com todos os lances juntos
- planilha `cortes.csv` com o tempo de cada lance

## Como ele acha os lances

No eFootball, todo lance importante faz a **torcida e o narrador explodirem**. O script mede o
volume do áudio a cada ¼ de segundo, compara com o nível normal daquele trecho da partida
(os últimos ~45 s) e marca os momentos em que o som sobe bem acima do normal. Cada lance ganha
uma pontuação (quanto mais alto e mais longo o grito, maior), e ficam os melhores.

Com `--cenas`, ele também procura as trocas de câmera do **replay** que o jogo mostra depois de
gol. O lance seguido de replay aparece como `provavel gol (replay)` e sobe no ranking.

O corte começa **12 s antes** do lance (para mostrar a construção da jogada) e termina **8 s
depois** (comemoração). Dá para mudar com `--antes` e `--depois`.

## 1. Tirar as gravações do PS5

**Pen drive / HD externo** (formatado em exFAT):
1. Galeria de Mídia → selecione os vídeos → `...` → **Copiar para unidade USB**.
2. No PC eles ficam em `PS5/CREATE/Video Clips/eFootball.../`.

**Configuração recomendada de captura** (Configurações → Capturas e transmissões → Capturas):
- Tipo de arquivo: **MP4** (abre em qualquer lugar; WebM também funciona).
- Resolução: **1080p** basta para celular e deixa tudo mais rápido que 4K.
- HDR: se gravar em HDR, o script detecta e converte as cores sozinho (sem isso o vídeo fica
  "lavado" no celular).

**Lives:** se você transmite pelo PS5 direto para YouTube ou Twitch, baixe o VOD
(ex.: `yt-dlp URL_DA_LIVE`) e rode o script nele do mesmo jeito.

## 2. Instalar (uma vez só, no Windows)

Abra o **PowerShell** e rode:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
```

Feche e abra o PowerShell de novo e rode:

```powershell
python -m pip install numpy
```

(No Mac: `brew install python ffmpeg && pip3 install numpy`.)

## 3. Usar

**Jeito mais fácil (Windows):** arraste um ou mais vídeos, ou a pasta inteira, para cima do
**`cortar.bat`**. Os cortes aparecem numa pasta `cortes` ao lado dos vídeos.

**Pelo terminal**, com mais controle:

```powershell
# o básico: até 10 melhores lances, em vertical
python cortes.py "D:\PS5\CREATE\Video Clips\eFootball\partida.mp4"

# pasta inteira, vertical + horizontal, priorizando gols, com @ do canal e compilação
python cortes.py "D:\PS5\CREATE\Video Clips" --formato ambos --cenas --assinatura "@seucanal" --compilacao

# só ver a lista de lances antes (rápido, não gera vídeo)
python cortes.py partida.mp4 --previa

# você anotou os gols durante a live? corta exatamente neles
python cortes.py live.mp4 --marcas 12:30,47:05,1:15:20
```

### Opções

| opção | o que faz | padrão |
|---|---|---|
| `--formato vertical\|horizontal\|ambos` | formato de saída | `vertical` |
| `--max N` | quantos lances por vídeo (0 = todos) | `10` |
| `--antes S` / `--depois S` | segundos antes e depois do lance | `12` / `8` |
| `--limiar dB` | sensibilidade: **menor = mais cortes**, maior = só os gritos grandes | `6` |
| `--cenas` | detecta replay para priorizar gols (bem mais lento: decodifica o vídeo todo) | desligado |
| `--marcas t1,t2` | corta nos tempos que você passar, sem detecção automática | — |
| `--zoom 1.3` | no vertical, aumenta o jogo (corta um pouco das laterais) | `1.0` |
| `--assinatura "@x"` | texto fixo no vídeo | — |
| `--compilacao` | junta todos os cortes num vídeo só | desligado |
| `--previa` | só lista os lances e grava o `cortes.csv` | desligado |
| `-o PASTA` | pasta de saída | `cortes/` ao lado do vídeo |

## Ajuste fino (vale fazer na primeira vez)

1. Rode `--previa` numa partida que você lembra como foi e confira se os tempos batem com os gols.
2. **Faltou lance?** Baixe o limiar: `--limiar 4`.
   **Veio lance bobo?** Suba: `--limiar 8`, ou use `--max 5` para ficar só com os melhores.
3. **O corte começa tarde ou cedo demais?** Mude `--antes` (contra-ataque longo: `--antes 18`).
4. Se a gravação tiver o seu microfone, o seu grito também conta como lance (o que costuma ser bom).

Os valores padrão foram testados com áudio sintético, não com partidas reais. A primeira
calibragem com as suas gravações é o que vai deixar a detecção redonda.

## Tempo de processamento

- Análise de áudio: poucos segundos por partida.
- Exportar: cerca de 10–20 s por corte num PC comum (1080p60).
- `--cenas`: decodifica o vídeo inteiro. Numa gravação 4K de 1 h pode levar vários minutos.
