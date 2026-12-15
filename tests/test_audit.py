import unittest
from unittest.mock import Mock

from app.repositories.audit_repository import AuditRepository


class AuditRepositoryTests(unittest.TestCase):
    def test_list_audit_logs_reads_audit_view_in_newest_first_order(self):
        db = Mock()
        db.execute.return_value.mappings.return_value = [
            {
                "id_logs": 10,
                "timestamp": "2026-12-15T10:00:00Z",
                "user_id": 2,
                "usuario": "admin",
                "nombre_usuario": "Admin User",
                "nom_role": "ADMINISTRADOR",
                "accion": "LOGIN_SUCCESS",
                "ip": "127.0.0.1",
                "detalle": {"usuario": "admin"},
            }
        ]

        rows = AuditRepository(db).list_audit_logs()

        statement = db.execute.call_args.args[0].text
        self.assertIn("FROM public.v_audit_logs", statement)
        self.assertIn("CAST(ip AS TEXT) AS ip", statement)
        self.assertIn("ORDER BY timestamp DESC, id_logs DESC", statement)
        self.assertEqual(rows[0]["accion"], "LOGIN_SUCCESS")

    def test_list_job_logs_reads_job_log_view_in_newest_first_order(self):
        db = Mock()
        db.execute.return_value.mappings.return_value = [
            {
                "id_log": 10,
                "job_name": "job_citas_cierre_vencidas",
                "inicio": "2026-12-15T10:00:00Z",
                "fin": "2026-12-15T10:00:02Z",
                "inicio_bogota": "2026-12-15T05:00:00",
                "fin_bogota": "2026-12-15T05:00:02",
                "duracion": "PT2S",
                "duracion_seg": 2.0,
                "filas_afectadas": 3,
                "estado": "OK",
                "exitoso": True,
                "detalle": "Cierre completado",
                "es_ultima_ejecucion": True,
            }
        ]

        rows = AuditRepository(db).list_job_logs()

        statement = db.execute.call_args.args[0].text
        self.assertIn("FROM public.v_job_log", statement)
        self.assertIn("ORDER BY inicio DESC, id_log DESC", statement)
        self.assertEqual(rows[0]["job_name"], "job_citas_cierre_vencidas")


if __name__ == "__main__":
    unittest.main()
