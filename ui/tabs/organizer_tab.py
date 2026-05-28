from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                             QLabel, QFileDialog, QListWidget, QTableWidget, 
                             QTableWidgetItem, QHeaderView, QProgressBar,
                             QComboBox, QCheckBox)
from core.workers import OrganizeWorker
import json

class OrganizerTab(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Files Selection
        file_layout = QHBoxLayout()
        self.file_list = QListWidget()
        btn_add = QPushButton("Add PDFs to Organize")
        btn_add.clicked.connect(self.add_files)
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self.file_list.clear)
        
        file_layout.addWidget(self.file_list)
        
        btn_layout = QVBoxLayout()
        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_clear)
        btn_layout.addStretch()
        file_layout.addLayout(btn_layout)
        
        layout.addWidget(QLabel("1. Select Files"))
        layout.addLayout(file_layout)
        
        # Rules Table
        self.rules_table = QTableWidget(0, 3)
        self.rules_table.setHorizontalHeaderLabels(["Target Folder", "Keywords (comma separated)", "Regex?"])
        self.rules_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        
        rule_btn_layout = QHBoxLayout()
        btn_add_rule = QPushButton("Add Rule")
        btn_add_rule.clicked.connect(self.add_rule)
        btn_remove_rule = QPushButton("Remove Selected Rule")
        btn_remove_rule.clicked.connect(self.remove_rule)
        
        rule_btn_layout.addWidget(btn_add_rule)
        rule_btn_layout.addWidget(btn_remove_rule)
        rule_btn_layout.addStretch()
        
        layout.addWidget(QLabel("2. Define Categorization Rules"))
        layout.addWidget(self.rules_table)
        layout.addLayout(rule_btn_layout)
        
        # Action settings
        action_layout = QHBoxLayout()
        self.action_combo = QComboBox()
        self.action_combo.addItems(["Copy", "Move"])
        action_layout.addWidget(QLabel("Action:"))
        action_layout.addWidget(self.action_combo)
        
        self.chk_auto_create = QCheckBox("Automatically create new rules/folders for unknown files")
        self.chk_auto_create.setChecked(True)
        action_layout.addSpacing(20)
        action_layout.addWidget(self.chk_auto_create)
        action_layout.addStretch()
        
        # Run Controls
        self.btn_run = QPushButton("Run Organizer")
        self.btn_run.clicked.connect(self.start_organizing)
        self.progress_bar = QProgressBar()
        self.status_label = QLabel("Ready")
        
        layout.addLayout(action_layout)
        layout.addWidget(self.btn_run)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status_label)
        
        # Add a default rule
        self.add_rule_row("Invoices", "invoice, receipt, total due", "False")

    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select PDF files", "", "PDF Files (*.pdf)")
        if files:
            self.file_list.addItems(files)

    def add_rule(self):
        self.add_rule_row("NewFolder", "keyword", "False")
        
    def add_rule_row(self, folder, keywords, is_regex):
        row = self.rules_table.rowCount()
        self.rules_table.insertRow(row)
        self.rules_table.setItem(row, 0, QTableWidgetItem(folder))
        self.rules_table.setItem(row, 1, QTableWidgetItem(keywords))
        
        combo = QComboBox()
        combo.addItems(["False", "True"])
        combo.setCurrentText(is_regex)
        self.rules_table.setCellWidget(row, 2, combo)

    def remove_rule(self):
        current_row = self.rules_table.currentRow()
        if current_row >= 0:
            self.rules_table.removeRow(current_row)

    def get_rules(self):
        rules = []
        for row in range(self.rules_table.rowCount()):
            folder = self.rules_table.item(row, 0).text()
            keywords_raw = self.rules_table.item(row, 1).text()
            
            # Safely get the combo box widget
            combo = self.rules_table.cellWidget(row, 2)
            is_regex = combo.currentText() == "True" if combo else False
            
            keywords = [k.strip() for k in keywords_raw.split(',') if k.strip()]
            rules.append({
                'folder': folder,
                'keywords': keywords,
                'is_regex': is_regex
            })
        return rules

    def start_organizing(self):
        if self.file_list.count() == 0:
            self.status_label.setText("No files to organize")
            return
            
        target_dir = QFileDialog.getExistingDirectory(self, "Select Target Base Directory")
        if not target_dir:
            return
            
        files = [self.file_list.item(i).text() for i in range(self.file_list.count())]
        rules = self.get_rules()
        action = self.action_combo.currentText().lower()
        auto_create = self.chk_auto_create.isChecked()
        
        self.worker = OrganizeWorker(files, target_dir, rules, action, auto_create)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.organization_finished)
        self.worker.rule_created.connect(self.on_rule_created)
        
        self.btn_run.setEnabled(False)
        self.worker.start()

    def on_rule_created(self, folder, keywords, is_regex):
        # Check if the folder already exists in the rules table to avoid duplicates
        exists = False
        for row in range(self.rules_table.rowCount()):
            item = self.rules_table.item(row, 0)
            if item and item.text().lower() == folder.lower():
                exists = True
                break
        if not exists:
            self.add_rule_row(folder, keywords, "True" if is_regex else "False")

    def update_progress(self, val, text):
        self.progress_bar.setValue(val)
        self.status_label.setText(text)

    def organization_finished(self, success, text):
        self.btn_run.setEnabled(True)
        self.status_label.setText(text)
        if success:
            self.progress_bar.setValue(100)
