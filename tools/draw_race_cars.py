"""Draw the car pictures of the race into tools/race_cars. Needs Pillow.
The game only reads the finished PNG files. Run this again after changing a car."""
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent/'race_cars'
K = 24                                      # drawing pixels per unit
WIDE, TALL = 28, 46                         # picture size in units
SMALL, LARGE = 3.2, 8.8                     # final pixels per unit: road (S in c_race.py), garage
JUMPS = 1.08, 1.16, 1.24                    # a car in the air looks bigger


def rgb(c): return tuple(int(c[i:i+2], 16) for i in (1, 3, 5))
def tone(c, f):
    """f below 1 darkens, above 1 moves towards white."""
    c = rgb(c) if isinstance(c, str) else c
    return tuple(round(v*f if f <= 1 else v+(255-v)*(f-1)) for v in c)


class Picture:
    def __init__(self): self.im = Image.new('RGBA', (WIDE*K, TALL*K), (0, 0, 0, 0))

    def at(self, x, y): return ((WIDE/2+x)*K, (TALL/2-y)*K)

    def mask(self): return Image.new('L', self.im.size, 0)

    def curve(self, half):
        """Closed smooth outline from its right half, front to back."""
        pts = half+[(-x, y) for x, y in reversed(half)]
        out, n = [], len(pts)
        for i in range(n):
            a, b, c, d = (pts[(i+j) % n] for j in (-1, 0, 1, 2))
            for s in range(12):
                t = s/12
                out.append(tuple(.5*(2*b[k]+(c[k]-a[k])*t+(2*a[k]-5*b[k]+4*c[k]-d[k])*t*t+(3*b[k]-a[k]-3*c[k]+d[k])*t**3) for k in (0, 1)))
        m = self.mask()
        ImageDraw.Draw(m).polygon([self.at(*p) for p in out], fill=255)
        return m

    def poly(self, pts):
        m = self.mask()
        ImageDraw.Draw(m).polygon([self.at(*p) for p in pts], fill=255)
        return m

    def rect(self, x, y, w, h, r=.6):
        m = self.mask()
        ImageDraw.Draw(m).rounded_rectangle([*self.at(x-w/2, y+h/2), *self.at(x+w/2, y-h/2)], r*K, fill=255)
        return m

    def oval(self, x, y, w, h):
        m = self.mask()
        ImageDraw.Draw(m).ellipse([*self.at(x-w/2, y+h/2), *self.at(x+w/2, y-h/2)], fill=255)
        return m

    def put(self, mask, color, alpha=1.0):
        layer = Image.new('RGBA', self.im.size, (*(rgb(color) if isinstance(color, str) else color), 0))
        layer.putalpha(mask.point(lambda v: round(v*alpha)))
        self.im.alpha_composite(layer)

    def soft(self, mask, color, blur, alpha, clip=None):
        m = mask.filter(ImageFilter.GaussianBlur(blur*K))
        self.put(ImageChops.multiply(m, clip) if clip else m, color, alpha)

    def shade(self, mask, color, stops, x0, x1, vertical=False):
        """Fill with a gradient: stops are (0..1, tone)."""
        w, h = self.im.size
        size = h if vertical else w
        line = Image.new('RGB', (1, size) if vertical else (size, 1))
        for i in range(size):
            u = (TALL/2-i/K if vertical else i/K-WIDE/2)
            t = min(max((u-x0)/(x1-x0), 0), 1)
            for (a, fa), (b, fb) in zip(stops, stops[1:]):
                if t <= b:
                    f = fa+(fb-fa)*(t-a)/(b-a)
                    break
            line.putpixel((0, i) if vertical else (i, 0), tone(color, f))
        fill = line.resize(self.im.size).convert('RGBA')
        fill.putalpha(mask)
        self.im.alpha_composite(fill)

    def shadow(self, mask):
        moved = ImageChops.offset(mask, round(1.2*K), round(1.2*K))
        self.soft(moved, '#000000', .9, .5)

    def tyre(self, x, y, w=2.8, h=6.4):
        self.shade(self.rect(x, y, w, h, .8), '#2a2c31', [(0, .45), (.5, 1.12), (1, .45)], x-w/2, x+w/2)
        for i in range(int(h/1.1)): self.put(self.rect(x, y-h/2+.8+i*1.1, w*.8, .22, .1), '#0c0d10', .7)

    def glass(self, pts, light=True):
        m = self.poly(pts)
        ys = [p[1] for p in pts]
        self.shade(m, '#1b2935', [(0, .7), (1, 1.28)], min(ys), max(ys), True)
        if light: self.soft(self.poly([(-4.2, max(ys)), (-1.6, max(ys)), (-3.6, min(ys)), (-5.6, min(ys))]), '#ffffff', .25, .35, m)

    def light(self, x, y, w, h, color, glow=1.0):
        self.soft(self.oval(x, y, w+1.4, h+1.4), color, .6, .55*glow)
        self.put(self.rect(x, y, w, h, .4), color)
        self.put(self.rect(x, y, w*.5, h*.45, .2), '#ffffff', .75)

    def save(self, name):
        OUT.mkdir(exist_ok=True)
        sizes = [('small', SMALL)]
        if name.startswith('car'): sizes.append(('large', LARGE))
        if name.startswith(('car', 'rival')): sizes += [(f'jump{i+1}', SMALL*z) for i, z in enumerate(JUMPS)]
        for tag, scale in sizes:
            im = self.im.resize((round(WIDE*scale), round(TALL*scale)), Image.LANCZOS)
            im.filter(ImageFilter.UnsharpMask(1, 70, 2)).save(OUT/f'{name}_{tag}.png', optimize=True)


