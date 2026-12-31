# Zine glitch

Hacé doble clic en **Glitch.bat** y elegí una o varias imágenes. También podés arrastrarlas encima del archivo. El lanzador usa `uv` para preparar el entorno automáticamente.

El programa guarda un PNG junto a cada foto. Por ejemplo, de `viaje.jpg` sale `viaje_glitched.png`. Si ya existe, suma un número. Conserva las dimensiones de la imagen orientada y pone fondo blanco donde había transparencia. En archivos animados procesa el primer cuadro.

## Probar variantes

Abrí PowerShell en esta carpeta y cambiá la ruta de la foto. Las tres variantes están en [la comparación](comparacion.png).

```powershell
.\Glitch.bat "C:\Fotos\viaje.jpg"
.\Glitch.bat "C:\Fotos\viaje.jpg" --periodo 3 -o fino.png
.\Glitch.bat "C:\Fotos\viaje.jpg" --periodo 12 -o ancho.png
```

| Opción | Efecto |
| --- | --- |
| `--periodo 5` | Controla cuántos tonos recorre cada ciclo. Bajalo para obtener grano fino o subilo para ensanchar las ondas. |
| `--pixel 2` | Fija el tamaño de cada punto en píxeles. Por defecto se ajusta al tamaño de la foto para imitar la escala del zine. |
| `--semilla 42` | Cambiá el número para obtener otra variante reproducible. |
| `--fase 0.25` | Desplaza el ciclo un cuarto de vuelta. |
| `--color 1` | Controla el desfase entre canales. Probá 0 para una trama casi gris o 2 para separar más los canales. |
| `-o nombre.png` | Elige el destino para una sola imagen. Si existe, el programa avisa y lo deja intacto. |

## Cómo funciona

El efecto se estimó a partir de los JPEG del PDF. El script traduce los tonos de la foto en pares de píxeles con canales intercalados. En las zonas lisas aparecen curvas de nivel y en las texturas se forma grano. Para recrear las oscilaciones de color de la referencia, reduce las frecuencias de color en bloques de 16 × 16 antes de simular la compresión JPEG. Guarda el resultado en PNG para evitar otra compresión con pérdida.

Es una aproximación. Las ondas dependen de los tonos de cada foto y se ven mejor en cielos, niebla o fondos con degradados. En blanco o negro puro casi no hay variación. El programa funciona sin el PDF y procesa todo localmente. El paisaje de ejemplo es el fondo de Windows `ThemeC/img29.jpg`.

## Usar uv desde la terminal

Con `uv` instalado, abrí la terminal en la carpeta del proyecto. La primera ejecución prepara `.venv` con Python 3.14 y las versiones de NumPy y Pillow registradas en `uv.lock`. Puede necesitar internet para descargarlas.

```powershell
uv run zine_glitch.py "foto.jpg"
uv run zine_glitch.py "foto.jpg" --periodo 12 -o ancho.png
```

Para preparar el entorno sin procesar fotos, ejecutá `uv sync --locked`. Para correr las pruebas usá `uv run --locked python -m unittest -v`. El selector gráfico usa Tkinter y se abre al ejecutar `uv run zine_glitch.py` sin argumentos.
