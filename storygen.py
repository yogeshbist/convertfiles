"""Web Story slide generator (Liquid Glass design, Yogesh-approved demo v2).

Renders the 5 slides (1080x1920 JPG) of one exam's Google Web Story from
facts taken out of exams.json (posts + last date are derived, never typed
twice) plus the short presentation strings in content/stories.json.
"""
import glob
import os
from datetime import date

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
BLUE = (22, 3, 123)        # CF deep blue #16037B
INK = (30, 32, 60)
WHITE = (255, 255, 255)
RED = (214, 48, 49)
AMBER = (230, 126, 34)
GREY = (120, 128, 160)
CARD_BORDER = (205, 214, 255)

_fb = glob.glob('/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf')[0]
_fr = glob.glob('/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf')[0]
_LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'logo.png')

_MONTHS = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY',
           'AUGUST', 'SEPTEMBER', 'OCTOBER', 'NOVEMBER', 'DECEMBER']
_MON3 = [m[:3] for m in _MONTHS]


def F(p, s):
    return ImageFont.truetype(p, s)


def fit(text, size, max_w=900, bold=True):
    """Largest font (<= size) whose rendered text fits max_w px."""
    path = _fb if bold else _fr
    probe = ImageDraw.Draw(Image.new('RGB', (8, 8)))
    s = size
    while s > 30 and probe.textlength(text, font=F(path, s)) > max_w:
        s -= 6
    return F(path, s)


def _bg():
    top = (233, 238, 255)
    bot = (252, 250, 255)
    img = Image.new('RGB', (W, H), top)
    px = img.load()
    for y in range(H):
        t = y / H
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(0, W, 4):
            px[x, y] = c
            px[x + 1, y] = c
            px[x + 2, y] = c
            px[x + 3, y] = c
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse([-260, -200, 520, 580], fill=(150, 175, 255, 120))
    ld.ellipse([620, 1150, 1250, 1780], fill=(255, 180, 215, 110))
    ld.ellipse([560, -260, 1180, 300], fill=(170, 240, 220, 100))
    layer = layer.filter(ImageFilter.GaussianBlur(90))
    return Image.alpha_composite(img.convert('RGBA'), layer)


def _shadow_card(img, box, radius=56):
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    x0, y0, x1, y1 = box
    sd.rounded_rectangle([x0, y0 + 18, x1, y1 + 18], radius=radius, fill=(22, 3, 123, 55))
    sh = sh.filter(ImageFilter.GaussianBlur(28))
    return Image.alpha_composite(img, sh)


def _base(page, badge, logo):
    img = _bg()
    d = ImageDraw.Draw(img)
    lg = logo.resize((150, 150))
    tile = Image.new('RGBA', (186, 186), (255, 255, 255, 255))
    tile.paste(lg, (18, 18), lg)
    mask = Image.new('L', (186, 186), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, 186, 186], radius=44, fill=255)
    img.paste(tile, (70, 70), mask)
    d = ImageDraw.Draw(img)
    d.text((286, 105), 'ConvertFiles.in', font=F(_fb, 58), fill=BLUE)
    d.text((288, 180), 'Exam Form Help', font=F(_fr, 40), fill=GREY)
    if badge:
        f = F(_fb, 42)
        tw = d.textlength(badge, font=f)
        bw = tw + 64
        d.rounded_rectangle([W - 70 - bw, 290, W - 70, 366], radius=38, fill=BLUE)
        d.text((W - 70 - bw + 32, 306), badge, font=f, fill=WHITE)
    for i in range(5):
        cx = W // 2 - 120 + i * 60
        if i == page:
            d.rounded_rectangle([cx - 26, 1796, cx + 26, 1824], radius=14, fill=BLUE)
        else:
            d.ellipse([cx - 14, 1796, cx + 14, 1824], fill=(190, 198, 225))
    return img


def _card(img, y0=560, y1=1560):
    img = _shadow_card(img, (70, y0, 1010, y1))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([70, y0, 1010, y1], radius=56, fill=(255, 255, 255, 235),
                        outline=CARD_BORDER, width=3)
    strip = Image.new('RGBA', (880, 16), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strip)
    for x in range(880):
        t = x / 880
        c = (64, 80, 220) if t < 0.5 else (200, 80, 180)
        sd.line([x, 0, x, 16], fill=c + (255,))
    img.paste(strip, (100, y0 + 26), strip)
    return img, ImageDraw.Draw(img)


def _center(d, y, text, font, fill, x0=70, x1=1010):
    w = d.textlength(text, font=font)
    d.text(((x0 + x1 - w) / 2, y), text, font=font, fill=fill)