METAL = [(0, .5), (.1, .8), (.28, 1.28), (.42, 1.06), (.75, .9), (.92, .68), (1, .45)]


def car(name, color, sport=False, roof=None, stripes=None, extra=None):
    p = Picture()
    if sport: half = [(2.5, 14.2), (6, 13.2), (7.5, 10.5), (7.7, 6), (7.1, 1), (7.6, -5), (8, -9), (7.3, -12.8), (4.5, -13.9)]
    else: half = [(3, 14), (6.2, 13.3), (7.3, 11), (7.5, 6), (7.4, 0), (7.5, -7), (7.3, -11.5), (6, -13.6), (3, -14)]
    body = p.curve(half)
    p.shadow(body)
    for x in (-7, 7):
        for y in (8.4, -8.6): p.tyre(x, y, 2.6, 5.6)
    p.shade(body, color, METAL, -7.8, 7.8)
    p.soft(p.rect(0, 14.5, 18, 3), '#000000', .9, .4, body)
    p.soft(p.rect(0, -14.5, 18, 3), '#000000', .9, .5, body)
    if stripes:
        for x in (-1.5, 1.5): p.put(ImageChops.multiply(p.rect(x, 0, 1.5, 30, 0), body), stripes, .92)
    # Bonnet, boot and door lines.
    for s in (-1, 1):
        p.put(p.poly([(s*4.7, 12.6), (s*4.95, 12.6), (s*5.6, 6.4), (s*5.3, 6.4)]), tone(color, .45), .8)
        p.soft(p.poly([(s*2.6, 12.4), (s*3.2, 12.4), (s*4, 6.6), (s*3.3, 6.6)]), '#ffffff', .25, .3, body)
        p.put(p.rect(s*7, -.6, 1.2, .2, 0), '#000000', .55)
        p.put(p.rect(s*8.2, 4.1, 1.9, 1.2, .5), tone(color, .75))       # mirrors
        p.put(p.rect(s*8.3, 3.8, 1.3, .4, .1), '#9fb4c4')
    p.put(ImageChops.multiply(p.rect(0, -10.6, 11.4, .22, 0), body), '#000000', .5)
    # Cabin.
    cabin = p.curve([(3, 6.9), (5.6, 5.9), (6.2, 2), (6.2, -4), (5.8, -8.4), (3, -9.4)])
    p.soft(cabin, '#000000', .5, .55, body)
    p.shade(cabin, '#1c2a36', [(0, .5), (.3, 1.12), (1, .55)], -6, 6)
    p.glass([(-5.4, 6.1), (-3, 6.8), (3, 6.8), (5.4, 6.1), (4.5, 2.4), (-4.5, 2.4)])
    p.glass([(-4.4, -6.2), (4.4, -6.2), (5.1, -8.6), (3, -9.2), (-3, -9.2), (-5.1, -8.6)], False)
    top = p.curve([(2.5, 2.9), (4.5, 2.3), (4.9, -1), (4.7, -5.6), (2.5, -6.5)])
    p.shade(top, roof or color, [(0, .72), (.25, 1.4), (.55, 1.08), (1, .7)], -5, 5)
    if stripes:
        for x in (-1.5, 1.5): p.put(ImageChops.multiply(p.rect(x, 0, 1.5, 30, 0), top), stripes, .92)
    for s in (-1, 1): p.put(p.rect(s*5.55, -1.8, 1.3, .35, 0), tone(roof or color, .8))
    # Lights, grille, bumper.
    for s in (-1, 1):
        p.light(s*5.2, 12.5, 2.3, 1.1, '#fff3c4')
        p.light(s*5, -13, 2.8, .9, '#ff2a2a')
    p.put(p.rect(0, 13.5, 5, .7, .3), '#14161a')
    p.put(p.rect(0, -13.3, 3.4, .8, .15), '#e9ecef')
    if sport:
        p.soft(p.rect(0, -13.2, 14.6, 2), '#000000', .5, .5)
        p.shade(p.rect(0, -12.4, 14.8, 1.5, .5), color, METAL, -7.4, 7.4)
    if extra: extra(p, body)
    p.save(name)


