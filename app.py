import json
import queue
import re
import threading
from typing import List, Dict, Any, Tuple

import gradio as gr
import pandas as pd

from storage.database import (
    init_db,
    save_favorite,
    list_favorite_names,
    get_favorite,
    delete_favorite,
    list_card_presets,
    get_card_preset,
    save_card_preset,
    delete_card_preset,
    list_filter_presets,
    get_filter_preset,
    save_filter_preset,
    delete_filter_preset,
)
from storage.exporter import export_to_file, export_to_mysql
from engines.base import ScrapeJobConfig
from engines.factory import run_scrape_job

init_db()

ENGINE_CHOICES = [
    ("Hafif HTML (Requests + BeautifulSoup)", "bs4"),
    ("Tam Kapsamlı Çatı (Scrapy)", "scrapy"),
    ("Tarayıcı Otomasyonu (Playwright - JS)", "playwright"),
    ("Tarayıcı Otomasyonu (Selenium - JS)", "selenium"),
    ("Hazır Scraping API (ScraperAPI)", "scraperapi"),
]

FILTER_HEADERS = [
    "Sütun Adı",
    "Seçici",
    "Tip (css/xpath)",
    "Özellik (text/href/src/title)",
    "Temizleme (trim/number/lower/upper/none)",
]

DEFAULT_FILTERS = [
    ["Kitap", "h3 a", "css", "title", "trim"],
    ["Fiyat", ".price_color", "css", "text", "number"],
    ["Link", "h3 a", "css", "href", "trim"],
]

COMMON_FIELD_SELECTORS = [
    "h1",
    "h2",
    "h2 a",
    "h3 a",
    ".title",
    ".price, .price_color",
    "p",
    "a",
    "img",
    "time",
    "td:nth-child(1)",
    "td:nth-child(2)",
    "td:nth-child(3)",
    "title",
    ".//a",
    ".//span",
]

TOOLTIP_BIND_JS = r"""
(rawJson) => {
    try {
        window.__WSS_TOOLTIPS__ = JSON.parse(rawJson || "{}");
    } catch (e) {
        window.__WSS_TOOLTIPS__ = {};
    }

    let tip = document.getElementById("wss-hover-tooltip");
    if (!tip) {
        tip = document.createElement("div");
        tip.id = "wss-hover-tooltip";
        if (typeof tip.showPopover === "function") {
            tip.setAttribute("popover", "manual");
        } else {
            tip.style.display = "none";
        }
        Object.assign(tip.style, {
            position: "fixed",
            inset: "auto",
            margin: "0",
            zIndex: "2147483647",
            maxWidth: "360px",
            padding: "10px 14px",
            borderRadius: "10px",
            background: "#18181b",
            color: "#fafafa",
            border: "1.5px solid #f97316",
            boxShadow: "0 12px 32px rgba(0, 0, 0, 0.78)",
            fontSize: "13px",
            lineHeight: "1.5",
            pointerEvents: "none",
            whiteSpace: "normal",
            overflow: "visible",
        });
        document.body.appendChild(tip);
    }

    if (!window.__WSS_TOOLTIP_BOUND__) {
        window.__WSS_TOOLTIP_BOUND__ = true;
        const hasPopover = typeof tip.showPopover === "function";
        let lastOpt = null;

        const findDesc = (rawText) => {
            const map = window.__WSS_TOOLTIPS__ || {};
            const txt = (rawText || "").replace(/^✓\s*/, "").trim();
            if (!txt) return "";
            if (map[txt]) return map[txt];
            const base = txt.split(" — ")[0].trim();
            if (map[base]) return map[base];
            for (const key of Object.keys(map)) {
                if (txt.includes(key)) return map[key];
            }
            return "";
        };

        const placeTip = (optEl, listEl) => {
            const optRect = optEl.getBoundingClientRect();
            const listRect = listEl ? listEl.getBoundingClientRect() : optRect;
            const tipRect = tip.getBoundingClientRect();
            const gap = 12;
            const vw = window.innerWidth;
            const vh = window.innerHeight;

            let left;
            let top;

            // 1. Öncelik: Açılır listenin sağ yanı (üst üste binmez)
            if (listRect.right + gap + tipRect.width <= vw - 10) {
                left = listRect.right + gap;
                top = optRect.top;
            }
            // 2. Öncelik: Açılır listenin sol yanı
            else if (listRect.left - gap - tipRect.width >= 10) {
                left = listRect.left - gap - tipRect.width;
                top = optRect.top;
            }
            // 3. Öncelik: Açılır listenin hemen üstü
            else if (listRect.top - gap - tipRect.height >= 10) {
                left = Math.min(optRect.left, vw - tipRect.width - 10);
                top = listRect.top - gap - tipRect.height;
            }
            // 4. Yedek: Sağ kenar (Top Layer'da olduğu için daima üstte görünür)
            else {
                left = Math.max(10, vw - tipRect.width - 16);
                top = Math.max(10, optRect.top - tipRect.height - 8);
            }

            if (top + tipRect.height > vh - 10) {
                top = Math.max(10, vh - tipRect.height - 10);
            }
            if (top < 10) top = 10;
            if (left < 10) left = 10;

            tip.style.left = Math.round(left) + "px";
            tip.style.top = Math.round(top) + "px";
        };

        const showTip = (text, optEl, listEl) => {
            tip.textContent = text;
            if (hasPopover) {
                try { tip.hidePopover(); } catch (e) {}
                try { tip.showPopover(); } catch (e) {}
            } else {
                tip.style.display = "block";
            }
            placeTip(optEl, listEl);
        };

        const hideTip = () => {
            lastOpt = null;
            if (hasPopover) {
                try { tip.hidePopover(); } catch (e) {}
            } else {
                tip.style.display = "none";
            }
        };

        document.addEventListener("mouseover", (e) => {
            const target = e.target;
            const opt = target && target.closest
                ? target.closest("li.item, [role='option'], ul.options li")
                : null;
            if (!opt) {
                if (lastOpt) hideTip();
                return;
            }
            if (opt === lastOpt) return;
            const desc = findDesc(opt.textContent);
            if (desc) {
                lastOpt = opt;
                const listEl = opt.closest("ul.options, [role='listbox'], ul");
                showTip(desc, opt, listEl);
            } else {
                hideTip();
            }
        }, true);

        document.addEventListener("mousedown", hideTip, true);
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" || e.key === "Enter") hideTip();
        }, true);
        document.documentElement.addEventListener("mouseleave", hideTip);
    }
}
"""

