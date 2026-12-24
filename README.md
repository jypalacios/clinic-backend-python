# Clinica Backend

Aplicación de backend para la gestión clínica, desarrollada con FastAPI, SQLAlchemy y PostgreSQL.

Las medidas disponibles en las historias clínicas se filtran por la especialidad del médico autenticado (`cli_hc_general.id_espect`) y, cuando se selecciona una cita, por el tipo de esa cita (`cli_hc_appointment.id_tipo_appointment`). `GET /clinical-records/measure-config?appointment_id=...` devuelve la configuración asociada a la cita autenticada; sin `appointment_id`, conserva el catálogo por especialidad. Cada entrada conserva la cita y su tipo en el historial. En neurología se registra un detalle de hasta 255 caracteres por medida en lugar de valores por ojo; las demás especialidades conservan los campos oculares. Las notas se consultan mediante `v_clinical_entries` y las medidas mediante `v_clinical_entries_espect`. Ambas vistas y la versión de 20 parámetros de `sp_insertar_clinical_entry` deben existir en la base de datos según `03_vistas.sql` y `02_procedimientos.sql`; al actualizar el procedimiento, su auditoría no debe incluir contenido clínico. Aplique `alembic upgrade head` antes de actualizar el backend: la migración agrega una versión de 22 parámetros que guarda la cita durante la inserción, sin modificar la entrada ni eliminar la versión anterior.

En la consulta, los antecedentes disponibles se filtran por `v_appointments.id_espect` de la cita seleccionada. Los antecedentes marcados se guardan con la nota mediante `sp_crear_cli_entries_antecedentes` y se leen desde `cli_entries_antecedentes`. Al rectificar se crean registros para la nueva nota, sin modificar los originales. La base de datos debe tener instalado el procedimiento correspondiente.

Las migraciones `20261223_01` y `20261224_01` renombraron las columnas
`examen_fisico` y `diagnostico` a `enfermedad_actual` y `recomendaciones`,
respectivamente. El backend y el frontend usan los nombres nuevos; ejecute
`alembic upgrade head` en las bases existentes para recrear
`sp_insertar_clinical_entry` con los campos de cita y PIO.

## Arquitectura general

┌──────────────┐     HTTP/JSON     ┌────────────────┐     SQLAlchemy     ┌──────────────┐
│  Frontend    │ ───────────────► │   Backend      │ ───────────────► │  PostgreSQL  │
│  React / UI  │                  │  FastAPI       │                  │  Base de     │
│              │                  │  + SQLAlchemy  │                  │  datos       │
└──────────────┘                  └────────────────┘                  └──────────────┘

## Objetivo del proyecto

Este backend permite:
- gestionar usuarios y roles
- registrar pacientes
- gestionar médicos y especialidades
- agendar citas
- autenticar usuarios mediante JWT
- mantener el esquema versionado con Alembic

## Stack tecnológico

- Python 3.11+
- FastAPI
- SQLAlchemy 2.x
- PostgreSQL
- Alembic
- Pydantic
- Passlib + Argon2
- python-jose
- Docker / Docker Compose

## Estructura del proyecto

clinica_backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── auth.py
│   │       ├── users.py
│   │       ├── patients.py
│   │       ├── doctors.py
│   │       ├── clinical_records.py
│   │       └── appointments.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── deps.py
│   ├── db/
│   │   ├── base.py
│   │   └── session.py
│   ├── models/
│   │   ├── user.py
│   │   ├── role.py
│   │   ├── sexo.py
│   │   ├── specialty.py
│   │   ├── patient.py
│   │   ├── doctor.py
│   │   ├── clinical_record.py
│   │   └── appointment.py
│   ├── schemas/
│   │   ├── auth_schema.py
│   │   ├── user_schema.py
│   │   ├── patient_schema.py
│   │   ├── doctor_schema.py
│   │   ├── clinical_record_schema.py
│   │   └── appointment_schema.py
│   ├── repositories/
│   │   ├── user_repository.py
│   │   ├── patient_repository.py
│   │   ├── doctor_repository.py
│   │   ├── clinical_record_repository.py
│   │   └── appointment_repository.py
│   ├── services/
│   │   ├── auth_service.py
│   │   ├── user_service.py
│   │   ├── patient_service.py
│   │   ├── doctor_service.py
│   │   ├── clinical_record_service.py
│   │   └── appointment_service.py
│   ├── main.py
│   └── __init__.py
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
├── alembic.ini
├── 01_tablas.sql
├── 02_procedimientos.sql
├── 03_vistas.sql
├── 05_historias_clinicas.sql
├── 06_triggers.sql
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── config.md
└── README.md