def taxi(p, body):
    for i in range(12):
        for s in (-1, 1):
            if i % 2: p.put(p.rect(s*6.6, -8+i*1.1, .55, 1.1, 0), '#16181c')
            else: p.put(p.rect(s*7.1, -8+i*1.1, .55, 1.1, 0), '#16181c')
    p.soft(p.rect(.3, -1.7, 6.6, 2.4), '#000000', .4, .6)
    p.shade(p.rect(0, -1.4, 6.4, 2.2, .5), '#fff6cf', [(0, .8), (.5, 1.3), (1, .8)], -3.2, 3.2)
    for i, letter in enumerate('TAXI'):
        x = -2.1+i*1.4
        lines = dict(T=[(-.4, .6, .4, .6), (0, .6, 0, -.6)], A=[(-.4, -.6, 0, .6), (0, .6, .4, -.6), (-.2, -.15, .2, -.15)],
                     X=[(-.4, .6, .4, -.6), (.4, .6, -.4, -.6)], I=[(0, .6, 0, -.6)])[letter]
        d = ImageDraw.Draw(p.im)
        for a, b, c, e in lines: d.line([p.at(x+a, -1.4+b), p.at(x+c, -1.4+e)], fill='#16181c', width=round(.26*K))


def police(p, body):
    for y0, y1 in ((14.4, 7.2), (-9.8, -14.4)):
        m = ImageChops.multiply(p.rect(0, (y0+y1)/2, 18, abs(y0-y1), 0), body)
        p.shade(m, '#1d3f8f', METAL, -7.8, 7.8)
    for s in (-1, 1):
        p.light(s*5.2, 12.5, 2.3, 1.1, '#fff3c4')
        p.light(s*5, -13, 2.8, .9, '#ff2a2a')
    p.soft(p.rect(.3, -1.9, 9.6, 2), '#000000', .4, .6)
    p.put(p.rect(0, -1.6, 9.6, 1.9, .5), '#20242b')
    p.light(-2.7, -1.6, 3.6, 1.3, '#ff2436', 1.6)
    p.light(2.7, -1.6, 3.6, 1.3, '#2f7bff', 1.6)


