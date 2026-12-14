import hashlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import bindparam, inspect, text

from app.core.config import get_settings
from app.db.session import engine

# Los modelos se importan por su efecto secundario: registrar las tablas en Base.metadata.
from app.models.appointment import Appointment  # noqa: F401
from app.models.audit_log import AuditLog  # noqa: F401
from app.models.clinical_record import ClinicalEntry, ClinicalRecord  # noqa: F401
from app.models.document import Document  # noqa: F401
from app.models.doctor import Doctor  # noqa: F401
from app.models.patient import Patient  # noqa: F401
from app.models.permission import Permission, RolePermission  # noqa: F401
from app.models.role import Role  # noqa: F401
from app.models.sexo import Sexo  # noqa: F401
from app.models.specialty import Specialty  # noqa: F401
from app.models.user import User  # noqa: F401
from app.api.v1 import (
    allergies,
    analysis,
    antecedents,
    appointments,
<<<<<<< HEAD
    audit,
=======
>>>>>>> origin/main
    auth,
    clinical_records,
    cups,
    diagnoses,
    doctors,
    documents,
    entities,
    health,
    patients,
    revision_systems,
    roles,
    sexos,
    specialties,
    users,
)

logger = logging.getLogger("app.startup")
settings = get_settings()

# Clave del bloqueo de asesoría de Postgres que serializa las migraciones
# cuando arrancan varios workers o contenedores a la vez.
MIGRATION_LOCK_KEY = 7205123

PATIENT_DOCUMENTS_MIGRATION = "20261008_patient_documents"
PATIENT_AGE_MIGRATION = "20261009_patient_age"
CONSULTATIONS_PERMISSIONS_MIGRATION = "20261023_consultations_permissions"
ENTITIES_PERMISSIONS_MIGRATION = "20261027_entities_permissions"
CUPS_PERMISSIONS_MIGRATION = "20261029_cups_permissions"
DIAGNOSES_PERMISSIONS_MIGRATION = "20261104_diagnoses_permissions"
DOCTOR_USER_LINK_PERMISSION_MIGRATION = "20261105_doctor_user_link_permission"
ANALYSIS_PERMISSIONS_MIGRATION = "20261110_analysis_permissions"
ANTECEDENTS_PERMISSIONS_MIGRATION = "20261117_antecedents_permissions"
REVISION_SYSTEMS_PERMISSIONS_MIGRATION = "20261119_revision_systems_permissions"
AUDIT_PERMISSION_MIGRATION = "20261211_audit_permission"

# Migraciones de permisos idénticas en estructura: (versión, permisos, roles que los reciben).
PERMISSION_MIGRATIONS = [
    (ENTITIES_PERMISSIONS_MIGRATION, ["entities.view", "entities.manage"], ["ADMINISTRADOR", "ASISTENTE"]),
    (CUPS_PERMISSIONS_MIGRATION, ["cups.view", "cups.manage"], ["ADMINISTRADOR"]),
    (DIAGNOSES_PERMISSIONS_MIGRATION, ["diagnoses.view", "diagnoses.manage"], ["ADMINISTRADOR"]),
    (ANALYSIS_PERMISSIONS_MIGRATION, ["analysis.view", "analysis.manage"], ["ADMINISTRADOR"]),
    (ANTECEDENTS_PERMISSIONS_MIGRATION, ["antecedents.view", "antecedents.manage"], ["ADMINISTRADOR"]),
    (REVISION_SYSTEMS_PERMISSIONS_MIGRATION, ["revision_systems.view", "revision_systems.manage"], ["ADMINISTRADOR"]),
<<<<<<< HEAD
    (AUDIT_PERMISSION_MIGRATION, ["audit.view"], ["ADMINISTRADOR"]),
=======
>>>>>>> origin/main
]


# ---------------------------------------------------------------------------
# Utilidades de migración
# ---------------------------------------------------------------------------
def migration_applied(conn, version: str) -> bool:
    return (
        conn.execute(
            text("SELECT 1 FROM app_schema_migrations WHERE version = :version"),
            {"version": version},
        ).first()
        is not None
    )


def mark_applied(conn, version: str) -> None:
    conn.execute(
        text("INSERT INTO app_schema_migrations (version) VALUES (:version)"),
        {"version": version},
    )


