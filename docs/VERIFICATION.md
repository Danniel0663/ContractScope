# ContractScope · Metodología y verificación

**Autor** Danniel · [@Danniel0663](https://github.com/Danniel0663)

La unidad de análisis es un contrato identificado en SECOP II y con fecha de firma dentro del intervalo configurado. La instantánea conserva los estados que devuelve el portal para ese intervalo. Las métricas reflejan registros, cuantías y pagos informados.

| Decisión | Implementación |
| --- | --- |
| Cursor | Se ordena por `id_contrato` y se exige un avance estricto. El conteo previo comprueba que las claves sean únicas. |
| Cambios en el origen | Se comprueba `rowsUpdatedAt` antes y después. Cuando cambia durante una lectura, Airflow reintenta y la instantánea anterior sigue disponible. |
| Carga atómica | Se valida la tabla temporal dentro de una transacción. La huella corresponde al CSV normalizado en orden de contrato. |
| Importes | Los negativos, no finitos y fuera de rango quedan nulos y se contabilizan como inválidos. |
| Campos | La extracción conserva solo campos administrativos y monetarios del contrato. El PBIP y el JSON del repositorio contienen agregados. |

## Evidencia de ejecución

| Comprobación | Resultado |
| --- | --- |
| Revisión del corte | 1796923743 · firmas del 1 de julio al 30 de septiembre de 2026 |
| Conciliación Airflow/PostgreSQL | Dos cargas completas, una programada y otra manual, obtuvieron y conciliaron 290.812 filas con la misma huella. Huella SHA-256 `38297005354e9a94227675cc7170c64e60d88775d40e11aab833bb0e403a6b30`. |
| Montos | COP 35.741.648.244.821,10 contratados y COP 3.044.312.819.254,55 pagados según los campos reportados. Los agregados directos de Socrata coincidieron redondeados a centavos. |
| Cobertura | 290.812 registros con ambos campos monetarios informados, incluidos los ceros. Cero campos monetarios inválidos en este corte. |
| API y pruebas | `/ready` respondió `ready`. La suite local pasó 25 pruebas, incluidas cuatro de integración contra Docker Compose. |
| Despliegue local | PostgreSQL 17.12, Airflow 3.1.8 con LocalExecutor y FastAPI ejecutados en Docker Compose. |
| Power BI Desktop | Validación contra esquemas de Microsoft y revisión del resumen, el ranking territorial y las entidades. |

## Demostración para entrevista

Abre Swagger y compara `GET /v1/summary` con el panel principal. Filtra un departamento en la API y contrasta el resultado con su fila en el ranking. Abre Airflow para mostrar cómo se valida el conteo y se reconcilia el resultado. La revisión, el periodo y la huella permiten identificar el corte exacto.

[Fuente oficial](https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h) · [Resultados del corte](../reports/snapshot.json).
