# Simulador de una planta de ácido sulfúrico (proceso de contacto)

Proyecto de **Ingeniería de Procesos** (Ingeniería Química). Simula la producción de ácido sulfúrico (H₂SO₄) por el proceso de contacto con doble absorción. Cada equipo desarrolló, con ayuda de inteligencia artificial, el simulador de una etapa del proceso.

## Etapas y equipos

| Etapa | Simulador | Equipo |
|---|---|---|
| 1 | Recepción y pretratamiento | Romi y Brayan |
| 2 | Oxidación del azufre (horno R101 + caldera E101) | Erick y Jaziel |
| 3 | Oxidación catalítica del SO₂ (convertidor con V₂O₅) | Saúl y Ares |
| 4 | Absorción del SO₃ (columnas C102 / C103) | Gloria y Javi |
| 5 | Dilución y almacenamiento del ácido | Macario y Gio |

## Cómo ejecutarlo

Requisitos: **Python 3.8 o más reciente**. No hace falta instalar nada más, solo la biblioteca estándar (Tkinter ya viene incluido).

```bash
python Menu_Simuladores.py
```

Desde el menú se abre cualquier simulador con un clic. Cada simulador tiene el botón **"⟵ Regresar al menú"** (o la tecla `Esc`) para volver y explorar otro. También se puede correr cada simulador por separado, por ejemplo con F5 en VS Code.

## Estructura

```
Menu_Simuladores.py   Menú principal: abre cada simulador como un proceso aparte
boton_menu.py         Módulo compartido: barra con el botón "Regresar al menú"
E1_...py … E5_...py   Simulador de cada etapa
```

El menú busca los simuladores por su prefijo (`E1_`, `E2_`, …), así que el resto del nombre del archivo puede cambiar.

## Uso de inteligencia artificial

<!-- Cada equipo agrega aquí la herramienta que usó, los prompts principales y cómo los fue ajustando. -->

_Pendiente: cada equipo documenta aquí sus prompts._
