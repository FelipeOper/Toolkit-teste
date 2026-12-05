# Cortes automáticos de eFootball

Você joga e grava no PS5. O script assiste às gravações por você, acha os melhores lances
(gols, chances, defesas, bola na trave) e exporta cada um pronto para postar:

- **vertical 1080×1920 editado** (Shorts / TikTok / Reels): câmera seguindo o seu jogador, zoom e
  "GOOOL!" no gol, replay em câmera lenta, meme e efeitos sonoros. Veja **Edição** abaixo.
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

Com `--cenas`, ele também procura a **vinheta verde-limão** que o eFootball passa antes do replay. Ela é
o sinal mais confiável de gol.

### Clipes curtos (o "salvar jogabilidade recente" do PS5)

Vídeo de até 90 s (`--clipe-ate`) é tratado como um lance que você já escolheu, e não como uma partida. Ele vira
**um corte só**: começa 12 s antes do gol e termina logo antes da vinheta do replay, sem a repetição
nem a tela verde. Quando entram 2 ou mais clipes de uma vez, eles também viram uma **compilação**
(pasta `cortes/juntos_<data>`). Quatro clipes de 30 s dão cerca de 1min10, o que já vale para o Creator Rewards do TikTok.

## 1. Instalar (uma vez só, no Windows)

Abra o **PowerShell** e rode:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
winget install DenoLand.Deno
```

Feche e abra o PowerShell de novo e rode:

```powershell
python -m pip install numpy pillow yt-dlp
```

O Deno e o yt-dlp só são necessários para baixar lives. No Mac:
`brew install python ffmpeg deno && pip3 install numpy pillow yt-dlp`.

## 2. Coletar as gravações do PS5 (automático)

O PS5 **não deixa o PC puxar os vídeos pela rede**: não tem pasta compartilhada nem outro
jeito de puxar os arquivos. Por isso, existem dois caminhos que dá para automatizar.

### Caminho A: pen drive (as gravações que já estão no PS5)

**No PS5**, uma vez por sessão de jogo (leva 1 minuto):
1. Espete um pen drive ou HD externo formatado em **exFAT** (no PC: clique com o botão direito no
   pen drive → Formatar → exFAT). Não use a opção "armazenamento estendido" do PS5, que é para jogos.
2. Abra a **Galeria de Mídia**, use **Selecionar** e marque as partidas.
3. **`...` → Copiar para unidade USB.** O original continua no PS5.

**No PC:** deixe o **`vigiar_pendrive.bat`** aberto. Ao espetar o pen drive, ele copia só os vídeos
novos para `Videos\eFootball\gravacoes`, avisa "pode tirar o pen drive" e corta tudo em
`Videos\eFootball\cortes`. Um vídeo que já foi copiado não é copiado de novo, mesmo que continue
no pen drive.

Para ele abrir sozinho quando o PC ligar: tecle **Win+R**, digite `shell:startup` e coloque um
atalho do `vigiar_pendrive.bat` nessa pasta.

### Caminho B: live (sem pen drive, totalmente automático)

Transmita do PS5 direto para o seu canal (botão **Create → Transmitir**, YouTube ou Twitch).
Cada live vira um vídeo no canal, e o script baixa as lives novas e corta:

1. Abra o **`baixar_lives.bat`** no Bloco de Notas e troque o link pelo link da aba de lives do seu
   canal (ex.: `https://www.youtube.com/@SEUCANAL/streams`).
2. Dê dois cliques no **`agendar_lives.bat`**. Ele cria uma tarefa no Windows que roda **todo dia às
   4h**. Para rodar na hora, dê dois cliques no `baixar_lives.bat`.

Ele confere as 3 lives mais recentes, pula a que ainda está no ar ou sendo processada e nunca
baixa a mesma live duas vezes.

> Na Twitch, as lives só ficam salvas por alguns dias e precisam estar com "Armazenar transmissões
> anteriores" ligado no painel do criador. Com a tarefa diária, isso não é problema.

