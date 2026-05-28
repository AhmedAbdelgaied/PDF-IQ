from PyQt6.QtCore import QThread, pyqtSignal
from .pdf_processor import PDFProcessor
from .organizer import Organizer
from .duplicate_finder import DuplicateFinder
import os

from PyQt6.QtCore import QThread, pyqtSignal, QMutex, QWaitCondition

class CompressWorker(QThread):
    progress = pyqtSignal(int, str, int, str)  # percentage, status_text, row_index, compressed_size_str
    finished = pyqtSignal(bool, str) # success, message
    
    def __init__(self, input_paths, output_dir, settings):
        super().__init__()
        self.input_paths = input_paths  # can be list of strings or list of dicts
        self.output_dir = output_dir
        self.settings = settings
        self.is_cancelled = False
        self.is_paused = False
        self.mutex = QMutex()
        self.pause_cond = QWaitCondition()
        
    def run(self):
        total = len(self.input_paths)
        if total == 0:
            self.finished.emit(False, "No files to compress.")
            return
            
        os.makedirs(self.output_dir, exist_ok=True)
        
        success_count = 0
        for i, item in enumerate(self.input_paths):
            # Check cancellation
            self.mutex.lock()
            if self.is_cancelled:
                self.mutex.unlock()
                self.finished.emit(False, "Compression stopped.")
                return
                
            # Check pause
            while self.is_paused:
                self.pause_cond.wait(self.mutex)
                if self.is_cancelled:
                    self.mutex.unlock()
                    self.finished.emit(False, "Compression stopped.")
                    return
            self.mutex.unlock()
            
            # Determine path and row
            if isinstance(item, dict):
                filepath = item['path']
                row = item['row']
            else:
                filepath = item
                row = i
                
            filename = os.path.basename(filepath)
            output_path = os.path.join(self.output_dir, f"compressed_{filename}")
            
            self.progress.emit(int((i / total) * 100), f"Compressing {filename}...", row, "")
            
            if PDFProcessor.compress_pdf_ghostscript(filepath, output_path, self.settings):
                success_count += 1
                try:
                    comp_size = os.path.getsize(output_path)
                    comp_size_str = f"{comp_size / (1024*1024):.2f} MB"
                except:
                    comp_size_str = "Error"
                self.progress.emit(int(((i + 1) / total) * 100), f"Finished {filename}", row, comp_size_str)
            else:
                self.progress.emit(int(((i + 1) / total) * 100), f"Failed {filename}", row, "Failed")
                
        self.progress.emit(100, "Compression complete.", -1, "")
        self.finished.emit(True, f"Successfully compressed {success_count}/{total} files.")
        
    def pause(self):
        self.mutex.lock()
        self.is_paused = True
        self.mutex.unlock()
        
    def resume(self):
        self.mutex.lock()
        self.is_paused = False
        self.pause_cond.wakeAll()
        self.mutex.unlock()
        
    def stop(self):
        self.mutex.lock()
        self.is_cancelled = True
        self.is_paused = False
        self.pause_cond.wakeAll()
        self.mutex.unlock()


class OrganizeWorker(QThread):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(bool, str)
    rule_created = pyqtSignal(str, str, bool) # folder, keywords_str, is_regex
    
    def __init__(self, input_paths, target_base_dir, rules, action='copy', auto_create=True):
        super().__init__()
        self.input_paths = input_paths
        self.target_base_dir = target_base_dir
        self.rules = rules
        self.action = action
        self.auto_create = auto_create
        self.is_cancelled = False
        
    def run(self):
        total = len(self.input_paths)
        if total == 0:
            self.finished.emit(False, "No files to organize.")
            return
            
        success_count = 0
        for i, filepath in enumerate(self.input_paths):
            if self.is_cancelled:
                self.finished.emit(False, "Organization cancelled.")
                return
                
            filename = os.path.basename(filepath)
            self.progress.emit(int((i / total) * 100), f"Analyzing {filename}...")
            
            result, new_rule = Organizer.organize_file(
                filepath, self.target_base_dir, self.rules, self.action, self.auto_create
            )
            
            if new_rule:
                keywords_str = ", ".join(new_rule['keywords'])
                self.rule_created.emit(new_rule['folder'], keywords_str, new_rule['is_regex'])
                
            if result:
                success_count += 1
                
        self.progress.emit(100, "Organization complete.")
        self.finished.emit(True, f"Successfully organized {success_count}/{total} files.")
        
    def cancel(self):
        self.is_cancelled = True


class DuplicateWorker(QThread):
    progress = pyqtSignal(str)
    finished = pyqtSignal(dict) # dict of duplicates
    
    def __init__(self, directory, deep_check=True):
        super().__init__()
        self.directory = directory
        self.deep_check = deep_check
        self.is_cancelled = False
        
    def run(self):
        self.progress.emit("Scanning directory...")
        # Since DuplicateFinder is synchronous currently, we can't easily cancel mid-scan 
        # unless we pass a cancel callback to it. For now, it runs to completion.
        duplicates = DuplicateFinder.find_duplicates(self.directory, self.deep_check)
        
        if not self.is_cancelled:
            self.finished.emit(duplicates)
            
    def cancel(self):
        self.is_cancelled = True
