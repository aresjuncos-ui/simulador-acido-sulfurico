import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# ----------------------------------------------------------------------------
# Datos y modelo
# ----------------------------------------------------------------------------
M = {"SO2": 64.066, "SO3": 80.063, "O2": 31.998, "N2": 28.013,
     "H2SO4": 98.079, "H2O": 18.015}                      # kg/kmol
COMP = ["SO2", "SO3", "O2", "N2", "H2SO4", "H2O"]

# (clave, etiqueta, valor por defecto)
CAMPOS = [
    ("Alimentación al convertidor (R102)", [
        ("so2_0", "SO₂ alimentado (kg/h)", 45.444),
        ("o2_0", "O₂ alimentado (kg/h)", 22.699),
        ("n2", "N₂ (kg/h)", 156.354),
        ("x3", "Conv. acumulada lecho 3 (%)", 93.0),
        ("x4", "Conv. acumulada lecho 4 (%)", 98.6),
        ("x5", "Conv. acumulada lecho 5 (%)", 99.7)]),
    ("Primera adsorción · C102", [
        ("eta1", "Eficiencia absorción SO₃ (%)", 100.0),
        ("tg1_in", "T gas entrada (°C)", 175.0),
        ("tg1_out", "T gas salida (°C)", 71.0),
        ("ta1_in", "T ácido entrada (°C)", 71.0),
        ("w1_in", "H₂SO₄ entrada (% p)", 98.5),
        ("w1_out", "H₂SO₄ salida (% p)", 99.3)]),
    ("Segunda adsorción · C103", [
        ("eta2", "Eficiencia absorción SO₃ (%)", 99.9),
        ("tg2_in", "T gas entrada (°C)", 163.0),
        ("ta2_in", "T ácido entrada (°C)", 77.0),
        ("w2_in", "H₂SO₄ entrada (% p)", 98.5),
        ("w2_out", "H₂SO₄ salida (% p)", 98.7)]),
    ("Propiedades y dilución", [
        ("cp", "cp del ácido (kJ/kg·K)", 1.40),
        ("dh", "Calor de absorción (kJ/mol SO₃)", 132.5),
        ("w_dil", "Conc. objetivo tras dilución (% p)", 98.5)]),
]
ETIQUETAS = {k: e for _, campos in CAMPOS for k, e, _ in campos}
DEFECTOS = {k: v for _, campos in CAMPOS for k, _, v in campos}


def columna(m_so3, w_in, w_out, t_in, cp, dh, w_dil):
    """Balance de una torre de absorción. SO3 + H2O -> H2SO4.
    Se calcula el flujo de ácido necesario para pasar de w_in a w_out."""
    k = M["H2SO4"] / M["SO3"]                  # kg H2SO4 formado por kg SO3
    fi, fo, fd = w_in / 100, w_out / 100, w_dil / 100
    A_in = m_so3 * (k - fo) / (fo - fi)         # kg/h de ácido de entrada
    H_in, W_in = fi * A_in, (1 - fi) * A_in
    H_out = H_in + k * m_so3
    W_out = W_in - (M["H2O"] / M["SO3"]) * m_so3
    A_out = H_out + W_out
    n_so3 = m_so3 / M["SO3"]                    # kmol/h
    dT = n_so3 * dh * 1000 / (A_out * cp) if A_out > 0 else 0.0
    agua_dil = max(H_out / fd - A_out, 0.0)     # agua a añadir en el tanque
    return {"A_in": A_in, "A_out": A_out,
            "ac_in": {"H2SO4": H_in, "H2O": W_in},
            "ac_out": {"H2SO4": H_out, "H2O": W_out},
            "dT": dT, "T_out": t_in + dT, "agua_dil": agua_dil,
            "acido_formado": k * m_so3}


