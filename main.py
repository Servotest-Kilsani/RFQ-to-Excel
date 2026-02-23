import os
import sys
import fitz  # PyMuPDF
from config_manager import logger
from gemini_client import GeminiClient
from storage_client import StorageClient
from excel_generator import ExcelGenerator

import pdfplumber

def extract_text_from_file(file_path: str) -> str:
    """
    입력된 파일(PDF 또는 TXT)로부터 텍스트를 추출합니다.
    - PDF: pdfplumber를 활용하여 표(Table) 구조와 텍스트를 모두 파싱합니다.
           표의 경우 레이아웃을 최대한 유지하여 LLM이 분석하기 좋게 변환합니다.
    - TXT: 기본 텍스트 파일 읽기.
    """
    if not os.path.exists(file_path):
        logger.error(f"파일을 찾을 수 없습니다: {file_path}")
        raise FileNotFoundError(f"'{file_path}' 경로를 확인해주세요.")

    ext = os.path.splitext(file_path)[1].lower()
    text_content = []

    try:
        if ext == '.pdf':
            logger.info(f"PDF 텍스트 및 표 추출 시작 (pdfplumber 활용): {file_path}")
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    # 1. 텍스트 추출 (레이아웃 유지)
                    page_text = page.extract_text(layout=True)
                    if page_text:
                        text_content.append(page_text)
                        
                    # 2. 표(Table) 추출
                    tables = page.extract_tables()
                    for table in tables:
                        # 표 데이터를 CSV/Markdown 느낌의 문자열 격자로 변환하여 LLM 인지도 상승
                        if table:
                            table_str = "\n".join([" | ".join(str(cell) if cell else "" for cell in row) for row in table])
                            text_content.append("\n[표 데이터]\n" + table_str + "\n")
                            
            return "\n--- 페이지/섹션 구분 ---\n".join(text_content)
        elif ext in ['.txt', '.md']:
            logger.info(f"일반 텍스트 추출 시작: {file_path}")
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()
        else:
            raise ValueError(f"지원하지 않는 파일 형식입니다: {ext}")
            
        return text

    except Exception as e:
        logger.error(f"텍스트 추출 과정에서 오류 발생: {e}")
        raise RuntimeError("문서 텍스트 추출에 실패했습니다.") from e

