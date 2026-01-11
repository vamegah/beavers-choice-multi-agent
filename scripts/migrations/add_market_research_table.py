# scripts/migrations/add_market_research_table.py
"""
Migration script to add market research table.
"""
import asyncio
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, Text, DateTime, Float, JSON
from sqlalchemy.ext.asyncio import create_async_engine

async def add_market_research_table():
    """Add market research table to database"""
    
    # Database URL (update with your actual database URL)
    DATABASE_URL = "postgresql+asyncpg://user:password@localhost/beavers_choice"
    
    # Create async engine
    engine = create_async_engine(DATABASE_URL, echo=True)
    
    # Reflect existing tables
    metadata = MetaData()
    async with engine.begin() as conn:
        await conn.run_sync(metadata.reflect)
    
    # Check if table already exists
    if "market_research_entries" in metadata.tables:
        print("Table 'market_research_entries' already exists")
        return
    
    # Define the new table
    market_research_table = Table(
        "market_research_entries",
        metadata,
        Column("id", Integer, primary_key=True, index=True),
        Column("title", String(500), nullable=False),
        Column("content", Text, nullable=False),
        Column("category", String(100), nullable=False, index=True),
        Column("source", String(100), nullable=False, index=True),
        Column("tags", JSON, default=list),
        Column("metadata", JSON, default=dict),
        Column("confidence_score", Float, default=1.0),
        Column("valid_until", DateTime, nullable=True),
        Column("created_at", DateTime, default=datetime.utcnow),
        Column("last_updated", DateTime, default=datetime.utcnow, onupdate=datetime.utcnow),
        Column("deleted_at", DateTime, nullable=True),
    )
    
    # Create the table
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all, tables=[market_research_table])
    
    print("Table 'market_research_entries' created successfully")

if __name__ == "__main__":
    asyncio.run(add_market_research_table())