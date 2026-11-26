# -*- coding: utf-8 -*-
"""
Simulador del convertidor catalítico de SO2 -> SO3 (proceso de contacto)
=======================================================================

Basado en el reactor R102 de la tesis "Ácido sulfúrico como precursor de
fertilizantes..." (FES Zaragoza, UNAM, 2021): 5 lechos adiabáticos con
configuración 3+2 (absorción intermedia entre los lechos 3 y 4).

Reacción:   SO2 + 1/2 O2  <=>  SO3        (V2O5, exotérmica)

Cada lecho puede simularse con los mismos tipos de reactor que ofrece DWSIM:
    - Adiabático · Equilibrio    (Equilibrium Reactor, modo Adiabatic)
    - Adiabático · Conversión    (Conversion Reactor,  modo Adiabatic)
    - Isotérmico · Equilibrio    (Equilibrium Reactor, modo Isothermic)
    - Isotérmico · Conversión    (Conversion Reactor,  modo Isothermic)

Se puede usar solo (python simulador_convertidor.py) o incrustado en la
revista digital (revista_acido_sulfurico.py).

Sin dependencias externas: solo la biblioteca estándar de Python.
"""
import csv
import math
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# ---------------------------------------------------------------------------
# Colores (mismos que la revista)
# ---------------------------------------------------------------------------
BG = "#10202e"
CARD = "#1b3347"
ACENTO = "#f2b705"
TEXTO = "#f4f4f4"
BOTON = "#2a5d84"
BOTON_HOVER = "#3a7db0"
CAMPO = "#0d1a26"
SUAVE = "#9fb8cc"

# ---------------------------------------------------------------------------
# Datos termodinámicos
# ---------------------------------------------------------------------------
T0 = 298.15                      # K, referencia
# Cp(T) = a + b*T   [J/mol/K], ajuste lineal válido aprox. 500-1000 K
CP = {
    "SO2": (39.3, 0.0146),
    "SO3": (52.0, 0.0250),
    "O2": (27.31, 0.00756),
    "N2": (26.46, 0.00624),
}
# Entalpía de formación estándar, gas [J/mol]
HF = {"SO2": -296840.0, "SO3": -395720.0, "O2": 0.0, "N2": 0.0}
MM_SO3 = 80.066
MM_SO2 = 64.066
MM_H2SO4 = 98.079
ESPECIES = ("SO2", "SO3", "O2", "N2")


def h_mol(sp, T):
    """Entalpía molar del gas ideal [J/mol] (incluye formación)."""
    a, b = CP[sp]
    return HF[sp] + a * (T - T0) + 0.5 * b * (T * T - T0 * T0)


def H_total(st, T):
    """Entalpía de la corriente [kJ/h] con st en kmol/h (J/mol = kJ/kmol)."""
    return sum(n * h_mol(sp, T) for n, sp in zip(st, ESPECIES))


def solve_T(st, H, lo=250.0, hi=3000.0):
    """Temperatura [K] a la que la corriente st tiene entalpía H."""
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if H_total(st, mid) < H:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def react(st, xi):
    so2, so3, o2, n2 = st
    return (so2 - xi, so3 + xi, o2 - 0.5 * xi, n2)


def kp_atm(T):
    """Kp = pSO3 / (pSO2 * pO2^0.5)  [atm^-1/2], T en K."""
    return 10 ** (4905.5 / T - 4.6455)


def _k_calc(st, xi, Patm):
    so2, so3, o2, n2 = st
    a = so2 - xi
    b = so3 + xi
    c = o2 - 0.5 * xi
    tot = so2 + so3 + o2 + n2 - 0.5 * xi
    if a <= 0 or c <= 0:
        return float("inf")
    if b <= 0:
        return 0.0
    return (b / a) * math.sqrt(tot / (c * Patm))


def xi_eq_iso(st, T, Patm):
    """Avance de reacción [kmol/h] en el equilibrio a T constante."""
    so2, so3, o2, _ = st
    xmax = min(so2, 2.0 * o2)
    if xmax <= 1e-15 and so3 <= 0:
        return 0.0
    lo, hi = -so3, xmax
    Kp = kp_atm(T)
    for _ in range(90):
        mid = 0.5 * (lo + hi)
        if _k_calc(st, mid, Patm) < Kp:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def xi_eq_adiabatico(st, Tin, Patm):
    """Avance y temperatura de salida en el equilibrio adiabático."""
    Hin = H_total(st, Tin)
    lo, hi = -st[1], min(st[0], 2.0 * st[2])
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        T = solve_T(react(st, mid), Hin)
        if mid < xi_eq_iso(st, T, Patm):
            lo = mid
        else:
            hi = mid
    xi = 0.5 * (lo + hi)
    return xi, solve_T(react(st, xi), Hin)


# ---------------------------------------------------------------------------
# Modos de reactor
# ---------------------------------------------------------------------------
MODOS = {
    "Adiab. · Equilibrio": "ad_eq",
    "Adiab. · Conversión": "ad_conv",
    "Isoterm. · Equilibrio": "iso_eq",
    "Isoterm. · Conversión": "iso_conv",
}
MODO_TXT = {v: k for k, v in MODOS.items()}
MODO_DWSIM = {
    "ad_eq": ("Equilibrium Reactor", "Adiabatic"),
    "ad_conv": ("Conversion Reactor", "Adiabatic"),
    "iso_eq": ("Equilibrium Reactor", "Isothermic"),
    "iso_conv": ("Conversion Reactor", "Isothermic"),
}


