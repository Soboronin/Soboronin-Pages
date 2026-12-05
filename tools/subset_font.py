"""M PLUS 1 をサイトで使っている文字だけに絞って fonts/ に書き出す。
使い方: M PLUS 1 の ttf (Regular/Medium/Bold) を置いたフォルダを指定して実行
  pip install fonttools brotli
  python3 tools/subset_font.py /path/to/MPLUS1/ttf
文字を追加したあと(OC・作品名など)は、もう一度実行すると fonts/ が更新される。
絞った文字に無いものは、自動で Hiragino などの代わりのフォントで表示される。
"""
import glob, sys, os
from fontTools import subset
from fontTools.ttLib import TTFont

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1]
text = set()
for f in glob.glob(os.path.join(root, '*.html')) + glob.glob(os.path.join(root, '*.js')):
    text |= set(open(f, encoding='utf-8').read())
# 基本の文字は必ず入れる(ASCII・ひらがな・カタカナ・全角記号)
for lo, hi in [(0x20, 0x7E), (0x3000, 0x30FF), (0xFF01, 0xFF5E), (0x2010, 0x2027)]:
    text |= {chr(c) for c in range(lo, hi + 1)}
text = {c for c in text if c.isprintable()}
os.makedirs(os.path.join(root, 'fonts'), exist_ok=True)
for name in ['Regular', 'Medium', 'Bold']:
    font = TTFont(os.path.join(src, f'MPLUS1-{name}.ttf'))
    opt = subset.Options()
    opt.flavor = 'woff2'
    opt.layout_features = ['kern', 'palt', 'liga', 'calt', 'ccmp', 'locl', 'mark', 'mkmk']
    opt.name_IDs = [1, 2, 3, 4, 6]
    opt.notdef_outline = True
    s = subset.Subsetter(opt)
    s.populate(text=''.join(sorted(text)))
    s.subset(font)
    out = os.path.join(root, 'fonts', f'mplus1-{name.lower()}.woff2')
    font.flavor = 'woff2'
    font.save(out)
    print(out, os.path.getsize(out) // 1024, 'KB')
print(len(text), 'chars')