def run_once(conn, version: str, migration) -> None:
    """Ejecuta `migration(conn)` solo si la versión no se ha aplicado y la registra."""
    if migration_applied(conn, version):
        return
    logger.info("Aplicando migración %s", version)
    migration(conn)
    mark_applied(conn, version)


def ensure_activo_column(conn, table: str) -> None:
    """Garantiza `activo BOOLEAN NOT NULL DEFAULT TRUE` en una tabla interna.

    Solo modifica la tabla cuando hace falta, para no tomar bloqueos exclusivos
    en cada arranque. `table` es siempre una constante del código, nunca entrada externa.
    """
    columns = {c["name"]: c for c in inspect(conn).get_columns(table)}
    column = columns.get("activo")
    if column is None:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN activo BOOLEAN NOT NULL DEFAULT TRUE"))
        return
    if column["nullable"] or str(column.get("default")).lower() != "true":
        conn.execute(text(f"UPDATE {table} SET activo = TRUE WHERE activo IS NULL"))
        conn.execute(
            text(
                f"ALTER TABLE {table} ALTER COLUMN activo SET DEFAULT TRUE, "
                "ALTER COLUMN activo SET NOT NULL"
            )
        )


def grant_permissions_to_roles(conn, permisos: list[str], roles_: list[str]) -> None:
    """Crea los permisos (si no existen) y los asigna a los roles indicados por nombre."""
    for permiso in permisos:
        conn.execute(
            text(
                "INSERT INTO permisos (nom_permiso) VALUES (:permiso) "
                "ON CONFLICT (nom_permiso) DO NOTHING"
            ),
            {"permiso": permiso},
        )
    stmt = text(
        "INSERT INTO matriz_permisos (id_role, id_permiso, activo) "
        "SELECT r.id_role, p.id_permiso, TRUE FROM roles r "
        "JOIN permisos p ON p.nom_permiso IN :permisos "
        "WHERE upper(trim(r.nom_role)) IN :roles "
        "ON CONFLICT (id_role, id_permiso) DO NOTHING"
    ).bindparams(
        bindparam("permisos", expanding=True),
        bindparam("roles", expanding=True),
    )
    conn.execute(stmt, {"permisos": permisos, "roles": roles_})


# ---------------------------------------------------------------------------
# Migraciones con lógica propia
# ---------------------------------------------------------------------------
def migrate_doctor_user_link_permission(conn) -> None:
    conn.execute(
        text(
            "INSERT INTO permisos (nom_permiso, activo) "
            "VALUES ('doctors.link_user', TRUE) "
            "ON CONFLICT (nom_permiso) DO UPDATE SET activo = TRUE"
        )
    )
    conn.execute(
        text(
            "INSERT INTO matriz_permisos (id_role, id_permiso, activo) "
            "SELECT r.id_role, p.id_permiso, TRUE "
            "FROM roles r "
            "JOIN permisos p ON p.nom_permiso = 'doctors.link_user' "
            "WHERE upper(trim(r.nom_role)) IN ('ADMINISTRADOR', 'ADMIN') "
            "ON CONFLICT (id_role, id_permiso) DO UPDATE SET activo = TRUE"
        )
    )


def migrate_consultations_permissions(conn) -> None:
    conn.execute(
        text(
            "INSERT INTO permisos (nom_permiso) VALUES "
            "('consultations.view'), "
            "('consultations.create'), "
            "('consultations.edit') "
            "ON CONFLICT (nom_permiso) DO NOTHING"
        )
    )
    conn.execute(
        text(
            "WITH permission_mapping (consultation_permission, history_permission) AS ("
            "VALUES "
            "('consultations.view', 'medical_history.view'), "
            "('consultations.view', 'medical_history.manage'), "
            "('consultations.view', 'VISUALIZACION_HISTORIAS'), "
            "('consultations.view', 'CREACION_HISTORIAS'), "
            "('consultations.view', 'EDICION_HISTORIAS'), "
            "('consultations.create', 'medical_history.manage'), "
            "('consultations.create', 'CREACION_HISTORIAS'), "
            "('consultations.create', 'EDICION_HISTORIAS'), "
            "('consultations.edit', 'medical_history.manage'), "
            "('consultations.edit', 'CREACION_HISTORIAS'), "
            "('consultations.edit', 'EDICION_HISTORIAS')"
            ") "
            "INSERT INTO matriz_permisos (id_role, id_permiso, activo) "
            "SELECT DISTINCT history_assignment.id_role, "
            "consultation_permission.id_permiso, TRUE "
            "FROM permission_mapping mapping "
            "JOIN permisos history_permission "
            "ON lower(trim(history_permission.nom_permiso)) = "
            "lower(mapping.history_permission) "
            "AND history_permission.activo IS TRUE "
            "JOIN matriz_permisos history_assignment "
            "ON history_assignment.id_permiso = history_permission.id_permiso "
            "AND history_assignment.activo IS TRUE "
            "JOIN permisos consultation_permission "
            "ON consultation_permission.nom_permiso = mapping.consultation_permission "
            "AND consultation_permission.activo IS TRUE "
            "ON CONFLICT (id_role, id_permiso) DO NOTHING"
        )
    )


