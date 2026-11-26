# -*- coding: utf-8 -*-
"""
Simulador de planta de ácido sulfúrico (método de contacto, doble absorción)
  · Etapa 1: Recepción y pretratamiento
  · Etapa 5: Segunda adsorción

Fuente: apartado 1.6.5 "Descripción del proceso" (tesis UNAM FES Zaragoza, 2021)
y balance de masa del capítulo 4 del mismo documento.

Requisitos: Python 3.8+ (tkinter viene incluido). Ejecutar en VS Code con F5 o:
    python simulador_acido_sulfurico.py
"""
import tkinter as tk
from tkinter import ttk

# ----------------------------------------------------------------- constantes
M_S, M_SO2, M_SO3 = 32.06, 64.06, 80.06          # kg/kmol
M_H2O, M_H2SO4, M_AIRE = 18.015, 98.08, 28.96    # kg/kmol
T_FUSION_S = 115.0      # °C, el azufre se solidifica por debajo (dato general)
P_ATM = 101.325         # kPa, para pasar de presión manométrica a absoluta
K_CAL, K_PERD = 6e-4, 5e-5   # 1/s, calentamiento por vapor / pérdidas al ambiente

# Parámetros editables: (clave, etiqueta, unidad, valor por defecto)
GRUPOS = {
    "E1 · Azufre": [
        ("camion_kg", "Capacidad del camión cisterna", "kg", 2000.0),
        ("T_camion", "T del azufre al llegar", "°C", 125.0),
        ("T_amb", "T ambiente", "°C", 25.0),
        ("T_set", "T de mantenimiento (foso y T151)", "°C", 138.0),
        ("q_desc", "Caudal de descarga camión→foso", "kg/h", 3000.0),
        ("q_bomba", "Caudal bombas foso→T151A/B", "kg/h", 3000.0),
        ("cap_tank", "Capacidad de cada T151", "kg", 5000.0),
        ("tank_ini", "Nivel inicial de cada T151", "kg", 1000.0),
        ("s_flow", "Azufre alimentado a R101", "kg/h", 24.684),
    ],
    "E1 · Aire": [
        ("aire", "Aire seco que entra a C101", "kg/h", 203.728),
        ("T_aire", "T del aire (filtrado)", "°C", 27.0),
        ("humedad", "Humedad del aire", "kg/kg aire", 0.0123),
        ("ef_sec", "Eficiencia de secado en C101", "%", 99.0),
        ("ac1_flow", "Ácido que circula por C101", "kg/h", 162.045),
        ("ac1_conc", "Conc. ácido entrada C101", "% m", 98.5),
        ("T_ac1", "T ácido entrada C101", "°C", 77.0),
        ("P_in", "Presión entrada K101 (manom.)", "kPa", 3.0),
        ("P_out", "Presión salida K101 (manom.)", "kPa", 41.1),
        ("eta_k", "Eficiencia isentrópica K101", "–", 0.85),
        ("y_so2", "% mol SO₂ objetivo a la salida de R101", "%", 12.0),
        ("T_e114", "T del aire a la salida de E114", "°C", 424.0),
    ],
    "E5 · Segunda adsorción": [
        ("T_gas5", "T del gas que sale de E107", "°C", 163.0),
        ("X3", "Conversión acumulada al 1.ª adsorción", "%", 93.0),
        ("X5", "Conversión acumulada final (5.º lecho)", "%", 99.7),
        ("ac3_flow", "Ácido que circula por C103", "kg/h", 730.284),
        ("ac3_conc", "Conc. ácido entrada C103", "% m", 98.5),
        ("T_ac3", "T ácido entrada C103", "°C", 77.0),
        ("ef_abs", "Eficiencia de absorción de SO₃ (supuesto)", "%", 99.9),
        ("ef_des", "Eficiencia del desnebulizador (supuesto)", "%", 90.0),
    ],
}


