#!/usr/bin/env python3
"""
各ページの <head> と sitemap.xml を、ここの設定から作り直す。

  python tools/build.py                 head と sitemap.xml を更新する
  python tools/build.py --fetch-icons   アイコンのフォントを fonts/ に保存してから、更新する

■ 何をするか
  ・各 HTML の <!-- build:head --> ～ <!-- /build:head --> の間を、下の PAGES の設定から作り直す
    (タイトル、説明、OGP、canonical、アイコン、フォントの読み込み、Googleアナリティクス、マスコットの先読み)
    → ページを増やす・タイトルや説明を変える・アイコンを足すときは、この中の PAGES / ICON_NAMES を直す
    → 各 HTML の head は、直接は編集しない(次に実行したとき上書きされる)
  ・sitemap.xml を作る。lastmod は git の最終コミット日。git が無いときは書かない
    (正しくない lastmod は、Google に無視される)

■ アイコンのフォント
  fonts/material-symbols.woff2 があれば → 自前配信(Google Fonts には接続しない。中国など届かない環境でも出る)
  無ければ                            → 今までどおり、Google Fonts から読み込む
  → ファイルは --fetch-icons で取れる(Google Fonts に接続できる環境で1回実行する。使うアイコンだけの小さいファイル)
  → アイコンを増やしたら、ICON_NAMES に足して、もう一度 --fetch-icons

■ 新しいページを作るとき
  1. 既存のページをコピーして、<head> の直後に「<head>」「<link rel="stylesheet" href="common.css" />」だけ残す
  2. PAGES に1件足して、実行する(2回目以降は、マーカーの間だけが入れ替わる)
"""
import html
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://soboronin.github.io/Soboronin-Pages/'
SITE_NAME = 'そぼろ忍'
GA_ID = 'G-SQ4Q495FTY'

# 使っているアイコン(Material Symbols)。アルファベット順
ICON_NAMES = sorted('''casino checklist close content_copy edit favorite format_align_left forum ink_pen live_tv
mail more_horiz movie music_note pause pets photo photo_camera play_arrow shopping_bag shuffle smartphone sms
sports_esports storefront swap_horiz swords tv_gen tv_with_assistant visibility visibility_off web_stories'''.split())

ICON_FONT_FILE = 'fonts/material-symbols.woff2'

# タイトルは「そぼろ忍 | ページ名」の形に揃える。og:title も同じにする
PAGES = [
    dict(file='index.html', page='リンクまとめ',
         description='そぼろ忍のリンク集。X・YouTube・pixivなどのSNS、ポートフォリオ、OBS配信用の無料ツール、オリジナルキャラクターへの入口です。',
         og_image='card_links.png', twitter='summary_large_image', mascot_preload=True),
    dict(file='tools.html', page='ツール置き場',
         description='そぼろ忍が作った、配信等で使える無料ツールのまとめ。',
         og_image='card_freeTools.png', twitter='summary_large_image', mascot_preload=True),
    dict(file='portfolio.html', page='ポートフォリオ',
         description='そぼろ忍の作品まとめ。',
         og_image='card_portfolio.png', twitter='summary_large_image', mascot_preload=True),
    dict(file='oc.html', page='OC',
         description='そぼろ忍のオリジナルキャラクターまとめ',
         og_image='card_originalCharacters.png', twitter='summary_large_image',
         mascot_preload=False,  # OCページは、最初の描画のあとにマスコットを読む(oc.html の afterFirstPaint)
         preconnect=['https://www.googletagmanager.com']),
    dict(file='creators.html', page='クリエイター紹介',
         description='そぼろ忍と連携可能なクリエイターの紹介です。',
         og_image='card_creators.png', twitter='summary', mascot_preload=True),
    # 404: GitHub Pages は、存在しないURLでこのファイルを表示する。検索には出さない
    dict(file='404.html', page='ページが見つかりません', description=None, noindex=True, sitemap=False,
         mascot_preload=True, base=True),
]

START = '<!-- build:head -->'
END = '<!-- /build:head -->'

BASE_BLOCK = '''<!-- GitHub Pages は、存在しないURLを開かれると、このファイルを表示します。
     どんな深さのURL(例: /Soboronin-Pages/a/b/c)で表示されても CSS・画像・リンクが読めるように、
     <base> でサイトの場所を指定しています。リポジトリ名を変えたときは、ここも変更してください。 -->
<base href="/Soboronin-Pages/">
<script>
  // 手元での確認用: 公開先(/Soboronin-Pages/ の下)以外で開いたときは、<base> を切り替える
  //   ・ファイルを直接開いた(file://)  → このファイルと同じフォルダ
  //   ・ローカルサーバーで開いた        → サーバーのいちばん上(/)
  (function () {
    var base = document.querySelector('base');
    if (location.protocol === 'file:') {
      base.href = location.href.replace(/[^/]*$/, '');
    } else if (location.pathname.indexOf('/Soboronin-Pages/') !== 0) {
      base.href = location.origin + '/';
    }
  })();
</script>'''

