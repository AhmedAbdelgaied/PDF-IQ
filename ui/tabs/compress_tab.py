from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                             QLabel, QFileDialog, QTableWidget, QTableWidgetItem,
                             QHeaderView, QProgressBar, QSplitter, QCheckBox, 
                             QTabWidget, QFormLayout, QSpinBox, QDoubleSpinBox,
                             QScrollArea, QApplication, QComboBox)
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QPixmap
from core.workers import CompressWorker
from core.pdf_processor import PDFProcessor
import os

APP_ORG = "PDFToolbox"
APP_NAME = "PDFCompressor"

class CompressTab(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.current_page = 0
        self.current_page_comp = 0
        self.total_pages = 0
        self.zoom_orig = 1.0
        self.zoom_comp = 1.0
        
        self._syncing_scroll = False  # guard for scroll sync recursion
        self.init_ui()
        self.load_settings()
        self.toggle_settings_mode()
        self.setAcceptDrops(True)

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(5, 5, 5, 5)
        
        # Main splitter (Top Half for queue/settings, Bottom Half for Previews)
        main_splitter = QSplitter(Qt.Orientation.Vertical)
        
        # --- Top Half Widget ---
        top_widget = QWidget()
        top_layout = QHBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        
        # Top-Left: Queue Table & Controls
        queue_widget = QWidget()
        queue_layout = QVBoxLayout(queue_widget)
        queue_layout.setContentsMargins(0, 0, 0, 0)
        
        self.file_table = QTableWidget(0, 5)
        self.file_table.setHorizontalHeaderLabels(["File Name", "Pages", "Original Size", "Compressed Size", "Status"])
        self.file_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.file_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.file_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.file_table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.file_table.itemSelectionChanged.connect(self.update_preview)
        
        # Queue Buttons
        queue_btns_layout = QHBoxLayout()
        self.btn_add = QPushButton("Add PDFs")
        self.btn_add.clicked.connect(self.add_files)
        self.btn_remove = QPushButton("Remove Selected")
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear = QPushButton("Clear All")
        self.btn_clear.clicked.connect(self.clear_all)
        queue_btns_layout.addWidget(self.btn_add)
        queue_btns_layout.addWidget(self.btn_remove)
        queue_btns_layout.addWidget(self.btn_clear)
        
        # Execution Controls
        exec_btns_layout = QHBoxLayout()
        self.btn_compress_all = QPushButton("Compress All")
        self.btn_compress_all.clicked.connect(lambda: self.start_compression(selected_only=False))
        self.btn_compress_sel = QPushButton("Compress Selected")
        self.btn_compress_sel.clicked.connect(lambda: self.start_compression(selected_only=True))
        
        self.btn_pause = QPushButton("Pause")
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_pause.setEnabled(False)
        
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.clicked.connect(self.stop_compression)
        self.btn_stop.setEnabled(False)
        
        exec_btns_layout.addWidget(self.btn_compress_all)
        exec_btns_layout.addWidget(self.btn_compress_sel)
        exec_btns_layout.addWidget(self.btn_pause)
        exec_btns_layout.addWidget(self.btn_stop)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.status_label = QLabel("Ready")
        
        queue_layout.addWidget(QLabel("PDF Compression Queue (Drag & Drop Supported)"))
        queue_layout.addWidget(self.file_table)
        queue_layout.addLayout(queue_btns_layout)
        queue_layout.addLayout(exec_btns_layout)
        queue_layout.addWidget(self.progress_bar)
        queue_layout.addWidget(self.status_label)
        
        # Top-Right: Settings
        settings_widget = QWidget()
        settings_layout = QVBoxLayout(settings_widget)
        settings_layout.setContentsMargins(0, 0, 0, 0)
        
        self.chk_advanced = QCheckBox("Enable Custom Advanced Options")
        self.chk_advanced.toggled.connect(self.toggle_settings_mode)
        
        self.settings_tabs = QTabWidget()
        
        # Preset Tab
        self.tab_preset = QWidget()
        preset_lay = QVBoxLayout(self.tab_preset)
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(["screen", "ebook", "printer", "prepress", "default"])
        preset_lay.addWidget(QLabel("Select Quality Preset:"))
        preset_lay.addWidget(self.preset_combo)
        preset_lay.addStretch()
        self.settings_tabs.addTab(self.tab_preset, "Presets")
        
        # DPI Tab
        self.tab_dpi = QWidget()
        dpi_lay = QFormLayout(self.tab_dpi)
        self.color_resolution = QSpinBox()
        self.color_resolution.setRange(50, 600)
        self.color_resolution.setValue(150)
        dpi_lay.addRow("Color DPI:", self.color_resolution)
        
        self.gray_resolution = QSpinBox()
        self.gray_resolution.setRange(50, 600)
        self.gray_resolution.setValue(150)
        dpi_lay.addRow("Grayscale DPI:", self.gray_resolution)
        
        self.mono_resolution = QSpinBox()
        self.mono_resolution.setRange(50, 1200)
        self.mono_resolution.setValue(300)
        dpi_lay.addRow("Monochrome DPI:", self.mono_resolution)
        
        self.downsample_threshold = QDoubleSpinBox()
        self.downsample_threshold.setRange(1.0, 10.0)
        self.downsample_threshold.setValue(1.0)
        dpi_lay.addRow("DPI Threshold:", self.downsample_threshold)
        
        self.downsample_type = QComboBox()
        self.downsample_type.addItems(["Bicubic", "Average", "Subsample", "None"])
        dpi_lay.addRow("Downsample Type:", self.downsample_type)
        self.settings_tabs.addTab(self.tab_dpi, "DPI")
        
        # Compression Tab
        self.tab_comp = QWidget()
        comp_lay = QFormLayout(self.tab_comp)
        self.color_space = QComboBox()
        self.color_space.addItems(["Keep Original", "Grayscale", "RGB", "CMYK"])
        comp_lay.addRow("Color Space:", self.color_space)
        
        self.color_compression = QComboBox()
        self.color_compression.addItems(["Auto", "JPEG", "Flate"])
        comp_lay.addRow("Color Compression:", self.color_compression)
        
        self.gray_compression = QComboBox()
        self.gray_compression.addItems(["Auto", "JPEG", "Flate"])
        comp_lay.addRow("Grayscale Compression:", self.gray_compression)
        
        self.mono_compression = QComboBox()
        self.mono_compression.addItems(["CCITT Group 4", "Flate", "RunLength"])
        comp_lay.addRow("Monochrome Compression:", self.mono_compression)
        
        self.jpeg_quality = QSpinBox()
        self.jpeg_quality.setRange(1, 100)
        self.jpeg_quality.setValue(75)
        comp_lay.addRow("JPEG Quality (1-100):", self.jpeg_quality)
        self.settings_tabs.addTab(self.tab_comp, "Compression")
        
        # Version Tab
        self.tab_version = QWidget()
        ver_lay = QFormLayout(self.tab_version)
        self.compatibility_level = QComboBox()
        self.compatibility_level.addItems(["1.3", "1.4", "1.5", "1.6", "1.7"])
        self.compatibility_level.setCurrentText("1.4")
        ver_lay.addRow("PDF Version:", self.compatibility_level)
        self.settings_tabs.addTab(self.tab_version, "Version")
        
        # Reset button for custom values
        self.btn_reset_values = QPushButton("⟲ Reset to Defaults")
        self.btn_reset_values.setToolTip("Reset all custom compression settings to their default values")
        self.btn_reset_values.clicked.connect(self.reset_custom_values)
        
        settings_layout.addWidget(QLabel("Compression Settings"))
        settings_layout.addWidget(self.chk_advanced)
        settings_layout.addWidget(self.settings_tabs)
        settings_layout.addWidget(self.btn_reset_values)
        
        # Set up Top Splitter
        top_splitter = QSplitter(Qt.Orientation.Horizontal)
        top_splitter.addWidget(queue_widget)
        top_splitter.addWidget(settings_widget)
        top_splitter.setSizes([550, 450])
        
        top_layout.addWidget(top_splitter)
        main_splitter.addWidget(top_widget)
        
        # --- Bottom Half Widget (Previews) ---
        bottom_widget = QWidget()
        bottom_layout_box = QVBoxLayout(bottom_widget)
        bottom_layout_box.setContentsMargins(0, 0, 0, 0)
        
        preview_header = QHBoxLayout()
        preview_header.addWidget(QLabel("Preview Comparison"))
        preview_header.addStretch()
        
        self.chk_link = QCheckBox("Link Page & Zoom Levels")
        self.chk_link.setChecked(True)
        preview_header.addWidget(self.chk_link)
        
        self.btn_refresh_preview = QPushButton("Refresh Compressed Preview")
        self.btn_refresh_preview.clicked.connect(self.update_compressed_preview_clicked)
        preview_header.addWidget(self.btn_refresh_preview)
        
        bottom_layout_box.addLayout(preview_header)
        
        previews_container = QWidget()
        previews_layout = QHBoxLayout(previews_container)
        previews_layout.setContentsMargins(0, 0, 0, 0)
        
        # Original Preview Pane
        orig_pane = QWidget()
        orig_pane_layout = QVBoxLayout(orig_pane)
        orig_pane_layout.setContentsMargins(0, 0, 0, 0)
        
        self.scroll_orig = QScrollArea()
        self.scroll_orig.setWidgetResizable(True)
        self.preview_label = QLabel("Select file to preview")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet("background-color: #e0e0e0; border: 1px solid #ccc;")
        self.scroll_orig.setWidget(self.preview_label)
        
        orig_controls = QHBoxLayout()
        self.btn_prev_orig = QPushButton("◀")
        self.btn_prev_orig.clicked.connect(self.prev_page_orig)
        self.lbl_page_orig = QLabel("Page - of -")
        self.btn_next_orig = QPushButton("▶")
        self.btn_next_orig.clicked.connect(self.next_page_orig)
        self.btn_zoom_in_orig = QPushButton("🔍+")
        self.btn_zoom_in_orig.clicked.connect(self.zoom_in_orig)
        self.btn_zoom_out_orig = QPushButton("🔍-")
        self.btn_zoom_out_orig.clicked.connect(self.zoom_out_orig)
        self.lbl_zoom_orig = QLabel("Zoom: 100%")
        
        orig_controls.addWidget(self.btn_prev_orig)
        orig_controls.addWidget(self.lbl_page_orig)
        orig_controls.addWidget(self.btn_next_orig)
        orig_controls.addSpacing(20)
        orig_controls.addWidget(self.btn_zoom_out_orig)
        orig_controls.addWidget(self.lbl_zoom_orig)
        orig_controls.addWidget(self.btn_zoom_in_orig)
        orig_controls.addStretch()
        
        orig_pane_layout.addWidget(QLabel("Original PDF View"))
        orig_pane_layout.addWidget(self.scroll_orig, 1)
        orig_pane_layout.addLayout(orig_controls)
        
        # Compressed Preview Pane
        comp_pane = QWidget()
        comp_pane_layout = QVBoxLayout(comp_pane)
        comp_pane_layout.setContentsMargins(0, 0, 0, 0)
        
        self.scroll_comp = QScrollArea()
        self.scroll_comp.setWidgetResizable(True)
        self.preview_comp_label = QLabel("Click Refresh to load preview")
        self.preview_comp_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_comp_label.setStyleSheet("background-color: #e0e0e0; border: 1px solid #ccc;")
        self.scroll_comp.setWidget(self.preview_comp_label)
        
        comp_controls = QHBoxLayout()
        self.btn_prev_comp = QPushButton("◀")
        self.btn_prev_comp.clicked.connect(self.prev_page_comp)
        self.lbl_page_comp = QLabel("Page - of -")
        self.btn_next_comp = QPushButton("▶")
        self.btn_next_comp.clicked.connect(self.next_page_comp)
        self.btn_zoom_in_comp = QPushButton("🔍+")
        self.btn_zoom_in_comp.clicked.connect(self.zoom_in_comp)
        self.btn_zoom_out_comp = QPushButton("🔍-")
        self.btn_zoom_out_comp.clicked.connect(self.zoom_out_comp)
        self.lbl_zoom_comp = QLabel("Zoom: 100%")
        
        comp_controls.addWidget(self.btn_prev_comp)
        comp_controls.addWidget(self.lbl_page_comp)
        comp_controls.addWidget(self.btn_next_comp)
        comp_controls.addSpacing(20)
        comp_controls.addWidget(self.btn_zoom_out_comp)
        comp_controls.addWidget(self.lbl_zoom_comp)
        comp_controls.addWidget(self.btn_zoom_in_comp)
        comp_controls.addStretch()
        
        comp_pane_layout.addWidget(QLabel("Compressed PDF View"))
        comp_pane_layout.addWidget(self.scroll_comp, 1)
        comp_pane_layout.addLayout(comp_controls)
        
        previews_layout.addWidget(orig_pane)
        previews_layout.addWidget(comp_pane)
        
        bottom_layout_box.addWidget(previews_container, 1)
        main_splitter.addWidget(bottom_widget)
        
        # Set up splitter heights
        main_splitter.setSizes([350, 350])
        
        main_layout.addWidget(main_splitter)
        
        # --- Sync scrollbars between preview panes ---
        self.scroll_orig.horizontalScrollBar().valueChanged.connect(self._sync_scroll_from_orig_h)
        self.scroll_orig.verticalScrollBar().valueChanged.connect(self._sync_scroll_from_orig_v)
        self.scroll_comp.horizontalScrollBar().valueChanged.connect(self._sync_scroll_from_comp_h)
        self.scroll_comp.verticalScrollBar().valueChanged.connect(self._sync_scroll_from_comp_v)

    # --- Drag & Drop ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            
    def dropEvent(self, event):
        files = []
        for url in event.mimeData().urls():
            filepath = url.toLocalFile()
            if filepath.lower().endswith('.pdf'):
                files.append(filepath)
        if files:
            self.add_files_list(files)

    # --- Queue Operations ---
    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select PDF files", "", "PDF Files (*.pdf)")
        if files:
            self.add_files_list(files)

    def add_files_list(self, files):
        for filepath in files:
            # Check for duplicates in table
            exists = False
            for row in range(self.file_table.rowCount()):
                item = self.file_table.item(row, 0)
                if item and item.data(Qt.ItemDataRole.UserRole) == filepath:
                    exists = True
                    break
            if exists:
                continue
                
            info = PDFProcessor.get_info(filepath)
            if not info:
                continue
                
            row = self.file_table.rowCount()
            self.file_table.insertRow(row)
            
            # Col 0: File Name
            name_item = QTableWidgetItem(os.path.basename(filepath))
            name_item.setData(Qt.ItemDataRole.UserRole, filepath)
            self.file_table.setItem(row, 0, name_item)
            
            # Col 1: Pages
            pages_item = QTableWidgetItem(str(info["pages"]))
            pages_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.file_table.setItem(row, 1, pages_item)
            
            # Col 2: Original Size
            size_mb = info["size_bytes"] / (1024 * 1024)
            size_item = QTableWidgetItem(f"{size_mb:.2f} MB")
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.file_table.setItem(row, 2, size_item)
            
            # Col 3: Compressed Size
            comp_item = QTableWidgetItem("-")
            comp_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.file_table.setItem(row, 3, comp_item)
            
            # Col 4: Status
            status_item = QTableWidgetItem("Ready")
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.file_table.setItem(row, 4, status_item)

    def remove_selected(self):
        selected_rows = set(index.row() for index in self.file_table.selectedIndexes())
        for row in sorted(selected_rows, reverse=True):
            self.file_table.removeRow(row)
        self.update_preview()

    def clear_all(self):
        self.file_table.setRowCount(0)
        self.update_preview()

    # --- Mode Toggle ---
    def toggle_settings_mode(self):
        is_advanced = self.chk_advanced.isChecked()
        self.settings_tabs.setTabEnabled(1, is_advanced)
        self.settings_tabs.setTabEnabled(2, is_advanced)
        self.settings_tabs.setTabEnabled(3, is_advanced)
        if not is_advanced:
            self.settings_tabs.setCurrentIndex(0)
        else:
            self.settings_tabs.setCurrentIndex(1)

    def get_compression_settings(self):
        if not self.chk_advanced.isChecked():
            return self.preset_combo.currentText()
            
        return {
            "compatibility_level": self.compatibility_level.currentText(),
            "color_space": self.color_space.currentText(),
            "color_resolution": self.color_resolution.value(),
            "color_downsample_type": self.downsample_type.currentText(),
            "color_compression": self.color_compression.currentText(),
            "color_quality": self.jpeg_quality.value(),
            
            "gray_resolution": self.gray_resolution.value(),
            "gray_downsample_type": self.downsample_type.currentText(),
            "gray_compression": self.gray_compression.currentText(),
            "gray_quality": self.jpeg_quality.value(),
            
            "mono_resolution": self.mono_resolution.value(),
            "mono_downsample_type": self.downsample_type.currentText(),
            "mono_compression": self.mono_compression.currentText(),
            
            "downsample_threshold": self.downsample_threshold.value(),
            "jpeg_quality": self.jpeg_quality.value()
        }

    # --- Previews Updating ---
    def update_preview(self):
        selected = self.file_table.selectedItems()
        if not selected:
            self.preview_label.setText("Select file to preview")
            self.preview_comp_label.setText("Click Refresh to load preview")
            self.lbl_page_orig.setText("Page - of -")
            self.lbl_page_comp.setText("Page - of -")
            self.total_pages = 0
            self.current_page = 0
            self.current_page_comp = 0
            return
            
        row = selected[0].row()
        name_item = self.file_table.item(row, 0)
        filepath = name_item.data(Qt.ItemDataRole.UserRole)
        
        info = PDFProcessor.get_info(filepath)
        if info:
            self.total_pages = info["pages"]
            if self.current_page >= self.total_pages:
                self.current_page = self.total_pages - 1
            if self.current_page_comp >= self.total_pages:
                self.current_page_comp = self.total_pages - 1
        else:
            self.total_pages = 0
            self.current_page = 0
            self.current_page_comp = 0
            
        self.lbl_page_orig.setText(f"Page {self.current_page + 1} of {self.total_pages}")
        self.lbl_zoom_orig.setText(f"Zoom: {int(self.zoom_orig * 100)}%")
        
        self.lbl_page_comp.setText(f"Page {self.current_page_comp + 1} of {self.total_pages}")
        self.lbl_zoom_comp.setText(f"Zoom: {int(self.zoom_comp * 100)}%")
        
        # Render Page
        qimg = PDFProcessor.render_page(filepath, self.current_page, max_size=int(800 * self.zoom_orig))
        if qimg:
            pixmap = QPixmap.fromImage(qimg)
            self.preview_label.setPixmap(pixmap)
            self.preview_label.adjustSize()
        else:
            self.preview_label.setText("Could not render preview")
            
        # Reset compressed label text to trigger manual refresh
        self.preview_comp_label.setText("Click Refresh to load preview")

    def update_compressed_preview_clicked(self):
        self.update_compressed_preview(force_render=True)

    def update_compressed_preview(self, force_render=False):
        selected = self.file_table.selectedItems()
        if not selected:
            self.preview_comp_label.setText("Select file to preview")
            return
            
        row = selected[0].row()
        name_item = self.file_table.item(row, 0)
        filepath = name_item.data(Qt.ItemDataRole.UserRole)
        
        if self.chk_link.isChecked():
            self.current_page_comp = self.current_page
            self.zoom_comp = self.zoom_orig
            
        self.lbl_page_comp.setText(f"Page {self.current_page_comp + 1} of {self.total_pages}")
        self.lbl_zoom_comp.setText(f"Zoom: {int(self.zoom_comp * 100)}%")
        
        if not force_render:
            return
            
        self.preview_comp_label.setText("Generating compressed preview...")
        QApplication.processEvents()
        
        settings = self.get_compression_settings()
        qimg = PDFProcessor.get_compressed_preview(
            filepath, settings, self.current_page_comp, max_size=int(800 * self.zoom_comp)
        )
        
        if qimg:
            pixmap = QPixmap.fromImage(qimg)
            self.preview_comp_label.setPixmap(pixmap)
            self.preview_comp_label.adjustSize()
        else:
            self.preview_comp_label.setText("Failed to generate preview")

    # --- Previews Page & Zoom Controls ---
    def prev_page_orig(self):
        if self.current_page > 0:
            self.current_page -= 1
            if self.chk_link.isChecked():
                self.current_page_comp = self.current_page
            self.update_preview()
            if self.chk_link.isChecked():
                self.update_compressed_preview(force_render=True)

    def next_page_orig(self):
        if self.current_page < self.total_pages - 1:
            self.current_page += 1
            if self.chk_link.isChecked():
                self.current_page_comp = self.current_page
            self.update_preview()
            if self.chk_link.isChecked():
                self.update_compressed_preview(force_render=True)

    def prev_page_comp(self):
        if self.chk_link.isChecked():
            return
        if self.current_page_comp > 0:
            self.current_page_comp -= 1
            self.update_compressed_preview(force_render=True)

    def next_page_comp(self):
        if self.chk_link.isChecked():
            return
        if self.current_page_comp < self.total_pages - 1:
            self.current_page_comp += 1
            self.update_compressed_preview(force_render=True)

    def zoom_in_orig(self):
        self.zoom_orig *= 1.2
        if self.chk_link.isChecked():
            self.zoom_comp = self.zoom_orig
        self.update_preview()
        if self.chk_link.isChecked():
            self.update_compressed_preview(force_render=True)

    def zoom_out_orig(self):
        self.zoom_orig /= 1.2
        if self.zoom_orig < 0.2:
            self.zoom_orig = 0.2
        if self.chk_link.isChecked():
            self.zoom_comp = self.zoom_orig
        self.update_preview()
        if self.chk_link.isChecked():
            self.update_compressed_preview(force_render=True)

    def zoom_in_comp(self):
        if self.chk_link.isChecked():
            return
        self.zoom_comp *= 1.2
        self.update_compressed_preview(force_render=True)

    def zoom_out_comp(self):
        if self.chk_link.isChecked():
            return
        self.zoom_comp /= 1.2
        if self.zoom_comp < 0.2:
            self.zoom_comp = 0.2
        self.update_compressed_preview(force_render=True)

    # --- Start-Pause-Stop Compression Execution ---
    def start_compression(self, selected_only=False):
        # Gather target files
        input_data = []
        if selected_only:
            selected_rows = set(index.row() for index in self.file_table.selectedIndexes())
            if not selected_rows:
                self.status_label.setText("No rows selected for compression")
                return
            for row in selected_rows:
                name_item = self.file_table.item(row, 0)
                filepath = name_item.data(Qt.ItemDataRole.UserRole)
                input_data.append({'path': filepath, 'row': row})
                # Reset status of selected
                self.file_table.setItem(row, 3, QTableWidgetItem("-"))
                self.file_table.setItem(row, 4, QTableWidgetItem("Waiting"))
        else:
            if self.file_table.rowCount() == 0:
                self.status_label.setText("No files in the queue")
                return
            for row in range(self.file_table.rowCount()):
                name_item = self.file_table.item(row, 0)
                filepath = name_item.data(Qt.ItemDataRole.UserRole)
                input_data.append({'path': filepath, 'row': row})
                # Reset status
                self.file_table.setItem(row, 3, QTableWidgetItem("-"))
                self.file_table.setItem(row, 4, QTableWidgetItem("Waiting"))
                
        output_dir = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if not output_dir:
            return
            
        settings = self.get_compression_settings()
        
        self.worker = CompressWorker(input_data, output_dir, settings)
        self.worker.progress.connect(self.update_worker_progress)
        self.worker.finished.connect(self.worker_finished)
        
        # Toggle GUI control buttons states
        self.btn_compress_all.setEnabled(False)
        self.btn_compress_sel.setEnabled(False)
        self.btn_pause.setEnabled(True)
        self.btn_pause.setText("Pause")
        self.btn_stop.setEnabled(True)
        
        self.worker.start()

    def toggle_pause(self):
        if not self.worker:
            return
            
        if self.worker.is_paused:
            self.worker.resume()
            self.btn_pause.setText("Pause")
            self.status_label.setText("Resumed compression...")
        else:
            self.worker.pause()
            self.btn_pause.setText("Resume")
            self.status_label.setText("Paused compression...")

    def stop_compression(self):
        if self.worker:
            self.worker.stop()
            self.btn_stop.setEnabled(False)
            self.btn_pause.setEnabled(False)
            self.status_label.setText("Stopping worker...")

    def update_worker_progress(self, val, text, row_idx, comp_size_str):
        self.progress_bar.setValue(val)
        self.status_label.setText(text)
        
        if row_idx >= 0:
            if comp_size_str:
                # Update row info
                if comp_size_str in ["Failed", "Error"]:
                    status_item = QTableWidgetItem("Failed")
                    status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.file_table.setItem(row_idx, 4, status_item)
                else:
                    comp_item = QTableWidgetItem(comp_size_str)
                    comp_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.file_table.setItem(row_idx, 3, comp_item)
                    
                    status_item = QTableWidgetItem("Success")
                    status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.file_table.setItem(row_idx, 4, status_item)
            else:
                # In progress
                status_item = QTableWidgetItem("Compressing...")
                status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.file_table.setItem(row_idx, 4, status_item)

    def worker_finished(self, success, text):
        self.btn_compress_all.setEnabled(True)
        self.btn_compress_sel.setEnabled(True)
        self.btn_pause.setEnabled(False)
        self.btn_pause.setText("Pause")
        self.btn_stop.setEnabled(False)
        
        self.status_label.setText(text)
        if success:
            self.progress_bar.setValue(100)
            
        self.worker = None

    # --- Settings Persistence ---
    def save_settings(self):
        """Save all compression settings to QSettings for persistence."""
        s = QSettings(APP_ORG, APP_NAME)
        
        # Preset tab
        s.setValue("preset_combo", self.preset_combo.currentIndex())
        s.setValue("chk_advanced", self.chk_advanced.isChecked())
        
        # DPI tab
        s.setValue("color_resolution", self.color_resolution.value())
        s.setValue("gray_resolution", self.gray_resolution.value())
        s.setValue("mono_resolution", self.mono_resolution.value())
        s.setValue("downsample_threshold", self.downsample_threshold.value())
        s.setValue("downsample_type", self.downsample_type.currentIndex())
        
        # Compression tab
        s.setValue("color_space", self.color_space.currentIndex())
        s.setValue("color_compression", self.color_compression.currentIndex())
        s.setValue("gray_compression", self.gray_compression.currentIndex())
        s.setValue("mono_compression", self.mono_compression.currentIndex())
        s.setValue("jpeg_quality", self.jpeg_quality.value())
        
        # Version tab
        s.setValue("compatibility_level", self.compatibility_level.currentIndex())
        
        # Preview options
        s.setValue("chk_link", self.chk_link.isChecked())
    
    def load_settings(self):
        """Load saved compression settings from QSettings."""
        s = QSettings(APP_ORG, APP_NAME)
        
        # Only load if settings exist (first run protection)
        if not s.contains("preset_combo"):
            return
        
        try:
            # Preset tab
            self.preset_combo.setCurrentIndex(int(s.value("preset_combo", 0)))
            self.chk_advanced.setChecked(s.value("chk_advanced", "false") == "true" or s.value("chk_advanced", False) is True)
            
            # DPI tab
            self.color_resolution.setValue(int(s.value("color_resolution", 150)))
            self.gray_resolution.setValue(int(s.value("gray_resolution", 150)))
            self.mono_resolution.setValue(int(s.value("mono_resolution", 300)))
            self.downsample_threshold.setValue(float(s.value("downsample_threshold", 1.0)))
            self.downsample_type.setCurrentIndex(int(s.value("downsample_type", 0)))
            
            # Compression tab
            self.color_space.setCurrentIndex(int(s.value("color_space", 0)))
            self.color_compression.setCurrentIndex(int(s.value("color_compression", 0)))
            self.gray_compression.setCurrentIndex(int(s.value("gray_compression", 0)))
            self.mono_compression.setCurrentIndex(int(s.value("mono_compression", 0)))
            self.jpeg_quality.setValue(int(s.value("jpeg_quality", 75)))
            
            # Version tab
            self.compatibility_level.setCurrentIndex(int(s.value("compatibility_level", 1)))
            
            # Preview options
            self.chk_link.setChecked(s.value("chk_link", "true") == "true" or s.value("chk_link", True) is True)
        except Exception as e:
            print(f"Error loading settings: {e}")
    
    def reset_custom_values(self):
        """Reset all custom compression controls to their factory default values."""
        # DPI tab
        self.color_resolution.setValue(150)
        self.gray_resolution.setValue(150)
        self.mono_resolution.setValue(300)
        self.downsample_threshold.setValue(1.0)
        self.downsample_type.setCurrentIndex(0)  # Bicubic
        
        # Compression tab
        self.color_space.setCurrentIndex(0)       # Keep Original
        self.color_compression.setCurrentIndex(0)  # Auto
        self.gray_compression.setCurrentIndex(0)   # Auto
        self.mono_compression.setCurrentIndex(0)   # CCITT Group 4
        self.jpeg_quality.setValue(75)
        
        # Version tab
        self.compatibility_level.setCurrentText("1.4")
        
        # Preset tab
        self.preset_combo.setCurrentIndex(0)  # screen
        
        self.status_label.setText("Custom compression values reset to defaults.")

    # --- Scroll Sync Between Preview Panes ---
    def _sync_scroll_from_orig_h(self, value):
        if self._syncing_scroll or not self.chk_link.isChecked():
            return
        self._syncing_scroll = True
        self._sync_scrollbar(self.scroll_orig.horizontalScrollBar(), self.scroll_comp.horizontalScrollBar(), value)
        self._syncing_scroll = False

    def _sync_scroll_from_orig_v(self, value):
        if self._syncing_scroll or not self.chk_link.isChecked():
            return
        self._syncing_scroll = True
        self._sync_scrollbar(self.scroll_orig.verticalScrollBar(), self.scroll_comp.verticalScrollBar(), value)
        self._syncing_scroll = False

    def _sync_scroll_from_comp_h(self, value):
        if self._syncing_scroll or not self.chk_link.isChecked():
            return
        self._syncing_scroll = True
        self._sync_scrollbar(self.scroll_comp.horizontalScrollBar(), self.scroll_orig.horizontalScrollBar(), value)
        self._syncing_scroll = False

    def _sync_scroll_from_comp_v(self, value):
        if self._syncing_scroll or not self.chk_link.isChecked():
            return
        self._syncing_scroll = True
        self._sync_scrollbar(self.scroll_comp.verticalScrollBar(), self.scroll_orig.verticalScrollBar(), value)
        self._syncing_scroll = False

    def _sync_scrollbar(self, source_bar, target_bar, value):
        """Sync target scrollbar proportionally to source scrollbar position."""
        source_max = source_bar.maximum()
        target_max = target_bar.maximum()
        if source_max > 0 and target_max > 0:
            ratio = value / source_max
            target_bar.setValue(int(ratio * target_max))
        elif source_max == 0 and target_max == 0:
            target_bar.setValue(value)