def _clean_url(raw_url: str) -> str:
    """Yanlışlıkla yapıştırılan Markdown [url](url) veya boşluklu linkleri temizler."""
    text = (raw_url or "").strip()
    md_match = re.search(r"\((https?://[^)\s]+)\)", text)
    if md_match:
        return md_match.group(1).strip()
    url_match = re.search(r"https?://[^\s\]<>]+", text)
    if url_match:
        return url_match.group(0).strip('"').strip("'")
    return text


def _card_dropdown_choices() -> List[Tuple[str, str]]:
    choices: List[Tuple[str, str]] = [("(Kapsayıcı Yok — Tüm Sayfa)", "")]
    for item in list_card_presets():
        prefix = "★ " if not item["is_builtin"] else ""
        display = f"{prefix}{item['selector']} — {item['label']} ({item['selector_type'].upper()})"
        choices.append((display, item["selector"]))
    return choices


def _filter_dropdown_choices() -> List[Tuple[str, str]]:
    choices: List[Tuple[str, str]] = []
    for item in list_filter_presets():
        prefix = "★ " if not item["is_builtin"] else ""
        display = f"{prefix}{item['preset_name']} — [{item['selector']}]"
        choices.append((display, item["preset_name"]))
    return choices


def _build_tooltips_json() -> str:
    tips: Dict[str, str] = {
        "(Kapsayıcı Yok — Tüm Sayfa)": "Kapsayıcı kart kullanmadan doğrudan tüm sayfa üzerinden tekil veri (ör. sayfa başlığı veya ana metin) çeker.",
    }
    for item in list_card_presets():
        prefix = "★ " if not item["is_builtin"] else ""
        display = f"{prefix}{item['selector']} — {item['label']} ({item['selector_type'].upper()})"
        desc = f"[{item['selector_type'].upper()}] {item['label']}: {item['description']}"
        tips[display] = desc
        tips[item["selector"]] = desc

    for item in list_filter_presets():
        prefix = "★ " if not item["is_builtin"] else ""
        display = f"{prefix}{item['preset_name']} — [{item['selector']}]"
        desc = (
            f"{item['description']} "
            f"(Sütun: {item['col_name']} | Seçici: {item['selector']} | "
            f"{item['selector_type'].upper()} | Özellik: {item['attribute']} | Temizleme: {item['clean_mode']})"
        )
        tips[display] = desc
        tips[item["preset_name"]] = desc

    return json.dumps(tips, ensure_ascii=False)


def _format_card_info(selector: str) -> str:
    sel = (selector or "").strip()
    if not sel:
        return "ℹ️ **Kapsayıcı Yok:** Filtreler doğrudan tüm sayfa üzerinde çalıştırılır."
    preset = get_card_preset(sel)
    if preset:
        badge = "Kayıtlı Kartım" if not preset["is_builtin"] else "Hazır Kart"
        return f"💡 **{preset['label']}** (`{preset['selector_type'].upper()}` · {badge}): {preset['description']}"
    return f"✏️ **Özel Kart Seçicisi:** `{sel}` — Sık kullanıyorsan alttaki panelden listeye kaydedebilirsin."


def _format_filter_info(preset_or_custom: str) -> str:
    val = (preset_or_custom or "").strip()
    if not val:
        return "ℹ️ Listeden bir hazır filtre seçebilir veya doğrudan kendi seçicini (örn. `Fiyat|.urun-fiyat`) yazıp **+ Tabloya Ekle** diyebilirsin."
    preset = get_filter_preset(val)
    if preset:
        return (
            f"💡 **{preset['preset_name']}:** {preset['description']}  \n"
            f"`Sütun: {preset['col_name']}` · `Seçici: {preset['selector']}` · "
            f"`Tip: {preset['selector_type']}` · `Özellik: {preset['attribute']}` · `Temizleme: {preset['clean_mode']}`"
        )
    return (
        f"✏️ **Özel Filtre Girişi:** `{val}` — **+ Tabloya Ekle** dersen otomatik satır olarak eklenir "
        f"(`SütunAdı|Seçici` biçimini de kullanabilirsin)."
    )


