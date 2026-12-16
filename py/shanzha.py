# -*- coding: utf-8 -*-
# by @嗷呜
"""闪爪影视（FongMi/CatVod Python）Spider。"""

import base64
import json
import random
import re
import sys

sys.path.append("..")
from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    """闪爪影视 API 源。"""

    name = "闪爪影视"
    domain_url = "http://osstexll.oss-rg-china-mainland.aliyuncs.com/domainPath.json"
    fallback_host = "http://82.156.118.137:88/"
    page_size = 40
    request_timeout = 12

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.host = self.fallback_host.rstrip("/")
        self.headers = {
            "User-Agent": "okhttp/4.12.0",
            "client": "app",
            "deviceType": "Android",
            "Content-Type": "application/json;charset=UTF-8",
            "deviceId": "",
            "token": "",
        }
        self.user_id = ""

    def init(self, extend=""):
        """初始化当前域名和游客身份。extend 可指定备用域名。"""
        self.extend = extend or ""
        self.headers["deviceId"] = self.getdid()
        self.host = self._resolve_host(self.extend) or self.host
        self._init_visitor()
        return None

    def getName(self):
        return self.name

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        self.extend = extend or ""
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(?:m3u8|mp4|flv|ts)(?:\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    def homeContent(self, filter):
        data = self._post("/api/v1/app/screen/screenType")
        classes = []
        filters = {}
        for item in self._as_list(data.get("data")):
            type_id = str(item.get("id") or "")
            if not type_id:
                continue
            classes.append({"type_name": item.get("name") or type_id, "type_id": type_id})
            filters[type_id] = self._parse_filters(item)
        result = {"class": classes}
        if filter:
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        groups = self._post("/api/v1/app/recommend/recommendList")
        videos = []
        seen = set()
        for group in self._as_list(groups.get("data")):
            group_id = group.get("id")
            if group_id is None:
                continue
            data = self._post(
                "/api/v1/app/recommend/recommendSubList",
                {"condition": group_id, "pageNum": 1, "pageSize": self.page_size},
            )
            for item in self._as_list((data.get("data") or {}).get("records")):
                video = self._parse_vod(item)
                if video and video["vod_id"] not in seen:
                    seen.add(video["vod_id"])
                    videos.append(video)
        return {"list": videos}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_number(pg)
        condition = {
            "classify": "",
            "region": "",
            "sreecnTypeEnum": "NEWEST",
            "typeId": str(tid or ""),
            "year": "",
            "area": "",
            "type": "",
        }
        for key, value in (extend or {}).items():
            if key == "sort":
                condition["sreecnTypeEnum"] = value or "NEWEST"
            elif key in ("area", "year", "type"):
                if key == "area":
                    condition["region"] = value or ""
                elif key == "type":
                    condition["classify"] = value or ""
                else:
                    condition["year"] = value or ""
            elif key == "region":
                condition["region"] = value or ""
            elif key == "classify":
                condition["classify"] = value or ""
        data = self._post(
            "/api/v1/app/screen/screenMovie",
            {"condition": condition, "pageNum": page, "pageSize": self.page_size},
        )
        page_data = data.get("data") or {}
        return {
            "list": self._parse_list(page_data.get("records")),
            "page": page,
            "pagecount": self._as_int(page_data.get("pages"), 1),
            "limit": self._as_int(page_data.get("size"), self.page_size),
            "total": self._as_int(page_data.get("total"), 0),
        }

    def searchContent(self, key, quick, pg="1"):
        page = self._page_number(pg)
        data = self._post(
            "/api/v1/app/search/searchMovie",
            {"condition": {"value": str(key or "")}, "pageNum": page, "pageSize": self.page_size},
        )
        page_data = data.get("data") or {}
        return {
            "list": self._parse_list(page_data.get("records")),
            "page": page,
            "pagecount": self._as_int(page_data.get("pages"), 1),
            "limit": self._as_int(page_data.get("size"), self.page_size),
            "total": self._as_int(page_data.get("total"), 0),
        }

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        raw_id = str(ids[0])
        parts = raw_id.split("@@")
        video_id = parts[0]
        type_id = parts[-1] if len(parts) > 1 else ""
        payload = {"id": video_id, "source": 0, "typeId": type_id}

        desc_data = self._post("/api/v1/app/play/movieDesc", payload)
        details = self._post("/api/v1/app/play/movieDetails", payload)
        data = details.get("data") or {}
        desc = desc_data.get("data") or {}
        players = [p for p in self._as_list(data.get("moviePlayerList")) if p.get("id") is not None]

        play_from = []
        play_url = []
        for player in players:
            player_id = player.get("id")
            player_data = self._post_with_retry(
                "/api/v1/app/play/movieDetails",
                {**payload, "playerId": player_id},
            )
            episode_data = player_data.get("data") or {}
            episodes = self._as_list(episode_data.get("episodeList"))
            if not episodes:
                continue
            names = []
            for index, episode in enumerate(episodes):
                episode_id = episode.get("id")
                if episode_id is None:
                    continue
                name = str(episode.get("episode") or "第%s集" % (index + 1)).replace("$", "").replace("#", "")
                play_payload = {
                    "id": video_id,
                    "source": 0,
                    "typeId": type_id,
                    "playerId": player_id,
                    "episodeId": episode_id,
                }
                names.append("%s$%s" % (name, self._encode_play_id(play_payload)))
            if not names:
                continue
            play_from.append(str(player.get("moviePlayerName") or "线路%s" % player_id).replace("$", "").replace("#", ""))
            play_url.append("#".join(names))
            # 线路名与剧集组必须一一对应；不使用类属性保存临时状态，避免多实例污染。
            # 每个值均编码了影片、线路和剧集 ID，可直接交给 playerContent。
            if len(names) != len(episodes):
                self.log({"action": "episode_count_mismatch", "player_id": player_id, "episodes": len(episodes), "encoded": len(names)})

        vod = {
            "vod_id": raw_id,
            "vod_name": desc.get("name") or data.get("name") or "",
            "vod_pic": desc.get("cover") or data.get("cover") or "",
            "vod_content": desc.get("introduce") or data.get("introduce") or "",
            "vod_year": desc.get("year") or data.get("year") or "",
            "vod_area": desc.get("area") or data.get("area") or "",
            "vod_actor": desc.get("star") or data.get("star") or "",
            "vod_director": desc.get("director") or data.get("director") or "",
            "vod_score": desc.get("score") or data.get("score") or "",
            "type_name": desc.get("classify") or data.get("classify") or type_id,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        payload = self._decode_play_id(id)
        if not payload:
            return {"parse": 0, "url": ""}
        details = self._post_with_retry("/api/v1/app/play/movieDetails", payload)
        data = details.get("data") or {}
        player_url = data.get("url") or ""
        if not player_url:
            return {"parse": 0, "url": ""}
        analysis = self._get(
            "/api/v1/app/play/analysisMovieUrl",
            {"playerUrl": player_url, "playerId": payload.get("playerId")},
        )
        media_url = analysis.get("data") or ""
        if not media_url:
            return {"parse": 0, "url": ""}
        if self.isVideoFormat(media_url):
            return {
                "parse": 0,
                "url": media_url,
                "header": {"User-Agent": self.headers["User-Agent"]},
            }
        if str(media_url).startswith(("http://", "https://")):
            # 少数线路只返回分享页（例如优酷），交由 App WebView 嗅探。
            return {
                "parse": 1,
                "url": media_url,
                "header": {"User-Agent": self.headers["User-Agent"]},
            }
        # 某些线路返回不透明播放令牌，analysisMovieUrl 仍原样返回令牌；
        # 这不是可播放网址，不能伪装成成功直链。
        self.log({"action": "player_url_unresolved", "flag": flag, "value_prefix": str(media_url)[:24]})
        return {"parse": 0, "url": ""}

    def localProxy(self, param):
        return [404, "text/plain", b""]

    def liveContent(self, url):
        return ""

    def action(self, action):
        return {}

    def _resolve_host(self, extend):
        candidates = []
        if extend:
            candidates.append(str(extend).strip())
        try:
            response = self.fetch(self.domain_url, headers=self.headers, timeout=self.request_timeout)
            data = response.json()
            candidates.extend(self._as_list(data.get("url")))
        except Exception as exc:
            self.log({"action": "domain_config_failed", "error": str(exc)})
        for candidate in candidates:
            host = str(candidate or "").strip().rstrip("/")
            if host.startswith(("http://", "https://")):
                return host
        return None

    def _init_visitor(self):
        try:
            data = self._get("/api/v1/app/user/visitorInfo")
            visitor = data.get("data") or {}
            self.user_id = str(visitor.get("id") or "")
            self.headers["token"] = visitor.get("token") or ""
            self.headers["deviceId"] = visitor.get("deviceid") or self.headers["deviceId"]
            return True
        except Exception as exc:
            self.log({"action": "visitor_init_failed", "error": str(exc)})
            return False

    def _post(self, path, payload=None):
        response = self.post(
            self.host + path,
            json=payload,
            headers=self.headers,
            timeout=self.request_timeout,
        )
        data = response.json()
        self._raise_api_error(data, path)
        return data

    def _get(self, path, params=None):
        response = self.fetch(
            self.host + path,
            params=params,
            headers=self.headers,
            timeout=self.request_timeout,
        )
        data = response.json()
        self._raise_api_error(data, path)
        return data

    def _post_with_retry(self, path, payload=None, attempts=2):
        last_error = None
        for attempt in range(attempts):
            try:
                return self._post(path, payload)
            except Exception as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    self.log({"action": "api_retry", "path": path, "attempt": attempt + 1, "error": str(exc)})
        raise last_error

    def _raise_api_error(self, data, path):
        if not isinstance(data, dict):
            raise ValueError("invalid response: %s" % path)
        code = self._as_int(data.get("code"), 200)
        if code != 200:
            raise ValueError("api %s failed: %s" % (code, data.get("msg") or "unknown error"))

    def _parse_filters(self, item):
        key_map = {"地区": "area", "类型": "type", "年份": "year"}
        filters = []
        for group in self._as_list(item.get("children")):
            key = key_map.get(group.get("name"))
            if not key:
                continue
            values = [{"n": "全部", "v": ""}]
            for value in self._as_list(group.get("children")):
                values.append({"n": value.get("name") or "", "v": value.get("name") or ""})
            filters.append({"key": key, "name": group.get("name"), "value": values})
        filters.append(
            {
                "key": "sort",
                "name": "排序",
                "value": [
                    {"n": "最新", "v": "NEWEST"},
                    {"n": "热门", "v": "HOT"},
                    {"n": "收藏", "v": "COLLECT"},
                ],
            }
        )
        return filters

    def _parse_list(self, records):
        videos = []
        seen = set()
        for item in self._as_list(records):
            video = self._parse_vod(item)
            if video and video["vod_id"] not in seen:
                seen.add(video["vod_id"])
                videos.append(video)
        return videos

    def _parse_vod(self, item):
        if not isinstance(item, dict):
            return None
        video_id = item.get("id")
        name = item.get("name")
        if video_id is None or not name:
            return None
        type_id = item.get("typeId") or ""
        remarks = item.get("totalEpisode")
        return {
            "vod_id": "%s@@%s" % (video_id, type_id),
            "vod_name": name,
            "vod_pic": item.get("cover") or "",
            "vod_year": item.get("year") or "",
            "vod_area": item.get("area") or "",
            "vod_remarks": "" if remarks is None else str(remarks),
        }

    def _encode_play_id(self, payload):
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")

    def _decode_play_id(self, value):
        try:
            raw = str(value or "")
            raw += "=" * ((4 - len(raw) % 4) % 4)
            decoded = base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8")
            data = json.loads(decoded)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _page_number(self, page):
        try:
            return max(1, int(page or 1))
        except (TypeError, ValueError):
            return 1

    def _as_list(self, value):
        return value if isinstance(value, list) else []

    def _as_int(self, value, default=0):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def getdid(self):
        did = self.getCache("ldid")
        if not did:
            did = "".join(random.choice("0123456789abcdef") for _ in range(16))
            self.setCache("ldid", did)
        return did
