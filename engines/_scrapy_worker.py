import importlib.metadata as _im
import json
import os
import sys

# PyInstaller .exe içinde eksik .dist-info yüzünden Scrapy sürüm kontrolü çökmesin
_orig_version = _im.version


def _safe_version(dist_name: str) -> str:
    try:
        return _orig_version(dist_name)
    except _im.PackageNotFoundError:
        return "0.0.0"


_im.version = _safe_version

if os.getcwd() not in sys.path:
    sys.path.insert(0, os.getcwd())

import scrapy
from scrapy.crawler import CrawlerProcess
from core.parser import parse_html, extract_next_page_url
from core.rate_limiter import get_random_headers, detect_block


class DynamicConfigSpider(scrapy.Spider):
    name = "dynamic_studio_spider"

    def __init__(self, job_cfg: dict, results_sink: list, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.job_cfg = job_cfg
        self.results_sink = results_sink
        self.start_urls = [job_cfg["url"]]
        self.pages_crawled = 0
        self.max_pages = max(1, int(job_cfg.get("max_pages", 1)))
        self.visited = set()

    def parse(self, response):
        self.pages_crawled += 1
        self.visited.add(response.url)

        blocked, reason = detect_block(response.status, response.text)
        if blocked:
            print(f"[Scrapy] UYARI: {reason}", flush=True)
            return

        records = parse_html(
            html_content=response.text,
            base_url=response.url,
            filters=self.job_cfg["filters"],
            item_selector=self.job_cfg.get("item_selector", ""),
            item_selector_type=self.job_cfg.get("item_selector_type", "css"),
        )
        self.results_sink.extend(records)
        print(
            f"[Scrapy] Sayfa {self.pages_crawled}/{self.max_pages}: {len(records)} kayıt çekildi "
            f"(Toplam: {len(self.results_sink)}).",
            flush=True,
        )

        pagination_sel = self.job_cfg.get("pagination_selector", "")
        if self.pages_crawled < self.max_pages and pagination_sel:
            next_url = extract_next_page_url(response.text, response.url, pagination_sel)
            if next_url and next_url not in self.visited:
                yield scrapy.Request(url=next_url, callback=self.parse)


def run_worker(cfg_path: str, out_path: str) -> None:
    with open(cfg_path, "r", encoding="utf-8") as f:
        job_cfg = json.load(f)

    delay_avg = (float(job_cfg.get("delay_min", 1.0)) + float(job_cfg.get("delay_max", 2.0))) / 2.0
    results = []

    process = CrawlerProcess(settings={
        "USER_AGENT": get_random_headers()["User-Agent"],
        "ROBOTSTXT_OBEY": False,
        "DOWNLOAD_DELAY": max(0.0, delay_avg),
        "DOWNLOAD_DELAY_JITTER": 0.5,
        "RETRY_TIMES": max(1, int(job_cfg.get("max_retries", 3))),
        "DOWNLOAD_TIMEOUT": int(job_cfg.get("timeout", 30)),
        "CONCURRENT_REQUESTS": 4,
        "LOG_LEVEL": "ERROR",
    })
    process.crawl(DynamicConfigSpider, job_cfg=job_cfg, results_sink=results)
    process.start()

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False)


if __name__ == "__main__":
    run_worker(sys.argv[1], sys.argv[2])