def _table_to_filters(table_data: Any) -> List[Dict[str, str]]:
    """Gradio Dataframe çıktısını (pandas veya liste) standart filtre sözlüğüne çevirir."""
    rows = []
    if isinstance(table_data, pd.DataFrame):
        rows = table_data.values.tolist()
    elif isinstance(table_data, dict) and "data" in table_data:
        rows = table_data["data"]
    elif isinstance(table_data, list):
        rows = table_data

    filters = []
    for row in rows:
        if not row or len(row) < 2:
            continue
        name = str(row[0] if row[0] is not None else "").strip()
        selector = str(row[1] if row[1] is not None else "").strip()
        if not name or not selector:
            continue
        sel_type = str(row[2] if len(row) > 2 and row[2] else "css").strip().lower()
        attr = str(row[3] if len(row) > 3 and row[3] else "text").strip()
        clean_mode = str(row[4] if len(row) > 4 and row[4] else "trim").strip().lower()
        filters.append({
            "name": name,
            "selector": selector,
            "selector_type": sel_type if sel_type in ("css", "xpath") else "css",
            "attribute": attr or "text",
            "clean_mode": clean_mode or "trim",
        })
    return filters


def _filters_to_table(filters: List[Dict[str, Any]]) -> List[List[str]]:
    if not filters:
        return [["", "", "css", "text", "trim"]]
    return [
        [
            f.get("name", ""),
            f.get("selector", ""),
            f.get("selector_type", "css"),
            f.get("attribute", "text"),
            f.get("clean_mode", "trim"),
        ]
        for f in filters
    ]


def _append_filter_to_table(table_data: Any, new_row: List[str]) -> List[List[str]]:
    existing = _table_to_filters(table_data)
    rows = _filters_to_table(existing) if existing else []
    rows.append(new_row)
    return rows


# -------------------- OLAY İŞLEYİCİLER --------------------

def on_engine_change(engine: str):
    is_browser = engine in ("playwright", "selenium")
    is_api = engine == "scraperapi"
    return (
        gr.update(visible=is_browser),
        gr.update(visible=is_api),
    )


def on_card_selector_change(selector: str):
    sel = (selector or "").strip()
    preset = get_card_preset(sel)
    if preset:
        return (
            gr.update(value=preset["selector_type"]),
            _format_card_info(sel),
            preset["label"],
            preset["description"],
        )
    auto_type = "xpath" if sel.startswith("/") or sel.startswith(".//") else None
    type_upd = gr.update(value=auto_type) if auto_type else gr.update()
    return type_upd, _format_card_info(sel), "", ""


def on_save_card_preset(selector: str, selector_type: str, label: str, description: str):
    try:
        msg = save_card_preset(selector, selector_type, label, description)
        choices = _card_dropdown_choices()
        clean_sel = (selector or "").strip()
        return (
            gr.update(choices=choices, value=clean_sel),
            _format_card_info(clean_sel),
            f"✅ {msg}",
            _build_tooltips_json(),
        )
    except Exception as exc:
        return gr.update(), gr.update(), f"❌ Hata: {exc}", gr.update()


def on_delete_card_preset(selector: str):
    try:
        msg = delete_card_preset(selector)
        choices = _card_dropdown_choices()
        return (
            gr.update(choices=choices, value=""),
            _format_card_info(""),
            f"🗑️ {msg}",
            _build_tooltips_json(),
        )
    except Exception as exc:
        return gr.update(), gr.update(), f"❌ Hata: {exc}", gr.update()


def on_filter_preset_change(selected_val: str):
    val = (selected_val or "").strip()
    preset = get_filter_preset(val)
    if preset:
        return (
            _format_filter_info(val),
            preset["col_name"],
            preset["selector"],
            preset["selector_type"],
            preset["attribute"],
            preset["clean_mode"],
            preset["preset_name"],
            preset["description"],
        )
    return (
        _format_filter_info(val),
        gr.update(),
        gr.update(),
        gr.update(),
        gr.update(),
        gr.update(),
        gr.update(),
        gr.update(),
    )


def on_add_preset_to_table(selected_or_typed: str, table_data: Any):
    val = (selected_or_typed or "").strip()
    if not val:
        return table_data, "ℹ️ Önce listeden bir filtre seçin veya yeni bir seçici yazın."

    preset = get_filter_preset(val)
    if preset:
        new_row = [
            preset["col_name"],
            preset["selector"],
            preset["selector_type"],
            preset["attribute"],
            preset["clean_mode"],
        ]
        return _append_filter_to_table(table_data, new_row), f"✅ '{preset['preset_name']}' tabloya eklendi."

    # Listede yoksa kullanıcı kendi yazdı: "Sütun|Seçici" veya doğrudan "Seçici"
    if "|" in val:
        col_part, sel_part = [p.strip() for p in val.split("|", 1)]
        col_name = col_part or "Alan"
        selector = sel_part
    else:
        selector = val
        clean_col = re.sub(r"[^a-zA-Z0-9_]+", "", selector.split()[-1]) or "OzelAlan"
        col_name = clean_col[:20].capitalize()

    sel_type = "xpath" if selector.startswith("/") or selector.startswith(".//") else "css"
    new_row = [col_name, selector, sel_type, "text", "trim"]
    return (
        _append_filter_to_table(table_data, new_row),
        f"✅ Özel filtre (`{col_name}` -> `{selector}`) tabloya eklendi.",
    )


