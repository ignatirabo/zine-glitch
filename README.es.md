# <img src="web/public/icon.png" width="40" height="40" align="absmiddle" alt=""> Zine Glitch

[English](README.md) · **Español**

Convertí tus fotos en tramas de puntos y ondas de color. Probá con un cielo, un paisaje con niebla o un fondo con degradado para ver las ondas con claridad. Los detalles finos se transforman en grano.

[Abrí el editor web](https://ignatirabo.github.io/zine-glitch/) desde el celu o la compu. Elegí una imagen y una trama. Arrastrá la línea para comparar y tocá **Descargar PNG** para guardar el resultado en tamaño original. La foto se queda en tu dispositivo. Para ejecutar el editor en tu compu, consultá la [guía de desarrollo web](web/README.md).

El editor web abre fotos HEIC y HEIF. Si tu navegador necesita un decodificador adicional, conectate a internet la primera vez que abras una. El decodificador funciona en tu dispositivo y admite archivos de hasta 64 MiB y fotos de hasta 25 MP.

![Un lago entre montañas antes de aplicar el efecto y con tres variantes de la trama. Se ven la predeterminada, la fina con período 3 y la ancha con período 12.](comparacion.png)

[Ver el resultado en resolución original](landscape.png)

## Primeros pasos

Instalá [uv](https://docs.astral.sh/uv/getting-started/installation/) y descargá o cloná este repositorio. Si descargaste un archivo ZIP, descomprimilo primero.

**En Windows**, hacé doble clic en `Glitch.bat` y elegí una o varias fotos. También podés arrastrarlas encima del archivo.

**Desde la terminal**, abrí la carpeta del proyecto y ejecutá el siguiente comando para abrir el selector de archivos.

```sh
uv run --locked zine_glitch.py
```

La primera ejecución prepara `.venv` con Python 3.14 e instala las versiones de NumPy y Pillow registradas en `uv.lock`. Puede necesitar internet para descargarlas. El selector gráfico usa Tkinter. También podés indicar las rutas de las fotos directamente.

Zine Glitch procesa todo en tu computadora. Si elegís `viaje.jpg`, guarda `viaje_glitched.png` en la misma carpeta. Si el nombre ya existe, agrega un número a partir de `viaje_glitched_2.png`. La foto original queda intacta.

El resultado conserva las dimensiones de la foto después de aplicar la orientación indicada en sus metadatos. Las zonas transparentes quedan sobre un fondo blanco. En imágenes animadas, el programa procesa el primer cuadro.

## Probar variantes

Abrí PowerShell en la carpeta del proyecto y cambiá la ruta del ejemplo por la de tu foto para probar las tres variantes de la comparación.

```powershell
.\Glitch.bat "C:\Fotos\viaje.jpg"
.\Glitch.bat "C:\Fotos\viaje.jpg" --period 3 -o fino.png
.\Glitch.bat "C:\Fotos\viaje.jpg" --period 12 -o ancho.png
```

Podés usar las mismas opciones con `uv` en cualquier plataforma.

```sh
uv run --locked zine_glitch.py "foto.jpg" --period 12 -o ancho.png
uv run --locked zine_glitch.py "foto.jpg" "viaje.jpg" --seed 7
```

| Opción | Efecto |
| --- | --- |
| `--period 5` | Controla cuántos tonos recorre cada ciclo. Bajalo para obtener grano fino o subilo para ensanchar las ondas. El valor predeterminado es 5. |
| `--pixel 2` | Fija el tamaño de cada punto en píxeles. Por defecto se ajusta al tamaño de la foto para imitar la escala del zine. |
| `--seed 42` | Cambiá la semilla para obtener otra trama. Usá la misma semilla y los mismos ajustes para repetirla. El valor predeterminado es 42. |
| `--phase 0.25` | Desplaza la trama un cuarto de ciclo. El valor predeterminado es 0. |
| `--color 1` | Controla el desfase entre canales. Probá 0 para una trama casi gris o 2 para separar más los canales. El valor predeterminado es 1. |
| `-o salida.png` o `--output salida.png` | Elegí el destino para una sola foto. Si el archivo existe, el programa avisa y lo deja intacto. |

La opción `--periodo` que aparece en la imagen sigue funcionando como equivalente de `--period`. También podés seguir usando `--semilla`, `--fase` y `--salida` en lugar de `--seed`, `--phase` y `--output`.

## Cómo funciona

Zine Glitch recrea de forma aproximada el tramado de las imágenes JPEG incluidas en el PDF de un zine. El programa traduce los tonos de la foto en pares de píxeles con canales de color intercalados. En las zonas lisas aparecen curvas de nivel y en las texturas se forma grano. En blanco o negro puro casi no hay variación.

Para recrear las ondas de color, el programa reduce las altas frecuencias de color en bloques de 16 × 16 antes de simular la compresión JPEG. Guarda el resultado en PNG para evitar otra compresión con pérdida. No necesitás el PDF original.

El paisaje de ejemplo es el fondo de pantalla de Windows `ThemeC/img29.jpg`.

## Desarrollo

Para preparar el entorno sin procesar fotos, ejecutá `uv sync --locked`. Para correr las pruebas, usá `uv run --locked python -m unittest -v`.