### Caminho C: app PlayStation no celular (clipes curtos)

Com o **upload automático** ligado no PS5 (Configurações → Capturas e transmissões), as capturas
aparecem no **PS App** por 14 dias e dá para baixar no celular. Mas o upload só vale para clipes de
até **3 minutos em até 1080p**, então não serve para partidas inteiras. Ele é útil para salvar
um gol na hora: aperte **Create**, salve o gameplay recente, e o clipe já está no celular.

### Configuração recomendada de captura no PS5

Em Configurações → Capturas e transmissões → Capturas:
- Tipo de arquivo: **MP4** (abre em qualquer lugar; WebM também funciona).
- Resolução: **1080p** basta para celular e deixa a cópia e o corte bem mais rápidos que em 4K.
- HDR: se gravar em HDR, o script detecta e converte as cores sozinho.

## 3. Cortar vídeos avulsos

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

## Edição dos lances (vertical)

Todo corte vertical sai editado, sem você mexer em nada:

1. **Câmera no jogador**: o script acha o triângulo ciano que o eFootball desenha em cima do jogador que
   você controla e move um recorte quadrado junto, suave como uma câmera de verdade. O jogo aparece
   1,25× maior que na tela inteira. Na comemoração (sem cursor), a câmera volta para o centro.
2. **Gol**: zoom de impacto, tremida, flash, adesivo animado ("GOOOL!", "GOLAÇO!" ou "QUE GOL!"; "QUE
   LANCE!" quando não foi gol) e um *boom* grave.
3. **Replay**: o chute de novo, em câmera lenta e bem mais perto, com o selo "REPLAY", com whoosh na entrada e na saída.
4. **Comemoração** até antes do replay do jogo.
5. **Meme**: com a pasta `memes`, um meme entra logo depois do gol e o jogo abaixa.

O áudio do PS5 vem baixo (cerca de -40 dB). A edição normaliza o volume para o padrão das redes.

**Momento exato do gol:** depois do gol o jogo para e o cursor some de vez. O script usa isso para
acertar o gol com diferença de meio segundo ou menos. Quando o cursor não some (defesa, bola na trave), vale a detecção pelo áudio.

Os efeitos sonoros são sintetizados pelo próprio script (pasta `efeitos/`, gerada sozinha) e não têm
direitos autorais. Os adesivos e a moldura da edição (`marca/adesivo_*.png`, `marca/moldura_edicao*.png`)
saem do `marca.html` pelo `node marca/render.js`.

Opções: `--zoom 1.4` (mais perto; o padrão é 1.25), `--sem-replay`, `--simples` (o corte antigo: jogo inteiro
no meio, sem edição). Leva cerca de 1 min por corte num PC comum.

## Canal FH_CWB: identidade, textos e agenda

- **`marca/`**: 4 versões do escudo com a araucária (`avatar_v1.png` a `avatar_v4.png`; comparação em
  `variacoes_escudo.png`), foto de perfil escolhida (`avatar.png`), capa do YouTube (`capa_youtube.png`,
  2560×1440) com os emblemas da 1ª, 2ª e 3ª Divisão, e molduras dos cortes verticais (`moldura_vertical.png`
  e `moldura_div1.png` a `moldura_div3.png`). Escudo atual: 3A (araucária na frente da bola, placar com a aba "eFOOTBALL"). Para trocar: `node marca/render.js v3b` (ou v1, v2, v3, v4).
  Para mudar o desenho, edite `marca/marca.html`. Os emblemas de divisão são desenho próprio, não os
  emblemas do jogo, que são marca da Konami.
- **Divisão da partida**: `--divisao 2` coloca o emblema da 2ª Divisão no corte, e os títulos e descrições
  citam a divisão. Pelo coletor: `python coletar.py pendrive --cortar --opcoes "--divisao 2"`.
- **Moldura**: entra sozinha em todo corte vertical (logo no topo e chamada para seguir logo abaixo
  do jogo). Para tirar, use `--sem-moldura`. Para usar outra, use `--moldura arquivo.png`.
- **Fila de postagem** (`postagem.py`): todo corte vertical novo ganha um `.txt` ao lado com título,
  descrição e hashtags do YouTube, do TikTok, do Instagram e do Kwai. Os títulos não se repetem em sequência e toda
  legenda termina com uma pergunta, para puxar comentário. Cada corte entra no próximo horário livre
  (12:00, 18:30 e 21:00) em `fila_postagem.csv`, que abre no Excel. O `coletar.py` faz isso
  sozinho depois de cortar. Para conferir a pasta à mão: `python postagem.py` (ou `--vigiar`).
- **Compilação**: o `coletar.py` gera sempre a compilação. No TikTok, só vídeos com mais de 1 minuto
  contam para o Creator Rewards, então ela vai para TikTok e YouTube.
- **`kit/`**: página com o placar das metas de monetização, o simulador de horas de live e os textos de
  perfil para copiar.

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
| `--limiar dB` | sensibilidade: **menor = mais cortes**, maior = só os gritos grandes | `4.5` |
| `--clipe-ate S` | vídeos até S segundos viram um corte só (0 = desliga) | `90` |
| `--cenas` | detecta a vinheta e as trocas de câmera do replay para priorizar gols (mais lento: lê o vídeo todo) | desligado |
| `--marcas t1,t2` | corta nos tempos que você passar, sem detecção automática (`t=meme` escolhe o meme) | — |
| `--memes PASTA` | um meme por corte, no momento do lance | — (o `.bat` usa `memes/` se existir) |
| `--meme-atraso S` | segundos depois do lance para o meme entrar | `0.5` |
| `--meme-volume` / `--jogo-volume` | volume do meme / do jogo enquanto o meme toca | `1.0` / `0.35` |
| `--zoom 1.4` | no vertical, aumenta o jogo | `1.25` (`1.0` no `--simples`) |
| `--simples` | vertical sem edição (sem câmera no jogador, adesivo nem replay) | desligado |
| `--sem-replay` | edição sem o replay em câmera lenta | desligado |
| `--assinatura "@x"` | texto fixo no vídeo | — |
| `--compilacao` | junta todos os cortes num vídeo só | desligado |
| `--previa` | só lista os lances e grava o `cortes.csv` | desligado |
| `-o PASTA` | pasta de saída | `cortes/` ao lado do vídeo |

## Ajuste fino (vale fazer na primeira vez)

1. Rode `--previa` numa partida que você lembra como foi e confira se os tempos batem com os gols.
2. **Faltou lance?** Baixe o limiar: `--limiar 3.5`.
   **Veio lance bobo?** Suba: `--limiar 8`, ou use `--max 5` para ficar só com os melhores.
3. **O corte começa tarde ou cedo demais?** Mude `--antes` (contra-ataque longo: `--antes 18`).
4. Se a gravação tiver o seu microfone, o seu grito também conta como lance (o que costuma ser bom).
5. **Quer o jogo mais perto (ou mais aberto)?** `--zoom 1.4` (ou `--zoom 1.1`).

Calibragem com 4 gols reais (clipes do PS5, dez/2026): a torcida sobe **de 4 a 9 dB** no gol, por isso
o limiar padrão é 4,5 (era 6, e com 6 metade dos gols ficava de fora). Isso ainda não foi testado com uma partida
inteira. Rode o `--previa` em uma e confira.

## Tempo de processamento

- Análise de áudio: poucos segundos por partida.
- Exportar: cerca de 1 min por corte editado (câmera no jogador, replay) e 10–20 s com `--simples`.
- `--cenas`: decodifica o vídeo inteiro. Numa gravação 4K de 1 h pode levar vários minutos.
