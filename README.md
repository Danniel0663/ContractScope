# ContractScope

Análisis reproducible de la contratación electrónica colombiana con datos oficiales de SECOP II. **Danniel** · [@Danniel0663](https://github.com/Danniel0663)

Airflow orquesta la extracción y reconciliación de contratos. PostgreSQL conserva la instantánea activa. FastAPI sirve los indicadores y Power BI muestra la distribución por fecha, departamento, modalidad y entidad.

[Informe Power BI](dashboard/ContractScope.pbip) · [Resultados y procedencia](reports/snapshot.json) · [Metodología y verificación](docs/VERIFICATION.md)

**[Abrir demo pública](https://danniel0663.github.io/ContractScope/)** · Sin registro

En el navegador puedes filtrar por departamento, comparar modalidades y entidades, descargar resultados agregados en CSV y revisar la conciliación del corte en la pestaña **Canalización**. El [informe original](dashboard/ContractScope.pbip) abre en Power BI Desktop. El [registro de verificación](docs/VERIFICATION.md) muestra cómo reproducir la canalización de Airflow, consultar los contratos individuales mediante FastAPI y verificar los datos en PostgreSQL.

![Panel de resumen de ContractScope en Power BI](dashboard/preview.jpg)

[Vista por departamentos y modalidades](docs/territorio.png) · [Referencia de análisis de compras de Microsoft](https://learn.microsoft.com/en-us/power-bi/create-reports/sample-procurement)

## Resultados del corte

| Indicador | Resultado |
| --- | ---: |
| Contratos con fecha de firma | 290.812 |
| Valor contratado reportado | COP 35.741.648.244.821,10 |
| Valor pagado reportado | COP 3.044.312.819.254,55 |
| Modalidad con más contratos | Contratación directa · 235.153 |
| Departamento con mayor valor reportado | Distrito Capital de Bogotá · COP 14.579.082.655.293,79 |

El periodo predeterminado incluye el 1 de julio de 2026 y termina antes del 1 de octubre de 2026. El departamento corresponde al registro de la entidad. El conjunto puede incorporar cambios retroactivos.

## Arquitectura

```mermaid
flowchart LR
    A["Datos Abiertos de Colombia · SECOP II"] --> B["Airflow · extracción y reconciliación"]
    B --> C[("PostgreSQL · instantánea activa")]
    C --> D["FastAPI · indicadores y contratos"]
    C --> E["Power BI · tres páginas"]
```

- **Extracción.** Paginación por identificador, conteo de filas y claves únicas mediante la API de origen y control de revisión.
- **Carga.** Staging con COPY, reemplazo transaccional con bloqueo consultivo y huella SHA-256 del CSV normalizado.
- **Orquestación.** DAG `secop_contracts` con reintentos, conciliación posterior y ejecución diaria a las 06:00 de Bogotá mientras Airflow está activo.
- **Montos.** El valor contratado y el pago reportado son campos distintos. Se conserva el cero. Los montos ausentes o inválidos quedan nulos. La suma se calcula tras redondear cada valor a dos decimales.

## Ejecutar localmente

Requiere Docker Compose y Python 3.13 para los scripts. Abre una terminal en la raíz del repositorio.

```powershell
python scripts/configure.py
docker compose up -d --build --wait --wait-timeout 360
python scripts/run_pipeline.py
```

`configure.py` genera claves locales en `.env`. El ejecutor habilita el DAG, crea una ejecución manual y espera su resultado. Para cambiar el periodo, modifica `CS_START` y `CS_END` en `.env`, aplica Compose y vuelve a ejecutar el pipeline. El intervalo admite hasta 366 días y excluye la fecha final.

| Servicio | Acceso local |
| --- | --- |
| API y Swagger | [127.0.0.1:8001/docs](http://127.0.0.1:8001/docs) |
| Airflow | [127.0.0.1:8082](http://127.0.0.1:8082) |
| PostgreSQL | `127.0.0.1:15433` |

En Airflow usa `admin` y la clave local `AIRFLOW_ADMIN_PASSWORD`. El DAG muestra la carga y su reconciliación. Airflow se ejecuta en modo standalone para la demostración local.

## Probar la API

| Solicitud | Resultado |
| --- | --- |
| `GET /ready` | Disponibilidad de la instantánea |
| `GET /v1/snapshot` | Periodo, revisión, filas y huella de carga |
| `GET /v1/summary?department=Antioquia` | Contratos, cobertura y montos de Antioquia |
| `GET /v1/monthly?start=2026-07-01&end=2026-10-01` | Evolución mensual entre fechas |
| `GET /v1/breakdown/modality?limit=10` | Modalidades ordenadas por valor contratado |
| `GET /v1/contracts/{contract_id}` | Campos públicos seleccionados de un contrato |

La API devuelve los montos como cadenas decimales en COP. Un agregado sin observaciones monetarias devuelve `null`.

## Power BI y pruebas

Abre `dashboard/ContractScope.pbip` en Power BI Desktop y selecciona **Actualizar**. El modelo incluye agregados de portafolio en Power Query. Para regenerar el informe desde PostgreSQL, cierra el PBIP, instala las dependencias de desarrollo y ejecuta `python -m dashboard.build`.

```powershell
python -m pip install -r requirements-dev.txt
$env:CS_INTEGRATION = '1'
python -m pytest -q
```

GitHub Actions verifica las pruebas unitarias y ejecuta la integración con Airflow y un día real del conjunto SECOP II. La demostración local carga el trimestre completo.

## Fuente y licencia de datos

Los datos provienen de Colombia Compra Eficiente. Los agregados versionados y la instantánea de Power BI se distribuyen bajo **CC BY-SA 4.0**, con la misma atribución. La transformación selecciona campos, normaliza valores y agrupa por dimensiones. [SECOP II – Contratos Electrónicos](https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## English

ContractScope is a reproducible analytics project for Colombian electronic procurement. It uses Apache Airflow to load and reconcile a PostgreSQL snapshot, FastAPI to serve read-only analytics, and Power BI to explore official SECOP II results. The default demonstration covers July through September 2026. Figures reflect the values reported by the source. A later load may reflect changes in the upstream revision.
