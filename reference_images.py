"""Project reference boards and an optional, isolated, user-login browser.

Only rendered artwork links/thumbnails are collected. No private endpoints, cookies
export, artwork interpretation, model calls, or reference files in delivery ZIPs.
"""
import base64
import hashlib
import io
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit, urljoin

from PIL import Image
from app import ident, now
from web_sources import PinnedHTTPS, public_target, read_page, pixiv_embed

PLATFORMS = {'pinterest': 'https://www.pinterest.com/', 'pixiv': 'https://www.pixiv.net/'}
MAX_THUMBNAIL = 3 * 1024 * 1024


def validate_capture(payload):
    """Treat browser exports as untrusted candidates, never as verified evidence."""
    if not isinstance(payload, dict) or payload.get('format') != 'artflow-reference-capture' or type(payload.get('version')) is not int or payload['version'] != 1:
        raise ValueError('请选择 ArtFlow 采集扩展导出的参考文件。')
    if set(payload) - {'format', 'version', 'items', 'page_url', 'query'}:
        raise ValueError('采集文件包含不支持的字段。')
    rows = payload.get('items')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 48:
        raise ValueError('每次请导入 1–48 张参考图片。')
    cards, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or set(row) - {'url', 'preview_url', 'title'}:
            raise ValueError('采集文件中的图片记录无效。')
        platform, url = artwork_url(row.get('url'))
        preview = row.get('preview_url')
        title = row.get('title', '')
        if not isinstance(preview, str) or not thumbnail_url(preview, platform, url) or not isinstance(title, str) or len(title) > 250:
            raise ValueError('采集图片必须来自对应平台的图片 CDN，标题最多 250 字。')
        if url not in seen:
            seen.add(url)
            cards.append({'url': url, 'platform': platform, 'preview_url': preview, 'title': title})
    query = payload.get('query', '')
    if not isinstance(query, str) or len(query) > 250:
        raise ValueError('搜索词长度应为 2–250 字。')
    # page_url is never requested or persisted. It is not an authority to fetch.
    return cards, query


def artwork_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('请填写 Pinterest Pin 或 Pixiv 作品的 HTTPS 链接。')
    p = urlsplit(url)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443):
        raise ValueError('作品链接必须是公开 HTTPS 地址。')
    for platform, host, pattern in [('pinterest', 'pinterest.com', r'/pin/(\d+)/?'),
                                    ('pixiv', 'pixiv.net', r'/(?:en/)?artworks/(\d+)/?')]:
        match = re.fullmatch(pattern, p.path)
        if p.hostname in (host, 'www.' + host) and match:
            path = 'pin/' if platform == 'pinterest' else 'artworks/'
            return platform, PLATFORMS[platform] + path + match[1] + ('/' if platform == 'pinterest' else '')
    raise ValueError('请使用具体作品页链接，而不是首页、图板或搜索页面。')


def thumbnail_url(url, platform, source_url=None):
    try:
        if platform=='pixiv' and pixiv_embed(url, source_url):return True
        p = urlsplit(url)
        domain = {'pinterest': 'pinimg.com', 'pixiv': 'pximg.net', 'commons': 'wikimedia.org'}[platform]
        return (p.scheme == 'https' and not p.username and not p.password and
                p.port in (None, 443) and (p.hostname or '').endswith('.' + domain) and
                len(url) <= 2048)
    except (ValueError, KeyError, TypeError):
        return False


def normalize_cards(rows, platform):
    cards, seen = [], set()
    for row in rows[:100]:
        try:
            source_platform, url = artwork_url(row.get('url'))
        except (ValueError, TypeError):
            continue
        preview = row.get('preview_url', '')
        if source_platform != platform or url in seen or not thumbnail_url(preview, platform, url):
            continue
        seen.add(url)
        cards.append({'url': url, 'platform': platform, 'preview_url': preview,
                      'title': str(row.get('title') or '未命名参考')[:250]})
        if len(cards) == 24:
            break
    return cards


