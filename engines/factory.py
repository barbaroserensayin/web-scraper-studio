from typing import List, Dict
from engines.base import ScrapeJobConfig, LogCallback
from engines.bs4_engine import BS4Engine
from engines.browser_engine import PlaywrightEngine, SeleniumEngine
from engines.scrapy_engine import ScrapyEngine
from engines.api_engine import ScraperAPIEngine

ENGINE_MAP = {
    "bs4": BS4Engine,
    "scrapy": ScrapyEngine,
    "playwright": PlaywrightEngine,
    "selenium": SeleniumEngine,
    "scraperapi": ScraperAPIEngine,
}


def run_scrape_job(config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
    engine_key = (config.engine or "bs4").strip().lower()
    engine_cls = ENGINE_MAP.get(engine_key)
    if not engine_cls:
        raise ValueError(f"Desteklenmeyen motor: '{engine_key}'. Seçenekler: {list(ENGINE_MAP.keys())}")
    engine = engine_cls()
    return engine.scrape(config, log_fn=log_fn)
