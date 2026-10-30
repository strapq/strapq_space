import asyncio
from sqlalchemy import text
from database import engine, Base
import models

async def sync_schema():
    print("Checking and syncing PostgreSQL database schema...")
    async with engine.begin() as conn:
        for table_name, table in Base.metadata.tables.items():
            res = await conn.execute(text(f"""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = '{table_name}'
            """))
            existing_cols = {row[0] for row in res.fetchall()}
            if not existing_cols:
                print(f"Table {table_name} does not exist yet; skipping ALTER.")
                continue
            for col in table.columns:
                if col.name not in existing_cols:
                    col_type = col.type.compile(engine.dialect)
                    print(f"Adding missing column: {table_name}.{col.name} ({col_type})")
                    try:
                        await conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col.name} {col_type};"))
                        print(f"  Successfully added {table_name}.{col.name}")
                    except Exception as e:
                        print(f"  Error adding {table_name}.{col.name}: {e}")
    print("Schema sync complete!")

if __name__ == "__main__":
    asyncio.run(sync_schema())