def fetch_thumbnail(url, platform, source_url):
    """Bounded, DNS-pinned image fetch. Every redirect must remain on its CDN."""
    for _ in range(4):
        if not thumbnail_url(url, platform, source_url):
            raise ValueError('图片地址不是该平台的缩略图来源。')
        target, address = public_target(url)
        conn = PinnedHTTPS(target.hostname, address)
        try:
            path = target.path + ('?' + target.query if target.query else '')
            conn.request('GET', path, headers={'User-Agent': 'ArtFlow/0.3 reference thumbnail',
                         'Accept': 'image/jpeg,image/png,image/webp', 'Accept-Encoding': 'identity',
                         'Referer': source_url})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                url = urljoin(url, response.getheader('Location', ''))
                continue
            if response.status != 200:
                raise ValueError('原站暂不允许读取缩略图。')
            if response.getheader('Content-Type', '').split(';')[0].lower() not in ('image/jpeg', 'image/png', 'image/webp'):
                raise ValueError('缩略图格式不受支持。')
            raw = response.read(MAX_THUMBNAIL + 1)
            if len(raw) > MAX_THUMBNAIL:
                raise ValueError('缩略图超过大小上限。')
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in ('JPEG', 'PNG', 'WEBP') or im.width * im.height > 12_000_000:
                    raise ValueError('缩略图尺寸或格式不受支持。')
                im.verify()
            return raw
        finally:
            conn.close()
    raise ValueError('缩略图重定向次数超出上限。')


# Selects only visible image-bearing artwork anchors, never forms or account data.
CARD_SCRIPT = """anchors => anchors.map(a => {
 const img = a.querySelector('img');
 if (!img || img.getBoundingClientRect().width < 40) return null;
 return {url:a.href, preview_url:img.currentSrc || img.src,
         title:img.alt || a.getAttribute('aria-label') || a.textContent.trim()};
}).filter(Boolean)"""


class ReferenceBrowser:
    def __init__(self, directory):
        self.directory = directory
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='artflow-reference')
        self.gate = threading.Lock()
        self.driver = None
        self.contexts = {}
        self.pages = {}

    def call(self, operation, *args):
        if not self.gate.acquire(blocking=False):
            raise ValueError('参考浏览器正在处理上一个操作，请稍后再试。')
        try:
            return self.executor.submit(operation, *args).result()
        except ValueError:
            raise
        except Exception as exc:
            # Browser errors can contain account URLs; don't expose raw details.
            raise ValueError('参考浏览器连接已中断，请重新连接后再试。') from exc
        finally:
            self.gate.release()

    def _context(self, platform):
        context = self.contexts.get(platform)
        if context is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:
                raise ValueError('请先安装图片搜索组件：参见 README 的独立浏览器连接。') from exc
            if self.driver is None:
                self.driver = sync_playwright().start()
            self.directory.mkdir(parents=True, exist_ok=True)
            try:
                context = self.driver.chromium.launch_persistent_context(
                    str(self.directory / platform), headless=False, accept_downloads=False,
                    viewport={'width': 1100, 'height': 850}, timeout=20000)
            except Exception as exc:
                raise ValueError('参考浏览器无法启动。请安装 Chromium，或关闭占用该独立登录目录的窗口后重试。') from exc
            self.contexts[platform] = context
            context.on('close', lambda *_: self.contexts.pop(platform, None))
        return context

    def open(self, platform):
        if platform not in PLATFORMS:
            raise ValueError('无效的参考平台。')
        context = self._context(platform)
        page = self.pages.get(platform)
        if page is None or page.is_closed():
            page = context.pages[0] if context.pages else context.new_page()
            self.pages[platform] = page
        try:
            page.goto(PLATFORMS[platform], wait_until='domcontentloaded', timeout=25000)
            page.bring_to_front()
        except Exception as exc:
            raise ValueError('原站暂时无法打开，请检查独立窗口中的提示。') from exc
        return {'status': 'opened', 'message': '已打开独立浏览器。请自行登录；完成后回到这里搜索。打开窗口不代表已登录。'}

    def search(self, query, platform):
        # Do not open a login browser on an unrequested background page load.
        if platform not in self.contexts:
            return [], '请先点击“连接 ' + platform.title() + '”，在独立窗口登录后重试。'
        page = self.pages.get(platform)
        context = self.contexts[platform]
        if page is None or page.is_closed():
            page = context.new_page()
            self.pages[platform] = page
        url = (PLATFORMS[platform] + 'search/pins/?q=' + quote(query) if platform == 'pinterest'
               else PLATFORMS[platform] + 'tags/' + quote(query, safe='') + '/artworks')
        selector = 'a[href*="/pin/"]' if platform == 'pinterest' else 'a[href*="/artworks/"]'
        try:
            page.goto(url, wait_until='domcontentloaded', timeout=25000)
            # Bounded wait for the site's own public rendered search results.
            page.wait_for_function("selector => [...document.querySelectorAll(selector)].some(a => a.querySelector('img')?.naturalWidth > 40)", arg=selector, timeout=15000)
            cards = normalize_cards(page.locator(selector).evaluate_all(CARD_SCRIPT), platform)
        except Exception:
            return [], '未能读取搜索图片。请查看独立窗口，完成登录或原站要求后重试；也可能暂时没有匹配结果。'
        return cards, '' if cards else '当前页面没有可读取的作品图片，请检查关键词或独立窗口中的提示。'

    def close(self):
        for context in list(self.contexts.values()):
            context.close()
        self.contexts.clear()
        self.pages.clear()
        if self.driver:
            self.driver.stop()
            self.driver = None
        return {'status': 'closed', 'message': '连接窗口已关闭，登录资料保留在本机。'}

    def shutdown(self):
        try:
            self.executor.submit(self.close).result(timeout=15)
        finally:
            self.executor.shutdown(wait=False, cancel_futures=True)


