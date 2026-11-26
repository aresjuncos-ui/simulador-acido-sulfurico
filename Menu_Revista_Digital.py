import tkinter as tk
from tkinter import scrolledtext, messagebox, filedialog

TITULO = "Obtención de Ácido Sulfúrico"

# ---------------------------------------------------------------------------
# Secciones de la revista: (título, borrador inicial del texto)
# ---------------------------------------------------------------------------
SECCIONES = [
    (
        "1. Introducción",
        "INTRODUCCIÓN\n\n"
        "Aquí presentaremos el ácido sulfúrico (H2SO4): qué es, por qué se le llama "
        "'el rey de los químicos' y por qué su consumo es un indicador del desarrollo "
        "industrial de un país.\n\n"
        "Ideas para desarrollar:\n"
        "- Breve historia (vitriolo, cámaras de plomo, proceso de contacto).\n"
        "- Propiedades físicas y químicas principales.\n"
        "- Importancia económica a nivel mundial.\n\n"
        "Escribe aquí tu texto...\n",
    ),
    (
        "2. Materias primas",
        "MATERIAS PRIMAS\n\n"
        "Aquí hablaremos de las fuentes de azufre necesarias para fabricar el ácido.\n\n"
        "Ideas para desarrollar:\n"
        "- Azufre elemental (Frasch, recuperado del petróleo y gas natural).\n"
        "- Piritas (FeS2) y otros sulfuros metálicos.\n"
        "- Gases de fundición de metales como fuente de SO2.\n"
        "- Aire y agua como insumos del proceso.\n\n"
        "Escribe aquí tu texto...\n",
    ),
    (
        "3. Obtención de SO2",
        "OBTENCIÓN DE DIÓXIDO DE AZUFRE (SO2)\n\n"
        "Primera etapa del proceso: quemar el azufre o tostar las piritas.\n\n"
        "Reacción principal:\n"
        "    S + O2  ->  SO2\n"
        "    4 FeS2 + 11 O2  ->  2 Fe2O3 + 8 SO2   (tostación de piritas)\n\n"
        "Ideas para desarrollar:\n"
        "- Horno de combustión y control de temperatura.\n"
        "- Purificación y secado de los gases.\n\n"
        "Escribe aquí tu texto...\n",
    ),
    (
        "4. Conversión a SO3",
        "CONVERSIÓN CATALÍTICA DE SO2 A SO3\n\n"
        "Corazón del proceso de contacto.\n\n"
        "Reacción (reversible y exotérmica):\n"
        "    2 SO2 + O2  <=>  2 SO3     (catalizador: V2O5)\n\n"
        "Ideas para desarrollar:\n"
        "- Papel del catalizador de pentóxido de vanadio.\n"
        "- Temperatura óptima (aprox. 400-450 °C) y principio de Le Châtelier.\n"
        "- Reactor de varias camas con enfriamiento intermedio.\n"
        "- Conversión simple vs. doble absorción.\n\n"
        "Escribe aquí tu texto...\n",
    ),
    (
        "5. Absorción y H2SO4",
        "ABSORCIÓN DEL SO3 Y FORMACIÓN DEL ÁCIDO\n\n"
        "El SO3 no se disuelve directamente en agua (genera neblina ácida), "
        "por eso se absorbe en ácido sulfúrico concentrado.\n\n"
        "Reacciones:\n"
        "    SO3 + H2SO4  ->  H2S2O7        (óleum)\n"
        "    H2S2O7 + H2O ->  2 H2SO4\n\n"
        "Ideas para desarrollar:\n"
        "- Torres de absorción y control de concentración (98-99 %).\n"
        "- Qué es el óleum y cómo se diluye.\n"
        "- Diagrama de flujo completo del proceso.\n\n"
        "Escribe aquí tu texto...\n",
    ),
    (
        "6. Usos y aplicaciones",
        "USOS Y APLICACIONES\n\n"
        "Aquí mostraremos para qué se utiliza el ácido sulfúrico.\n\n"
        "Ideas para desarrollar:\n"
        "- Fabricación de fertilizantes (superfosfatos, sulfato de amonio).\n"
        "- Baterías de plomo-ácido.\n"
        "- Refinación de petróleo, minería (lixiviación de cobre) y metalurgia.\n"
        "- Producción de detergentes, pigmentos, explosivos y otros químicos.\n\n"
        "Escribe aquí tu texto...\n",
    ),
    (
        "7. Seguridad y ambiente",
        "SEGURIDAD Y MEDIO AMBIENTE\n\n"
        "El ácido sulfúrico es altamente corrosivo y su producción debe controlarse.\n\n"
        "Ideas para desarrollar:\n"
        "- Equipo de protección personal y manejo seguro.\n"
        "- Regla de oro: siempre añadir ácido al agua, nunca al revés.\n"
        "- Emisiones de SO2, lluvia ácida y tecnologías de control.\n"
        "- Almacenamiento, transporte y respuesta ante derrames.\n\n"
        "Escribe aquí tu texto...\n",
    ),
]

# Colores
BG = "#10202e"
BG_CARD = "#1b3347"
ACENTO = "#f2b705"
TEXTO = "#f4f4f4"
BOTON = "#2a5d84"
BOTON_HOVER = "#3a7db0"