def formula(color='#ff7a1a'):
    p = Picture()
    hull = p.curve([(.9, 14.2), (1.5, 9), (2.2, 5), (2.6, 2.4), (4.7, .8), (5, -4), (3.4, -9), (2, -12.5)])
    front, rear = p.rect(0, 13, 16.6, 2.6, .5), p.rect(0, -13, 13.4, 3.2, .5)
    whole = ImageChops.lighter(ImageChops.lighter(hull, front), rear)
    p.shadow(whole)
    for s in (-1, 1):                       # suspension
        for y, z in ((9.6, 7.4), (7.6, 7), (-7.4, -8.6), (-10, -9.6)): p.put(p.poly([(s*1.5, y), (s*7, z), (s*7, z-.4), (s*1.5, y-.5)]), '#23262c')
        p.tyre(s*7, 8, 3.2, 6.4)
        p.tyre(s*6.9, -8.8, 4, 7.2)
    p.shade(front, color, METAL, -8.3, 8.3)
    p.put(p.rect(0, 12.3, 16.2, .3, 0), '#000000', .5)
    for s in (-1, 1): p.put(p.rect(s*8, 12.7, .6, 3.4, .2), '#f4f4f4')
    p.shade(hull, color, METAL, -4.8, 4.8)
    p.put(ImageChops.multiply(p.rect(0, 9.5, .9, 10, 0), hull), '#ffffff', .95)
    for s in (-1, 1): p.put(p.oval(s*3.8, .3, 1.7, 1.5), '#111317')       # air intakes
    p.put(p.curve([(1, 4.6), (2, 3), (1.9, -.8), (1, -1.6)]), '#121418')  # cockpit
    p.shade(p.oval(0, .6, 2.9, 3.1), '#f2f4f8', [(0, .6), (.35, 1.4), (1, .6)], -1.5, 1.5)
    p.put(p.rect(0, 1.5, 2.2, .6, .3), '#20262f')
    p.put(p.rect(0, 3.2, .5, 2.6, .2), '#15171b')                         # halo
    p.soft(p.curve([(.3, -2), (.8, -4), (.6, -10), (.2, -11)]), '#000000', .3, .4, hull)
    p.shade(rear, '#23262c', METAL, -6.7, 6.7)
    p.shade(p.rect(0, -12.4, 13, 1, .3), color, METAL, -6.5, 6.5)
    for s in (-1, 1): p.put(p.rect(s*6.5, -13, .6, 3.8, .2), tone(color, .8))
    p.light(0, -14.6, 1.4, .7, '#ff2a2a')
    p.save('car3')


def monster(color='#38b44a'):
    p = Picture()
    body = p.curve([(3, 12.4), (5.4, 11.8), (6.1, 9), (6.2, 0), (6.2, -9), (5.8, -12.2), (3, -12.6)])
    p.shadow(body)
    for s in (-1, 1):
        for y in (8, -8.2):
            p.put(p.rect(s*5, y, 4, .8, .2), '#5a5f68')
            p.soft(p.rect(s*7.9, y-.6, 5.4, 9.4), '#000000', .5, .6)
            p.tyre(s*7.6, y, 5, 9.2)
            for i in range(5): p.put(p.rect(s*7.6, y-3.6+i*1.8, 5.4, .7, .2), '#15171b')
    p.shade(body, color, METAL, -6.3, 6.3)
    for s in (-1, 1): p.put(ImageChops.multiply(p.poly([(s*1, 12.6), (s*4.6, 12.6), (s*3.4, 7.4), (s*2.4, 9.6)]), body), '#ffd23f', .95)
    p.shade(p.rect(0, 9.6, 2.6, 3, .5), '#2a2e35', [(0, .5), (.5, 1.4), (1, .5)], -1.3, 1.3)       # air scoop
    p.glass([(-5, 6), (5, 6), (4.4, 3), (-4.4, 3)])
    p.shade(p.rect(0, .4, 9.8, 5.4, .8), color, [(0, .7), (.3, 1.4), (1, .7)], -4.9, 4.9)
    for i in range(4): p.light(-3.3+i*2.2, 2.7, 1.3, .8, '#fff3c4', .8)
    p.put(p.rect(0, -7.4, 9.8, 8.6, .5), '#1b1e23')                       # truck bed
    for i in range(5): p.put(p.rect(-3.8+i*1.9, -7.4, .35, 8, .1), '#34393f')
    p.put(p.rect(0, -3.7, 10.2, .9, .3), '#c9ced6')
    for s in (-1, 1):
        p.light(s*4.4, 11.4, 1.8, 1, '#fff3c4')
        p.light(s*4.8, -12.1, 1.8, .7, '#ff2a2a')
    p.put(p.rect(0, 12.6, 7.4, .9, .4), '#c9ced6')
    p.save('car4')