def simular(p):
    # Validaciones
    if not (0 <= p["x3"] <= p["x4"] <= p["x5"] <= 100):
        raise ValueError("Las conversiones acumuladas deben cumplir 0 ≤ X3 ≤ X4 ≤ X5 ≤ 100.")
    for e in ("eta1", "eta2"):
        if not 0 <= p[e] <= 100:
            raise ValueError("Las eficiencias de absorción deben estar entre 0 y 100 %.")
    for a, b in (("w1_in", "w1_out"), ("w2_in", "w2_out")):
        if not 0 < p[a] < p[b] < 100:
            raise ValueError("Se requiere 0 < % H₂SO₄ de entrada < % de salida < 100 en cada torre.")
    if p["cp"] <= 0 or not 0 < p["w_dil"] < 100:
        raise ValueError("cp debe ser > 0 y la concentración objetivo debe estar entre 0 y 100 %.")

    n0 = p["so2_0"] / M["SO2"]                              # kmol/h SO2 al convertidor
    n_so3_3 = n0 * p["x3"] / 100                            # SO3 tras lecho 3
    n_so2_3 = n0 - n_so3_3
    o2_3 = p["o2_0"] - 0.5 * n_so3_3 * M["O2"]
    if o2_3 < 0:
        raise ValueError("El O₂ alimentado es insuficiente para esa conversión.")

    # ---------------- Primera adsorción (C102) ----------------
    gas1_in = {"SO2": n_so2_3 * M["SO2"], "SO3": n_so3_3 * M["SO3"], "O2": o2_3, "N2": p["n2"]}
    abs1 = n_so3_3 * p["eta1"] / 100
    n_so3_res1 = n_so3_3 - abs1
    gas1_out = dict(gas1_in, SO3=n_so3_res1 * M["SO3"])
    c1 = columna(abs1 * M["SO3"], p["w1_in"], p["w1_out"], p["ta1_in"], p["cp"], p["dh"], p["w_dil"])

    # ---------------- Lechos 4 y 5 (entre adsorciones) ----------------
    n_so2_5 = n0 * (1 - p["x5"] / 100)
    formado45 = n_so2_3 - n_so2_5                           # SO3 formado en lechos 4 y 5
    n_so3_2 = n_so3_res1 + formado45
    o2_5 = o2_3 - 0.5 * formado45 * M["O2"]
    if o2_5 < 0:
        raise ValueError("El O₂ alimentado es insuficiente para la conversión final.")
    gas2_in = {"SO2": n_so2_5 * M["SO2"], "SO3": n_so3_2 * M["SO3"], "O2": o2_5, "N2": p["n2"]}

    # ---------------- Segunda adsorción (C103) ----------------
    abs2 = n_so3_2 * p["eta2"] / 100
    gas2_out = dict(gas2_in, SO3=(n_so3_2 - abs2) * M["SO3"])
    c2 = columna(abs2 * M["SO3"], p["w2_in"], p["w2_out"], p["ta2_in"], p["cp"], p["dh"], p["w_dil"])

    # ---------------- Globales ----------------
    n_cola = sum(gas2_out[c] / M[c] for c in gas2_out)
    return {
        "gas1_in": gas1_in, "gas1_out": gas1_out, "c1": c1,
        "gas2_in": gas2_in, "gas2_out": gas2_out, "c2": c2,
        "conv_global": (n0 - n_so2_5) / n0 * 100 if n0 else 0.0,
        "abs_global": (abs1 + abs2) / (n0 - n_so2_5) * 100 if n0 > n_so2_5 else 0.0,
        "so2_ppm": gas2_out["SO2"] / M["SO2"] / n_cola * 1e6,
        "acido_total": c1["acido_formado"] + c2["acido_formado"],
        "agua_dil_total": c1["agua_dil"] + c2["agua_dil"],
        "p": p,
    }


