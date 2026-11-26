#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SIMULADOR DE LAS ETAPAS 4 Y 5 (PRIMERA Y SEGUNDA ADSORCION)
Planta de acido sulfurico por contacto (doble contacto / doble absorcion)

Fuente de datos: Garibay Valadez, A. R. (2021). "Acido sulfurico como precursor
de fertilizantes y la importancia de sus interacciones quimicas para sus
aplicaciones en la industria". Tesis, FES Zaragoza, UNAM. Apartado 1.6.5.

  Etapa 4: gas de E105 -> columna C102 (1a adsorcion de SO3) -> E104/E103
           -> lecho 4 -> E106 -> lecho 5 -> E107
  Etapa 5: gas de E107 -> columna C103 (2a adsorcion de SO3) -> chimenea

Requisitos: Python 3.8+ (solo biblioteca estandar, tkinter incluido).
Ejecutar:   python simulador_adsorcion.py
"""

import math
import tkinter as tk
from tkinter import ttk

# ---------------------------------------------------------------------------
# Constantes fisicas
# ---------------------------------------------------------------------------
MW_SO2 = 64.066      # kg/kmol
MW_SO3 = 80.066
MW_H2SO4 = 98.079
MW_H2O = 18.015
R_H2O = MW_H2O / MW_SO3      # kg de agua consumida por kg de SO3 absorbido
NM3_PER_KMOL = 22.414        # Nm3/kmol (0 C, 1 atm)

C_OPT = 98.5                 # % peso optimo del acido de absorcion
T_REF_C102 = 71.0            # temperatura nominal del acido en C102 (doc.)
T_REF_C103 = 77.0            # temperatura nominal del acido en C103 (doc.)
C_DILUCION = 98.5            # % peso objetivo en etapa 6 (doc.)

TICK_MS = 50

# ---------------------------------------------------------------------------
# Parametros: (clave, etiqueta, valor por defecto, unidad, grupo)
# Los valores por defecto son los del apartado 1.6.5 de la tesis, salvo los
# marcados como "supuesto".
# ---------------------------------------------------------------------------
G_FEED = "Alimentacion (salida de E105)"
G_C102 = "Etapa 4 - Columna C102 (1a adsorcion)"
G_BEDS = "Lechos 4 y 5 e intercambiadores"
G_C103 = "Etapa 5 - Columna C103 (2a adsorcion)"
G_SIM = "Simulacion"

PARAMS = [
    ("F", "Flujo de gas a R102 (base de calculo)", 1000.0, "kmol/h", G_FEED),
    ("y_so2", "SO2 a la entrada de R102", 12.0, "% mol", G_FEED),
    ("y_o2", "O2 a la entrada de R102 (supuesto)", 9.0, "% mol", G_FEED),
    ("X3", "Conversion acumulada tras lecho 3", 93.0, "%", G_FEED),
    ("t_in", "Temperatura del gas a C102", 175.0, "\u00b0C", G_FEED),

    ("c4_in", "Acido que entra: concentracion", 98.5, "% peso", G_C102),
    ("t4_in", "Acido que entra: temperatura", 71.0, "\u00b0C", G_C102),
    ("c4_out", "Acido que sale: concentracion", 99.3, "% peso", G_C102),
    ("t4_out", "Acido que sale: temperatura (doc.)", 23.0, "\u00b0C", G_C102),
    ("t4_gas", "Gas que sale (desnebulizador)", 71.0, "\u00b0C", G_C102),
    ("eta4", "Eficiencia nominal de absorcion (supuesto)", 99.9, "%", G_C102),

    ("t_e103", "Gas tras E104/E103 (entra a lecho 4)", 435.0, "\u00b0C", G_BEDS),
    ("X4", "Conversion acumulada tras lecho 4", 98.6, "%", G_BEDS),
    ("t_b4", "Temperatura salida lecho 4", 460.0, "\u00b0C", G_BEDS),
    ("t_e106", "Gas tras E106 (entra a lecho 5)", 425.0, "\u00b0C", G_BEDS),
    ("X5", "Conversion acumulada tras lecho 5", 99.7, "%", G_BEDS),
    ("t_b5", "Temperatura salida lecho 5", 430.0, "\u00b0C", G_BEDS),
    ("t_e107", "Gas tras E107 (entra a C103)", 163.0, "\u00b0C", G_BEDS),

    ("c5_in", "Acido que entra: concentracion", 98.5, "% peso", G_C103),
    ("t5_in", "Acido que entra: temperatura", 77.0, "\u00b0C", G_C103),
    ("c5_out", "Acido que sale: concentracion", 98.7, "% peso", G_C103),
    ("t5_out", "Acido que sale: temperatura", 97.0, "\u00b0C", G_C103),
    ("eta5", "Eficiencia nominal de absorcion (supuesto)", 99.9, "%", G_C103),

    ("tau", "Constante de tiempo de respuesta", 2.0, "min", G_SIM),
]

DEFAULTS = {k: v for k, _, v, _, _ in PARAMS}


# ---------------------------------------------------------------------------
# MODELO (sin interfaz grafica)
# ---------------------------------------------------------------------------
def validate(p):
    """Devuelve un mensaje de error o None si los parametros son coherentes."""
    if p["F"] <= 0:
        return "El flujo de gas debe ser mayor que 0."
    if p["y_so2"] <= 0 or p["y_o2"] < 0 or p["y_so2"] + p["y_o2"] >= 100:
        return "Composicion invalida: SO2 > 0, O2 >= 0 y SO2 + O2 < 100 % mol."
    if not (0 < p["X3"] < p["X4"] < p["X5"] <= 100):
        return "Se requiere 0 < X3 < X4 < X5 <= 100 (conversiones acumuladas)."
    so2_0 = p["F"] * p["y_so2"] / 100.0
    o2_0 = p["F"] * p["y_o2"] / 100.0
    if o2_0 < 0.5 * so2_0 * p["X5"] / 100.0:
        return "O2 insuficiente para la conversion indicada (min. 0.5 mol O2 por mol de SO2 convertido)."
    for a, b in (("c4_in", "c4_out"), ("c5_in", "c5_out")):
        if not (80 <= p[a] < p[b] < 100):
            return "El acido debe concentrarse al absorber SO3: 80 <= conc. entrada < conc. salida < 100 % peso."
    for k in ("eta4", "eta5"):
        if not (0 <= p[k] <= 100):
            return "La eficiencia nominal debe estar entre 0 y 100 %."
    if p["tau"] < 0:
        return "La constante de tiempo no puede ser negativa."
    return None


def efficiency(eta_nom, conc, temp, t_ref):
    """
    Eficiencia de absorcion de SO3 en funcion del acido (MODELO EMPIRICO
    SIMPLIFICADO, no proviene del documento): maxima cerca de 98.5 % peso
    y se degrada si la concentracion se aleja o si el acido entra mas caliente
    que la temperatura nominal.
    """
    e = eta_nom / 100.0
    e -= 0.02 * (conc - C_OPT) ** 2
    e -= 0.001 * max(0.0, temp - t_ref)
    return max(0.0, min(0.9999, e))


def target_efficiencies(p):
    return (efficiency(p["eta4"], p["c4_in"], p["t4_in"], T_REF_C102),
            efficiency(p["eta5"], p["c5_in"], p["t5_in"], T_REF_C103))


def acid_circulation(m_so3, c_in, c_out):
    """
    Flujo de acido (kg/h) que debe circular para que, al absorber m_so3 (kg/h)
    de SO3 (SO3 + H2O -> H2SO4), el acido pase de c_in a c_out (% peso).
        x_out*(L+m) = x_in*L + m*(1 + r)   con r = MW_H2O/MW_SO3
    """
    xi, xo = c_in / 100.0, c_out / 100.0
    return m_so3 * (1.0 + R_H2O - xo) / (xo - xi)


def compute(p, e4=None, e5=None):
    """Balance de materia de las etapas 4 y 5 (estado estacionario)."""
    if e4 is None or e5 is None:
        t4, t5 = target_efficiencies(p)
        e4 = t4 if e4 is None else e4
        e5 = t5 if e5 is None else e5

    F = p["F"]
    so2_0 = F * p["y_so2"] / 100.0
    o2_0 = F * p["y_o2"] / 100.0
    n2 = F - so2_0 - o2_0
    X3, X4, X5 = p["X3"] / 100.0, p["X4"] / 100.0, p["X5"] / 100.0

    # --- gas que llega a C102 (tras 3 lechos) ---
    so3_in4 = so2_0 * X3
    so2_in4 = so2_0 * (1 - X3)
    o2_in4 = o2_0 - 0.5 * so3_in4
    total_in4 = so3_in4 + so2_in4 + o2_in4 + n2

    # --- Etapa 4: C102 ---
    a4 = e4 * so3_in4                      # kmol/h absorbidos
    a4_kg = a4 * MW_SO3
    slip4 = so3_in4 - a4
    L4 = acid_circulation(a4_kg, p["c4_in"], p["c4_out"])
    m_out4 = L4 + a4_kg
    W4 = max(0.0, m_out4 * (p["c4_out"] / C_DILUCION - 1.0))

    # --- lechos 4 y 5 ---
    formed4 = so2_0 * (X4 - X3)
    formed5 = so2_0 * (X5 - X4)

    # --- Etapa 5: C103 ---
    so3_in5 = slip4 + formed4 + formed5
    a5 = e5 * so3_in5
    a5_kg = a5 * MW_SO3
    slip5 = so3_in5 - a5
    L5 = acid_circulation(a5_kg, p["c5_in"], p["c5_out"])
    m_out5 = L5 + a5_kg
    W5 = max(0.0, m_out5 * (p["c5_out"] / C_DILUCION - 1.0))

    # --- gas a chimenea ---
    so2_out = so2_0 * (1 - X5)
    o2_out = o2_0 - 0.5 * so2_0 * X5
    total_out = so2_out + slip5 + o2_out + n2
    nm3 = total_out * NM3_PER_KMOL
    so2_mg = so2_out * MW_SO2 * 1e6 / nm3
    so3_mg = slip5 * MW_H2SO4 * 1e6 / nm3      # expresado como H2SO4

    return dict(
        so2_0=so2_0, o2_0=o2_0, n2=n2,
        so3_in4=so3_in4, so2_in4=so2_in4, o2_in4=o2_in4, total_in4=total_in4,
        e4=e4, a4=a4, a4_kg=a4_kg, slip4=slip4, L4=L4, m_out4=m_out4, W4=W4,
        formed4=formed4, formed5=formed5,
        so3_in5=so3_in5, e5=e5, a5=a5, a5_kg=a5_kg, slip5=slip5,
        L5=L5, m_out5=m_out5, W5=W5,
        so2_out=so2_out, o2_out=o2_out, total_out=total_out, nm3=nm3,
        so2_mg=so2_mg, so3_mg=so3_mg,
        recovery=(a4 + a5) / so2_0,
        h2so4_kgh=(a4 + a5) * MW_H2SO4,
    )


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------
# Trayectoria del gas en el canvas: (x, y, zona de color del tramo que SIGUE)
PATH = [
    (15, 410, "in"), (60, 410, "in"), (120, 410, "in"), (120, 190, "free"),
    (120, 100, "free"), (190, 100, "free"), (290, 100, "free"),
    (340, 100, "b4"), (420, 100, "b4"), (470, 100, "b4"), (550, 100, "b4"),
    (600, 100, "b5"), (680, 100, "b5"), (730, 100, "b5"), (810, 100, "b5"),
    (830, 100, "b5"), (830, 410, "b5"), (860, 410, "b5"), (920, 410, "b5"),
    (920, 190, "out"), (920, 55, "out"),
]
ZONE_COLOR = {"in": "#d9480f", "free": "#4c8bf5", "b4": "#f08c00",
              "b5": "#d9480f", "out": "#868e96"}


def temp_color(t):
    """Color de fondo de un lecho segun su temperatura (300-600 C)."""
    f = max(0.0, min(1.0, (t - 300.0) / 300.0))
    r = int(255 + (220 - 255) * f)
    g = int(240 + (60 - 240) * f)
    b = int(200 + (30 - 200) * f)
    return "#%02x%02x%02x" % (r, g, b)


def eff_color(e):
    return "#2f9e44" if e >= 0.995 else ("#f08c00" if e >= 0.98 else "#e03131")


class ScrollFrame(ttk.Frame):
    def __init__(self, parent, width=340):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, width=width, highlightthickness=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._scroll(-1, e), add="+")
        self.bind_all("<Button-5>", lambda e: self._scroll(1, e), add="+")

    def _over(self, e):
        w = self.winfo_containing(e.x_root, e.y_root)
        return w is not None and str(w).startswith(str(self))

    def _scroll(self, n, e):
        if self._over(e):
            self.canvas.yview_scroll(n, "units")

    def _on_wheel(self, e):
        if self._over(e):
            step = -int(e.delta / 120) if abs(e.delta) >= 120 else -e.delta
            self.canvas.yview_scroll(step, "units")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Simulador - Etapas 4 y 5: primera y segunda adsorcion de SO3")
        self.geometry("1380x760")
        self.minsize(1100, 640)

        self.p = dict(DEFAULTS)
        self.vars = {}
        self.running = False
        self.t = 0.0                 # tiempo simulado (min)
        self.produced = 0.0          # kg H2SO4 (100 %) formados en C102+C103
        self.hist = {"t": [], "e4": [], "e5": [], "so2": [], "so3": []}
        self.step_n = 0
        self.dash = 0
        self.tree_ids = []
        self.speed = tk.DoubleVar(value=1.0)

        self.e4, self.e5 = target_efficiencies(self.p)
        self.r = compute(self.p, self.e4, self.e5)

        self._build_layout()
        self._build_process_canvas()
        self._build_table_tab()
        self._build_chart_tab()
        self._build_notes_tab()
        self.update_view(force_table=True)
        self.after(TICK_MS, self._tick)

    # ------------------------------------------------------------ layout
    def _build_layout(self):
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=(8, 4), pady=8)

        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 6))
        self.btn_run = ttk.Button(bar, text="\u25b6 Iniciar", command=self.toggle)
        self.btn_run.pack(side="left", expand=True, fill="x", padx=2)
        ttk.Button(bar, text="\u21ba Reiniciar", command=self.reset).pack(
            side="left", expand=True, fill="x", padx=2)

        sp = ttk.Frame(left)
        sp.pack(fill="x", pady=(0, 6))
        ttk.Label(sp, text="Velocidad (min simulados / s):").pack(anchor="w")
        row = ttk.Frame(sp)
        row.pack(fill="x")
        self.lbl_speed = ttk.Label(row, text="1.0", width=5)
        ttk.Scale(row, from_=0.2, to=30.0, variable=self.speed,
                  command=lambda v: self.lbl_speed.config(
                      text="%.1f" % float(v))).pack(side="left", fill="x", expand=True)
        self.lbl_speed.pack(side="left")

        sf = ScrollFrame(left, width=340)
        sf.pack(fill="both", expand=True)
        group = None
        box = None
        r = 0
        for key, label, default, unit, g in PARAMS:
            if g != group:
                group = g
                box = ttk.LabelFrame(sf.inner, text=g)
                box.pack(fill="x", padx=2, pady=4)
                box.columnconfigure(0, weight=1)
                r = 0
            ttk.Label(box, text=label, wraplength=190, justify="left").grid(
                row=r, column=0, sticky="w", padx=(4, 2), pady=1)
            var = tk.StringVar(value=str(default))
            self.vars[key] = var
            ent = ttk.Entry(box, textvariable=var, width=8, justify="right")
            ent.grid(row=r, column=1, padx=2, pady=1)
            ent.bind("<Return>", lambda e: self.apply_params())
            ent.bind("<FocusOut>", lambda e: self.apply_params())
            ttk.Label(box, text=unit, width=6).grid(row=r, column=2, sticky="w")
            r += 1

        b2 = ttk.Frame(left)
        b2.pack(fill="x", pady=(6, 0))
        ttk.Button(b2, text="Aplicar cambios", command=self.apply_params).pack(
            side="left", expand=True, fill="x", padx=2)
        ttk.Button(b2, text="Valores del documento",
                   command=self.restore_defaults).pack(
            side="left", expand=True, fill="x", padx=2)
        self.status = ttk.Label(left, text="Listo.", foreground="#2f9e44",
                                wraplength=330, justify="left")
        self.status.pack(fill="x", pady=(6, 0))

        self.nb = ttk.Notebook(self)
        self.nb.pack(side="left", fill="both", expand=True, padx=(4, 8), pady=8)

    # ----------------------------------------------------- canvas proceso
    def _build_process_canvas(self):
        frame = ttk.Frame(self.nb)
        self.nb.add(frame, text=" Proceso ")
        c = tk.Canvas(frame, width=1000, height=590, bg="white",
                      highlightthickness=0, scrollregion=(0, 0, 1000, 590))
        hs = ttk.Scrollbar(frame, orient="horizontal", command=c.xview)
        vs = ttk.Scrollbar(frame, orient="vertical", command=c.yview)
        c.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        hs.pack(side="bottom", fill="x")
        vs.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        self.pc = c
        bold = ("Arial", 9, "bold")

        # linea base del gas
        flat = [v for pt in PATH for v in pt[:2]]
        c.create_line(*flat, fill="#dee2e6", width=7, capstyle="round",
                      joinstyle="round")

        # columnas
        def column(x0, y0, x1, y1, name, sub):
            c.create_rectangle(x0, y0, x1, y1, fill="#eef2f7",
                               outline="#495057", width=2)
            for yy in range(y0 + 34, y1 - 8, 14):
                c.create_line(x0 + 6, yy, x1 - 6, yy, fill="#ced4da")
            c.create_rectangle(x0, y0, x1, y0 + 22, fill="#d0d7e0",
                               outline="#495057")
            c.create_text((x0 + x1) // 2, y0 + 11, text="desnebulizador",
                          font=("Arial", 7))
            c.create_text((x0 + x1) // 2, (y0 + y1) // 2 - 6, text=name,
                          font=("Arial", 13, "bold"), fill="#343a40")
            c.create_text((x0 + x1) // 2, (y0 + y1) // 2 + 12, text=sub,
                          font=("Arial", 8), fill="#495057")

        column(60, 190, 140, 430, "C102", "relleno")
        column(880 - 20, 190, 960, 430, "C103", "relleno")

        # cajas de equipo
        def box(x0, x1, name, fill="#e7f5ff"):
            c.create_rectangle(x0, 75, x1, 125, fill=fill, outline="#495057",
                               width=2)
            return c.create_text((x0 + x1) // 2, 100, text=name, font=bold,
                                 justify="center")

        box(190, 290, "E104 / E103")
        self.t_bed4 = c.create_rectangle(340, 75, 420, 125, fill="#ffd8a8",
                                         outline="#495057", width=2)
        self.l_bed4 = c.create_text(380, 100, text="Lecho 4", font=bold,
                                    justify="center")
        box(470, 550, "E106")
        self.t_bed5 = c.create_rectangle(600, 75, 680, 125, fill="#ffd8a8",
                                         outline="#495057", width=2)
        self.l_bed5 = c.create_text(640, 100, text="Lecho 5", font=bold,
                                    justify="center")
        box(730, 810, "E107")
        c.create_text(10, 392, text="E105", anchor="w", font=bold)
        c.create_text(990, 36, text="Chimenea \u2192 atm\u00f3sfera", anchor="e",
                      font=bold, fill="#495057")

        # lineas de acido (animadas)
        acid = dict(fill="#1c7ed6", width=3, dash=(7, 5), arrow="last")
        self.acid_items = [
            c.create_line(20, 150, 80, 150, 80, 190, **acid),
            c.create_line(80, 190, 80, 430, **dict(acid, arrow="none")),
            c.create_line(100, 430, 100, 470, **acid),
            c.create_line(980, 150, 900, 150, 900, 190, **acid),
            c.create_line(900, 190, 900, 430, **dict(acid, arrow="none")),
            c.create_line(920, 430, 920, 470, **acid),
        ]
        self.l_acid4_in = c.create_text(20, 138, anchor="w", font=("Arial", 8),
                                        fill="#1864ab")
        self.l_acid5_in = c.create_text(980, 138, anchor="e", font=("Arial", 8),
                                        fill="#1864ab")

        # tanques
        c.create_rectangle(40, 470, 160, 545, fill="#dbe4ff", outline="#364fc7",
                           width=2)
        c.create_text(100, 482, text="T102", font=bold, fill="#364fc7")
        self.l_t102 = c.create_text(100, 515, font=("Arial", 8),
                                    justify="center", fill="#1c2b6b")
        c.create_rectangle(860, 470, 980, 545, fill="#dbe4ff", outline="#364fc7",
                           width=2)
        c.create_text(920, 482, text="T103", font=bold, fill="#364fc7")
        self.l_t103 = c.create_text(920, 515, font=("Arial", 8),
                                    justify="center", fill="#1c2b6b")
        c.create_text(10, 575, anchor="w", font=bold, fill="#212529",
                      text="ETAPA 4 \u2013 Primera adsorci\u00f3n (C102)")
        c.create_text(990, 575, anchor="e", font=bold, fill="#212529",
                      text="ETAPA 5 \u2013 Segunda adsorci\u00f3n (C103)")

        # eficiencias sobre las columnas
        self.l_eta4 = c.create_text(100, 172, font=bold)
        self.l_eta5 = c.create_text(920, 172, font=bold)

        # temperaturas del gas
        tf = ("Arial", 9, "bold")
        self.tl = {
            "t_in": c.create_text(38, 398, text="", font=tf, fill="#c92a2a"),
            "t4_gas": c.create_text(155, 92, text="", font=tf, fill="#c92a2a"),
            "t_e103": c.create_text(315, 92, text="", font=tf, fill="#c92a2a"),
            "t_b4": c.create_text(445, 92, text="", font=tf, fill="#c92a2a"),
            "t_e106": c.create_text(575, 92, text="", font=tf, fill="#c92a2a"),
            "t_b5": c.create_text(705, 92, text="", font=tf, fill="#c92a2a"),
            "t_e107": c.create_text(822, 250, text="", font=tf, fill="#c92a2a",
                                    anchor="e"),
        }

        # panel central de resultados
        c.create_text(500, 160, text="ESTADO DEL PROCESO", font=("Arial", 11, "bold"),
                      fill="#212529")
        self.l_panel = c.create_text(500, 180, anchor="n", justify="left",
                                     font=("Courier New", 10), fill="#212529")
        self.l_time = c.create_text(500, 450, font=("Arial", 10), fill="#495057")

        # leyenda
        lx, ly = 215, 480
        for i, (z, txt) in enumerate([
                ("in", "Gas con SO3 (a absorber)"),
                ("free", "Gas sin SO3 (tras C102)"),
                ("b4", "SO3 formado en lecho 4"),
                ("b5", "SO3 formado en lecho 5"),
                ("out", "Gas a chimenea")]):
            yy = ly + (i % 3) * 18
            xx = lx + (i // 3) * 270
            c.create_oval(xx, yy, xx + 10, yy + 10, fill=ZONE_COLOR[z],
                          outline="")
            c.create_text(xx + 16, yy + 5, text=txt, anchor="w",
                          font=("Arial", 8))
        c.create_line(lx + 270, ly + 23, lx + 296, ly + 23, fill="#1c7ed6",
                      width=3, dash=(7, 5))
        c.create_text(lx + 302, ly + 23, text="Acido sulfurico",
                      anchor="w", font=("Arial", 8))

        # longitudes acumuladas y particulas (al final: quedan encima)
        self.cum = [0.0]
        for (x0, y0, _), (x1, y1, _) in zip(PATH, PATH[1:]):
            self.cum.append(self.cum[-1] + math.hypot(x1 - x0, y1 - y0))
        self.total_len = self.cum[-1]
        self.n_part = 46
        self.part_s = [i * self.total_len / self.n_part for i in range(self.n_part)]
        self.part_item = []
        for s in self.part_s:
            x, y, z = self._pos(s)
            self.part_item.append(c.create_oval(x - 3, y - 3, x + 3, y + 3,
                                                fill=ZONE_COLOR[z], outline=""))

    def _pos(self, s):
        s = s % self.total_len
        for i in range(len(PATH) - 1):
            if s <= self.cum[i + 1]:
                seg = self.cum[i + 1] - self.cum[i]
                f = (s - self.cum[i]) / seg if seg else 0
                x0, y0, z = PATH[i]
                x1, y1, _ = PATH[i + 1]
                return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, z
        x, y, z = PATH[-1]
        return x, y, z

    # ------------------------------------------------------------- tabla
    def _build_table_tab(self):
        frame = ttk.Frame(self.nb)
        self.nb.add(frame, text=" Balance ")
        cols = ("name", "val", "unit", "note")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings")
        for col, txt, w, anc in (("name", "Variable", 360, "w"),
                                 ("val", "Valor", 120, "e"),
                                 ("unit", "Unidad", 90, "w"),
                                 ("note", "Referencia / nota", 360, "w")):
            self.tree.heading(col, text=txt)
            self.tree.column(col, width=w, anchor=anc)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.tag_configure("sec", background="#e7f5ff",
                                font=("Arial", 9, "bold"))
        self.tree.tag_configure("bad", foreground="#c92a2a")
        self.tree.tag_configure("ok", foreground="#2b8a3e")

    def _rows(self):
        r, p = self.r, self.p
        f = lambda v, d=2: ("%." + str(d) + "f") % v
        rows = []
        add = lambda *a: rows.append(a)

        add("sec", "Gas que entra a C102 (salida de E105)", "", "", "")
        add("row", "Temperatura", f(p["t_in"], 1), "\u00b0C", "Doc.: 175 \u00b0C")
        add("row", "SO3 (formado en lechos 1-3)", f(r["so3_in4"]), "kmol/h", "")
        add("row", "SO2 sin convertir", f(r["so2_in4"]), "kmol/h", "")
        add("row", "O2", f(r["o2_in4"]), "kmol/h", "")
        add("row", "N2", f(r["n2"]), "kmol/h", "")
        add("row", "Flujo total", f(r["total_in4"]), "kmol/h", "")

        add("sec", "Etapa 4 - Columna C102 (primera adsorcion)", "", "", "")
        add("row", "Eficiencia de absorcion de SO3", f(r["e4"] * 100, 3), "%",
            "Modelo empirico (ver Notas)")
        add("row", "SO3 absorbido", f(r["a4"]), "kmol/h", "")
        add("row", "SO3 absorbido", f(r["a4_kg"], 0), "kg/h", "")
        add("row", "SO3 que escapa hacia lecho 4", f(r["slip4"], 3), "kmol/h", "")
        add("row", "Acido en circulacion necesario", f(r["L4"], 0), "kg/h",
            "Del balance de concentracion")
        add("row", "Acido entra: conc. / temp.",
            "%s / %s" % (f(p["c4_in"], 1), f(p["t4_in"], 0)), "% peso / \u00b0C",
            "Doc.: 98.5 % y 71 \u00b0C")
        add("row", "Acido sale: conc. / temp.",
            "%s / %s" % (f(p["c4_out"], 1), f(p["t4_out"], 0)), "% peso / \u00b0C",
            "Doc.: 99.3 % y 23 \u00b0C (ver Notas)")
        add("row", "Agua para volver a 98.5 % (etapa 6, T102)", f(r["W4"], 0),
            "kg/h", "Referencial")

        add("sec", "Lechos 4 y 5 (reaccion SO2 + 1/2 O2 -> SO3)", "", "", "")
        add("row", "SO3 formado en lecho 4", f(r["formed4"]), "kmol/h",
            "X acumulada %s %%" % f(p["X4"], 1))
        add("row", "SO3 formado en lecho 5", f(r["formed5"]), "kmol/h",
            "X acumulada %s %%" % f(p["X5"], 1))
        add("row", "Temperaturas: lecho 4 / E106 / lecho 5",
            "%s / %s / %s" % (f(p["t_b4"], 0), f(p["t_e106"], 0), f(p["t_b5"], 0)),
            "\u00b0C", "Doc.: 460 / 425 / 430")

        add("sec", "Etapa 5 - Columna C103 (segunda adsorcion)", "", "", "")
        add("row", "Gas de entrada: temperatura", f(p["t_e107"], 0), "\u00b0C",
            "Doc.: 163 \u00b0C (salida de E107)")
        add("row", "SO3 a absorber", f(r["so3_in5"], 3), "kmol/h", "")
        add("row", "Eficiencia de absorcion de SO3", f(r["e5"] * 100, 3), "%",
            "Modelo empirico (ver Notas)")
        add("row", "SO3 absorbido", f(r["a5"], 3), "kmol/h", "")
        add("row", "SO3 absorbido", f(r["a5_kg"], 1), "kg/h", "")
        add("row", "Acido en circulacion necesario", f(r["L5"], 0), "kg/h", "")
        add("row", "Acido entra: conc. / temp.",
            "%s / %s" % (f(p["c5_in"], 1), f(p["t5_in"], 0)), "% peso / \u00b0C",
            "Doc.: 98.5 % y 77 \u00b0C")
        add("row", "Acido sale: conc. / temp.",
            "%s / %s" % (f(p["c5_out"], 1), f(p["t5_out"], 0)), "% peso / \u00b0C",
            "Doc.: 98.7 % y 97 \u00b0C")
        add("row", "Agua para volver a 98.5 % (etapa 6, T103)", f(r["W5"], 0),
            "kg/h", "Referencial")

        add("sec", "Gas a chimenea y producto", "", "", "")
        add("row", "Flujo de gas a chimenea", f(r["nm3"], 0), "Nm3/h", "")
        so2_tag = self._range_tag(r["so2_mg"], 200, 680)
        add("row", "SO2 en chimenea", f(r["so2_mg"], 0), "mg/Nm3",
            "Tabla V doc. (otras inst. doble contacto): 200-680 \u2192 " + so2_tag[0],
            so2_tag[1])
        so3_tag = self._range_tag(r["so3_mg"], 10, 35, low_ok=True)
        add("row", "SO3/niebla acida (como H2SO4)", f(r["so3_mg"], 1), "mg/Nm3",
            "Tabla VI doc.: 10-35 \u2192 " + so3_tag[0], so3_tag[1])
        add("row", "Conversion global de SO2 (lechos)", f(p["X5"], 2), "%",
            "Doc.: 99.7 %")
        add("row", "S recuperado como acido en C102+C103", f(r["recovery"] * 100, 2),
            "%", "")
        add("row", "H2SO4 producido en C102+C103 (100 %)", f(r["h2so4_kgh"], 0),
            "kg/h", "")
        add("row", "H2SO4 acumulado en la simulacion", f(self.produced, 0), "kg",
            "")
        return rows

    @staticmethod
    def _range_tag(v, lo, hi, low_ok=False):
        if v > hi:
            return "por encima del rango", "bad"
        if v < lo and not low_ok:
            return "por debajo del rango", "ok"
        return "dentro del rango" if v >= lo else "por debajo del rango", "ok"

    # ----------------------------------------------------------- graficas
    def _build_chart_tab(self):
        frame = ttk.Frame(self.nb)
        self.nb.add(frame, text=" Graficas ")
        self.ch = tk.Canvas(frame, bg="white", highlightthickness=0)
        self.ch.pack(fill="both", expand=True)

    def _plot(self, x0, y0, x1, y1, title, series, unit, fmt):
        c = self.ch
        c.create_text(x0, y0 - 10, text=title, anchor="sw",
                      font=("Arial", 10, "bold"))
        c.create_rectangle(x0, y0, x1, y1, outline="#868e96")
        t = self.hist["t"]
        if len(t) < 2:
            c.create_text((x0 + x1) / 2, (y0 + y1) / 2,
                          text="Inicia la simulacion para ver datos",
                          fill="#868e96")
            return
        vals = [v for _, d, _ in series for v in d]
        lo, hi = min(vals), max(vals)
        pad = (hi - lo) * 0.15 or max(abs(hi) * 0.01, 0.01)
        lo, hi = lo - pad, hi + pad
        tmin, tmax = t[0], t[-1]
        span = (tmax - tmin) or 1.0
        for i in range(5):
            yy = y0 + (y1 - y0) * i / 4
            c.create_line(x0, yy, x1, yy, fill="#e9ecef")
            c.create_text(x0 - 5, yy, text=fmt % (hi - (hi - lo) * i / 4),
                          anchor="e", font=("Arial", 8))
        for i in range(5):
            xx = x0 + (x1 - x0) * i / 4
            c.create_text(xx, y1 + 12, text="%.1f" % (tmin + span * i / 4),
                          font=("Arial", 8))
        c.create_text((x0 + x1) / 2, y1 + 28, text="Tiempo simulado (min)",
                      font=("Arial", 8))
        c.create_text(x0 - 55, (y0 + y1) / 2, text=unit, angle=90,
                      font=("Arial", 8))
        lx = x1 - 10
        for name, data, col in series:
            pts = []
            for tt, v in zip(t, data):
                pts += [x0 + (tt - tmin) / span * (x1 - x0),
                        y1 - (v - lo) / (hi - lo) * (y1 - y0)]
            c.create_line(*pts, fill=col, width=2)
            c.create_text(lx, y0 + 12, text=name, anchor="e", fill=col,
                          font=("Arial", 9, "bold"))
            lx -= 8 * len(name) + 20

    def _draw_charts(self):
        c = self.ch
        c.delete("all")
        w = max(c.winfo_width(), 700)
        h = max(c.winfo_height(), 500)
        x0, x1 = 80, w - 30
        mid = h // 2
        self._plot(x0, 35, x1, mid - 45, "Eficiencia de absorcion de SO3",
                   [("C102 (etapa 4)", [v * 100 for v in self.hist["e4"]], "#1c7ed6"),
                    ("C103 (etapa 5)", [v * 100 for v in self.hist["e5"]], "#e8590c")],
                   "%", "%.2f")
        self._plot(x0, mid + 25, x1, h - 55, "Emisiones a chimenea",
                   [("SO2 (mg/Nm3)", self.hist["so2"], "#c92a2a"),
                    ("SO3 como H2SO4 (mg/Nm3)", self.hist["so3"], "#5f3dc4")],
                   "mg/Nm3", "%.0f")

    # -------------------------------------------------------------- notas
    def _build_notes_tab(self):
        frame = ttk.Frame(self.nb)
        self.nb.add(frame, text=" Notas ")
        txt = tk.Text(frame, wrap="word", padx=14, pady=12, font=("Arial", 10))
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", NOTES)
        txt.config(state="disabled")

    # ------------------------------------------------------------ control
    def toggle(self):
        self.running = not self.running
        self.btn_run.config(text="\u23f8 Pausar" if self.running else "\u25b6 Iniciar")
        if self.running:
            self.apply_params()

    def reset(self):
        if self.apply_params(silent=True):
            self.e4, self.e5 = target_efficiencies(self.p)
        self.t = 0.0
        self.produced = 0.0
        self.step_n = 0
        for k in self.hist:
            self.hist[k] = []
        self.r = compute(self.p, self.e4, self.e5)
        self.update_view(force_table=True)
        self.set_status("Simulacion reiniciada.", ok=True)

    def restore_defaults(self):
        for k, v in DEFAULTS.items():
            self.vars[k].set(str(v))
        self.apply_params()

    def apply_params(self, silent=False):
        new = {}
        try:
            for k in DEFAULTS:
                new[k] = float(self.vars[k].get().replace(",", "."))
        except ValueError:
            self.set_status("Hay un valor que no es numerico.", ok=False)
            return False
        err = validate(new)
        if err:
            self.set_status(err, ok=False)
            return False
        self.p = new
        if not self.running:
            self.e4, self.e5 = target_efficiencies(self.p)
        self.r = compute(self.p, self.e4, self.e5)
        if not silent:
            self.set_status("Parametros aplicados.", ok=True)
        self.update_view(force_table=True)
        return True

    def set_status(self, msg, ok):
        self.status.config(text=msg, foreground="#2f9e44" if ok else "#c92a2a")

    # -------------------------------------------------------------- bucle
    def _tick(self):
        if self.running:
            self._step()
        self.after(TICK_MS, self._tick)

    def _step(self):
        dt_min = self.speed.get() * TICK_MS / 1000.0
        tau = self.p["tau"]
        alpha = 1.0 if tau <= 0 else 1.0 - math.exp(-dt_min / tau)
        t4, t5 = target_efficiencies(self.p)
        self.e4 += (t4 - self.e4) * alpha
        self.e5 += (t5 - self.e5) * alpha
        self.r = compute(self.p, self.e4, self.e5)
        self.t += dt_min
        self.produced += self.r["h2so4_kgh"] * dt_min / 60.0
        self.step_n += 1

        if self.step_n % 4 == 0:
            h = self.hist
            h["t"].append(self.t)
            h["e4"].append(self.r["e4"])
            h["e5"].append(self.r["e5"])
            h["so2"].append(self.r["so2_mg"])
            h["so3"].append(self.r["so3_mg"])
            if len(h["t"]) > 400:
                for k in h:
                    del h[k][0]

        # animacion de particulas de gas y flujo de acido
        c = self.pc
        for i, item in enumerate(self.part_item):
            self.part_s[i] = (self.part_s[i] + 5.0) % self.total_len
            x, y, z = self._pos(self.part_s[i])
            c.coords(item, x - 3, y - 3, x + 3, y + 3)
            c.itemconfigure(item, fill=ZONE_COLOR[z])
        self.dash = (self.dash + 1) % 12
        for it in self.acid_items:
            c.itemconfigure(it, dashoffset=-self.dash)

        self.update_view(force_table=(self.step_n % 10 == 0))

    # ------------------------------------------------------------ refresco
    def update_view(self, force_table=False):
        c, p, r = self.pc, self.p, self.r

        c.itemconfigure(self.tl["t_in"], text="%.0f \u00b0C" % p["t_in"])
        for k in ("t4_gas", "t_e103", "t_b4", "t_e106", "t_b5", "t_e107"):
            c.itemconfigure(self.tl[k], text="%.0f \u00b0C" % p[k])
        c.itemconfigure(self.t_bed4, fill=temp_color(p["t_b4"]))
        c.itemconfigure(self.t_bed5, fill=temp_color(p["t_b5"]))
        c.itemconfigure(self.l_bed4, text="Lecho 4\nX = %.1f %%" % p["X4"])
        c.itemconfigure(self.l_bed5, text="Lecho 5\nX = %.1f %%" % p["X5"])

        c.itemconfigure(self.l_eta4, text="\u03b7 = %.2f %%" % (r["e4"] * 100),
                        fill=eff_color(r["e4"]))
        c.itemconfigure(self.l_eta5, text="\u03b7 = %.2f %%" % (r["e5"] * 100),
                        fill=eff_color(r["e5"]))
        c.itemconfigure(self.l_acid4_in, text="Acido %.1f %% / %.0f \u00b0C"
                        % (p["c4_in"], p["t4_in"]))
        c.itemconfigure(self.l_acid5_in, text="Acido %.1f %% / %.0f \u00b0C"
                        % (p["c5_in"], p["t5_in"]))
        c.itemconfigure(self.l_t102, text="%.1f %% peso \u00b7 %.0f \u00b0C\n%.0f kg/h"
                        % (p["c4_out"], p["t4_out"], r["m_out4"]))
        c.itemconfigure(self.l_t103, text="%.1f %% peso \u00b7 %.0f \u00b0C\n%.0f kg/h"
                        % (p["c5_out"], p["t5_out"], r["m_out5"]))

        lines = [
            "SO3 a C102 .............. %9.2f kmol/h" % r["so3_in4"],
            "SO3 absorbido en C102 ... %9.2f kmol/h" % r["a4"],
            "SO3 a C103 .............. %9.3f kmol/h" % r["so3_in5"],
            "SO3 absorbido en C103 ... %9.3f kmol/h" % r["a5"],
            "",
            "SO2 a chimenea .......... %9.0f mg/Nm3" % r["so2_mg"],
            "SO3 a chimenea (H2SO4) .. %9.1f mg/Nm3" % r["so3_mg"],
            "",
            "Conversion global ....... %9.2f %%" % p["X5"],
            "H2SO4 producido ......... %9.0f kg/h" % r["h2so4_kgh"],
            "H2SO4 acumulado ......... %9.0f kg" % self.produced,
        ]
        c.itemconfigure(self.l_panel, text="\n".join(lines))
        c.itemconfigure(self.l_time, text="Tiempo simulado: %.1f min  (%s)" % (
            self.t, "en marcha" if self.running else "en pausa"))

        if force_table:
            self._refresh_table()
        if self.nb.index(self.nb.select()) == 2 and (
                self.step_n % 5 == 0 or not self.running):
            self._draw_charts()

    def _refresh_table(self):
        rows = self._rows()
        if len(self.tree_ids) != len(rows):
            self.tree.delete(*self.tree.get_children())
            self.tree_ids = []
            for row in rows:
                tags = ("sec",) if row[0] == "sec" else ()
                self.tree_ids.append(self.tree.insert("", "end", values=row[1:5],
                                                      tags=tags))
        for iid, row in zip(self.tree_ids, rows):
            tags = ("sec",) if row[0] == "sec" else ((row[5],) if len(row) > 5 else ())
            self.tree.item(iid, values=row[1:5], tags=tags)


NOTES = """\
QUE SIMULA ESTE PROGRAMA