def simular(feed, lechos, eficiencia_abs=1.0):
    """
    feed:   dict(flow [kmol/h], y_so2, y_o2 [fracción], P_bar)
    lechos: lista de dict(mode, T [°C], val [%], abs [bool])
            val = % de aproximación al equilibrio (modos *_eq)
                  o conversión acumulada objetivo en % (modos *_conv)
    """
    F = feed["flow"]
    so2_0 = F * feed["y_so2"]
    o2_0 = F * feed["y_o2"]
    n2_0 = F - so2_0 - o2_0
    Patm = feed["P_bar"] / 1.01325
    st = (so2_0, 0.0, o2_0, n2_0)

    camas, avisos = [], []
    segmentos = [{"state": st, "x0": 0.0}]
    xcum = 0.0
    so3_abs = 0.0
    n = len(lechos)

    for i, b in enumerate(lechos):
        Tin = b["T"] + 273.15
        mode, val = b["mode"], b["val"]
        Hin = H_total(st, Tin)
        xi_ad, _ = xi_eq_adiabatico(st, Tin, Patm)
        aviso = ""

        if mode == "ad_eq":
            xi = xi_ad * val / 100.0
            Tout = solve_T(react(st, xi), Hin)
        elif mode == "iso_eq":
            xi = xi_eq_iso(st, Tin, Patm) * val / 100.0
            Tout = Tin
        else:  # conversión especificada (acumulada)
            xi = (val / 100.0 - xcum) * so2_0
            if xi > st[0] + 1e-9:
                raise ValueError(
                    f"Lecho {i+1}: la conversión objetivo ({val:.1f} %) es mayor "
                    f"que el SO2 disponible.")
            if xi < -1e-9:
                aviso = "conversión menor a la ya alcanzada (reacción inversa)"
            if mode == "ad_conv":
                Tout = solve_T(react(st, xi), Hin)
            else:
                Tout = Tin

        st_out = react(st, xi)
        Q = (H_total(st_out, Tout) - Hin) / 3600.0      # kW (solo ≠0 en isotérmico)
        xi_eq_sal = xi_eq_iso(st, Tout, Patm)
        if mode in ("ad_conv", "iso_conv"):
            ref = xi_ad if mode == "ad_conv" else xi_eq_iso(st, Tin, Patm)
            if xi > ref * (1 + 1e-6) + 1e-12:
                aviso = ("supera el equilibrio: X máx. = "
                         f"{(xcum + ref / so2_0) * 100:.1f} %")

        x_in, x_out = xcum, xcum + xi / so2_0
        X_lecho = xi / st[0] if st[0] > 0 else 0.0
        tot = sum(st_out)
        camas.append({
            "n": i + 1, "mode": mode, "val": val,
            "Tin": Tin - 273.15, "Tout": Tout - 273.15,
            "xi": xi, "X_lecho": X_lecho * 100,
            "x_in": x_in * 100, "x_out": x_out * 100,
            "x_eq": (x_in + xi_eq_sal / so2_0) * 100,
            "Q": Q, "aviso": aviso, "abs": False, "Q_inter": 0.0,
            "Tin_sig": None, "so3_rem": 0.0,
            "st_in": st, "st_out": st_out,
            "y_out": [v / tot * 100 for v in st_out],
            "seg": len(segmentos) - 1,
        })
        if aviso:
            avisos.append(f"Lecho {i+1}: {aviso}")

        xcum = x_out
        st = st_out

        # Absorción intermedia + acondicionamiento térmico hacia el siguiente lecho
        if i < n - 1:
            Tsig = lechos[i + 1]["T"] + 273.15
            if b["abs"]:
                rem = st[1] * eficiencia_abs
                st = (st[0], st[1] - rem, st[2], st[3])
                so3_abs += rem
                camas[-1]["abs"] = True
                camas[-1]["so3_rem"] = rem
                segmentos.append({"state": st, "x0": xcum})
            camas[-1]["Tin_sig"] = Tsig - 273.15
            camas[-1]["Q_inter"] = (H_total(st, Tsig) - H_total(st, Tout)) / 3600.0

    # Absorción final
    rem = st[1] * eficiencia_abs
    so3_abs += rem
    st_f = (st[0], st[1] - rem, st[2], st[3])
    tot_f = sum(st_f)
    resumen = {
        "x_global": xcum * 100,
        "so3_abs_kmol": so3_abs,
        "h2so4_kgh": so3_abs * MM_H2SO4,
        "so2_cola_ppm": st_f[0] / tot_f * 1e6,
        "so2_cola_kgh": st_f[0] * MM_SO2,
        "so3_cola_kgh": st_f[1] * MM_SO3,
    }

    # Curvas de equilibrio por segmento (X acumulada vs T)
    curvas = []
    for k, seg in enumerate(segmentos):
        pts = []
        for Tc in range(350, 751, 5):
            xi_e = xi_eq_iso(seg["state"], Tc + 273.15, Patm)
            pts.append((Tc, (seg["x0"] + xi_e / so2_0) * 100))
        curvas.append(pts)

    return {"feed": dict(feed), "camas": camas, "resumen": resumen,
            "curvas": curvas, "avisos": avisos, "so2_0": so2_0}


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------
def _cama(mode, T, val, abs_=False, ref=None):
    return {"mode": mode, "T": T, "val": val, "abs": abs_, "ref": ref}