GA_BLOCK = '''<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());

  gtag('config', '%s');
</script>''' % (GA_ID, GA_ID)

ICON_LOADER = '''<!-- アイコンは、フォントが届くまで隠しておきます(読み込み前は「close」などの文字名が見えてしまうため) -->
<script>
  (function () {
    document.documentElement.classList.add('js');
    var shown = false;
    function showIcons() {
      if (shown) return;
      shown = true;
      document.documentElement.classList.add('icons-ready');
    }
    if (document.fonts && document.fonts.addEventListener) {
      document.fonts.addEventListener('loadingdone', function (e) {
        for (var i = 0; i < e.fontfaces.length; i++) {
          if (String(e.fontfaces[i].family).indexOf('Material Symbols') >= 0) {
            showIcons();
            break;
          }
        }
      });
    }
    // 環境によっては、上の検知がうまく働かないことがある(Font Loading API 未対応、
    // 読み込みの合図が来ない、など)。その場合にアイコンが永久に隠れたままにならないよう、
    // 2.5秒たったら、検知できていなくても表示する(最悪でもフォント読み込み前と同じ見え方に戻るだけ)
    setTimeout(showIcons, 2500);
  })();
</script>'''


def esc(s):
    return html.escape(s, quote=True)


def google_icon_css_url():
    return ('https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@24,400,0,0'
            '&icon_names=' + ','.join(ICON_NAMES) + '&display=block')


def first_mascot_image():
    """mascot.js の sdImages の先頭(コメントでない最初の1つ)。先読み(preload)に使う"""
    text = (ROOT / 'mascot.js').read_text(encoding='utf-8')
    m = re.search(r'const sdImages = \[(.*?)\];', text, re.S)
    if m:
        for line in m.group(1).splitlines():
            line = line.strip()
            if line.startswith('//'):
                continue
            mm = re.match(r"'([^']+)'", line)
            if mm:
                return mm.group(1)
    return None


