# ==============================================================
# Dockerfile para Portal Hidrometeorologico CORPONOR
# Optimizado para Raspberry Pi (ARM64 / ARMv7) y arquitecturas x86_64
# ==============================================================

FROM python:3.11-slim

# Evitar prompts interactivos durante instalaciones
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Bogota

WORKDIR /app

# Instalar dependencias del sistema, compiladores minimos y zona horaria
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    tzdata \
    gcc \
    libpq-dev \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependencias Python
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copiar el codigo fuente completo del proyecto
COPY . /app/

# Asegurar formato Unix (LF) y permisos de ejecucion en el entrypoint
RUN sed -i 's/\r$//' /app/entrypoint.sh && chmod +x /app/entrypoint.sh

# Puerto oficial de la aplicacion
EXPOSE 8000

# Punto de entrada y comando de arranque
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--timeout", "120"]
