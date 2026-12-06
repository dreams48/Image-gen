#!/usr/bin/env python3
"""Patron de la combinaison de travail en denim (« boilersuit »), taille L.

Génère :
  - patron_combinaison_denim_L_A4.pdf       notice + patron 1:1 en pages A4 à assembler
  - patron_combinaison_denim_L_traceur.pdf  patron 1:1 sur une seule feuille (laize 91,4 cm)

Cotes en centimètres, repère de tracé : x vers la droite, y vers le bas.
Réutilise les outils de dessin du patron de pantalon (../patron-pantalon-L/generer_patron.py).
"""
import math
import os
import sys

import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as rl_canvas
from shapely.geometry import Polygon, box

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "patron-pantalon-L"))
from generer_patron import (CM, SA, Mapper, Piece, bezier, dessiner_piece, length,  # noqa: E402
                            line, paragraphe, poly_path, spline, sub_y, titre, x_at_y)

HEM = 3.0
MARGES = "Marges incluses : 1 cm (ourlet 3 cm)"
MESURES = [
    ("Tour de poitrine", "104 cm"),
    ("Tour de taille", "86 cm"),
    ("Tour de bassin", "108 cm"),
    ("Tour d'encolure", "39 cm"),
    ("Longueur taille dos (nuque → taille)", "42 cm"),
    ("Longueur de bras (épaule → poignet)", "60 cm"),
    ("Hauteur de montant (assis)", "28 cm"),
    ("Stature de référence", "168 cm"),
]


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------
def plier(pc, nom="PLIURE DU TISSU"):
    """Supprime la marge le long de x = 0 (pièce coupée au pli) et ajoute le repère de pliure."""
    clip = pc.cut_poly.intersection(box(0, -1000, 1000, 1000))
    pc.cut = np.array(clip.exterior.coords)
    pc.cut_poly = Polygon(pc.cut)
    ys = pc.net[:, 1]
    y0, y1 = ys.min(), ys.max()
    a, b = y0 + (y1 - y0) * 0.15, y0 + (y1 - y0) * 0.85
    pc.lines.append((np.array([(0, a), (1.6, a), (1.6, b), (0, b)]), "plein"))
    pc.arrows += [((1.6, a), (0.15, a)), ((1.6, b), (0.15, b))]
    pc.texts.append((2.4, (a + b) / 2, nom, 6.5, 90))
    pc.pli = True


def point_a_longueur(pts, L):
    """Point situé à la longueur L le long d'une courbe."""
    d = 0.0
    for p, q in zip(pts[:-1], pts[1:]):
        s = float(np.hypot(*(q - p)))
        if d + s >= L:
            return p + (q - p) * (L - d) / s
        d += s
    return pts[-1]


def rectangle_net(w, h, allow_top=SA):
    return [(line((0, 0), (w, 0)), allow_top), (line((w, 0), (w, h)), SA),
            (line((w, h), (0, h)), SA), (line((0, h), (0, 0)), SA)]


def boutonnieres_verticales(pc, x, ys, longueur=1.9):
    for y in ys:
        pc.lines.append((np.array([(x, y - 0.3), (x, y - 0.3 + longueur)]), "plein"))
        pc.lines.append((np.array([(x - 0.35, y - 0.3), (x + 0.35, y - 0.3)]), "plein"))


