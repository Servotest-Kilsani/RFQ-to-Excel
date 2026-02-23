import requests
import json
import os
from datetime import datetime
from config_manager import APP_CONFIG, logger

class StorageClient:
    """
    Antigravity Storage API와의 통신을 관리하는 클래스입니다.
    네트워크 단절이나 API 오류 시 데이터 유실을 막기 위해 로컬 파일로 백업하는 Fail-safe 장치가 구현되어 있습니다.
    """
    def __init__(self):
        self.endpoint = APP_CONFIG["STORAGE_ENDPOINT_URL"]
        self.api_key = APP_CONFIG["ANTIGRAVITY_API_KEY"]
        self.timeout = APP_CONFIG["TIMEOUT_SECONDS"]

    def save_data(self, data: dict, filename_prefix: str = "rfq_metadata") -> bool:
        """
        [Output/Backup 용도] 추출된 메타데이터를 Storage API에 저장합니다.
        실패 시 로컬 '.json' 파일로 안전하게 백업합니다.
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        try:
            logger.info("Storage API 저장 요청 중...")
            response = requests.post(
                self.endpoint, 
                headers=headers, 
                json=data, 
                timeout=self.timeout
            )
            response.raise_for_status()
            logger.info("Storage API 데이터 저장 성공.")
            return True

        except (requests.exceptions.RequestException, requests.exceptions.Timeout) as e:
            logger.error(f"Storage API 통신 실패: {e}")
            self._fallback_local_save(data, filename_prefix)
            return False

    def _fallback_local_save(self, data: dict, prefix: str):
        """
        단절 시 데이터를 잃어버리지 않게 로컬에 JSON 파일로 저장합니다 (Fail-safe).
        """
        os.makedirs("backups", exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join("backups", f"{prefix}_backup_{timestamp}.json")
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            logger.warning(f"데이터 통신 실패로 로컬 경로에 안전 백업 완료: {filepath}")
        except IOError as io_e:
            logger.critical(f"로컬 백업 기록 중 치명적 쓰기 에러 발생: {io_e}")
            # 여기서도 실패하면 시스템 메모리에 들고있거나 에러 강제 발생
            raise RuntimeError("데이터 저장 및 로컬 백업 모두 실패했습니다.") from io_e

    def download_file(self, file_id: str, download_dir: str = "downloads") -> str:
        """
        [Input: PDF Uploader] Antigravity Storage에서 원본 문서를 다운로드 받습니다.
        """
        os.makedirs(download_dir, exist_ok=True)
        # 실제 환경에서는 file_id로 확장자나 원본 파일명을 획득해야 하지만, 현재는 예시로 처리
        filepath = os.path.join(download_dir, f"{file_id}.pdf")
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        try:
            logger.info(f"Storage API에서 원본 문서 다운로드 중 (ID: {file_id})...")
            # 다운로드 API Endpoint 구현 예시 (실제 Endpoint에 맞춰 수정 필요)
            download_url = f"{self.endpoint}/download/{file_id}"
            
            # API 연동 테스트를 위해 Dummy로 다운로드 완료 처리 (실 연동 시 활성화)
            # response = requests.get(download_url, headers=headers, timeout=self.timeout)
            # response.raise_for_status()
            # with open(filepath, 'wb') as f:
            #     f.write(response.content)
            
            logger.info(f"문서 다운로드 완료(모사): {filepath}")
            return filepath
            
        except requests.exceptions.RequestException as e:
            logger.error(f"원본 문서 다운로드 실패: {e}")
            raise FileNotFoundError(f"Storage에서 문서({file_id})를 가져올 수 없습니다.") from e