def migrate_patient_documents(conn) -> None:
    # Supuesto de negocio: todo paciente previo se registra con tipo de documento CC.
    # Nota: solo se eliminan restricciones UNIQUE sobre ced_patients; un índice único
    # creado aparte (CREATE UNIQUE INDEX) no se detecta y habría que quitarlo a mano.
    patient_columns = {
        column["name"] for column in inspect(conn).get_columns("patients")
    }
    if "id_documents" not in patient_columns:
        conn.execute(text("ALTER TABLE patients ADD COLUMN id_documents BIGINT"))

    default_document_id = conn.execute(
        text("SELECT id_documents FROM v_documents WHERE desc_tipo = 'CC'")
    ).scalar_one_or_none()
    if default_document_id is None:
        raise RuntimeError("El catálogo v_documents no contiene el tipo de documento CC")

    conn.execute(
        text(
            "UPDATE patients SET id_documents = :document_id "
            "WHERE id_documents IS NULL"
        ),
        {"document_id": default_document_id},
    )
    conn.execute(text("ALTER TABLE patients ALTER COLUMN id_documents SET NOT NULL"))

    unique_constraints = inspect(conn).get_unique_constraints("patients")
    for constraint in unique_constraints:
        if constraint.get("column_names") == ["ced_patients"]:
            quoted_name = conn.dialect.identifier_preparer.quote(constraint["name"])
            conn.exec_driver_sql(
                f"ALTER TABLE patients DROP CONSTRAINT {quoted_name}"
            )

    foreign_keys = inspect(conn).get_foreign_keys("patients")
    has_document_foreign_key = any(
        foreign_key.get("constrained_columns") == ["id_documents"]
        and foreign_key.get("referred_table") == "documents"
        for foreign_key in foreign_keys
    )
    if not has_document_foreign_key:
        conn.execute(
            text(
                "ALTER TABLE patients ADD CONSTRAINT fk_patients_documents "
                "FOREIGN KEY (id_documents) REFERENCES documents(id_documents)"
            )
        )

    unique_constraints = inspect(conn).get_unique_constraints("patients")
    has_composite_unique = any(
        constraint.get("column_names") == ["id_documents", "ced_patients"]
        for constraint in unique_constraints
    )
    if not has_composite_unique:
        conn.execute(
            text(
                "ALTER TABLE patients ADD CONSTRAINT uq_patients_document_identification "
                "UNIQUE (id_documents, ced_patients)"
            )
        )


def migrate_patient_age(conn) -> None:
    # Aviso: `edad` queda almacenada y se calcula una sola vez; envejece cada cumpleaños.
    # Conviene calcularla al leer (vista o esquema Pydantic) en lugar de guardarla.
    # El SET NOT NULL falla si algún paciente tiene fec_nacimiento nulo.
    patient_columns = {
        column["name"] for column in inspect(conn).get_columns("patients")
    }
    if "edad" not in patient_columns:
        conn.execute(text("ALTER TABLE patients ADD COLUMN edad INTEGER"))

    conn.execute(
        text(
            "UPDATE patients "
            "SET edad = EXTRACT( "
            "YEAR FROM age((CURRENT_TIMESTAMP AT TIME ZONE 'America/Bogota')::DATE, "
            "fec_nacimiento) "
            ")::INTEGER "
            "WHERE edad IS DISTINCT FROM EXTRACT( "
            "YEAR FROM age((CURRENT_TIMESTAMP AT TIME ZONE 'America/Bogota')::DATE, "
            "fec_nacimiento) "
            ")::INTEGER"
        )
    )
    conn.execute(text("ALTER TABLE patients ALTER COLUMN edad SET NOT NULL"))


