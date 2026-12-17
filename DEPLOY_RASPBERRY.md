# 🚀 Guía de Despliegue en Raspberry Pi con Docker - CORPONOR

Esta guía explica paso a paso cómo subir y ejecutar el **Portal de Monitoreo Hidrometeorológico CORPONOR** en una Raspberry Pi (compatible con Raspberry Pi 3, 4, 5 y Pi Zero 2 W con Raspberry Pi OS de 64 o 32 bits).

---

## 📦 Arquitectura de Contenedores

La solución contiene dos servicios orquestados mediante **Docker Compose**:
1. **`corponor_db` (PostgreSQL 16 Alpine):** Base de datos ligera optimizada para Raspberry Pi con persistencia en volumen `corponor_postgres_data`.
2. **`corponor_portal` (Django 5.1 + Gunicorn + WhiteNoise):** 
   - Servidor WSGI optimizado (`1 worker, 4 threads`) con bajo consumo de memoria RAM (< 100 MB).
   - Motor autónomo en segundo plano (`APScheduler`) que genera mediciones realistas cada 10 minutos y envía alertas por correo cuando se detectan anomalías.
   - Entrega de archivos estáticos (CSS, JS, logos, mapas Leaflet y gráficas) mediante WhiteNoise integrado.
   - Script de arranque (`entrypoint.sh`) que en la primera ejecución carga automáticamente las estaciones, umbrales, destinatarios y mediciones históricas desde `backup_inicial.json`.

---

## 📋 Requisitos Previos en la Raspberry Pi

1. Tener la Raspberry Pi conectada a la red local (WiFi o cable Ethernet).
2. Conocer la dirección IP de la Raspberry Pi (puedes verla con `hostname -I` en la terminal de la Raspberry).
3. Tener Docker y Docker Compose instalados. Si aún no los tienes, instálalos ejecutando en la Raspberry:

```bash
# 1. Instalar Docker oficial
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# 2. Permitir ejecutar Docker sin sudo
sudo usermod -aG docker $USER

# 3. Aplicar los cambios de permisos (o reiniciar la Raspberry: sudo reboot)
newgrp docker
```

---

## 🚚 Paso 1: Copiar el Proyecto a la Raspberry Pi

Desde tu computador (en PowerShell o CMD), puedes copiar la carpeta del proyecto a la Raspberry Pi usando `scp`:

```powershell
# Reemplaza 'usuario' y '192.168.1.XX' con los datos de tu Raspberry Pi
scp -r "C:\Users\vilam\OneDrive\Documents\Portal Corponor" usuario@192.168.1.XX:~/portal-corponor
```

*(También puedes usar herramientas gráficas como FileZilla o WinSCP si lo prefieres).*

---

## ⚡ Paso 2: Levantar el Proyecto con Docker Compose

En la terminal de la Raspberry Pi:

```bash
# 1. Entrar en la carpeta del proyecto
cd ~/portal-corponor

# 2. Construir la imagen y levantar los contenedores en segundo plano
docker compose up -d --build
```

---

## 🔍 Paso 3: Verificar el Estado y Logs

Para confirmar que los servicios levantaron correctamente y la base de datos cargó los datos:

```bash
# Ver estado de los contenedores
docker compose ps

# Ver logs en vivo del portal
docker compose logs -f web
```

En los logs verás el mensaje de confirmación:
```text
>> Conexion a PostgreSQL establecida con exito.
>> Aplicando migraciones de Django...
>> Cargando catalogo y datos iniciales desde backup_inicial.json...
>> Recolectando archivos estaticos...
>> CORPONOR listo. Iniciando servidor web...
>>> [CORPONOR] Programador autónomo iniciado: Generación cada 10 minutos activa.
```

---

## 🌐 Paso 4: Acceder al Portal

Abre el navegador web desde cualquier computadora, teléfono o tablet conectado a la misma red WiFi/LAN:

```text
http://<IP-DE-TU-RASPBERRY>:8000
```
*(Ejemplo: `http://192.168.1.45:8000`)*

---

## 🛠️ Comandos Útiles de Mantenimiento

```bash
# Detener el portal
docker compose down

# Reiniciar el portal
docker compose restart

# Ver uso de CPU y memoria RAM en la Raspberry Pi
docker stats

# Ejecutar un ciclo de simulación manual con alerta de prueba
docker compose exec web python manage.py generar_datos --anomalia

# Probar el envío de correo de emergencia directamente
docker compose exec web python manage.py probar_alerta --correo vilamizarc@gmail.com
```
