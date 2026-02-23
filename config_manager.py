import os
import logging
from dotenv import load_dotenv

# 환경 변수 로드
load_dotenv()

# 로깅 설정 (콘솔 및 파일 동시 출력)
logger = logging.getLogger("RFQ-to-Excel")
logger.setLevel(logging.INFO)

formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# 콘솔 핸들러
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
ch.setFormatter(formatter)
logger.addHandler(ch)

# 파일 핸들러 (에러 추적 및 디버깅 용이)
fh = logging.FileHandler('app.log', encoding='utf-8')
fh.setLevel(logging.DEBUG)
fh.setFormatter(formatter)
logger.addHandler(fh)


class ConfigManager:
    """
    환경 변수 및 시스템 전역 설정을 관리하는 클래스입니다.
    API 키 누락 등 치명적 오류 발생 시 시스템이 즉시 중지되도록 Fail-safe 역할을 합니다.
    """
    
    @staticmethod
    def get_env(key: str, default=None, required: bool = False):
        value = os.getenv(key, default)
        if required and not value:
            logger.critical(f"치명적 오류: 필수 환경 변수 '{key}' 가 누락되었습니다.")
            raise ValueError(f"환경 변수 {key} 설정이 필요합니다.")
        return value

    @classmethod
    def load_config(cls):
        """
        API 키와 타임아웃 등 여러 환경 변수를 안전하게 로드하고 검증합니다.
        """
        config = {
            "GEMINI_API_KEY": cls.get_env("GEMINI_API_KEY", required=True),
            "ANTIGRAVITY_API_KEY": cls.get_env("ANTIGRAVITY_API_KEY", required=True),
            "STORAGE_ENDPOINT_URL": cls.get_env("STORAGE_ENDPOINT_URL", required=True),
            "RETRY_ATTEMPTS": int(cls.get_env("RETRY_ATTEMPTS", "3")),
            "TIMEOUT_SECONDS": int(cls.get_env("TIMEOUT_SECONDS", "15"))
        }
        logger.info("환경 설정 로드 및 검증 완료.")
        return config

# 싱글톤 설정 객체 생성
try:
    APP_CONFIG = ConfigManager.load_config()
except ValueError as e:
    logger.error("초기 설정 로드 실패. 프로그램을 종료하거나 점검하세요.")
    # 개발 초기에는 예외를 발생시키되, 나중에는 다른 Fail-safe(UI 알림 등)로 전환 가능
    # 현재는 안전한 종료를 위함