Las etapas 4 y 5 del apartado 1.6.5 de la tesis (planta de contacto con doble absorcion, configuracion de lechos 3 + 2):

  Etapa 4: el gas de E105 (175 C, tras tres lechos con 93 % de conversion) entra a la columna de relleno C102, donde el SO3 se absorbe en acido sulfurico al 98.5 % peso y 71 C (SO3 + H2O -> H2SO4). El acido sale al 99.3 % hacia T102. El gas sale por el desnebulizador a 71 C, se recalienta en E104/E103 hasta 435 C y pasa al lecho 4 (conversion acumulada 98.6 %, 460 C), se enfria en E106 a 425 C y pasa al lecho 5 (conversion acumulada 99.7 %, 430 C). En E107 baja a 163 C.

  Etapa 5: el gas de E107 entra a C103, con acido al 98.5 % y 77 C. El acido sale al 98.7 % y 97 C hacia T103 y el gas va a la atmosfera por un desnebulizador.

DATOS TOMADOS DEL DOCUMENTO
Temperaturas, concentraciones de acido y conversiones acumuladas de cada lecho; 12 % mol de SO2 a la salida de R101.

SUPUESTOS DEL SIMULADOR (no estan en el documento)
- Base de calculo: 1000 kmol/h de gas a R102. El documento no da caudales.
- Composicion: 12 % SO2 (doc.), 9 % O2 y resto N2. El O2 es un supuesto razonable para combustion de azufre con aire (21 % O2 menos 12 % consumido).
- La conversion es acumulada respecto al SO2 alimentado; el SO3 retirado en C102 no se vuelve a contar.
- Eficiencia de absorcion nominal de 99.9 % en ambas columnas. Se degrada con un modelo empirico simple: -2 puntos por cada (1 % peso)^2 de desviacion respecto a 98.5 % y -0.1 punto por cada grado que el acido entre mas caliente que su temperatura nominal (71 C en C102, 77 C en C103). Es solo para que el simulador responda cualitativamente a cambios; no es una correlacion de diseno.
- El acido circulante se calcula con un balance de masa de la concentracion (entrada y salida del documento). El agua de dilucion de la etapa 6 es solo referencial.
- No se resuelve el equilibrio quimico de los lechos: las conversiones son datos.
- Las temperaturas son datos fijos; no hay balance de energia en las columnas.

