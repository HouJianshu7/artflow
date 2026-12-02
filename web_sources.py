"""Bounded public HTTPS retrieval with DNS pinning and per-redirect validation."""
import hashlib
import http.client
import ipaddress
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, quote, parse_qsl
import xml.etree.ElementTree as ET

MAX_BYTES = 1_500_000


def public_target(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('网页地址无效。')
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None,443):
        raise ValueError('只允许不含登录信息的公开 HTTPS 网页。')
    if any(ord(c)<33 for c in url) or parsed.hostname.lower() in ('localhost','metadata.google.internal'):
        raise ValueError('禁止本机或内部网络地址。')
    answers = socket.getaddrinfo(parsed.hostname,443,type=socket.SOCK_STREAM)
    addresses = list(dict.fromkeys(a[4][0] for a in answers))
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError('禁止私有、保留或本机网络地址。')
    return parsed, addresses[0]


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=12, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address,443),self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock,server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def fetch(url):
    for _ in range(4):
        target, address = public_target(url)
        connection = PinnedHTTPS(target.hostname,address)
        try:
            path = target.path or '/'
            if target.query:
                path += '?'+target.query
            connection.request('GET',path,headers={'User-Agent':'ArtFlow/0.2 educational source reader',
                                                  'Accept':'text/html,application/rss+xml,application/xml,text/plain',
                                                  'Accept-Encoding':'identity'})
            response = connection.getresponse()
            if response.status in (301,302,303,307,308):
                location=response.getheader('Location')
                if not location:
                    raise ValueError('重定向缺少地址。')
                url=urljoin(url,location)
                continue
            if response.status != 200:
                raise ValueError(f'网页读取失败（HTTP {response.status}）。')
            mime=(response.getheader('Content-Type') or '').lower()
            if not any(t in mime for t in ('text/html','text/plain','application/xml','text/xml','application/rss+xml','application/xhtml+xml')):
                raise ValueError('当前只读取网页文字，不下载二进制素材或 PDF。')
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise ValueError('网页超过读取上限。')
            match=re.search(r'charset=["\s]*([\w-]+)',mime)
            charset=match.group(1) if match else 'utf-8'
            try:
                body=raw.decode(charset,errors='replace')
            except LookupError:
                body=raw.decode('utf-8',errors='replace')
            return url,body,hashlib.sha256(raw).hexdigest()
        finally:
            connection.close()
    raise ValueError('重定向次数超出上限。')


class TextPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.skip=0
        self.links=[]
        self.metadata={}
    def handle_starttag(self,tag,attrs):
        if tag=='meta':
            values=dict(attrs)
            key=(values.get('property') or values.get('name') or '').lower()
            if key in ('og:image','twitter:image','og:title','og:description','description','author'):
                self.metadata.setdefault(key,values.get('content',''))
        if tag in ('script','style','noscript','svg'):
            self.skip+=1
        if tag=='a':
            href=dict(attrs).get('href','')
            if href and not href.startswith('#'):
                self.links.append(href)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript','svg') and self.skip:
            self.skip-=1
    def handle_data(self,data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def read_page(url):
    final, html, digest=fetch(url)
    parser=TextPage()
    parser.feed(html)
    links=list(dict.fromkeys(urljoin(final,h) for h in parser.links))
    links=[h for h in links if urlsplit(h).scheme=='https' and urlsplit(h).hostname==urlsplit(final).hostname]
    links.sort(key=lambda h: 0 if re.search(r'rules|entry|submit|terms|eligib|contest|competition|faq|deadline',h,re.I) else 1)
    preview=parser.metadata.get('og:image') or parser.metadata.get('twitter:image','')
    preview=urljoin(final,preview) if preview else ''
    # Only known artwork CDNs can be embedded. Never load arbitrary page-selected hosts.
    if not safe_preview(preview) or (urlsplit(preview).hostname=='embed.pixiv.net' and not pixiv_embed(preview, final)):preview=''
    return {'url':final,'text':' '.join(parser.parts)[:18000], 'sha256':digest, 'links':links[:25],
            'preview_url':preview,'preview_title':parser.metadata.get('og:title','')[:250],
            'preview_description':(parser.metadata.get('og:description') or parser.metadata.get('description',''))[:500]}


def pixiv_artwork_id(url):
    try:
        p=urlsplit(url)
        if p.scheme!='https' or p.hostname not in ('pixiv.net','www.pixiv.net') or p.username or p.password or p.port not in (None,443):return None
        match=re.fullmatch(r'/(?:en/)?artworks/([1-9][0-9]{0,19})/?',p.path)
        return match[1] if match else None
    except (ValueError,TypeError):return None


def pixiv_embed(url, source_url=None):
    """Only Pixiv's public artwork preview endpoint, optionally bound to its work."""
    try:
        p=urlsplit(url)
        if len(url)>2048 or p.scheme!='https' or p.hostname!='embed.pixiv.net' or p.username or p.password or p.port not in (None,443) or p.path!='/artwork.php' or p.fragment:return False
        pairs=parse_qsl(p.query,keep_blank_values=True,strict_parsing=True)
        values=dict(pairs)
        if len(values)!=len(pairs) or set(values)-{'illust_id','mdate'} or not re.fullmatch(r'[1-9][0-9]{0,19}',values.get('illust_id','')):return False
        if 'mdate' in values and not re.fullmatch(r'[0-9]{1,20}',values['mdate']):return False
        return source_url is None or pixiv_artwork_id(source_url)==values['illust_id']
    except (ValueError,TypeError):return False


def safe_preview(url):
    try:
        if pixiv_embed(url):return True
        p=urlsplit(url)
        return p.scheme=='https' and not p.username and not p.password and p.port in (None,443) and any(
            p.hostname==domain or (p.hostname or '').endswith('.'+domain)
            for domain in ('pinimg.com','pximg.net','wikimedia.org'))
    except (ValueError,TypeError):
        return False


def reference_search_report(query, preference='preferred'):
    domains={'preferred':('pinterest.com','pixiv.net'),'pinterest':('pinterest.com',),'pixiv':('pixiv.net',)}
    if preference == 'open':
        return search(query), []
    cleaned=re.sub(r'site:\S+','',query).strip()
    # A model's fallback prefix must not pollute a platform-only query.
    cleaned=re.sub(r'^commons:\s*','',cleaned,flags=re.I)
    if not 2 <= len(cleaned) <= 220:
        raise ValueError('Use a search phrase between 2 and 220 characters.')
    hits, diagnostics = [], []
    provider = 'chatgpt-image-search'  # Existing account only; no paid search-provider fallback.
    for domain in domains.get(preference,domains['preferred']):
        scoped = cleaned + ' site:' + domain
        try:
            rows = account_image_search(scoped)
            accepted = []
            for hit in rows:
                p=urlsplit(hit.get('url',''))
                pattern = r'/pin/(\d+)/?' if domain=='pinterest.com' else r'/(?:en/)?artworks/(\d+)/?'
                match=re.fullmatch(pattern,p.path)
                if p.scheme != 'https' or p.username or p.password or p.port not in (None,443) or p.hostname not in (domain,'www.'+domain) or not match:
                    continue
                item=dict(hit)
                preview=item.get('preview_url','')
                cdn='pinimg.com' if domain=='pinterest.com' else 'pximg.net'
                if preview and (not safe_preview(preview) or not (urlsplit(preview).hostname or '').endswith('.'+cdn)):
                    item.pop('preview_url',None)
                if item.get('preview_url'):
                    item['preview_origin']='search_index'
                    item['preview_title']=item.get('title','')
                item['url']='https://www.'+domain+('/pin/'+match[1]+'/' if domain=='pinterest.com' else '/artworks/'+match[1])
                if item['url'] not in [h['url'] for h in hits]:
                    hits.append(item);accepted.append(item)
            diagnostics.append({'provider':'chatgpt-artwork-search' if domain=='pixiv.net' else provider,'domain':domain,'query':scoped,'raw_count':len(rows),
                                'accepted_count':len(accepted),'usage':getattr(rows,'usage',{}),'limitations':getattr(rows,'limitations',''),'status':'ok' if accepted else 'off_domain_or_non_artwork' if rows else 'empty'})
        except (ValueError,OSError,RuntimeError) as exc:
            diagnostics.append({'provider':provider,'domain':domain,'query':scoped,'raw_count':0,'accepted_count':0,'status':'error','error':str(exc)[:180]})
    return hits, diagnostics


def search_reference(query, preference='preferred'):
    return reference_search_report(query,preference)[0]


def account_image_search(query):
    from providers import AccountSearch
    try:
        client=AccountSearch()
        return client.search_pixiv(query) if 'site:pixiv.net' in query else client.search(query)
    except Exception as exc:
        # Do not expose CLI output, auth information or temporary paths to the UI/model.
        raise ValueError('Account image search unavailable or timed out; check the existing ChatGPT login and quota.') from exc


def search(query):
    if not isinstance(query,str) or not 2<=len(query)<=250:
        raise ValueError('搜索词长度应为 2–250 字。')
    if 'commons.wikimedia.org' in query.lower() or query.lower().startswith('commons:'):
        cleaned=re.sub(r'site:commons\.wikimedia\.org\S*','',query,flags=re.I)
        cleaned=re.sub(r'^commons:','',cleaned,flags=re.I).strip()
        _,xml,_=fetch('https://commons.wikimedia.org/w/api.php?action=query&list=search&srnamespace=6&srlimit=5&format=xml&srsearch='+quote(cleaned))
        tree=ET.fromstring(xml)
        hits=[]
        for item in tree.findall('.//search/p'):
            title=item.get('title','')
            snippet=TextPage();snippet.feed(item.get('snippet',''))
            hits.append({'url':'https://commons.wikimedia.org/wiki/'+quote(title.replace(' ','_'),safe=':'),
                         'title':title,'snippet':' '.join(snippet.parts)[:1000]})
        return hits
    _,xml,_=fetch('https://www.bing.com/search?format=rss&q='+quote(query))
    tree=ET.fromstring(xml)
    hits=[]
    for item in tree.findall('.//item')[:5]:
        url=item.findtext('link','')
        if urlsplit(url).scheme=='https':
            hits.append({'url':url,'title':item.findtext('title','')[:250],
                         'snippet':item.findtext('description','')[:1000]})
    return hits