`06_triggers.sql` agrega y mantiene la edad de los pacientes, y programa su
recalculo diario a la 01:00 con `pg_cron`. Antes de ejecutarlo, PostgreSQL debe
tener la extensión instalada, `pg_cron` habilitado en `shared_preload_libraries`,
`cron.database_name` configurado con la base de datos de la clínica y
`cron.timezone` configurado como `America/Bogota`.

## Principales módulos de negocio

### Citas
- `GET /api/v1/appointments/types` lista los tipos configurados y requiere `appointments.view`.
- La creación de una cita requiere `tipo_appointment`; el tipo debe existir en `cli_tipo_appointment`. La reprogramación permite actualizarlo.
- La creación acepta `first_time` (booleano, por defecto `false`); las respuestas incluyen el valor, que puede ser `null` en citas anteriores. Requiere la columna `appointments.first_time` y la vista actualizada de `03_vistas.sql` en PostgreSQL.
- Cada cita reserva 20 minutos si `first_time` es verdadero y 10 minutos en los demás casos, incluso cuando es `null`. `fecha_horaf` es el fin programado, distinto de `fec_finaliza`, y se devuelve con zona horaria. El médico no puede tener citas solapadas salvo las canceladas o marcadas como inasistencia; las citas consecutivas sí se permiten.
- Ejecute `alembic upgrade head` antes de desplegar esta versión. La migración recalcula el fin de todas las citas y se detiene si encuentra cruces existentes; revise y corrija los identificadores indicados antes de reintentar. Requiere permisos para instalar `btree_gist`. La columna heredada `fecha_horaf` se almacena como timestamp sin zona en UTC; las consultas SQL directas deben interpretarla en UTC.
- Para finalizar una consulta, `alembic upgrade head` instala `sp_actualizar_appointment_finaliza` si no existe; también se requiere `sp_registrar_auditoria`. La migración conserva un procedimiento de finalización ya instalado y no lo elimina al revertirse.

### Análisis
- La página Management permite seleccionar tipo de cita y grupo, consultar sus asociaciones y crear o editar detalles del grupo seleccionado.
- `GET /api/v1/analysis/types`, `/groups`, `/details` y `/assignments?type_id=...` requieren `analysis.view`. La consulta de asociaciones admite el filtro opcional `group_id`.
- `POST /api/v1/analysis/assignments`, `POST /api/v1/analysis/details` y `PUT /api/v1/analysis/assignments/{id}` requieren `analysis.manage`. La creación de un detalle lo asocia al tipo de cita en la misma transacción; se registra el usuario autenticado.
- Requiere las vistas `v_cli_tipo_appointment` y `v_cli_hc_appointment`, las tablas de detalle de historia clínica y los procedimientos `sp_crear_cli_hc_detalle`, `sp_crear_cli_hc_appointment` y `sp_actualizar_cli_hc_appointment` instalados en PostgreSQL. Para actualizar una base existente, ejecutar la sección `Procedimiento sp_crear_cli_hc_detalle` de `02_procedimientos.sql`; no ejecutar el archivo completo, pues contiene llamadas de ejemplo. Los permisos se asignan inicialmente al rol `ADMINISTRADOR`.

### Antecedentes
- Management permite crear y modificar antecedentes, subantecedentes y subantecedentes nivel 1.
- Las categorías y subniveles incluyen `activo` y `secuencia`. Los inactivos se conservan en administración pero no forman parte del catálogo activo de atención clínica.
- `GET /api/v1/antecedents`, `/specialties`, `/items` y `/level1` requieren `antecedents.view`.
- `POST /api/v1/antecedents`, `PUT /api/v1/antecedents/{id}`, `POST /api/v1/antecedents/items`, `PUT /api/v1/antecedents/items/{id}`, `POST /api/v1/antecedents/level1` y `PUT /api/v1/antecedents/level1/{id}` requieren `antecedents.manage`.
- PostgreSQL debe tener aplicada la migración Alembic `20261223_01_rename_clinical_entries`, las tablas `cli_antecedentes`, `cli_sub_antecedentes`, `cli_sub_l1_antecedentes` y `espect`, y los procedimientos correspondientes de creación y actualización. Los permisos se asignan inicialmente al rol `ADMINISTRADOR`; pueden asignarse a otros roles en Roles y permisos.

### Autenticación
- login con nombre de usuario y contraseña: `POST /api/v1/auth/login` recibe `{"usuario": "...", "password": "..."}`
- los intentos exitosos y fallidos quedan registrados en `audit_logs` con el usuario, la acción y la IP
- generación de token JWT
- validación del usuario autenticado
- control de acceso por permisos asignados al rol
- permisos iniciales para `ADMINISTRADOR`, `ASISTENTE` y `MEDICO`, preservados al migrar la base de datos

#### Recuperación de contraseña

