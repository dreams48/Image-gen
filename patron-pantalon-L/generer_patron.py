#!/usr/bin/env python3
"""Patron du pantalon large « tonneau » à plis (taille L).

Génère :
  - patron_pantalon_tonneau_L_A4.pdf      notice + patron 1:1 en pages A4 à assembler
  - patron_pantalon_tonneau_L_traceur.pdf patron 1:1 sur une seule feuille (laize 91,4 cm)
  - apercu_patron.png                     vue réduite de toutes les pièces

Toutes les cotes sont en centimètres. Repère de tracé : x vers la droite, y vers le bas,
y = 0 sur la ligne de taille (bas de ceinture).
"""
import math
import os

import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

ICI = os.path.dirname(os.path.abspath(__file__))
CM = 72 / 2.54  # points par centimètre

pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))

# ---------------------------------------------------------------------------
# Mesures de base — taille L (≈ 42/44 FR)
# ---------------------------------------------------------------------------
MESURES = {
    "Tour de taille": 80,
    "Tour de bassin (le plus fort, ~20 cm sous la taille)": 106,
    "Hauteur de montant (assis, taille → chaise)": 27.5,
    "Hauteur taille → genou": 58,
    "Longueur côté finie (ceinture comprise, au sol)": 108,
    "Stature de référence": 168,
}
SA = 1.0      # valeur de couture
HEM = 4.0     # ourlet
WB_H = 4.0    # hauteur finie de ceinture


# ---------------------------------------------------------------------------
# Outils géométriques
# ---------------------------------------------------------------------------
def bezier(*pts, n=40):
    p = np.array(pts, float)
    t = np.linspace(0, 1, n)[:, None]
    if len(p) == 3:
        return (1 - t) ** 2 * p[0] + 2 * (1 - t) * t * p[1] + t ** 2 * p[2]
    return ((1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1]
            + 3 * (1 - t) * t ** 2 * p[2] + t ** 3 * p[3])


def spline(pts, n=24):
    """Catmull-Rom passant par tous les points."""
    p = np.array(pts, float)
    ext = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-1])
    return np.array(out)


def line(a, b, n=2):
    return np.linspace(np.array(a, float), np.array(b, float), n)


def length(pts):
    return float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))


def x_at_y(pts, y):
    for a, b in zip(pts[:-1], pts[1:]):
        if (a[1] - y) * (b[1] - y) <= 0 and a[1] != b[1]:
            t = (y - a[1]) / (b[1] - a[1])
            return a[0] + t * (b[0] - a[0])
    raise ValueError(y)


def sub_y(pts, y0, y1):
    """Portion d'une courbe (orientée de haut en bas) entre y0 et y1."""
    out = [(x_at_y(pts, y0), y0)]
    out += [tuple(p) for p in pts if y0 < p[1] < y1]
    out.append((x_at_y(pts, y1), y1))
    return np.array(out)


# ---------------------------------------------------------------------------
# Pièce de patron
# ---------------------------------------------------------------------------
class Piece:
    def __init__(self, num, nom, coupe, edges, grain, label_at, grain_horiz=False):
        """edges : liste de (points, valeur_de_couture) formant le contour net, dans l'ordre."""
        self.num, self.nom, self.coupe = num, nom, coupe
        self.edges = edges
        pts = []
        for e, _ in edges:
            for p in e:
                if not pts or np.hypot(*(np.array(p) - pts[-1])) > 1e-6:
                    pts.append(np.array(p, float))
        if np.hypot(*(pts[0] - pts[-1])) < 1e-6:
            pts.pop()
        self.net = np.array(pts)
        poly = Polygon(self.net).buffer(0)
        parts = [poly.buffer(SA, join_style=2, mitre_limit=2.5)]
        for i, (e, allow) in enumerate(edges):
            if allow > SA:
                parts.append(self._ourlet(poly, edges, i, allow))
        self.cut = np.array(unary_union(parts).exterior.coords)
        self.cut_poly = Polygon(self.cut)
        self.grain, self.grain_horiz = grain, grain_horiz
        self.label_at = label_at
        self.lines = []      # (points, style) style in {"plein", "tirets", "pointille"}
        self.notches = []    # points sur le contour net
        self.texts = []      # (x, y, texte, taille, angle)
        self.arrows = []     # (a, b)

    @staticmethod
    def _ourlet(poly, edges, i, allow):
        """Rempli d'ourlet en miroir : les coutures voisines (décalées de SA) sont
        symétrisées par rapport à la ligne d'ourlet, comme lorsqu'on replie l'ourlet."""
        e = np.asarray(edges[i][0], float)
        A, B = e[0], e[-1]
        u = (B - A) / np.linalg.norm(B - A)
        n = np.array([-u[1], u[0]])
        if poly.contains(Point(*((A + B) / 2 + n * 0.2))):
            n = -n                                        # n pointe vers l'extérieur
        prev = np.asarray(edges[i - 1][0], float)
        nxt = np.asarray(edges[(i + 1) % len(edges)][0], float)

        def coin(P, Q):
            # P : extrémité de l'ourlet, Q : point voisin sur la couture adjacente
            v = Q - P
            v /= np.linalg.norm(v)
            m = np.array([-v[1], v[0]])
            if poly.contains(Point(*(P + v * 1.0 + m * 0.2))):
                m = -m                                    # normale extérieure de la couture
            O = P + m * SA                                # point de la couture décalée
            # intersection de la couture décalée avec la ligne d'ourlet
            M = np.array([v, -u]).T
            t = np.linalg.solve(M, P - O)[0]
            S = O + v * t
            r = v - 2 * np.dot(v, n) * n                  # direction symétrisée
            k = allow / np.dot(r, n)
            return S, S + r * k

        Q_a = prev[-6] if len(prev) > 6 else prev[0]
        Q_b = nxt[5] if len(nxt) > 6 else nxt[-1]
        Sa, Ca = coin(A, Q_a)
        Sb, Cb = coin(B, Q_b)
        return Polygon([Sa, Ca, Cb, Sb]).buffer(0)

    def notch(self, p):
        self.notches.append(np.array(p, float))

    def bbox(self):
        return (*self.cut.min(axis=0), *self.cut.max(axis=0))


