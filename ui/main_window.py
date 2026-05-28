from PyQt6.QtWidgets import QMainWindow, QTabWidget, QWidget, QVBoxLayout
from PyQt6.QtCore import Qt
from ui.tabs.compress_tab import CompressTab
from ui.tabs.organizer_tab import OrganizerTab
from ui.tabs.duplicate_tab import DuplicateTab

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PDF Toolbox - Compression & Organization")
        self.resize(1000, 700)
        self.init_ui()

    def init_ui(self):
        # Main widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Tabs
        self.tabs = QTabWidget()
        
        self.compress_tab = CompressTab()
        self.organizer_tab = OrganizerTab()
        self.duplicate_tab = DuplicateTab()
        
        self.tabs.addTab(self.compress_tab, "Compress PDFs")
        self.tabs.addTab(self.organizer_tab, "Smart Organizer")
        self.tabs.addTab(self.duplicate_tab, "Duplicate Finder")
        
        layout.addWidget(self.tabs)
        
        # Status Bar
        self.statusBar().showMessage("Ready")
    
    def closeEvent(self, event):
        """Save settings when the window is closed."""
        self.compress_tab.save_settings()
        super().closeEvent(event)