# ---------------------------------------------------------------------------
# Vistas de permisos
# ---------------------------------------------------------------------------
# TODO(seguridad): VISUALIZACION_ROLES y VISUALIZACION_PERMISOS se traducen a
# 'roles.manage', lo que otorga gestión a quien solo tenía consulta. Crear un
# permiso 'roles.view' y usarlo en el router de roles antes de corregir el mapeo.
V_PERMISOS_SQL = (
    "CREATE VIEW v_permisos AS "
    "WITH normalized_permissions AS ("
    "SELECT p.id_permiso, p.nom_permiso, p.usu_creacion, p.fec_creacion, "
    "p.usu_actualizacion, p.fec_actualizacion, p.activo, "
    "CASE upper(trim(p.nom_permiso)) "
    "WHEN 'VISUALIZACION_USUARIOS' THEN 'users.view' "
    "WHEN 'CREACION_USUARIOS' THEN 'users.create' "
    "WHEN 'EDICION_USUARIOS' THEN 'users.manage' "
    "WHEN 'ELIMINACION_USUARIOS' THEN 'users.manage' "
    "WHEN 'VISUALIZACION_ROLES' THEN 'roles.manage' "
    "WHEN 'CREACION_ROLES' THEN 'roles.manage' "
    "WHEN 'EDICION_ROLES' THEN 'roles.manage' "
    "WHEN 'ELIMINACION_ROLES' THEN 'roles.manage' "
    "WHEN 'VISUALIZACION_PERMISOS' THEN 'roles.manage' "
    "WHEN 'CREACION_PERMISOS' THEN 'roles.manage' "
    "WHEN 'EDICION_PERMISOS' THEN 'roles.manage' "
    "WHEN 'ELIMINACION_PERMISOS' THEN 'roles.manage' "
    "WHEN 'VISUALIZACION_DOCTORES' THEN 'doctors.view' "
    "WHEN 'CREACION_DOCTORES' THEN 'doctors.manage' "
    "WHEN 'EDICION_DOCTORES' THEN 'doctors.manage' "
    "WHEN 'ELIMINACION_DOCTORES' THEN 'doctors.manage' "
    "WHEN 'EDICION_PROFESIONALES' THEN 'doctors.manage' "
    "WHEN 'VISUALIZACION_PACIENTES' THEN 'patients.view' "
    "WHEN 'CREACION_PACIENTES' THEN 'patients.manage' "
    "WHEN 'EDICION_PACIENTES' THEN 'patients.edit' "
    "WHEN 'ELIMINACION_PACIENTES' THEN 'patients.delete' "
    "WHEN 'VISUALIZACION_CITAS' THEN 'appointments.view' "
    "WHEN 'CREACION_CITAS' THEN 'appointments.manage' "
    "WHEN 'EDICION_CITAS' THEN 'appointments.manage' "
    "WHEN 'ELIMINACION_CITAS' THEN 'appointments.manage' "
    "WHEN 'VISUALIZACION_HISTORIAS' THEN 'medical_history.view' "
    "WHEN 'CREACION_HISTORIAS' THEN 'medical_history.manage' "
    "WHEN 'EDICION_HISTORIAS' THEN 'medical_history.manage' "
    "WHEN 'ELIMINACION_HISTORIAS' THEN 'medical_history.delete' "
    "WHEN 'VISUALIZACION_CONSULTAS' THEN 'consultations.view' "
    "WHEN 'CREACION_CONSULTAS' THEN 'consultations.create' "
    "WHEN 'EDICION_CONSULTAS' THEN 'consultations.edit' "
    "WHEN 'VISUALIZACION_ESTADOS' THEN 'states.view' "
    "WHEN 'CREACION_ESTADOS' THEN 'states.manage' "
    "WHEN 'EDICION_ESTADOS' THEN 'states.manage' "
    "WHEN 'ELIMINACION_ESTADOS' THEN 'states.manage' "
    "WHEN 'VISUALIZACION_DOCUMENTOS' THEN 'documents.view' "
    "WHEN 'CREACION_DOCUMENTOS' THEN 'documents.manage' "
    "WHEN 'EDICION_DOCUMENTOS' THEN 'documents.manage' "
    "WHEN 'ELIMINACION_DOCUMENTOS' THEN 'documents.manage' "
    "WHEN 'VISUALIZACION_ESPECIALISTA' THEN 'specialties.view' "
    "WHEN 'VISUALIZACION_ESPECIALISTAS' THEN 'specialties.view' "
    "WHEN 'CREACION_ESPEIALISTA' THEN 'specialties.manage' "
    "WHEN 'CREACION_ESPECIALISTA' THEN 'specialties.manage' "
    "WHEN 'CREACION_ESPECIALISTAS' THEN 'specialties.manage' "
    "WHEN 'EDICION_ESPECIALISTA' THEN 'specialties.manage' "
    "WHEN 'EDICION_ESPECIALISTAS' THEN 'specialties.manage' "
    "WHEN 'ELIMINACION_ESPECIALISTA' THEN 'specialties.manage' "
    "WHEN 'ELIMINACION_ESPECIALISTAS' THEN 'specialties.manage' "
    "WHEN 'VISUALIZACION_TIPOALERGIAS' THEN 'allergy_types.view' "
    "WHEN 'CREACION_TIPOALERGIAS' THEN 'allergy_types.manage' "
    "WHEN 'EDICION_TIPOALERGIAS' THEN 'allergy_types.manage' "
    "WHEN 'VISUALIZACION_ALERGIAS' THEN 'allergies.view' "
    "WHEN 'CREACION_ALERGIAS' THEN 'allergies.manage' "
    "WHEN 'EDICION_ALERGIAS' THEN 'allergies.manage' "
    "ELSE CASE WHEN position('.' IN lower(trim(p.nom_permiso))) > 0 "
    "THEN lower(trim(p.nom_permiso)) ELSE NULL END END AS permiso_key "
    "FROM permisos p) "
    "SELECT id_permiso, nom_permiso, usu_creacion, fec_creacion, "
    "usu_actualizacion, fec_actualizacion, activo, permiso_key, "
    "CASE permiso_key "
    "WHEN 'users.view' THEN 'Consultar usuarios' "
    "WHEN 'users.create' THEN 'Registrar usuarios' "
    "WHEN 'users.manage' THEN 'Crear y editar usuarios, estados y contraseñas' "
    "WHEN 'roles.manage' THEN 'Crear roles y asignar permisos' "
    "WHEN 'doctors.view' THEN 'Consultar profesionales' "
    "WHEN 'doctors.manage' THEN 'Registrar profesionales' "
    "WHEN 'doctors.link_user' THEN 'Vincular cuenta de acceso al profesional' "
    "WHEN 'specialties.view' THEN 'Consultar especialidades' "
    "WHEN 'specialties.manage' THEN 'Crear y editar especialidades' "
    "WHEN 'patients.view' THEN 'Consultar pacientes' "
    "WHEN 'patients.manage' THEN 'Registrar pacientes' "
    "WHEN 'patients.edit' THEN 'Editar pacientes' "
    "WHEN 'patients.delete' THEN 'Eliminar pacientes' "
    "WHEN 'appointments.view' THEN 'Consultar citas' "
    "WHEN 'appointments.manage' THEN 'Crear y reprogramar citas' "
    "WHEN 'audit.view' THEN 'Consultar auditoría' "
    "WHEN 'my_patients.view' THEN 'Consultar mis pacientes' "
    "WHEN 'medical_history.view' THEN 'Consultar historia clínica' "
    "WHEN 'medical_history.manage' THEN 'Crear historias y registrar/rectificar notas' "
    "WHEN 'medical_history.delete' THEN 'Archivar historias clínicas conservando las notas' "
    "WHEN 'consultations.view' THEN 'Consultar consultas clínicas' "
    "WHEN 'consultations.create' THEN 'Registrar consultas clínicas' "
    "WHEN 'consultations.edit' THEN 'Rectificar consultas clínicas' "
    "WHEN 'states.view' THEN 'Consultar estados' "
    "WHEN 'states.manage' THEN 'Gestionar estados' "
    "WHEN 'documents.view' THEN 'Consultar documentos' "
    "WHEN 'documents.manage' THEN 'Gestionar documentos' "
    "WHEN 'allergy_types.view' THEN 'Consultar tipos de alergias' "
    "WHEN 'allergy_types.manage' THEN 'Crear y editar tipos de alergias' "
    "WHEN 'allergies.view' THEN 'Consultar alergias de pacientes' "
    "WHEN 'allergies.manage' THEN 'Registrar y editar alergias de pacientes' "
    "WHEN 'entities.view' THEN 'Consultar entidades' "
    "WHEN 'entities.manage' THEN 'Crear y editar entidades' "
    "WHEN 'cups.view' THEN 'Consultar CUPS' "
    "WHEN 'cups.manage' THEN 'Crear y editar CUPS' "
    "WHEN 'diagnoses.view' THEN 'Consultar diagnósticos' "
    "WHEN 'diagnoses.manage' THEN 'Crear y editar diagnósticos' "
    "WHEN 'analysis.view' THEN 'Consultar análisis' "
    "WHEN 'analysis.manage' THEN 'Crear y editar asociaciones de análisis' "
    "WHEN 'antecedents.view' THEN 'Consultar antecedentes' "
    "WHEN 'antecedents.manage' THEN 'Crear y editar subantecedentes' "
    "WHEN 'revision_systems.view' THEN 'Consultar revisión por sistemas' "
    "WHEN 'revision_systems.manage' THEN 'Crear ítems de revisión por sistemas' "
    "ELSE nom_permiso END AS etiqueta, "
    "CASE WHEN permiso_key LIKE 'users.%' THEN 'Usuarios' "
    "WHEN permiso_key = 'roles.manage' THEN 'Roles y permisos' "
    "WHEN permiso_key IN ('doctors.view','doctors.manage','doctors.link_user') THEN 'Profesionales' "
    "WHEN permiso_key LIKE 'specialties.%' THEN 'Especialidades' "
    "WHEN permiso_key LIKE 'patients.%' THEN 'Pacientes' "
    "WHEN permiso_key LIKE 'appointments.%' THEN 'Citas' "
    "WHEN permiso_key = 'audit.view' THEN 'Auditoría' "
    "WHEN permiso_key = 'my_patients.view' OR permiso_key LIKE 'medical_history.%' "
    "THEN 'Atención clínica' "
    "WHEN permiso_key LIKE 'consultations.%' THEN 'Consultas' "
    "WHEN permiso_key LIKE 'states.%' THEN 'Estados' "
    "WHEN permiso_key LIKE 'documents.%' THEN 'Documentos' "
    "WHEN permiso_key LIKE 'allergy_types.%' THEN 'Tipos de alergias' "
    "WHEN permiso_key LIKE 'allergies.%' THEN 'Alergias' "
    "WHEN permiso_key LIKE 'entities.%' THEN 'Entidades' "
    "WHEN permiso_key LIKE 'cups.%' THEN 'CUPS' "
    "WHEN permiso_key LIKE 'diagnoses.%' THEN 'Diagnósticos' "
    "WHEN permiso_key LIKE 'analysis.%' THEN 'Análisis' "
    "WHEN permiso_key LIKE 'antecedents.%' THEN 'Antecedentes' "
    "WHEN permiso_key LIKE 'revision_systems.%' THEN 'Revisión por sistemas' "
    "ELSE 'Otros permisos' END AS nom_grupo "
    "FROM normalized_permissions"
)
V_PERMISOS_HASH = hashlib.sha1(V_PERMISOS_SQL.encode("utf-8")).hexdigest()[:12]