def hms(t):
    return "%02d:%02d:%02d" % (int(t // 3600), int(t % 3600 // 60), int(t % 60))


# --------------------------------------------------------------------- modelo
class Planta:
    """Modelo de proceso: dinámica de recepción (E1) y balances de E1 y E5."""

    def __init__(self, p):
        self.p = p
        self.vapor = True
        self.reset()

    def reset(self):
        p = self.p
        self.t = 0.0
        self.camion_kg, self.camion_T = 0.0, p["T_camion"]
        self.foso_kg, self.foso_T = 0.0, p["T_set"]
        self.tank = {"A": p["tank_ini"], "B": p["tank_ini"]}
        self.tank_T = p["T_set"]
        self.activo = "A"
        self.s_real = p["s_flow"] if p["tank_ini"] > 0 else 0.0
        self.s_acum = 0.0
        self.so3_acum = 0.0
        self.alarmas, self.eventos = [], []
        self.log("Simulación inicializada.")
        self.calcular()

    def log(self, msg):
        self.eventos.append("[%s] %s" % (hms(self.t), msg))

    def llega_camion(self):
        if self.camion_kg > 0:
            self.log("Ya hay un camión descargando.")
            return
        self.camion_kg, self.camion_T = self.p["camion_kg"], self.p["T_camion"]
        self.log("Llega camión cisterna: %.0f kg de azufre líquido a %.0f °C."
                 % (self.camion_kg, self.camion_T))

    def refrescar_flujo(self):
        """Flujo de azufre cuando la simulación está detenida (vista estacionaria)."""
        ok = sum(self.tank.values()) > 0 and self.tank_T >= T_FUSION_S
        self.s_real = self.p["s_flow"] if ok else 0.0

    # ------------------------------------------------------------ dinámica
    def step(self, dt):
        resto = dt
        while resto > 1e-9:
            h = min(resto, 30.0)
            self._paso(h)
            resto -= h
        self.t += dt
        self.calcular()
        self.so3_acum += self.r5["abs"] / 3600.0 * dt

    def _paso(self, h):
        p = self.p
        # 1) temperaturas: calentamiento indirecto con vapor vs. pérdidas
        for nom in ("foso_T", "tank_T"):
            T = getattr(self, nom)
            if self.vapor:      # el vapor actúa como termostato hacia T_set
                dT = K_CAL * (p["T_set"] - T)
            else:               # sin vapor se enfría hacia la T ambiente
                dT = -K_PERD * (T - p["T_amb"])
            setattr(self, nom, T + dT * h)
        # 2) descarga del camión al foso cubierto
        if self.camion_kg > 0:
            q = min(self.camion_kg, p["q_desc"] / 3600.0 * h)
            tot = self.foso_kg + q
            self.foso_T = (self.foso_T * self.foso_kg + self.camion_T * q) / tot
            self.foso_kg, self.camion_kg = tot, self.camion_kg - q
            if self.camion_kg <= 1e-6:
                self.camion_kg = 0.0
                self.log("Camión descargado completamente en el foso.")
        # 3) bombas sumergidas: foso -> T151A/B (solo si el azufre está líquido)
        dest = min(self.tank, key=self.tank.get)
        libre = p["cap_tank"] - self.tank[dest]
        if self.foso_kg > 0 and libre > 0 and self.foso_T >= T_FUSION_S:
            q = min(self.foso_kg, p["q_bomba"] / 3600.0 * h, libre)
            tot_t = sum(self.tank.values())
            self.tank_T = (self.tank_T * tot_t + self.foso_T * q) / (tot_t + q)
            self.tank[dest] += q
            self.foso_kg -= q
        # 4) consumo: azufre pulverizado hacia R101
        self.s_real = 0.0
        if self.tank_T >= T_FUSION_S:
            if self.tank[self.activo] <= 0:
                otro = "B" if self.activo == "A" else "A"
                if self.tank[otro] > 0:
                    self.activo = otro
                    self.log("Cambio de alimentación al tanque T151%s." % otro)
            q = min(p["s_flow"] / 3600.0 * h, self.tank[self.activo])
            self.tank[self.activo] -= q
            self.s_real = q / h * 3600.0
            self.s_acum += q

    # ------------------------------------------------------- balances (E1, E5)
    def calcular(self):
        p, s = self.p, self.s_real
        r1, r5 = {}, {}
        # ===== Etapa 1: secado de aire en C101 =====
        aire = max(p["aire"], 0.0)
        agua_abs = aire * p["humedad"] * p["ef_sec"] / 100.0
        ma = max(p["ac1_flow"], 1.0)
        h2so4 = ma * p["ac1_conc"] / 100.0
        r1["agua_abs"] = agua_abs
        r1["conc_out"] = 100.0 * h2so4 / (ma + agua_abs)
        # calibrado con el documento: +3 °C (77→80) con 2.506 kg/h de agua y 162 kg/h de ácido
        r1["T_ac_out"] = p["T_ac1"] + 3.0 * (agua_abs / 2.506) * (162.045 / ma)
        r1["T_aire_out"] = p["T_ac1"]            # el aire sale a la T del ácido (77 °C)
        # ===== compresor K101 (isentrópico con eficiencia) =====
        g = 1.4
        pin, pout = max(P_ATM + p["P_in"], 1.0), max(P_ATM + p["P_out"], 1.0)
        T1 = r1["T_aire_out"] + 273.15
        T2 = T1 + (T1 * (pout / pin) ** ((g - 1) / g) - T1) / max(p["eta_k"], 0.05)
        r1["T_k"] = T2 - 273.15
        r1["W_k"] = aire / 3600.0 * 1.005 * (T2 - T1)            # kW
        # ===== reparto de aire: R101 / E114 (para alcanzar el %mol SO2 objetivo) =====
        nS = s / M_S                                              # kmol/h de S
        y_obj = min(max(p["y_so2"], 0.1), 20.9) / 100.0           # S + O2 -> SO2 conserva moles
        m_req = nS / y_obj * M_AIRE
        r1["aire_insuf"] = s > 0 and m_req > aire + 1e-9
        r1["m_r101"] = min(m_req, aire)
        r1["m_e114"] = aire - r1["m_r101"]
        n_real = r1["m_r101"] / M_AIRE
        r1["y_real"] = 100.0 * nS / n_real if n_real > 0 else 0.0
        r1["Q114"] = r1["m_e114"] / 3600.0 * 1.07 * (p["T_e114"] - r1["T_k"])   # kW
        # ===== Etapa 5: segunda adsorción de SO3 en C103 =====
        so2 = s * M_SO2 / M_S                                     # SO2 total generado (kg/h)
        X3, X5 = p["X3"] / 100.0, p["X5"] / 100.0
        so3_c102 = so2 * X3 * M_SO3 / M_SO2                       # ya retirado en C102
        so3_in = max(so2 * (X5 - X3), 0.0) * M_SO3 / M_SO2        # formado en lechos 4 y 5
        gas = max(aire + s - so3_c102, 0.0)
        absd = so3_in * p["ef_abs"] / 100.0
        resid = so3_in - absd
        ma5 = max(p["ac3_flow"], 1.0)
        h2so4_5 = ma5 * p["ac3_conc"] / 100.0
        h2o_5 = ma5 - h2so4_5
        h2o_cons = absd * M_H2O / M_SO3                           # SO3 + H2O -> H2SO4
        r5["agua_insuf"] = h2o_cons > h2o_5
        r5["so3_in"], r5["abs"] = so3_in, absd
        r5["conc_out"] = 100.0 * (h2so4_5 + absd * M_H2SO4 / M_SO3) / (ma5 + absd)
        # calibrado con el documento: +20 °C (77→97) en condiciones nominales
        r5["T_out"] = p["T_ac3"] + 20.0 * (gas / 171.7) * \
            ((p["T_gas5"] - p["T_ac3"]) / 86.0) * (730.284 / ma5)
        r5["gas"] = gas
        nm3 = max(gas - absd, 1e-9) / 28.9 * 22.414               # Nm3/h por la chimenea
        r5["so2_mg"] = so2 * (1 - X5) * 1e6 / nm3
        r5["mist_mg"] = resid * (1 - p["ef_des"] / 100.0) * M_H2SO4 / M_SO3 * 1e6 / nm3
        self.r1, self.r5 = r1, r5
        self._alarmas()

    def _alarmas(self):
        tot_t = sum(self.tank.values())
        cap = 2 * self.p["cap_tank"]
        r1, r5 = self.r1, self.r5
        cond = [
            ("Azufre por debajo de 115 °C en el foso: riesgo de solidificación, bombas bloqueadas",
             self.foso_kg > 0 and self.foso_T < T_FUSION_S),
            ("Azufre por debajo de 115 °C en T151: spray a R101 bloqueado",
             tot_t > 0 and self.tank_T < T_FUSION_S),
            ("T151A/B vacíos: R101 sin alimentación de azufre", tot_t <= 0),
            ("Nivel bajo en T151A/B (<10 %)", 0 < tot_t < 0.1 * cap),
            ("Aire insuficiente para el %mol SO₂ objetivo en R101", r1["aire_insuf"]),
            ("Agua insuficiente en el ácido de C103 para hidratar el SO₃", r5["agua_insuf"]),
        ]
        nuevas = [m for m, c in cond if c]
        for m in nuevas:
            if m not in self.alarmas:
                self.log("ALARMA: " + m)
        for m in self.alarmas:
            if m not in nuevas:
                self.log("Alarma resuelta: " + m)
        self.alarmas = nuevas


# ------------------------------------------------------------------------ GUI
class App:
    def __init__(self, root):
        self.root = root
        root.title("Simulador · Etapa 1 (Recepción y pretratamiento) y Etapa 5 (Segunda adsorción)")
        self.p = {k: d for g in GRUPOS.values() for (k, _, _, d) in g}
        self.vars, self.fl = {}, {}
        self.sim = Planta(self.p)
        self.corriendo, self.n_log, self.tabla_lista = False, 0, False
        self.vapor_var = tk.BooleanVar(value=True)
        self.vel = tk.StringVar(value="600x")
        self._ui()
        self._estatico()
        self.refrescar()
        self._tick()

    # ---------- interfaz
    def _ui(self):
        top = ttk.Frame(self.root, padding=4)
        top.pack(fill="x")
        self.btn_run = ttk.Button(top, text="▶ Iniciar", command=self.toggle)
        self.btn_run.pack(side="left", padx=2)
        ttk.Button(top, text="⟲ Reiniciar", command=self.reiniciar).pack(side="left", padx=2)
        ttk.Button(top, text="🚚 Llegada de camión", command=self.camion).pack(side="left", padx=2)
        ttk.Checkbutton(top, text="Vapor de calentamiento", variable=self.vapor_var,
                        command=self.refrescar).pack(side="left", padx=10)
        ttk.Label(top, text="Velocidad:").pack(side="left")
        ttk.Combobox(top, textvariable=self.vel, width=6, state="readonly",
                     values=["1x", "60x", "600x", "3600x"]).pack(side="left", padx=2)
        self.lbl_t = ttk.Label(top, text="t = 00:00:00", font=("Consolas", 11, "bold"))
        self.lbl_t.pack(side="right", padx=8)

        main = ttk.Frame(self.root)
        main.pack(fill="both", expand=True)
        self.c = tk.Canvas(main, width=840, height=640, bg="white", highlightthickness=1,
                           highlightbackground="#bbb")
        self.c.pack(side="left", padx=4, pady=2)

        nb = ttk.Notebook(main)
        nb.pack(side="left", fill="both", expand=True, padx=4, pady=2)
        for nombre, lista in GRUPOS.items():
            tab = ttk.Frame(nb, padding=6)
            nb.add(tab, text=nombre)
            for i, (k, lab, u, d) in enumerate(lista):
                ttk.Label(tab, text=lab).grid(row=i, column=0, sticky="w", pady=2)
                v = tk.StringVar(value=str(d))
                e = ttk.Entry(tab, textvariable=v, width=9, justify="right")
                e.grid(row=i, column=1, padx=4)
                e.bind("<Return>", lambda ev: self.aplicar())
                ttk.Label(tab, text=u).grid(row=i, column=2, sticky="w")
                self.vars[k] = v
            ttk.Button(tab, text="Aplicar parámetros", command=self.aplicar).grid(
                row=len(lista), column=0, columnspan=3, pady=8)

        tr = ttk.Frame(nb, padding=4)
        nb.add(tr, text="Resultados")
        cols = ("et", "var", "sim", "doc", "un", "est")
        self.tree = ttk.Treeview(tr, columns=cols, show="headings", height=24)
        for c, t, w in zip(cols, ("Etapa", "Variable", "Simulado", "Documento", "Unidad", ""),
                           (42, 190, 70, 110, 55, 24)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c in ("var", "doc") else "center")
        self.tree.tag_configure("warn", foreground="#b00020")
        self.tree.tag_configure("ok", foreground="#1b7a3a")
        self.tree.pack(fill="both", expand=True)

        lg = ttk.Frame(nb, padding=4)
        nb.add(lg, text="Registro")
        self.txt = tk.Text(lg, width=48, height=30, state="disabled", wrap="word",
                           font=("Consolas", 9))
        self.txt.pack(fill="both", expand=True)

        self.lbl_al = tk.Label(self.root, text="", fg="#b00020", anchor="w", justify="left",
                               font=("Segoe UI", 9, "bold"))
        self.lbl_al.pack(fill="x", padx=6)

    # ---------- acciones
    def leer(self):
        for k, v in self.vars.items():
            try:
                self.p[k] = float(v.get().replace(",", "."))
            except ValueError:
                v.set(str(self.p[k]))
                self.root.bell()

    def aplicar(self):
        self.leer()
        self.sim.refrescar_flujo()
        self.sim.calcular()
        self.refrescar()

    def toggle(self):
        self.corriendo = not self.corriendo
        if self.corriendo:
            self.leer()
        self.btn_run.config(text="⏸ Pausar" if self.corriendo else "▶ Iniciar")

    def reiniciar(self):
        self.leer()
        self.sim.reset()
        self.n_log = 0
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.config(state="disabled")
        self.refrescar()

    def camion(self):
        self.leer()
        self.sim.llega_camion()
        self.refrescar()

    def _tick(self):
        if self.corriendo:
            self.sim.vapor = self.vapor_var.get()
            self.sim.step(0.1 * float(self.vel.get().rstrip("x")))
            self.refrescar()
        self.root.after(100, self._tick)

    # ---------- dibujo estático del diagrama
    def caja(self, x, y, w, h, txt, fill="#eaf1f8"):
        self.c.create_rectangle(x, y, x + w, y + h, fill=fill, outline="#2b3a4a", width=2)
        self.c.create_text(x + w / 2, y + h / 2, text=txt, font=("Segoe UI", 8, "bold"),
                           justify="center")

    def flecha(self, nombre, pts):
        self.fl[nombre] = self.c.create_line(*pts, arrow=tk.LAST, width=3, fill="#999",
                                             joinstyle="round")

    def _estatico(self):
        c = self.c
        c.create_text(8, 6, anchor="nw", text="ETAPA 1 · Recepción y pretratamiento",
                      font=("Segoe UI", 11, "bold"), fill="#1f4e79")
        # azufre
        self.caja(15, 38, 95, 60, "Camión\ncisterna\n(S líquido)")
        self.caja(150, 38, 95, 60, "Foso cubierto\nbombas\nsumergidas")
        self.caja(300, 22, 75, 52, "", "#fff4d6")
        self.caja(300, 84, 75, 52, "", "#fff4d6")
        c.create_text(337, 32, text="T151A", font=("Segoe UI", 8, "bold"))
        c.create_text(337, 94, text="T151B", font=("Segoe UI", 8, "bold"))
        self.caja(600, 130, 100, 90, "R101\nReactor de\ncombustión\nde azufre", "#fde0dc")
        self.flecha("desc", (110, 68, 150, 68))
        self.flecha("b1", (245, 68, 300, 48))
        self.flecha("b2", (245, 68, 300, 110))
        c.create_line(375, 48, 405, 48, 405, 110, 375, 110, width=3, fill="#999")
        self.flecha("spray", (405, 79, 650, 79, 650, 130))
        c.create_text(520, 70, text="S líquido a 138 °C (spray)", font=("Segoe UI", 8, "italic"))
        # aire
        self.caja(15, 205, 80, 50, "Aire 27 °C\nFiltro")
        self.caja(135, 175, 80, 130, "C101\nColumna\nde secado", "#e3f4e6")
        self.caja(270, 205, 80, 50, "Compresor\nK101", "#e8e4f5")
        self.caja(430, 285, 100, 50, "Intercambiador\nE114")
        self.caja(620, 285, 120, 60, "Reactor catalítico\nR102\n(etapa 3)", "#eeeeee")
        self.flecha("a1", (95, 230, 135, 230))
        self.flecha("a2", (215, 230, 270, 230))
        self.flecha("a3", (350, 230, 410, 230))
        c.create_line(410, 230, 410, 310, width=3, fill="#999")
        self.flecha("a4", (410, 310, 430, 310))
        self.flecha("a5", (530, 310, 620, 310))
        self.flecha("a6", (410, 230, 480, 230, 480, 175, 600, 175))
        self.flecha("acid1", (175, 140, 175, 175))
        c.create_text(185, 150, anchor="w", font=("Segoe UI", 8, "italic"),
                      text="H₂SO₄ 98,5 % · 77 °C (spray)")
        self.flecha("acid2", (175, 305, 175, 345))
        c.create_text(185, 340, anchor="w", font=("Segoe UI", 8, "italic"),
                      text="→ T102 (etapa 6)")
        self.flecha("so2", (700, 175, 770, 175))
        c.create_text(705, 188, anchor="nw", text="gas SO₂\n→ etapa 2", font=("Segoe UI", 8, "italic"))
        c.create_text(430, 358, anchor="nw", font=("Segoe UI", 8, "italic"),
                      text="gases de combustión de V101: 1326,7 → 204,5 °C")
        c.create_line(0, 385, 840, 385, fill="#999", dash=(4, 3))
        # etapa 5
        c.create_text(8, 392, anchor="nw", text="ETAPA 5 · Segunda adsorción",
                      font=("Segoe UI", 11, "bold"), fill="#1f4e79")
        self.caja(15, 470, 90, 60, "Gas de E107\n163 °C")
        self.caja(170, 430, 90, 150, "C103\nColumna de\nsegunda\nadsorción", "#e3f4e6")
        self.caja(330, 450, 90, 60, "Desnebulizador")
        self.caja(480, 455, 100, 50, "Atmósfera\n(chimenea)", "#f1f1f1")
        self.flecha("g1", (105, 500, 170, 500))
        self.flecha("g2", (260, 480, 330, 480))
        self.flecha("g3", (420, 480, 480, 480))
        self.flecha("acid3", (215, 410, 215, 430))
        c.create_text(225, 418, anchor="w", font=("Segoe UI", 8, "italic"),
                      text="H₂SO₄ 98,5 % · 77 °C (spray)")
        self.flecha("acid4", (215, 580, 215, 615))
        c.create_text(225, 610, anchor="w", font=("Segoe UI", 8, "italic"),
                      text="→ T103 (etapa 6)")

    # ---------- dibujo dinámico
    def t(self, x, y, txt, color="#111", anchor="nw", size=8, bold=False):
        self.c.create_text(x, y, text=txt, anchor=anchor, fill=color, tags="dyn",
                           font=("Segoe UI", size, "bold" if bold else "normal"))

    def barra(self, x, y, w, h, frac, color):
        self.c.create_rectangle(x, y, x + w, y + h, outline="#555", tags="dyn")
        self.c.create_rectangle(x, y, x + w * max(0, min(1, frac)), y + h, fill=color,
                                outline="", tags="dyn")

    def _color_flechas(self):
        s, p = self.sim, self.p
        bombeando = s.foso_kg > 0 and s.foso_T >= T_FUSION_S
        on = {"desc": s.camion_kg > 0, "b1": bombeando, "b2": bombeando,
              "spray": s.s_real > 0, "so2": s.s_real > 0, "acid1": p["aire"] > 0,
              "acid2": p["aire"] > 0, "acid3": s.s_real > 0, "acid4": s.s_real > 0,
              "g1": s.s_real > 0, "g2": s.s_real > 0, "g3": s.s_real > 0}
        for k, idn in self.fl.items():
            activo = on.get(k, p["aire"] > 0 and k.startswith("a"))
            self.c.itemconfig(idn, fill="#2e8b57" if activo else "#aaaaaa")

    def dibujar(self):
        self.c.delete("dyn")
        s, p, r1, r5 = self.sim, self.p, self.sim.r1, self.sim.r5
        self._color_flechas()
        # camión y foso
        self.barra(15, 102, 95, 8, s.camion_kg / max(p["camion_kg"], 1), "#e0a030")
        self.t(15, 112, "%.0f kg · %.0f °C" % (s.camion_kg, s.camion_T) if s.camion_kg else "sin camión")
        frio = s.foso_kg > 0 and s.foso_T < T_FUSION_S
        self.t(150, 102, "%.0f kg · %.0f °C" % (s.foso_kg, s.foso_T), "#b00020" if frio else "#111")
        self.c.create_oval(152, 120, 164, 132, tags="dyn", outline="#555",
                           fill="#e03c31" if s.vapor else "#cccccc")
        self.t(168, 119, "vapor " + ("ON" if s.vapor else "OFF"))
        # tanques T151
        for nom, y in (("A", 22), ("B", 84)):
            frac = s.tank[nom] / max(p["cap_tank"], 1)
            self.t(337, y + 20, "%.0f kg" % s.tank[nom], anchor="n")
            self.barra(305, y + 38, 65, 8, frac, "#e0a030" if s.activo == nom else "#c9b27a")
        self.t(300, 140, "T151: %.0f °C%s" % (s.tank_T, "  (alimenta %s)" % s.activo),
               "#b00020" if s.tank_T < T_FUSION_S else "#111")
        self.t(520, 85, "S = %.2f kg/h" % s.s_real, "#1b7a3a", bold=True)
        self.t(600, 225, "SO₂ = %.1f %% mol\nT ≈ 1189 °C (doc.)" % r1["y_real"])
        # C101
        self.t(135, 312, "ácido sal.: %.1f %% · %.0f °C\nagua retirada: %.2f kg/h"
               % (r1["conc_out"], r1["T_ac_out"], r1["agua_abs"]))
        self.t(215, 212, "%.0f °C" % r1["T_aire_out"], anchor="s")
        # K101
        self.t(270, 260, "%.1f → %.1f kPa (man.)\nT sal.: %.1f °C\nP = %.2f kW"
               % (p["P_in"], p["P_out"], r1["T_k"], r1["W_k"]))
        # reparto y E114
        self.t(485, 215, "→ R101: %.1f kg/h" % r1["m_r101"], anchor="sw")
        self.t(418, 262, "→ E114: %.1f kg/h" % r1["m_e114"])
        self.t(430, 338, "%.0f °C · Q = %.2f kW" % (p["T_e114"], r1["Q114"]))
        # etapa 5
        self.t(15, 536, "gas: %.1f kg/h\nSO₃ que llega: %.2f kg/h" % (r5["gas"], r5["so3_in"]))
        self.t(268, 520, "ácido sal.: %.2f %% · %.0f °C\nSO₃ absorbido: %.2f kg/h"
               % (r5["conc_out"], r5["T_out"], r5["abs"]))
        self.t(430, 520, "SO₂: %.0f mg/Nm³\nneblina H₂SO₄: %.1f mg/Nm³"
               % (r5["so2_mg"], r5["mist_mg"]))

    # ---------- tabla / registro / alarmas
    def filas(self):
        s, r1, r5, p = self.sim, self.sim.r1, self.sim.r5, self.p

        def f(et, nom, v, un, doc=None, txt="", tol=0.0, modo="cerca"):
            return (et, nom, v, doc, txt, un, tol, modo)
        return [
            f("E1", "Azufre en el foso", s.foso_kg, "kg"),
            f("E1", "T azufre en el foso", s.foso_T, "°C", T_FUSION_S, "≥ 115 (líquido)", 0, "min"),
            f("E1", "T azufre en T151A/B", s.tank_T, "°C", 138.0, "138", 3.0),
            f("E1", "Azufre alimentado a R101", s.s_real, "kg/h", 24.684, "24,684 (balance)", 0.5),
            f("E1", "Conc. ácido sal. C101", r1["conc_out"], "% m", 98.0, "98 (texto) / 97 (balance)", 1.5),
            f("E1", "T ácido sal. C101", r1["T_ac_out"], "°C", 80.0, "80", 2.0),
            f("E1", "T aire sal. C101", r1["T_aire_out"], "°C", 77.0, "77", 1.0),
            f("E1", "T aire sal. K101", r1["T_k"], "°C", 116.0, "116", 3.0),
            f("E1", "Potencia del compresor K101", r1["W_k"], "kW"),
            f("E1", "Aire hacia R101", r1["m_r101"], "kg/h"),
            f("E1", "Aire hacia E114 → R102", r1["m_e114"], "kg/h"),
            f("E1", "SO₂ en gas de R101", r1["y_real"], "% mol", 12.0, "12", 0.5),
            f("E1", "Calor transferido en E114", r1["Q114"], "kW"),
            f("E5", "SO₃ que llega a C103", r5["so3_in"], "kg/h"),
            f("E5", "SO₃ absorbido en C103", r5["abs"], "kg/h"),
            f("E5", "Conc. ácido sal. C103", r5["conc_out"], "% m", 98.7, "98,7", 0.3),
            f("E5", "T ácido sal. C103", r5["T_out"], "°C", 97.0, "97", 2.0),
            f("E5", "SO₂ a la chimenea", r5["so2_mg"], "mg/Nm³", 680.0, "≤ 680 (Tabla V)", 0, "max"),
            f("E5", "Neblina H₂SO₄ a la chimenea", r5["mist_mg"], "mg/Nm³", 35.0, "≤ 35 (Tabla VI)", 0, "max"),
            f("E5", "SO₃ absorbido acumulado", s.so3_acum, "kg"),
        ]

    def refrescar(self):
        s = self.sim
        s.vapor = self.vapor_var.get()
        if not self.corriendo:
            s.calcular()
        self.dibujar()
        self.lbl_t.config(text="t = " + hms(s.t))
        # tabla
        filas = self.filas()
        if not self.tabla_lista:
            for i in range(len(filas)):
                self.tree.insert("", "end", iid=str(i))
            self.tabla_lista = True
        for i, (et, nom, v, doc, txt, un, tol, modo) in enumerate(filas):
            est, tag = "", ""
            if doc is not None:
                if modo == "cerca":
                    bien = abs(v - doc) <= tol
                elif modo == "max":
                    bien = v <= doc
                else:
                    bien = v >= doc
                est, tag = ("✔", "ok") if bien else ("⚠", "warn")
            self.tree.item(str(i), values=(et, nom, "%.2f" % v, txt, un, est), tags=(tag,))
        # registro
        if self.n_log < len(s.eventos):
            self.txt.config(state="normal")
            for linea in s.eventos[self.n_log:]:
                self.txt.insert("end", linea + "\n")
            self.txt.see("end")
            self.txt.config(state="disabled")
            self.n_log = len(s.eventos)
        self.lbl_al.config(text="\n".join("⚠ " + a for a in s.alarmas))


if __name__ == "__main__":
    # Botón "Regresar al menú" (archivo compartido boton_menu.py)
    try:
        from boton_menu import agregar_boton_menu
    except ImportError:  # si falta boton_menu.py, el simulador corre igual
        def agregar_boton_menu(*args, **kwargs):
            pass

    root = tk.Tk()
    App(root)
    agregar_boton_menu(root, "Etapa 1 · Recepción y pretratamiento")
    root.mainloop()