PRESETS = {
    "Tesis · R102 (5 lechos, 3+2) — equilibrio adiabático": {
        "so2": 12.0, "o2": 9.0, "P": 1.2, "flow": 7.0, "eff": 100.0,
        "lechos": [
            _cama("ad_eq", 420, 100, False, (615, 60.0)),
            _cama("ad_eq", 450, 100, False, (530, 84.0)),
            _cama("ad_eq", 435, 100, True, (465, 93.0)),
            _cama("ad_eq", 435, 100, False, (460, 98.6)),
            _cama("ad_eq", 425, 100, False, (430, 99.7)),
        ],
    },
    "Tesis · R102 (5 lechos, 3+2) — conversión especificada": {
        "so2": 12.0, "o2": 9.0, "P": 1.2, "flow": 7.0, "eff": 100.0,
        "lechos": [
            _cama("ad_conv", 420, 60.0, False, (615, 60.0)),
            _cama("ad_conv", 450, 84.0, False, (530, 84.0)),
            _cama("ad_conv", 435, 93.0, True, (465, 93.0)),
            _cama("ad_conv", 435, 98.6, False, (460, 98.6)),
            _cama("ad_conv", 425, 99.7, False, (430, 99.7)),
        ],
    },
    "Contacto simple · 4 lechos sin absorción intermedia": {
        "so2": 9.0, "o2": 12.0, "P": 1.2, "flow": 7.0, "eff": 100.0,
        "lechos": [
            _cama("ad_eq", 430, 100), _cama("ad_eq", 470, 100),
            _cama("ad_eq", 450, 100), _cama("ad_eq", 430, 100),
        ],
    },
    "Un solo lecho adiabático": {
        "so2": 12.0, "o2": 9.0, "P": 1.2, "flow": 7.0, "eff": 100.0,
        "lechos": [_cama("ad_eq", 420, 100)],
    },
    "Un solo lecho isotérmico (450 °C)": {
        "so2": 12.0, "o2": 9.0, "P": 1.2, "flow": 7.0, "eff": 100.0,
        "lechos": [_cama("iso_eq", 450, 100)],
    },
}


