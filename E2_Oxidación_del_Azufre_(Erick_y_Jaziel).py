import csv
import math
import tkinter as tk
from collections import deque
from tkinter import ttk, filedialog, messagebox

# ----------------------------------------------------------------------------
# 1. DATOS TERMODINÁMICOS
# ----------------------------------------------------------------------------
M_S, M_O2, M_N2, M_SO2 = 32.06, 31.998, 28.014, 64.064       # g/mol
X_O2_AIRE = 0.21                                              # aire seco
M_AIRE = X_O2_AIRE * M_O2 + (1 - X_O2_AIRE) * M_N2            # g/mol
DH_RXN = 296840.0        # J/mol SO2 (S + O2 -> SO2, 298 K) exotérmica

# Coeficientes de Shomate (NIST): cp [J/mol K] = A + B t + C t^2 + D t^3 + E/t^2
# con t = T[K]/1000. Cada tramo: (T_min, T_max, [A, B, C, D, E])
SHOMATE = {
    "N2": [(100, 500, [28.98641, 1.853978, -9.647459, 16.63537, 0.000117]),
           (500, 2000, [19.50583, 19.88705, -8.598535, 1.369784, 0.527601]),
           (2000, 6000, [35.51872, 1.128728, -0.196103, 0.014662, -4.553760])],
    "O2": [(100, 700, [31.32234, -20.23531, 57.86644, -36.50624, -0.007374]),
           (700, 2000, [30.03235, 8.772972, -3.988133, 0.788313, -0.741599]),
           (2000, 6000, [20.91111, 10.72071, -2.020498, 0.146449, 9.245722])],
    "SO2": [(100, 1200, [21.43049, 74.35094, -57.75217, 16.35534, 0.086731]),
            (1200, 6000, [57.48188, 1.009328, -0.076290, 0.005174, -4.045401])],
}
T_MAX_TAB = 3500


def _cp(sp, T):
    tramos = SHOMATE[sp]
    for lo, hi, (A, B, C, D, E) in tramos:
        if T <= hi or (lo, hi) == (tramos[-1][0], tramos[-1][1]):
            t = T / 1000.0
            return A + B * t + C * t * t + D * t ** 3 + E / (t * t)


def _tabla_entalpia(sp):
    """H(T) - H(298.15 K) en J/mol, tabulada cada 1 K (integración de cp)."""
    tab = [0.0] * (T_MAX_TAB + 2)
    acc = 0.0
    for T in range(299, T_MAX_TAB + 2):
        acc += _cp(sp, T - 0.5)
        tab[T] = acc
    acc = 0.0
    for T in range(297, 99, -1):
        acc -= _cp(sp, T + 0.5)
        tab[T] = acc
    return tab


_H = {sp: _tabla_entalpia(sp) for sp in SHOMATE}


def entalpia(sp, T_K):
    T_K = max(101.0, min(T_K, T_MAX_TAB - 1))
    i = int(T_K)
    f = T_K - i
    return _H[sp][i] * (1 - f) + _H[sp][i + 1] * f


def entalpia_azufre_liq(T_C):
    """Entalpía sensible del azufre respecto a S rómbico a 25 °C [J/mol].
    (sólido hasta fusión ~115 °C + calor de fusión + líquido). Aproximación."""
    T = T_C + 273.15
    if T <= 388.0:
        return 23.0 * (T - 298.15)
    return 23.0 * (388.0 - 298.15) + 1720.0 + 33.0 * (T - 388.0)


# Tabla de vapor saturado: P[MPa] -> (Tsat °C, hf kJ/kg, hfg kJ/kg)
TABLA_VAPOR = [
    (0.5, 151.83, 640.1, 2108.0), (1.0, 179.88, 762.5, 2014.6),
    (2.0, 212.38, 908.5, 1889.8), (3.0, 233.85, 1008.3, 1795.7),
    (4.0, 250.35, 1087.4, 1713.5), (5.0, 263.94, 1154.5, 1639.7),
    (6.0, 275.59, 1213.9, 1570.9), (8.0, 295.01, 1316.6, 1441.3),
    (10.0, 311.00, 1407.9, 1319.7),
]


def vapor_saturado(P):
    """Interpolación lineal de (Tsat, hf, hfg) a la presión P [MPa]."""
    P = max(TABLA_VAPOR[0][0], min(P, TABLA_VAPOR[-1][0]))
    for a, b in zip(TABLA_VAPOR, TABLA_VAPOR[1:]):
        if a[0] <= P <= b[0]:
            f = (P - a[0]) / (b[0] - a[0])
            return tuple(a[k] + f * (b[k] - a[k]) for k in (1, 2, 3))
    return TABLA_VAPOR[-1][1:]