def rocket(color='#a56be8'):
    p = Picture()
    hull = p.curve([(.15, 16.4), (2.4, 12), (4, 6), (4.4, 0), (3.9, -6.4), (2.9, -10.6)])
    fins = [p.poly([(s*3.6, -1.4), (s*8.4, -8.6), (s*8.6, -13), (s*6.8, -11.2), (s*3, -10)]) for s in (-1, 1)]
    p.shadow(ImageChops.lighter(hull, ImageChops.lighter(*fins)))
    for w, h, c, a in ((6.4, 10.5, '#ff5a1f', .8), (4.6, 8, '#ffb52e', .95), (2.4, 5.4, '#fff7c9', 1)):
        p.soft(p.curve([(w/2, -11), (w/2.4, -12.6), (.2, -11-h)]), c, .28, a)
    for f, s in zip(fins, (-1, 1)):
        p.shade(f, '#e23b4a', [(0, 1.25), (1, .55)] if s < 0 else [(0, 1.1), (1, .45)], min(s*3, s*8.6), max(s*3, s*8.6))
    p.shade(p.rect(0, -11, 5, 1.8, .4), '#6d747e', METAL, -2.5, 2.5)
    p.shade(hull, color, METAL, -4.4, 4.4)
    nose = ImageChops.multiply(p.rect(0, 14.4, 12, 6, 0), hull)
    p.shade(nose, '#e23b4a', METAL, -3.2, 3.2)
    for y in (11.3, -5): p.put(ImageChops.multiply(p.rect(0, y, 12, .5, 0), hull), '#eef1f6', .9)
    for i in range(5): p.put(p.oval(-3+i*1.5, -6.4, .4, .4), '#000000', .35)
    p.shade(p.oval(0, 4.6, 5, 5), '#c7ced8', [(0, .6), (.4, 1.6), (1, .5)], -2.5, 2.5)
    p.shade(p.oval(0, 4.6, 3.7, 3.7), '#2f86c9', [(0, .5), (1, 1.5)], 2.6, 6.6, True)
    p.soft(p.oval(-.7, 5.5, 1.3, .8), '#ffffff', .1, .9)
    p.save('car5')


def tree(name, color):
    p = Picture()
    crown = p.oval(0, 0, 17, 17)
    p.shadow(crown)
    for x, y, r, f in ((-4, -4, 9, .55), (4.5, -3.5, 9, .5), (5, 4, 8.5, .7), (-4.5, 4, 9, .85), (0, 0, 11, .8), (-2, 2.4, 8, 1.05), (-3, 3.6, 4.6, 1.22)):
        p.soft(p.oval(x+.4, y-.5, r, r), '#000000', .5, .25, crown)
        p.put(p.oval(x, y, r, r), tone(color, f))
    p.save(name)


def building(name, color):
    p = Picture()
    p.shadow(p.rect(0, 0, 20, 26, .3))
    p.shade(p.rect(0, 0, 20, 26, .3), color, [(0, 1.15), (1, .7)], -10, 10)
    p.put(p.rect(0, 0, 17.6, 23.6, .2), tone(color, .62))
    p.shade(p.rect(0, 0, 17, 23, .2), color, [(0, .95), (1, .8)], -8.5, 8.5)
    for x, y in ((-4.6, 6), (4.2, 7), (4.6, -6.6)):         # things on the roof
        p.soft(p.rect(x+.7, y-.7, 5, 4.4), '#000000', .4, .5)
        p.shade(p.rect(x, y, 5, 4.4, .3), '#b9c0c8', [(0, 1.3), (1, .75)], x-2.5, x+2.5)
        for i in range(4): p.put(p.rect(x-1.5+i, y, .35, 3, 0), '#59616b')
    p.put(p.rect(-4.2, -5.4, 6, 8, .3), '#7fb6d8')
    p.soft(p.poly([(-7, -2), (-5, -2), (-3.4, -9), (-5.6, -9)]), '#ffffff', .2, .6)
    for x in (-5.7, -4.2, -2.7): p.put(p.rect(x, -5.4, .25, 8, 0), '#eef3f7')
    p.save(name)