def make_slides(facts, fields, outdir):
    """facts: {posts:int|None, apply_end:date, today:date}; fields: stories.json row."""
    os.makedirs(outdir, exist_ok=True)
    logo = Image.open(_LOGO).convert('RGBA')
    badge = fields.get('badge') or None

    # P1 — cover
    img = _base(0, badge, logo)
    img, d = _card(img)
    _center(d, 700, fields['kicker'], fit(fields['kicker'], 76), GREY)
    if facts.get('posts'):
        posts, posts_label = '{:,}'.format(facts['posts']), 'POSTS'
    else:
        # Panel recruitment (e.g. PAU Advt 03/2026): the notice gives no
        # vacancy count, so the cover says PANEL instead of a number.
        posts, posts_label = 'PANEL', 'RECRUITMENT'
    _center(d, 830, posts, fit(posts, 330), BLUE)
    _center(d, 1220, posts_label, fit(posts_label, 140), INK)
    _center(d, 1440, fields['cover_sub'], fit(fields['cover_sub'], 52, bold=False), GREY)
    img.convert('RGB').save(os.path.join(outdir, 'p1.jpg'), quality=86)

    # P2 — last date (derived from exams.json)
    end = facts['apply_end']
    delta = (end - facts['today']).days
    if delta < 0:
        big, line = 'BAND', 'Form band ho gaya hai — ab result dekho!'
    elif delta == 0:
        big, line = 'AAJ', 'Aaj hi akhiri din hai — abhi bharo!'
    elif delta == 1:
        big, line = 'KAL', 'Kal akhiri din — aaj hi bhar do!'
    else:
        big, line = '%d DIN' % delta, 'Akhiri tareekh paas hai — jaldi bharo!'
    mid = '%d %s' % (end.day, _MONTHS[end.month - 1])
    img = _base(1, badge, logo)
    img, d = _card(img)
    _center(d, 700, 'LAST DATE', F(_fb, 110), RED)
    _center(d, 860, big, fit(big, 300), BLUE)
    _center(d, 1210, mid, fit(mid, 110), INK)
    _center(d, 1400, line, fit(line, 52, bold=False), GREY)
    img.convert('RGB').save(os.path.join(outdir, 'p2.jpg'), quality=86)

    # P3 — eligibility + fee
    img = _base(2, badge, logo)
    img, d = _card(img)
    _center(d, 700, 'KAUN BHAR SAKTA HAI?', fit('KAUN BHAR SAKTA HAI?', 62), GREY)
    _center(d, 830, fields['elig_big'], fit(fields['elig_big'], 102), BLUE)
    _center(d, 980, fields['elig_sub'], fit(fields['elig_sub'], 52, bold=False), GREY)
    _center(d, 1150, 'FEE', F(_fb, 76), GREY)
    _center(d, 1260, fields['fee_big'], fit(fields['fee_big'], 140), AMBER)
    img.convert('RGB').save(os.path.join(outdir, 'p3.jpg'), quality=86)

    # P4 — photo / signature specs
    img = _base(3, badge, logo)
    img, d = _card(img)
    _center(d, 690, 'PHOTO', F(_fb, 76), GREY)
    _center(d, 800, fields['photo_big'], fit(fields['photo_big'], 124), BLUE)
    _center(d, 960, fields['photo_sub'], fit(fields['photo_sub'], 52, bold=False), GREY)
    _center(d, 1130, 'SIGNATURE', F(_fb, 76), GREY)
    _center(d, 1240, fields['sign_big'], fit(fields['sign_big'], 150), INK)
    _center(d, 1430, fields['sign_sub'], fit(fields['sign_sub'], 52, bold=False), GREY)
    img.convert('RGB').save(os.path.join(outdir, 'p4.jpg'), quality=86)

    # P5 — outlink page
    img = _base(4, badge, logo)
    img, d = _card(img)
    _center(d, 720, 'POORI JANKARI', fit('POORI JANKARI', 92), INK)
    _center(d, 850, '+ APPLY LINK', fit('+ APPLY LINK', 92), INK)
    _center(d, 1030, 'neeche wale button par tap karo',
            fit('neeche wale button par tap karo', 52, bold=False), GREY)
    f = F(_fb, 84)
    t = 'convertfiles.in'
    tw = d.textlength(t, font=f)
    bw = tw + 110
    bx = (W - bw) // 2
    d.rounded_rectangle([bx, 1300, bx + bw, 1440], radius=70, fill=BLUE)
    d.text((bx + 55, 1328), t, font=f, fill=WHITE)
    img.convert('RGB').save(os.path.join(outdir, 'p5.jpg'), quality=86)
    return 5