def on_add_custom_filter(col_name, selector, sel_type, attr, clean_mode, table_data):
    c_name = (col_name or "").strip()
    c_sel = (selector or "").strip()
    if not c_name or not c_sel:
        return table_data, "❌ Sütun Adı ve Seçici alanlarını doldurun."
    new_row = [c_name, c_sel, sel_type or "css", (attr or "text").strip(), clean_mode or "trim"]
    return _append_filter_to_table(table_data, new_row), f"✅ '{c_name}' satırı tabloya eklendi."


def on_save_and_add_filter(
    preset_name, col_name, selector, sel_type, attr, clean_mode, desc, table_data
):
    try:
        msg = save_filter_preset(
            preset_name=preset_name,
            col_name=col_name,
            selector=selector,
            selector_type=sel_type,
            attribute=attr,
            clean_mode=clean_mode,
            description=desc,
        )
        final_pname = (preset_name or "").strip() or f"{col_name.strip()} ({selector.strip()})"
        new_row = [
            col_name.strip(),
            selector.strip(),
            sel_type or "css",
            (attr or "text").strip(),
            clean_mode or "trim",
        ]
        updated_table = _append_filter_to_table(table_data, new_row)
        choices = _filter_dropdown_choices()
        return (
            gr.update(choices=choices, value=final_pname),
            _format_filter_info(final_pname),
            updated_table,
            f"✅ {msg} ve tabloya eklendi.",
            _build_tooltips_json(),
        )
    except Exception as exc:
        return gr.update(), gr.update(), table_data, f"❌ Hata: {exc}", gr.update()


def on_delete_filter_preset(preset_name: str):
    try:
        msg = delete_filter_preset(preset_name)
        choices = _filter_dropdown_choices()
        first_val = choices[0][1] if choices else None
        return (
            gr.update(choices=choices, value=first_val),
            _format_filter_info(first_val or ""),
            f"🗑️ {msg}",
            _build_tooltips_json(),
        )
    except Exception as exc:
        return gr.update(), gr.update(), f"❌ Hata: {exc}", gr.update()


def on_add_filter_row(table_data):
    filters = _table_to_filters(table_data)
    rows = _filters_to_table(filters) if filters else []
    rows.append(["", "", "css", "text", "trim"])
    return rows


def on_clear_filters():
    return [["", "", "css", "text", "trim"]], "🧹 Filtre tablosu temizlendi."


def on_load_favorite(fav_name: str):
    if not fav_name:
        return [gr.update()] * 14 + ["Lütfen yüklenecek bir favori seçin."]
    fav = get_favorite(fav_name)
    if not fav:
        return [gr.update()] * 14 + [f"'{fav_name}' bulunamadı."]

    is_browser = fav["engine"] in ("playwright", "selenium")
    is_api = fav["engine"] == "scraperapi"
    loaded_sel = fav.get("item_selector") or ""

    return (
        fav["name"],
        fav["url"],
        fav["engine"],
        loaded_sel,
        fav["item_selector_type"],
        _format_card_info(loaded_sel),
        _filters_to_table(fav["filters"]),
        fav["pagination_selector"],
        fav["max_pages"],
        fav["delay_min"],
        fav["delay_max"],
        fav["max_retries"],
        gr.update(visible=is_browser),
        gr.update(visible=is_api),
        f"'{fav['name']}' favorisi yüklendi (Son güncelleme: {fav['updated_at']}).",
    )


def on_save_favorite(
    fav_name, url, engine, item_selector, item_selector_type,
    filters_table, pagination_selector, max_pages, delay_min, delay_max, max_retries
):
    try:
        filters = _table_to_filters(filters_table)
        clean_u = _clean_url(url)
        if not clean_u:
            raise ValueError("Hedef URL boş olamaz.")
        if not filters:
            raise ValueError("En az bir geçerli veri filtresi (Sütun Adı ve Seçici) girmelisiniz.")

        msg = save_favorite(
            name=fav_name,
            url=clean_u,
            engine=engine,
            item_selector=item_selector or "",
            item_selector_type=item_selector_type or "css",
            filters=filters,
            pagination_selector=pagination_selector or "",
            max_pages=int(max_pages),
            delay_min=float(delay_min),
            delay_max=float(delay_max),
            max_retries=int(max_retries),
        )
        names = list_favorite_names()
        return gr.update(choices=names, value=fav_name.strip()), msg
    except Exception as exc:
        return gr.update(), f"Hata: {exc}"


def on_delete_favorite(fav_name: str):
    if not fav_name:
        return gr.update(), "Silmek için önce bir favori seçin."
    msg = delete_favorite(fav_name)
    names = list_favorite_names()
    next_val = names[0] if names else None
    return gr.update(choices=names, value=next_val), msg


