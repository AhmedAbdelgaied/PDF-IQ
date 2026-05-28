from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                             QLabel, QFileDialog, QTreeWidget, QTreeWidgetItem,
                             QComboBox, QMessageBox, QHeaderView)
from PyQt6.QtCore import Qt
from core.workers import DuplicateWorker
from core.duplicate_finder import DuplicateFinder
import os

class DuplicateTab(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.duplicates = {}
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Top controls
        top_layout = QHBoxLayout()
        self.btn_select_dir = QPushButton("Select Directory to Scan")
        self.btn_select_dir.clicked.connect(self.select_directory)
        self.lbl_dir = QLabel("No directory selected")
        
        self.check_type_combo = QComboBox()
        self.check_type_combo.addItems(["Deep Check (Hash File Content)", "Quick Check (File Size Only)"])
        
        self.btn_scan = QPushButton("Start Scan")
        self.btn_scan.clicked.connect(self.start_scan)
        self.btn_scan.setEnabled(False)
        
        top_layout.addWidget(self.btn_select_dir)
        top_layout.addWidget(self.lbl_dir)
        top_layout.addStretch()
        top_layout.addWidget(self.check_type_combo)
        top_layout.addWidget(self.btn_scan)
        
        layout.addLayout(top_layout)
        
        # Results Tree
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["File Name / Hash Group", "Size", "Path"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.tree)
        
        # Bottom controls
        bottom_layout = QHBoxLayout()
        self.lbl_status = QLabel("Ready")
        self.btn_resolve = QPushButton("Resolve (Keep Newest)")
        self.btn_resolve.clicked.connect(self.resolve_duplicates)
        self.btn_resolve.setEnabled(False)
        
        bottom_layout.addWidget(self.lbl_status)
        bottom_layout.addStretch()
        bottom_layout.addWidget(self.btn_resolve)
        
        layout.addLayout(bottom_layout)

    def select_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Directory to Scan")
        if directory:
            self.lbl_dir.setText(directory)
            self.btn_scan.setEnabled(True)

    def start_scan(self):
        directory = self.lbl_dir.text()
        if not os.path.isdir(directory):
            return
            
        deep_check = self.check_type_combo.currentIndex() == 0
        
        self.btn_scan.setEnabled(False)
        self.btn_resolve.setEnabled(False)
        self.tree.clear()
        self.duplicates = {}
        
        self.worker = DuplicateWorker(directory, deep_check)
        self.worker.progress.connect(self.lbl_status.setText)
        self.worker.finished.connect(self.scan_finished)
        self.worker.start()

    def scan_finished(self, duplicates_dict):
        self.duplicates = duplicates_dict
        self.btn_scan.setEnabled(True)
        
        if not self.duplicates:
            self.lbl_status.setText("Scan complete. No duplicates found.")
            return
            
        self.lbl_status.setText(f"Scan complete. Found {len(self.duplicates)} duplicate groups.")
        self.btn_resolve.setEnabled(True)
        
        # Populate tree
        for group_id, paths in self.duplicates.items():
            group_item = QTreeWidgetItem(self.tree)
            group_item.setText(0, f"Group: {group_id[:16]}...")
            group_item.setExpanded(True)
            
            for path in paths:
                child_item = QTreeWidgetItem(group_item)
                child_item.setText(0, os.path.basename(path))
                try:
                    size_kb = os.path.getsize(path) / 1024
                    child_item.setText(1, f"{size_kb:.1f} KB")
                except:
                    child_item.setText(1, "N/A")
                child_item.setText(2, path)

    def resolve_duplicates(self):
        if not self.duplicates:
            return
            
        reply = QMessageBox.question(
            self, 'Confirm Deletion',
            'Are you sure you want to delete all duplicates and keep only the newest file in each group?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            deleted_count = DuplicateFinder.resolve_duplicates(self.duplicates, keep_newest=True)
            self.lbl_status.setText(f"Deleted {deleted_count} duplicate files.")
            self.tree.clear()
            self.duplicates = {}
            self.btn_resolve.setEnabled(False)
