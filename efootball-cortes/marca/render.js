// Gera os PNGs da identidade visual a partir de marca.html.
// Uso: node render.js [v1|v2|v3|v4|v3a|v3b]   (escudo escolhido para avatar.png; padrao abaixo)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const ESCOLHIDO = process.argv[2] || 'v3a';
const url = q => 'file://' + path.join(__dirname, 'marca.html') + (q || '');
const sai = n => path.join(__dirname, n);

(async () => {
  const nav = await chromium.launch();
  const pag = await nav.newPage({ viewport: { width: 2600, height: 1500 } });
  await pag.route('**/*', r => r.continue());  // sem cache: sempre le os PNGs recem-gerados
  const abrir = async q => { await pag.goto(url(q)); await pag.evaluate(() => document.fonts.ready); };
  const foto = async (el, nome, transp = false) => {
    if (transp) await pag.addStyleTag({ content: 'body{background:transparent!important}' });
    await pag.locator('#' + el).screenshot({ path: sai(nome), omitBackground: transp });
    console.log('gerado', nome);
  };

  await abrir();
  for (const v of ['v1', 'v2', 'v3', 'v4', 'v3a', 'v3b']) await foto(v, `avatar_${v}.png`);
  fs.copyFileSync(sai(`avatar_${ESCOLHIDO}.png`), sai('avatar.png'));
  console.log('avatar.png = variacao', ESCOLHIDO);

  await abrir();  // recarrega para pegar as imagens recem-geradas
  await foto('comparar', 'variacoes_escudo.png');
  await foto('banner', 'capa_youtube.png');
  await foto('overlay', 'moldura_vertical.png', true);
  for (const d of [1, 2, 3]) { await abrir('?div=' + d); await foto('overlay', `moldura_div${d}.png`, true); }

  // corte editado (jogo quadrado maior) e adesivos animados pelo edicao.py
  await abrir('?layout=edicao'); await foto('overlay', 'moldura_edicao.png', true);
  for (const d of [1, 2, 3]) {
    await abrir('?layout=edicao&div=' + d); await foto('overlay', `moldura_edicao_div${d}.png`, true);
  }
  await abrir();
  await pag.addStyleTag({ content: 'body{background:transparent!important}' });
  for (const id of ['gol1', 'gol2', 'gol3', 'lance', 'replay'])
    await foto(id, `adesivo_${id}.png`, true);
  await nav.close();
})();
