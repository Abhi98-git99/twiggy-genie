from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings

# prepare_threshold=None: Neon's pooled connections cannot use server-side prepared statements.
engine = create_async_engine(
    settings.sqlalchemy_url,
    connect_args={"prepare_threshold": None, "connect_timeout": 15},
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=300,
)

Session = async_sessionmaker(engine, expire_on_commit=False)