# ---------------------------------------------------------------------------
# Pièces
# ---------------------------------------------------------------------------
def construire():
    P, info = [], {}

    # ---------------- buste : encolures, épaules tombantes, emmanchures ----------------
    HPS = (7.5, 0.0)
    enc_dos = bezier((0, 2.2), (4, 2.2), (7, 1.2), HPS, n=30)          # milieu dos → épaule
    enc_dev = bezier(HPS, (7.5, 5.0), (4.5, 8.0), (0, 8.0), n=30)      # épaule → milieu devant
    SPd, SPv = (26.5, 4.0), (26.5, 4.5)                                 # points d'épaule dos / devant
    emm_dos = bezier(SPd, (26.1, 16), (27.3, 25.5), (31, 26), n=50)
    emm_dev = bezier(SPv, (25.6, 16), (26.8, 25.6), (31, 26), n=50)
    cote = line((31, 26), (30, 45), 6)
    Y_EMP = 10.0                                                        # couture d'empiècement dos

    # 1. DEVANT BUSTE (parementure à l'enforme : croisure 2 cm + parementure 6 cm)
    x_fold = -2.0
    neck_pts = [p for p in enc_dev if p[0] <= 4.0 + 1e-9]               # de x = 4 au milieu devant
    y4 = x_at_y_sorted(enc_dev, 4.0)
    mir = np.array([(-4.0 - x, y) for x, y in [(4.0, y4)] + [tuple(p) for p in neck_pts if p[0] < 4.0]])
    taille_dev = bezier((30, 45), (20, 45.6), (8, 46), (0, 46), n=24)
    dev = Piece(1, "DEVANT BUSTE", "Couper 2 (1 paire)", [
        (line(HPS, SPv), SA),
        (emm_dev, SA),
        (cote, SA),
        (taille_dev, SA),
        (line((0, 46), (-8, 46)), SA),
        (line((-8, 46), (-8, y4)), SA),
        (mir, SA),
        (line((-4, 8), (0, 8)), SA),
        (enc_dev[::-1], SA),
    ], grain=((15, 12), (15, 40)), label_at=(15, 30))
    dev.lines.append((np.array([(x_fold, 8), (x_fold, 46)]), "tirets"))
    dev.texts.append((x_fold - 0.6, 30, "pliure parementure", 6, 90))
    dev.lines.append((np.array([(0, 8), (0, 46)]), "pointille"))
    dev.texts.append((0.7, 33, "milieu devant", 6, 90))
    BTN_BUSTE = [14, 21, 28, 35, 42]
    boutonnieres_verticales(dev, 0, BTN_BUSTE)
    dev.texts.append((-1.0, 12.5, "boutons / boutonnières", 5.5, 90))
    dev.lines.append((np.array([(6, 19), (19, 19), (19, 34), (6, 34), (6, 19)]), "tirets"))
    dev.texts.append((12.5, 20.2, "poche poitrine", 6, 0))
    dev.texts.append((12.5, 21.2, "(devant gauche porté)", 5.5, 0))
    dev.notch((0, 8)); dev.notch((0, 46)); dev.notch((x_fold, 8)); dev.notch((x_fold, 46))
    dev.grand, dev.marges = True, MARGES
    P.append(dev)

    # 2. EMPIÈCEMENT DOS (au pli)
    emm_dos_haut = sub_y(emm_dos, SPd[1], Y_EMP)
    x_emp = x_at_y(emm_dos, Y_EMP)
    emp = Piece(2, "EMPIÈCEMENT DOS", "Couper 2 au pli (dessus + dessous)", [
        (enc_dos, SA),
        (line(HPS, SPd), SA),
        (emm_dos_haut, SA),
        (line((x_emp, Y_EMP), (0, Y_EMP)), SA),
        (line((0, Y_EMP), (0, 2.2)), SA),
    ], grain=((19, 4.2), (19, 8.6)), label_at=(14, 6.6))
    plier(emp, "PLIURE")
    emp.texts = [t for t in emp.texts if t[2] != "PLIURE"] + [(2.4, 6.2, "PLI", 6.5, 90)]
    emp.marges = MARGES
    P.append(emp)

    # 3. DOS BUSTE (au pli)
    emm_dos_bas = sub_y(emm_dos, Y_EMP, 26)
    dos = Piece(3, "DOS BUSTE", "Couper 1 au pli", [
        (line((0, Y_EMP), (x_emp, Y_EMP)), SA),
        (emm_dos_bas, SA),
        (cote, SA),
        (line((30, 45), (0, 45)), SA),
        (line((0, 45), (0, Y_EMP)), SA),
    ], grain=((20, 16), (20, 40)), label_at=(15, 27))
    plier(dos, "PLIURE – MILIEU DOS")
    dos.grand, dos.marges = True, MARGES
    P.append(dos)

    # crans d'emmanchure (1 cran devant, 2 crans dos) mesurés depuis le dessous de bras
    L_dev, L_dos = length(emm_dev), length(emm_dos)
    cr_dev = point_a_longueur(emm_dev[::-1], 12.0)
    cr_dos = [point_a_longueur(emm_dos[::-1], 13.0), point_a_longueur(emm_dos[::-1], 14.5)]
    dev.notch(cr_dev)
    for q in cr_dos:
        (dos if q[1] >= Y_EMP else emp).notch(q)
    dev.notch((31, 26)); dos.notch((31, 26))

    # 4. MANCHE (tête plate pour épaule tombante)
    h = 11.0

    def tete(w):
        return bezier((0, 0), (0.45 * w, 0), (0.55 * w, h), (w, h), n=60)

    def resoudre(cible):
        lo, hi = 5.0, 40.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if length(tete(mid)) < cible:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    wF, wB = resoudre(L_dev + 0.4), resoudre(L_dos + 0.4)
    L_MANCHE = 51.0
    tete_dev = tete(wF)
    tete_dos = np.column_stack([-tete(wB)[:, 0], tete(wB)[:, 1]])
    man = Piece(4, "MANCHE", "Couper 2 (1 paire)", [
        (tete_dev, SA),
        (line((wF, h), (15, L_MANCHE)), SA),
        (line((15, L_MANCHE), (-15, L_MANCHE)), SA),
        (line((-15, L_MANCHE), (-wB, h)), SA),
        (tete_dos[::-1], SA),
    ], grain=((0, 14), (0, 44)), label_at=(4, 24))
    man.notch((0, 0))
    man.notch(point_a_longueur(tete_dev[::-1], 12.0))
    tdr = tete_dos[::-1]
    man.notch(point_a_longueur(tdr, 13.0)); man.notch(point_a_longueur(tdr, 14.5))
    man.notch((x_at_y(line((wF, h), (15, L_MANCHE), 20), 32), 32))
    man.notch((x_at_y(line((-wB, h), (-15, L_MANCHE), 20), 32), 32))
    man.lines.append((np.array([(-7.5, L_MANCHE), (-7.5, L_MANCHE - 10)]), "plein"))
    man.texts.append((-8.2, L_MANCHE - 5, "fente 10 cm", 6, 90))
    for xa, xb in [(-12.5, -10.5), (3.0, 5.0)]:
        man.lines += [(line((xa, L_MANCHE), (xa, L_MANCHE - 4)), "plein"),
                      (line((xb, L_MANCHE), (xb, L_MANCHE - 4)), "plein")]
        if xb < -7.5:   # flèche toujours dirigée vers la fente
            man.arrows.append(((xa + 0.2, L_MANCHE - 2), (xb - 0.2, L_MANCHE - 2)))
        else:
            man.arrows.append(((xb - 0.2, L_MANCHE - 2), (xa + 0.2, L_MANCHE - 2)))
        man.notch((xa, L_MANCHE)); man.notch((xb, L_MANCHE))
    man.texts.append((-4, L_MANCHE - 5.2, "plis 2 cm vers la fente", 6, 0))
    man.texts.append((wF * 0.55, 3.2, "devant", 6, 0))
    man.texts.append((-wB * 0.55, 3.2, "dos", 6, 0))
    man.grand, man.marges = True, MARGES
    P.append(man)

    # 5. POIGNET
    poi = Piece(5, "POIGNET", "Couper 2 + 2 entoilages (moitié)", rectangle_net(26, 12),
                grain=((7, 9.2), (19, 9.2)), label_at=(13, 3.8), grain_horiz=True)
    poi.lines.append((np.array([(0, 6), (26, 6)]), "tirets"))
    poi.texts.append((22.5, 5.5, "pliure", 6, 0))
    poi.lines.append((np.array([(1.3, 3), (3.3, 3)]), "plein"))
    poi.texts.append((2.3, 4.2, "boutonnière", 5, 0))
    poi.lines += [(np.array([(23.6, 2.6), (24.4, 3.4)]), "plein"), (np.array([(23.6, 3.4), (24.4, 2.6)]), "plein")]
    P.append(poi)

    # 6. PIED DE COL (au pli)
    N_dos, N_dev = length(enc_dos), length(enc_dev)
    demi_enc = N_dos + N_dev
    xF = demi_enc + 2.0
    bas_pc = bezier((0, 3.2), (xF * 0.55, 3.2), (xF * 0.85, 2.9), (xF, 1.7), n=30)
    bout_pc = bezier((xF, 1.7), (xF + 1.0, 0.9), (xF + 0.6, -0.8), (xF - 1.0, -1.0), n=14)
    haut_pc = bezier((xF - 1.0, -1.0), (xF * 0.75, -0.5), (xF * 0.4, 0.0), (0, 0), n=30)
    pdc = Piece(6, "PIED DE COL", "Couper 2 au pli + 1 entoilage", [
        (line((0, 0), (0, 3.2)), SA), (bas_pc, SA), (bout_pc, SA), (haut_pc, SA),
    ], grain=((3.5, 2.5), (8.5, 2.5)), label_at=(13.5, 0.3), grain_horiz=True)
    plier(pdc, "PLI")
    pdc.texts = [t for t in pdc.texts if t[2] != "PLI"]
    pdc.notch(point_a_longueur(bas_pc, N_dos))
    pdc.notch(point_a_longueur(bas_pc, demi_enc))
    pdc.texts.append((point_a_longueur(bas_pc, N_dos)[0], 2.4, "épaule", 5, 0))
    pdc.texts.append((point_a_longueur(bas_pc, demi_enc)[0] - 1.0, 1.4, "MD", 5, 0))
    pdc.lines.append((np.array([(xF - 1.8, 0.3), (xF - 1.8, 1.7)]), "plein"))
    P.append(pdc)

    # 7. COL (au pli)
    L_col = length(sub_curve_x(haut_pc[::-1], demi_enc))
    bas_col = bezier((0, 7), (L_col * 0.5, 7), (L_col * 0.82, 6.8), (L_col, 6.0), n=30)
    pointe = (L_col + 2.3, -0.5)
    haut_col = bezier(pointe, (L_col * 0.75, 0.3), (L_col * 0.4, 0), (0, 0), n=30)
    col = Piece(7, "COL", "Couper 2 au pli + 1 entoilage", [
        (line((0, 0), (0, 7)), SA), (bas_col, SA), (line((L_col, 6.0), pointe), SA), (haut_col, SA),
    ], grain=((6, 4.6), (14, 4.6)), label_at=(11, 2.8), grain_horiz=True)
    plier(col, "PLI")
    col.texts = [t for t in col.texts if t[2] != "PLI"]
    col.notch(point_a_longueur(bas_col, N_dos))
    P.append(col)

    # ---------------- pantalon à entrejambe bas ----------------
    # 8. DEVANT PANTALON (parementure d'ouverture à l'enforme)
    fourche_dev = bezier((30, 27), (30, 34), (31.5, 37), (36, 37), n=30)
    entrej_dev = spline([(36, 37), (33.2, 50), (31, 62), (29.6, 82), (28.5, 103)])
    cote_dev = spline([(0, 0), (0, 15), (0.5, 30), (2.0, 45), (5, 62), (6.2, 82), (7.5, 103)])
    pdev = Piece(8, "DEVANT PANTALON", "Couper 2 (1 paire)", [
        (line((0, 0), (38, 0), 4), SA),
        (line((38, 0), (38, 20)), SA),
        (line((38, 20), (32, 22.5)), SA),
        (line((32, 22.5), (30, 23.5)), SA),
        (line((30, 23.5), (30, 27)), SA),
        (fourche_dev, SA),
        (entrej_dev, SA),
        (line((28.5, 103), (7.5, 103), 8), HEM),
        (cote_dev[::-1], SA),
    ], grain=((18, 42), (18, 96)), label_at=(17.5, 52))
    pdev.lines.append((np.array([(32, 0), (32, 22.5)]), "tirets"))
    pdev.texts.append((32.6, 12, "pliure parementure", 6, 90))
    pdev.lines.append((np.array([(30, 0), (30, 23.5)]), "pointille"))
    pdev.texts.append((29.3, 12, "milieu devant", 6, 90))
    BTN_PANT = [4, 11, 18]
    boutonnieres_verticales(pdev, 30, BTN_PANT)
    pdev.lines.append((np.vstack([line((32, 20.5), (32, 21.5), 2),
                                 bezier((32, 21.5), (32, 23.5), (30, 23.5), (30, 23.5), n=10)]), "tirets"))
    pdev.texts.append((27.0, 22.6, "arrêt ouverture", 6, 0))
    pdev.lines.append((np.array([(5, 7), (25, 7), (25, 33), (5, 33), (5, 7)]), "tirets"))
    pdev.texts.append((15, 8.4, "emplacement poche devant", 6, 0))
    pdev.lines.append((np.array([(-0.5, 37), (36, 37)]), "pointille"))
    pdev.texts.append((10, 36.3, "enfourchure (entrejambe bas)", 6, 0))
    pdev.lines.append((np.array([(12, 62), (24, 62)]), "pointille"))
    pdev.texts.append((18, 61.3, "ligne de genou", 6, 0))
    pdev.lines.append((np.array([(8, 95), (29, 95)]), "pointille"))
    pdev.texts.append((18, 94.3, "repli du revers (2 × 4 cm)", 6, 0))
    for q in [(0, 20), (x_at_y(cote_dev, 62), 62), (x_at_y(entrej_dev, 62), 62), (30, 23.5), (36, 37), (30, 0),
              (32, 0)]:
        pdev.notch(q)
    pdev.grand, pdev.marges = True, MARGES
    P.append(pdev)

    # 9. DOS PANTALON
    fourche_dos = bezier((32, 20), (32.8, 30), (35, 38), (43, 38), n=30)
    entrej_dos = spline([(43, 38), (39.5, 50), (36, 62), (34.6, 82), (33.5, 103)])
    cote_dos = spline([(0, -0.5), (0, 15), (0.6, 30), (2.5, 45), (6, 62), (7.2, 82), (8.5, 103)])
    taille_dos = line((0, -0.5), (29.9, -3.0), 8)
    pdos = Piece(9, "DOS PANTALON", "Couper 2 (1 paire)", [
        (taille_dos, SA),
        (line((29.9, -3.0), (32, 20)), SA),
        (fourche_dos, SA),
        (entrej_dos, SA),
        (line((33.5, 103), (8.5, 103), 8), HEM),
        (cote_dos[::-1], SA),
    ], grain=((21, 42), (21, 96)), label_at=(21, 52))
    pdos.lines.append((np.array([(9, 6), (25, 4.7), (25, 19.7), (17, 21.7), (9, 21), (9, 6)]), "tirets"))
    pdos.texts.append((17, 8, "emplacement poche arrière", 6, 0))
    pdos.lines.append((np.array([(-0.5, 38), (43, 38)]), "pointille"))
    pdos.lines.append((np.array([(14, 62), (28, 62)]), "pointille"))
    pdos.texts.append((21, 61.3, "ligne de genou", 6, 0))
    pdos.lines.append((np.array([(9, 95), (33, 95)]), "pointille"))
    v = np.array([29.9, -3.0]) - np.array([32, 20]); v /= np.linalg.norm(v)
    for q in [(0, 20), (x_at_y(cote_dos, 62), 62), (x_at_y(entrej_dos, 62), 62), (43, 38),
              np.array([32, 20]), np.array([32, 20]) + v * 1.2]:
        pdos.notch(q)
    pdos.grand, pdos.marges = True, MARGES
    P.append(pdos)

    # ---------------- poches plaquées (rempli du haut 3 cm) ----------------
    pp = Piece(10, "POCHE POITRINE", "Couper 1", rectangle_net(13, 15, 3.0),
               grain=((10.5, 4), (10.5, 12)), label_at=(5.5, 8))
    pp.lines.append((np.array([(0, 1.5), (13, 1.5)]), "pointille"))
    P.append(pp)
    pd = Piece(11, "POCHE DEVANT", "Couper 2", rectangle_net(20, 26, 3.0),
               grain=((16, 5), (16, 22)), label_at=(8.5, 13))
    pd.lines.append((np.array([(0, 1.5), (20, 1.5)]), "pointille"))
    P.append(pd)
    pa = Piece(12, "POCHE ARRIÈRE", "Couper 2", [
        (line((0, 0), (16, 0)), 3.0), (line((16, 0), (16, 15)), SA), (line((16, 15), (8, 17)), SA),
        (line((8, 17), (0, 15)), SA), (line((0, 15), (0, 0)), SA),
    ], grain=((13, 4), (13, 13)), label_at=(6.5, 9))
    pa.lines.append((np.array([(0, 1.5), (16, 1.5)]), "pointille"))
    P.append(pa)

    # ---------------- contrôles ----------------
    info.update(
        epaule=(length(line(HPS, SPv)), length(line(HPS, SPd))),
        emmanchure=(L_dev, L_dos), tete=(length(tete_dev), length(tete_dos)),
        taille_buste=(length(taille_dev), 30.0), taille_pant=(30.0, length(taille_dos)),
        entrej=(length(entrej_dev), length(entrej_dos)),
        cote_pant=(length(cote_dev), length(cote_dos)),
        encolure=2 * demi_enc, pied_col_haut=2 * length(sub_curve_x(haut_pc[::-1], demi_enc)),
        col_bas=2 * length(bas_col), wF=wF, wB=wB,
        btn=(BTN_BUSTE, BTN_PANT))
    return P, info