def _execute_scrape_stream(
    url, engine, item_selector, item_selector_type, filters_table,
    pagination_selector, max_pages, delay_min, delay_max, max_retries,
    wait_selector, scroll_count, api_key, render_js, preview_only: bool
):
    clean_u = _clean_url(url)
    if not clean_u:
        yield "Hata: Lütfen geçerli bir hedef URL girin.", pd.DataFrame(), []
        return

    filters = _table_to_filters(filters_table)
    if not filters:
        yield "Hata: En az bir geçerli veri filtresi tanımlamalısınız.", pd.DataFrame(), []
        return

    cfg = ScrapeJobConfig(
        url=clean_u,
        engine=engine,
        filters=filters,
        item_selector=(item_selector or "").strip(),
        item_selector_type=item_selector_type or "css",
        pagination_selector="" if preview_only else (pagination_selector or "").strip(),
        max_pages=1 if preview_only else max(1, int(max_pages)),
        delay_min=0.0 if preview_only else float(delay_min),
        delay_max=0.0 if preview_only else float(delay_max),
        max_retries=1 if preview_only else max(1, int(max_retries)),
        wait_selector=(wait_selector or "").strip(),
        scroll_count=int(scroll_count or 0),
        api_key=(api_key or "").strip(),
        render_js=bool(render_js),
    )

    log_queue: queue.Queue = queue.Queue()
    result_box: Dict[str, Any] = {"records": [], "error": None}
    logs: List[str] = [
        "=== ÖNİZLEME TESTİ (Yalnızca 1. Sayfa) ===" if preview_only else "=== TARAMA BAŞLATILDI ==="
    ]

    def _log_callback(msg: str):
        log_queue.put(msg)

    def _worker():
        try:
            result_box["records"] = run_scrape_job(cfg, log_fn=_log_callback)
        except Exception as exc:
            result_box["error"] = str(exc)
            log_queue.put(f"KRİTİK HATA: {exc}")
        finally:
            log_queue.put(None)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()

    yield "\n".join(logs), pd.DataFrame(), []

    while True:
        try:
            item = log_queue.get(timeout=0.25)
            if item is None:
                break
            logs.append(item)
            yield "\n".join(logs), gr.update(), gr.update()
        except queue.Empty:
            if not thread.is_alive():
                break

    thread.join()
    records = result_box["records"]
    if preview_only and len(records) > 5:
        shown_records = records[:5]
        logs.append(f"Önizleme tamamlandı: Sayfada {len(records)} kayıt bulundu, ilk 5 örnek gösteriliyor.")
    else:
        shown_records = records
        logs.append(f"İşlem tamamlandı! Toplam çekilen kayıt sayısı: {len(records)}")

    df = pd.DataFrame(shown_records) if shown_records else pd.DataFrame()
    yield "\n".join(logs), df, records


def on_start_scrape(*args):
    yield from _execute_scrape_stream(*args, preview_only=False)


def on_preview_scrape(*args):
    yield from _execute_scrape_stream(*args, preview_only=True)


def on_export_file(records, fmt, prefix):
    try:
        path = export_to_file(records, fmt=fmt, filename_prefix=prefix)
        return path, f"Dosya oluşturuldu ve exports klasörüne kaydedildi: {path}"
    except Exception as exc:
        return None, f"Dışa aktarma hatası: {exc}"


def on_export_mysql(records, host, port, user, password, database, table_name, if_exists):
    try:
        msg = export_to_mysql(
            records=records,
            host=host,
            port=int(port),
            user=user,
            password=password,
            database=database,
            table_name=table_name,
            if_exists=if_exists,
        )
        return msg
    except Exception as exc:
        return f"MySQL aktarım hatası: {exc}"


