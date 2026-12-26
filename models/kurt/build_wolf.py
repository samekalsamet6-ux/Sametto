"""Kağıt-sanatı (papercraft) kurt: prosedürel model -> wolf.glb
Eksenler glTF uyumlu: +Y yukarı, +Z ileri (burun), X yan.   Kullanım: python build_wolf.py
Gerekli: numpy scipy scikit-image trimesh pillow"""
import numpy as np, trimesh, os
from skimage import measure
from scipy.spatial import cKDTree
from PIL import Image
rng = np.random.default_rng(7)
A = lambda *v: np.array(v, float)
unit = lambda v: v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-30)
sstep = lambda a, b, x: (lambda t: t*t*(3-2*t))(np.clip((x-a)/(b-a), 0, 1))
def hexc(h): return np.array([int(h[i:i+2], 16) for i in (1, 3, 5)])/255.
DARK, GREY, LGREY = hexc('#665d60'), hexc('#7b7172'), hexc('#978a85')
TAUPE, LTAUPE, CREAM, WHITE = hexc('#a89a8d'), hexc('#c4b5a4'), hexc('#e6d7c1'), hexc('#eee0ca')
BLACK = hexc('#262326')

# ---------- SDF ----------
def smin(a, b, k):
    h = np.clip(.5+.5*(b-a)/k, 0, 1); return b*(1-h)+a*h-k*h*(1-h)
def cone(p, a, b, ra, rb, sx=1.):
    """a->b yuvarlak koni; sx: x yönünde genişlik oranı"""
    q = p.copy(); a = A(*a); b = A(*b); q[:, 0] = a[0]+(q[:, 0]-a[0])/sx if sx != 1 else q[:, 0]
    d = b-a; t = np.clip(((q-a)@d)/(d@d), 0, 1)
    return (np.linalg.norm(q-a-t[:, None]*d, axis=1)-(ra+(rb-ra)*t))*min(1, sx)
def ell(p, c, r):
    c, r = A(*c), A(*r); q = (p-c)/r; k = np.linalg.norm(q, axis=1)
    return k*(k-1)/np.maximum(np.linalg.norm(q/r, axis=1), 1e-6)
def mir(p): q = p.copy(); q[:, 0] = np.abs(q[:, 0]); return q
def chain(p, pts, k=.1, sx=1.):
    d = None
    for (a, ra), (b, rb) in zip(pts[:-1], pts[1:]):
        e = cone(p, a, b, ra, rb, sx); d = e if d is None else smin(d, e, k)
    return d
EY = 3.86                                    # göz yüksekliği
def head(p):
    q = mir(p)
    d = ell(q, (0, 3.92, 2.12), (.50, .44, .50))
    d = smin(d, ell(q, (.25, 3.66, 2.22), (.27, .27, .36)), .15)       # yanak
    d = smin(d, cone(q, (0, 3.70, 2.48), (0, 3.43, 3.08), .27, .165, 1.02), .16)  # burun köprüsü
    d = smin(d, cone(q, (.07, 3.50, 2.6), (.06, 3.375, 3.07), .17, .125), .07)     # dudak
    d = smin(d, ell(q, (.24, 4.03, 2.44), (.17, .09, .13)), .10)      # kaş
    return d
def trunk(p):
    d = chain(p, [((0, 2.36, 1.15), .76), ((0, 2.50, -.3), .56), ((0, 2.44, -1.12), .53)], .15, .82)
    n = chain(p, [((0, 2.55, 1.35), .72), ((0, 3.30, 1.82), .54), ((0, 3.75, 2.02), .44)], .2, .88)
    return smin(smin(d, n, .2), head(p), .12)
FL = {1: .0, -1: .22}; HL = {1: .0, -1: .78}  # sağ/sol ayak adımı
def legF(p, s):
    f = FL[s]; x = .43*s
    return chain(p, [((x*.9, 2.15, 1.15), .40), ((x, 1.45, 1.20), .265), ((x, .80, 1.24+f*.7), .172),
                     ((x, .24, 1.28+f), .155)], .10)
def legH(p, s):
    f = HL[s]; x = .42*s
    return chain(p, [((x*.86, 2.30, -1.02), .50), ((x, 1.62, -.80+f*.25), .33), ((x, .98, -1.50+f*.85), .155),
                     ((x, .24, -1.44+f), .150)], .10, .92)
def paw(p, x, z):
    d = ell(p, (x, .15, z+.13), (.235, .20, .28))
    for dx, dz in ((-.17, .24), (-.06, .32), (.06, .32), (.17, .24)):
        d = smin(d, ell(p, (x+dx, .12, z+dz), (.075, .125, .15)), .012)
    return np.maximum(d, .03-p[:, 1])
PAWS = [(.43, 1.28+FL[1]), (-.43, 1.28+FL[-1]), (.42, -1.44+HL[1]), (-.42, -1.44+HL[-1])]
TAILC = [((0, 2.72, -1.42), .22), ((0, 2.30, -1.84), .34), ((0, 1.62, -2.24), .35), ((0, .98, -2.54), .17)]
tail = lambda p: chain(p, TAILC, .15, .85)
def legs(p):
    d = np.full(len(p), 9.)
    for s in (1, -1):
        d = np.minimum(d, np.minimum(legF(p, s), legH(p, s)))
    for x, z in PAWS: d = smin(d, paw(p, x, z), .05)
    return d
