const fs = require('node:fs'),
  { Resvg } = require('@resvg/resvg-js')
const read = (path) => fs.readFileSync(path, 'utf8')
const names =
  'phone qr-code bot key-round arrow-right eye eye-off sun moon lock-keyhole arrow-up-right arrow-left circle-help messages-square search blocks settings shield-check user-round plus circle-plus x check send-horizontal paperclip ellipsis-vertical pen-line copy trash-2 reply bell bell-off log-out rotate-ccw history at-sign earth circle-alert file-code-2 download square-pen users megaphone chevron-right chevron-down image clock clock-3 badge-check palette list-filter archive grip-vertical menu arrow-down check-check calendar-clock bookmark file-text info monitor-smartphone laptop smartphone sparkle user-round-plus external-link link-2 shield-alert circle-check user-round-search text-cursor-input circle-off timer keyboard play plug zap hash circle-x smile refresh-cw triangle-alert puzzle phone-off mic mic-off panel-right pin message-circle lock-keyhole-open volume-2 archive-restore pin-off arrow-up folder-plus folder-open folders move-left move-right sticker chevron-left film video headphones music map-pin contact list-checks chart-no-axes-column wallpaper swatch-book sliders-horizontal camera circle-play dice-5 type badge-info file-down check-square heart video-off radio'.split(
    ' ',
  )
const icons = {}
for (const n of names) {
  const str = read('node_modules/lucide-static/icons/' + n + '.svg')
  icons[n] = str.slice(str.indexOf('>', str.indexOf('<svg')) + 1, str.indexOf('</svg>'))
}
const samples = ['clean', 'signature'].map((name) => read('plugins/' + name + '.plugin'))
let fonts = ''
for (const [lang, range] of [
  ['cyrillic', 'U+0400-052F,U+2116'],
  ['latin', 'U+0000-024F,U+2000-206F'],
]) {
  const bytes = fs.readFileSync(
    'node_modules/@fontsource-variable/manrope/files/manrope-' + lang + '-wght-normal.woff2',
  )
  fonts +=
    '@font-face{font-family:Manrope;font-weight:200 800;src:url(data:font/woff2;base64,' +
    bytes.toString('base64') +
    ') format("woff2");unicode-range:' +
    range +
    '}'
}
const mark = read('ui/mark.svg'),
  png = new Resvg(mark).render().asPng()
const head = Buffer.from('00000100010000000000010020000000000016000000', 'hex')
head.writeUInt32LE(png.length, 14)
fs.writeFileSync('ui/hexagram.ico', Buffer.concat([head, png]))
const bits = { icons, mark, samples }
const html =
  '<!doctype html><html lang="ru"><head><meta charset="utf-8">' +
  '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">' +
  "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data: blob:; media-src data: blob:; font-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline' 'unsafe-eval'; base-uri 'none'; form-action 'none'\">" +
  '<title>Hexagram</title><style>' +
  fonts +
  read('ui/style.css') +
  read('ui/extra.css') +
  read('ui/social.css') +
  read('ui/glass.css') +
  read('ui/telegram.css') +
  ':root{--rain:url("data:image/webp;base64,' +
  fs.readFileSync('ui/rain.webp').toString('base64') +
  '")}' +
  '</style></head>' +
  '<body><svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><clipPath id="avatarMask" clipPathUnits="objectBoundingBox"></clipPath></defs></svg>' +
  '<main id="root"><div class="splash">' +
  mark +
  'Hexagram<div class="spinner"></div></div></main><dialog id="dialog"></dialog><div id="toast" role="status"></div><script>' +
  read('node_modules/lottie-web/build/player/lottie_light_canvas.min.js') +
  '\n;\n' +
  'const assets=' +
  JSON.stringify(bits) +
  ';\n' +
  [
    'app',
    'conversation',
    'tools',
    'features',
    'organize',
    'media',
    'customize',
    'admin',
    'social',
    'telegram',
  ]
    .map((x) => read('ui/' + x + '.js'))
    .join('\n') +
  '</script></body></html>'
fs.mkdirSync('web', { recursive: true })
fs.writeFileSync('web/index.html', html)