def process_rfq_workflow(input_file_id: str, logger_callback=None, is_local_file: bool = True, confirmation_callback=None) -> str:
    """
    5단계 제어 파이프라인 (Business Logic 시퀀스)
    1. Input: Storage API에서 문서 다운로드 (또는 로컬 파일 로드)
    2. Process 1: PDF Parser를 통한 텍스트 및 표 파싱
    3. Process 2: Gemini Pro 리스크 분석 및 대응책 생성
    4. Process 3: Excel Engine 변환
    5. Output: 생성된 엑셀 파일 링크/경로 제공
    
    Returns:
        str: 성공 시 최종 엑셀 파일의 절대 경로 반환
    """
    def log(msg, level="INFO"):
        if logger_callback:
            logger_callback(msg, level)
        if level == "INFO":
            logger.info(msg)
        elif level == "WARNING":
            logger.warning(msg)
        elif level == "ERROR":
            logger.error(msg)
        elif level == "CRITICAL":
            logger.critical(msg)

    log("====== RFQ-to-Excel 5단계 프로세스 시작 ======")
    
    try:
        gemini = GeminiClient()
        storage = StorageClient()
        excel_gen = ExcelGenerator()
    except Exception as e:
        log(f"시스템 초기화 실패 (API 연결 준비 에러): {e}", "CRITICAL")
        raise RuntimeError(f"초기화 실패: {e}")

    try:
        # [Step 1: Input (PDF Uploader / Downloader)]
        if is_local_file:
            input_path = input_file_id # 로컬 테스트용
        else:
            log("Step 1: Storage API에서 문서 다운로드 진행")
            input_path = storage.download_file(input_file_id)

        # [Step 2: Process 1 (PDF Parser)]
        log("Step 2: PDF Parsing을 통한 데이터 객체화 진행")
        raw_text = extract_text_from_file(input_path)
        logger.debug(f"추출된 텍스트 길이 (문자수): {len(raw_text)}")
        
        # [NEW] 원본 텍스트를 동일한 이름의 .txt 파일로 저장
        base_name = os.path.splitext(os.path.basename(input_path))[0]
        output_dir = "output"
        os.makedirs(output_dir, exist_ok=True)
        txt_output_path = os.path.join(output_dir, f"{base_name}.txt")
        with open(txt_output_path, "w", encoding="utf-8") as tf:
            tf.write(raw_text)
        log(f"PDF에서 추출한 전체 텍스트를 다음 경로에 저장했습니다: {txt_output_path}")

        # [Step 3: Process 2 (Gemini Pro)]
        log("Step 3: Gemini Pro AI 리스크 분석 및 Countermeasure 생성 중... (최대 1분 소요)")
        structured_data = gemini.extract_structured_data(raw_text)

        if not structured_data:
            log("추출된 데이터가 없습니다. 프로세스를 종료합니다.", "WARNING")
            raise ValueError("LLM에서 정형 데이터를 추출하지 못했습니다.")

        # [NEW] 사용자 확인(필터링) 루틴
        if confirmation_callback:
            log("데이터 추출 완료. 사용자의 항목 선별(Confirmation)을 대기합니다...")
            structured_data = confirmation_callback(structured_data)
            if not structured_data:
                log("모든 데이터가 제외되었거나 사용자가 프로세스를 취소했습니다.", "WARNING")
                raise ValueError("사용자에 의해 엑셀 변환 작업이 취소되었습니다.")
            log(f"최종적으로 {len(structured_data)}건의 데이터를 변환합니다.")

        # (선택) Storage API 통신 백업
        storage_result = storage.save_data(
            {"source_file": os.path.basename(input_path), "parsed_data": structured_data},
            filename_prefix="rfq"
        )

        # [Step 4: Process 3 (Excel Engine)]
        log("Step 4: Excel Engine 데이터프레임 변환 및 스타일링...")
        base_name = os.path.splitext(os.path.basename(input_path))[0]
        output_name = f"RFQ_Result_{base_name}.xlsx"
        
        excel_file_path = excel_gen.generate_excel(structured_data, output_filename=output_name)
        
        # [Step 5: Output (Download Link)]
        log(f"Step 5: 프로세스 완료. 최종 엑셀 파일이 준비되었습니다.")
        
        abs_path = os.path.abspath(excel_file_path)
        log(f"👉 [Output Link] File Path: {abs_path}")
        log("====== RFQ-to-Excel 프로세스 정상 종료 ======")
        
        return abs_path

    except Exception as e:
        log(f"프로세스 중 시스템 오류 발생: {e}", "ERROR")
        logger.critical(f"상세 에러 내역:", exc_info=True)
        raise e


if __name__ == "__main__":
    import sys

    # CLI 환경에서의 사용자 확인용 콜백 함수
    def cli_confirmation(data: list) -> list:
        print("\n=== [추출된 요구사항 항목 확인] ===")
        selected_data = []
        for i, item in enumerate(data):
            print(f"\n[{i+1}/{len(data)}] 요구도 번호: {item.get('Requirement_ID', 'None')}")
            print(f"원문: {item.get('Original_Text', '')}")
            # 입력을 받음
            choice = input("\n> 이 항목을 엑셀에 포함하시겠습니까? (Y/n, 종료=q): ").strip().lower()
            if choice == 'q':
                return []
            if choice in ['y', 'yes', '']:
                selected_data.append(item)
                print(" -> [포함됨]")
            else:
                print(" -> [제외됨]")
        return selected_data

    try:
        print("\n==============================================")
        print("    RFQ-to-Excel (요구사항 명세서 정형화 시스템)   ")
        print("==============================================\n")
        
        while True:
            user_input = input("분석할 RFQ 파일 경로를 입력하세요 (종료하려면 'q' 또는 'exit' 입력): ").strip()
            
            if user_input.lower() in ['q', 'exit']:
                print("프로그램을 종료합니다.")
                break
                
            if not user_input:
                print("파일 경로가 입력되지 않았습니다. 다시 입력해 주세요.")
                continue
                
            # 파일이 로컬인지 Storage ID인지 간단하게 구분 (현재는 로컬 파일로 가정)
            is_local = True
            if not os.path.exists(user_input):
                print(f"[{user_input}] 파일을 로컬에서 찾을 수 없습니다.")
                choice = input("Antigravity Storage에서 다운로드(ID로 식별)하시겠습니까? (y/n): ").strip().lower()
                if choice == 'y':
                    is_local = False
                else:
                    continue

            process_rfq_workflow(user_input, is_local_file=is_local, confirmation_callback=cli_confirmation)
            print("\n----------------------------------------------\n")

    except KeyboardInterrupt:
        logger.warning("\n사용자에 의해 강제 종료되었습니다.")
        sys.exit(0)
