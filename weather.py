import json

from PySide6.QtCore import QObject, QUrl, QUrlQuery, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest


WEATHER_CODES = {
    0: "晴", 1: "大部晴朗", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "小毛毛雨", 53: "毛毛雨", 55: "强毛毛雨",
    56: "小冻雨", 57: "冻雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "小冻雨", 67: "强冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "小阵雨", 81: "中阵雨", 82: "大阵雨",
    85: "小阵雪", 86: "大阵雪",
    95: "雷雨", 96: "雷雨伴冰雹", 99: "强雷雨伴冰雹",
}


class WeatherClient(QObject):
    """异步请求天气，使网络等待期间的桌宠动画仍能播放。"""

    updated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self.city = ""
        self.location = None

    def cancel(self):
        if self.reply is not None:
            reply = self.reply
            self.reply = None
            reply.abort()

    def fetch(self, city):
        if city != self.city:
            self.cancel()
            self.city = city
            self.location = None
        if self.reply is not None or not city:
            return
        if self.location is None:
            self.request(
                "https://geocoding-api.open-meteo.com/v1/search",
                {"name": city, "count": "1", "language": "zh"},
                self.handle_location,
            )
        else:
            self.fetch_forecast()

    def request(self, address, params, handler):
        url = QUrl(address)
        query = QUrlQuery()
        for key, value in params.items():
            query.addQueryItem(key, str(value))
        url.setQuery(query)
        request = QNetworkRequest(url)
        request.setTransferTimeout(8000)
        reply = self.network.get(request)
        self.reply = reply
        reply.finished.connect(lambda: self.handle_reply(reply, handler))

    def handle_reply(self, reply, handler):
        if reply != self.reply:
            reply.deleteLater()
            return
        self.reply = None
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                self.updated.emit("天气获取失败 · 请检查网络")
                return
            data = json.loads(bytes(reply.readAll()))
            handler(data)
        except (ValueError, KeyError, TypeError):
            self.updated.emit("天气暂不可用")
        finally:
            reply.deleteLater()

    def handle_location(self, data):
        results = data.get("results") or []
        if not results:
            self.updated.emit("未找到城市 · 请重新设置")
            return
        place = results[0]
        self.location = (place["name"], place["latitude"], place["longitude"])
        self.fetch_forecast()

    def fetch_forecast(self):
        _, latitude, longitude = self.location
        self.request(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,weather_code",
                "temperature_unit": "celsius",
            },
            self.handle_forecast,
        )

    def handle_forecast(self, data):
        current = data["current"]
        temperature = float(current["temperature_2m"])
        condition = WEATHER_CODES.get(int(current["weather_code"]), "未知天气")
        name = self.location[0]
        self.updated.emit(f"{name}  {condition}  {temperature:.0f}°C")
