"""Suppliers as their own records

Revision ID: 9902e393f096
Revises: 32ef248f065b
Create Date: 2026-12-16 23:32:13.191440

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9902e393f096'
down_revision = '32ef248f065b'
branch_labels = None
depends_on = None


def _clean_up_failed_attempt():
    """The first release of this migration could fail half-way on a database
    with stock (foreign keys were on during the table rebuild), leaving an
    empty or partial suppliers table and Alembic's temp table behind. Stock
    still has its free-text supplier column then, so start again from it."""
    conn = op.get_bind()
    tables = set(sa.inspect(conn).get_table_names())
    op.execute("DROP TABLE IF EXISTS _alembic_tmp_stock_items")
    if "suppliers" in tables:
        stock_cols = {c["name"] for c in sa.inspect(conn).get_columns("stock_items")}
        if "supplier" in stock_cols and "supplier_id" not in stock_cols:
            op.drop_table("suppliers")


def upgrade():
    _clean_up_failed_attempt()
    op.create_table('suppliers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('phone', sa.String(length=64), nullable=True),
    sa.Column('website', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_suppliers')),
    sa.UniqueConstraint('name', name=op.f('uq_suppliers_name'))
    )
    with op.batch_alter_table('stock_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('supplier_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_stock_items_supplier_id_suppliers'), 'suppliers', ['supplier_id'], ['id'])

    # Turn existing free-text supplier names into supplier records.
    conn = op.get_bind()
    names = [r[0] for r in conn.execute(sa.text(
        "SELECT DISTINCT TRIM(supplier) FROM stock_items WHERE supplier IS NOT NULL AND TRIM(supplier) != ''"))]
    for name in names:
        conn.execute(sa.text("INSERT INTO suppliers (name, created_at) VALUES (:n, CURRENT_TIMESTAMP)"), {"n": name})
    conn.execute(sa.text(
        "UPDATE stock_items SET supplier_id = (SELECT id FROM suppliers WHERE suppliers.name = TRIM(stock_items.supplier))"))

    with op.batch_alter_table('stock_items', schema=None) as batch_op:
        batch_op.drop_column('supplier')


def downgrade():
    with op.batch_alter_table('stock_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('supplier', sa.VARCHAR(length=255), nullable=True))
    op.get_bind().execute(sa.text(
        "UPDATE stock_items SET supplier = (SELECT name FROM suppliers WHERE suppliers.id = stock_items.supplier_id)"))
    with op.batch_alter_table('stock_items', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_stock_items_supplier_id_suppliers'), type_='foreignkey')
        batch_op.drop_column('supplier_id')

    op.drop_table('suppliers')
