"""Demo password upgrade and production password isolation."""
import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import db

class DemoCredentialTests(unittest.TestCase):
    def test_migration_preserves_changed_credentials(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'DB',Path(temp)/'test.db'), patch.dict(os.environ,{'SMS_DEMO_MODE':'1'},clear=True):
            db.init_db()
            with db.connect() as con:
                con.execute("DELETE FROM app_meta WHERE key='demo_simple_password_v1'")
                con.execute("UPDATE users SET password_hash=? WHERE username='teacher'",(db.password_hash('SchoolDemo!2026'),))
                custom=db.password_hash('CustomPassword123!')
                con.execute("UPDATE users SET password_hash=? WHERE username='parent'",(custom,))
                uid=con.execute("SELECT id FROM users WHERE username='teacher'").fetchone()[0]
                con.execute("INSERT INTO sessions VALUES(?,?,?)",('test-session',uid,9999999999))
            db.init_db()
            with db.connect() as con:
                migrated=con.execute("SELECT password_hash FROM users WHERE username='teacher'").fetchone()[0]
                self.assertEqual(migrated,db.password_hash('tayob',migrated.split(':')[0]))
                self.assertEqual(con.execute("SELECT password_hash FROM users WHERE username='parent'").fetchone()[0],custom)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM sessions WHERE user_id=?",(uid,)).fetchone()[0],0)
    def test_production_rejects_short_password(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'DB',Path(temp)/'test.db'), patch.dict(os.environ,{'SMS_DEMO_MODE':'0','SMS_ADMIN_PASSWORD':'tayob'},clear=True):
            with self.assertRaisesRegex(RuntimeError,'at least 12'):
                db.init_db()
    def test_production_never_seeds_demo_accounts(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'DB',Path(temp)/'test.db'), patch.dict(os.environ,{'SMS_DEMO_MODE':'0','SMS_ADMIN_PASSWORD':'UniqueProductionPassword123!'},clear=True):
            db.init_db()
            with db.connect() as con:
                rows=con.execute('SELECT username,password_hash FROM users').fetchall()
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0][0],'admin')
                self.assertNotEqual(rows[0][1], db.password_hash('tayob',rows[0][1].split(':')[0]))
                self.assertEqual(con.execute('SELECT COUNT(*) FROM students').fetchone()[0],0)

if __name__=='__main__':unittest.main()