def x_at_y_sorted(curve, x):
    """y d'une courbe pour une abscisse x donnée."""
    for a, b in zip(curve[:-1], curve[1:]):
        if (a[0] - x) * (b[0] - x) <= 0 and a[0] != b[0]:
            t = (x - a[0]) / (b[0] - a[0])
            return a[1] + t * (b[1] - a[1])
    raise ValueError(x)


def sub_curve_x(curve, x_max):
    out = [p for p in curve if p[0] <= x_max]
    return np.array(out)


# ---------------------------------------------------------------------------
# Disposition 1:1 (laize traceur 91,4 cm)
# ---------------------------------------------------------------------------
LAYOUT_W = 91.0


def disposer(P):
    p = {pc.num: pc for pc in P}
    pos, m, g = {}, 0.8, 0.8

    def place(num, x, y):
        bx0, by0, bx1, by1 = p[num].bbox()
        pos[num] = (x - bx0, y - by0)
        return x + (bx1 - bx0), y + (by1 - by0)

    def dims(num):
        b = p[num].bbox()
        return b[2] - b[0], b[3] - b[1]

    x, y_a = place(8, m, m)
    _, y_b = place(9, x + g, m)
    y = max(y_a, y_b) + g
    x, y_c = place(1, m, y)
    x2, y_d = place(4, x + g, y)
    y = max(y_c, y_d) + g
    x, y_e = place(3, m, y)
    x_col = x + g
    _, y_f = place(2, m, y_e + g)
    # colonne de droite : col, pied de col, poignets
    yy = y
    for num in (7, 6, 5):
        _, yy = place(num, x_col, yy)
        yy += g
    # poches
    yp = max(y_f, yy) + g
    xx = m
    for num in (11, 12, 10):
        xx, yq = place(num, xx, yp)
        xx += g
    total_h = max(yq, yp + dims(11)[1]) + m
    test = trouver_carre(P, pos, total_h)
    return pos, test, total_h