V_PERMISOS_ROLES_SQL = (
    "CREATE OR REPLACE VIEW v_permisos_roles AS "
    "SELECT mp.id_permiso, p.nom_permiso, mp.id_role, r.nom_role, "
    "mp.activo, p.activo AS permiso_activo "
    "FROM matriz_permisos mp "
    "JOIN permisos p ON p.id_permiso = mp.id_permiso "
    "JOIN roles r ON r.id_role = mp.id_role"
)


def ensure_permission_views(conn) -> None:
    """Recrea v_permisos solo cuando su definición cambia (o si no existe)."""
    version = f"view_v_permisos_{V_PERMISOS_HASH}"
    view_exists = conn.execute(text("SELECT to_regclass('v_permisos')")).scalar() is not None
    if not view_exists or not migration_applied(conn, version):
        conn.execute(text("DROP VIEW IF EXISTS v_permisos"))
        conn.execute(text(V_PERMISOS_SQL))
        if not migration_applied(conn, version):
            mark_applied(conn, version)
    conn.execute(text(V_PERMISOS_ROLES_SQL))


def ensure_clinical_columns(conn) -> None:
    clinical_columns = {
        column["name"] for column in inspect(conn).get_columns("clinical_records")
    }
    if "activo" not in clinical_columns:
        conn.execute(
            text("ALTER TABLE clinical_records ADD COLUMN activo BOOLEAN NOT NULL DEFAULT TRUE")
        )
    entry_columns = {
        column["name"] for column in inspect(conn).get_columns("clinical_entries")
    }
    if "id_entries_rectifica" not in entry_columns:
        conn.execute(
            text(
                "ALTER TABLE clinical_entries ADD COLUMN id_entries_rectifica BIGINT "
                "REFERENCES clinical_entries(id_entries)"
            )
        )