# ---------------------------------------------------------------------------
# Construction des pièces
# ---------------------------------------------------------------------------
def construire():
    pieces = []
    infos = {}

    # Courbe de côté commune devant / dos (de la hanche à l'ourlet) : forme tonneau
    cote_bas = spline([(0, 20), (-1.5, 28.5), (-2.7, 42), (-3, 60), (-1.8, 80), (0.8, 95), (4, 110)])
    DARTS = [(64, 3.0, 10.0), (88, 3.0, 9.0)]   # (hauteur, ouverture sur la couture, profondeur)

    # ======================= 1. DEVANT =======================
    C_w, C_h, F = (27.5, 0), (28.5, 20), (34, 28.5)
    S_w = (2, 0)
    cote_haut_dev = bezier(S_w, (0.6, 9), (0, 20), n=20)
    cote_dev = np.vstack([cote_haut_dev, cote_bas[1:]])
    P1 = (6.5, 0)                       # haut de l'ouverture de poche (4,5 cm du côté)
    P2y = 18.0
    P2 = (x_at_y(cote_dev, P2y), P2y)
    entrej_dev = spline([F, (35.6, 40), (37, 58), (36, 80), (30, 104)])
    fourche_dev = bezier(C_h, (28.5, 24.5), (30.5, 28.5), F, n=30)
    ourlet_dev = line((30, 104), (4, 110), 10)
    poche_dev = bezier(P2, (3.5, 8), P1, n=24)
    cote_sous_poche = sub_y(cote_dev, P2y, 110)[::-1]       # de l'ourlet vers la poche

    dev = Piece(1, "DEVANT", "Couper 2 (1 paire) – tissu", [
        (line(P1, C_w), SA),
        (line(C_w, C_h), SA),
        (fourche_dev, SA),
        (entrej_dev, SA),
        (ourlet_dev, HEM),
        (cote_sous_poche, SA),
        (poche_dev, SA),
    ], grain=((16.25, 32), (16.25, 96)), label_at=(17, 44))
    # plis (couchés vers le milieu devant)
    for xa, xb, nom in [(14.8, 17.8, "pli 1 (3 cm)"), (9.0, 11.0, "pli 2 (2 cm)")]:
        dev.lines += [(line((xa, 0), (xa, 7)), "plein"), (line((xb, 0), (xb, 7)), "plein")]
        dev.arrows.append(((xa + 0.3, 3.5), (xb - 0.3, 3.5)))
        dev.texts.append(((xa + xb) / 2, 8.6, nom, 6.5, 0))
        dev.notch((xa, 0)); dev.notch((xb, 0))
    # ligne de pli/repassage = droit fil, pinces de côté
    for yc, w, d in DARTS:
        xa, xb = x_at_y(cote_dev, yc - w / 2), x_at_y(cote_dev, yc + w / 2)
        pt = (x_at_y(cote_dev, yc) + d, yc)
        dev.lines += [(line((xa, yc - w / 2), pt), "plein"), (line((xb, yc + w / 2), pt), "plein")]
        dev.notch((xa, yc - w / 2)); dev.notch((xb, yc + w / 2))
        dev.texts.append((pt[0] + 2.8, yc + 0.3, "pince de côté", 6.5, 0))
    # braguette / poche / repères
    dev.notch((28.5 - 1.0 * (1 - 19 / 20), 19))     # arrêt de fermeture
    dev.texts.append((25.8, 19.6, "arrêt glissière", 6, 0))
    dev.lines.append((np.vstack([line((23.9, 0), (24.3, 15.0), 4),
                                 bezier((24.3, 15.0), (24.45, 18.6), (27.0, 19.0), (28.45, 19.0), n=16)]), "tirets"))
    dev.texts.append((22.4, 10, "surpiqûre braguette", 6, 90))
    dev.notch(C_h)                                     # 1 cran = devant
    dev.notch(F)
    dev.notch((x_at_y(entrej_dev, 58), 58))
    dev.notch((x_at_y(cote_dev, 58), 58))
    dev.notch((x_at_y(cote_dev, 30), 30))
    dev.lines.append((np.array([(16.25 - 6, 58), (16.25 + 6, 58)]), "pointille"))
    dev.texts.append((16.25, 57.2, "ligne de genou", 6, 0))
    dev.lines.append((np.array([(-1.5, 28.5), (34, 28.5)]), "pointille"))
    dev.texts.append((8, 27.8, "ligne d'enfourchure", 6, 0))
    dev.texts.append((14.8 + 1.5, 1.4, "passant", 5.5, 0))
    pieces.append(dev)
    infos["devant"] = dict(cote=cote_dev, entrej=entrej_dev, fourche=fourche_dev,
                           ourlet=ourlet_dev, taille=length(line(S_w, C_w)) - 5.0)

    # ======================= 2. DOS =======================
    B_sw, B_cw, B_ch, BF = (1.2, -0.6), (25.5, -3.0), (29.5, 20), (40.5, 29.0)
    cote_haut_dos = bezier(B_sw, (0.3, 9), (0, 20), n=20)
    cote_dos = np.vstack([cote_haut_dos, cote_bas[1:]])
    entrej_dos = spline([BF, (40.8, 42), (41, 58), (39.3, 80), (34, 104)])
    fourche_dos = bezier(B_ch, (30.3, 24.5), (32.5, 29.0), BF, n=30)
    ourlet_dos = line((34, 104), (4, 110), 10)
    taille_dos = line(B_cw, B_sw, 10)
    dos = Piece(2, "DOS", "Couper 2 (1 paire) – tissu", [
        (taille_dos, SA),
        (cote_dos, SA),
        (ourlet_dos[::-1], HEM),
        (entrej_dos[::-1], SA),
        (fourche_dos[::-1], SA),
        (line(B_ch, B_cw), SA),
    ], grain=((19.5, 32), (19.5, 96)), label_at=(20, 44))
    # pinces de taille dos (2 × 2 cm)
    def sur_taille(x):
        t = (x - B_sw[0]) / (B_cw[0] - B_sw[0])
        return B_sw[1] + t * (B_cw[1] - B_sw[1])
    for xc, L in [(9.2, 10.0), (17.4, 12.0)]:
        pt = (xc + 0.4, sur_taille(xc) + L)
        for dx in (-1, 1):
            dos.lines.append((line((xc + dx, sur_taille(xc + dx)), pt), "plein"))
            dos.notch((xc + dx, sur_taille(xc + dx)))
    dos.texts.append((13.3, 6.5, "pinces 2 cm", 6, 0))
    for yc, w, d in DARTS:
        xa, xb = x_at_y(cote_dos, yc - w / 2), x_at_y(cote_dos, yc + w / 2)
        pt = (x_at_y(cote_dos, yc) + d, yc)
        dos.lines += [(line((xa, yc - w / 2), pt), "plein"), (line((xb, yc + w / 2), pt), "plein")]
        dos.notch((xa, yc - w / 2)); dos.notch((xb, yc + w / 2))
        dos.texts.append((pt[0] + 2.8, yc + 0.3, "pince de côté", 6.5, 0))
    # 2 crans = dos
    v = np.array(B_cw) - np.array(B_ch); v /= np.linalg.norm(v)
    dos.notch(np.array(B_ch) + v * 0.0); dos.notch(np.array(B_ch) + v * 1.2)
    dos.notch(BF)
    dos.notch((x_at_y(entrej_dos, 58), 58))
    dos.notch((x_at_y(cote_dos, 58), 58))
    dos.notch((x_at_y(cote_dos, 30), 30))
    dos.notch((x_at_y(cote_dos, 18), 18))
    dos.lines.append((np.array([(19.5 - 6, 58), (19.5 + 6, 58)]), "pointille"))
    dos.texts.append((19.5, 57.2, "ligne de genou", 6, 0))
    dos.lines.append((np.array([(-1.5, 29.0), (40.5, 29.0)]), "pointille"))
    dos.texts.append((8, 28.3, "ligne d'enfourchure", 6, 0))
    for xp in (4.5, 22.0):
        dos.lines.append((line((xp, sur_taille(xp)), (xp, sur_taille(xp) + 1.6)), "plein"))
    dos.texts.append((4.5, sur_taille(4.5) + 2.6, "passant", 5.5, 0))
    dos.texts.append((22.0, sur_taille(22.0) + 2.6, "passant", 5.5, 0))
    pieces.append(dos)
    infos["dos"] = dict(cote=cote_dos, entrej=entrej_dos, fourche=fourche_dos,
                        ourlet=ourlet_dos, taille=length(taille_dos) - 4.0,
                        cb=length(line(B_ch, B_cw)))

    # ======================= 3. CEINTURE =======================
    taille_totale = 2 * infos["devant"]["taille"] + 2 * infos["dos"]["taille"]
    ext = 3.5
    L_wb = round(taille_totale + ext, 1)
    H2 = 2 * WB_H
    wb = Piece(3, "CEINTURE", "Couper 1 – tissu + 1 entoilage (moitié)", [
        (line((0, 0), (L_wb, 0)), SA), (line((L_wb, 0), (L_wb, H2)), SA),
        (line((L_wb, H2), (0, H2)), SA), (line((0, H2), (0, 0)), SA),
    ], grain=((L_wb * 0.30, H2 * 0.72), (L_wb * 0.70, H2 * 0.72)), label_at=(L_wb * 0.5, 3.0),
        grain_horiz=True)
    wb.lines.append((np.array([(0, WB_H), (L_wb, WB_H)]), "tirets"))
    wb.texts.append((L_wb * 0.86, WB_H - 0.5, "pliure", 6, 0))
    d, g = infos["devant"]["taille"], infos["dos"]["taille"]
    marks = [(ext, "MD"), (ext + d, "côté"), (ext + d + g, "MDos"), (ext + d + 2 * g, "côté"),
             (ext + 2 * d + 2 * g, "MD")]
    for x, t in marks:
        wb.notch((x, 0)); wb.notch((x, H2))
        wb.texts.append((x, H2 - 0.8, t, 6, 0))
    wb.texts.append((ext / 2, WB_H + 1.6, "sous-patte", 5.5, 0))
    wb.texts.append((ext / 2 + L_wb - ext, WB_H + 1.6, "boutonnière", 5.5, 0))
    pieces.append(wb)
    infos["ceinture"] = L_wb

    # ======================= 4. GARNITURE DE POCHE =======================
    g_bas = 24.0
    cote_g = sub_y(cote_dev, 0.0, g_bas)
    gar = Piece(4, "GARNITURE DE POCHE", "Couper 2 (1 paire) – tissu", [
        (line((14, 0), S_w), SA),
        (cote_g, SA),
        (line((x_at_y(cote_dev, g_bas), g_bas), (14, g_bas)), SA),
        (line((14, g_bas), (14, 0)), SA),
    ], grain=((10.5, 6), (10.5, 20)), label_at=(7.5, 14))
    gar.lines.append((poche_dev, "tirets"))
    gar.texts.append((5.8, 5.5, "ouverture", 6, -64))
    gar.notch((x_at_y(cote_dev, P2y), P2y))
    pieces.append(gar)

    # ======================= 5. FOND DE POCHE =======================
    fdp_bas = 32.0
    cote_f = sub_y(cote_dev, 0.0, 27.0)
    bas_f = bezier((x_at_y(cote_dev, 27.0), 27.0), (2, fdp_bas + 1), (12, fdp_bas + 1), (17, fdp_bas - 3), n=24)
    fdp = Piece(5, "FOND DE POCHE", "Couper 4 (2 paires) – toile à poche / doublure", [
        (line((17, 0), S_w), SA),
        (cote_f, SA),
        (bas_f, SA),
        (line((17, fdp_bas - 3), (17, 0)), SA),
    ], grain=((13.5, 8), (13.5, 24)), label_at=(8.0, 20))
    fdp.lines.append((poche_dev, "tirets"))
    fdp.texts.append((6.6, 3.6, "fond avant : couper ici", 5.5, -64))
    fdp.notch((x_at_y(cote_dev, P2y), P2y))
    pieces.append(fdp)

    # ======================= 6. PAREMENTURE DE BRAGUETTE =======================
    par = Piece(6, "PAREMENTURE DE BRAGUETTE", "Couper 1 tissu + 1 entoilage", [
        (line((0, 0), (4.5, 0)), SA),
        (line((4.5, 0), (4.5, 17)), SA),
        (bezier((4.5, 17), (4.5, 21), (0, 21), (0, 21), n=16), SA),
        (line((0, 21), (0, 0)), SA),
    ], grain=((2.2, 3), (2.2, 15)), label_at=(2.2, 9), )
    pieces.append(par)

    # ======================= 7. SOUS-PATTE =======================
    sp = Piece(7, "SOUS-PATTE", "Couper 1 – tissu", [
        (line((0, 0), (12, 0)), SA), (line((12, 0), (12, 20)), SA),
        (bezier((12, 20), (12, 22), (0, 22), (0, 20), n=16), SA), (line((0, 20), (0, 0)), SA),
    ], grain=((9.0, 3), (9.0, 17)), label_at=(4.5, 10))
    sp.lines.append((np.array([(6, 0), (6, 21.5)]), "tirets"))
    sp.texts.append((6.6, 18.5, "pliure", 6, 90))
    pieces.append(sp)

    # ======================= 8. PASSANTS =======================
    pas = Piece(8, "PASSANTS (bande)", "Couper 1 – tissu (→ 6 × 8 cm)", [
        (line((0, 0), (48, 0)), 0), (line((48, 0), (48, 2)), 0),
        (line((48, 2), (0, 2)), 0), (line((0, 2), (0, 0)), 0),
    ], grain=((30, 2.6), (44, 2.6)), label_at=(14, 1.6), grain_horiz=True)
    for k in range(1, 6):
        pas.lines.append((np.array([(8 * k, 0), (8 * k, 2)]), "tirets"))
    pieces.append(pas)

    return pieces, infos


