import json
import os
import subprocess
import sys
import tempfile
from dataclasses import asdict
from typing import List, Dict

from engines.base import BaseScraper, ScrapeJobConfig, LogCallback, emit_log


class ScrapyEngine(BaseScraper):
    """Hem Colab'da hem derlenmiş .exe içinde güvenle izole alt işlem olarak çalışır."""

    def scrape(self, config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
        emit_log(log_fn, f"[Scrapy] Tarama başlatılıyor: {config.url}")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as cfg_file:
            json.dump(asdict(config), cfg_file, ensure_ascii=False)
            cfg_path = cfg_file.name

        out_path = cfg_path + ".out.json"

        # .exe (frozen) modunda kendi --scrapy-worker bayrağımızı çağır
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--scrapy-worker", cfg_path, out_path]
        else:
            worker_path = os.path.join("engines", "_scrapy_worker.py")
            cmd = [sys.executable, worker_path, cfg_path, out_path]

        # Windows'ta arka planda siyah konsol penceresi açılmasını engelle
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=creationflags,
            )
            if proc.stdout:
                for line in proc.stdout:
                    line = line.strip()
                    if line:
                        emit_log(log_fn, line)
            proc.wait()

            if os.path.exists(out_path):
                with open(out_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            return []
        finally:
            for path in (cfg_path, out_path):
                if os.path.exists(path):
                    os.remove(path)
