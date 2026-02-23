import pandas as pd
import os
import time
from openpyxl.styles import PatternFill, Font, Alignment
from config_manager import logger

class ExcelGenerator:
    """
    정형화된 JSON 형태의 데이터를 받아 Excel(xlsx) 파일로 구조화하는 클래스입니다.
    """
    def __init__(self, output_dir: str = "output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def generate_excel(self, data: list, output_filename: str = "RFQ_Result.xlsx") -> str:
        """
        딕셔너리 리스트를 Pandas DataFrame으로 변환 후 Excel 형식으로 내보냅니다.
        요구사항 ID, 원문, 카테고리, 대응책, Remark 컬럼으로 매핑하며 Openpyxl을 통해 스타일을 지정합니다.
        """
        if not data:
            logger.warning("엑셀로 변환할 빈 데이터 리스트가 전달되었습니다.")
            return ""

        file_path = os.path.join(self.output_dir, output_filename)

        try:
            logger.info(f"데이터 {len(data)}건 엑셀 변환 (스타일링 포함) 준비 중...")
            
            # 컬럼 매핑 및 데이터 삽입
            processed_data = []
            for item in data:
                processed_data.append({
                    "요구도 번호": item.get("Requirement_ID", ""),
                    "요구도 내용": item.get("Original_Text", ""),
                    "대응방안": item.get("Countermeasure", ""),
                    "비고": ""
                })

                
            df = pd.DataFrame(processed_data)
            
            def save_to_writer(path):
                # Pandas와 Openpyxl 엔진 연결
                with pd.ExcelWriter(path, engine='openpyxl') as writer:
                    df.to_excel(writer, index=False, sheet_name='Requirements')
                    
                    worksheet = writer.sheets['Requirements']
                    
                    # 헤더 스타일 정의 (가독성 향상)
                    header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
                    header_font = Font(color="FFFFFF", bold=True)
                    center_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                    wrap_alignment = Alignment(vertical="center", wrap_text=True)

                    # 1. 헤더 스타일 적용
                    for cell in worksheet[1]:
                        cell.fill = header_fill
                        cell.font = header_font
                        cell.alignment = center_alignment

                    # 2. 열 너비 자동 조절 및 본문 텍스트 래핑
                    column_widths = {
                        'A': 15,  # 요구도 번호
                        'B': 60,  # 요구도 내용 (넓게)
                        'C': 40,  # 대응방안
                        'D': 20   # 비고
                    }
                    
                    for col_letter, width in column_widths.items():
                        worksheet.column_dimensions[col_letter].width = width
                        
                    # 본문 셀 Alignment 설정 (가운데 정렬 및 줄바꿈 적용)
                    for row in worksheet.iter_rows(min_row=2, max_row=worksheet.max_row, min_col=1, max_col=worksheet.max_column):
                        for idx, cell in enumerate(row):
                            if idx == 1: # '요구도 내용' 컬럼 (B열)은 좌측 정렬
                                cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
                            else:
                                cell.alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)

            try:
                save_to_writer(file_path)
            except PermissionError:
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                base, ext = os.path.splitext(output_filename)
                new_filename = f"{base}_{timestamp}{ext}"
                file_path = os.path.join(self.output_dir, new_filename)
                logger.warning(f"원본 엑셀 파일이 열려있거나 접근이 제한되어, 새로운 이름으로 우회 저장합니다: {new_filename}")
                save_to_writer(file_path)

            logger.info(f"정형 데이터 Excel 생성 완료: {file_path}")
            return file_path

        except Exception as e:
            logger.error(f"엑셀 변환 중 로직 에러 발생: {e}")
            raise RuntimeError("정형 데이터를 Excel 파일로 출력하는데 실패했습니다.") from e
