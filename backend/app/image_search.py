"""从公开 Web 检索与课文主题相关的高清横幅配图。"""
import html
import json
import re
import httpx

UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
BAD_DOMAINS = ('baidu.com', 'bdstatic.com', 'zhimg.com', 'sinaimg.cn', 'csdnimg.cn', '51miz.com', 'ibaotu.com', 'tukuppt.com', 'nipic.com', 'vcg.com', '58pic.com', 'ooopic.com')


def _clean_title(title: str) -> str:
    # 去掉题号、书名号及冒号后的副标题，保留核心课文名
    t = re.split(r'[·：:|｜]', title)[0]
    t = re.sub(r'^[0-9０-９\s*＊、.．]+', '', t)
    t = t.replace('《', '').replace('》', '').strip()
    return t or title.strip()


def _core_subject(clean: str) -> str:
    # 去掉常见修饰语（如“富饶的”“美丽的”），提高图库主体匹配精准度
    s = re.sub(r'^(富饶的|美丽的|可爱的|神奇的|难忘的|多彩的|迷人的|秋天的)', '', clean).strip()
    return s if len(s) >= 2 else clean


def _search_bing(query: str, keyword: str, offset: int = 0) -> list[dict]:
    resp = httpx.get(
        'https://cn.bing.com/images/async',
        params={'q': query, 'first': max(0, offset * 3), 'count': 20, 'qft': '+filterui:aspect-wide+filterui:imagesize-large', 'mmasync': 1},
        headers={'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'},
        timeout=6.0,
        follow_redirects=True,
    )
    resp.raise_for_status()
    matched, fallback = [], []
    # 解析 Bing 图片元数据 JSON（含 murl 与标题 t）
    for raw in re.findall(r'm="(\{[^"]+?\})"', resp.text):
        try:
            item = json.loads(html.unescape(raw))
        except Exception:
            continue
        url = (item.get('murl') or '').strip()
        if not url.startswith('https://'):
            continue
        if any(b in url.lower() for b in BAD_DOMAINS):
            continue
        if not re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', url, re.I):
            continue
        title = (item.get('t') or '').strip()
        rec = {'url': url, 'title': title, 'source': 'Bing 图片'}
        # 优先保留标题包含课文主体关键词的图片，避免无关风景图
        if keyword and keyword in title:
            matched.append(rec)
        else:
            fallback.append(rec)
    return matched + fallback


def _search_wikimedia(query: str) -> list[dict]:
    resp = httpx.get(
        'https://commons.wikimedia.org/w/api.php',
        params={
            'action': 'query', 'generator': 'search', 'gsrsearch': query,
            'gsrnamespace': 6, 'gsrlimit': 8, 'prop': 'imageinfo',
            'iiprop': 'url|size', 'iiurlwidth': 1200, 'format': 'json',
        },
        headers={'User-Agent': 'ZhixingKeban/1.0 (education lesson planner)'},
        timeout=6.0,
        follow_redirects=True,
    )
    resp.raise_for_status()
    pages = (resp.json().get('query') or {}).get('pages') or {}
    results = []
    for p in pages.values():
        infos = p.get('imageinfo') or []
        if not infos:
            continue
        info = infos[0]
        w, h = info.get('width') or 0, info.get('height') or 0
        url = info.get('thumburl') or info.get('url') or ''
        if url.startswith('https://') and w >= h and re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', url, re.I):
            results.append({'url': url, 'title': p.get('title', '').replace('File:', ''), 'source': 'Wikimedia Commons'})
    return results


def fetch_lesson_image(title: str, offset: int = 0) -> dict | None:
    """按课文标题联网检索一张适合嵌入教案的横幅情境图，失败时返回 None。"""
    clean = _clean_title(title)
    if not clean:
        return None
    subject = _core_subject(clean)
    candidates: list[dict] = []
    for q in (subject, clean):
        try:
            candidates = _search_bing(q, keyword=subject[:2], offset=offset)
            if candidates:
                break
        except Exception:
            continue
    if not candidates:
        try:
            candidates = _search_wikimedia(subject)
        except Exception:
            candidates = []
    if not candidates:
        return None
    # 从 offset 开始挑选第一张可稳定加载的真实图片 URL
    n = len(candidates)
    for i in range(min(n, 6)):
        picked = candidates[(offset + i) % n]
        try:
            hr = httpx.head(picked['url'], headers={'User-Agent': UA}, timeout=3.5, follow_redirects=True)
            ct = hr.headers.get('content-type', '')
            if hr.status_code == 200 and ct.startswith('image/'):
                return {
                    'url': picked['url'],
                    'caption': f'《{clean}》情境配图',
                    'source': picked['source'],
                }
        except Exception:
            continue
    picked = candidates[offset % n]
    return {
        'url': picked['url'],
        'caption': f'《{clean}》情境配图',
        'source': picked['source'],
    }