# ----------------------------------------------------------------------------
# Interfaz gráfica
# ----------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Simulador · Primera y segunda adsorción de SO₃ (C102 / C103)")
        self.geometry("1280x800")
        self.minsize(1100, 700)
        self.vars = {}
        self.res = None
        self._ui()
        self.correr()

    # ---------- construcción ----------
    def _ui(self):
        ttk.Style(self).theme_use("clam")
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        for i, (titulo, campos) in enumerate(CAMPOS):
            lf = ttk.LabelFrame(top, text=titulo, padding=6)
            lf.grid(row=0, column=i, sticky="nsew", padx=4)
            top.columnconfigure(i, weight=1)
            for r, (k, etq, val) in enumerate(campos):
                ttk.Label(lf, text=etq).grid(row=r, column=0, sticky="w", pady=1)
                v = tk.StringVar(value=str(val))
                self.vars[k] = v
                e = ttk.Entry(lf, textvariable=v, width=9, justify="right")
                e.grid(row=r, column=1, padx=(8, 0), pady=1)
                e.bind("<Return>", lambda _e: self.correr())

        barra = ttk.Frame(self, padding=(10, 2))
        barra.pack(fill="x")
        ttk.Button(barra, text="▶ Simular", command=self.correr).pack(side="left")
        ttk.Button(barra, text="↺ Valores de la tesis", command=self.restaurar).pack(side="left", padx=6)
        ttk.Button(barra, text="⭳ Exportar CSV", command=self.exportar).pack(side="left")
        self.estado = ttk.Label(barra, text="", foreground="#a33")
        self.estado.pack(side="left", padx=12)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=6)

        # Pestaña diagrama
        t0 = ttk.Frame(self.nb)
        self.nb.add(t0, text="Diagrama")
        self.cv = tk.Canvas(t0, bg="white", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda _e: self.dibujar())

        # Pestañas de cada columna
        self.tablas, self.textos = {}, {}
        for clave, nombre in (("c1", "Primera adsorción · C102"), ("c2", "Segunda adsorción · C103")):
            fr = ttk.Frame(self.nb, padding=6)
            self.nb.add(fr, text=nombre)
            cols = ("corr", "T") + tuple(COMP) + ("tot", "pct")
            tv = ttk.Treeview(fr, columns=cols, show="headings", height=5)
            enc = {"corr": "Corriente", "T": "T (°C)", "tot": "Total (kg/h)", "pct": "% p H₂SO₄"}
            for c in cols:
                tv.heading(c, text=enc.get(c, c + " (kg/h)"))
                tv.column(c, width=170 if c == "corr" else 95, anchor="w" if c == "corr" else "e")
            tv.pack(fill="x")
            tx = tk.Text(fr, height=14, font=("Consolas", 11), wrap="word", bg="#fafafa")
            tx.pack(fill="both", expand=True, pady=(8, 0))
            self.tablas[clave], self.textos[clave] = tv, tx

        # Pestaña resumen
        fr = ttk.Frame(self.nb, padding=6)
        self.nb.add(fr, text="Resumen y dilución (tanques T102/T103)")
        self.resumen = tk.Text(fr, font=("Consolas", 11), wrap="word", bg="#fafafa")
        self.resumen.pack(fill="both", expand=True)

    # ---------- acciones ----------
    def leer(self):
        p = {}
        for k, v in self.vars.items():
            try:
                p[k] = float(v.get().replace(",", "."))
            except ValueError:
                raise ValueError(f"Valor no numérico en: {ETIQUETAS[k]}")
        return p

    def correr(self):
        try:
            self.res = simular(self.leer())
        except ValueError as e:
            self.estado.config(text="⚠ " + str(e))
            return
        self.estado.config(text="")
        self.llenar()
        self.dibujar()

    def restaurar(self):
        for k, v in DEFECTOS.items():
            self.vars[k].set(str(v))
        self.correr()

    @staticmethod
    def _fila(nombre, T, s):
        tot = sum(s.get(c, 0.0) for c in COMP)
        pct = f"{s.get('H2SO4', 0) / tot * 100:.2f}" if tot and s.get("H2SO4", 0) else "—"
        vals = [f"{s.get(c, 0.0):.3f}" for c in COMP]
        return (nombre, T) + tuple(vals) + (f"{tot:.3f}", pct)

    def llenar(self):
        r, p = self.res, self.res["p"]
        datos = {
            "c1": [("Gas entrada (de E105)", f"{p['tg1_in']:.0f}", r["gas1_in"]),
                   ("Gas salida (a E104/E103)", f"{p['tg1_out']:.0f}", r["gas1_out"]),
                   ("Ácido entrada", f"{p['ta1_in']:.0f}", r["c1"]["ac_in"]),
                   ("Ácido salida (a T102)", f"{r['c1']['T_out']:.0f} (est.)", r["c1"]["ac_out"])],
            "c2": [("Gas entrada (de E107)", f"{p['tg2_in']:.0f}", r["gas2_in"]),
                   ("Gas salida (a atmósfera)", "—", r["gas2_out"]),
                   ("Ácido entrada", f"{p['ta2_in']:.0f}", r["c2"]["ac_in"]),
                   ("Ácido salida (a T103)", f"{r['c2']['T_out']:.0f} (est.)", r["c2"]["ac_out"])],
        }
        info = {"c1": ("Primera adsorción · C102 (columna de relleno + desnebulizador)", "gas1_in", "gas1_out", "c1"),
                "c2": ("Segunda adsorción · C103 (columna de relleno + desnebulizador)", "gas2_in", "gas2_out", "c2")}
        for k, filas in datos.items():
            tv = self.tablas[k]
            tv.delete(*tv.get_children())
            for nombre, T, s in filas:
                tv.insert("", "end", values=self._fila(nombre, T, s))
            titulo, gi, go, ck = info[k]
            c, gin, gout = r[ck], r[gi], r[go]
            so3_abs = gin["SO3"] - gout["SO3"]
            ef = so3_abs / gin["SO3"] * 100 if gin["SO3"] else 0.0
            txt = (f"{titulo}\n{'-' * 62}\n"
                   f"SO₃ en el gas de entrada ........ {gin['SO3']:10.3f} kg/h\n"
                   f"SO₃ absorbido ................... {so3_abs:10.3f} kg/h  ({ef:.2f} %)\n"
                   f"SO₃ residual en el gas .......... {gout['SO3']:10.4f} kg/h\n"
                   f"H₂SO₄ formado (SO₃ + H₂O) ....... {c['acido_formado']:10.3f} kg/h\n"
                   f"Flujo de ácido que circula ...... {c['A_in']:10.1f} kg/h  (entrada)\n"
                   f"Concentración ácido ............. {p['w1_in' if k == 'c1' else 'w2_in']:.2f} % → "
                   f"{p['w1_out' if k == 'c1' else 'w2_out']:.2f} % p\n"
                   f"Calor liberado .................. {so3_abs / M['SO3'] * p['dh'] * 1000:10.0f} kJ/h\n"
                   f"Aumento de T del ácido (estimado) {c['dT']:10.1f} °C  (balance adiabático simple)\n"
                   f"Agua para diluir a {p['w_dil']:.1f} % en el tanque {'T102' if k == 'c1' else 'T103'}: "
                   f"{c['agua_dil']:.3f} kg/h\n")
            tx = self.textos[k]
            tx.delete("1.0", "end")
            tx.insert("end", txt)

        c1, c2 = r["c1"], r["c2"]
        res = (f"RESUMEN GLOBAL DE LA DOBLE ADSORCIÓN\n{'=' * 62}\n"
               f"Conversión global de SO₂ a SO₃ ............ {r['conv_global']:.2f} %\n"
               f"SO₃ absorbido (C102 + C103) / formado ..... {r['abs_global']:.2f} %\n"
               f"SO₂ en el gas de cola ..................... {r['gas2_out']['SO2']:.3f} kg/h  ({r['so2_ppm']:.0f} ppmv)\n"
               f"SO₃ en el gas de cola ..................... {r['gas2_out']['SO3']:.4f} kg/h\n"
               f"H₂SO₄ producido por absorción ............. {r['acido_total']:.3f} kg/h\n\n"
               f"DILUCIÓN (agua a añadir para volver a {p['w_dil']:.1f} % p)\n{'-' * 62}\n"
               f"T102 (ácido de C101 + C102): {c1['agua_dil']:.3f} kg/h de agua\n"
               f"T103 (ácido de C103):        {c2['agua_dil']:.3f} kg/h de agua\n"
               f"Total:                       {r['agua_dil_total']:.3f} kg/h\n\n"
               "Notas del modelo\n"
               "• Balance de masa por componente; SO₃ + H₂O → H₂SO₄ ocurre en la fase líquida.\n"
               "• Flujo de ácido calculado para lograr la concentración de salida indicada.\n"
               "• Aumento de T: calor de absorción / (m·cp), sin pérdidas ni calor del gas.\n"
               "• Las temperaturas del gas son datos de la tesis (no se calculan).\n")
        self.resumen.delete("1.0", "end")
        self.resumen.insert("end", res)

    # ---------- diagrama ----------
    def dibujar(self):
        cv, r = self.cv, self.res
        cv.delete("all")
        if not r:
            return
        W, H = max(cv.winfo_width(), 900), max(cv.winfo_height(), 420)
        p = r["p"]
        tot = lambda s: sum(s.get(c, 0) for c in COMP)
        fnt, fb = ("Segoe UI", 10), ("Segoe UI", 11, "bold")
        y0, y1 = 70, H - 70
        xs = [W * 0.30, W * 0.72]  # centros de columnas
        cw = 90

        def torre(xc, nombre):
            cv.create_rectangle(xc - cw / 2, y0, xc + cw / 2, y1, fill="#e8eef7", outline="#345", width=2)
            cv.create_rectangle(xc - cw / 2, y0, xc + cw / 2, y0 + 25, fill="#cfd8e8", outline="#345")
            cv.create_text(xc, y0 - 14, text=nombre, font=fb)
            cv.create_text(xc, (y0 + y1) / 2, text="relleno", font=fnt, fill="#678")

        def flecha(x0, y_0, x1, y_1, color):
            cv.create_line(x0, y_0, x1, y_1, arrow=tk.LAST, width=2, fill=color)

        torre(xs[0], "C102 · 1.ª adsorción")
        torre(xs[1], "C103 · 2.ª adsorción")
        # Lechos 1-3 (izquierda) y 4-5 (centro)
        for (xa, xb, tx) in ((20, W * 0.30 - 190, "Lechos 1-3"), (W * 0.46, W * 0.58, "Lechos 4-5")):
            cv.create_rectangle(xa, y1 - 95, xb, y1 - 40, fill="#fbe9d7", outline="#a63")
            cv.create_text((xa + xb) / 2, y1 - 67, text=tx, font=fnt)

        gas, ac = "#c0392b", "#1f6fb2"
        # Gas a C102
        flecha(W * 0.30 - 190, y1 - 67, xs[0] - cw / 2, y1 - 67, gas)
        cv.create_text(W * 0.30 - 105, y1 - 105, font=fnt, fill=gas,
                       text=f"Gas {tot(r['gas1_in']):.1f} kg/h\nSO₃ {r['gas1_in']['SO3']:.2f}  {p['tg1_in']:.0f} °C")
        # C102 -> lechos 4-5
        flecha(xs[0] + cw / 2, y0 + 12, W * 0.52, y0 + 12, gas)
        flecha(W * 0.52, y0 + 12, W * 0.52, y1 - 95, gas)
        cv.create_text(W * 0.45, y0 - 4, font=fnt, fill=gas,
                       text=f"Gas a lechos 4-5 · {p['tg1_out']:.0f} °C  SO₃ {r['gas1_out']['SO3']:.3f}")
        # Lechos 4-5 -> C103
        flecha(W * 0.58, y1 - 67, xs[1] - cw / 2, y1 - 67, gas)
        cv.create_text(W * 0.63, y1 - 105, font=fnt, fill=gas,
                       text=f"Gas {tot(r['gas2_in']):.1f} kg/h\nSO₃ {r['gas2_in']['SO3']:.2f}  {p['tg2_in']:.0f} °C")
        # Cola
        flecha(xs[1], y0 + 25, xs[1], 28, gas)
        cv.create_text(xs[1] + 110, 38, font=fnt, fill=gas, anchor="w",
                       text=f"Cola: SO₂ {r['gas2_out']['SO2']:.3f}  SO₃ {r['gas2_out']['SO3']:.4f} kg/h")
        # Ácido
        for xc, c, w_in, w_out, ta, nm in ((xs[0], r["c1"], p["w1_in"], p["w1_out"], p["ta1_in"], "T102"),
                                            (xs[1], r["c2"], p["w2_in"], p["w2_out"], p["ta2_in"], "T103")):
            flecha(xc - cw / 2 - 40, y0 + 40, xc - cw / 2, y0 + 40, ac)
            cv.create_text(xc - cw / 2 - 44, y0 + 40, anchor="e", font=fnt, fill=ac,
                           text=f"Ácido {c['A_in']:.0f} kg/h\n{w_in:.1f} % · {ta:.0f} °C")
            flecha(xc + cw / 2, y1 - 20, xc + cw / 2 + 40, y1 - 20, ac)
            cv.create_text(xc + cw / 2 + 44, y1 - 20, anchor="w", font=fnt, fill=ac,
                           text=f"→ {nm}\n{w_out:.1f} % · ≈{c['T_out']:.0f} °C\n+{c['agua_dil']:.2f} kg/h H₂O")
        cv.create_text(W / 2, H - 14, font=("Segoe UI", 10, "italic"), fill="#555",
                       text=f"Conversión global {r['conv_global']:.2f} %   ·   absorción global de SO₃ {r['abs_global']:.2f} %")

    # ---------- exportar ----------
    def exportar(self):
        if not self.res:
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="resultados_adsorcion.csv")
        if not ruta:
            return
        r = self.res
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["Corriente"] + [c + " (kg/h)" for c in COMP])
            for nombre, s in (("C102 gas entrada", r["gas1_in"]), ("C102 gas salida", r["gas1_out"]),
                              ("C102 ácido entrada", r["c1"]["ac_in"]), ("C102 ácido salida", r["c1"]["ac_out"]),
                              ("C103 gas entrada", r["gas2_in"]), ("C103 gas salida", r["gas2_out"]),
                              ("C103 ácido entrada", r["c2"]["ac_in"]), ("C103 ácido salida", r["c2"]["ac_out"])):
                w.writerow([nombre] + [f"{s.get(c, 0.0):.4f}" for c in COMP])
            w.writerow([])
            w.writerow(["Parámetro", "Valor"])
            for k, v in r["p"].items():
                w.writerow([ETIQUETAS[k], v])
        messagebox.showinfo("Exportado", f"Resultados guardados en:\n{ruta}")


if __name__ == "__main__":
    # Botón "Regresar al menú" (archivo compartido boton_menu.py)
    try:
        from boton_menu import agregar_boton_menu
    except ImportError:  # si falta boton_menu.py, el simulador corre igual
        def agregar_boton_menu(*args, **kwargs):
            pass

    app = App()
    agregar_boton_menu(app, "Etapa 5 · Dilución y almacenamiento")
    app.mainloop()