# ---------------------------------------------------------------------------
# Disposition (1:1) sur une laize de traceur de 91,4 cm
# ---------------------------------------------------------------------------
LAYOUT_W = 91.0


def disposer(pieces):
    p = {pc.num: pc for pc in pieces}
    pos = {}
    m = 0.8

    def place(num, x, y):
        bx0, by0, bx1, by1 = p[num].bbox()
        pos[num] = (x - bx0, y - by0)
        return x + (bx1 - bx0), y + (by1 - by0)

    x1, y1 = place(1, m, m)
    x2, y2 = place(2, x1 + 0.6, m)
    yb = max(y1, y2) + 0.8
    _, y3 = place(3, m, yb)
    yc = y3 + 0.8
    xa, ya = place(5, m, yc)
    xb, yb2 = place(4, xa + 1.5, yc)
    xc, yc2 = place(6, xb + 1.5, yc)
    xd, yd2 = place(7, xc + 1.5, yc)
    # passants sous la garniture, carré test à côté
    _, yp = place(8, xa + 1.5, yb2 + 1.0)
    test = (78.5, 146.0)  # entièrement dans la page F5
    total_h = max(ya, yb2, yc2, yd2, yp, test[1] + 12) + m
    return pos, test, total_h


# ---------------------------------------------------------------------------
# Dessin
# ---------------------------------------------------------------------------
class Mapper:
    """Convertit des cm (repère y vers le bas) en points PDF."""

    def __init__(self, page_h_pt, ox_cm, oy_cm, scale=1.0, left_pt=0, top_pt=0):
        self.h, self.ox, self.oy, self.s = page_h_pt, ox_cm, oy_cm, scale
        self.left, self.top = left_pt, top_pt

    def __call__(self, x, y):
        return (self.left + (x - self.ox) * CM * self.s,
                self.h - self.top - (y - self.oy) * CM * self.s)


