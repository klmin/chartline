"""PC 앱(ADR 0020): 화면과 API 를 한 주소로 주는 서버를 띄우고 그 주소를 창으로 연다."""


class DesktopError(Exception):
    """앱을 켤 수 없는 이유. 문구를 사용자에게 그대로 보여 준다."""
