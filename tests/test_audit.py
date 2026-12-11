import unittest
from unittest.mock import Mock

from app.repositories.audit_repository import AuditRepository


class AuditRepositoryTests(unittest.TestCase):
    def test_list_all_reads_audit_view_in_newest_first_order(self):
        db = Mock()
        db.execute.return_value.mappings.return_value = [
            {
                "id_logs": 10,
                "timestamp": "2026-12-11T10:00:00Z",
                "user_id": 2,
                "usuario": "admin",
                "nombre_usuario": "Admin User",
                "nom_role": "ADMINISTRADOR",
                "accion": "LOGIN_SUCCESS",
                "ip": "127.0.0.1",
                "detalle": {"usuario": "admin"},
            }
        ]

        rows = AuditRepository(db).list_all()

        statement = db.execute.call_args.args[0].text
        self.assertIn("FROM public.v_audit_logs", statement)
        self.assertIn("CAST(ip AS TEXT) AS ip", statement)
        self.assertIn("ORDER BY timestamp DESC, id_logs DESC", statement)
        self.assertEqual(rows[0]["accion"], "LOGIN_SUCCESS")


if __name__ == "__main__":
    unittest.main()
