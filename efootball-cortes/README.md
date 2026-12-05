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

## Memes no momento do lance

Coloque áudios de meme (mp3, wav, ogg…) na pasta **`memes`**, ao lado do `cortes.py`. Com a
pasta lá, o `cortar.bat` já usa ela sozinho. Cada corte ganha um meme sorteado, e os memes só se
repetem depois que todos da pasta já foram usados. O meme entra meio segundo depois do lance e o
som do jogo abaixa enquanto ele toca. Se o meme for maior que o corte, o corte estica até 10 s
para ele terminar.

**Baixar do myinstants:** dê dois cliques no **`baixar_memes.bat`** e cole os links, um por vez.
- Link de um som (`myinstants.com/pt/instant/...`): baixa aquele som.
- Link de busca (`myinstants.com/pt/search/?name=meme`): baixa os sons da página (até 20).

Pelo terminal:

```powershell
python baixar_memes.py https://www.myinstants.com/pt/instant/NOME-DO-SOM/
python baixar_memes.py "https://www.myinstants.com/pt/search/?name=meme" --max 10
```

Se o baixador falhar (o site pode mudar), use o botão **Baixar** do próprio site e salve o MP3
dentro da pasta `memes`. Dá no mesmo.

**Escolher o meme de cada lance** (com os tempos anotados na live):

```powershell
python cortes.py live.mp4 --memes memes --marcas "12:30=uepa,47:05=risada,1:15:20"
```

Aqui o lance das 12:30 usa `memes/uepa.mp3`, o das 47:05 usa `memes/risada.mp3` e o último sorteia um da pasta.

Ajustes: `--meme-atraso 1.5` (entra mais tarde; negativo entra antes do lance),
`--meme-volume 0.8` e `--jogo-volume 0.5` (abaixa menos o jogo; `1` = não abaixa).

> Áudios de meme costumam ser trechos de programas, filmes ou músicas. Em geral passam por serem
> curtos, mas o TikTok e o YouTube podem marcar direitos autorais. Se um vídeo for marcado, troque
> aquele meme.

### Opções

| opção | o que faz | padrão |
|---|---|---|
| `--formato vertical\|horizontal\|ambos` | formato de saída | `vertical` |
| `--max N` | quantos lances por vídeo (0 = todos) | `10` |
| `--antes S` / `--depois S` | segundos antes e depois do lance | `12` / `8` |
| `--limiar dB` | sensibilidade: **menor = mais cortes**, maior = só os gritos grandes | `6` |
| `--cenas` | detecta replay para priorizar gols (bem mais lento: decodifica o vídeo todo) | desligado |
| `--marcas t1,t2` | corta nos tempos que você passar, sem detecção automática (`t=meme` escolhe o meme) | — |
| `--memes PASTA` | um meme por corte, no momento do lance | — (o `.bat` usa `memes/` se existir) |
| `--meme-atraso S` | segundos depois do lance para o meme entrar | `0.5` |
| `--meme-volume` / `--jogo-volume` | volume do meme / do jogo enquanto o meme toca | `1.0` / `0.35` |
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