class ReferenceService:
    def __init__(self, store, browser=None, thumbnail_fetcher=fetch_thumbnail):
        self.store = store
        self.browser = browser or ReferenceBrowser(store.root / 'reference-browser')
        self.thumbnail_fetcher = thumbnail_fetcher
        self.cache = store.root / 'reference-thumbnails'
        self.cache.mkdir(exist_ok=True)

    def save_cards(self, pid, cards, query, local_raw=None):
        saved, warnings = [], []
        def cache_card(card):
            try:
                raw = local_raw if local_raw is not None else self.thumbnail_fetcher(card['preview_url'], card['platform'], card['url'])
                key = hashlib.sha256(raw).hexdigest()
                dest = self.cache / key
                if not dest.exists():
                    dest.write_bytes(raw)
                return {**card, 'thumbnail': key}, ''
            except Exception:
                return {**card, 'thumbnail': ''}, '有图片被原站限制读取；保留原始来源，预览可能暂不可用。'
        with ThreadPoolExecutor(max_workers=4) as pool:
            cached = list(pool.map(cache_card, cards))
        with self.store.lock, self.store.db() as db:
            self.store.require(db, 'projects', pid)
            for card, warning in cached:
                if warning and warning not in warnings:
                    warnings.append(warning)
                row = db.execute('SELECT id FROM reference_images WHERE project=? AND url=?', (pid, card['url'])).fetchone()
                key = row['id'] if row else ident()
                db.execute('''INSERT INTO reference_images(id,project,platform,url,title,preview_url,thumbnail,query,created)
                              VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(project,url) DO UPDATE SET
                              title=excluded.title,preview_url=excluded.preview_url,
                              thumbnail=excluded.thumbnail,query=excluded.query''',
                           (key, pid, card['platform'], card['url'], card['title'], card['preview_url'], card['thumbnail'], query, now()))
                saved.append(key)
        return saved, warnings

    def run(self, data, action):
        pid = data.get('project')
        with self.store.db() as db:
            self.store.require(db, 'projects', pid)
        if action == 'reference-browser':
            if data.get('operation') == 'close':
                return self.browser.call(self.browser.close)
            if data.get('operation') != 'open':
                raise ValueError('无效的浏览器操作。')
            return self.browser.call(self.browser.open, data.get('platform'))
        local_raw = None
        if action == 'reference-save-candidate':
            with self.store.db() as db:
                run = self.store.require(db, 'research_runs', data.get('run_id'))
                if run['project'] != pid or run['mode'] != 'reference':
                    raise ValueError('Reference search belongs to another project.')
                result = json.loads(run['result'])
            source = result.get('sources', {}).get(data.get('source_id'), {})
            url, preview = source.get('url', ''), source.get('preview_url', '')
            if not (source.get('read') or source.get('preview_origin') == 'search_index') or not preview:
                raise ValueError('This candidate has no available image preview.')
            host = urlsplit(url).hostname
            if host == 'commons.wikimedia.org' and urlsplit(url).path.startswith('/wiki/File:'):
                platform = 'commons'
            else:
                platform, url = artwork_url(url)
            if not thumbnail_url(preview, platform, url):
                raise ValueError('The preview does not match the source platform.')
            cards = [{'url': url, 'preview_url': preview, 'platform': platform,
                      'title': source.get('preview_title') or source.get('title', '')}]
            query, issues = run['task'], []
        elif action == 'reference-local':
            encoded = data.get('image', '')
            if not isinstance(encoded, str) or len(encoded) > 4 * 1024 * 1024:
                raise ValueError('Reference image must be at most 3 MB.')
            try:
                local_raw = base64.b64decode(encoded, validate=True)
                with Image.open(io.BytesIO(local_raw)) as im:
                    if im.format not in ('JPEG', 'PNG', 'WEBP') or im.width * im.height > 12_000_000:
                        raise ValueError('Use a PNG, JPEG or WebP image up to 12 megapixels.')
                    im.verify()
            except Exception as exc:
                raise ValueError('Invalid reference image. Use PNG, JPEG or WebP.') from exc
            key = hashlib.sha256(local_raw).hexdigest()
            cards = [{'url': '/reference-image/' + key, 'preview_url': '/reference-image/' + key,
                      'platform': 'local', 'title': str(data.get('title') or 'Reference')[:250]}]
            query, issues = 'Local image', []
        elif action == 'reference-batch':
            cards, query = validate_capture(data.get('capture'))
            query = query or 'Browser import'
            issues = []
        elif action == 'reference-import':
            platform, url = artwork_url(data.get('url'))
            page = read_page(url)
            cards = normalize_cards([{'url': url, 'title': page['preview_title'], 'preview_url': page['preview_url']}], platform)
            if not cards:
                raise ValueError('未找到应用支持的公开预览；可能是访问限制或预览格式暂不兼容。请查看原作，或使用图片导入。')
            query = url
            issues = []
        else:
            query = self.store.clean(data.get('query'), 250)
            if len(query) < 2:
                raise ValueError('请输入至少两个字符的搜索词。')
            preference = data.get('preference', 'preferred')
            if preference not in ('preferred', 'pinterest', 'pixiv'):
                raise ValueError('无效的参考平台。')
            cards, issues = [], []
            for platform in PLATFORMS if preference == 'preferred' else [preference]:
                found, issue = self.browser.call(self.browser.search, query, platform)
                cards.extend(found)
                if issue:
                    issues.append(platform.title() + '：' + issue)
        ids, warnings = self.save_cards(pid, cards, query, local_raw)
        issues.extend(warnings)
        result = {'status': 'completed' if ids and not issues else 'partial' if ids else 'empty',
                  'count': len(ids), 'ids': ids, 'issues': issues, 'query': query,
                  'method': 'browser-import' if action == 'reference-batch' else action}
        with self.store.lock, self.store.db() as db:
            db.execute('INSERT INTO reference_searches VALUES(?,?,?,?,?)', (ident(), pid, query, json.dumps(result, ensure_ascii=False), now()))
            self.store.event(db, pid, 'reference_images_saved', str(len(ids)))
        return result

    def image(self, key):
        if not re.fullmatch(r'[a-f0-9]{64}', key):
            raise ValueError('无效的缩略图。')
        with self.store.db() as db:
            if not db.execute('SELECT 1 FROM reference_images WHERE thumbnail=?', (key,)).fetchone():
                raise ValueError('缩略图不存在。')
        raw = (self.cache / key).read_bytes()
        with Image.open(io.BytesIO(raw)) as im:
            mime = Image.MIME[im.format]
        return raw, mime