En la pantalla de ingreso, el usuario solicita una contraseña temporal indicando su nombre de usuario. Se envía al correo registrado, vence a los 15 minutos y solo permite establecer una nueva contraseña (mínimo 8 caracteres); no permite iniciar sesión directamente. La contraseña anterior se mantiene hasta completar el cambio. Tras cinco intentos incorrectos es necesario solicitar otra contraseña temporal; se permite un envío por usuario cada minuto. El cambio cierra las sesiones anteriores.

Antes de desplegar, aplique `alembic upgrade head` a la base de datos y configure estas variables en el entorno **del backend** (o en su `.env`, utilizado por Docker Compose):

```env
SMTP_HOST=servidor-smtp
SMTP_PORT=587
SMTP_FROM=remitente@ejemplo.com
SMTP_USERNAME=usuario-smtp
SMTP_PASSWORD=contraseña-smtp
SMTP_USE_SSL=false
```

El puerto 587 usa STARTTLS obligatorio; para TLS implícito use `SMTP_USE_SSL=true` y el puerto correspondiente, normalmente 465. Omita usuario y contraseña solo si el servidor no requiere autenticación. No incluya credenciales reales en archivos versionados. El envío utiliza certificados TLS verificados. Configure HTTPS para el acceso a la aplicación y límites de solicitudes en el proxy.

`POST /api/v1/auth/password-recovery` recibe `{"usuario": "..."}` y devuelve un mensaje genérico, exista o no la cuenta. `POST /api/v1/auth/password-recovery/confirm` recibe `{"usuario": "...", "temporary_password": "...", "new_password": "..."}` y responde 204 al completar el cambio. La configuración SMTP ausente produce 503; los fallos de entrega se registran en el backend sin revelar si la cuenta existe.

### Usuarios
- registro y actualización de usuarios
- alta y edición de roles y permisos por módulo
- cambio administrativo de contraseña con hash Argon2
- validación de email, usuario y cédula

### Pacientes
- registro de pacientes
- consulta por identificación
- relación con citas
- importación CSV con validación previa, detección de identificaciones duplicadas y transacción todo-o-nada (requiere `patients.manage`)

### Médicos
- registro de médicos
- consulta por especialidad y datos del profesional
- gestión del catálogo de especialidades
- administradores y asistentes pueden registrar profesionales y crear especialidades

### Citas
- agendamiento de consultas
- el perfil asistente puede crear citas futuras y reprogramar fecha, hora o médico de citas programadas/confirmadas
- validación de paciente/médico activos, disponibilidad del médico y auditoría de altas y reprogramaciones
- consulta por disponibilidad y historial

### Historias clínicas
- apertura de una historia por paciente y captura de la primera atención
- el médico solo consulta pacientes con citas asignadas y no canceladas; la apertura valida esa asignación en el backend
- médicos con cuenta vinculada pueden agregar evoluciones y rectificaciones
- las notas son de solo inserción: una rectificación crea una nota enlazada y conserva el original
- administradores pueden archivar y restaurar historias; se conservan tanto cabecera como notas y queda auditoría de cada acción
- las cuentas médicas se vinculan al perfil profesional desde Médicos y profesionales

## Flujo de trabajo recomendado

1. La base de datos PostgreSQL queda levantada con Docker o con el entorno del proyecto.
2. El backend inicia con FastAPI.
3. Los endpoints consumen la capa de servicios.
4. Los servicios usan repositorios para acceso a datos.
5. Los modelos SQLAlchemy reflejan el esquema de la base.
6. Alembic se usa para versionar futuros cambios de esquema.

## Estado actual

El proyecto ya cuenta con:
- estructura base del backend
- modelos principales
- schemas Pydantic
- repositorios
- servicios
- endpoints v1
- seguridad JWT y autorización por permisos, aplicada a las rutas de frontend y endpoints
- configuración Alembic

La matriz activa `matriz_permisos` junto con `permisos.activo`, expuesta por `v_permisos_roles`, es la fuente única de autorización. La pantalla Roles y permisos lee y modifica estas asignaciones; cualquier permiso faltante se agrega manualmente desde la aplicación. La columna heredada `roles.permisos` puede permanecer en bases existentes, pero no se consulta ni se migra a la matriz. Los scripts `04_permisos_roles.sql` y `05_historias_clinicas.sql` contienen los cambios manuales de esquema y catálogo.
Para instalar o actualizar los procedimientos almacenados, ejecute `02_procedimientos.sql`; incluye el nombre singular `sp_insertar_matriz_permiso` y conserva el alias plural existente.

