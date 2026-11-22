"""AJ/KPP services borrow one explicitly opened shipping repository."""
from .common import Base
from .ledger import Ledger
from .documents import Documents,AJ_FIELDS,AJ_REQUIRED
from .files import Files


class PalletStore(Ledger,Documents,Files,Base):
    pass


def upgrade(c):
    if c.execute('PRAGMA user_version').fetchone()[0]!=10:return
    from .schema import create_schema
    create_schema(c)
    c.execute('PRAGMA user_version=11')
