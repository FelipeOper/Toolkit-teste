// Gera os PNGs da identidade visual a partir de marca.html.
// Uso: node render.js   (precisa do pacote playwright com o Chromium)
const { chromium } = require('playwright');
const path = require('path');
const url = 'file://' + path.join(__dirname, 'marca.html');
const pecas = [ // avatar primeiro: banner e moldura usam avatar.png
  ['avatar', 'avatar.png', false],
  ['banner', 'capa_youtube.png', false],
  ['overlay', 'moldura_vertical.png', true],
];
(async () => {
  const nav = await chromium.launch();
  const pag = await nav.newPage({ viewport: { width: 2600, height: 1500 } });
  for (const [el, nome, transparente] of pecas) {
    await pag.goto(url);
    await pag.evaluate(() => document.fonts.ready);
    if (transparente) await pag.addStyleTag({ content: 'body{background:transparent!important}' });
    await pag.locator('#' + el).screenshot({ path: path.join(__dirname, nome), omitBackground: transparente });
    console.log('gerado', nome);
  }
  await nav.close();
})();