# ----------------------------------------------------------------------------
# 2. MODELO DE PROCESO (estado estacionario)
# ----------------------------------------------------------------------------
def reactor_R101(S_kgh, aire_kgh, T_S, T_aire, perdidas):
    """Combustión adiabática de azufre. Devuelve dict con balance y T de salida."""
    nS = S_kgh / M_S                      # kmol/h
    n_aire = aire_kgh / M_AIRE            # kmol/h
    nO2_in = X_O2_AIRE * n_aire
    nN2 = (1 - X_O2_AIRE) * n_aire
    react = min(nS, nO2_in)               # kmol/h de S que reaccionan
    S_sin_quemar = nS - react
    nO2_out = nO2_in - react
    nSO2 = react
    n_tot = nO2_out + nN2 + nSO2

    # Energía (kmol/h * J/mol = kJ/... se mantienen unidades consistentes)
    entrada = (nS * entalpia_azufre_liq(T_S)
               + nO2_in * entalpia("O2", T_aire + 273.15)
               + nN2 * entalpia("N2", T_aire + 273.15)
               + react * DH_RXN * (1.0 - perdidas))
    lo, hi = 300.0, T_MAX_TAB - 5.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        salida = (nO2_out * entalpia("O2", mid) + nN2 * entalpia("N2", mid)
                  + nSO2 * entalpia("SO2", mid))
        if salida > entrada:
            hi = mid
        else:
            lo = mid
    T_out = 0.5 * (lo + hi) - 273.15
    if n_tot <= 0:
        n_tot = 1e-9
    return {
        "T": T_out,
        "nS": nS, "n_aire": n_aire, "react": react, "S_sin_quemar": S_sin_quemar,
        "n": {"SO2": nSO2, "O2": nO2_out, "N2": nN2}, "n_tot": n_tot,
        "y": {"SO2": nSO2 / n_tot, "O2": nO2_out / n_tot, "N2": nN2 / n_tot},
        "m": {"SO2": nSO2 * M_SO2, "O2": nO2_out * M_O2, "N2": nN2 * M_N2},  # kg/h
        "Q_rxn_kW": react * DH_RXN / 3600.0,       # kmol/h * J/mol -> kW
        "O2_consumido_kgh": react * M_O2,
    }


def intercambiador_E101(res, T_in, T_out, P_vapor, T_agua):
    """Enfría el gas de T_in a T_out generando vapor saturado a P_vapor [MPa]."""
    T_out = min(T_out, T_in)
    Q = 0.0   # kJ/h
    for sp in ("SO2", "O2", "N2"):
        Q += res["n"][sp] * (entalpia(sp, T_in + 273.15) - entalpia(sp, T_out + 273.15))
    Q_kW = Q / 3600.0
    Tsat, hf, hfg = vapor_saturado(P_vapor)
    h_agua = 4.19 * T_agua                    # kJ/kg (agua líquida)
    dh = (hf + hfg) - h_agua                  # agua de alimentación -> vapor sat.
    m_vapor = Q / dh if dh > 0 else 0.0       # kg/h
    return {"Q_kW": Q_kW, "m_vapor": m_vapor, "Tsat": Tsat, "T_out": T_out,
            "aproximacion": T_out - Tsat}


# ----------------------------------------------------------------------------
# 3. DINÁMICA (primer orden)
# ----------------------------------------------------------------------------
class Simulador:
    TAU_FLUJO = 8.0        # s, respuesta de válvulas/flujos
    TAU_REACTOR = 45.0     # s, inercia térmica del reactor (refractario)
    TAU_E101 = 25.0        # s, inercia del intercambiador
    VENTANA = 600.0        # s de historia mostrados

    def __init__(self):
        self.reset()

    def reset(self, T0=250.0):
        self.t = 0.0
        self.Fs = None
        self.Fa = None
        self.TR = T0
        self.TE = T0
        self.hist = deque()
        self.ultimo = None

    def paso(self, dt, p):
        if self.Fs is None:
            self.Fs, self.Fa = p["S"], p["aire"]
        self.Fs += (p["S"] - self.Fs) * min(1.0, dt / self.TAU_FLUJO)
        self.Fa += (p["aire"] - self.Fa) * min(1.0, dt / self.TAU_FLUJO)
        ss = reactor_R101(self.Fs, self.Fa, p["T_S"], p["T_aire"], p["perdidas"])
        self.TR += (ss["T"] - self.TR) * min(1.0, dt / self.TAU_REACTOR)
        self.TE += (p["T_E101"] - self.TE) * min(1.0, dt / self.TAU_E101)
        te_efectiva = min(self.TE, self.TR)
        e101 = intercambiador_E101(ss, self.TR, te_efectiva, p["P_vapor"], p["T_agua"])
        self.t += dt
        self.ultimo = {"R101": ss, "E101": e101, "TR": self.TR, "TE": te_efectiva,
                       "Fs": self.Fs, "Fa": self.Fa, "T_ss": ss["T"]}
        self.hist.append((self.t, self.TR, te_efectiva, ss["y"]["SO2"] * 100,
                          e101["m_vapor"], ss["T"]))
        while self.hist and self.hist[0][0] < self.t - self.VENTANA:
            self.hist.popleft()
        return self.ultimo


# ----------------------------------------------------------------------------
# 4. COMPONENTES GRÁFICOS
# ----------------------------------------------------------------------------
def color_temperatura(T):
    """Escala de color (azul -> naranja -> rojo -> amarillo) según T [°C]."""
    puntos = [(25, (70, 110, 200)), (300, (90, 160, 160)), (600, (240, 170, 60)),
              (900, (235, 100, 40)), (1200, (215, 40, 30)), (1400, (255, 220, 80))]
    if T <= puntos[0][0]:
        r, g, b = puntos[0][1]
    elif T >= puntos[-1][0]:
        r, g, b = puntos[-1][1]
    else:
        for (t0, c0), (t1, c1) in zip(puntos, puntos[1:]):
            if t0 <= T <= t1:
                f = (T - t0) / (t1 - t0)
                r, g, b = (int(c0[k] + f * (c1[k] - c0[k])) for k in range(3))
                break
    return "#%02x%02x%02x" % (r, g, b)


