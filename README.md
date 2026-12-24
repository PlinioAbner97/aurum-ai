# AURUM AI Capital v0.1
Prototipo de investigación, solo lectura. No ejecuta órdenes. Los módulos son reglas técnicas, no modelos de IA entrenados. No hay rentabilidad demostrada, backtesting, noticias, Supabase ni oficina 3D real todavía. El estado se conserva en memoria y se pierde al reiniciar. El dashboard es público y muestra solo cotizaciones y análisis, no datos de cuenta. No publiques secretos.

## Render
1. Extrae el ZIP y sube el contenido a un repositorio privado de GitHub.
2. En Render crea un Blueprint desde el repositorio (render.yaml), o un Web Service Python con los comandos del YAML.
3. Copia el valor de BRIDGE_TOKEN desde Environment del servicio. Mantén un solo proceso de servidor.
4. Abre la URL HTTPS de Render. El dashboard espera datos.

## Windows / Axi MT5
Abre MT5, inicia sesión en demo y verifica el nombre exacto del oro en Market Watch. En PowerShell, desde la carpeta del proyecto:
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge/requirements.txt
$env:AURUM_URL="https://TU-SERVICIO.onrender.com"
$env:BRIDGE_TOKEN="TU-TOKEN-DE-RENDER"
$env:MT5_SYMBOL="XAUUSD"
.\.venv\Scripts\python.exe bridge/run.py
```
Mantén MT5 y el conector abiertos. No se necesita activar trading algorítmico para lectura. El mercado cerrado puede producir datos obsoletos. Render gratuito no garantiza continuidad. No compartas el token ni credenciales del broker.

## Próximas fases
Backtesting con costos, datos fuera de muestra, gestión de riesgo, persistencia, autenticación, noticias, modelos calibrados, oficina 3D y simulador de ejecución. No habilitar órdenes reales sin validación independiente.
