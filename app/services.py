"""Creates the connections used by the graphs."""
from app import config
from app.db.mongo import Mongo
from app.db.postgres import Postgres
from app.llm import build_extractor
from app.rag import FaqAnswerer
from app.state import Services


def create_services() -> Services:
    return Services(postgres=Postgres(config.POSTGRES_DSN), mongo=Mongo(config.MONGO_URI, config.MONGO_DB),
                    extractor=build_extractor(), faq=FaqAnswerer())


def reset_data(services: Services) -> None:
    """Load fresh mock data into both databases."""
    services.postgres.create_tables()
    services.postgres.load_mock_data(config.tomorrow())
    services.mongo.reset()
