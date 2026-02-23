import time
import json
import google.generativeai as genai
from config_manager import APP_CONFIG, logger

class GeminiClient:
    """
    Gemini API와의 통신을 담당하는 클래스.
    - 네트워크 지연 및 Rate Limit에 대비한 지수 백오프(Exponential Backoff) 재시도 로직 포함.
    - 예외 발생 시 안전하게 시스템이 처리할 수 있도록 에러 로깅.
    """
    def __init__(self):
        gemini_api_key = APP_CONFIG["GEMINI_API_KEY"]
        genai.configure(api_key=gemini_api_key)
        
        # [Process 2] 리스크 분석 및 대응책 생성을 위해 사용 가능한 최신 모델(Qutoa 문제 없는 flash 모델)을 사용합니다.
        self.model = genai.GenerativeModel('gemini-2.5-flash')
        self.max_retries = APP_CONFIG["RETRY_ATTEMPTS"]

    def analyze_text(self, prompt: str) -> str:
        """
        주어진 텍스트 프롬프트를 Gemini에게 전송하고 응답을 반환합니다.
        실패 시 정해진 횟수만큼 지수 백오프 재시도를 수행합니다.
        """
        # 테스트 편의상 빈 값이면 에러를 내뿜습니다.
        if APP_CONFIG.get("GEMINI_API_KEY", "") == "your_gemini_api_key_here":
            logger.warning("API 키가 임시값입니다. 실제 분석을 위해서는 올바른 키를 .env 에 입력해야 합니다.")
            # return mock logic removed to force real parsing


        attempt = 0
        backoff = 1  # 1초부터 시작

        while attempt < self.max_retries:
            try:
                logger.info(f"Gemini API 요청 시도 ({attempt + 1}/{self.max_retries})")
                
                # 타임아웃 방어 관련은 genai 내부 설정 또는 시스템 레벨에서 처리
                response = self.model.generate_content(prompt)
                
                if response.text:
                    logger.info("Gemini API 응답 성공.")
                    return response.text
                else:
                    logger.warning("Gemini에서 빈 응답이 반환되었습니다.")
                    return ""

            except Exception as e:
                attempt += 1
                logger.error(f"Gemini API 통신 에러 발생: {e}")
                
                if attempt >= self.max_retries:
                    logger.critical("최대 재시도 횟수 초과. 응답을 받을 수 없습니다.")
                    raise RuntimeError("Gemini API 통신 최종 실패") from e
                
                logger.info(f"{backoff}초 후 재시도합니다...")
                time.sleep(backoff)
                backoff *= 2  # 지수 백오프 적용

    def extract_structured_data(self, document_text: str) -> list:
        """
        문서 원문을 입력받아 정형화된 JSON 형태의 딕셔너리 리스트로 추출합니다.
        요구사항 번호(Requirement ID), 원문/내용(Original Text), 카테고리(Category)를 
        포함하도록 JSON 스키마를 고정합니다.
        """
        # 프롬프트 엔지니어링 수행
        prompt = f"""
        다음은 프로젝트 요구사항 명세서 원문입니다.
        전문가 관점에서 원문에 기재된 **모든 요구사항들을 물리적으로 단 하나도 빠짐없이** 추출하고 분석해야 합니다.
        발생 가능한 리스크를 파악하여 최적의 대비/대응책(Countermeasure)을 도출하십시오.

        [강제 적용 규칙 (매우 중요!!)]
        1. 명세서에 존재하는 **모든 요구사항 내용을 100% 누락 없이 전수 추출**하세요. 내용을 임의로 요약하거나 생략하면 안 됩니다.
        2. 원문의 요구도 번호를 마음대로 바꾸거나 접두사(REQ- 등)를 붙이지 말고, **원문에 기재된 숫자/번호를 그대로 추종하여 "Requirement_ID"에 정확히 기입**하세요.
        3. 원문 내용 역시 "Original_Text" 밸류에 변경 없이 그대로 기입하세요.

        **필수 추출 항목 및 JSON 키 (반드시 아래의 영문 키 이름으로 배열 안에 작성할 것)**
        - "Requirement_ID": 원문에 명시된 원본 요구도 번호 (그대로 전사)
        - "Category": 해당 요구사항의 카테고리 (기능, 비기능, 보안, 성능 등 자동 분류)
        - "Original_Text": 요구사항 원문 내용 (누락 없이 원문을 100% 그대로 반영)
        - "Countermeasure": 해당 요구사항을 충족시키기 위한 구체적인 대응책 및 리스크 방지 설계 방안
        
        [도움말] 추가적인 부연 설명 없이 "오직 올바른 JSON 배열" 데이터만 응답해야 합니다.

        [요구사항 문서 원문]
        {document_text}
        """

        raw_response = self.analyze_text(prompt)

        # JSON 파싱 (프롬프트 결과가 코드 블록(```json ... ```)으로 올 수 있으므로 정제)
        cleaned_text = raw_response.strip()
        if cleaned_text.startswith("```json"):
            cleaned_text = cleaned_text[7:]
        if cleaned_text.startswith("```"):
            cleaned_text = cleaned_text[3:]
        if cleaned_text.endswith("```"):
            cleaned_text = cleaned_text[:-3]

        try:
            data = json.loads(cleaned_text.strip())
            logger.info(f"정형 데이터 {len(data)}건 추출 완료.")
            return data
        except json.JSONDecodeError as e:
            logger.error(f"JSON 파싱 에러. 원본 응답:\n{raw_response}")
            raise ValueError("Gemini 응답을 JSON으로 파싱할 수 없습니다.") from e