class Grafica(tk.Canvas):
    """Gráfica de líneas simple dibujada sobre Canvas (sin dependencias)."""

    def __init__(self, master, titulo, ylabel, xlabel="tiempo [s]", **kw):
        super().__init__(master, bg="white", highlightthickness=1,
                         highlightbackground="#bbbbbb", **kw)
        self.titulo, self.ylabel, self.xlabel = titulo, ylabel, xlabel

    def dibujar(self, series, ylim=None, xlim=None, puntos=None, lineas_h=None):
        self.delete("all")
        w = max(self.winfo_width(), 300)
        h = max(self.winfo_height(), 150)
        L, R, T, B = 62, 14, 26, 38
        self.create_text(w / 2, 12, text=self.titulo, font=("Segoe UI", 10, "bold"))
        xs_all = [x for s in series for x in s[2]]
        ys_all = [y for s in series for y in s[3]]
        if puntos:
            xs_all += [p[0] for p in puntos]
            ys_all += [p[1] for p in puntos]
        if not xs_all:
            return
        x0, x1 = xlim if xlim else (min(xs_all), max(xs_all))
        if x1 - x0 < 1e-9:
            x1 = x0 + 1
        if ylim:
            y0, y1 = ylim
        else:
            y0, y1 = min(ys_all), max(ys_all)
            pad = max((y1 - y0) * 0.1, 1.0)
            y0, y1 = y0 - pad, y1 + pad
        px = lambda x: L + (x - x0) / (x1 - x0) * (w - L - R)
        py = lambda y: h - B - (y - y0) / (y1 - y0) * (h - T - B)
        # rejilla y ejes
        for i in range(6):
            yv = y0 + (y1 - y0) * i / 5
            self.create_line(L, py(yv), w - R, py(yv), fill="#e6e6e6")
            self.create_text(L - 5, py(yv), text="%.0f" % yv if abs(y1 - y0) > 8
                             else "%.1f" % yv, anchor="e", font=("Segoe UI", 8))
        for i in range(6):
            xv = x0 + (x1 - x0) * i / 5
            self.create_line(px(xv), T, px(xv), h - B, fill="#f0f0f0")
            self.create_text(px(xv), h - B + 12, text="%.0f" % xv if x1 - x0 > 8
                             else "%.1f" % xv, font=("Segoe UI", 8))
        self.create_rectangle(L, T, w - R, h - B, outline="#888888")
        self.create_text(w / 2, h - 8, text=self.xlabel, font=("Segoe UI", 8))
        self.create_text(12, h / 2, text=self.ylabel, angle=90, font=("Segoe UI", 8))
        if lineas_h:
            for valor, col, txt in lineas_h:
                if y0 <= valor <= y1:
                    self.create_line(L, py(valor), w - R, py(valor), fill=col, dash=(5, 3))
                    self.create_text(w - R - 4, py(valor) - 8, text=txt, anchor="e",
                                     fill=col, font=("Segoe UI", 8))
        lx = L + 8
        for nombre, col, xs, ys in series:
            if len(xs) > 1:
                pts = []
                for x, y in zip(xs, ys):
                    pts += [px(x), py(max(y0, min(y1, y)))]
                self.create_line(*pts, fill=col, width=2, smooth=False)
            self.create_line(lx, T + 10, lx + 18, T + 10, fill=col, width=2)
            self.create_text(lx + 22, T + 10, text=nombre, anchor="w", font=("Segoe UI", 8))
            lx += 30 + 6.2 * len(nombre)
        if puntos:
            for x, y, col, txt in puntos:
                self.create_oval(px(x) - 5, py(y) - 5, px(x) + 5, py(y) + 5,
                                 fill=col, outline="black")
                self.create_text(px(x) + 8, py(y) - 10, text=txt, anchor="w",
                                 fill=col, font=("Segoe UI", 8, "bold"))


