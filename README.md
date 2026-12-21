# Uruguay Claro

Asistente cívico y hub de transparencia e información pública de Uruguay. Centraliza acceso a normativa, presupuesto, compras estatales, trámites, salud, empleo público, jurisprudencia, declaraciones juradas, indicadores económicos, Parlamento y controles públicos en un solo lugar, explicando los datos oficiales en lenguaje claro y verificable.

## Ejecución local

1. **Instalar dependencias** (Python 3.12+):

   ```bash
   pip install -r requirements.txt
   ```

2. **Configurar la clave de entorno**:

   Copiá `.env.example` a `.env` y completá tu clave:

   ```bash
   cp .env.example .env
   ```

   Editá `.env` y definí:

   ```dotenv
   OPENROUTER_API_KEY=tu_clave
   ```

   La aplicación y los scripts cargan `.env` automáticamente al iniciar (las variables ya exportadas en la shell tienen prioridad).

3. **Construir la base de datos local**:

   ```bash
   python3 ingest.py
   ```

   Esto genera `data/uruguay_claro.db`. Para actualizaciones incrementales posteriores se puede usar `python3 updater.py --auto`.

4. **Levantar la aplicación**:

   ```bash
   READONLY_DB=1 AUTO_SYNC_ENABLED=1 uvicorn app:app --host 0.0.0.0 --port 8000
   ```

   Luego abrí `http://localhost:8000` en el navegador.

## Nota sobre los datos

El archivo `data/uruguay_claro.db` está excluido del repositorio mediante `.gitignore` porque supera el límite de 100 MB de GitHub; se regenera de forma reproducible ejecutando `ingest.py` / `updater.py`.

## Pruebas rápidas

```bash
python3 eval_expert.py --unit
```

## Despliegue y sincronización

El repositorio incluye `Dockerfile`, `deploy/setup_cloud_sync.sh` y `.github/workflows/sync-data.yml` para ejecutar y mantener actualizados los datos de forma automatizada.