# ---------------------------------------------------------------------------
# Arranque
# ---------------------------------------------------------------------------
def run_startup_migrations() -> None:
    """Falla rápido si la BD no está disponible y aplica las migraciones pendientes.

    Todo ocurre en una única transacción: si algo falla, se revierte completo.
    """
    with engine.begin() as conn:
        # Serializa el arranque entre workers/contenedores; se libera al terminar la transacción.
        conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK_KEY})
        conn.execute(text("SELECT 1"))
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS app_schema_migrations "
                "(version VARCHAR(100) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
            )
        )

        ensure_activo_column(conn, "permisos")
        ensure_activo_column(conn, "matriz_permisos")

        run_once(conn, DOCTOR_USER_LINK_PERMISSION_MIGRATION, migrate_doctor_user_link_permission)
        run_once(conn, CONSULTATIONS_PERMISSIONS_MIGRATION, migrate_consultations_permissions)
        for version, permisos, roles_ in PERMISSION_MIGRATIONS:
            run_once(
                conn,
                version,
                lambda c, p=permisos, r=roles_: grant_permissions_to_roles(c, p, r),
            )

        ensure_permission_views(conn)
        ensure_clinical_columns(conn)

        run_once(conn, PATIENT_DOCUMENTS_MIGRATION, migrate_patient_documents)
        run_once(conn, PATIENT_AGE_MIGRATION, migrate_patient_age)