class Revista(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Revista Digital - {TITULO}")
        self.geometry("900x650")
        self.minsize(750, 550)
        self.configure(bg=BG)

        self.contenedor = tk.Frame(self, bg=BG)
        self.contenedor.pack(fill="both", expand=True)

        self.paginas = {}          # nombre -> Frame
        self.cuadros_texto = []    # referencias a los editores

        self._crear_menu()
        for i, (titulo, texto) in enumerate(SECCIONES):
            self._crear_seccion(i, titulo, texto)

        self.mostrar("menu")

    # ------------------------------------------------------------------ menú
    def _crear_menu(self):
        frame = tk.Frame(self.contenedor, bg=BG)
        self.paginas["menu"] = frame

        tk.Label(frame, text="REVISTA DIGITAL", font=("Helvetica", 12, "bold"),
                 fg=ACENTO, bg=BG).pack(pady=(30, 0))
        tk.Label(frame, text=TITULO, font=("Georgia", 30, "bold"),
                 fg=TEXTO, bg=BG).pack(pady=(5, 5))
        tk.Label(frame, text="H2SO4  •  Proceso de contacto",
                 font=("Helvetica", 12, "italic"), fg="#9fb8cc", bg=BG).pack()

        tk.Frame(frame, bg=ACENTO, height=3, width=300).pack(pady=18)
        tk.Label(frame, text="ÍNDICE", font=("Helvetica", 16, "bold"),
                 fg=ACENTO, bg=BG).pack(pady=(0, 10))

        for i, (titulo, _) in enumerate(SECCIONES):
            b = tk.Button(
                frame, text=titulo, font=("Helvetica", 13), width=32,
                fg=TEXTO, bg=BOTON, activebackground=BOTON_HOVER,
                activeforeground="white", relief="flat", cursor="hand2",
                pady=6, command=lambda n=f"seccion{i}": self.mostrar(n),
            )
            b.pack(pady=4)
            b.bind("<Enter>", lambda e, w=b: w.config(bg=BOTON_HOVER))
            b.bind("<Leave>", lambda e, w=b: w.config(bg=BOTON))

        tk.Button(frame, text="Guardar toda la revista (.txt)",
                  font=("Helvetica", 10), fg=BG, bg=ACENTO, relief="flat",
                  cursor="hand2", command=self.guardar_todo).pack(pady=(20, 5))

    # -------------------------------------------------------------- secciones
    def _crear_seccion(self, indice, titulo, texto_inicial):
        frame = tk.Frame(self.contenedor, bg=BG)
        self.paginas[f"seccion{indice}"] = frame

        # Encabezado
        barra = tk.Frame(frame, bg=BG_CARD)
        barra.pack(fill="x")
        tk.Button(barra, text="← Volver al índice", font=("Helvetica", 11),
                  fg=TEXTO, bg=BOTON, activebackground=BOTON_HOVER,
                  relief="flat", cursor="hand2",
                  command=lambda: self.mostrar("menu")).pack(side="left", padx=10, pady=10)
        tk.Label(barra, text=titulo, font=("Georgia", 18, "bold"),
                 fg=ACENTO, bg=BG_CARD).pack(side="left", padx=15)

        # Editor de texto
        editor = scrolledtext.ScrolledText(
            frame, wrap="word", font=("Georgia", 13), bg="#fdfaf2", fg="#222",
            insertbackground="#222", padx=15, pady=15, undo=True, relief="flat",
        )
        editor.pack(fill="both", expand=True, padx=15, pady=10)
        editor.insert("1.0", texto_inicial)
        self.cuadros_texto.append((titulo, editor))

        # Pie con navegación
        pie = tk.Frame(frame, bg=BG)
        pie.pack(fill="x", padx=15, pady=(0, 12))

        if indice > 0:
            tk.Button(pie, text="← Anterior", fg=TEXTO, bg=BOTON, relief="flat",
                      cursor="hand2",
                      command=lambda: self.mostrar(f"seccion{indice-1}")).pack(side="left")
        tk.Button(pie, text="Guardar esta sección", fg=BG, bg=ACENTO, relief="flat",
                  cursor="hand2",
                  command=lambda: self.guardar_seccion(titulo, editor)).pack(side="left", padx=10)
        if indice < len(SECCIONES) - 1:
            tk.Button(pie, text="Siguiente →", fg=TEXTO, bg=BOTON, relief="flat",
                      cursor="hand2",
                      command=lambda: self.mostrar(f"seccion{indice+1}")).pack(side="right")

    # ------------------------------------------------------------- utilidades
    def mostrar(self, nombre):
        for f in self.paginas.values():
            f.pack_forget()
        self.paginas[nombre].pack(fill="both", expand=True)

    def guardar_seccion(self, titulo, editor):
        ruta = filedialog.asksaveasfilename(
            defaultextension=".txt", initialfile=titulo.replace(". ", "_") + ".txt",
            filetypes=[("Texto", "*.txt")])
        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(editor.get("1.0", "end-1c"))
            messagebox.showinfo("Guardado", "Sección guardada correctamente.")

    def guardar_todo(self):
        ruta = filedialog.asksaveasfilename(
            defaultextension=".txt", initialfile="revista_acido_sulfurico.txt",
            filetypes=[("Texto", "*.txt")])
        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(f"{TITULO.upper()}\n{'=' * 60}\n\n")
                for titulo, editor in self.cuadros_texto:
                    f.write(f"\n{'-' * 60}\n{titulo}\n{'-' * 60}\n")
                    f.write(editor.get("1.0", "end-1c") + "\n")
            messagebox.showinfo("Guardado", "Revista completa guardada.")


if __name__ == "__main__":
    Revista().mainloop()