def build_ui() -> gr.Blocks:
    initial_favs = list_favorite_names()
    initial_card_choices = _card_dropdown_choices()
    initial_filter_choices = _filter_dropdown_choices()
    first_filter_val = initial_filter_choices[0][1] if initial_filter_choices else None

    with gr.Blocks(title="Web Scraper Studio") as demo:
        records_state = gr.State([])
        tooltips_json_box = gr.Textbox(value="", visible=False, elem_id="wss-tooltips-json")

        gr.Markdown("# Web Scraper Studio\nÇoklu motor destekli, favori şablonlu ve filtre tabanlı web kazıma aracı.")

        with gr.Tabs():
            # ==================== SEKME 1: TARAMA VE FAVORİLER ====================
            with gr.Tab("1. Tarama & Favori Siteler"):
                with gr.Row():
                    fav_dropdown = gr.Dropdown(
                        label="Kayıtlı Favori Sitelerim",
                        choices=initial_favs,
                        value=initial_favs[0] if initial_favs else None,
                        scale=3,
                    )
                    load_fav_btn = gr.Button("Favoriyi Yükle", variant="secondary", scale=1)
                    del_fav_btn = gr.Button("Favoriyi Sil", variant="stop", scale=1)

                with gr.Row():
                    fav_name_input = gr.Textbox(
                        label="Favori Adı (Kaydetmek / Güncellemek için)",
                        value="BooksToScrape Test",
                        placeholder="Örn: E-Ticaret Fiyat Takibi",
                        scale=3,
                    )
                    save_fav_btn = gr.Button("Mevcut Ayarları Favorilere Kaydet", variant="primary", scale=2)

                fav_status = gr.Markdown("")

                gr.Markdown("### Hedef Site ve Kazıma Motoru")
                with gr.Row():
                    url_input = gr.Textbox(
                        label="Hedef URL",
                        value="https://books.toscrape.com/",
                        placeholder="https://ornek-site.com/urunler",
                        scale=3,
                    )
                    engine_dropdown = gr.Dropdown(
                        label="Scraping Motoru (Ekol)",
                        choices=ENGINE_CHOICES,
                        value="bs4",
                        scale=2,
                    )

                # ---- KAPSAYICI KART SEÇİCİSİ (SEÇ VEYA YAZ + HOVER AÇIKLAMA + KAYDET) ----
                with gr.Row():
                    item_selector_input = gr.Dropdown(
                        label="Kapsayıcı Kart Seçicisi (Listeden seçin veya yeni kod yazıp Enter'a basın)",
                        choices=initial_card_choices,
                        value="article.product_pod",
                        allow_custom_value=True,
                        filterable=True,
                        scale=4,
                        elem_id="container-selector-dd",
                    )
                    item_selector_type = gr.Radio(
                        label="Kapsayıcı Tipi",
                        choices=["css", "xpath"],
                        value="css",
                        scale=1,
                    )

                item_selector_info = gr.Markdown(_format_card_info("article.product_pod"))

                with gr.Accordion("💾 Sık Kullanılan Kart Seçicisini Listeye Kaydet / Sil", open=False):
                    with gr.Row():
                        card_label_input = gr.Textbox(
                            label="Kart Kısa Adı",
                            placeholder="Örn: Emlak İlan Kartı",
                            scale=2,
                        )
                        card_desc_input = gr.Textbox(
                            label="Açıklama (Listede üzerine gelince görünür)",
                            placeholder="Örn: İlan listeleme sayfasındaki her bir daire kartını seçer.",
                            scale=3,
                        )
                    with gr.Row():
                        save_card_btn = gr.Button("💾 Mevcut Kart Seçicisini Listeye Kaydet", variant="primary", size="sm")
                        del_card_btn = gr.Button("🗑️ Seçili Kartı Listeden Sil", variant="stop", size="sm")
                    card_preset_status = gr.Markdown("")

                # Dinamik motor ayarları
                with gr.Group(visible=False) as browser_group:
                    gr.Markdown("**Tarayıcı Otomasyonu Ayarları (JS & Dinamik İçerik)**")
                    with gr.Row():
                        wait_selector_input = gr.Textbox(
                            label="Beklenecek CSS Seçicisi (Opsiyonel)",
                            placeholder="Örn: .product-list-loaded",
                        )
                        scroll_count_input = gr.Slider(
                            label="Sonsuz Kaydırma (Scroll) Sayısı",
                            minimum=0, maximum=20, step=1, value=0,
                        )

                # ScraperAPI ayarları
                with gr.Group(visible=False) as api_group:
                    gr.Markdown("**ScraperAPI Ayarları**")
                    with gr.Row():
                        api_key_input = gr.Textbox(
                            label="ScraperAPI Anahtarı",
                            type="password",
                            placeholder="API key buraya...",
                        )
                        render_js_checkbox = gr.Checkbox(
                            label="JavaScript İşle (render=true)",
                            value=True,
                        )

                # ---- VERİ FİLTRELERİ (HAZIR SEÇ VEYA YAZ + KAYDET + TABLO) ----
                gr.Markdown("### Veri Filtreleri (Çekilecek Sütunlar)")

                with gr.Row():
                    filter_preset_dd = gr.Dropdown(
                        label="Yaygın / Kayıtlı Veri Filtresi (Listeden seçin veya doğrudan 'Sütun|Seçici' yazın — üzerine gelince açıklama görünür)",
                        choices=initial_filter_choices,
                        value=first_filter_val,
                        allow_custom_value=True,
                        filterable=True,
                        scale=4,
                        elem_id="filter-preset-dd",
                    )
                    add_preset_btn = gr.Button("+ Tabloya Ekle", variant="primary", scale=1)
                    clear_filters_btn = gr.Button("Tabloyu Temizle", variant="secondary", scale=1)

                filter_preset_info = gr.Markdown(_format_filter_info(first_filter_val or ""))

                with gr.Accordion("💾 Özel Sütun / Filtre Oluştur ve Listeye Kaydet / Sil", open=False):
                    with gr.Row():
                        cf_col_name = gr.Textbox(
                            label="Sütun Adı",
                            placeholder="Örn: Yildiz",
                            scale=2,
                        )
                        cf_selector = gr.Dropdown(
                            label="Seçici (Seç veya Yaz)",
                            choices=COMMON_FIELD_SELECTORS,
                            value="",
                            allow_custom_value=True,
                            filterable=True,
                            scale=3,
                        )
                        cf_type = gr.Dropdown(
                            label="Tip",
                            choices=["css", "xpath"],
                            value="css",
                            scale=1,
                        )
                        cf_attr = gr.Dropdown(
                            label="Özellik",
                            choices=["text", "href", "src", "title", "alt", "data-id", "value"],
                            value="text",
                            allow_custom_value=True,
                            scale=1,
                        )
                        cf_clean = gr.Dropdown(
                            label="Temizleme",
                            choices=["trim", "number", "lower", "upper", "none"],
                            value="trim",
                            scale=1,
                        )
                    with gr.Row():
                        cf_preset_name = gr.Textbox(
                            label="Listedeki Şablon Adı (Opsiyonel)",
                            placeholder="Örn: GitHub Yıldız Sayısı (boşsa Sütun Adı kullanılır)",
                            scale=2,
                        )
                        cf_desc = gr.Textbox(
                            label="Açıklama (Listede üzerine gelince görünür)",
                            placeholder="Örn: Proje kartındaki yıldız sayısını saf sayı olarak çeker.",
                            scale=3,
                        )
                    with gr.Row():
                        cf_add_only_btn = gr.Button("+ Sadece Tabloya Ekle", variant="secondary", size="sm")
                        cf_save_add_btn = gr.Button("💾 Listeye Kaydet ve Tabloya Ekle", variant="primary", size="sm")
                        cf_del_preset_btn = gr.Button("🗑️ Seçili Filtreyi Listeden Sil", variant="stop", size="sm")
                    cf_status = gr.Markdown("")

                filters_df = gr.Dataframe(
                    headers=FILTER_HEADERS,
                    value=DEFAULT_FILTERS,
                    datatype=["str", "str", "str", "str", "str"],
                    row_count=(3, "dynamic"),
                    col_count=(5, "fixed"),
                    interactive=True,
                    label="Aktif Veri Filtreleri (Hücrelere tıklayarak doğrudan düzenleyebilirsiniz)",
                )
                add_row_btn = gr.Button("+ Boş Filtre Satırı Ekle", size="sm")

                with gr.Accordion("Sayfalama (Pagination), Hız Sınırlama ve Hata Yönetimi", open=False):
                    with gr.Row():
                        pagination_input = gr.Textbox(
                            label="'Sonraki Sayfa' Seçicisi (CSS veya XPath)",
                            value="li.next a",
                            placeholder="Örn: li.next a veya //a[@rel='next']",
                            scale=3,
                        )
                        max_pages_input = gr.Number(
                            label="Maksimum Sayfa Sayısı",
                            value=2, precision=0, minimum=1, scale=1,
                        )
                    with gr.Row():
                        delay_min_input = gr.Number(label="Min Bekleme (sn)", value=0.5, minimum=0.0)
                        delay_max_input = gr.Number(label="Max Bekleme (sn)", value=1.5, minimum=0.0)
                        max_retries_input = gr.Number(label="Hata Tekrar Deneme", value=3, precision=0, minimum=1)

                with gr.Row():
                    preview_btn = gr.Button("Hızlı Önizleme (İlk Sayfa - 5 Kayıt)", variant="secondary")
                    scrape_btn = gr.Button("Taramayı Başlat", variant="primary")

                live_logs = gr.Textbox(
                    label="Canlı İşlem Logları",
                    lines=8,
                    max_lines=15,
                    interactive=False,
                )
                live_preview_table = gr.Dataframe(
                    label="Çekilen Veriler (Anlık Tablo)",
                    interactive=False,
                )

            # ==================== SEKME 2: DIŞA AKTARMA ====================
            with gr.Tab("2. Dışa Aktarma (CSV / Excel / JSON / MySQL)"):
                gr.Markdown("### Dosya Olarak Dışa Aktar (Kaydet ve İndir)")
                with gr.Row():
                    export_fmt = gr.Radio(
                        label="Dosya Biçimi",
                        choices=[("Excel (.xlsx)", "excel"), ("CSV (.csv)", "csv"), ("JSON (.json)", "json")],
                        value="excel",
                    )
                    export_prefix = gr.Textbox(
                        label="Dosya Adı Ön Eki",
                        value="kazinan_veriler",
                    )
                export_btn = gr.Button("Dosyayı Oluştur", variant="primary")
                export_status = gr.Markdown("")
                download_file = gr.File(label="İndirilebilir Dosya")

                gr.Markdown("---\n### Doğrudan MySQL Veritabanına Aktar")
                with gr.Row():
                    mysql_host = gr.Textbox(label="MySQL Host", placeholder="örn: 127.0.0.1 veya db.sunucu.com")
                    mysql_port = gr.Number(label="Port", value=3306, precision=0)
                    mysql_db = gr.Textbox(label="Veritabanı Adı", placeholder="scraper_db")
                with gr.Row():
                    mysql_user = gr.Textbox(label="Kullanıcı Adı")
                    mysql_pass = gr.Textbox(label="Şifre", type="password")
                    mysql_table = gr.Textbox(label="Hedef Tablo Adı", value="scraped_items")
                    mysql_mode = gr.Radio(
                        label="Tablo Varsa",
                        choices=["append", "replace"],
                        value="append",
                    )
                mysql_btn = gr.Button("MySQL'e Aktar", variant="secondary")
                mysql_status = gr.Markdown("")

            # ==================== SEKME 3: REHBER ====================
            with gr.Tab("3. Hızlı Filtre Rehberi"):
                gr.Markdown("""
### Yeni Şablon Sistemi Nasıl Kullanılır?
* **Kapsayıcı Kart Seçicisi:** Listeden yaygın bir kart seçebilir (fareyle üstüne geldiğinizde açıklaması görünür) ya da kendi CSS/XPath kodunuzu yazıp **Enter**'a basabilirsiniz. Sık kullandığınız kartları altındaki **Kaydet** panelinden kalıcı listeye ekleyebilirsiniz (yıldızlı `★` olarak en üstte görünür).
* **Veri Filtreleri:** Hazır şablonlardan tek tıkla tabloya sütun ekleyebilir veya doğrudan `SütunAdı|Seçici` yazıp ekleyebilirsiniz. Kendi sık kullandığınız filtreleri **Özel Sütun / Filtre Oluştur ve Listeye Kaydet** panelinden kalıcı hale getirebilirsiniz.

### Temizleme Kuralları
* `trim`: Gereksiz boşlukları ve satır atlamalarını temizler.
* `number`: Para birimi ve metinleri atıp saf sayıya çevirir (`1.499,90 TL` → `1499.90`).
* `lower` / `upper`: Tüm metni küçük/büyük harfe çevirir.
* `none`: Ham metni dokunmadan bırakır.
                """)

        # ==================== OLAY BAĞLANTILARI ====================
        demo.load(fn=_build_tooltips_json, outputs=[tooltips_json_box])
        tooltips_json_box.change(fn=None, inputs=[tooltips_json_box], js=TOOLTIP_BIND_JS)

        engine_dropdown.change(
            fn=on_engine_change,
            inputs=[engine_dropdown],
            outputs=[browser_group, api_group],
        )

        # Kapsayıcı kart seçicisi olayları
        item_selector_input.change(
            fn=on_card_selector_change,
            inputs=[item_selector_input],
            outputs=[item_selector_type, item_selector_info, card_label_input, card_desc_input],
        )
        save_card_btn.click(
            fn=on_save_card_preset,
            inputs=[item_selector_input, item_selector_type, card_label_input, card_desc_input],
            outputs=[item_selector_input, item_selector_info, card_preset_status, tooltips_json_box],
        )
        del_card_btn.click(
            fn=on_delete_card_preset,
            inputs=[item_selector_input],
            outputs=[item_selector_input, item_selector_info, card_preset_status, tooltips_json_box],
        )

        # Veri filtresi şablon olayları
        filter_preset_dd.change(
            fn=on_filter_preset_change,
            inputs=[filter_preset_dd],
            outputs=[
                filter_preset_info, cf_col_name, cf_selector, cf_type,
                cf_attr, cf_clean, cf_preset_name, cf_desc,
            ],
        )
        add_preset_btn.click(
            fn=on_add_preset_to_table,
            inputs=[filter_preset_dd, filters_df],
            outputs=[filters_df, cf_status],
        )
        clear_filters_btn.click(
            fn=on_clear_filters,
            outputs=[filters_df, cf_status],
        )
        cf_add_only_btn.click(
            fn=on_add_custom_filter,
            inputs=[cf_col_name, cf_selector, cf_type, cf_attr, cf_clean, filters_df],
            outputs=[filters_df, cf_status],
        )
        cf_save_add_btn.click(
            fn=on_save_and_add_filter,
            inputs=[cf_preset_name, cf_col_name, cf_selector, cf_type, cf_attr, cf_clean, cf_desc, filters_df],
            outputs=[filter_preset_dd, filter_preset_info, filters_df, cf_status, tooltips_json_box],
        )
        cf_del_preset_btn.click(
            fn=on_delete_filter_preset,
            inputs=[filter_preset_dd],
            outputs=[filter_preset_dd, filter_preset_info, cf_status, tooltips_json_box],
        )

        add_row_btn.click(fn=on_add_filter_row, inputs=[filters_df], outputs=[filters_df])

        # Favoriler
        load_fav_btn.click(
            fn=on_load_favorite,
            inputs=[fav_dropdown],
            outputs=[
                fav_name_input, url_input, engine_dropdown,
                item_selector_input, item_selector_type, item_selector_info,
                filters_df, pagination_input, max_pages_input, delay_min_input,
                delay_max_input, max_retries_input,
                browser_group, api_group, fav_status,
            ],
        )
        save_fav_btn.click(
            fn=on_save_favorite,
            inputs=[
                fav_name_input, url_input, engine_dropdown,
                item_selector_input, item_selector_type, filters_df,
                pagination_input, max_pages_input, delay_min_input,
                delay_max_input, max_retries_input,
            ],
            outputs=[fav_dropdown, fav_status],
        )
        del_fav_btn.click(
            fn=on_delete_favorite,
            inputs=[fav_dropdown],
            outputs=[fav_dropdown, fav_status],
        )

        # Tarama
        scrape_inputs = [
            url_input, engine_dropdown, item_selector_input, item_selector_type,
            filters_df, pagination_input, max_pages_input, delay_min_input,
            delay_max_input, max_retries_input, wait_selector_input,
            scroll_count_input, api_key_input, render_js_checkbox,
        ]
        preview_btn.click(
            fn=on_preview_scrape,
            inputs=scrape_inputs,
            outputs=[live_logs, live_preview_table, records_state],
        )
        scrape_btn.click(
            fn=on_start_scrape,
            inputs=scrape_inputs,
            outputs=[live_logs, live_preview_table, records_state],
        )

        # Dışa aktarma
        export_btn.click(
            fn=on_export_file,
            inputs=[records_state, export_fmt, export_prefix],
            outputs=[download_file, export_status],
        )
        mysql_btn.click(
            fn=on_export_mysql,
            inputs=[
                records_state, mysql_host, mysql_port, mysql_user,
                mysql_pass, mysql_db, mysql_table, mysql_mode,
            ],
            outputs=[mysql_status],
        )

    return demo


if __name__ == "__main__":
    app = build_ui()
    app.launch(share=True)