# ----------------------------------------------------------------------------
# 5. APLICACIÓN PRINCIPAL
# ----------------------------------------------------------------------------
class App(tk.Tk):
    TICK_MS = 100

    def __init__(self):
        super().__init__()
        self.title("Simulador Etapa 2 - Oxidación del azufre (R101 + E101)")
        self.geometry("1320x840")
        self.minsize(1150, 720)
        self.sim = Simulador()
        self.corriendo = False
        self.fase = 0.0
        self.var = {}
        self._crear_estilos()
        self._crear_controles()
        self._crear_area_derecha()
        self.cargar_preset("texto")
        self.after(self.TICK_MS, self._bucle)

    # ------------------------------------------------------------------ UI
    def _crear_estilos(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        st.configure("Big.TButton", font=("Segoe UI", 10, "bold"), padding=6)

    def _slider(self, parent, clave, texto, desde, hasta, paso, inicial, unidad):
        v = tk.DoubleVar(value=inicial)
        self.var[clave] = v
        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=2)
        ttk.Label(fila, text=texto, width=24).pack(side="left")
        lbl = ttk.Label(fila, text="", width=12, anchor="e", font=("Consolas", 9, "bold"))
        lbl.pack(side="right")
        sc = tk.Scale(parent, from_=desde, to=hasta, resolution=paso, orient="horizontal",
                      variable=v, showvalue=False, length=270, sliderlength=16,
                      command=lambda _=None: self._act_etiqueta(clave, unidad, lbl))
        sc.pack(fill="x")
        v._lbl = lbl
        v._unidad = unidad
        self._act_etiqueta(clave, unidad, lbl)

    def _act_etiqueta(self, clave, unidad, lbl):
        v = self.var[clave].get()
        lbl.config(text=("%.2f %s" % (v, unidad)) if abs(v) < 10 else ("%.1f %s" % (v, unidad)))
        if hasattr(self, "tab_sens"):
            self._sens_pendiente = True

    def _crear_controles(self):
        panel = ttk.Frame(self, padding=8)
        panel.pack(side="left", fill="y")
        f1 = ttk.LabelFrame(panel, text=" Alimentación a R101 ", padding=6)
        f1.pack(fill="x")
        self._slider(f1, "S", "Flujo de azufre", 5, 60, 0.1, 24.7, "kg/h")
        self._slider(f1, "aire", "Flujo de aire seco", 50, 400, 0.5, 185.8, "kg/h")
        self._slider(f1, "T_S", "T azufre (spray)", 120, 160, 1, 138, "°C")
        self._slider(f1, "T_aire", "T aire (salida K101)", 20, 250, 1, 116, "°C")
        self._slider(f1, "perdidas", "Pérdidas de calor", 0, 10, 0.1, 0.0, "%")
        f2 = ttk.LabelFrame(panel, text=" Intercambiador E101 ", padding=6)
        f2.pack(fill="x", pady=(8, 0))
        self._slider(f2, "T_E101", "T salida gas (setpoint)", 300, 600, 1, 420, "°C")
        self._slider(f2, "P_vapor", "Presión del vapor", 1.0, 8.0, 0.1, 4.1, "MPa")
        self._slider(f2, "T_agua", "T agua de calderas", 20, 200, 1, 105, "°C")
        f3 = ttk.LabelFrame(panel, text=" Simulación ", padding=6)
        f3.pack(fill="x", pady=(8, 0))
        fb = ttk.Frame(f3)
        fb.pack(fill="x")
        self.btn_run = ttk.Button(fb, text="▶ Iniciar", style="Big.TButton", command=self.alternar)
        self.btn_run.pack(side="left", expand=True, fill="x", padx=2)
        ttk.Button(fb, text="↺ Reiniciar", style="Big.TButton",
                   command=self.reiniciar).pack(side="left", expand=True, fill="x", padx=2)
        fv = ttk.Frame(f3)
        fv.pack(fill="x", pady=(6, 0))
        ttk.Label(fv, text="Velocidad:").pack(side="left")
        self.vel = tk.StringVar(value="10x")
        ttk.Combobox(fv, textvariable=self.vel, values=["1x", "5x", "10x", "20x", "50x"],
                     width=6, state="readonly").pack(side="left", padx=6)
        ttk.Button(fv, text="Exportar CSV", command=self.exportar).pack(side="right")
        f4 = ttk.LabelFrame(panel, text=" Casos predefinidos ", padding=6)
        f4.pack(fill="x", pady=(8, 0))
        ttk.Button(f4, text="Texto 1.6.5  (12 % mol SO₂)",
                   command=lambda: self.cargar_preset("texto")).pack(fill="x", pady=1)
        ttk.Button(f4, text="Balance cap. 4.6  (corrientes 1 y 3)",
                   command=lambda: self.cargar_preset("balance")).pack(fill="x", pady=1)
        ttk.Button(f4, text="Poco aire: SO₂ alto (perturbación)",
                   command=lambda: self.cargar_preset("falta")).pack(fill="x", pady=1)
        ttk.Button(f4, text="Mucho aire: SO₂ bajo (perturbación)",
                   command=lambda: self.cargar_preset("exceso")).pack(fill="x", pady=1)

    def _crear_area_derecha(self):
        der = ttk.Frame(self, padding=(0, 8, 8, 8))
        der.pack(side="left", fill="both", expand=True)
        self.cv = tk.Canvas(der, bg="#f7f9fb", height=330, highlightthickness=1,
                            highlightbackground="#b0b8c0")
        self.cv.pack(fill="x")
        self._dibujar_diagrama()
        self.lbl_alarma = tk.Label(der, text="", font=("Segoe UI", 10, "bold"),
                                   anchor="w", padx=8, pady=4)
        self.lbl_alarma.pack(fill="x", pady=(4, 4))
        self.nb = ttk.Notebook(der)
        self.nb.pack(fill="both", expand=True)
        # Tendencias
        t1 = ttk.Frame(self.nb)
        self.nb.add(t1, text="  Tendencias  ")
        self.g_temp = Grafica(t1, "Temperaturas", "°C")
        self.g_temp.pack(side="left", fill="both", expand=True, padx=(0, 3), pady=3)
        t1r = ttk.Frame(t1)
        t1r.pack(side="left", fill="both", expand=True)
        self.g_so2 = Grafica(t1r, "Concentración de SO₂ a la salida de R101", "% mol")
        self.g_so2.pack(fill="both", expand=True, pady=(3, 3))
        self.g_vap = Grafica(t1r, "Vapor saturado generado en E101", "kg/h")
        self.g_vap.pack(fill="both", expand=True, pady=(0, 3))
        # Sensibilidad
        self.tab_sens = ttk.Frame(self.nb)
        self.nb.add(self.tab_sens, text="  Sensibilidad (estacionario)  ")
        self.g_sens = Grafica(self.tab_sens, "T de salida de R101 vs % mol de SO₂ (azufre fijo, se varía el aire)",
                              "T salida R101 [°C]", xlabel="% mol SO₂ en el gas de salida")
        self.g_sens.pack(fill="both", expand=True, padx=3, pady=3)
        self._sens_pendiente = True
        # Balance
        t3 = ttk.Frame(self.nb)
        self.nb.add(t3, text="  Balance y resultados  ")
        self.txt = tk.Text(t3, font=("Consolas", 10), bg="#fcfcfc", wrap="none")
        self.txt.pack(fill="both", expand=True)
        # Teoría
        t4 = ttk.Frame(self.nb)
        self.nb.add(t4, text="  Fundamento / datos del documento  ")
        txt = tk.Text(t4, font=("Segoe UI", 10), wrap="word", bg="#fcfcfc", padx=10, pady=8)
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", TEXTO_TEORIA)
        txt.config(state="disabled")

    # ------------------------------------------------------------ diagrama
    def _dibujar_diagrama(self):
        c = self.cv
        c.delete("all")
        self.ids = {}
        f_t = ("Segoe UI", 9)
        f_b = ("Segoe UI", 9, "bold")
        # Tanque de azufre
        c.create_rectangle(20, 40, 125, 120, fill="#f3e27a", outline="#8a7a1e", width=2)
        c.create_text(72, 62, text="T151A/B", font=f_b)
        c.create_text(72, 80, text="Azufre líquido", font=f_t)
        self.ids["t_S"] = c.create_text(72, 102, text="138 °C", font=f_b)
        # Aire
        c.create_rectangle(20, 215, 125, 285, fill="#d6e8f5", outline="#4a7aa0", width=2)
        c.create_text(72, 235, text="Aire seco (K101)", font=f_b)
        c.create_text(72, 252, text="21 % O₂ / 79 % N₂", font=f_t)
        self.ids["t_air"] = c.create_text(72, 270, text="116 °C", font=f_b)
        # Líneas de proceso (con puntos animados)
        self.ids["l_S"] = c.create_line(125, 80, 290, 125, arrow="last", width=3,
                                        fill="#b59a00", dash=(8, 6))
        self.ids["l_air"] = c.create_line(125, 250, 290, 205, arrow="last", width=3,
                                          fill="#3a78b0", dash=(8, 6))
        self.ids["f_S"] = c.create_text(215, 88, text="", font=f_t, fill="#7a6800")
        self.ids["f_air"] = c.create_text(215, 236, text="", font=f_t, fill="#2a5a88")
        # Reactor R101
        self.ids["R101"] = c.create_rectangle(295, 70, 455, 255, fill="#5a7ac8",
                                              outline="#333333", width=3)
        c.create_text(375, 50, text="R101 - Reactor de combustión", font=f_b)
        c.create_text(375, 100, text="S + O₂ → SO₂", font=("Segoe UI", 11, "bold"), fill="white")
        self.ids["T_R"] = c.create_text(375, 165, text="", font=("Segoe UI", 16, "bold"), fill="white")
        self.ids["y_R"] = c.create_text(375, 200, text="", font=("Segoe UI", 10, "bold"), fill="white")
        c.create_text(375, 230, text="41 kPa (doc.)", font=f_t, fill="white")
        # Línea R101 -> E101
        self.ids["l_gas"] = c.create_line(455, 160, 580, 160, arrow="last", width=5,
                                          fill="#c0392b", dash=(10, 6))
        self.ids["t_gas"] = c.create_text(518, 143, text="", font=f_t)
        # E101
        c.create_rectangle(585, 100, 785, 220, fill="#e8e8e8", outline="#333", width=3)
        for k in range(5):
            y = 118 + k * 20
            c.create_line(595, y, 775, y, fill="#c0392b", width=3)
        c.create_text(685, 85, text="E101 - Caldera de recuperación", font=f_b)
        self.ids["T_E"] = c.create_text(685, 240, text="", font=f_b)
        # Agua y vapor
        self.ids["l_agua"] = c.create_line(650, 305, 650, 222, arrow="last", width=3,
                                           fill="#2e86c1", dash=(8, 6))
        c.create_text(650, 318, text="Agua de calderas (de E105/E107)", font=f_t, fill="#1b4f72")
        self.ids["l_vap"] = c.create_line(720, 98, 720, 28, arrow="last", width=3,
                                          fill="#7f8c8d", dash=(8, 6))
        self.ids["t_vap"] = c.create_text(722, 14, text="", font=f_b, fill="#444")
        # Salida
        self.ids["l_out"] = c.create_line(785, 160, 905, 160, arrow="last", width=4,
                                          fill="#e67e22", dash=(10, 6))
        self.ids["t_out"] = c.create_text(850, 142, text="", font=f_t)
        c.create_text(850, 178, text="→ R102 (Etapa 3)", font=f_b)
        self.anim = ["l_S", "l_air", "l_gas", "l_agua", "l_vap", "l_out"]

    def _actualizar_diagrama(self, d, p):
        c, ids = self.cv, self.ids
        c.itemconfig(ids["t_S"], text="%.0f °C" % p["T_S"])
        c.itemconfig(ids["t_air"], text="%.0f °C" % p["T_aire"])
        c.itemconfig(ids["f_S"], text="%.1f kg/h" % d["Fs"])
        c.itemconfig(ids["f_air"], text="%.1f kg/h" % d["Fa"])
        c.itemconfig(ids["R101"], fill=color_temperatura(d["TR"]))
        c.itemconfig(ids["T_R"], text="%.0f °C" % d["TR"])
        y = d["R101"]["y"]["SO2"] * 100
        c.itemconfig(ids["y_R"], text="%.1f %% mol SO₂" % y)
        c.itemconfig(ids["l_gas"], fill=color_temperatura(d["TR"]))
        c.itemconfig(ids["t_gas"], text="%.0f °C" % d["TR"])
        c.itemconfig(ids["T_E"], text="Q = %.0f kW" % d["E101"]["Q_kW"])
        c.itemconfig(ids["t_vap"], text="Vapor %.1f MPa / %.0f °C: %.0f kg/h" % (
            p["P_vapor"], d["E101"]["Tsat"], d["E101"]["m_vapor"]))
        c.itemconfig(ids["l_out"], fill=color_temperatura(d["TE"]))
        c.itemconfig(ids["t_out"], text="%.0f °C | 37 kPa (doc.)" % d["TE"])

    # ------------------------------------------------------------- control
    def parametros(self):
        v = self.var
        return {"S": v["S"].get(), "aire": v["aire"].get(), "T_S": v["T_S"].get(),
                "T_aire": v["T_aire"].get(), "perdidas": v["perdidas"].get() / 100.0,
                "T_E101": v["T_E101"].get(), "P_vapor": v["P_vapor"].get(),
                "T_agua": v["T_agua"].get()}

    def cargar_preset(self, nombre):
        v = self.var
        if nombre == "texto":     # 12 % mol SO2 (doc 1.6.5) con S del balance 4.6
            vals = dict(S=24.684, aire=185.8, T_S=138, T_aire=116, perdidas=0,
                        T_E101=420, P_vapor=4.1, T_agua=105)
        elif nombre == "balance":  # corrientes 1 y 3 del cap. 4.6
            vals = dict(S=24.684, aire=203.73, T_S=150, T_aire=116, perdidas=0,
                        T_E101=420, P_vapor=4.1, T_agua=105)
        elif nombre == "falta":
            vals = dict(S=v["S"].get(), aire=v["S"].get() * 5.0, T_S=138, T_aire=116,
                        perdidas=0, T_E101=420, P_vapor=4.1, T_agua=105)
        else:
            vals = dict(S=v["S"].get(), aire=v["S"].get() * 14.0, T_S=138, T_aire=116,
                        perdidas=0, T_E101=420, P_vapor=4.1, T_agua=105)
        for k, val in vals.items():
            v[k].set(val)
            self._act_etiqueta(k, v[k]._unidad, v[k]._lbl)
        if nombre in ("texto", "balance"):
            self.reiniciar()
        self._sens_pendiente = True

    def alternar(self):
        self.corriendo = not self.corriendo
        self.btn_run.config(text="⏸ Pausar" if self.corriendo else "▶ Iniciar")

    def reiniciar(self):
        self.corriendo = False
        self.btn_run.config(text="▶ Iniciar")
        self.sim.reset()
        self._tick(0.0)

    def exportar(self):
        if not self.sim.hist:
            messagebox.showinfo("Exportar", "Aún no hay datos. Inicia la simulación primero.")
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")],
                                            initialfile="simulacion_etapa2.csv")
        if not ruta:
            return
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "T_R101_C", "T_salida_E101_C", "SO2_pct_mol",
                        "vapor_kg_h", "T_R101_estacionaria_C"])
            for fila in self.sim.hist:
                w.writerow(["%.1f" % fila[0]] + ["%.3f" % x for x in fila[1:]])
        messagebox.showinfo("Exportar", "Datos guardados en:\n" + ruta)

    # --------------------------------------------------------------- bucle
    def _bucle(self):
        if self.corriendo:
            factor = float(self.vel.get().replace("x", ""))
            self._tick(self.TICK_MS / 1000.0 * factor)
            self.fase = (self.fase + 3) % 28
            for k in self.anim:
                self.cv.itemconfig(self.ids[k], dashoffset=-int(self.fase))
        elif getattr(self, "_sens_pendiente", False) is True and self.sim.ultimo is not None:
            self._tick(0.0)
        if getattr(self, "_sens_pendiente", False):
            self._graf_sensibilidad()
        self.after(self.TICK_MS, self._bucle)

    def _tick(self, dt):
        p = self.parametros()
        d = self.sim.paso(dt, p) if (dt > 0 or self.sim.ultimo is None) else self._recalcular(p)
        self._actualizar_diagrama(d, p)
        self._graficas()
        self._alarmas(d, p)
        self._balance(d, p)

    def _recalcular(self, p):
        """Con la simulación en pausa, refleja cambios de parámetros sin avanzar el tiempo."""
        s = self.sim
        s.Fs, s.Fa = p["S"], p["aire"]
        ss = reactor_R101(s.Fs, s.Fa, p["T_S"], p["T_aire"], p["perdidas"])
        e = intercambiador_E101(ss, s.TR, min(s.TE, s.TR), p["P_vapor"], p["T_agua"])
        s.ultimo = {"R101": ss, "E101": e, "TR": s.TR, "TE": min(s.TE, s.TR),
                    "Fs": s.Fs, "Fa": s.Fa, "T_ss": ss["T"]}
        return s.ultimo

    # ----------------------------------------------------------- gráficas
    def _graficas(self):
        h = list(self.sim.hist)
        if not h:
            return
        t = [r[0] for r in h]
        xlim = (max(0, t[-1] - Simulador.VENTANA), max(t[-1], 60))
        self.g_temp.dibujar(
            [("T R101", "#c0392b", t, [r[1] for r in h]),
             ("T salida E101", "#e67e22", t, [r[2] for r in h]),
             ("T R101 estacionaria", "#7f8c8d", t, [r[5] for r in h])],
            xlim=xlim, lineas_h=[(1189, "#8e44ad", "1189 °C (doc.)"),
                                 (420, "#27ae60", "420 °C (doc.)")])
        self.g_so2.dibujar([("% SO₂", "#2c3e50", t, [r[3] for r in h])], xlim=xlim,
                           ylim=(0, max(16, max(r[3] for r in h) + 1)),
                           lineas_h=[(12, "#8e44ad", "12 % (doc.)")])
        self.g_vap.dibujar([("vapor", "#2e86c1", t, [r[4] for r in h])], xlim=xlim,
                           ylim=(0, max(10, max(r[4] for r in h) * 1.15)))

    def _graf_sensibilidad(self):
        self._sens_pendiente = False
        p = self.parametros()
        nS = p["S"] / M_S
        xs, ys = [], []
        y = 3.0
        while y <= 20.5:
            n_aire = nS / (y / 100.0)                 # kmol/h (S + O2 -> SO2 conserva moles)
            r = reactor_R101(p["S"], n_aire * M_AIRE, p["T_S"], p["T_aire"], p["perdidas"])
            xs.append(r["y"]["SO2"] * 100)
            ys.append(r["T"])
            y += 0.25
        actual = reactor_R101(p["S"], p["aire"], p["T_S"], p["T_aire"], p["perdidas"])
        self.g_sens.dibujar(
            [("T adiabática de salida", "#c0392b", xs, ys)],
            puntos=[(actual["y"]["SO2"] * 100, actual["T"], "#2980b9",
                     "Operación actual: %.0f °C" % actual["T"]),
                    (12.0, 1189.0, "#8e44ad", "Documento: 12 % / 1189 °C")],
            lineas_h=[(1300, "#c0392b", "Límite de refractario (referencia ~1300 °C)")])

    # ------------------------------------------------------------ alarmas
    def _alarmas(self, d, p):
        r = d["R101"]
        y = r["y"]["SO2"] * 100
        msgs, nivel = [], 0
        if r["S_sin_quemar"] > 1e-6:
            msgs.append("AIRE INSUFICIENTE: %.2f kg/h de azufre sin quemar" % (r["S_sin_quemar"] * M_S))
            nivel = 2
        if d["TR"] > 1300:
            msgs.append("T en R101 > 1300 °C: riesgo para el refractario")
            nivel = 2
        elif d["T_ss"] > 1300:
            msgs.append("La T estacionaria superará 1300 °C con estas condiciones")
            nivel = max(nivel, 1)
        if y > 14:
            msgs.append("SO₂ > 14 % mol: la etapa de conversión (R102) puede sobrecalentarse")
            nivel = max(nivel, 1)
        elif y < 10:
            msgs.append("SO₂ < 10 % mol: mucho exceso de aire, baja eficiencia térmica")
            nivel = max(nivel, 1)
        if d["E101"]["aproximacion"] < 20:
            msgs.append("Acercamiento a T de saturación del vapor < 20 °C")
            nivel = max(nivel, 1)
        if d["TR"] < p["T_E101"] and d["TR"] < d["T_ss"] - 5 and self.corriendo:
            msgs.append("Calentando reactor (arranque)...")
        if not msgs:
            msgs.append("Operación normal: SO₂ %.1f %% mol, R101 a %.0f °C, E101 salida %.0f °C" % (
                y, d["TR"], d["TE"]))
        col = {0: ("#d5f5e3", "#1e8449"), 1: ("#fcf3cf", "#9a7d0a"), 2: ("#fadbd8", "#b03a2e")}[nivel]
        self.lbl_alarma.config(text="  |  ".join(msgs), bg=col[0], fg=col[1])

    # ------------------------------------------------------------ balance
    def _balance(self, d, p):
        r, e = d["R101"], d["E101"]
        lineas = []
        a = lineas.append
        a("BALANCE DE MATERIA - R101 (combustión completa)       t = %.0f s" % self.sim.t)
        a("=" * 78)
        a("%-12s %14s %14s %14s" % ("Especie", "Entrada kg/h", "Salida kg/h", "Salida % mol"))
        a("-" * 78)
        a("%-12s %14.2f %14.2f %14s" % ("S (líq.)", d["Fs"], r["S_sin_quemar"] * M_S, "-"))
        a("%-12s %14.2f %14.2f %14.2f" % ("O2", r["n_aire"] * X_O2_AIRE * M_O2, r["m"]["O2"],
                                           r["y"]["O2"] * 100))
        a("%-12s %14.2f %14.2f %14.2f" % ("N2", r["m"]["N2"], r["m"]["N2"], r["y"]["N2"] * 100))
        a("%-12s %14.2f %14.2f %14.2f" % ("SO2", 0.0, r["m"]["SO2"], r["y"]["SO2"] * 100))
        ent = d["Fs"] + r["n_aire"] * M_AIRE
        sal = r["S_sin_quemar"] * M_S + sum(r["m"].values())
        a("-" * 78)
        a("%-12s %14.2f %14.2f   (cierre: %.4f)" % ("TOTAL", ent, sal, sal / ent if ent else 0))
        a("")
        a("BALANCE DE ENERGÍA - R101")
        a("-" * 78)
        a("Calor de reacción liberado ........ %10.1f kW   (ΔH = -296.84 kJ/mol SO2)" % r["Q_rxn_kW"])
        a("T adiabática de salida (estac.) ... %10.1f °C   (documento: 1189 °C)" % d["T_ss"])
        a("T de salida actual (dinámica) ..... %10.1f °C" % d["TR"])
        a("")
        a("INTERCAMBIADOR E101 (caldera de recuperación)")
        a("-" * 78)
        a("Gas entra / sale .................. %6.0f °C -> %6.0f °C   (documento: 420 °C)" % (d["TR"], d["TE"]))
        a("Calor transferido ................. %10.1f kW" % e["Q_kW"])
        a("Vapor saturado a %.2f MPa .......... %10.1f kg/h   (Tsat = %.1f °C)" % (
            p["P_vapor"], e["m_vapor"], e["Tsat"]))
        a("Acercamiento (T salida gas - Tsat)  %10.1f °C" % e["aproximacion"])
        a("")
        a("Nota: caída de presión del documento: 41 kPa (R101) -> 37 kPa (E101); no se")
        a("modela hidráulica, solo termodinámica y balance de materia/energía.")
        pos = self.txt.yview()
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(lineas))
        self.txt.yview_moveto(pos[0])