def planet(name, color, ring=None):
    p = Picture()
    ball = p.oval(0, 0, 17, 17)
    p.soft(ball, color, 1.6, .45)
    p.shade(ball, color, [(0, 1.45), (.45, 1), (1, .25)], -8.5, 8.5)
    for y, h, a in ((4, 1.6, .3), (.6, 2.4, .22), (-3.6, 1.3, .3)): p.soft(p.rect(0, y, 18, h, 0), '#ffffff', .3, a, ball)
    if ring:
        out, hole = p.oval(0, 0, 26, 7), p.oval(0, .5, 20, 3.6)
        p.put(ImageChops.subtract(ImageChops.subtract(out, hole), ImageChops.multiply(ball, p.rect(0, 5, 30, 10, 0))), ring, .9)
    p.save(name)


def coin():
    p = Picture()
    p.shadow(p.oval(0, 0, 13, 13))
    p.shade(p.oval(0, 0, 13, 13), '#e09a00', [(0, 1.3), (1, .6)], -6.5, 6.5)
    p.shade(p.oval(0, 0, 10.4, 10.4), '#ffcc22', [(0, .85), (.4, 1.5), (1, .9)], -5, 5)
    p.put(p.rect(0, 0, 2.2, 6.4, .3), '#c07f00')
    p.soft(p.oval(-2.6, 2.8, 3, 2), '#ffffff', .3, .8)
    p.save('coin')


def diamond():
    p = Picture()
    whole = p.poly([(-5, 7), (5, 7), (9, 2.4), (0, -9), (-9, 2.4)])
    p.soft(whole, '#6ff3ff', 1.2, .8)
    p.put(whole, '#39cdf0')
    for pts, c in (([(-5, 7), (-9, 2.4), (-4, 2.4)], '#a8f4ff'), ([(-5, 7), (0, 7), (-4, 2.4)], '#dffcff'), ([(0, 7), (-4, 2.4), (4, 2.4)], '#8feaff'),
                   ([(0, 7), (5, 7), (4, 2.4)], '#bff7ff'), ([(5, 7), (9, 2.4), (4, 2.4)], '#5bd9f5'), ([(-9, 2.4), (-4, 2.4), (0, -9)], '#74e4fb'),
                   ([(-4, 2.4), (4, 2.4), (0, -9)], '#b9f5ff'), ([(4, 2.4), (9, 2.4), (0, -9)], '#22a9d2')): p.put(p.poly(pts), c)
    p.save('diamond')


def boom():
    import math
    p = Picture()
    for r, c in ((13.5, '#ff5a1f'), (10.5, '#ff9c2a'), (7.2, '#ffe27a')):
        m = p.poly([((r if i % 2 else r*.62)*math.cos(i*math.pi/11), (r if i % 2 else r*.62)*math.sin(i*math.pi/11)) for i in range(22)])
        p.soft(m, c, .35, 1)
    p.save('boom')


def shadow():
    p = Picture()
    p.soft(p.rect(0, 0, 15, 26, 4), '#000000', 1.4, .5)
    p.save('shadow')


def draw_all():
    tree('tree0', '#3f9a48')
    tree('tree1', '#5c9a2f')
    for i, c in enumerate(('#a8574a', '#5b7590', '#c2a878')): building(f'building{i}', c)
    planet('planet0', '#ff9f6b')
    planet('planet1', '#7b8ff2', '#e8d9a8')
    coin()
    diamond()
    boom()
    shadow()
    car('car0', '#e0202e', sport=True, stripes='#f6f7fa')
    car('car1', '#f6b80e', extra=taxi)
    car('car2', '#e9edf2', extra=police)
    formula()
    monster()
    rocket()
    car('other0', '#c3c9d1')
    car('other1', '#17877c')
    car('other2', '#3d4f8a')
    car('rival', '#20232b', sport=True, stripes='#3dff8f')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    draw_all()
    print(sum(f.stat().st_size for f in OUT.glob('*.png'))//1024, 'KB in', OUT)
