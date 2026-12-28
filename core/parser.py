from typing import List, Dict, Optional, Any
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from lxml import html as lxml_html
from core.cleaner import clean_value


def _extract_from_bs4(node: Any, selector: str, attribute: str, base_url: str) -> List[str]:
    elements = node.select(selector)
    results = []
    for el in elements:
        if attribute == "text" or not attribute:
            val = el.get_text(" ", strip=True)
        else:
            val = el.get(attribute, "")
            if isinstance(val, list):
                val = " ".join(val)
            if attribute in ("href", "src") and val:
                val = urljoin(base_url, val)
        results.append(val)
    return results


def _extract_from_lxml(node: Any, xpath_expr: str, attribute: str, base_url: str) -> List[str]:
    # Kapsayıcı düğüm içinde çalışırken '//' tüm dokümanı arar; göreceli arama için './/' kullan
    expr = xpath_expr.strip()
    if expr.startswith("//") and node.getparent() is not None:
        expr = "." + expr

    elements = node.xpath(expr)
    results = []
    for el in elements:
        if isinstance(el, str):
            val = el
        elif attribute == "text" or not attribute:
            val = " ".join(el.itertext()).strip()
        else:
            val = el.attrib.get(attribute, "")
            if attribute in ("href", "src") and val:
                val = urljoin(base_url, val)
        results.append(val)
    return results


def parse_html(
    html_content: str,
    base_url: str,
    filters: List[Dict[str, Any]],
    item_selector: str = "",
    item_selector_type: str = "css",
) -> List[Dict[str, str]]:
    """
    HTML içeriğinden kullanıcı filtrelerine göre yapılandırılmış kayıt listesi çıkarır.
    Her filtre şu anahtarları bekler: name, selector, selector_type, attribute, clean_mode
    """
    if not html_content or not filters:
        return []

    soup = BeautifulSoup(html_content, "lxml")
    tree = lxml_html.fromstring(html_content)

    # 1. Kapsayıcı seçici (örn. ürün kartı / haber kutusu) tanımlandıysa her kart 1 satırdır
    if item_selector and item_selector.strip():
        records = []
        if item_selector_type == "xpath":
            containers_lxml = tree.xpath(item_selector.strip())
            for node in containers_lxml:
                row = {}
                node_html = lxml_html.tostring(node, encoding="unicode")
                node_soup = BeautifulSoup(node_html, "lxml")
                for f in filters:
                    col = f["name"]
                    sel = f["selector"].strip()
                    sel_type = f.get("selector_type", "css").lower()
                    attr = f.get("attribute", "text").strip()
                    clean_mode = f.get("clean_mode", "trim")

                    if sel_type == "xpath":
                        vals = _extract_from_lxml(node, sel, attr, base_url)
                    else:
                        vals = _extract_from_bs4(node_soup, sel, attr, base_url)
                    raw_val = vals[0] if vals else ""
                    row[col] = clean_value(raw_val, clean_mode)
                if any(row.values()):
                    records.append(row)
        else:
            containers_bs4 = soup.select(item_selector.strip())
            for node in containers_bs4:
                row = {}
                node_lxml = None
                for f in filters:
                    col = f["name"]
                    sel = f["selector"].strip()
                    sel_type = f.get("selector_type", "css").lower()
                    attr = f.get("attribute", "text").strip()
                    clean_mode = f.get("clean_mode", "trim")

                    if sel_type == "xpath":
                        if node_lxml is None:
                            node_lxml = lxml_html.fromstring(str(node))
                        vals = _extract_from_lxml(node_lxml, sel, attr, base_url)
                    else:
                        vals = _extract_from_bs4(node, sel, attr, base_url)
                    raw_val = vals[0] if vals else ""
                    row[col] = clean_value(raw_val, clean_mode)
                if any(row.values()):
                    records.append(row)
        return records

    # 2. Kapsayıcı seçici boşsa tüm sayfadan sütun bazlı çekip satırlara hizala
    columns_data: Dict[str, List[str]] = {}
    max_len = 0
    for f in filters:
        col = f["name"]
        sel = f["selector"].strip()
        sel_type = f.get("selector_type", "css").lower()
        attr = f.get("attribute", "text").strip()
        clean_mode = f.get("clean_mode", "trim")

        if sel_type == "xpath":
            vals = _extract_from_lxml(tree, sel, attr, base_url)
        else:
            vals = _extract_from_bs4(soup, sel, attr, base_url)

        cleaned = [clean_value(v, clean_mode) for v in vals]
        columns_data[col] = cleaned
        max_len = max(max_len, len(cleaned))

    records = []
    for i in range(max_len):
        row = {col: (vals[i] if i < len(vals) else "") for col, vals in columns_data.items()}
        records.append(row)
    return records


def extract_next_page_url(
    html_content: str,
    current_url: str,
    pagination_selector: str,
) -> Optional[str]:
    """'Sonraki Sayfa' bağlantısının tam URL'sini (CSS veya XPath ile) bulur."""
    if not html_content or not pagination_selector or not pagination_selector.strip():
        return None

    sel = pagination_selector.strip()
    href = None

    # XPath gibi başlıyorsa (// veya / veya ./) lxml ile, değilse CSS ile ara
    if sel.startswith(("/", "./", "(")):
        tree = lxml_html.fromstring(html_content)
        matches = tree.xpath(sel)
        if matches:
            first = matches[0]
            href = first if isinstance(first, str) else first.attrib.get("href")
    else:
        soup = BeautifulSoup(html_content, "lxml")
        el = soup.select_one(sel)
        if el:
            href = el.get("href")

    return urljoin(current_url, href) if href else None
