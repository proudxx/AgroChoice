"""Барлық тест уақытша дерекқормен жұмыс істейді — негізгі база өзгермейді."""
import os
import tempfile

os.environ["AGRO_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
