import sys
import os
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QPushButton, QLabel, QLineEdit, 
                               QFileDialog, QTextEdit, QProgressBar, QMessageBox,
                               QDialog, QListWidget, QListWidgetItem, QDialogButtonBox)
from PySide6.QtCore import QThread, Signal, Qt
import queue

from main import process_rfq_workflow

class RfqWorker(QThread):
    """
    메인 GUI 쓰레드가 멈추지 않도록 무거운 프로세스를 백그라운드에서 실행하는 워커 쓰레드
    """
    # 진행 상태(로그) 및 최종 결과를 GUI로 전달하기 위한 시그널
    log_signal = Signal(str)
    finished_signal = Signal(str) # 성공 시 파일 경로 전달
    error_signal = Signal(str)    # 오류 발생 시 오류 메시지 전달
    confirm_signal = Signal(list) # 사용자 피드백용 (데이터 확인)

    def __init__(self, file_path: str):
        super().__init__()
        self.file_path = file_path
        self._confirm_queue = queue.Queue()

    def receive_confirmation(self, selected_indices):
        self._confirm_queue.put(selected_indices)

    def run(self):
        try:
            # 외부에서 로깅 시그널을 받을 수 있도록 콜백 래퍼 작성
            def logger_callback(msg, level="INFO"):
                self.log_signal.emit(f"[{level}] {msg}")

            # GUI에서 사용자가 항목을 선택할 수 있도록 콜백 제어
            def gui_confirmation(data):
                self.confirm_signal.emit(data)
                # GUI 창(메인 스레드)에서 입력을 마칠 때까지 대기
                selected_indices = self._confirm_queue.get() 
                if selected_indices is None:
                    return []
                return [data[i] for i in selected_indices]

            # 로컬 파일 기준 (추후 Storage 연동 시 is_local_file 분기 가능)
            result_path = process_rfq_workflow(
                input_file_id=self.file_path, 
                logger_callback=logger_callback,
                is_local_file=True,
                confirmation_callback=gui_confirmation
            )
            
            self.finished_signal.emit(result_path)

        except Exception as e:
            self.error_signal.emit(str(e))


class RfqToExcelApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RFQ-to-Excel (요구사항 정형화 시스템)")
        self.resize(800, 600)
        self.setStyleSheet(self._get_main_stylesheet())
        
        self.init_ui()

    def _get_main_stylesheet(self) -> str:
        return """
            QMainWindow {
                background-color: #2b2b2b;
            }
            QWidget {
                color: #e0e0e0;
                font-family: 'Malgun Gothic', 'Segoe UI', sans-serif;
                font-size: 13px;
            }
            QLineEdit {
                border: 2px solid #555;
                border-radius: 6px;
                padding: 8px;
                background-color: #3b3b3b;
                selection-background-color: #007acc;
            }
            QLineEdit:hover {
                border-color: #777;
            }
            QPushButton {
                background-color: #007acc;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 15px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0098ff;
            }
            QPushButton:pressed {
                background-color: #005a9e;
            }
            QPushButton:disabled {
                background-color: #555555;
                color: #888888;
            }
            QTextEdit {
                background-color: #1e1e1e;
                color: #4CAF50;
                font-family: Consolas, monospace;
                font-size: 13px;
                border: 1px solid #444;
                border-radius: 6px;
                padding: 10px;
            }
            QProgressBar {
                border: 1px solid #555;
                border-radius: 6px;
                text-align: center;
                background-color: #3b3b3b;
                height: 12px;
            }
            QProgressBar::chunk {
                background-color: #007acc;
                border-radius: 6px;
            }
        """

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # 1. 파일 선택 영역
        file_layout = QHBoxLayout()
        self.file_input = QLineEdit()
        self.file_input.setPlaceholderText("분석할 RFQ 파일 (.txt, .pdf) 경로를 선택하세요...")
        self.file_input.setReadOnly(True)
        
        btn_browse = QPushButton("파일 찾기")
        btn_browse.clicked.connect(self.browse_file)
        
        file_layout.addWidget(self.file_input)
        file_layout.addWidget(btn_browse)
        main_layout.addLayout(file_layout)

        # 2. 콘솔/로그 출력 창
        self.log_console = QTextEdit()
        self.log_console.setReadOnly(True)
        main_layout.addWidget(self.log_console)

        # 3. 진행 상태 바
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        main_layout.addWidget(self.progress_bar)

        # 4. 하단 버튼 영역
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(15)
        self.btn_run = QPushButton("⚡ Excel 변환 시작")
        self.btn_run.setMinimumHeight(45)
        self.btn_run.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.btn_run.clicked.connect(self.start_processing)
        
        self.btn_open_folder = QPushButton("📁 결과 폴더 열기")
        self.btn_open_folder.setMinimumHeight(45)
        self.btn_open_folder.setStyleSheet("background-color: #2b7a0b;") # 차별화된 색상
        self.btn_open_folder.setEnabled(False) # 완료 전까지 비활성화
        self.btn_open_folder.clicked.connect(self.open_result_folder)

        btn_layout.addWidget(self.btn_run)
        btn_layout.addWidget(self.btn_open_folder)
        main_layout.addLayout(btn_layout)

        # 앱 초기화 메시지
        self.append_log("[System] GUI 초기화 완료. 분석할 파일을 선택해주세요.")
        self.result_path = ""

    def append_log(self, text):
        self.log_console.append(text)
        # 스크롤을 항상 가장 아래로
        scrollbar = self.log_console.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def browse_file(self):
        options = QFileDialog.Options()
        file_path, _ = QFileDialog.getOpenFileName(
            self, "임포트할 RFQ 문서 선택", "", 
            "텍스트 및 PDF 문서 (*.txt *.md *.pdf);;모든 파일 (*)", options=options
        )
        if file_path:
            self.file_input.setText(file_path)
            self.append_log(f"[Action] 파일 선택됨: {file_path}")

    def start_processing(self):
        file_path = self.file_input.text().strip()
        if not file_path or not os.path.exists(file_path):
            QMessageBox.warning(self, "경고", "먼저 올바른 파일을 선택해주세요.")
            return

        # UI 상태 변경 (중복 실행 방지)
        self.btn_run.setEnabled(False)
        self.btn_open_folder.setEnabled(False)
        self.progress_bar.setRange(0, 0) # 무한 로딩 인디케이터 시작
        self.log_console.clear()
        
        self.append_log("[System] 프로세스 시작을 요청합니다...")

        # 워커 쓰레드 생성 및 로직 분리 (GUI 응답 없음 방지)
        self.worker = RfqWorker(file_path)
        self.worker.log_signal.connect(self.append_log)
        self.worker.finished_signal.connect(self.on_processing_finished)
        self.worker.error_signal.connect(self.on_processing_error)
        self.worker.confirm_signal.connect(self.show_confirmation_dialog)
        
        self.worker.start()

    def show_confirmation_dialog(self, data):
        # 모델 분석이 끝나고 엑셀에 적기 전에 사용자에게 물어보기
        dialog = QDialog(self)
        dialog.setWindowTitle("요구사항 항목 선별 및 확인")
        dialog.resize(700, 450)
        layout = QVBoxLayout(dialog)
        
        layout.addWidget(QLabel("💡 다음 추출된 요구사항 중 엑셀 최종본에 포함할 항목들을 선택하세요:"))
        
        list_widget = QListWidget()
        list_widget.setStyleSheet("""
            QListWidget {
                background-color: #333333;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 5px;
            }
            QListWidget::item {
                padding: 10px;
                border-bottom: 1px solid #444;
            }
            QListWidget::item:hover {
                background-color: #444444;
            }
            QListWidget::item:selected {
                background-color: #007acc;
            }
        """)
        for i, item in enumerate(data):
            req_id = item.get("Requirement_ID", "None")
            text = item.get("Original_Text", "")
            list_item = QListWidgetItem(f"[{req_id}] {text}")
            # 체크박스 활성화 및 기본값=체크됨
            list_item.setFlags(list_item.flags() | Qt.ItemIsUserCheckable)
            list_item.setCheckState(Qt.Checked)
            list_item.setData(Qt.UserRole, i)
            list_widget.addItem(list_item)
            
        layout.addWidget(list_widget)
        
        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.button(QDialogButtonBox.Ok).setText("✔ 선택된 항목만 포함하여 계속")
        btn_box.button(QDialogButtonBox.Cancel).setText("❌ 전체 취소")
        # 다이얼로그 버튼에도 스타일 적용
        btn_box.button(QDialogButtonBox.Ok).setStyleSheet("QPushButton { min-width: 150px; }")
        btn_box.button(QDialogButtonBox.Cancel).setStyleSheet("QPushButton { min-width: 100px; background-color: #c9302c; } QPushButton:hover { background-color: #d9534f; }")
        
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        layout.addWidget(btn_box)
        
        # 팝업 대기 (Modal)
        if dialog.exec() == QDialog.Accepted:
            selected_indices = []
            for i in range(list_widget.count()):
                item = list_widget.item(i)
                if item.checkState() == Qt.Checked:
                    selected_indices.append(item.data(Qt.UserRole))
            self.worker.receive_confirmation(selected_indices)
        else:
            self.worker.receive_confirmation(None) # 취소 시 전체 제외

    def on_processing_finished(self, result_path):
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        
        self.btn_run.setEnabled(True)
        self.btn_open_folder.setEnabled(True)
        
        self.result_path = result_path
        QMessageBox.information(self, "성공", "Excel 파일 생성이 완료되었습니다!")

    def on_processing_error(self, error_msg):
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        
        self.btn_run.setEnabled(True)
        QMessageBox.critical(self, "오류 발생", f"프로세스 중 오류가 발생했습니다:\n\n{error_msg}")

    def open_result_folder(self):
        if self.result_path and os.path.exists(self.result_path):
            # 윈도우 파일 탐색기에서 해당 파일이 선택된 상태로 폴더 열기
            os.system(f'explorer /select,"{self.result_path}"')
        else:
            QMessageBox.warning(self, "경고", "결과 파일을 찾을 수 없습니다.")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # 테마 설정 (선택사항)
    app.setStyle("Fusion")

    window = RfqToExcelApp()
    window.show()
    
    sys.exit(app.exec())
