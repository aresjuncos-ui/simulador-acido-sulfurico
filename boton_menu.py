# -*- coding: utf-8 -*-
"""
boton_menu.py
=============
Módulo compartido por todos los simuladores de la planta de ácido sulfúrico.

Agrega a la ventana de cualquier simulador una barra superior con el botón
"⟵ Regresar al menú". Así no hay que copiar el mismo código en cada archivo:
cada simulador solo hace

    from boton_menu import agregar_boton_menu
    agregar_boton_menu(ventana, "Etapa 3 · Convertidor catalítico")

¿Cómo funciona?
  * Si el simulador se abrió DESDE el menú, el menú está esperando a que
    esta ventana se cierre. El botón solo cierra el simulador y el menú
    vuelve a aparecer solito.
  * Si el simulador se abrió SOLO (por ejemplo con F5 en VS Code), el botón
    abre el menú principal y luego cierra el simulador.
"""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox

# Variable de entorno que pone el menú al abrir un simulador.
VARIABLE_MENU = "MENU_SIMULADORES_H2SO4"

CARPETA = os.path.dirname(os.path.abspath(__file__))
ARCHIVO_MENU = os.path.join(CARPETA, "Menu_Simuladores.py")

# Colores (los mismos del menú principal)
BG_BARRA = "#10202e"
ACENTO = "#f2b705"
TEXTO = "#f4f4f4"
BOTON = "#2a5d84"
BOTON_HOVER = "#3a7db0"


def abierto_desde_menu():
    """True si este simulador lo lanzó el menú principal."""
    return os.environ.get(VARIABLE_MENU) == "1"


def regresar_al_menu(ventana, confirmar=True):
    """Cierra el simulador y regresa al menú principal."""
    if confirmar and not messagebox.askyesno(
            "Regresar al menú",
            "¿Cerrar este simulador y regresar al menú principal?\n\n"
            "Los resultados que no hayas exportado se perderán.",
            parent=ventana):
        return

    if not abierto_desde_menu():
        # Se ejecutó solo: hay que abrir el menú nosotros.
        if os.path.exists(ARCHIVO_MENU):
            subprocess.Popen([sys.executable, ARCHIVO_MENU], cwd=CARPETA)
        else:
            messagebox.showwarning(
                "Menú no encontrado",
                f"No encontré el archivo del menú:\n{ARCHIVO_MENU}",
                parent=ventana)
            return

    ventana.destroy()


def agregar_boton_menu(ventana, titulo=""):
    """
    Inserta una barra delgada en la parte de ARRIBA de la ventana con el
    botón para regresar al menú y (opcional) el nombre del simulador.

    Se usa .pack(before=...) para que quede encima de todo lo que el
    simulador ya había construido, sin mover ni romper su diseño.
    """
    barra = tk.Frame(ventana, bg=BG_BARRA)

    btn = tk.Button(
        barra, text="⟵  Regresar al menú", font=("Segoe UI", 10, "bold"),
        fg=TEXTO, bg=BOTON, activebackground=BOTON_HOVER,
        activeforeground="white", relief="flat", cursor="hand2",
        padx=12, pady=3, command=lambda: regresar_al_menu(ventana))
    btn.pack(side="left", padx=8, pady=5)
    btn.bind("<Enter>", lambda e: btn.config(bg=BOTON_HOVER))
    btn.bind("<Leave>", lambda e: btn.config(bg=BOTON))

    if titulo:
        tk.Label(barra, text=titulo, font=("Segoe UI", 11, "bold"),
                 fg=ACENTO, bg=BG_BARRA).pack(side="left", padx=10)

    tk.Label(barra, text="Planta de ácido sulfúrico · Proceso de contacto",
             font=("Segoe UI", 9, "italic"), fg="#9fb8cc",
             bg=BG_BARRA).pack(side="right", padx=10)

    # Colocar la barra antes (encima) del primer widget que ya exista.
    hijos = [w for w in ventana.pack_slaves() if w is not barra]
    if hijos:
        barra.pack(side="top", fill="x", before=hijos[0])
    else:
        barra.pack(side="top", fill="x")

    # Atajo de teclado: Esc también regresa al menú.
    ventana.bind("<Escape>", lambda e: regresar_al_menu(ventana))
    return barra