### Administración de acceso
- `GET /api/v1/roles/` lista los roles para usuarios con permiso de consulta de usuarios o administración de roles.
- `GET /api/v1/roles/permissions` lista el catálogo y estado de los permisos.
- `POST /api/v1/roles/` y `PUT /api/v1/roles/{role_id}` crean roles o editan su nombre y asignaciones.
- `POST /api/v1/roles/permissions` y `PUT /api/v1/roles/permissions/{permission_id}` crean, renombran o desactivan permisos.
- Las escrituras llaman `sp_insertar_role`, `sp_actualizar_role`, `sp_insertar_permiso`, `sp_actualizar_permiso`, `sp_insertar_matriz_permiso` y `sp_actualizar_matriz_permisos`.
- `PUT /api/v1/users/{user_id}/password` cambia una contraseña sin exponerla en el CRUD general.
- `POST /api/v1/patients/import/preview` valida un CSV multipart y devuelve un resumen, una muestra de filas válidas y errores por fila.
- `POST /api/v1/patients/import` vuelve a validar el CSV y lo importa en una única transacción; rechaza el archivo completo si alguna fila es inválida.
- `POST /api/v1/appointments/` crea una cita con estado inicial `PROGRAMADA`.
- `PUT /api/v1/appointments/{appointment_id}` reprograma la fecha/hora o el médico de una cita programada o confirmada; requiere `appointments.manage`.
- `GET/POST /api/v1/clinical-records/` consulta y abre historias clínicas; acepta los permisos `medical_history.view` / `medical_history.manage` o `consultations.view` / `consultations.create`.
- Para médicos, `GET /api/v1/patients/` se limita a sus pacientes con citas no canceladas ni marcadas como inasistencia.
- `POST /api/v1/clinical-records/{record_id}/entries` agrega una evolución con `consultations.create` o `medical_history.manage`.
- `PUT /api/v1/clinical-records/{record_id}/entries/{entry_id}` registra una rectificación inmutable con `consultations.edit` o `medical_history.manage`.
- `GET /api/v1/allergy-types/` permite consultar tipos de alergia con permisos de lectura de alergias o `consultations.create`; `POST /api/v1/allergies/` permite asociarlas con `allergies.manage` o `consultations.create` (este último solo para pacientes con cita asignada al médico).
- `DELETE /api/v1/clinical-records/{record_id}` archiva la historia (permiso exclusivo de administración).
- `PUT /api/v1/clinical-records/{record_id}/restore` restaura una historia archivada (permiso exclusivo de administración).
- `PUT /api/v1/doctors/{doctor_id}/user` vincula una cuenta con rol médico a su perfil profesional.
- `GET /api/v1/auth/me` devuelve los permisos efectivos del usuario para construir el menú y proteger rutas.
- Los permisos `*.manage` incluyen también el permiso de consulta `*.view` del mismo módulo.
- En la sección médica, `consultations.view` habilita la consulta, `consultations.create` habilita el registro de consultas y `consultations.edit` habilita la rectificación; los permisos se asignan desde Roles y permisos.
- Al iniciar, la migración de permisos crea las claves de consultas y replica para cada rol los accesos activos equivalentes de Historia clínica; los roles sin acceso a Historia clínica no reciben acceso a Consultas.
- El rol `ASISTENTE` puede consultar la lista y registrar usuarios no administradores; solo roles con `users.manage` pueden editar usuarios, cambiar contraseñas y administrar estados.
- El rol `MEDICO` recibe permiso de consulta y gestión de historias; `ADMINISTRADOR` recibe archivo lógico y vinculación de cuentas médicas.
- La primera actualización posterior a esta versión agrega una sola vez `users.view` y `users.create` a `ASISTENTE`, conservando los permisos ya configurados.

### Importación de pacientes por CSV
- Descargue desde Pacientes la plantilla UTF-8 y use encabezados `tipo_documento,cedula,nombres,apellidos,fecha_nacimiento,sexo,telefono,email,direccion,eps,contacto_emergencia`.
- Son obligatorios `tipo_documento`, `cedula`, `nombres`, `apellidos`, `fecha_nacimiento` (formato `AAAA-MM-DD`) y `sexo`; los demás campos son opcionales. El tipo de documento acepta el código o el nombre del catálogo (`GET /api/v1/documents/`) y el sexo debe coincidir con una opción de su catálogo.
- Se aceptan separadores coma o punto y coma; el tamaño máximo es 5 MB y el archivo admite hasta 5.000 filas de datos.
- La previsualización valida encabezados, tipos, longitudes y ambos catálogos; detecta duplicados por tipo y número de documento tanto en el archivo como en la base. Muestra máximo 10 filas válidas y los errores por número de fila.
- La confirmación vuelve a validar el mismo archivo. No se actualizan pacientes existentes y no se inserta ningún paciente si hay errores. Una falla al guardar revierte toda la carga.
- El log de auditoría guarda el usuario, la cantidad importada y el origen CSV; no almacena las filas ni datos personales del archivo.
- Al actualizar una base existente, los pacientes ya registrados se asignan al tipo de documento CC.

## Siguientes mejoras propuestas

- implementar paginación y filtros
- ampliar pruebas automáticas