def body(p): return smin(trunk(p), legs(p), .14)
def grad(f, p, e=.004):
    return unit(np.stack([f(p+e*v)-f(p-e*v) for v in np.eye(3)], 1))
def proj(f, p, n=4):
    for _ in range(n): p = p-(f(p))[:, None]*grad(f, p)*.95
    return p
def mc(f, lo, hi, h):
    ax = [np.arange(l, u+h, h) for l, u in zip(lo, hi)]; sh = [len(a) for a in ax]
    P = np.stack(np.meshgrid(*ax, indexing='ij'), -1).reshape(-1, 3)
    D = np.concatenate([f(c) for c in np.array_split(P, max(1, len(P)//400000))])
    v, t, _, _ = measure.marching_cubes(D.reshape(sh), 0, spacing=(h,)*3); v = v+A(*lo)
    # yön kontrolü
    fn = np.cross(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]])
    if (fn*grad(f, v[t].mean(1))).sum() < 0: t = t[:, ::-1]
    return v, t

# ---------- mesh toplayıcı ----------
OUT = {}
def add(part, V, T, C, N=None, UV=None, mat='paper'):
    """N yoksa düz (facet) gölgeleme"""
    V = np.asarray(V, float); T = np.asarray(T); C = np.broadcast_to(C, V.shape).astype(float)
    if N is None:
        fn = unit(np.cross(V[T[:, 1]]-V[T[:, 0]], V[T[:, 2]]-V[T[:, 0]]))
        V = V[T].reshape(-1, 3); C = C[T].reshape(-1, 3); N = np.repeat(fn, 3, 0); T = np.arange(len(V)).reshape(-1, 3)
    w = np.abs(N).argmax(1); I = np.array([[2, 1], [0, 2], [0, 1]])[w]
    if UV is None: UV = np.take_along_axis(V, I, 1)*.9
    OUT.setdefault((part, mat), []).append((V, T, C, N, UV))

# ---------- kağıt katman: yüzeyin f>0 kısmı, kalınlıkla ----------
def clip(V, T, f):
    """üçgenleri f=0 çizgisinden keser, f>0 tarafını döndürür"""
    V = list(V); nt = []; cache = {}
    def cut(i, j):
        k = (min(i, j), max(i, j))
        if k not in cache:
            t = f[i]/(f[i]-f[j]); V.append(V[i]+(V[j]-V[i])*t); cache[k] = len(V)-1
        return cache[k]
    s = f[T] > 0; c = s.sum(1); nt += T[c == 3].tolist()
    for t, m in zip(T[(c > 0) & (c < 3)], s[(c > 0) & (c < 3)]):
        if m.sum() == 1:
            r = int(np.argmax(m)); a, b, d = np.roll(t, -r); nt.append([a, cut(a, b), cut(a, d)])
        else:
            r = int(np.argmin(m)); a, b, d = np.roll(t, -r); x, y = cut(b, a), cut(d, a); nt += [[b, d, y], [b, y, x]]
    return np.array(V), np.array(nt)
def layer(part, base, f, th, col, sdf, mat='paper', edge=.72):
    V, T = clip(*base, f(base[0]))
    if len(T) == 0: raise SystemExit('boş katman '+part)
    u, inv = np.unique(T, return_inverse=True); V = V[u]; T = inv.reshape(-1, 3); N = grad(sdf, V)
    W = V+N*th; C = np.broadcast_to(col, V.shape)
    add(part, W, T, C, N, mat=mat)
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); S = set(map(tuple, E.tolist()))
    B = np.array([e for e in S if (e[1], e[0]) not in S]); n = len(V)
    lo = V-N*.01
    add(part, np.concatenate([lo, W]), np.concatenate([np.c_[B[:, 0], B[:, 1], B[:, 1]+n], np.c_[B[:, 0], B[:, 1]+n, B[:, 0]+n]]),
        np.concatenate([C, C])*edge, mat=mat)
def poly(pts, sym=True):
    """ön görünüşte (x, gözden y) çokgen; + içerisi"""
    P = np.array(pts, float); Q = np.roll(P, -1, 0)
    def f(V):
        x = np.abs(V[:, 0]) if sym else V[:, 0]; p = np.stack([x, V[:, 1]-EY], 1)
        d = np.full(len(p), 9.); ins = np.zeros(len(p), bool)
        for a, b in zip(P, Q):
            e = b-a; t = np.clip(((p-a)@e)/(e@e), 0, 1); d = np.minimum(d, np.linalg.norm(p-a-t[:, None]*e, axis=1))
            c = (a[1] > p[:, 1]) != (b[1] > p[:, 1])
            with np.errstate(all='ignore'): ins ^= c & (p[:, 0] < (b[0]-a[0])*(p[:, 1]-a[1])/(b[1]-a[1])+a[0])
        return np.where(ins, d, -d)
    return f
both = lambda *fs: (lambda V: np.min([f(V) for f in fs], 0))

# ---------- kağıt tüy ----------
SS = np.array([0, .14, .30, .46, .62, .77, .90, 1.]); WS = np.array([.50, .78, .96, 1., .88, .62, .30, .0])
def petals(part, sdf, P, D, L, W, lift, C, th=.016, crease=.10, conform=1., off=.012, tipl=1.12):
    m = len(P); N = grad(sdf, P); D = unit(D-(D*N).sum(1, keepdims=True)*N); B = np.cross(N, D); n = len(SS)
    ts = np.array([-1, 0, 1.])
    s = SS[None, :, None]; t = ts[None, None, :]
    Q = (P[:, None, None]+D[:, None, None]*(s*L[:, None, None])[..., None]+B[:, None, None]*(t*WS[None, :, None]*W[:, None, None])[..., None])
    q = Q.reshape(-1, 3); pr = proj(sdf, q, 2); g = grad(sdf, pr)
    k = np.clip((np.broadcast_to(s, Q.shape[:3]).reshape(-1)-.35)/.65, 0, 1)**1.5*(1-conform*.55)
    g = unit(g*(1-k[:, None])+np.repeat(N, n*3, 0)*k[:, None]); q = pr*(1-k[:, None])+q*k[:, None]
    h = off+lift[:, None, None]*s**1.3-crease*W[:, None, None]*np.abs(t)*WS[None, :, None]*(.4+.6*s)+.0*t
    q = q+g*np.broadcast_to(h, Q.shape[:3]).reshape(-1, 1)
    top = q.reshape(m, n, 3, 3); G = g.reshape(m, n, 3, 3); bot = top-G*th
    # köke doğru koyulaşan renk (katman gölgesi)
    sh = (.60+.40*sstep(0, .55, SS))[None, :, None, None]; tp = (1+(tipl-1)*sstep(.55, 1, SS))[None, :, None, None]
    col = np.broadcast_to(C[:, None, None], top.shape)*sh*tp; col = col/np.maximum(col.max(-1, keepdims=True)/.97, 1)   # ton kaymadan sınırla
    I = lambda i, j: i*3+j
    F = [];
    for i in range(n-1):
        for j in (0, 1):
            a, b, c, d = I(i, j), I(i, j+1), I(i+1, j+1), I(i+1, j); F += [[a, d, c], [a, c, b]]
    F = np.array(F); K = n*3; allF = [F, F[:, ::-1]+K]
    for j, fl in ((0, 0), (2, 1)):
        for i in range(n-1):
            a, d = I(i, j), I(i+1, j); w = np.array([[a, a+K, d+K], [a, d+K, d]]); allF.append(w[:, ::-1] if fl else w)
    F = np.concatenate(allF)
    X = np.concatenate([top, bot], 1).reshape(m, -1, 3); Y = np.concatenate([col, col*.8], 1).reshape(m, -1, 3)
    # yön
    v = X[0]; f0 = F[2]; 
    fn = np.cross(X[:, F[:, 1]]-X[:, F[:, 0]], X[:, F[:, 2]]-X[:, F[:, 0]])
    if (fn[:, 6]*N).sum() < 0: F = F[:, ::-1]
    T = (F[None]+(np.arange(m)*K*2)[:, None, None]).reshape(-1, 3); V = X.reshape(-1, 3)
    ar = np.linalg.norm(np.cross(V[T[:, 1]]-V[T[:, 0]], V[T[:, 2]]-V[T[:, 0]]), axis=1); add(part, V, T[ar > 1e-8], Y.reshape(-1, 3))

def poisson(V, T, r, mask, n=60000):
    tm = trimesh.Trimesh(V, T, process=False); p, _ = trimesh.sample.sample_surface(tm, n, seed=3); p = np.asarray(p); p = p[mask(p)]
    r = np.broadcast_to(r(p) if callable(r) else r, len(p)); keep = []; tree = cKDTree(p); dead = np.zeros(len(p), bool)
    for i in range(len(p)):
        if dead[i]: continue
        keep.append(i); dead[tree.query_ball_point(p[i], r[i])] = True
    return p[keep]
jit = lambda C, a=.045: C*(1+rng.normal(0, a, (len(C), 1)))

# =================== KURULUM ===================
print('gövde'); bV, bT = mc(body, (-1.1, -.05, -2.0), (1.1, 4.6, 2.35), .05)
def side_cream(p, n): return sstep(-.25, -.62, n[:, 1])
def trunk_color(p, n):
    """bölge rengi: sırt koyu, yan orta, karın/göğüs krem"""
    ax, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    C = np.where((rng.random(len(p)) < .45)[:, None], DARK, GREY)
    low = 2.42-.30*sstep(.2, 1.2, z)+.10*sstep(-.4, -1.4, z)               # alt yan
    t = sstep(low+.12, low-.12, y)[:, None]; C = C*(1-t)+LGREY*t
    t = sstep(low-.20, low-.34, y)[:, None]; C = C*(1-t)+LTAUPE*t
    t = sstep(2.02, 1.86, y)[:, None]*(z < .95)[:, None]; C = C*(1-t)+CREAM*t
    chest = sstep(.30, .52, n[:, 2]-.55*np.maximum(ax-.42, 0)-.30*np.maximum(2.0-y, 0)*0)*(z > 1.3)   # boğaz + göğüs
    C = C*(1-chest[:, None])+np.where((y > 2.9)[:, None], WHITE, CREAM)*chest[:, None]
    mid = (chest < .5) & (n[:, 2] > .08) & (z > 1.3) & (y < 3.0); C[mid] = LGREY*.55+TAUPE*.45
    C[(z > 1.95) & (y > 2.9) & (y < 3.6) & (ax < .45)] = CREAM                 # çene altı
    return C
def leg_color(p):
    C = np.tile(TAUPE, (len(p), 1)); y = p[:, 1]
    t = sstep(1.25, .35, y)[:, None]; C = C*(1-t)+LTAUPE*1.04*t
    return C
def low_facets(V, T, ratio, part, colf, sdf):
    import fast_simplification as fs
    v, t = fs.simplify(V.astype(np.float32), T.astype(np.int32), 1-ratio); v = v.astype(float)
    c = v[t].mean(1); C = np.repeat(colf(c, grad(sdf, c)), 3, 0); add(part, v[t].reshape(-1, 3), np.arange(len(t)*3).reshape(-1, 3), C)
def base_col(p, n):
    L = legs(p); K = trunk(p); w = sstep(.05, -.05, L-K)[:, None]
    C = trunk_color(p, n)*.72; g = leg_color(p); g = np.where((p[:, 1] > 2.15)[:, None], GREY*.8, g)
    inner = (np.sign(p[:, 0])*n[:, 0] < -.3); g[inner] *= .86
    g *= rng.normal(1, .035, (len(p), 1)); st = (np.sign(p[:, 0])*n[:, 0] > .45) & (p[:, 1] > .62) & (rng.random(len(p)) < .6); g[st] = LGREY*.5+TAUPE*.5; C = C*(1-w)+g*w
    return np.where((p[:, 1] < .32)[:, None], LTAUPE, C)
bm = mc(lambda p: np.maximum(body(p), .42-p[:, 1]), (-1.1, .3, -2.0), (1.1, 4.6, 2.35), .05)
low_facets(*bm, .09, 'govde', base_col, body)

print('patiler')
for i, (x, z) in enumerate(PAWS):
    leg = legF if z > 0 else legH; s = 1 if x > 0 else -1
    f = lambda p: np.maximum(smin(paw(p, x, z), leg(p, s), .06), p[:, 1]-.44)
    v, t = mc(f, (x-.32, 0, z-.32), (x+.32, .5, z+.6), .02); c = np.where((v[:, 1] < .30)[:, None], CREAM, LTAUPE)
    pt = sstep(.24, .43, v[:, 1])[:, None]; add('patiler', v, t, (CREAM*(1-pt)+LTAUPE*pt)*(.80+.20*sstep(.02, .2, v[:, 1]))[:, None], grad(f, v))
    g = lambda p: np.maximum(paw(p, x, z)-.014, np.abs(p[:, 1]-.022)-.022)
    v, t = mc(g, (x-.34, -.04, z-.36), (x+.34, .1, z+.62), .02); add('patiler', v, t, BLACK, mat='gloss')
    for dx, dz in ((-.17, .24), (-.06, .32), (.06, .32), (.17, .24)):
        a = A(x+dx, .13, z+dz+.09); b = A(x+dx*1.06, .035, z+dz+.215)
        f = lambda p: cone(p, a, b, .036, .008)
        v, t = mc(f, np.minimum(a, b)-.05, np.maximum(a, b)+.05, .010); add('patiler', v, t, BLACK, grad(f, v), mat='gloss')

print('gövde tüyleri'); tV, tT = mc(trunk, (-1.1, 1.3, -2.0), (1.1, 4.6, 3.4), .06)
def flow(p, n):
    z = p[:, 2]; y = p[:, 1]; t = sstep(.1, 1.2, z)[:, None]
    d = A(0, -.42, -1)*(1-t)+A(0, -1.0, -.62)*t
    f = (sstep(.15, .6, n[:, 2])*(z > 1.2))[:, None]; d = d*(1-f)+A(0, -1, 0)*f
    c = (sstep(3.9, 4.15, y)*(z > 1.4))[:, None]; d = d*(1-c)+A(0, -.25, -1)*c
    d[:, 0] += np.sign(p[:, 0])*.16*np.clip(np.abs(p[:, 0])/.3, 0, 1)*sstep(-.2, .5, n[:, 1]); return unit(d)
def tmask(p):
    n = grad(trunk, p); legd = np.minimum.reduce([legF(p, 1), legF(p, -1), legH(p, 1), legH(p, -1)])
    face = (p[:, 2] > 2.02) & (p[:, 1] > 3.42) & ~((p[:, 1] > 4.2) & (p[:, 2] < 2.12))
    return (p[:, 0] > .07) & ~face & (legd > -.13) & (p[:, 2] < 2.7) & (head(p) > -.5)
P = poisson(tV, tT, lambda p: .185+.03*sstep(2.2, .5, p[:, 2]), tmask)
Mz = [];                                                                 # orta hat sırası
for z in np.arange(-1.62, 2.1, .19): Mz.append((0, 4.7, z))
M = np.array(Mz, float)
for _ in range(25): M[:, 1] -= trunk(M)*.7
Mc = np.array([(0, y, 3.2) for y in np.arange(1.72, 3.32, .19)], float)
for _ in range(40): Mc[:, 2] -= trunk(Mc)*.7
def grow(P, mirror):
    P = proj(trunk, P); n = grad(trunk, P); D = flow(P, n)+rng.normal(0, .05, P.shape)*(1 if mirror else 0)
    C = jit(trunk_color(P, n)); z = P[:, 2]; hd = sstep(3.55, 4.1, P[:, 1])
    L = (.60+.04*sstep(2, .3, z)-.22*hd)*rng.uniform(.9, 1.12, len(P)); W = L*rng.uniform(.25, .30, len(P))
    under = sstep(-.5, -.85, n[:, 1]); lift = (.125-.09*under-.03*hd)*rng.uniform(.75, 1.3, len(P))
    petals('tuyler', trunk, P, D, L, W, lift, C, conform=.75)
    if mirror:
        X = A(-1, 1, 1); petals('tuyler', trunk, P*X, D*X, L, W, lift, C, conform=.75)
grow(P, True); grow(np.concatenate([M, Mc]), False)

print('bacak tüyleri')
for s in (1, -1):
    for leg, part in ((legF, 'on'), (legH, 'arka')):
        f = lambda p: leg(p, s); z0, z1 = ((.6, 2.0) if leg is legF else (-2.1, .3))
        v, t = mc(f, (min(0, s*1.1), .3, z0), (max(0, s*1.1), 2.95, z1), .05)
        def mk(p):
            return (trunk(p) > -.12) & (p[:, 1] > (1.30 if leg is legF else 1.36))
        P = poisson(v, t, lambda p: .13+.06*sstep(1.0, 2.0, p[:, 1]), mk); n = grad(f, P); y = P[:, 1]
        if leg is legF: D = np.tile(A(0, -1, -.06), (len(P), 1))
        else:
            up = sstep(1.45, 1.8, y)[:, None]; lo = sstep(1.02, .9, y)[:, None]
            D = unit(up*A(0, -1, -.25)+(1-up)*(1-lo)*A(0, -1, -.95)+lo*A(0, -1, .05))
        out = s*n[:, 0]; C = leg_color(P)
        hi = (sstep(1.35, 1.8, y)*sstep(-.2, .35, out))[:, None]; C = C*(1-hi)+(LGREY*.55+TAUPE*.45)*hi
        if leg is legH: h2 = (sstep(2.05, 2.4, y))[:, None]; C = C*(1-h2)+GREY*h2; C = np.where(((n[:, 2] > .55) & (y < 2.1))[:, None], CREAM*.97, C)
        else: C = np.where(((out > .5) & (y > .75) & (rng.random(len(P)) < .35))[:, None], LGREY, C)
        C[out < -.3] *= .88
        big = sstep(.8, 2.1, y); L = (.33+.22*big)*rng.uniform(.9, 1.15, len(P)); W = L*(.22+.06*big)
        petals('bacaklar', f, P, D, L, W, .012+.055*big*sstep(1.2, 2., y), jit(C, .03), conform=1., th=.013, crease=.05, tipl=1.04)

print('kuyruk'); v, t = mc(tail, (-.6, .6, -3.0), (.6, 3.1, -1.1), .05)
low_facets(v, t, .15, 'kuyruk', lambda p, n: np.where((p[:, 1] < 1.5)[:, None], CREAM, DARK)*.7, tail)
TP = np.array([a for a, _ in TAILC]); seg = np.array([TP[1]-TP[0], TP[2]-TP[1], TP[3]-TP[2]])
def tdir(p):
    w = np.stack([sstep(2.0, 2.6, p[:, 1]), np.ones(len(p))*.6, sstep(1.7, 1.1, p[:, 1])], 1); return unit(w@unit(seg))
P = poisson(v, t, .165, lambda p: (p[:, 0] > .05) & (trunk(p) > .0)); 
ml = np.linspace(0, 1, 11); path = np.stack([np.interp(ml, [0, .3, .7, 1], TP[:, i]) for i in range(3)], 1)
ups = proj(tail, path+A(0, .25, -.42), 8); dns = proj(tail, path+A(0, -.25, .42), 8)
def growt(P, X=A(1, 1, 1), st=None):
    r = np.random.default_rng(5); y = P[:, 1]; D = tdir(P)+A(.10, 0, 0)*np.sign(P[:, :1])*(np.abs(P[:, :1]) > .04); q = r.random(len(P))
    C = np.where((q < .5)[:, None], DARK, GREY); C = np.where((y+.16*(q-.5) < 1.80)[:, None], LGREY, C); C = np.where((y+.16*(q-.5) < 1.58)[:, None], WHITE, C)
    L = r.uniform(.50, .62, len(P))*(1+.12*sstep(1.4, 1.0, y)); petals('kuyruk', tail, P*X, D*X, L, L*.27, r.uniform(.07, .13, len(P)), C*(1+r.normal(0, .04, (len(P), 1))), conform=.4)
growt(P); growt(P, A(-1, 1, 1)); growt(ups); growt(dns)

print('yüz'); H = mc(lambda p: np.maximum(head(p), 1.95-p[:, 2]), (-.75, 3.1, 1.9), (.75, 4.5, 3.4), .018)
keep = H[0][H[1]].mean(1)[:, 2] > 1.99; H = (H[0], H[1][keep]); v, t = H
add('yuz', v, t, np.tile(WHITE, (len(v), 1))*(.86+.14*sstep(-.9, .1, grad(head, v)[:, 1]))[:, None], grad(head, v))
topside = lambda V: np.where(V[:, 2] > 2.62, (V[:, 1]-(3.50-.32*(V[:, 2]-2.7)))*1., 1.)
back = lambda z0: (lambda V: V[:, 2]-z0)
L = lambda pts, th, c, *ex, mat='paper', edge=.72: layer('yuz', H, both(poly(pts), *ex), th, c, head, mat, edge)
L([(-.1, -.02), (.10, .03), (.145, -.10), (.135, -.24), (.105, -.36), (.075, -.52), (-.1, -.52)], .012, LTAUPE*.93, topside)          # burun köprüsü
L([(-.1, .9), (.62, .9), (.72, .20), (.60, .02), (.47, .10), (.34, .13), (.20, .06), (.155, -.09), (.10, .02), (.05, -.12), (-.1, -.17)], .018, LGREY)   # maske
L([(.40, .06), (.50, .10), (.75, -.02), (.72, -.22), (.62, -.14), (.52, -.17), (.44, -.08)], .015, LGREY*.7+TAUPE*.3)                          # göz arkası bant
L([(-.1, .9), (.30, .9), (.27, .40), (.13, .20), (.075, .02), (-.1, -.06)], .034, GREY)                                           # alın
L([(-.1, .9), (.09, .9), (.10, .42), (.035, .16), (-.1, .10)], .050, DARK)                                                       # orta tutam
L([(.32, .9), (.62, .9), (.62, .32), (.50, .20), (.36, .30)], .032, GREY)
L([(.135, .085), (.17, .20), (.245, .275), (.345, .245), (.43, .15), (.33, .165), (.22, .125)], .042, WHITE)                        # kaş beneği
L([(.120, -.105), (.165, .005), (.235, .072), (.33, .098), (.455, .108), (.425, .035), (.355, -.040), (.255, -.062), (.185, -.060)], .040, BLACK, mat='gloss')  # göz çevresi
def disc(cx, cy, r): return [(cx+r*np.cos(a), cy+r*np.sin(a)) for a in np.linspace(0, 2*np.pi, 28)[:-1]]
opening = poly([(.190, -.030), (.235, .036), (.315, .062), (.395, .068), (.355, .008), (.300, -.028), (.240, -.040)])
L(disc(.292, .014, .062), .050, hexc('#d8891c'), opening, mat='eye')
L(disc(.292, .000, .036), .053, hexc('#f2b53a'), opening, mat='eye')
L(disc(.290, .010, .027), .056, hexc('#0c0a0b'), mat='eye')
L(disc(.306, .034, .0105), .060, A(1, 1, 1), mat='eye')
# burun
nz = lambda p: smin(ell(mir(p), (0, 3.485, 3.195), (.125, .085, .085)), ell(mir(p), (0, 3.415, 3.215), (.06, .06, .06)), .04)
nose = lambda p: np.maximum(nz(p), -ell(mir(p), (.062, 3.462, 3.285), (.026, .020, .04)))
v, t = mc(nose, (-.2, 3.3, 3.05), (.2, 3.62, 3.35), .010); add('burun', v, t, BLACK, grad(nose, v), mat='gloss')
# ağız çizgisi
def tube(pts, r, col, part, mat='paper'):
    f = lambda p: np.min([cone(p, a, b, r, r) for a, b in zip(pts[:-1], pts[1:])], 0)
    v, t = mc(f, pts.min(0)-.05, pts.max(0)+.05, r*.7); add(part, v, t, col, grad(f, v), mat=mat)
for s in (1, -1):
    z = np.array([3.30, 3.27, 3.18, 3.05, 2.94, 2.84, 2.76]); y = np.array([3.34, 3.315, 3.30, 3.325, 3.36, 3.40, 3.45])
    x = np.array([.0, .06, .3, .4, .4, .4, .4])*s; q = np.stack([x, y, z], 1); a = A(0, 1, 1)
    for _ in range(30):                               # yalnız yatay düzlemde yüzeye otur
        g = grad(head, q); g[:, 1] = 0; q = q-head(q)[:, None]*g*.7
    tube(q, .0095, BLACK, 'yuz')
tube(np.array([(0, 3.40, 3.225), (0, 3.335, float(proj(head, A(0, 3.335, 3.3)[None])[0, 2]))]), .009, BLACK, 'yuz')

print('yanak tüyleri')
def ruff(rows):
    for (x, y, z, dx, dy, dz, ln, c, lf) in rows:
        for s in (1, -1):
            P = proj(head, A(x*s, y, z)[None], 6); petals('yanaklar', head, P, A(dx*s, dy, dz)[None], A(ln*1.22), A(ln*.34), A(lf), jit(np.array([c])), conform=.15)
g1 = GREY; g2 = LGREY
ruff([(.50, 4.12, 2.16, .75, -.45, -.5, .36, g1, .05), (.52, 3.98, 2.20, .8, -.5, -.45, .38, g2, .05), (.53, 3.84, 2.22, .8, -.6, -.4, .40, g1, .05),
      (.52, 3.70, 2.24, .75, -.7, -.4, .40, g2, .05), (.47, 3.56, 2.24, .6, -.85, -.35, .40, LTAUPE, .05), (.36, 3.45, 2.25, .4, -1, -.3, .40, CREAM, .04), (.20, 3.38, 2.27, .2, -1, -.2, .42, WHITE, .04),
      (.44, 3.86, 2.38, .75, -.45, -.5, .30, TAUPE, .035), (.47, 3.74, 2.38, .75, -.6, -.45, .34, WHITE, .035), (.44, 3.62, 2.40, .65, -.75, -.4, .34, WHITE, .035),
      (.36, 3.53, 2.44, .5, -.9, -.4, .33, WHITE, .03), (.24, 3.44, 2.48, .3, -1, -.4, .32, WHITE, .03), (.42, 3.70, 2.50, .7, -.6, -.6, .26, WHITE, .03), (.36, 3.60, 2.56, .6, -.8, -.6, .26, WHITE, .03),
      (.36, 4.26, 2.16, .35, .15, -1, .30, g1, .05), (.18, 4.33, 2.20, .12, .1, -1, .34, DARK, .06)])
P = proj(head, A(0, 4.36, 2.24)[None]); petals('yanaklar', head, P, A(0, .1, -1)[None], A(.36), A(.09), A(.07), np.array([GREY]), conform=.2)

print('kulaklar')
def ear(s, sc, col, fwd, th, mat='paper', s0=0., back=None):
    base = A(.385*s, 4.10, 2.10); tip = A(.565*s, 4.83, 2.05); up = tip-base; H_ = np.linalg.norm(up); up = up/H_
    face = unit(A(.32*s, .02, 1)); face = unit(face-(face@up)*up); sd = np.cross(up, face)
    n, m = 22, 13; sv = np.linspace(s0, 1, n); tv = np.linspace(-1, 1, m)
    w = np.interp(sv, [0, .15, .3, .45, .6, .75, .88, 1], [.205, .238, .240, .218, .176, .120, .062, .0])*sc
    G = np.zeros((n, m, 3))
    for i in range(n):
        for j in range(m): G[i, j] = base+up*(H_*(sv[i]*(1 if sc == 1 else .5+.5*sc)))+sd*w[i]*tv[j]+face*(fwd+.11*tv[j]**2*w[i]/.24-.05*np.sin(np.pi*sv[i]*.9)*(1-tv[j]**2))
    Bk = G-face*th; q = np.array([[i*m+j, i*m+j+1, (i+1)*m+j+1, (i+1)*m+j] for i in range(n-1) for j in range(m-1)])
    F = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]); K = n*m
    if (np.cross(G.reshape(-1, 3)[F[30, 1]]-G.reshape(-1, 3)[F[30, 0]], G.reshape(-1, 3)[F[30, 2]]-G.reshape(-1, 3)[F[30, 0]])@face) < 0: F = F[:, ::-1]
    V = G.reshape(-1, 3); VB = Bk.reshape(-1, 3); shade = np.repeat(.75+.25*sstep(0, .5, sv), m)[:, None]
    ar = lambda V, F: F[np.linalg.norm(np.cross(V[F[:, 1]]-V[F[:, 0]], V[F[:, 2]]-V[F[:, 0]]), axis=1) > 1e-8]
    add('kulaklar', V, ar(V, F), np.tile(col, (K, 1))*shade, mat=mat); add('kulaklar', VB, ar(VB, F[:, ::-1]), np.tile(back if back is not None else col, (K, 1))*shade)
    for j in (0, m-1):
        W = np.concatenate([V, VB]); e = np.array([[i*m+j, (i+1)*m+j] for i in range(n-1)])
        f = np.concatenate([np.c_[e[:, 0], e[:, 1], e[:, 1]+K], np.c_[e[:, 0], e[:, 1]+K, e[:, 0]+K]]); 
        f = ar(W, f); cn = W[f[0]].mean(0); nn = np.cross(W[f[0, 1]]-W[f[0, 0]], W[f[0, 2]]-W[f[0, 0]])
        if nn@(sd*(-1 if j == 0 else 1)) < 0: f = f[:, ::-1]
        add('kulaklar', W, f, BLACK)
    return base, up, sd, face, H_
