# -*- coding: utf-8 -*-
"""
MENÚ PRINCIPAL · Simulador de una planta de ácido sulfúrico (proceso de contacto)
=================================================================================

Desde aquí se abre el simulador de cada etapa SIN tener que correrlo antes.

¿Cómo funciona?
  1. Al dar clic en "Abrir simulador", el menú lanza el archivo .py de esa etapa
     como un programa aparte (subprocess) y se oculta.
  2. Cada simulador tiene arriba el botón "⟵ Regresar al menú" (módulo
     boton_menu.py). Al presionarlo, el simulador se cierra.
  3. El menú detecta que el simulador se cerró y vuelve a aparecer.

¿Por qué como programa aparte y no todo en una sola ventana?
  Cada integrante generó su simulador por separado: unos crean su propia
  ventana tk.Tk(), otros usan un Frame, cada uno con sus estilos ttk y sus
  ciclos after(). Abrir cada uno en su propio proceso evita que choquen entre
  sí y permite que cada archivo siga funcionando solo (F5 en VS Code).

Los archivos se buscan por su prefijo (E1_, E2_, ...), así que aunque se cambie
el resto del nombre del archivo, el menú lo sigue encontrando.

Requisitos: Python 3.8+ (solo biblioteca estándar).
"""

import glob
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox

from boton_menu import VARIABLE_MENU

CARPETA = os.path.dirname(os.path.abspath(__file__))
TITULO = "Obtención de Ácido Sulfúrico"

# ---------------------------------------------------------------------------
# Simuladores: prefijo del archivo, etapa, título, equipo, descripción
# ---------------------------------------------------------------------------
SIMULADORES = [
    {
        "prefijo": "E1",
        "titulo": "Recepción y pretratamiento",
        "equipo": "Romi y Brayan",
        "desc": "Llegada del azufre en camión, fusión con vapor, filtrado "
                "y secado del aire de proceso.",
        "color": "#4f8a8b",
    },
    {
        "prefijo": "E2",
        "titulo": "Oxidación del azufre",
        "equipo": "Erick y Jaziel",
        "desc": "Horno R101: combustión  S + O₂ → SO₂  y recuperación de "
                "calor en la caldera E101.",
        "color": "#c0603a",
    },
    {
        "prefijo": "E3",
        "titulo": "Oxidación catalítica del SO₂",
        "equipo": "Saúl y Ares",
        "desc": "Convertidor de lechos con V₂O₅:  2 SO₂ + O₂ ⇌ 2 SO₃  "
                "con absorción intermedia.",
        "color": "#b8860b",
    },
    {
        "prefijo": "E4",
        "titulo": "Absorción del SO₃",
        "equipo": "Gloria y Javi",
        "desc": "Columnas de absorción C102 / C103: el SO₃ se absorbe en "
                "ácido sulfúrico concentrado.",
        "color": "#5a7fb5",
    },
    {
        "prefijo": "E5",
        "titulo": "Dilución y almacenamiento",
        "equipo": "Macario y Gio",
        "desc": "Dilución del H₂SO₄ producido a la concentración de "
                "producto y balance de las columnas de absorción.",
        "color": "#7a5ea8",
    },
]

# Colores
BG = "#10202e"
BG_CARD = "#1b3347"
ACENTO = "#f2b705"
TEXTO = "#f4f4f4"
TEXTO_SUAVE = "#9fb8cc"
BOTON = "#2a5d84"
BOTON_HOVER = "#3a7db0"


def buscar_archivo(prefijo):
    """Devuelve la ruta del .py que empieza con 'E1_', 'E2_', ... o None."""
    candidatos = sorted(glob.glob(os.path.join(CARPETA, f"{prefijo}_*.py")))
    return candidatos[0] if candidatos else None