def poly_path(c, M, pts, close=True):
    path = c.beginPath()
    X, Y = M(*pts[0])
    path.moveTo(X, Y)
    for q in pts[1:]:
        path.lineTo(*M(*q))
    if close:
        path.close()
    return path


def dessiner_piece(c, M, pc, dx, dy, s=1.0, detail=True):
    T = lambda pts: np.asarray(pts, float) + (dx, dy)
    # ligne de coupe
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(1.1 if s == 1 else 0.6)
    c.setDash()
    c.setFillColorRGB(0.97, 0.97, 0.93)
    c.drawPath(poly_path(c, M, T(pc.cut)), stroke=1, fill=1)
    # ligne de couture
    c.setLineWidth(0.5 if s == 1 else 0.3)
    c.setStrokeColorRGB(0.45, 0.45, 0.45)
    c.setDash(4, 2)
    c.drawPath(poly_path(c, M, T(pc.net)), stroke=1, fill=0)
    c.setDash()
    # repères intérieurs
    for pts, style in pc.lines:
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(0.6 if s == 1 else 0.3)
        if style == "tirets":
            c.setDash(5, 3)
        elif style == "pointille":
            c.setDash(1, 2)
        c.drawPath(poly_path(c, M, T(pts), close=False), stroke=1, fill=0)
        c.setDash()
    # crans (sur la ligne de coupe, vers l'intérieur)
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(1.0 if s == 1 else 0.5)
    ext = pc.cut_poly.exterior
    for n in pc.notches:
        q = ext.interpolate(ext.project(Point(n)))
        q = np.array([q.x, q.y])
        v = n - q
        nv = np.linalg.norm(v)
        if nv < 1e-6:
            continue
        a = q + v / nv * 0.0
        b = q + v / nv * min(0.7, nv)
        c.line(*M(*(a + (dx, dy))), *M(*(b + (dx, dy))))
    # flèches
    for a, b in pc.arrows:
        fleche(c, M, np.array(a) + (dx, dy), np.array(b) + (dx, dy), s, double=False)
    # droit fil
    g0, g1 = np.array(pc.grain[0]) + (dx, dy), np.array(pc.grain[1]) + (dx, dy)
    c.setLineWidth(0.8 if s == 1 else 0.4)
    fleche(c, M, g0, g1, s, double=True)
    if detail:
        mid = (g0 + g1) / 2
        X, Y = M(*mid)
        c.saveState()
        c.translate(X, Y)
        if not pc.grain_horiz:
            c.rotate(90)
        c.setFont("DV", 7 * s if s < 1 else 7)
        c.drawCentredString(0, 3, "DROIT FIL")
        c.restoreState()
    # textes
    c.setFillColorRGB(0, 0, 0)
    for x, y, t, size, ang in pc.texts:
        if not detail:
            continue
        X, Y = M(x + dx, y + dy)
        c.saveState()
        c.translate(X, Y)
        c.rotate(ang)
        c.setFont("DV", size)
        c.drawCentredString(0, 0, t)
        c.restoreState()
    # étiquette
    lx, ly = pc.label_at[0] + dx, pc.label_at[1] + dy
    X, Y = M(lx, ly)
    if s == 1:
        big = 15 if getattr(pc, "grand", pc.num <= 3) else 9
        c.setFont("DVB", big)
        c.drawCentredString(X, Y, f"{pc.num}  {pc.nom}")
        c.setFont("DV", big * 0.6)
        c.drawCentredString(X, Y - big * 1.1, "Taille L")
        c.drawCentredString(X, Y - big * 1.9, pc.coupe)
        if getattr(pc, "grand", pc.num <= 3):
            c.drawCentredString(X, Y - big * 2.7, getattr(pc, "marges", "Marges incluses : 1 cm (ourlet 4 cm)"))
    else:
        c.setFont("DVB", 6)
        c.drawCentredString(X, Y, f"{pc.num}")


def fleche(c, M, a, b, s, double=True):
    X0, Y0 = M(*a)
    X1, Y1 = M(*b)
    c.line(X0, Y0, X1, Y1)
    ang = math.atan2(Y1 - Y0, X1 - X0)
    h = 6 if s == 1 else 3

    def tete(X, Y, ang):
        for d in (2.6, -2.6):
            c.line(X, Y, X - h * math.cos(ang + d / 6), Y - h * math.sin(ang + d / 6))

    tete(X1, Y1, ang)
    if double:
        tete(X0, Y0, ang + math.pi)