TEXTO_TEORIA = """ETAPA 2 - OXIDACIÓN DEL AZUFRE (apartado 1.6.5 del documento)

Descripción original (resumen):
• En el reactor R101 se quema el azufre líquido, pulverizado con boquilla en spray a 138 °C, con aire seco procedente del compresor K101 (116 °C).
• A la salida del reactor el gas contiene 12 % mol de dióxido de azufre, a 1189 °C y 41 kPa.
• El gas entra al intercambiador E101, por cuya carcasa circula agua derivada de E105 y E107, generándose vapor saturado de 4.1 MPa.
• El gas sale de E101 a 420 °C y 37 kPa, y pasa a la Etapa 3 (oxidación catalítica en R102).

Reacción en R101:   S(l) + O2(g) → SO2(g)      ΔH°298 = −296.84 kJ/mol (muy exotérmica)

Modelo del simulador:
1) Materia: el azufre se quema completamente mientras haya O2. Si el aire es insuficiente, queda azufre sin quemar (alarma). La combustión conserva el número de moles gaseosos (1 mol O2 → 1 mol SO2), por lo que %SO2 = moles S / moles de aire.
2) Energía en R101 (adiabático, con pérdidas opcionales): la entalpía de entrada (azufre + aire + calor de reacción) se iguala a la entalpía de los gases de salida, resolviendo la temperatura con cp de Shomate (NIST) para N2, O2 y SO2.
3) Energía en E101: Q = Σ n·(H(Tentrada) − H(Tsalida)); vapor generado = Q / (h_vapor sat. − h_agua), con propiedades de vapor saturado interpoladas de tablas.
4) Dinámica: respuestas de primer orden (flujos 8 s, reactor 45 s, E101 25 s). Con velocidad 10x el reactor alcanza el régimen en pocos segundos de reloj.

Relación con el balance del capítulo 4.6 (corrientes 1 y 3):
S = 24.684 kg/h, aire seco ≈ 203.7 kg/h → SO2 = 49.3 kg/h, consumo de O2 = 24.6 kg/h. El simulador reproduce este balance de materia (botón "Balance cap. 4.6"). Con ese flujo de aire el SO2 resulta ≈ 10.9 % mol; para obtener el 12 % mol del apartado 1.6.5 se necesitan ≈ 186 kg/h de aire (botón "Texto 1.6.5").

Supuestos y limitaciones:
• Aire seco (21 % O2 / 79 % N2); se desprecia la humedad residual.
• La temperatura calculada (~1150 °C para 12 % mol) es cercana a los 1189 °C del documento; la diferencia se debe a supuestos de propiedades, aire seco y la ausencia de datos de pérdidas/precalentamiento exactos.
• La temperatura del agua de alimentación a E101 no viene en el texto: se asumió 105 °C (ajustable).
• La temperatura de salida de E101 es un setpoint (420 °C); no se dimensiona el área de transferencia.
• No se modela la caída de presión ni la formación de SO3 (se considera despreciable a estas condiciones).
"""


if __name__ == "__main__":
    # Botón "Regresar al menú" (archivo compartido boton_menu.py)
    try:
        from boton_menu import agregar_boton_menu
    except ImportError:  # si falta boton_menu.py, el simulador corre igual
        def agregar_boton_menu(*args, **kwargs):
            pass

    app = App()
    agregar_boton_menu(app, "Etapa 2 · Oxidación del azufre")
    app.mainloop()
