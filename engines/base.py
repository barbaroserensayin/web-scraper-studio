from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Callable, Any

LogCallback = Optional[Callable[[str], None]]


@dataclass
class ScrapeJobConfig:
    url: str
    engine: str = "bs4"  # "bs4", "scrapy", "playwright", "selenium", "scraperapi"
    filters: List[Dict[str, Any]] = field(default_factory=list)
    item_selector: str = ""
    item_selector_type: str = "css"
    pagination_selector: str = ""
    max_pages: int = 1
    delay_min: float = 1.0
    delay_max: float = 3.0
    max_retries: int = 3
    api_key: str = ""          # ScraperAPI anahtarı
    render_js: bool = True     # ScraperAPI için JS çalıştırma
    wait_selector: str = ""    # Playwright/Selenium için bekleme seçicisi
    scroll_count: int = 0      # Sonsuz kaydırma (infinite scroll) sayısı
    headless: bool = True
    timeout: int = 30


class BaseScraper(ABC):
    @abstractmethod
    def scrape(self, config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
        """Hedef siteyi tarar ve temizlenmiş kayıt listesini döndürür."""
        pass


def emit_log(log_fn: LogCallback, message: str) -> None:
    if log_fn:
        log_fn(message)
