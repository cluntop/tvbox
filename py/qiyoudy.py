# -*- coding: utf-8 -*-
"""奇优影视（T4 Python）Spider。"""

import html as html_lib
import json
import re
import sys
from urllib.parse import quote, urljoin, urlparse

import requests
from lxml import etree

sys.path.append("..")
from base.spider import Spider


class Spider(Spider):
    """奇优影视 HTML 站。"""

    name = "奇优影院"
    host = "https://www.cbbnb.com"
    timeout = 20
    user_agent = (
        "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
    )
    categories = [
        {"type_id": "1", "type_name": "电影"},
        {"type_id": "2", "type_name": "电视剧"},
        {"type_id": "3", "type_name": "动漫"},
        {"type_id": "4", "type_name": "综艺"},
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.host = self.host.rstrip("/")
        self.session = requests.Session()
        self._https_hosts = {}
        self.headers = {
            "User-Agent": self.user_agent,
            "Referer": self.host + "/",
        }
        self.session.headers.update(self.headers)

    def init(self, extend=""):
        """初始化会话；extend 可覆盖站点域名。"""
        self.extend = str(extend or "")
        candidate = self.extend.strip().rstrip("/")
        if candidate.startswith(("http://", "https://")):
            self.host = candidate
        self.headers["Referer"] = self.host + "/"
        self.session.headers.update(self.headers)
        self.session.cookies.clear()
        self._https_hosts = {}
        return None

    def getName(self):
        return "奇优影院"

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        value = str(url or "")
        path = urlparse(value).path
        return bool(re.search(r"\.(?:m3u8|mp4|flv|ts)(?:$|[?#])", path, re.I))

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter):
        html = self._get(self.host + "/index.html")
        return {
            "class": self.categories,
            "list": self._parse_list(html),
            "filters": {},
        }

    def homeVideoContent(self):
        html = self._get(self.host + "/index.html")
        return {"list": self._parse_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_number(pg)
        url = (
            f"{self.host}/list/{tid}.html"
            if page == 1
            else f"{self.host}/list/{tid}_{page}.html"
        )
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = self._pagecount(html, page)
        return {
            "page": page,
            "pagecount": pagecount,
            "limit": len(items) or 20,
            "total": 0,
            "list": items,
        }

    def detailContent(self, ids):
        videos = []
        for vod_id in self._id_list(ids):
            try:
                html = self._get(f"{self.host}/view/{vod_id}.html")
                if not html:
                    continue
                tree = self._html_tree(html)
                name = self._first_text(tree, "//h1//text()") or vod_id
                pic = self._first_value(
                    tree,
                    '//div[contains(@class,"stui-content__thumb")]//img/@data-original',
                    '//div[contains(@class,"stui-content__thumb")]//img/@data-src',
                    '//div[contains(@class,"stui-content__thumb")]//img/@data-lazy-src',
                    '//div[contains(@class,"stui-content__thumb")]//img/@src',
                    '//meta[@property="og:image"]/@content',
                )
                sources, episodes = self._parse_sources(tree)
                videos.append(
                    {
                        "vod_id": vod_id,
                        "vod_name": name,
                        "vod_pic": self._proxy_picture(self._normalize_picture(pic)),
                        "vod_play_from": "$$$".join(sources),
                        "vod_play_url": "$$$".join(episodes),
                    }
                )
            except Exception as exc:
                self.log({"action": "detail_failed", "vod_id": vod_id, "error": str(exc)})
        return {"list": videos}

    def searchContent(self, key, quick, pg="1"):
        page = self._page_number(pg)
        try:
            response = self.session.post(
                self.host + "/search.php",
                data={"searchword": str(key or "")},
                headers=self.headers,
                timeout=self.timeout,
            )
            self._raise_for_status(response, self.host + "/search.php")
            html = self._decode(response)
            if "正在验证访问" in html and "ccguard" in html:
                match = re.search(r'document\.cookie=["\']ccguard=([^;"\']+)', html)
                if not match:
                    raise ValueError("search access guard failed")
                self.session.cookies.set(
                    "ccguard",
                    match.group(1),
                    domain=urlparse(self.host).hostname,
                    path="/",
                )
                response = self.session.post(
                    self.host + "/search.php",
                    data={"searchword": str(key or "")},
                    headers=self.headers,
                    timeout=self.timeout,
                )
                self._raise_for_status(response, self.host + "/search.php")
                html = self._decode(response)
        except Exception as exc:
            self.log({"action": "search_failed", "keyword": str(key or ""), "error": str(exc)})
            raise
        items = self._parse_list(html)
        return {
            "list": items,
            "page": page,
            "pagecount": 1 if items else 0,  # noqa: E712
            "limit": len(items) or 20,
            "total": len(items),
        }

    def playerContent(self, flag, id, vipFlags):
        play_url = self._resolve_media(self._fix(id))
        if not play_url:
            return {"parse": 0, "url": ""}
        parsed = urlparse(play_url)
        header = {"User-Agent": self.user_agent}
        if parsed.scheme and parsed.netloc:
            header["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"
        return {"parse": 0, "url": play_url, "header": json.dumps(header)}

    def localProxy(self, params):
        """代理远程封面，保留真实图片字节与 MIME。"""
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except Exception:
                params = {}
        if not isinstance(params, dict):
            return [404, "text/plain", b"", {}]
        kind = str(params.get("type") or params.get("action") or params.get("do") or "").lower()
        if kind not in ("img", "image"):
            return [404, "text/plain", b"", {}]
        url = str(params.get("url") or "").strip()
        if not url:
            return [404, "text/plain", b"", {}]
        try:
            from urllib.parse import unquote

            url = unquote(url).replace("\\/", "/")
        except Exception:
            pass
        if url.startswith("//"):
            url = "https:" + url
        if not url.startswith(("http://", "https://")):
            return [404, "text/plain", b"", {}]
        try:
            response = self.session.get(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Referer": self.host + "/",
                    "Accept": "image/webp,image/jpeg,image/png,image/*,*/*;q=0.8",
                },
                timeout=self.timeout,
                allow_redirects=True,
            )
            self._raise_for_status(response, url)
            data = response.content or b""
            mime = self._image_mime(data)
            if not mime:
                return [404, "text/plain", b"", {}]
            return [200, mime, data, {"Cache-Control": "public, max-age=3600"}]
        except Exception as exc:
            self.log({"action": "image_proxy_failed", "url": url[:160], "error": str(exc)})
            return [404, "text/plain", b"", {}]

    def liveContent(self, url):
        return ""

    def action(self, action):
        return {}

    def destroy(self):
        try:
            self.session.close()
        except Exception:
            pass
        return None

    def _get(self, url, referer=None):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        response = self.session.get(
            url,
            headers=headers,
            timeout=self.timeout,
            allow_redirects=True,
        )
        self._raise_for_status(response, url)
        text = self._decode(response)
        if "正在验证访问" in text and "ccguard" in text:
            match = re.search(r'document\.cookie=["\']ccguard=([^;"\']+)', text)
            if not match:
                raise ValueError(f"access guard failed: {url}")
            host = urlparse(url).hostname
            self.session.cookies.set("ccguard", match.group(1), domain=host, path="/")
            refreshed = self.session.get(
                url,
                headers=headers,
                timeout=self.timeout,
                allow_redirects=True,
            )
            self._raise_for_status(refreshed, url)
            text = self._decode(refreshed)
            if "正在验证访问" in text:
                raise ValueError(f"access guard retry failed: {url}")
        if not text or not text.strip():
            raise ValueError(f"empty response: {url}")
        return text

    def _decode(self, response):
        raw = response.content or b""
        if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
            try:
                return raw.decode("utf-32")
            except (LookupError, UnicodeDecodeError):
                pass
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            try:
                return raw.decode("utf-16")
            except (LookupError, UnicodeDecodeError):
                pass
        if len(raw) >= 4 and raw[0:1] == b"<" and raw[1:4] == b"\x00\x00\x00":
            try:
                return raw.decode("utf-32-le")
            except (LookupError, UnicodeDecodeError):
                pass
        if len(raw) >= 4 and raw[0:3] == b"\x00\x00\x00" and raw[3:4] == b"<":
            try:
                return raw.decode("utf-32-be")
            except (LookupError, UnicodeDecodeError):
                pass
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        encodings = []
        if response.encoding:
            encodings.append(response.encoding)
        encodings.extend(["utf-8", "gb18030"])
        for encoding in encodings:
            try:
                return raw.decode(encoding, errors="strict")
            except (LookupError, UnicodeDecodeError):
                continue
        return raw.decode("utf-8", errors="ignore")

    def _raise_for_status(self, response, url):
        if response.status_code >= 400:
            raise ValueError(f"HTTP {response.status_code}: {url}")

    def _fix(self, url):
        value = html_lib.unescape(str(url or "").strip())
        if not value:
            return ""
        if value.startswith("//"):
            return "http:" + value
        return urljoin(self.host + "/", value)

    def _html_tree(self, html):
        """把 HTML 交给 lxml 时剥离 BOM/XML 声明，避免 USC-4 编码误判。"""
        if not html:
            return etree.HTML("")
        text = str(html)
        if text.startswith("\ufeff"):
            text = text[1:]
        text = re.sub(
            r"^\s*<\?xml[^>]*\?>\s*",
            "",
            text,
            count=1,
            flags=re.I,
        )
        try:
            parser = etree.HTMLParser(recover=True, encoding="utf-8")
            return etree.fromstring(text.encode("utf-8"), parser=parser)
        except (etree.XMLSyntaxError, ValueError, TypeError) as exc:
            self.log({"action": "html_parse_failed", "error": str(exc)})
            return etree.HTML("")

    def _parse_list(self, html):
        if not html:
            return []
        tree = self._html_tree(html)
        result = []
        items = {}
        for anchor in tree.xpath('//a[contains(@href,"/view/")]'):
            try:
                href = anchor.get("href", "")
                match = re.search(r"/view/(\d+)\.html", href)
                if not match:
                    continue
                vod_id = match.group(1)
                title = anchor.get("title", "").strip()
                if not title:
                    title = self._card_title(anchor)
                if not title:
                    title = self._node_text(anchor)
                pic = self._extract_picture(anchor)
                if vod_id in items:
                    current = items[vod_id]
                    if (
                        (not current["vod_name"] or self._generic_title(current["vod_name"]))
                        and title
                        and not self._generic_title(title)
                    ):
                        current["vod_name"] = title
                    if not current["vod_pic"] and pic:
                        current["vod_pic"] = self._proxy_picture(pic)
                    continue
                items[vod_id] = {
                    "vod_id": vod_id,
                    "vod_name": title,
                    "vod_pic": self._proxy_picture(pic),
                }
            except Exception:
                continue
        for item in items.values():
            if item["vod_name"] and not self._generic_title(item["vod_name"]):
                result.append(item)
        return result

    def _generic_title(self, title):
        value = " ".join(str(title or "").split())
        return value in ("查看详情", "详情", "播放", "立即播放", "高清", "正片")

    def _card_title(self, anchor):
        """从最近卡片容器获取标题，避免详情链接本身没有 title 时丢条目。"""
        parent = anchor.getparent()
        if parent is None:
            return ""
        candidates = parent.xpath(
            './/a[contains(@href,"/view/")]/@title | .//h3//text() | .//h4//text()'
        )
        for value in candidates:
            title = " ".join(str(value).split())
            if title:
                return title
        return self._node_text(parent)

    def _extract_picture(self, anchor):
        """从卡片详情链接或其最近容器提取真实封面 URL。"""
        candidates = [anchor]
        parent = anchor.getparent()
        if parent is not None:
            candidates.append(parent)
        for node in candidates:
            for attr in ("data-original", "data-src", "data-lazy-src", "data-url"):
                value = node.get(attr, "")
                if value:
                    picture = self._normalize_picture(value)
                    if picture:
                        return picture
            images = node.xpath(".//img")
            if images:
                image = images[0]
                for attr in ("data-original", "data-src", "data-lazy-src", "data-url", "src"):
                    value = image.get(attr, "")
                    if value:
                        picture = self._normalize_picture(value)
                        if picture:
                            return picture
            style = node.get("style", "")
            match = re.search(
                r"url\((['\"]?)(https?://[^)'\" ]+)\1\)",
                style,
                re.I,
            )
            if match:
                picture = self._normalize_picture(match.group(2))
                if picture:
                    return picture
        return ""

    def _proxy_picture(self, url):
        """把远程封面包装到本地代理，兼容设备图片加载器。"""
        value = str(url or "").strip()
        if not value or "do=py" in value:
            return value
        try:
            root = str(self.getProxyUrl(True) or "")
        except Exception:
            root = ""
        if not root:
            root = "http://127.0.0.1:9978/proxy?do=py"
        separator = "&" if "?" in root else "?"
        return root + separator + "type=img&url=" + quote(value, safe="")

    def _normalize_picture(self, url):
        value = html_lib.unescape(str(url or "").strip())
        value = value.replace("\\/", "/").replace("\\u002F", "/")
        if not value or value.startswith("data:"):
            return ""
        if value.startswith("//"):
            value = "https:" + value
        value = urljoin(self.host + "/", value)
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return ""
        path = parsed.path.lower()
        if path.endswith(("/load.gif", "/loading.gif", "/placeholder.gif")):
            return ""
        if "qpic.cn" in parsed.netloc.lower():
            query = parsed.query
            if "imageMogr2" in query:
                query = re.sub(r"/format/(?:avif|webp|png)(?:/|$)", "/format/jpg", query)
                if "/format/jpg" not in query:
                    query = query.rstrip("/") + "/format/jpg"
            elif not path.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
                query = "imageMogr2/format/jpg"
            value = parsed._replace(query=query).geturl()
        elif parsed.scheme == "http":
            https_value = parsed._replace(scheme="https").geturl()
            hostname = parsed.hostname or ""
            if self._https_hosts.get(hostname) is not False:
                response = None
                try:
                    response = self.session.get(
                        https_value,
                        headers={"User-Agent": self.user_agent},
                        timeout=min(self.timeout, 8),
                        allow_redirects=True,
                        stream=True,
                    )
                    if response.status_code < 400:
                        self._https_hosts[hostname] = True
                        value = https_value
                    else:
                        self._https_hosts[hostname] = False
                except Exception:
                    self._https_hosts[hostname] = False
                finally:
                    if response is not None:
                        try:
                            response.close()
                        except Exception:
                            pass
        return value

    def _image_mime(self, data):
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        if data[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        return ""

    def _parse_sources(self, tree):
        source_names = []
        source_panels = {}
        for anchor in tree.xpath('//ul[contains(@class,"nav-tabs")]/li/a[starts-with(@href,"#")]'):
            href = anchor.get("href", "")
            name = self._node_text(anchor)
            if not href or not name:
                continue
            panel_id = href[1:]
            source_names.append(name)
            source_panels[panel_id] = name

        sources = []
        episode_groups = []
        panels = tree.xpath('//div[contains(@class,"tab-pane") and starts-with(@id,"down")]')
        for panel in panels:
            panel_id = panel.get("id", "")
            episodes = []
            for anchor in panel.xpath('.//a[contains(@href,"/play/")]'):
                title = anchor.get("title", "").strip()
                if not title or title in ("立即播放", "选择播放源"):
                    title = self._node_text(anchor)
                if not title or title in ("立即播放", "选择播放源"):
                    continue
                play_url = self._fix(anchor.get("href", ""))
                if not play_url:
                    continue
                title = title.replace("$", "").replace("#", "")
                episodes.append(f"{title}${play_url}")
            if not episodes:
                continue
            sources.append(source_panels.get(panel_id, f"线路{len(sources) + 1}"))
            episode_groups.append("#".join(episodes))

        if not source_names and episode_groups:
            sources = [f"线路{index + 1}" for index in range(len(episode_groups))]
        if not episode_groups:
            fallback = self._first_value(
                tree,
                '//div[contains(@class,"play-btn")]//a[contains(@href,"/play/")]/@href',
            )
            if fallback:
                sources = ["正片"]
                episode_groups = [f"正片${self._fix(fallback)}"]
        return sources, episode_groups

    def _pagecount(self, html, current_page):
        tree = self._html_tree(html)
        pages = []
        for anchor in tree.xpath("//a[@href]"):
            href = anchor.get("href", "")
            text = self._node_text(anchor)
            match = re.search(r"/list/[^_/]+_(\d+)\.html", href)
            if match:
                pages.append(int(match.group(1)))
            elif text.isdigit():
                pages.append(int(text))
        if pages:
            return max(pages)
        return max(1, current_page)

    def _resolve_media(self, url, depth=0):
        if depth > 3 or not url:
            return ""
        html = self._get(url)
        if not html:
            return ""

        video_url = self._extract_video_url(html)
        if video_url:
            probed = self._probe_media(video_url)
            if probed:
                return probed
            self.log({"action": "media_unavailable", "url": video_url[:160]})
            return ""

        frame = self._extract_iframe(html)
        if not frame:
            return ""
        frame_url = self._fix(frame)
        frame_html = self._get(frame_url, referer=url)

        video_url = self._extract_video_url(frame_html)
        if video_url:
            probed = self._probe_media(video_url)
            if probed:
                return probed
            self.log({"action": "media_unavailable", "url": video_url[:160]})
            return ""

        api_url = self._resolve_player_api(frame_url, frame_html)
        if api_url:
            probed = self._probe_media(api_url)
            if probed:
                return probed
            self.log({"action": "media_unavailable", "url": api_url[:160]})
            return ""

        frame = self._extract_iframe(frame_html)
        if frame:
            return self._resolve_media(self._fix(frame), depth + 1)
        return ""

    def _extract_video_url(self, html):
        candidates = []
        patterns = (
            r'videoUrl\s*=\s*["\']([^"\']+)',
            r'var\s+now\s*=\s*["\']([^"\']+)',
            r'player_data\s*=\s*\{[^{}]*?["\']url["\']\s*:\s*["\']([^"\']+)',
            r'<script[^>]+id=["\']player-data["\'][^>]*>\s*(\{.*?\})\s*</script>',
        )
        for pattern in patterns:
            match = re.search(pattern, html, re.I | re.S)
            if match:
                if pattern.endswith(r'([^\"\']+)') and "player-data" not in pattern:
                    candidates.append(match.group(1))
                else:
                    try:
                        value = json.loads(match.group(1))
                        if isinstance(value, dict) and value.get("url"):
                            candidates.append(value["url"])
                    except (TypeError, ValueError, json.JSONDecodeError):
                        pass

        for pattern in (
            r'https?://[^"\'<>\s]+?\.m3u8(?:\?[^"\'<>\s]*)?',
            r'https?://[^"\'<>\s]+?\.(?:mp4|flv)(?:\?[^"\'<>\s]*)?',
        ):
            candidates.extend(re.findall(pattern, html, re.I))
        for candidate in candidates:
            value = html_lib.unescape(candidate).replace("\\/", "/")
            if value.startswith(("http://", "https://")) and self.isVideoFormat(value):
                return value
        return ""

    def _extract_iframe(self, html):
        match = re.search(r'<iframe[^>]*src=["\']([^"\']+)', html, re.I)
        return match.group(1) if match else ""

    def _resolve_player_api(self, frame_url, html):
        values = {}
        for name in ("Url", "Sign", "From"):
            match = re.search(
                r'const\s+' + name + r'\s*=\s*["\']([^"\']+)',
                html,
                re.I,
            )
            if match:
                values[name] = match.group(1)
        if "Url" not in values or "Sign" not in values:
            return ""
        parsed = urlparse(frame_url)
        api = f"{parsed.scheme}://{parsed.netloc}/player/api.php"
        response = self.session.get(
            api,
            params={
                "url": values["Url"],
                "sign": values["Sign"],
                "t": values.get("From", "m3u8"),
            },
            headers={
                **self.headers,
                "Referer": frame_url,
                "Origin": f"{parsed.scheme}://{parsed.netloc}",
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=self.timeout,
        )
        self._raise_for_status(response, api)
        data = response.json()
        if not isinstance(data, dict) or int(data.get("code", 0)) != 200:
            return ""
        media_url = html_lib.unescape(str(data.get("url") or ""))
        if media_url.startswith(("http://", "https://")):
            parsed = urlparse(media_url)
            if re.search(r"\.(?:m3u8|mp4|flv|ts)(?:$|[?#])", parsed.path, re.I):
                return media_url
        return ""

    def _probe_media(self, url):
        if not url or not url.startswith(("http://", "https://")):
            return ""
        parsed = urlparse(url)
        if not re.search(r"\.(?:m3u8|mp4|flv|ts)(?:$|[?#])", parsed.path, re.I):
            return ""
        try:
            response = self.session.get(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Referer": self.host + "/",
                },
                timeout=self.timeout,
                stream=True,
                allow_redirects=True,
            )
            self._raise_for_status(response, url)
            content_type = response.headers.get("Content-Type", "").lower()
            if (
                "mpegurl" not in content_type
                and "video/" not in content_type
            ):
                content = response.content or b""
                if not content.lstrip().startswith(b"#EXTM3U"):
                    return ""
                return url
            content = response.raw.read(4096, decode_content=True)
            final_url = response.url
            final_path = urlparse(final_url).path.lower()
            is_manifest = (
                final_path.endswith(".m3u8")
                or "mpegurl" in content_type
            )
            if is_manifest:
                if not content.lstrip().startswith(b"#EXTM3U"):
                    return ""
                return response.url
            if "video/" not in content_type and b"ftyp" not in content[4:16]:
                return ""
            return response.url
        except Exception as exc:
            self.log({"action": "media_probe_failed", "url": url[:160], "error": str(exc)})
            return ""

    def _first_text(self, tree, xpath):
        values = tree.xpath(xpath)
        return " ".join("".join(values).split()) if values else ""

    def _first_value(self, tree, *xpaths):
        for xpath in xpaths:
            values = tree.xpath(xpath)
            if values:
                return values[0]
        return ""

    def _node_text(self, node):
        return " ".join("".join(node.xpath(".//text()")).split())

    def _id_list(self, ids):
        if ids is None:
            return []
        if isinstance(ids, (list, tuple, set)):
            return [str(value).strip() for value in ids if str(value).strip()]
        return [str(ids).strip()]

    def _page_number(self, page):
        try:
            return max(1, int(page or 1))
        except (TypeError, ValueError):
            return 1