for s in (1, -1):
    b, up, sd, fc, h = ear(s, 1., BLACK, 0, .035, back=DARK)
    ear(s, .74, WHITE*.96, .035, .02)
    for side in (1, -1):                           # iç kulak tüyleri (tırtıklı)
        for k in range(5):
            r = b+up*(h*(.10+.105*k))+sd*side*(.165-.012*k)+fc*(.085-.004*k); d = unit(up*.75-sd*side*.62)
            pl = lambda p, r=r: (p-r)@fc
            petals('kulaklar', pl, r[None], d[None], A(.21-.018*k), A(.034), A(.02), np.array([WHITE if k % 2 else CREAM]), th=.008, conform=0., off=.004)

# =================== GLB ===================
print('glb')
lin = lambda c: np.where(c <= .04045, c/12.92, ((np.clip(c, 0, 1)+.055)/1.055)**2.4)
r2 = np.random.default_rng(1); g = np.zeros((256, 256))
for k, a in ((256, .35), (128, .35), (64, .3)): g += a*np.kron(r2.normal(0, 1, (k, k)), np.ones((256//k,)*2))
grain = Image.fromarray(np.uint8(np.clip(244+g*8, 0, 255))).convert('RGB')
import io, json, struct
buf = bytearray(); views = []; acc = []
def push(a, target, ctype, typ, mm=False):
    while len(buf) % 4: buf.append(0)
    views.append(dict(buffer=0, byteOffset=len(buf), byteLength=a.nbytes, target=target)); buf.extend(a.tobytes())
    d = dict(bufferView=len(views)-1, componentType=ctype, count=len(a), type=typ)
    if ctype == 5121: d['normalized'] = True
    if mm: d.update(min=a.min(0).tolist(), max=a.max(0).tolist())
    acc.append(d); return len(acc)-1
mats = ['paper', 'gloss', 'eye']; S = 1/4.83; tris = 0; meshes = []; nodes = []      # yükseklik ~ 1 m
for part in dict.fromkeys(k[0] for k in OUT):
    prims = []
    for mi, mat in enumerate(mats):
        if (part, mat) not in OUT: continue
        L_ = OUT[part, mat]; o = 0; Ts = []
        for V, T, *_ in L_: Ts.append(T+o); o += len(V)
        V, C, N, U = (np.concatenate([l[i] for l in L_]) for i in (0, 2, 3, 4)); T = np.concatenate(Ts)
        T = T[np.linalg.norm(N[T], axis=2).min(1) > .5]; u, T = np.unique(T, return_inverse=True); T = T.reshape(-1, 3)   # dejenere üçgenleri at
        V, C, N, U = V[u], C[u], N[u], U[u]; tris += len(T)
        c8 = np.uint8(np.round(np.c_[np.clip(lin(np.clip(C, 0, 1)), 0, 1), np.ones(len(C))]*255))
        prims.append(dict(material=mi, indices=push(T.astype(np.uint32).reshape(-1), 34963, 5125, 'SCALAR'), attributes=dict(
            POSITION=push((V*S).astype(np.float32), 34962, 5126, 'VEC3', True), NORMAL=push(unit(N).astype(np.float32), 34962, 5126, 'VEC3'),
            TEXCOORD_0=push(U.astype(np.float32), 34962, 5126, 'VEC2'), COLOR_0=push(c8, 34962, 5121, 'VEC4'))))
    meshes.append(dict(name=part, primitives=prims)); nodes.append(dict(name=part, mesh=len(meshes)-1))
b = io.BytesIO(); grain.save(b, 'PNG'); b = b.getvalue()
while len(buf) % 4: buf.append(0)
views.append(dict(buffer=0, byteOffset=len(buf), byteLength=len(b))); buf.extend(b)
while len(buf) % 4: buf.append(0)
pbr = lambda ro, **k: dict(metallicFactor=0, roughnessFactor=ro, **k)
root = dict(name='kurt', children=list(range(len(nodes)))); nodes.append(root)
G = dict(asset=dict(version='2.0', generator='build_wolf.py'), scene=0, scenes=[dict(nodes=[len(nodes)-1])], nodes=nodes, meshes=meshes,
         materials=[dict(name='kagit', pbrMetallicRoughness=pbr(.92, baseColorTexture=dict(index=0))), dict(name='parlak', pbrMetallicRoughness=pbr(.42)), dict(name='goz', pbrMetallicRoughness=pbr(.12))],
         textures=[dict(source=0, sampler=0)], samplers=[dict(magFilter=9729, minFilter=9987)], images=[dict(bufferView=len(views)-1, mimeType='image/png')],
         accessors=acc, bufferViews=views, buffers=[dict(byteLength=len(buf))])
j = json.dumps(G, separators=(',', ':')).encode(); j += b' '*(-len(j) % 4)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wolf.glb')
with open(out, 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, 28+len(j)+len(buf))+struct.pack('<II', len(j), 0x4E4F534A)+j+struct.pack('<II', len(buf), 0x004E4942)+buf)
print(tris, 'üçgen', os.path.getsize(out)//1024, 'KB')