def dessiner_disposition(c, M, pieces, pos, test, s=1.0, detail=True):
    for pc in pieces:
        dessiner_piece(c, M, pc, *pos[pc.num], s=s, detail=detail)
    # carré de contrôle 10 × 10 cm
    x, y = test
    c.setLineWidth(1)
    c.setStrokeColorRGB(0, 0, 0)
    c.setDash()
    c.drawPath(poly_path(c, M, [(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10)]), stroke=1, fill=0)
    if detail:
        X, Y = M(x + 5, y + 5)
        c.setFont("DVB", 9)
        c.drawCentredString(X, Y + 4, "CARRÉ TEST")
        c.setFont("DV", 8)
        c.drawCentredString(X, Y - 8, "10 cm × 10 cm")


# ---------------------------------------------------------------------------
# Notice (pages A4)
# ---------------------------------------------------------------------------
W, H = A4


def titre(c, txt, y=H - 2.2 * CM):
    c.setFillColorRGB(0.26, 0.29, 0.15)
    c.rect(0, y - 0.5 * CM, W, 1.6 * CM, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("DVB", 16)
    c.drawString(1.5 * CM, y, txt)
    c.setFillColorRGB(0, 0, 0)


def paragraphe(c, x, y, texte, size=9.5, largeur=17.5 * CM, interligne=1.38, font="DV"):
    c.setFont(font, size)
    for para in texte.split("\n"):
        mots = para.split(" ")
        ligne = ""
        for m in mots:
            essai = (ligne + " " + m).strip()
            if pdfmetrics.stringWidth(essai, font, size) > largeur:
                c.drawString(x, y, ligne)
                y -= size * interligne
                ligne = m
            else:
                ligne = essai
        c.drawString(x, y, ligne)
        y -= size * interligne
    return y


def croquis(c, x0, y0, s):
    """Dessin technique simplifié (vue de face), origine en haut à gauche, s = pt par unité."""
    def P(x, y):
        return x0 + x * s, y0 - y * s

    def chemin(pts, close=False):
        path = c.beginPath()
        path.moveTo(*P(*pts[0]))
        for q in pts[1:]:
            path.lineTo(*P(*q))
        if close:
            path.close()
        return path

    c.setStrokeColorRGB(0.1, 0.1, 0.1)
    c.setFillColorRGB(0.49, 0.50, 0.30)
    c.setLineWidth(1)
    # ceinture
    c.drawPath(chemin([(-21, 0), (21, 0), (21, 4), (-21, 4)], True), stroke=1, fill=1)
    # jambes (forme tonneau)
    for sgn in (-1, 1):
        ext = spline([(21, 4), (23, 20), (26, 40), (28.5, 62), (27, 88), (21, 110)], n=12)
        inn = spline([(1.5, 34), (4.5, 60), (5.5, 88), (4, 110)], n=12)
        pts = [(0, 4), (21, 4)] + [tuple(p) for p in ext[1:]] + [tuple(p) for p in inn[::-1]] + [(0, 30)]
        pts = [(sgn * x, y) for x, y in pts]
        c.drawPath(chemin(pts, True), stroke=1, fill=1)
    c.setLineWidth(0.6)
    c.setStrokeColorRGB(0.12, 0.13, 0.06)
    for sgn in (-1, 1):
        S = lambda pts: [(sgn * x, y) for x, y in pts]
        # plis
        c.drawPath(chemin(S([(11, 4), (11.6, 16)])), stroke=1)
        c.drawPath(chemin(S([(7.5, 4), (7.8, 13)])), stroke=1)
        # poche en biais
        c.drawPath(chemin(S([(16.5, 4), (19.5, 12), (22.5, 21)])), stroke=1)
        # pinces de côté (genou / mollet)
        c.drawPath(chemin(S([(28.4, 60), (21, 63)])), stroke=1)
        c.drawPath(chemin(S([(27.4, 85), (21, 87.5)])), stroke=1)
        # drapé genou
        c.drawPath(chemin(S([(6.5, 58), (12, 60.5), (17, 58.5)])), stroke=1)
        # passants
        c.drawPath(chemin(S([(12.5, -0.6), (13.7, -0.6), (13.7, 5.5), (12.5, 5.5)]), True), stroke=1, fill=0)
    # braguette
    c.setDash(2, 1.5)
    c.drawPath(chemin([(0, 4), (-3.5, 4), (-3.5, 18), (0, 22)]), stroke=1)
    c.setDash()
    c.drawPath(chemin([(0, 4), (0, 30)]), stroke=1)
    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.circle(*P(1.5, 2), 1.6 * s, stroke=0, fill=1)


def notice(c, pieces, infos, pos, test, total_h, n_cols, n_rows, test_ref):
    dev, dos = infos["devant"], infos["dos"]
    cote_dev = length(sub_y(dev["cote"], 18, 110))
    cote_dos = length(sub_y(dos["cote"], 18, 110))
    ej_dev, ej_dos = length(dev["entrej"]), length(dos["entrej"])
    darts = 2 * 3.0
    tour_hanche = 2 * (28.5 + 29.5)
    genou = ((x_at_y(dev["entrej"], 58) - x_at_y(dev["cote"], 58))
                 + (x_at_y(dos["entrej"], 58) - x_at_y(dos["cote"], 58)))
    bas = length(dev["ourlet"]) + length(dos["ourlet"])
    long_finie = 110 - darts + WB_H

    # ---- Page 1 : présentation ----
    titre(c, "Pantalon large « tonneau » à plis — patron taille L")
    croquis(c, 4.6 * CM, H - 4.6 * CM, 0.069 * CM * 1.18)
    c.setFont("DV", 8)
    c.drawCentredString(4.6 * CM, H - 4.6 * CM - 115 * 0.069 * CM * 1.18 - 0.5 * CM, "Dessin technique – vue de face")
    x = 9.6 * CM
    y = H - 4.2 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Description du modèle")
    y = paragraphe(c, x, y - 0.55 * CM,
                   "Pantalon taille mi-haute, jambes très larges en forme de tonneau (ballon) qui "
                   "s'élargissent jusqu'au genou puis se resserrent vers le bas. Deux plis couchés "
                   "sur chaque devant, poches côté en biais, braguette à glissière, ceinture droite "
                   "de 4 cm boutonnée, 6 passants. Le volume arrondi de la jambe est créé par deux "
                   "pinces horizontales sur la couture de côté (genou et mollet).",
                   size=9, largeur=10 * CM)
    y -= 0.35 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Mesures du corps – taille L")
    y -= 0.55 * CM
    c.setFont("DV", 8.5)
    for k, v in MESURES.items():
        c.drawString(x, y, k)
        c.drawRightString(x + 10 * CM, y, f"{v} cm")
        y -= 0.45 * CM
    y -= 0.3 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Mesures du vêtement fini")
    y -= 0.55 * CM
    c.setFont("DV", 8.5)
    finies = [
        ("Tour de taille (ceinture fermée)", f"{infos['ceinture'] - 3.5:.0f} cm"),
        ("Tour de hanches", f"{tour_hanche:.0f} cm (aisance {tour_hanche - 106:.0f} cm)"),
        ("Tour de jambe au genou", f"≈ {genou:.0f} cm"),
        ("Tour de bas de jambe", f"≈ {bas:.0f} cm"),
        ("Longueur côté (ceinture comprise)", f"{long_finie:.0f} cm"),
        ("Longueur d'entrejambe", f"≈ {ej_dev:.0f} cm"),
    ]
    for k, v in finies:
        c.drawString(x, y, k)
        c.drawRightString(x + 10 * CM, y, v)
        y -= 0.45 * CM
    y -= 0.3 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Fournitures")
    y = paragraphe(c, x, y - 0.55 * CM,
                   "• 2,60 m de sergé de coton, gabardine ou toile de laine, en 140/150 cm de large "
                   "(tissu à tenue moyenne pour garder le volume)\n"
                   "• 0,40 m de toile à poche ou de doublure coton\n"
                   "• 0,30 m d'entoilage thermocollant moyen\n"
                   "• 1 fermeture à glissière métal de 18 cm\n"
                   "• 1 bouton de 20 mm (+ 1 crochet plat facultatif)\n"
                   "• Fil assorti", size=8.5, largeur=10 * CM, interligne=1.4)

    y = 4.4 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, "Avant d'imprimer")
    paragraphe(c, 1.5 * CM, y - 0.55 * CM,
               "Imprimez à 100 % (« taille réelle », jamais « ajuster à la page »). "
               f"Le carré test de 10 × 10 cm se trouve sur la page de patron {test_ref} : mesurez-le avant "
               "d'imprimer tout le reste. S'il ne fait pas exactement 10 cm, corrigez les réglages d'impression.",
               size=8.5, largeur=18 * CM)
    c.showPage()

    # ---- Page 2 : pièces + plan de coupe ----
    titre(c, "Liste des pièces et plan de coupe")
    lst = [(pc.num, pc.nom, pc.coupe) for pc in pieces]
    y = H - 4.0 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, "Pièces du patron")
    y -= 0.6 * CM
    c.setFont("DV", 9)
    for n, nom, cp in lst:
        c.drawString(1.7 * CM, y, f"{n}.  {nom}")
        c.drawString(8.8 * CM, y, cp)
        y -= 0.48 * CM
    y -= 0.2 * CM
    y = paragraphe(c, 1.5 * CM, y,
                   "Marges de couture comprises : 1 cm partout, 4 cm d'ourlet en bas de jambe. "
                   "Trait plein épais = ligne de coupe ; tirets gris = ligne de piqûre. "
                   "Un cran sur la fourche = devant, deux crans = dos. Reportez les plis, pinces, "
                   "repères de passants et l'arrêt de glissière avec une craie ou des crans de 5 mm.",
                   size=8.5)
    y -= 0.3 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, "Plan de coupe – tissu 140 cm plié en deux, endroit contre endroit")
    # schéma : laize pliée 70 cm (horizontal = longueur du tissu)
    s = 0.068 * CM
    top = y - 0.8 * CM
    lisieres_h = 70 * s
    long_tissu = 260
    x0 = 1.5 * CM
    c.setLineWidth(0.8)
    c.setFillColorRGB(0.9, 0.91, 0.84)
    c.rect(x0, top - lisieres_h, long_tissu * s, lisieres_h, stroke=1, fill=1)
    c.setFont("DV", 7)
    c.setFillColorRGB(0, 0, 0)
    c.drawString(x0, top + 3, "lisières")
    c.drawString(x0, top - lisieres_h - 9, "pliure du tissu")
    c.drawRightString(x0 + long_tissu * s, top + 3, f"{long_tissu / 100:.2f} m")

    def dessiner_rot(pc, ox, oy):
        """Pièce couchée (longueur du patron dans le sens de la longueur du tissu)."""
        pts = pc.cut[:, ::-1]  # rotation 90° : x<-y
        mn = pts.min(axis=0)
        pts = pts - mn
        path = c.beginPath()
        path.moveTo(x0 + (ox + pts[0][0]) * s, top - (oy + pts[0][1]) * s)
        for q in pts[1:]:
            path.lineTo(x0 + (ox + q[0]) * s, top - (oy + q[1]) * s)
        path.close()
        c.setFillColorRGB(1, 1, 1)
        c.drawPath(path, stroke=1, fill=1)
        cx = ox + pts[:, 0].max() / 2
        cy = oy + pts[:, 1].max() / 2
        c.setFillColorRGB(0, 0, 0)
        c.setFont("DVB", 8)
        c.drawCentredString(x0 + cx * s, top - cy * s - 3, str(pc.num))
        return pts.max(axis=0)

    p = {pc.num: pc for pc in pieces}
    w1 = dessiner_rot(p[1], 1, 70 - (p[1].bbox()[2] - p[1].bbox()[0]) - 0.5)
    w2 = dessiner_rot(p[2], 1 + w1[0] + 1, 70 - (p[2].bbox()[2] - p[2].bbox()[0]) - 0.5)
    # ceinture le long des lisières au-dessus du devant
    def rect_piece(num, ox, oy, w, h):
        c.setFillColorRGB(1, 1, 1)
        c.rect(x0 + ox * s, top - (oy + h) * s, w * s, h * s, stroke=1, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("DVB", 7)
        c.drawCentredString(x0 + (ox + w / 2) * s, top - (oy + h / 2) * s - 2.5, str(num))
    bx = p[3].bbox()
    rect_piece(3, 1, 0.5, bx[2] - bx[0], bx[3] - bx[1])
    used = 1 + (bx[2] - bx[0]) + 1
    for num in (4, 6, 7):
        b = p[num].bbox()
        wpc, hpc = b[3] - b[1], b[2] - b[0]
        rect_piece(num, used, 0.5, wpc, hpc)
        used += wpc + 1
    b = p[8].bbox()
    rect_piece(8, used, 0.5, b[2] - b[0], b[3] - b[1])
    y = top - lisieres_h - 1.2 * CM
    y = paragraphe(c, 1.5 * CM, y,
                   "Placez les pièces 1 et 2 avec la flèche de droit fil parallèle aux lisières "
                   "(schéma à titre indicatif, à vérifier avec votre tissu). Les pièces 3, 4, 6, 7 et 8 "
                   "se placent dans la bande restante le long des lisières, en simple épaisseur si "
                   "nécessaire. Coupez la ceinture (3) en un seul morceau, droit fil dans la longueur.\n"
                   "Fond de poche (5) : 4 fois dans la toile à poche (2 paires). Sur 2 d'entre eux "
                   "(fonds avant), recoupez en suivant la ligne en tirets de l'ouverture de poche.\n"
                   "Entoilage : la moitié de la ceinture (côté endroit visible) et la parementure de braguette.",
                   size=8.5)
    y -= 0.4 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, "Assembler le patron imprimé en A4")
    y = paragraphe(c, 1.5 * CM, y - 0.55 * CM,
                   f"Le patron 1:1 tient sur {n_cols} colonnes × {n_rows} lignes de pages A4 "
                   f"({n_cols * n_rows} pages, à partir de la page 6). Chaque page porte sa référence "
                   "(lettre = ligne, chiffre = colonne). Coupez la marge droite et la marge basse "
                   "de chaque feuille le long du cadre gris, puis posez les pages bord à bord dans "
                   "l'ordre (A1 en haut à gauche) et scotchez. Les repères de bord doivent se "
                   "rejoindre. Vous pouvez aussi faire imprimer le fichier « traceur » en une seule "
                   f"feuille ({LAYOUT_W:.0f} × {total_h:.0f} cm) dans une imprimerie (laize 91,4 cm).",
                   size=8.5)
    c.showPage()

    # ---- Pages 3-4 : montage ----
    etapes = [
        ("1. Préparation",
         "Reportez tous les repères. Thermocollez la moitié de la ceinture et la parementure de braguette. "
         "Surfilez (surjeteuse ou zigzag) les côtés, entrejambes, fourches, bas de jambe, garnitures et "
         "parementure de braguette."),
        ("2. Pinces de côté (effet tonneau)",
         "Sur chaque devant et chaque dos, pliez les 2 pinces horizontales endroit contre endroit, crans "
         "l'un sur l'autre, et piquez de la couture de côté vers la pointe. Nouez les fils, repassez les "
         "pinces vers le bas sur une jeannette ou un coussin de tailleur pour garder l'arrondi."),
        ("3. Pinces de taille du dos",
         "Piquez les 2 pinces de chaque dos, repassez-les vers le milieu dos."),
        ("4. Poches côté en biais",
         "Posez un fond de poche avant (recoupé) sur l'ouverture du devant, endroit contre endroit, piquez "
         "à 1 cm. Dégarnissez, crantez, retournez, repassez en faisant rouler la couture vers l'intérieur, "
         "surpiquez à 0,7 cm. Posez la garniture (4) sur un fond de poche entier, envers sur endroit, et "
         "piquez son bord intérieur. Superposez les deux fonds, piquez le tour du sac à 1 cm, surfilez. "
         "Alignez l'ouverture sur les repères (cran à 18 cm sous la taille), bâtissez le haut à la taille "
         "et le bord sur la couture de côté."),
        ("5. Plis du devant",
         "Pliez chaque pli en amenant le premier trait sur le second (flèche), plis couchés vers le milieu "
         "devant. Bâtissez à 0,5 cm du bord de taille. Ne repassez pas les plis sur toute la longueur : "
         "ils doivent s'ouvrir souplement."),
        ("6. Braguette à glissière",
         "Piquez la fourche devant (milieu devant) du cran d'arrêt de glissière jusqu'à 3 cm de "
         "l'entrejambe. Montez la fermeture : parementure (6) côté gauche porté, sous-patte (7) pliée "
         "en deux côté droit. Surpiquez la braguette sur l'endroit en suivant la ligne en tirets du devant."),
        ("7. Fourche dos",
         "Assemblez les deux dos par la fourche (milieu dos), 2 crans sur 2 crans. Piquez deux fois dans "
         "la partie courbe pour la renforcer, surfilez ensemble."),
        ("8. Coutures de côté",
         "Assemblez devants et dos par les côtés, endroit contre endroit, en faisant correspondre les crans "
         "de hanche, de genou et les pinces de côté. Ouvrez au fer."),
        ("9. Entrejambes",
         "Piquez l'entrejambe d'un bas de jambe à l'autre en passant par l'enfourchure (crans de genou "
         "face à face). Terminez la fourche devant si besoin. Ouvrez au fer, puis essayez le pantalon."),
        ("10. Passants",
         "Pliez la bande (8) en quatre dans la longueur (largeur finie 1 cm), surpiquez les deux bords, "
         "coupez 6 passants de 8 cm. Bâtissez-les à la taille sur les repères : 2 sur le pli 1 des devants, "
         "4 sur le dos."),
        ("11. Ceinture",
         "Posez la moitié entoilée de la ceinture sur la taille, endroit contre endroit, en faisant "
         "correspondre les repères MD, côté et milieu dos (le prolongement de 3,5 cm du côté de la "
         "sous-patte). Piquez à 1 cm. Repliez la ceinture endroit contre endroit, piquez les extrémités, "
         "dégarnissez, retournez. Rabattez la parementure de ceinture à l'intérieur et fixez-la en "
         "piquant dans le sillon. Rabattez le haut des passants et piquez-les."),
        ("12. Boutonnière et bouton",
         "Faites une boutonnière horizontale de 2,2 cm à 1,5 cm du bord de ceinture côté dessus, cousez le "
         "bouton sur le prolongement (ajoutez un crochet plat si vous le souhaitez)."),
        ("13. Ourlets",
         "Essayez avec les chaussures prévues. Repliez 1 cm puis 3 cm (ou surfilez et repliez 4 cm), "
         "épinglez, cousez au point invisible ou piquez à la machine à 3,5 cm."),
        ("14. Finition",
         "Repassez à la pattemouille en gardant le volume arrondi des jambes : ne marquez pas de pli de "
         "repassage devant."),
    ]
    titre(c, "Ordre de montage")
    y = H - 4.0 * CM
    for t, txt in etapes:
        if y < 3.5 * CM:
            c.showPage()
            titre(c, "Ordre de montage (suite)")
            y = H - 4.0 * CM
        c.setFont("DVB", 10)
        c.drawString(1.5 * CM, y, t)
        y = paragraphe(c, 1.5 * CM, y - 0.5 * CM, txt, size=9) - 0.35 * CM
    y -= 0.2 * CM
    c.setFont("DVB", 10)
    c.drawString(1.5 * CM, y, "Conseils")
    paragraphe(c, 1.5 * CM, y - 0.5 * CM,
               "• Faites d'abord une toile (version d'essai dans un tissu bon marché) pour vérifier la "
               "taille, la hauteur de montant et la longueur.\n"
               "• Longueur : le patron est prévu pour une stature d'environ 168 cm avec ballerines, bas qui "
               "touche le sol. Pour ajuster, allongez ou raccourcissez de la même valeur devant et dos entre "
               "le genou et la pince basse.\n"
               "• Plus le tissu est ferme, plus l'effet tonneau sera marqué.",
               size=9)
    c.showPage()


# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------
def main():
    pieces, infos = construire()
    pos, test, total_h = disposer(pieces)

    # Vérifications d'assemblage
    dev, dos = infos["devant"], infos["dos"]
    print("Entrejambe devant / dos :", round(length(dev["entrej"]), 2), round(length(dos["entrej"]), 2))
    print("Côté devant / dos (18→110) :", round(length(sub_y(dev["cote"], 18, 110)), 2),
          round(length(sub_y(dos["cote"], 18, 110)), 2))
    print("Taille net devant / dos (sans plis/pinces) :", round(dev["taille"], 2), round(dos["taille"], 2))
    print("Ceinture :", infos["ceinture"])
    for pc in pieces:
        b = pc.bbox()
        print(f"  {pc.num} {pc.nom}: {b[2] - b[0]:.1f} × {b[3] - b[1]:.1f} cm")
    print("Disposition :", LAYOUT_W, "×", round(total_h, 1), "cm")

    # ---- PDF A4 : notice + pages de patron ----
    tile_w, tile_h = 19.0, 27.7
    marge = 1.0
    n_cols = math.ceil(LAYOUT_W / tile_w)
    n_rows = math.ceil(total_h / tile_h)
    out_a4 = os.path.join(ICI, "patron_pantalon_tonneau_L_A4.pdf")
    c = rl_canvas.Canvas(out_a4, pagesize=A4)
    c.setTitle("Patron pantalon tonneau à plis – taille L")
    c.setAuthor("Patron généré avec Claude Code")
    test_ref = f"{chr(65 + int((test[1] + 5) // tile_h))}{int((test[0] + 5) // tile_w) + 1}"
    notice(c, pieces, infos, pos, test, total_h, n_cols, n_rows, test_ref)
    # le carré test de la notice (page 1) est dessiné ici pour rester simple :
    # il est aussi présent sur le patron lui-même (page de patron contenant le carré).

    # page d'assemblage : vue réduite + grille
    titre(c, "Vue d'ensemble du patron et assemblage des pages")
    s = min((W - 3 * CM) / (LAYOUT_W * CM), (H - 6 * CM) / (total_h * CM))
    M = Mapper(H, 0, 0, s, left_pt=1.5 * CM, top_pt=3.6 * CM)
    dessiner_disposition(c, M, pieces, pos, test, s=s, detail=False)
    c.setStrokeColorRGB(0.6, 0.2, 0.2)
    c.setLineWidth(0.5)
    c.setDash()
    for r in range(n_rows):
        for k in range(n_cols):
            X0, Y0 = M(k * tile_w, r * tile_h)
            c.rect(X0, Y0 - tile_h * CM * s, tile_w * CM * s, tile_h * CM * s, stroke=1, fill=0)
            c.setFillColorRGB(0.6, 0.2, 0.2)
            c.setFont("DVB", 7)
            c.drawString(X0 + 2, Y0 - 9, f"{chr(65 + r)}{k + 1}")
    c.setFillColorRGB(0, 0, 0)
    for pc in pieces:
        bx = pc.bbox()
        dx, dy = pos[pc.num]
        X, Y = M((bx[0] + bx[2]) / 2 + dx, (bx[1] + bx[3]) / 2 + dy)
        if pc.num in (1, 2, 3, 5):
            c.setFont("DV", 6)
            c.drawCentredString(X, Y - 9, pc.nom.split(" (")[0].lower())
    c.showPage()

    for r in range(n_rows):
        for k in range(n_cols):
            ox, oy = k * tile_w, r * tile_h
            M = Mapper(H, ox, oy, 1.0, left_pt=marge * CM, top_pt=marge * CM)
            c.saveState()
            clip = c.beginPath()
            clip.rect(marge * CM, H - marge * CM - tile_h * CM, tile_w * CM, tile_h * CM)
            c.clipPath(clip, stroke=0, fill=0)
            dessiner_disposition(c, M, pieces, pos, test)
            c.restoreState()
            # cadre et repères
            c.setStrokeColorRGB(0.55, 0.55, 0.55)
            c.setLineWidth(0.4)
            c.setDash(3, 3)
            c.rect(marge * CM, H - marge * CM - tile_h * CM, tile_w * CM, tile_h * CM, stroke=1, fill=0)
            c.setDash()
            ref = f"{chr(65 + r)}{k + 1}"
            c.setFillColorRGB(0.35, 0.35, 0.35)
            c.setFont("DVB", 9)
            c.drawString(marge * CM, H - 0.7 * CM, f"Page {ref}")
            c.setFont("DV", 7)
            c.drawRightString(W - marge * CM, H - 0.7 * CM, "Pantalon tonneau à plis – taille L – échelle 1:1")
            voisins = []
            if k + 1 < n_cols:
                voisins.append(f"→ {chr(65 + r)}{k + 2} à droite")
            if r + 1 < n_rows:
                voisins.append(f"↓ {chr(66 + r)}{k + 1} en dessous")
            c.drawString(marge * CM, 0.45 * CM, "   ".join(voisins))
            # repères de raccord (losanges) au milieu de chaque bord
            c.setFillColorRGB(0.55, 0.55, 0.55)
            mx, my = marge * CM + tile_w * CM / 2, H - marge * CM - tile_h * CM / 2
            for X, Y in [(mx, H - marge * CM), (mx, H - marge * CM - tile_h * CM),
                         (marge * CM, my), (marge * CM + tile_w * CM, my)]:
                p = c.beginPath()
                p.moveTo(X, Y + 5); p.lineTo(X + 5, Y); p.lineTo(X, Y - 5); p.lineTo(X - 5, Y); p.close()
                c.drawPath(p, stroke=0, fill=1)
            c.setFillColorRGB(0, 0, 0)
            c.showPage()
    c.save()
    print("A4 :", out_a4, "pages de patron :", n_cols * n_rows)

    # ---- PDF traceur ----
    out_pl = os.path.join(ICI, "patron_pantalon_tonneau_L_traceur.pdf")
    PW, PH = LAYOUT_W * CM, total_h * CM
    c = rl_canvas.Canvas(out_pl, pagesize=(PW, PH))
    c.setTitle("Patron pantalon tonneau à plis – taille L – traceur 1:1")
    M = Mapper(PH, 0, 0, 1.0)
    dessiner_disposition(c, M, pieces, pos, test)
    c.showPage()
    c.save()
    print("Traceur :", out_pl)
    return out_a4, out_pl


if __name__ == "__main__":
    main()
