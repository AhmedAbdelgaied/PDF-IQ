import sys
import os
from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    
    # Set global style
    app.setStyle("Fusion")
    
    # We can load a stylesheet later if needed
    # with open("style.qss", "r") as f:
    #     app.setStyleSheet(f.read())

    window = MainWindow()
    window.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