class MenuSimuladores(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Menú de simuladores · {TITULO}")
        self.geometry("1060x720")
        self.minsize(900, 640)
        self.configure(bg=BG)

        self.proceso = None      # simulador que está abierto (subprocess)
        self.log_errores = None  # archivo temporal donde se guardan sus errores
        self.sim_abierto = None

        self._encabezado()
        self._diagrama_proceso()
        self._tarjetas()
        self._pie()

        self.protocol("WM_DELETE_WINDOW", self.salir)

    # ------------------------------------------------------------ encabezado
    def _encabezado(self):
        tk.Label(self, text="SIMULADOR DE PROCESOS · INGENIERÍA QUÍMICA",
                 font=("Helvetica", 11, "bold"), fg=ACENTO, bg=BG).pack(pady=(22, 0))
        tk.Label(self, text=TITULO, font=("Georgia", 28, "bold"),
                 fg=TEXTO, bg=BG).pack(pady=(4, 2))
        tk.Label(self, text="H₂SO₄  •  Proceso de contacto (doble absorción)",
                 font=("Helvetica", 12, "italic"), fg=TEXTO_SUAVE, bg=BG).pack()
        tk.Frame(self, bg=ACENTO, height=3, width=320).pack(pady=14)

    # ------------------------------------------- diagrama de flujo (clicable)
    def _diagrama_proceso(self):
        """Tira con las 5 etapas en orden. Cada caja también abre su simulador."""
        self.canvas = tk.Canvas(self, height=74, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="x", padx=30)
        self.canvas.bind("<Configure>", lambda e: self._dibujar_diagrama())

    def _dibujar_diagrama(self):
        c = self.canvas
        c.delete("all")
        ancho = c.winfo_width()
        if ancho < 300:          # la ventana aún no termina de dibujarse
            return
        n = len(SIMULADORES)
        flecha = 34
        caja = (ancho - flecha * (n - 1)) / n
        y0, y1 = 8, 66
        for i, sim in enumerate(SIMULADORES):
            x0 = i * (caja + flecha)
            x1 = x0 + caja
            tag = f"etapa{i}"
            c.create_rectangle(x0, y0, x1, y1, fill=sim["color"], outline="",
                               tags=(tag,))
            c.create_text((x0 + x1) / 2, y0 + 17, text=f"ETAPA {i + 1}",
                          fill="white", font=("Helvetica", 9, "bold"), tags=(tag,))
            c.create_text((x0 + x1) / 2, y0 + 38, text=sim["titulo"],
                          fill="white", font=("Helvetica", 9), width=caja - 10,
                          tags=(tag,))
            c.tag_bind(tag, "<Button-1>", lambda e, s=sim: self.abrir(s))
            c.tag_bind(tag, "<Enter>", lambda e: c.config(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.config(cursor=""))
            if i < n - 1:
                c.create_line(x1 + 4, (y0 + y1) / 2, x1 + flecha - 4, (y0 + y1) / 2,
                              fill=ACENTO, width=3, arrow="last",
                              arrowshape=(10, 12, 5))

    # ------------------------------------------------------------ tarjetas
    def _tarjetas(self):
        tk.Label(self, text="Elige un simulador", font=("Helvetica", 15, "bold"),
                 fg=ACENTO, bg=BG).pack(pady=(16, 6))

        rejilla = tk.Frame(self, bg=BG)
        rejilla.pack(fill="both", expand=True, padx=30)
        columnas = 3
        for col in range(columnas):
            rejilla.columnconfigure(col, weight=1, uniform="col")

        for i, sim in enumerate(SIMULADORES):
            fila, col = divmod(i, columnas)
            self._tarjeta(rejilla, i, sim).grid(row=fila, column=col,
                                                 sticky="nsew", padx=8, pady=8)

    def _tarjeta(self, padre, i, sim):
        existe = buscar_archivo(sim["prefijo"]) is not None

        t = tk.Frame(padre, bg=BG_CARD)
        tk.Frame(t, bg=sim["color"], height=5).pack(fill="x")

        tk.Label(t, text=f"ETAPA {i + 1}", font=("Helvetica", 9, "bold"),
                 fg=sim["color"] if existe else "#777", bg=BG_CARD).pack(
            anchor="w", padx=14, pady=(10, 0))
        tk.Label(t, text=sim["titulo"], font=("Georgia", 14, "bold"),
                 fg=TEXTO, bg=BG_CARD, anchor="w", justify="left",
                 wraplength=290).pack(anchor="w", padx=14)
        tk.Label(t, text=f"Equipo: {sim['equipo']}", font=("Helvetica", 10, "italic"),
                 fg=TEXTO_SUAVE, bg=BG_CARD).pack(anchor="w", padx=14, pady=(2, 6))
        tk.Label(t, text=sim["desc"], font=("Helvetica", 10), fg=TEXTO,
                 bg=BG_CARD, justify="left", anchor="w",
                 wraplength=290).pack(anchor="w", padx=14, fill="x")

        if existe:
            b = tk.Button(t, text="▶  Abrir simulador", font=("Helvetica", 11, "bold"),
                          fg=TEXTO, bg=BOTON, activebackground=BOTON_HOVER,
                          activeforeground="white", relief="flat", cursor="hand2",
                          pady=5, command=lambda: self.abrir(sim))
            b.bind("<Enter>", lambda e: b.config(bg=BOTON_HOVER))
            b.bind("<Leave>", lambda e: b.config(bg=BOTON))
        else:
            b = tk.Button(t, text=f"Archivo {sim['prefijo']}_*.py no encontrado",
                          font=("Helvetica", 10), fg="#999", bg="#2a3a48",
                          relief="flat", state="disabled", pady=5)
        b.pack(side="bottom", fill="x", padx=14, pady=12)
        return t

    # ------------------------------------------------------------------ pie
    def _pie(self):
        pie = tk.Frame(self, bg=BG)
        pie.pack(fill="x", padx=38, pady=(4, 16))
        tk.Button(pie, text="Acerca del proyecto", font=("Helvetica", 10),
                  fg=BG, bg=ACENTO, relief="flat", cursor="hand2", padx=10,
                  command=self.acerca_de).pack(side="left")
        tk.Button(pie, text="Salir", font=("Helvetica", 10), fg=TEXTO,
                  bg="#6b2b2b", activebackground="#8a3a3a", relief="flat",
                  cursor="hand2", padx=18, command=self.salir).pack(side="right")
        self.estado = tk.Label(pie, text="Selecciona una etapa para comenzar.",
                               font=("Helvetica", 10, "italic"),
                               fg=TEXTO_SUAVE, bg=BG)
        self.estado.pack(side="left", padx=16)

    # ------------------------------------------------- abrir un simulador
    def abrir(self, sim):
        if self.proceso is not None:          # ya hay uno abierto
            return
        ruta = buscar_archivo(sim["prefijo"])
        if ruta is None:
            messagebox.showerror(
                "Archivo no encontrado",
                f"No se encontró el archivo {sim['prefijo']}_*.py en:\n{CARPETA}")
            return

        entorno = os.environ.copy()
        entorno[VARIABLE_MENU] = "1"           # avisa al simulador que vino del menú
        entorno["PYTHONIOENCODING"] = "utf-8"

        self.log_errores = tempfile.TemporaryFile()
        try:
            self.proceso = subprocess.Popen([sys.executable, ruta], cwd=CARPETA,
                                            env=entorno, stderr=self.log_errores)
        except OSError as e:
            self.log_errores.close()
            messagebox.showerror("No se pudo abrir", str(e))
            return

        self.sim_abierto = sim
        self.withdraw()                        # oculta el menú
        self.after(300, self._vigilar_simulador)

    def _vigilar_simulador(self):
        """Revisa cada 0.3 s si el simulador sigue abierto."""
        if self.proceso.poll() is None:
            self.after(300, self._vigilar_simulador)
            return

        codigo = self.proceso.returncode
        self.log_errores.seek(0)
        errores = self.log_errores.read().decode("utf-8", errors="replace")
        self.log_errores.close()
        sim = self.sim_abierto
        self.proceso = self.log_errores = self.sim_abierto = None

        # Vuelve a mostrar el menú
        self.deiconify()
        self.lift()
        self.focus_force()

        if codigo != 0:
            ultimas = "\n".join(errores.strip().splitlines()[-12:])
            messagebox.showerror(
                "El simulador se cerró con un error",
                f"Etapa {sim['prefijo'][1:]} · {sim['titulo']}\n\n{ultimas}")
            self.estado.config(text=f"⚠ La etapa {sim['prefijo'][1:]} terminó con error.")
        else:
            self.estado.config(text=f"Regresaste de: Etapa {sim['prefijo'][1:]} · "
                                    f"{sim['titulo']}")

    # ----------------------------------------------------------- utilidades
    def acerca_de(self):
        equipos = "\n".join(f"  Etapa {i + 1}: {s['titulo']} — {s['equipo']}"
                            for i, s in enumerate(SIMULADORES))
        messagebox.showinfo(
            "Acerca del proyecto",
            f"{TITULO}\nIngeniería de Procesos · Ingeniería Química\n\n"
            f"Simulador de una planta de ácido sulfúrico por el proceso de "
            f"contacto. Cada etapa fue desarrollada por un equipo con ayuda de "
            f"inteligencia artificial.\n\n{equipos}")

    def salir(self):
        if self.proceso is not None and self.proceso.poll() is None:
            self.proceso.terminate()
        self.destroy()


if __name__ == "__main__":
    MenuSimuladores().mainloop()