# ---------------------------------------------------------------------------
# Utilidades de dibujo
# ---------------------------------------------------------------------------
def color_temp(Tc):
    """Azul (≤300 °C) -> amarillo (≈475 °C) -> rojo (≥650 °C)."""
    t = max(0.0, min(1.0, (Tc - 300.0) / 350.0))
    a, b, c = (90, 170, 240), (240, 190, 50), (224, 58, 46)
    if t < 0.5:
        u, p, q = t / 0.5, a, b
    else:
        u, p, q = (t - 0.5) / 0.5, b, c
    r, g, bl = (int(p[k] + (q[k] - p[k]) * u) for k in range(3))
    return f"#{r:02x}{g:02x}{bl:02x}"


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------
class SimuladorConvertidor(tk.Frame):
    MAX_LECHOS = 6

    def __init__(self, master):
        super().__init__(master, bg=BG)
        self.res = None
        self.sel = 0
        self._aplicar_estilo()
        self._panel_izquierdo()
        self._panel_derecho()
        self.cmb_preset.current(0)
        self._cargar_preset()

    # ------------------------------------------------------------- estilo
    def _aplicar_estilo(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=CARD, foreground=TEXTO,
                    padding=(14, 6), font=("Helvetica", 11))
        s.map("TNotebook.Tab", background=[("selected", BOTON)],
              foreground=[("selected", "white")])
        s.configure("TCombobox", fieldbackground=CAMPO, background=BOTON,
                    foreground=TEXTO, arrowcolor=TEXTO,
                    selectbackground=CAMPO, selectforeground=TEXTO)
        s.map("TCombobox", fieldbackground=[("readonly", CAMPO)],
              foreground=[("readonly", TEXTO)])
        s.configure("Treeview", background=CAMPO, fieldbackground=CAMPO,
                    foreground=TEXTO, rowheight=28, borderwidth=0,
                    font=("Helvetica", 10))
        s.configure("Treeview.Heading", background=BOTON, foreground="white",
                    font=("Helvetica", 10, "bold"), relief="flat")
        s.map("Treeview", background=[("selected", BOTON_HOVER)])
        self.option_add("*TCombobox*Listbox.background", CAMPO)
        self.option_add("*TCombobox*Listbox.foreground", TEXTO)
        self.option_add("*TCombobox*Listbox.selectBackground", BOTON_HOVER)

    # ------------------------------------------------------ panel izquierdo
    def _panel_izquierdo(self):
        p = tk.Frame(self, bg=CARD, width=455)
        p.pack(side="left", fill="y", padx=(0, 10))
        p.pack_propagate(False)

        # --- botones (primero, abajo, para que siempre sean visibles)
        bt = tk.Frame(p, bg=CARD)
        bt.pack(side="bottom", fill="x", padx=12, pady=10)
        self._boton(bt, "▶  SIMULAR", self.simular, ACENTO, BG).pack(side="left")
        self._boton(bt, "↺  Restablecer", self._cargar_preset, BOTON, "white").pack(side="left", padx=8)
        self._boton(bt, "Exportar CSV", self.exportar, BOTON, "white").pack(side="left")

        tk.Label(p, text="CONFIGURACIÓN DEL CONVERTIDOR", bg=CARD, fg=ACENTO,
                 font=("Helvetica", 12, "bold")).pack(anchor="w", padx=12, pady=(10, 4))

        self.cmb_preset = ttk.Combobox(p, values=list(PRESETS), state="readonly")
        self.cmb_preset.pack(fill="x", padx=12)
        self.cmb_preset.bind("<<ComboboxSelected>>", lambda e: self._cargar_preset())

        # --- alimentación
        f = tk.Frame(p, bg=CARD)
        f.pack(fill="x", padx=12, pady=(10, 0))
        self.v = {k: tk.StringVar() for k in ("so2", "o2", "P", "flow", "eff")}
        filas = [("SO₂ en la alimentación (% mol)", "so2"),
                 ("O₂ en la alimentación (% mol)", "o2"),
                 ("Presión absoluta (bar)", "P"),
                 ("Flujo total de gas (kmol/h)", "flow"),
                 ("Eficiencia absorción SO₃ (%)", "eff")]
        for r, (txt, k) in enumerate(filas):
            tk.Label(f, text=txt, bg=CARD, fg=TEXTO, anchor="w").grid(
                row=r, column=0, sticky="w", pady=2)
            e = self._entry(f, self.v[k], 9)
            e.grid(row=r, column=1, padx=(10, 0), pady=2)
            self.v[k].trace_add("write", lambda *a: self._actualizar_n2())
        self.lbl_n2 = tk.Label(f, text="", bg=CARD, fg=SUAVE, anchor="w")
        self.lbl_n2.grid(row=len(filas), column=0, columnspan=2, sticky="w")

        # --- lechos
        tk.Frame(p, bg=ACENTO, height=2).pack(fill="x", padx=12, pady=10)
        top = tk.Frame(p, bg=CARD)
        top.pack(fill="x", padx=12)
        tk.Label(top, text="Número de lechos", bg=CARD, fg=TEXTO).pack(side="left")
        self.n_lechos = tk.IntVar(value=5)
        tk.Spinbox(top, from_=1, to=self.MAX_LECHOS, width=3, textvariable=self.n_lechos,
                   command=self._mostrar_filas, bg=CAMPO, fg=TEXTO,
                   buttonbackground=BOTON, insertbackground=TEXTO,
                   relief="flat", justify="center").pack(side="left", padx=10)

        self.tabla = tk.Frame(p, bg=CARD)
        self.tabla.pack(fill="x", padx=12, pady=(8, 0))
        for c, txt in enumerate(["#", "Tipo de reactor", "T ent (°C)", "Valor*", "Abs."]):
            tk.Label(self.tabla, text=txt, bg=CARD, fg=ACENTO,
                     font=("Helvetica", 10, "bold")).grid(row=0, column=c, padx=3, pady=(0, 3))

        self.filas = []
        for i in range(self.MAX_LECHOS):
            mv = tk.StringVar()
            tv = tk.StringVar()
            vv = tk.StringVar()
            av = tk.BooleanVar()
            w = [
                tk.Label(self.tabla, text=str(i + 1), bg=CARD, fg=TEXTO),
                ttk.Combobox(self.tabla, values=list(MODOS), textvariable=mv,
                             state="readonly", width=20),
                self._entry(self.tabla, tv, 7),
                self._entry(self.tabla, vv, 7),
                tk.Checkbutton(self.tabla, variable=av, bg=CARD, activebackground=CARD,
                               selectcolor=CAMPO, fg=TEXTO),
            ]
            self.filas.append({"mv": mv, "tv": tv, "vv": vv, "av": av, "w": w})

        tk.Label(p, justify="left", wraplength=430, bg=CARD, fg=SUAVE,
                 font=("Helvetica", 9),
                 text="* Modos «Equilibrio»: % de aproximación al equilibrio.\n"
                      "   Modos «Conversión»: conversión ACUMULADA objetivo (%).\n"
                      "Abs.: absorber el SO₃ después de ese lecho (absorción intermedia).\n"
                      "Tras el último lecho siempre hay absorción final."
                 ).pack(anchor="w", padx=12, pady=(8, 0))


    def _entry(self, parent, var, w):
        return tk.Entry(parent, textvariable=var, width=w, bg=CAMPO, fg=TEXTO,
                        insertbackground=TEXTO, relief="flat", justify="center",
                        highlightthickness=1, highlightbackground=BOTON,
                        highlightcolor=ACENTO)

    def _boton(self, parent, texto, cmd, bg, fg):
        b = tk.Button(parent, text=texto, command=cmd, bg=bg, fg=fg, relief="flat",
                      cursor="hand2", font=("Helvetica", 10, "bold"), padx=10, pady=5,
                      activebackground=BOTON_HOVER, activeforeground="white")
        return b

    # -------------------------------------------------------- panel derecho
    def _panel_derecho(self):
        nb = ttk.Notebook(self)
        nb.pack(side="left", fill="both", expand=True)

        # Diagrama
        t1 = tk.Frame(nb, bg=BG)
        nb.add(t1, text="  Diagrama del reactor  ")
        self.cv = tk.Canvas(t1, bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self._dibujar())
        self.txt_det = tk.Text(t1, height=10, bg=CAMPO, fg=TEXTO, relief="flat",
                               font=("Courier New", 10), padx=10, pady=6, wrap="word")
        self.txt_det.pack(fill="x")

        # Resultados
        t2 = tk.Frame(nb, bg=BG)
        nb.add(t2, text="  Resultados  ")
        self.lbl_res = tk.Label(t2, bg=BG, fg=ACENTO, font=("Helvetica", 11, "bold"),
                                justify="left", wraplength=760, anchor="w")
        self.lbl_res.pack(fill="x", padx=8, pady=8)
        cols = ("lecho", "tipo", "tin", "tout", "xl", "xa", "xeq", "q", "qi", "tesis")
        enc = ("Lecho", "Tipo", "T ent °C", "T sal °C", "X lecho %", "X acum %",
               "X eq %", "Q lecho kW", "Q interetapa kW", "Tesis (T / X)")
        anchos = (55, 140, 70, 70, 80, 80, 70, 85, 105, 110)
        self.tv = ttk.Treeview(t2, columns=cols, show="headings", height=8)
        for c, e_, w in zip(cols, enc, anchos):
            self.tv.heading(c, text=e_)
            self.tv.column(c, width=w, anchor="center")
        self.tv.pack(fill="x", padx=8)
        self.lbl_avisos = tk.Label(t2, bg=BG, fg="#ff9d6c", justify="left",
                                   wraplength=760, anchor="w")
        self.lbl_avisos.pack(fill="x", padx=8, pady=8)

        # Gráfica
        t3 = tk.Frame(nb, bg=BG)
        nb.add(t3, text="  Conversión vs T  ")
        self.cv_g = tk.Canvas(t3, bg=BG, highlightthickness=0)
        self.cv_g.pack(fill="both", expand=True)
        self.cv_g.bind("<Configure>", lambda e: self._grafica())

        # DWSIM
        t4 = tk.Frame(nb, bg=BG)
        nb.add(t4, text="  Guía DWSIM  ")
        sb = tk.Scrollbar(t4)
        sb.pack(side="right", fill="y")
        self.txt_dw = tk.Text(t4, bg=CAMPO, fg=TEXTO, relief="flat", wrap="word",
                              font=("Courier New", 10), padx=12, pady=10,
                              yscrollcommand=sb.set)
        self.txt_dw.pack(fill="both", expand=True)
        sb.config(command=self.txt_dw.yview)
        self.txt_dw.tag_configure("h", foreground=ACENTO, font=("Courier New", 11, "bold"))

    # ------------------------------------------------------------- lógica UI
    def _actualizar_n2(self):
        try:
            n2 = 100 - float(self.v["so2"].get().replace(",", ".")) \
                 - float(self.v["o2"].get().replace(",", "."))
            self.lbl_n2.config(text=f"N₂ (balance): {n2:.1f} % mol")
        except ValueError:
            self.lbl_n2.config(text="N₂ (balance): —")

    def _mostrar_filas(self):
        try:
            n = max(1, min(self.MAX_LECHOS, int(self.n_lechos.get())))
        except (ValueError, tk.TclError):
            n = 1
        for i, fila in enumerate(self.filas):
            for c, w in enumerate(fila["w"]):
                if i < n:
                    w.grid(row=i + 1, column=c, padx=3, pady=2)
                else:
                    w.grid_remove()
            ultimo = (i == n - 1)
            if ultimo:
                fila["av"].set(False)
            fila["w"][4].config(state="disabled" if ultimo else "normal")

    def _cargar_preset(self):
        pr = PRESETS[self.cmb_preset.get()]
        self.v["so2"].set(str(pr["so2"]))
        self.v["o2"].set(str(pr["o2"]))
        self.v["P"].set(str(pr["P"]))
        self.v["flow"].set(str(pr["flow"]))
        self.v["eff"].set(str(pr["eff"]))
        self.n_lechos.set(len(pr["lechos"]))
        self.refs = [b.get("ref") for b in pr["lechos"]]
        for i, fila in enumerate(self.filas):
            if i < len(pr["lechos"]):
                b = pr["lechos"][i]
                fila["mv"].set(MODO_TXT[b["mode"]])
                fila["tv"].set(str(b["T"]))
                fila["vv"].set(str(b["val"]))
                fila["av"].set(b["abs"])
            else:
                fila["mv"].set(MODO_TXT["ad_eq"])
                fila["tv"].set("450")
                fila["vv"].set("100")
                fila["av"].set(False)
        self._mostrar_filas()
        self.sel = 0
        self.simular()

    @staticmethod
    def _num(txt, nombre, lo=None, hi=None):
        try:
            v = float(str(txt).replace(",", "."))
        except ValueError:
            raise ValueError(f"«{nombre}» no es un número válido.")
        if lo is not None and v < lo:
            raise ValueError(f"«{nombre}» debe ser ≥ {lo}.")
        if hi is not None and v > hi:
            raise ValueError(f"«{nombre}» debe ser ≤ {hi}.")
        return v

    def _leer(self):
        y_so2 = self._num(self.v["so2"].get(), "SO₂ (%)", 0.1, 50) / 100
        y_o2 = self._num(self.v["o2"].get(), "O₂ (%)", 0.1, 60) / 100
        if y_so2 + y_o2 >= 1:
            raise ValueError("SO₂ + O₂ debe ser menor al 100 %.")
        feed = {"y_so2": y_so2, "y_o2": y_o2,
                "P_bar": self._num(self.v["P"].get(), "Presión", 0.2, 50),
                "flow": self._num(self.v["flow"].get(), "Flujo", 0.001)}
        eff = self._num(self.v["eff"].get(), "Eficiencia de absorción", 0, 100) / 100
        n = int(self.n_lechos.get())
        lechos = []
        for i in range(n):
            f = self.filas[i]
            mode = MODOS[f["mv"].get()]
            T = self._num(f["tv"].get(), f"T entrada lecho {i+1}", 150, 800)
            val = self._num(f["vv"].get(), f"Valor lecho {i+1}", 0, 100)
            lechos.append({"mode": mode, "T": T, "val": val,
                           "abs": bool(f["av"].get()) and i < n - 1})
        return feed, lechos, eff

    def simular(self):
        try:
            feed, lechos, eff = self._leer()
            self.res = simular(feed, lechos, eff)
        except (ValueError, tk.TclError) as e:
            messagebox.showerror("Datos no válidos", str(e))
            return
        self.sel = min(self.sel, len(self.res["camas"]) - 1)
        self._llenar_tabla()
        self._dibujar()
        self._grafica()
        self._detalle()
        self._texto_dwsim()

    # ------------------------------------------------------------- tabla
    def _llenar_tabla(self):
        for r in self.tv.get_children():
            self.tv.delete(r)
        for c in self.res["camas"]:
            ref = self.refs[c["n"] - 1] if c["n"] - 1 < len(self.refs) else None
            ref_t = f"{ref[0]} °C / {ref[1]} %" if ref else "—"
            self.tv.insert("", "end", values=(
                c["n"], MODO_TXT[c["mode"]], f"{c['Tin']:.0f}", f"{c['Tout']:.0f}",
                f"{c['X_lecho']:.1f}", f"{c['x_out']:.2f}", f"{c['x_eq']:.1f}",
                f"{c['Q']:+.1f}" if c["mode"].startswith("iso") else "0 (adiab.)",
                f"{c['Q_inter']:+.1f}" if c["Tin_sig"] is not None else "—", ref_t))
        r = self.res["resumen"]
        self.lbl_res.config(text=(
            f"Conversión global de SO₂: {r['x_global']:.2f} %     "
            f"H₂SO₄ equivalente (100 %): {r['h2so4_kgh']:.1f} kg/h     "
            f"SO₂ en gas de cola: {r['so2_cola_ppm']:.0f} ppmv "
            f"({r['so2_cola_kgh']:.2f} kg/h)"))
        self.lbl_avisos.config(
            text=("⚠ " + "\n⚠ ".join(self.res["avisos"])) if self.res["avisos"] else "")

    # ----------------------------------------------------------- diagrama
    def _dibujar(self):
        c = self.cv
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 60 or H < 60:
            return
        if not self.res:
            c.create_text(W / 2, H / 2, text="Pulsa «SIMULAR»", fill=SUAVE,
                          font=("Helvetica", 14))
            return
        camas = self.res["camas"]
        n = len(camas)
        f = self.res["feed"]
        top, bot = 64, 60
        gap = 46 if n <= 5 else 36
        bh = max(30, min(78, (H - top - bot - (n - 1) * gap) / n))
        cx = W * 0.42
        bw = min(230, W * 0.34)
        x0, x1 = cx - bw / 2, cx + bw / 2

        c.create_text(cx, 14, fill=TEXTO, font=("Helvetica", 10, "bold"),
                      text=(f"Alimentación · {f['y_so2']*100:.1f} % SO₂ · "
                            f"{f['y_o2']*100:.1f} % O₂ · {f['flow']:.2f} kmol/h · "
                            f"{f['P_bar']:.2f} bar"))
        c.create_line(cx, 28, cx, top, fill=SUAVE, width=2, arrow="last")

        for i, b in enumerate(camas):
            yt = top + i * (bh + gap)
            yb = yt + bh
            col = color_temp(b["Tout"])
            tag = f"bed{i}"
            c.create_rectangle(x0, yt, x1, yb, fill=col, tags=tag,
                               outline=ACENTO if i == self.sel else "#0d1a26",
                               width=4 if i == self.sel else 2)
            c.create_text(cx, yt + bh * 0.28, text=f"Lecho {b['n']}", tags=tag,
                          fill=BG, font=("Helvetica", 11, "bold"))
            c.create_text(cx, yt + bh * 0.52, tags=tag, fill=BG, font=("Helvetica", 10),
                          text=f"{b['Tin']:.0f} → {b['Tout']:.0f} °C")
            if bh >= 56:
                c.create_text(cx, yt + bh * 0.76, tags=tag, fill=BG,
                              font=("Helvetica", 10, "bold"),
                              text=f"X acum. {b['x_out']:.1f} %")
            # barra de conversión
            c.create_rectangle(x0, yb - 6, x0 + bw * b["x_out"] / 100, yb,
                               fill=BG, outline="", tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda e, k=i: self._seleccionar(k))
            c.tag_bind(tag, "<Enter>", lambda e: c.config(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.config(cursor=""))

            if i < n - 1:
                ym = yb + gap / 2
                c.create_line(cx, yb, cx, yb + gap, fill=SUAVE, width=2, arrow="last")
                c.create_oval(cx - 11, ym - 11, cx + 11, ym + 11, fill=CARD, outline=SUAVE)
                c.create_text(cx, ym, text="E", fill=TEXTO, font=("Helvetica", 9, "bold"))
                c.create_text(cx - 18, ym, anchor="e", fill=SUAVE, font=("Helvetica", 9),
                              text=f"{b['Tout']:.0f} → {b['Tin_sig']:.0f} °C\n"
                                   f"Q = {b['Q_inter']:+.1f} kW")
                if b["abs"]:
                    xa0, xa1 = x1 + 70, x1 + 70 + 150
                    c.create_line(cx + 11, ym, xa0, ym, fill=ACENTO, dash=(4, 3), arrow="last")
                    c.create_rectangle(xa0, ym - 24, xa1, ym + 24, fill=CARD, outline=ACENTO, width=2)
                    c.create_text((xa0 + xa1) / 2, ym, fill=ACENTO, font=("Helvetica", 9, "bold"),
                                  text=f"Absorbedor SO₃\n−{b['so3_rem']:.3f} kmol/h")
        yb = top + (n - 1) * (bh + gap) + bh
        c.create_line(cx, yb, cx, yb + 22, fill=SUAVE, width=2, arrow="last")
        r = self.res["resumen"]
        c.create_text(cx, yb + 40, fill=TEXTO, font=("Helvetica", 10, "bold"),
                      text=(f"Absorción final · conversión global {r['x_global']:.2f} % · "
                            f"SO₂ en cola {r['so2_cola_ppm']:.0f} ppmv"))

    def _seleccionar(self, i):
        self.sel = i
        self._dibujar()
        self._detalle()

    def _detalle(self):
        t = self.txt_det
        t.config(state="normal")
        t.delete("1.0", "end")
        if not self.res:
            return
        b = self.res["camas"][self.sel]
        s = b["st_in"]
        tot = sum(s)
        ent = "   ".join(f"{sp} {v/tot*100:5.2f} %" for sp, v in zip(ESPECIES, s))
        sal = "   ".join(f"{sp} {v:5.2f} %" for sp, v in zip(ESPECIES, b["y_out"]))
        tipo, modo = MODO_DWSIM[b["mode"]]
        t.insert("end",
                 f"LECHO {b['n']}  ·  {MODO_TXT[b['mode']]}   (DWSIM: {tipo}, {modo})\n"
                 f"Entrada  {b['Tin']:.1f} °C │ {ent}\n"
                 f"Salida   {b['Tout']:.1f} °C │ {sal}\n"
                 f"Conversión del lecho {b['X_lecho']:.2f} %  ·  acumulada {b['x_in']:.2f} → "
                 f"{b['x_out']:.2f} %  ·  equilibrio a T salida: {b['x_eq']:.2f} %\n"
                 f"Avance de reacción {b['xi']:.4f} kmol/h SO₂→SO₃"
                 + (f"  ·  Q = {b['Q']:+.1f} kW" if b["mode"].startswith("iso") else "")
                 + (f"\n⚠ {b['aviso']}" if b["aviso"] else "")
                 + "\n(Haz clic en otro lecho del diagrama para ver su detalle)")
        t.config(state="disabled")

    # ------------------------------------------------------------ gráfica
    def _grafica(self):
        c = self.cv_g
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if not self.res or W < 120 or H < 120:
            return
        ml, mr, mt, mb = 66, 26, 48, 56
        tmin, tmax = 350, 750

        def px(T):
            return ml + (T - tmin) / (tmax - tmin) * (W - ml - mr)

        def py(X):
            return H - mb - (X / 100.0) * (H - mt - mb)

        c.create_text(W / 2, 18, fill=TEXTO, font=("Helvetica", 12, "bold"),
                      text="Conversión acumulada de SO₂ vs temperatura")
        for T in range(tmin, tmax + 1, 50):
            c.create_line(px(T), mt, px(T), H - mb, fill="#24394c")
            c.create_text(px(T), H - mb + 14, text=str(T), fill=SUAVE, font=("Helvetica", 9))
        for X in range(0, 101, 10):
            c.create_line(ml, py(X), W - mr, py(X), fill="#24394c")
            c.create_text(ml - 8, py(X), text=str(X), fill=SUAVE, anchor="e",
                          font=("Helvetica", 9))
        c.create_rectangle(ml, mt, W - mr, H - mb, outline=SUAVE)
        c.create_text(W / 2, H - 14, text="Temperatura (°C)", fill=TEXTO)
        c.create_text(16, H / 2, text="X acumulada (%)", fill=TEXTO, angle=90)

        paleta = ["#5fd3a4", "#c28cf0", "#6cb6ff", "#ff8c69"]
        for k, pts in enumerate(self.res["curvas"]):
            xy = []
            for T, X in pts:
                xy += [px(T), py(max(0, min(100, X)))]
            c.create_line(*xy, fill=paleta[k % 4], width=2, dash=(6, 3))
            lx, ly = xy[-2], xy[-1]
            c.create_text(lx - 4, ly - 10, anchor="e", fill=paleta[k % 4],
                          font=("Helvetica", 9), text=f"Equilibrio (tramo {k+1})")

        for b in self.res["camas"]:
            xa, ya, xb, yb = px(b["Tin"]), py(b["x_in"]), px(b["Tout"]), py(b["x_out"])
            c.create_line(xa, ya, xb, yb, fill=ACENTO, width=3)
            c.create_oval(xa - 4, ya - 4, xa + 4, ya + 4, fill=ACENTO, outline="")
            c.create_oval(xb - 5, yb - 5, xb + 5, yb + 5, fill=color_temp(b["Tout"]),
                          outline=ACENTO, width=2)
            c.create_text(xb + 8, yb + 2, anchor="w", fill=TEXTO, text=f"L{b['n']}",
                          font=("Helvetica", 10, "bold"))
            if b["Tin_sig"] is not None:
                c.create_line(xb, yb, px(b["Tin_sig"]), yb, fill=SUAVE, dash=(3, 3))
        c.create_text(ml + 10, mt + 12, anchor="w", fill=ACENTO, font=("Helvetica", 9),
                      text="━ operación de cada lecho   ┅ enfriamiento entre lechos   "
                           "┅ curvas de equilibrio")

    # --------------------------------------------------------------- DWSIM
    def _texto_dwsim(self):
        t = self.txt_dw
        t.config(state="normal")
        t.delete("1.0", "end")

        def h(txt):
            t.insert("end", txt + "\n", "h")

        def p(txt=""):
            t.insert("end", txt + "\n")

        h("CÓMO ARMAR ESTE TREN DE LECHOS EN DWSIM")
        p("(Los nombres de menús pueden variar un poco según la versión.)")
        p()
        h("1. Compuestos y paquete de propiedades")
        p("• Sulfur dioxide, Sulfur trioxide, Oxygen, Nitrogen (y Sulfuric acid + Water")
        p("  si vas a modelar los absorbedores C102/C103).")
        p("• Paquete: Peng-Robinson para el tren de gases del convertidor.")
        p("  Para las torres con H2SO4 al 98 % usa un paquete de actividad (NRTL)")
        p("  o, más simple, un Component Separator que retire el SO3.")
        p("• Unidades: °C, bar, kmol/h.")
        p()
        h("2. Reacciones (Settings → Chemical Reactions)")
        p("• Reacción de EQUILIBRIO:  SO2 (−1) + O2 (−0.5) → SO3 (+1)")
        p("  Base: presión parcial.  Keq = 10^(4905.5/T − 4.6455)   [T en K, atm^-1/2]")
        p("  (o ‘calculada por Gibbs’; debe coincidir con la correlación en ~1-3 %).")
        p("• Reacción de CONVERSIÓN:  la misma estequiometría, compuesto base SO2.")
        p("• Crea un Reaction Set con cada una.")
        p()
        h("3. Equipos")
        p("• Corriente de alimentación con la composición/T/P/flujo de la pestaña izquierda.")
        p("• Un reactor por lecho, según el tipo elegido (ver fichas abajo).")
        p("• Entre lechos: Cooler/Heater con T de salida = T de entrada del siguiente lecho.")
        p("• Donde marques «Abs.»: Component Separator que retire 100 % del SO3.")
        p()
        h("4. Validación")
        p("• Compara T de salida, X del lecho y X acumulada con la pestaña Resultados.")
        p("• Diferencias de pocos kelvin se deben al paquete de propiedades (Cp reales).")
        p("• En DWSIM el Conversion Reactor usa la conversión del lecho (X lecho),")
        p("  NO la acumulada. El Equilibrium Reactor llega al 100 % del equilibrio;")
        p("  si usaste una aproximación < 100 %, usa Conversion con el X lecho calculado.")
        p()
        if not self.res:
            t.config(state="disabled")
            return
        f = self.res["feed"]
        h("FICHAS POR LECHO (valores para DWSIM)")
        p(f"Alimentación: {f['flow']:.3f} kmol/h  ·  {f['P_bar']:.2f} bar  ·  "
          f"SO2 {f['y_so2']:.4f}  O2 {f['y_o2']:.4f}  N2 {1-f['y_so2']-f['y_o2']:.4f} (fracc. mol)")
        p()
        for b in self.res["camas"]:
            s = b["st_in"]
            tot = sum(s)
            tipo, modo = MODO_DWSIM[b["mode"]]
            p(f"── LECHO {b['n']} ─────────────────────────────")
            p(f"  Equipo: {tipo}   ·   Calculation mode: {modo}")
            p(f"  Entrada: T = {b['Tin']:.1f} °C   P = {f['P_bar']:.2f} bar   flujo = {tot:.3f} kmol/h")
            p("  Fracciones molares: " + "  ".join(
                f"{sp} {v/tot:.4f}" for sp, v in zip(ESPECIES, s)))
            if tipo == "Conversion Reactor":
                p(f"  Conversión (base SO2): {b['X_lecho']:.2f} %")
            if modo == "Isothermic":
                p(f"  Carga térmica esperada: {b['Q']:+.1f} kW")
            p(f"  Resultado esperado: T salida = {b['Tout']:.1f} °C   X acumulada = {b['x_out']:.2f} %")
            if b["Tin_sig"] is not None:
                p(f"  → Cooler/Heater a {b['Tin_sig']:.1f} °C (Q ≈ {b['Q_inter']:+.1f} kW)"
                  + ("  → luego Component Separator (−SO3)" if b["abs"] else ""))
            p()
        t.config(state="disabled")

    # ------------------------------------------------------------- exportar
    def exportar(self):
        if not self.res:
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv",
                                            initialfile="resultados_convertidor.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["Lecho", "Tipo", "T_ent_C", "T_sal_C", "X_lecho_%", "X_acum_%",
                        "X_eq_%", "Q_lecho_kW", "Q_interetapa_kW"])
            for b in self.res["camas"]:
                w.writerow([b["n"], MODO_TXT[b["mode"]], f"{b['Tin']:.1f}", f"{b['Tout']:.1f}",
                            f"{b['X_lecho']:.2f}", f"{b['x_out']:.2f}", f"{b['x_eq']:.2f}",
                            f"{b['Q']:.2f}", f"{b['Q_inter']:.2f}"])
        messagebox.showinfo("Exportado", "Resultados guardados correctamente.")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Botón "Regresar al menú" (archivo compartido boton_menu.py)
    try:
        from boton_menu import agregar_boton_menu
    except ImportError:  # si falta boton_menu.py, el simulador corre igual
        def agregar_boton_menu(*args, **kwargs):
            pass

    root = tk.Tk()
    root.title("Simulador del convertidor catalítico SO₂ → SO₃")
    root.geometry("1250x760")
    root.configure(bg=BG)
    SimuladorConvertidor(root).pack(fill="both", expand=True, padx=10, pady=10)
    agregar_boton_menu(root, "Etapa 3 · Oxidación catalítica del SO₂")
    root.mainloop()