@asynccontextmanager
async def lifespan(_: FastAPI):
    run_startup_migrations()
    yield


is_dev = settings.APP_ENV == "development"

# La documentación interactiva solo se expone en desarrollo.
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if is_dev else None,
    redoc_url="/redoc" if is_dev else None,
    openapi_url="/openapi.json" if is_dev else None,
)

# Con allow_credentials=True, CORS_ORIGINS debe ser una lista explícita
# (config.py rechaza "*" fuera de desarrollo).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, tags=["health"])
app.include_router(auth.router, prefix=settings.API_V1_PREFIX, tags=["auth"])
app.include_router(users.router, prefix=settings.API_V1_PREFIX, tags=["users"])
app.include_router(roles.router, prefix=settings.API_V1_PREFIX, tags=["roles"])
app.include_router(patients.router, prefix=settings.API_V1_PREFIX, tags=["patients"])
app.include_router(documents.router, prefix=settings.API_V1_PREFIX)
app.include_router(sexos.router, prefix=settings.API_V1_PREFIX)
app.include_router(specialties.router, prefix=settings.API_V1_PREFIX)
app.include_router(doctors.router, prefix=settings.API_V1_PREFIX, tags=["doctors"])
app.include_router(appointments.router, prefix=settings.API_V1_PREFIX, tags=["appointments"])
app.include_router(clinical_records.router, prefix=settings.API_V1_PREFIX)
app.include_router(allergies.types_router, prefix=settings.API_V1_PREFIX)
app.include_router(allergies.router, prefix=settings.API_V1_PREFIX)
app.include_router(entities.router, prefix=settings.API_V1_PREFIX)
app.include_router(cups.router, prefix=settings.API_V1_PREFIX)
app.include_router(diagnoses.router, prefix=settings.API_V1_PREFIX)
app.include_router(analysis.router, prefix=settings.API_V1_PREFIX)
app.include_router(antecedents.router, prefix=settings.API_V1_PREFIX)
app.include_router(revision_systems.router, prefix=settings.API_V1_PREFIX)
<<<<<<< HEAD
app.include_router(audit.router, prefix=settings.API_V1_PREFIX)
=======
>>>>>>> origin/main