def render_head(p, local_icons, mascot_img):
    L = []
    a = L.append
    a('<meta charset="UTF-8">')
    if p.get('base'):
        a(BASE_BLOCK)
    a(GA_BLOCK)
    a('<meta name="viewport" content="width=device-width, initial-scale=1">')
    if p.get('noindex'):
        a('<meta name="robots" content="noindex">')

    title = f'{SITE_NAME} | {p["page"]}'
    if not p.get('noindex'):
        url = SITE + p['file']
        a(f'<meta property="og:title" content="{esc(title)}" />')
        a(f'<meta property="og:description" content="{esc(p["description"])}" />')
        a('<meta property="og:type" content="website" />')
        a(f'<meta property="og:site_name" content="{esc(SITE_NAME)}" />')
        a(f'<meta property="og:url" content="{url}" />')
        a(f'<meta property="og:image" content="{SITE}img/{p["og_image"]}" />')
        a(f'<meta name="twitter:card" content="{p["twitter"]}" />')
        a(f'<link rel="canonical" href="{url}" />')
    a('<meta name="theme-color" content="#ecebf1">')
    a('<link rel="icon" href="img/icon_soboronin.png" type="image/png">')
    a('<link rel="apple-touch-icon" href="img/icon_soboronin.png">')
    a(f'<title>{esc(title)}</title>')
    if p.get('description') and not p.get('noindex'):
        a(f'<meta name="description" content="{esc(p["description"])}">')

    for origin in p.get('preconnect', []):
        a(f'<link rel="preconnect" href="{origin}">')
    if not local_icons:
        a('<link rel="preconnect" href="https://fonts.googleapis.com">')
        a('<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>')

    if p.get('mascot_preload') and mascot_img:
        ext = mascot_img.rsplit('.', 1)[-1].lower()
        mime = {'webp': 'image/webp', 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg'}.get(ext)
        a('<!-- 右下のマスコット(mascot.js が作る画像)を、早めに取得しておく。他の読み込みの邪魔にならないよう優先度は低め。\n'
          '     パスは mascot.js の sdImages の先頭から自動で入る -->')
        a(f'<link rel="preload" as="image" href="{esc(mascot_img)}"' + (f' type="{mime}"' if mime else '') + ' fetchpriority="low">')

    a(ICON_LOADER)
    if local_icons:
        a('<style>@font-face { font-family: "Material Symbols Outlined"; font-style: normal; font-weight: 400; '
          'font-display: block; src: url("%s") format("woff2"); }</style>' % ICON_FONT_FILE)
        a(f'<link rel="preload" as="font" type="font/woff2" href="{ICON_FONT_FILE}" crossorigin>')
    else:
        url = google_icon_css_url()
        a('<!-- フォントのCSSは、ページの表示を止めないように、あとから読み込みます(届くまでは代わりのフォントで表示されます)。\n'
          '     アイコンを自前の配信に切り替えるには: python tools/build.py --fetch-icons -->')
        a(f'<link rel="stylesheet" href="{url}" media="print" onload="this.media=\'all\'">')
        a(f'<noscript>\n  <link rel="stylesheet" href="{url}">\n</noscript>')

    for w in ('regular', 'medium', 'bold'):
        a(f'<link rel="preload" as="font" type="font/woff2" href="fonts/mplus1-{w}.woff2" crossorigin>')
    return '\n'.join(L)


def apply_head(path, head):
    text = path.read_text(encoding='utf-8')
    block = (f'{START}\n<!-- ここは tools/build.py が作ります。直接は編集せず、tools/build.py の PAGES を直して実行してください -->\n'
             f'{head}\n{END}\n')
    if START in text:
        new, n = re.subn(re.escape(START) + r'.*?' + re.escape(END) + r'\n?', lambda m: block, text, count=1, flags=re.S)
    else:
        # 初回: <head> から、common.css を読み込む行の手前までを、マーカーつきの内容に入れ替える
        new, n = re.subn(r'<head>\n.*?(?=<link rel="stylesheet" href="common\.css" />)',
                         lambda m: '<head>\n' + block, text, count=1, flags=re.S)
    if n != 1:
        sys.exit(f'{path.name}: head の位置が見つかりません')
    if new != text:
        path.write_text(new, encoding='utf-8')
    return new != text


def git_lastmod(name):
    try:
        out = subprocess.run(['git', 'log', '-1', '--format=%cs', '--', name], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        return out or None
    except Exception:
        return None


def build_sitemap():
    rows = []
    for p in PAGES:
        if p.get('sitemap', True) and not p.get('noindex'):
            lm = git_lastmod(p['file'])
            rows.append(f'  <url><loc>{SITE}{p["file"]}</loc>' + (f'<lastmod>{lm}</lastmod>' if lm else '') + '</url>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(rows) + '\n</urlset>\n')
    (ROOT / 'sitemap.xml').write_text(xml, encoding='utf-8')


def extract_woff2_url(css):
    m = re.search(r"url\((https://[^)]+)\)\s*format\('woff2'\)", css)
    return m.group(1) if m else None


def fetch_icons():
    ua = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'}
    css = urllib.request.urlopen(urllib.request.Request(google_icon_css_url(), headers=ua), timeout=30).read().decode('utf-8')
    url = extract_woff2_url(css)
    if not url:
        sys.exit('Google Fonts の応答から woff2 の場所を取り出せませんでした')
    data = urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=30).read()
    if data[:4] != b'wOF2':
        sys.exit('ダウンロードしたファイルが woff2 ではありません')
    dest = ROOT / ICON_FONT_FILE
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(data)
    print(f'保存しました: {ICON_FONT_FILE} ({len(data):,} bytes)')


def check_icons():
    """HTML に出てくるアイコン名が ICON_NAMES に入っているか(足りないと、文字名のまま表示される)"""
    used = set()
    for p in PAGES:
        t = (ROOT / p['file']).read_text(encoding='utf-8')
        used |= set(re.findall(r'material-symbols-outlined"[^>]*>([a-z_]+)</span>', t))
    used |= set(re.findall(r"ICON\('([a-z_]+)'\)", (ROOT / 'oc.html').read_text(encoding='utf-8')))
    used |= set(re.findall(r"textContent = [^;]*'([a-z_]+)'", (ROOT / 'oc.html').read_text(encoding='utf-8')))
    missing = sorted(n for n in used if n not in ICON_NAMES)
    if missing:
        print('⚠ ICON_NAMES に足りないアイコン:', ', '.join(missing))


def main():
    if '--fetch-icons' in sys.argv:
        fetch_icons()
    local_icons = (ROOT / ICON_FONT_FILE).exists()
    mascot_img = first_mascot_image()
    changed = [p['file'] for p in PAGES if apply_head(ROOT / p['file'], render_head(p, local_icons, mascot_img))]
    build_sitemap()
    check_icons()
    print('アイコンのフォント:', '自前(' + ICON_FONT_FILE + ')' if local_icons else 'Google Fonts から読み込み(--fetch-icons で自前に切り替え)')
    print('更新したページ:', ', '.join(changed) if changed else 'なし')


if __name__ == '__main__':
    main()
