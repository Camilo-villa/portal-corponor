#!/bin/sh
set -e

echo "=========================================================="
echo "Iniciando Portal Hidrometeorologico CORPONOR..."
echo "=========================================================="

# 1. Esperar a que PostgreSQL este listo
echo ">> Verificando conexion con PostgreSQL ($DB_HOST:$DB_PORT)..."
python - << 'EOF'
import os
import sys
import time
import psycopg

db_host = os.getenv('DB_HOST', 'db')
db_port = os.getenv('DB_PORT', '5432')
db_name = os.getenv('DB_NAME', 'corponor')
db_user = os.getenv('DB_USER', 'postgres')
db_password = os.getenv('DB_PASSWORD', '2004')

intentos = 30
while intentos > 0:
    try:
        conn = psycopg.connect(
            host=db_host,
            port=db_port,
            dbname=db_name,
            user=db_user,
            password=db_password,
            connect_timeout=3
        )
        conn.close()
        print(">> Conexion a PostgreSQL establecida con exito.")
        sys.exit(0)
    except Exception as e:
        intentos -= 1
        print(f">> Esperando PostgreSQL ({intentos} intentos restantes)...")
        time.sleep(2)

print(">> ERROR: No se pudo conectar a PostgreSQL tras 30 intentos.")
sys.exit(1)
EOF

# 2. Aplicar migraciones
echo ">> Aplicando migraciones de Django..."
python manage.py migrate --noinput

# 3. Sembrar datos iniciales si la base de datos esta limpia
echo ">> Verificando catalogo de estaciones hidrometeorologicas..."
python - << 'EOF'
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.core.management import call_command
from apps.estaciones.models import Estacion

try:
    total = Estacion.objects.count()
    if total == 0:
        print(">> Base de datos limpia detectada. Sembrando catalogo y mediciones...")
        if os.path.exists('backup_inicial.json'):
            call_command('loaddata', 'backup_inicial.json')
            print(">> Datos importados exitosamente desde backup_inicial.json.")
        else:
            call_command('inicializar_portal')
            print(">> Catalogo basico inicializado con exito.")
    else:
        print(f">> Estaciones en la BD: {total}. Base de datos lista.")
except Exception as e:
    print(f">> Aviso en verificacion de estaciones: {e}")
EOF

# 4. Recolectar archivos estaticos para WhiteNoise
echo ">> Recolectando archivos estaticos..."
python manage.py collectstatic --noinput

echo "=========================================================="
echo ">> CORPONOR listo. Iniciando servidor web..."
echo "=========================================================="

# 5. Ejecutar comando principal del contenedor
exec "$@"