def trouver_carre(P, pos, total_h, tw=19.0, th=27.7):
    """Place le carré test de 10 cm dans une seule page A4, sans toucher de pièce."""
    from shapely import affinity
    formes = [affinity.translate(pc.cut_poly, *pos[pc.num]).buffer(0.5) for pc in P]
    for r in range(int(total_h // th), -1, -1):
        for k in range(int(LAYOUT_W // tw) - 1, -1, -1):
            for dx in (1.0, 4.5, 8.0):
                for dy in (1.0, 8.8, 16.7):
                    x, y = k * tw + dx, r * th + dy
                    if y + 10 > total_h or x + 10 > LAYOUT_W:
                        continue
                    if not any(f.intersects(box(x, y, x + 10, y + 10)) for f in formes):
                        return (x, y)
    raise RuntimeError("pas de place pour le carré test")


# ---------------------------------------------------------------------------
# Dessin technique
# ---------------------------------------------------------------------------
def croquis(c, x0, y0, s):
    def Pt(x, y):
        return x0 + x * s, y0 - y * s

    def chemin(pts, close=False):
        path = c.beginPath()
        path.moveTo(*Pt(*pts[0]))
        for q in pts[1:]:
            path.lineTo(*Pt(*q))
        if close:
            path.close()
        return path

    def mir(pts):
        return [(-x, y) for x, y in pts]

    BLEU = (0.27, 0.36, 0.50)
    CLAIR = (0.42, 0.52, 0.64)
    c.setStrokeColorRGB(0.08, 0.1, 0.15)
    c.setLineWidth(0.9)
    # manches
    for sg in (1, -1):
        manche = [(26, 4), (33, 9), (38, 50), (37.5, 54), (29.5, 54), (28, 24)]
        pts = manche if sg == 1 else mir(manche)
        c.setFillColorRGB(*BLEU)
        c.drawPath(chemin(pts, True), stroke=1, fill=1)
        rev = [(29.4, 50), (38, 49), (38.6, 55), (29.6, 55.5)]
        c.setFillColorRGB(*CLAIR)
        c.drawPath(chemin(rev if sg == 1 else mir(rev), True), stroke=1, fill=1)
    # jambes
    for sg in (1, -1):
        jambe = [(0, 46), (29, 46), (30.5, 60), (29.5, 85), (27, 110), (25.5, 138), (8, 138), (6.5, 110),
                 (3.5, 88), (0, 82)]
        c.setFillColorRGB(*BLEU)
        c.drawPath(chemin(jambe if sg == 1 else mir(jambe), True), stroke=1, fill=1)
        rev = [(7.6, 132), (26, 132), (26.3, 139), (7.4, 139)]
        c.setFillColorRGB(*CLAIR)
        c.drawPath(chemin(rev if sg == 1 else mir(rev), True), stroke=1, fill=1)
    # buste
    buste = [(-7, 0), (7, 0), (26, 4), (28, 24), (29, 46), (-29, 46), (-28, 24), (-26, 4)]
    c.setFillColorRGB(*BLEU)
    c.drawPath(chemin(buste, True), stroke=1, fill=1)
    # col
    c.setFillColorRGB(*CLAIR)
    for pts in ([(-7, 0), (-1.5, 9.5), (-8.5, 7.5)], [(7, 0), (1.5, 9.5), (8.5, 7.5)]):
        c.drawPath(chemin(pts, True), stroke=1, fill=1)
    c.setLineWidth(0.5)
    c.setDash(1.5, 1.2)
    c.setStrokeColorRGB(0.85, 0.72, 0.45)
    # surpiqûres : patte, taille, poches
    c.drawPath(chemin([(-1.8, 9.5), (-1.8, 68)]), stroke=1)
    c.drawPath(chemin([(-29, 44.8), (29, 44.8)]), stroke=1)
    for pts in ([(8, 18), (20, 18), (20, 32), (8, 32), (8, 18)],
                [(6, 52), (25, 52), (25.5, 78), (6.5, 78), (6, 52)],
                mir([(6, 52), (25, 52), (25.5, 78), (6.5, 78), (6, 52)])):
        c.drawPath(chemin(pts), stroke=1)
    c.setDash()
    c.setStrokeColorRGB(0.08, 0.1, 0.15)
    c.drawPath(chemin([(0, 9.5), (0, 68)]), stroke=1)
    c.drawPath(chemin([(-29, 46), (29, 46)]), stroke=1)
    c.drawPath(chemin([(-26, 4), (-7, 2)]), stroke=1)
    for pts in ([(8, 18), (20, 18), (20, 32), (8, 32), (8, 18)],
                [(6, 52), (25, 52), (25.5, 78), (6.5, 78), (6, 52)],
                mir([(6, 52), (25, 52), (25.5, 78), (6.5, 78), (6, 52)])):
        c.drawPath(chemin(pts), stroke=1)
    c.setFillColorRGB(0.78, 0.78, 0.8)
    for yb in (14, 21, 28, 35, 42, 49.5, 56.5, 63.5):
        c.circle(*Pt(0, yb), 0.9 * s, stroke=1, fill=1)


# ---------------------------------------------------------------------------
# Notice
# ---------------------------------------------------------------------------
W, H = A4


def plan_de_coupe(P, laize_pliee=70.0):
    """Placement simplifié (rectangles englobants) en colonnes sur tissu plié."""
    items = []
    for pc in P:
        bx = pc.bbox()
        w, h = bx[2] - bx[0], bx[3] - bx[1]
        if pc.grain_horiz:            # droit fil horizontal → la longueur de la pièce suit le tissu
            longueur, travers = w, h
        else:
            longueur, travers = h, w
        items.append(dict(pc=pc, L=longueur, T=travers, pli=getattr(pc, "pli", False)))
    items.sort(key=lambda d: (-d["L"] * d["T"]))
    cols = []                          # chaque colonne : x0, L, haut (lisières), bas (pliure)
    x = 0.0
    for it in items:
        ok = False
        for col in cols:
            if it["L"] <= col["L"] + 0.01 and col["haut"] + col["bas"] + it["T"] + 0.5 <= laize_pliee:
                if it["pli"] and col["pli"]:
                    continue
                ok = True
                break
        if not ok:
            col = dict(x0=x, L=it["L"], haut=0.0, bas=0.0, pli=False, items=[])
            cols.append(col)
            x += it["L"] + 0.8
        if it["pli"]:
            it["y"] = laize_pliee - col["bas"] - it["T"]
            col["bas"] += it["T"] + 0.5
            col["pli"] = True
        else:
            it["y"] = col["haut"]
            col["haut"] += it["T"] + 0.5
        it["x"] = col["x0"]
        col["items"].append(it)
    return items, x


def notice(c, P, info, pos, test, total_h, n_cols, n_rows, test_ref, vides):
    # ---- page 1 ----
    titre(c, "Combinaison de travail en denim — patron taille L")
    s = 0.073 * CM
    croquis(c, 4.6 * CM, H - 4.0 * CM, s)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("DV", 8)
    c.drawCentredString(4.6 * CM, H - 4.0 * CM - 141 * s - 0.6 * CM, "Dessin technique – vue de face")
    x, y = 9.6 * CM, H - 4.0 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Description du modèle")
    y = paragraphe(c, x, y - 0.55 * CM,
                   "Combinaison ample en denim. Haut type chemise : col chemise sur pied de col, "
                   "épaules tombantes, empiècement dos, manches longues à poignets boutonnés "
                   "(portées retroussées). Boutonnage devant continu de l'encolure jusque sous la "
                   "taille, couture de taille droite. Pantalon à entrejambe bas (8 cm plus bas "
                   "qu'un pantalon classique), jambes droites légèrement fuselées, bas retroussés. "
                   "Une poche poitrine plaquée, deux grandes poches plaquées devant, deux poches "
                   "plaquées dos.", size=9, largeur=10 * CM)
    y -= 0.3 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Mesures du corps – taille L")
    y -= 0.55 * CM
    c.setFont("DV", 8.5)
    for k, v in MESURES:
        c.drawString(x, y, k); c.drawRightString(x + 10 * CM, y, v); y -= 0.42 * CM
    y -= 0.25 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Mesures du vêtement fini")
    y -= 0.55 * CM
    c.setFont("DV", 8.5)
    finies = [
        ("Tour de poitrine", "124 cm (aisance 20 cm)"),
        ("Tour à la couture de taille", f"{2 * (info['taille_buste'][0] + 30):.0f} cm"),
        ("Tour de hanches", "≈ 124 cm"),
        ("Hauteur de montant", "37 cm (entrejambe bas)"),
        ("Longueur d'entrejambe (déroulé)", f"≈ {info['entrej'][0]:.0f} cm"),
        ("Longueur totale épaule → bas déroulé", "148 cm"),
        ("Longueur totale, bas retroussés", "≈ 140 cm"),
        ("Longueur de manche (épaule tombée)", "57 cm poignet compris"),
    ]
    for k, v in finies:
        c.drawString(x, y, k); c.drawRightString(x + 10 * CM, y, v); y -= 0.42 * CM
    y -= 0.25 * CM
    c.setFont("DVB", 11)
    c.drawString(x, y, "Fournitures")
    paragraphe(c, x, y - 0.55 * CM,
               "• Denim 10 à 12 oz, en 140/150 cm de large : voir le métrage page 2\n"
               "• 0,50 m d'entoilage thermocollant moyen\n"
               "• 11 boutons jean de 17 mm (5 buste, 1 pied de col, 3 ouverture, 2 poignets)\n"
               "• Fil assorti + fil à surpiqûre jean (moutarde ou bleu)\n"
               "• Aiguilles jean 100/16\n"
               "• Facultatif : 0,85 m d'élastique de 2 cm et 1 m de biais pour une coulisse à la taille",
               size=8.5, largeur=10 * CM, interligne=1.4)
    yb = 3.6 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, yb, "Avant d'imprimer")
    paragraphe(c, 1.5 * CM, yb - 0.55 * CM,
               "Imprimez à 100 % (« taille réelle », jamais « ajuster à la page »). Le carré test de 10 × 10 cm "
               f"se trouve sur la page de patron {test_ref} : mesurez-le avant d'imprimer le reste.",
               size=8.5, largeur=18 * CM)
    c.showPage()

    # ---- page 2 : pièces + plan de coupe ----
    titre(c, "Liste des pièces et plan de coupe")
    y = H - 4.0 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, "Pièces du patron")
    y -= 0.55 * CM
    c.setFont("DV", 8.8)
    for pc in P:
        c.drawString(1.7 * CM, y, f"{pc.num}.  {pc.nom}")
        c.drawString(8.8 * CM, y, pc.coupe)
        y -= 0.44 * CM
    y = paragraphe(c, 1.5 * CM, y - 0.15 * CM,
                   "Marges comprises : 1 cm partout, 3 cm en bas de jambe et en haut des poches. Pièces "
                   "« au pli » : posez le bord marqué PLIURE sur la pliure du tissu, sans marge. "
                   "Un cran = devant, deux crans = dos. Trait plein = coupe, tirets gris = piqûre.",
                   size=8.5)
    items, L_tot = plan_de_coupe(P)
    metrage = math.ceil((L_tot + 15) / 10) / 10
    y -= 0.25 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, f"Plan de coupe – denim 140/150 cm plié en deux : {metrage:.2f} m".replace(".", ","))
    sc = min(18 * CM / L_tot, 0.075 * CM)
    top = y - 0.8 * CM
    x0 = 1.5 * CM
    c.setLineWidth(0.6)
    c.setFillColorRGB(0.85, 0.88, 0.93)
    c.rect(x0, top - 70 * sc, L_tot * sc, 70 * sc, stroke=1, fill=1)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("DV", 7)
    c.drawString(x0, top + 3, "lisières")
    c.drawString(x0, top - 70 * sc - 9, "pliure du tissu")
    for it in items:
        pc = it["pc"]
        pts = pc.cut.copy()
        if not pc.grain_horiz:
            pts = pts[:, ::-1]            # longueur de la pièce le long du tissu
        pts = pts - pts.min(axis=0)
        if it["pli"]:
            # le bord au pli (x = 0 du patron) doit toucher la pliure (bas du schéma)
            pts[:, 1] = pts[:, 1].max() - pts[:, 1]
        path = c.beginPath()
        path.moveTo(x0 + (it["x"] + pts[0][0]) * sc, top - (it["y"] + pts[0][1]) * sc)
        for q in pts[1:]:
            path.lineTo(x0 + (it["x"] + q[0]) * sc, top - (it["y"] + q[1]) * sc)
        path.close()
        c.setFillColorRGB(1, 1, 1)
        c.drawPath(path, stroke=1, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("DVB", 6.5)
        c.drawCentredString(x0 + (it["x"] + it["L"] / 2) * sc, top - (it["y"] + it["T"] / 2) * sc - 2, str(pc.num))
    y = top - 70 * sc - 1.0 * CM
    y = paragraphe(c, 1.5 * CM, y,
                   "Lavez et séchez le denim avant de couper (il rétrécit souvent de 3 à 5 %). Placement "
                   "indicatif : droit fil parallèle aux lisières, pièces « au pli » contre la pliure. "
                   "Toutes les pièces sont coupées en double épaisseur (une paire) sauf mention contraire : "
                   "le dos buste, l'empiècement, le col et le pied de col sont coupés au pli. Recoupez "
                   "l'empiècement, le col et le pied de col une 2e fois. Poche poitrine : 1 seule (simple épaisseur).\n"
                   "Entoilage : bande de 6 cm sur les parementures devant (buste et pantalon), 1 col, 1 pied de col, "
                   "la moitié de chaque poignet.", size=8.5)
    y -= 0.3 * CM
    c.setFont("DVB", 11)
    c.drawString(1.5 * CM, y, "Assembler le patron imprimé en A4")
    paragraphe(c, 1.5 * CM, y - 0.55 * CM,
               f"Le patron 1:1 tient sur une grille de {n_cols} colonnes × {n_rows} lignes de pages A4, "
               f"à partir de la page 6. Les {len(vides)} cases sans pièce ne sont pas imprimées "
               f"({', '.join(vides)}) : laissez simplement leur place vide. Il reste "
               f"{n_cols * n_rows - len(vides)} pages. Chaque page porte sa référence (lettre = ligne, chiffre = colonne). "
               "Coupez la marge droite et la marge basse de chaque feuille le long du cadre gris, posez les "
               "pages bord à bord (A1 en haut à gauche) et scotchez. Plus simple : faites imprimer le fichier "
               f"« traceur » ({LAYOUT_W:.0f} × {total_h:.0f} cm) dans une imprimerie (laize 91,4 cm).",
               size=8.5)
    c.showPage()

    # ---- pages 3-4 : montage ----
    etapes = [
        ("1. Préparation",
         "Reportez les repères (crans, plis, emplacements de poches, boutonnières). Thermocollez les "
         "parementures devant (buste et pantalon), un col, un pied de col et la moitié de chaque poignet. "
         "Surfilez les côtés, entrejambes, fourches et bas de jambes. Piquez avec une aiguille jean et "
         "faites les surpiqûres au fil à surpiqûre, point de 3,5 mm."),
        ("2. Poches plaquées",
         "Repliez le haut de chaque poche 1 cm puis 2 cm, surpiquez. Repassez les autres marges sur l'envers. "
         "Posez la poche poitrine sur le devant buste gauche porté, les grandes poches sur les devants "
         "pantalon et les poches arrière sur les dos pantalon, sur les emplacements. Double surpiqûre "
         "(0,2 et 0,8 cm), petits triangles d'arrêt aux coins du haut."),
        ("3. Empiècement dos",
         "Placez le dos buste entre les deux empiècements (endroit de l'empiècement extérieur contre "
         "l'endroit du dos, empiècement intérieur sur l'envers). Piquez, rabattez, surpiquez."),
        ("4. Épaules",
         "Assemblez les devants à l'empiècement extérieur seul, puis rabattez l'empiècement intérieur en "
         "rentrant ses marges et surpiquez (ou méthode « burrito »)."),
        ("5. Parementures et col",
         "Repliez les parementures devant sur l'envers le long de la pliure et bâtissez-les à l'encolure. "
         "Piquez les deux cols endroit contre endroit (sauf le bas), dégarnissez, retournez, surpiquez à "
         "0,6 cm. Prenez le col entre les deux pieds de col (crans MD et épaule alignés), piquez, retournez. "
         "Montez le pied de col entoilé sur l'encolure, rabattez l'autre et surpiquez tout le tour."),
        ("6. Manches",
         "Faites la fente de manche (10 cm) avec une patte continue (bande de biais de 3 × 22 cm dans le "
         "denim). Montez les manches à plat sur les emmanchures, 1 cran devant, 2 crans dos, sommet sur "
         "la couture d'épaule. Couture rabattue ou surfilage + surpiqûre côté buste."),
        ("7. Côtés du buste et dessous de manches",
         "Fermez d'une seule couture, du poignet à la taille, en faisant correspondre le dessous de bras."),
        ("8. Pantalon",
         "Assemblez les côtés (devant / dos), puis les entrejambes de chaque jambe. Glissez une jambe dans "
         "l'autre, endroit contre endroit, et piquez la fourche en continu du milieu dos à la taille jusqu'au "
         "cran « arrêt ouverture » du devant. Piquez deux fois la partie courbe, surfilez."),
        ("9. Couture de taille",
         "Parementures dépliées, posez le haut sur le pantalon endroit contre endroit : milieux devant, "
         "côtés et milieu dos l'un sur l'autre. Les bords devant du haut et du pantalon doivent tomber pile "
         "l'un sur l'autre. Piquez, surfilez les deux marges ensemble, couchez-les vers le haut et "
         "surpiquez. Facultatif : posez un biais sur l'envers pour former une coulisse et passez un "
         "élastique de 2 cm."),
        ("10. Bas de l'ouverture",
         "Croisez le devant droit porté sur le gauche (croisure de 2 cm), parementures en place, et "
         "surpiquez en arrondi jusqu'à l'arrêt d'ouverture (ligne en tirets) pour fermer le bas de la patte."),
        ("11. Poignets",
         "Formez les deux plis de 2 cm vers la fente. Montez la moitié entoilée du poignet sur l'endroit "
         "de la manche, piquez les extrémités endroit contre endroit, retournez, rabattez l'intérieur et "
         "surpiquez."),
        ("12. Boutonnières et boutons",
         "Boutonnières verticales sur le devant gauche porté (5 sur le buste, 3 sur le pantalon), "
         "horizontale sur le pied de col et sur chaque poignet. Posez les boutons jean en face, sur le "
         "devant droit porté (au marteau ou à la presse)."),
        ("13. Ourlets et revers",
         "Repliez 1 cm puis 2 cm, surpiquez. Pour l'aspect de la photo, retroussez ensuite deux fois 4 cm "
         "le long de la ligne « repli du revers » et fixez par quelques points dans la couture de côté."),
        ("14. Finition",
         "Repassez à la vapeur. Retroussez les manches à mi-avant-bras pour retrouver le style de la photo."),
    ]
    titre(c, "Ordre de montage")
    y = H - 4.0 * CM
    for t, txt in etapes:
        if y < 3.6 * CM:
            c.showPage()
            titre(c, "Ordre de montage (suite)")
            y = H - 4.0 * CM
        c.setFont("DVB", 10)
        c.drawString(1.5 * CM, y, t)
        y = paragraphe(c, 1.5 * CM, y - 0.5 * CM, txt, size=9) - 0.3 * CM
    y -= 0.2 * CM
    c.setFont("DVB", 10)
    c.drawString(1.5 * CM, y, "Conseils")
    paragraphe(c, 1.5 * CM, y - 0.5 * CM,
               "• Une combinaison doit laisser bouger : faites une toile d'essai et vérifiez surtout la "
               "longueur du buste (s'asseoir, lever les bras). Pour allonger, ajoutez la même valeur en bas "
               "du devant et du dos buste.\n"
               "• Longueur de jambe prévue pour 168 cm de stature environ, bas retroussés à la cheville. "
               "Ajustez entre le genou et le bas.\n"
               "• Coutures épaisses (croisements) : tapez-les au marteau avant de piquer par-dessus.",
               size=9)
    c.showPage()


# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------
def dessiner_disposition(c, M, P, pos, test, s=1.0, detail=True):
    for pc in P:
        dessiner_piece(c, M, pc, *pos[pc.num], s=s, detail=detail)
    x, y = test
    c.setLineWidth(1)
    c.setStrokeColorRGB(0, 0, 0)
    c.setDash()
    c.drawPath(poly_path(c, M, [(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10)]), stroke=1, fill=0)
    if detail:
        X, Y = M(x + 5, y + 5)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("DVB", 9)
        c.drawCentredString(X, Y + 4, "CARRÉ TEST")
        c.setFont("DV", 8)
        c.drawCentredString(X, Y - 8, "10 cm × 10 cm")


def main():
    P, info = construire()
    pos, test, total_h = disposer(P)
    print("Épaule devant / dos :", [round(v, 2) for v in info["epaule"]])
    print("Emmanchure devant / dos :", [round(v, 2) for v in info["emmanchure"]],
          "tête de manche :", [round(v, 2) for v in info["tete"]])
    print("Taille buste devant / dos :", [round(v, 2) for v in info["taille_buste"]],
          "pantalon :", [round(v, 2) for v in info["taille_pant"]])
    print("Entrejambe devant / dos :", [round(v, 2) for v in info["entrej"]],
          "côté devant / dos :", [round(v, 2) for v in info["cote_pant"]])
    print("Encolure :", round(info["encolure"], 2), "haut pied de col :", round(info["pied_col_haut"], 2),
          "bas du col :", round(info["col_bas"], 2))
    print("Manche : demi-largeurs", round(info["wF"], 2), round(info["wB"], 2))
    for pc in P:
        b = pc.bbox()
        print(f"  {pc.num:2d} {pc.nom}: {b[2] - b[0]:.1f} × {b[3] - b[1]:.1f} cm")
    print("Disposition :", LAYOUT_W, "×", round(total_h, 1), "cm")
    items, L_tot = plan_de_coupe(P)
    print("Longueur plan de coupe :", round(L_tot, 1), "cm")

    tile_w, tile_h, marge = 19.0, 27.7, 1.0
    n_cols, n_rows = math.ceil(LAYOUT_W / tile_w), math.ceil(total_h / tile_h)
    test_ref = f"{chr(65 + int((test[1] + 5) // tile_h))}{int((test[0] + 5) // tile_w) + 1}"
    assert int(test[1] // tile_h) == int((test[1] + 10) // tile_h), "carré test à cheval sur deux pages"
    assert int(test[0] // tile_w) == int((test[0] + 10) // tile_w), "carré test à cheval sur deux pages"

    from shapely import affinity
    formes = [affinity.translate(pc.cut_poly, *pos[pc.num]) for pc in P]
    formes.append(box(test[0], test[1], test[0] + 10, test[1] + 10))
    vides = [f"{chr(65 + r)}{k + 1}" for r in range(n_rows) for k in range(n_cols)
             if not any(f.intersects(box(k * tile_w, r * tile_h, (k + 1) * tile_w, (r + 1) * tile_h))
                        for f in formes)]
    print("Pages vides non imprimées :", vides)

    out_a4 = os.path.join(ICI, "patron_combinaison_denim_L_A4.pdf")
    c = rl_canvas.Canvas(out_a4, pagesize=A4)
    c.setTitle("Patron combinaison denim – taille L")
    c.setAuthor("Patron généré avec Claude Code")
    notice(c, P, info, pos, test, total_h, n_cols, n_rows, test_ref, vides)

    titre(c, "Vue d'ensemble du patron et assemblage des pages")
    s = min((W - 3 * CM) / (LAYOUT_W * CM), (H - 5.5 * CM) / (total_h * CM))
    M = Mapper(H, 0, 0, s, left_pt=(W - LAYOUT_W * CM * s) / 2, top_pt=3.4 * CM)
    dessiner_disposition(c, M, P, pos, test, s=s, detail=False)
    c.setStrokeColorRGB(0.6, 0.2, 0.2)
    c.setLineWidth(0.4)
    for r in range(n_rows):
        for k in range(n_cols):
            X0, Y0 = M(k * tile_w, r * tile_h)
            c.rect(X0, Y0 - tile_h * CM * s, tile_w * CM * s, tile_h * CM * s, stroke=1, fill=0)
            c.setFillColorRGB(0.6, 0.2, 0.2)
            c.setFont("DVB", 6)
            ref = f"{chr(65 + r)}{k + 1}"
            c.drawString(X0 + 2, Y0 - 7, ref + (" (vide)" if ref in vides else ""))
    c.showPage()

    for r in range(n_rows):
        for k in range(n_cols):
            if f"{chr(65 + r)}{k + 1}" in vides:
                continue
            M = Mapper(H, k * tile_w, r * tile_h, 1.0, left_pt=marge * CM, top_pt=marge * CM)
            c.saveState()
            clip = c.beginPath()
            clip.rect(marge * CM, H - marge * CM - tile_h * CM, tile_w * CM, tile_h * CM)
            c.clipPath(clip, stroke=0, fill=0)
            dessiner_disposition(c, M, P, pos, test)
            c.restoreState()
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
            c.drawRightString(W - marge * CM, H - 0.7 * CM, "Combinaison denim – taille L – échelle 1:1")
            voisins = []
            if k + 1 < n_cols:
                voisins.append(f"→ {chr(65 + r)}{k + 2} à droite")
            if r + 1 < n_rows:
                voisins.append(f"↓ {chr(66 + r)}{k + 1} en dessous")
            c.drawString(marge * CM, 0.45 * CM, "   ".join(voisins))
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
    print("A4 :", out_a4, "pages de patron :", n_cols * n_rows - len(vides))

    out_pl = os.path.join(ICI, "patron_combinaison_denim_L_traceur.pdf")
    c = rl_canvas.Canvas(out_pl, pagesize=(LAYOUT_W * CM, total_h * CM))
    c.setTitle("Patron combinaison denim – taille L – traceur 1:1")
    dessiner_disposition(c, Mapper(total_h * CM, 0, 0, 1.0), P, pos, test)
    c.showPage()
    c.save()
    print("Traceur :", out_pl)


if __name__ == "__main__":
    main()
