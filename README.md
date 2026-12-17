# Portal Web de Monitoreo y Control de Calidad de Datos Hidrometeorológicos – CORPONOR

Sistema web funcional de consulta y visualización pública desarrollado para la Corporación Autónoma Regional de la Frontera Nororiental (**CORPONOR**) para el monitoreo en tiempo real, análisis histórico y control automático de calidad de datos hidrometeorológicos de las estaciones **Los Naranjos** y **Bochalema**, ubicadas en la cuenca del **Río Pamplonita**, Norte de Santander, Colombia.

---

## 1. Características Principales y Enfoque del Sistema

- **100% Visual y de Consulta Pública:** Plataforma abierta sin autenticación ni paneles de administración web.
- **Base de Datos PostgreSQL Existente:** Conectado directamente a las tablas oficiales de CORPONOR (`estacion`, `medicion`, `umbral`, `alerta`, `destinatario`, `alerta_destinatario`, `registro_descarga`).
- **Centro de Descargas Centralizado:** Todo acceso a datos en formato CSV requiere obligatoriamente el registro previo de **Nombre** y **Correo Electrónico** para fines de control estadístico institucional.
- **Gráficas Interactivas con Chart.js:** Resolución temporal (10 minutos, horaria y diaria) con gestión estricta de huecos (`spanGaps: false`) y descarga en PNG.
- **Control de Calidad Riguroso:** Filtro grueso regional, filtro fino por estación, validación de saltos bruscos exclusiva para temperatura (con 5 registros previos válidos, excluyendo precipitación) y conservación íntegra de sospechosos.
- **Recepción MQTT Desacoplada:** Proceso Python independiente conectado a Mosquitto con deduplicación y transacciones seguras.

---

## 2. Variables Hidrometeorológicas y Unidades Oficiales

| Variable | Unidad | Interpretación |
|---|---|---|
| **Nivel** | `m` | Altura de la lámina de agua de la fuente hídrica. |
| **Caudal** | `l/s` | Caudal hídrico, derivado matemáticamente a partir del nivel ($Q = f(h)$). |
| **Temperatura** | `°C` | Temperatura ambiente del aire bajo abrigo de radiación. |
| **Precipitación** | `mm` | Lámina de lluvia acumulada en el intervalo de 10 minutos. |
| **Humedad relativa** | `%` | Porcentaje de saturación de vapor de agua en el aire. |

---

## 3. Estructura de Navegación del Portal

1. **Inicio y Mapa (`/`):** Mapa interactivo Leaflet centrado en la cuenca del Río Pamplonita con marcadores, popups técnicos y capas geográficas vectoriales (ríos principales, subzona hidrográfica, municipios y límite departamental).
2. **Datos en Tiempo Real (`/mediciones/tiempo-real/`):** Selector de estación, tarjetas individuales por variable (con indicadores verde/rojo/vacío) y tabla de registros de hoy desde las 12:01 a. m. (UTC-5).
3. **Historial y Gráficas (`/mediciones/historial/`):** Gráfica interactiva Chart.js según estación, variable, periodo y resolución temporal, resumen estadístico del periodo y tabla de anomalías detectadas.
4. **Centro de Descargas (`/descargas/`):** Único punto de exportación CSV (UTF-8 con BOM compatible con Microsoft Excel), con validación obligatoria de nombre y correo.

---

## 4. Instrucciones de Ejecución

### 4.1. Configuración de Entorno (.env)
Asegúrese de configurar el archivo `.env`:
```env
DB_NAME=corponor
DB_USER=postgres
DB_PASSWORD=su_contraseña
DB_HOST=localhost
DB_PORT=5432
```

### 4.2. Iniciar Servidor Web Django
```powershell
.\venv\Scripts\python.exe manage.py runserver 8000
```
Abra en el navegador: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

### 4.3. Iniciar Receptor MQTT Independiente
```powershell
.\venv\Scripts\python.exe -m mqtt_service.main
```

### 4.4. Iniciar Simulador MQTT de Pruebas
```powershell
.\venv\Scripts\python.exe -m mqtt_service.simulator --intervalo 5 --escenario normal
```
Opciones de inyección de anomalías para probar calidad:
- `--escenario lluvia_fuerte`
- `--escenario anomalia_gruesa`
- `--escenario anomalia_fina`
- `--escenario salto_brusco`

### 4.5. Ejecutar Pruebas Automatizadas
```powershell
.\venv\Scripts\python.exe manage.py test tests
```
11 pruebas automatizadas unitarias e integradas exitosas.