DATO A REVISAR EN EL DOCUMENTO
El acido que sale de C102 aparece a 23 C, menor que los 71 C con que entra, y la absorcion de SO3 es muy exotermica. Probablemente sea una errata, pero se dejo como valor por defecto (editable) para respetar la fuente. Conviene confirmarlo con tu asesor o con el DFP.

COMPARACION CON LA NORMATIVA CITADA
Las emisiones se comparan con las Tablas V y VI del documento (SO2: 200-680 mg/Nm3 para otras instalaciones de doble contacto con 99.7-99.92 % de conversion; SO3/H2SO4: 10-35 mg/Nm3). Con 12 % de SO2 y 99.7 % de conversion el calculo da un SO2 en chimenea mayor al rango de la tabla; se muestra tal cual.

USO
Iniciar/Pausar controla el tiempo. Cambia cualquier parametro y presiona Enter o 'Aplicar cambios': durante la simulacion las eficiencias responden con la constante de tiempo indicada. Prueba, por ejemplo, bajar la concentracion del acido de C102 a 97.5 % o subir su temperatura a 90 C y observa las emisiones en la pestana Graficas.
"""


if __name__ == "__main__":
    # Botón "Regresar al menú" (archivo compartido boton_menu.py)
    try:
        from boton_menu import agregar_boton_menu
    except ImportError:  # si falta boton_menu.py, el simulador corre igual
        def agregar_boton_menu(*args, **kwargs):
            pass

    app = App()
    agregar_boton_menu(app, "Etapa 4 · Absorción del SO₃")
    app.mainloop()
