import os
import hashlib
from collections import defaultdict

class DuplicateFinder:
    @staticmethod
    def hash_file(filepath: str, blocksize: int = 65536) -> str:
        """
        Computes the SHA-256 hash of a file.
        """
        hasher = hashlib.sha256()
        try:
            with open(filepath, 'rb') as f:
                buf = f.read(blocksize)
                while len(buf) > 0:
                    hasher.update(buf)
                    buf = f.read(blocksize)
            return hasher.hexdigest()
        except Exception as e:
            print(f"Error hashing {filepath}: {e}")
            return None

    @staticmethod
    def find_duplicates(directory: str, deep_check: bool = True) -> dict:
        """
        Scans a directory for duplicate files.
        Returns a dict mapping hash (or size) to a list of file paths.
        If deep_check is True, uses SHA-256. Otherwise, groups by file size.
        """
        size_dict = defaultdict(list)
        
        # Step 1: Group by size to reduce hash computations
        for root, _, files in os.walk(directory):
            for filename in files:
                filepath = os.path.join(root, filename)
                try:
                    size = os.path.getsize(filepath)
                    size_dict[size].append(filepath)
                except Exception as e:
                    print(f"Error reading size of {filepath}: {e}")
                    
        # Filter out unique sizes
        potential_duplicates = {size: paths for size, paths in size_dict.items() if len(paths) > 1}
        
        if not deep_check:
            # Just return potential duplicates grouped by size
            return {f"Size_{size}": paths for size, paths in potential_duplicates.items()}
            
        # Step 2: Deep check (Hash) only on files with identical sizes
        hash_dict = defaultdict(list)
        for paths in potential_duplicates.values():
            for filepath in paths:
                file_hash = DuplicateFinder.hash_file(filepath)
                if file_hash:
                    hash_dict[file_hash].append(filepath)
                    
        # Return only actual duplicates
        return {h: paths for h, paths in hash_dict.items() if len(paths) > 1}

    @staticmethod
    def resolve_duplicates(duplicates_dict: dict, keep_newest: bool = True):
        """
        Deletes duplicates based on the strategy.
        keep_newest: True to keep the most recently modified file, False to keep the oldest.
        """
        deleted_count = 0
        for paths in duplicates_dict.values():
            # Sort by modification time
            paths_sorted = sorted(paths, key=lambda x: os.path.getmtime(x), reverse=keep_newest)
            
            # Keep the first one, delete the rest
            for path_to_delete in paths_sorted[1:]:
                try:
                    os.remove(path_to_delete)
                    deleted_count += 1
                except Exception as e:
                    print(f"Error deleting {path_to_delete}: {e}")
                    
        return deleted_count
