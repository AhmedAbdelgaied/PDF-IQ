import fitz  # PyMuPDF
import re
import os
import shutil

class Organizer:
    @staticmethod
    def extract_text(pdf_path: str, max_pages: int = 5) -> str:
        """
        Extracts text from the first 'max_pages' of a PDF.
        """
        text = ""
        try:
            doc = fitz.open(pdf_path)
            for i in range(min(len(doc), max_pages)):
                page = doc.load_page(i)
                text += page.get_text()
            doc.close()
        except Exception as e:
            print(f"Error extracting text from {pdf_path}: {e}")
        return text

    @staticmethod
    def match_rules(text: str, rules: list[dict]) -> str:
        """
        Matches text against a list of rules.
        Each rule is a dict: {'folder': 'Invoices', 'keywords': ['invoice', 'receipt'], 'is_regex': False}
        Returns the target folder name, or 'Unknown' if no match.
        """
        text_lower = text.lower()
        
        for rule in rules:
            folder = rule.get('folder', 'Unknown')
            keywords = rule.get('keywords', [])
            is_regex = rule.get('is_regex', False)
            
            if is_regex:
                for pattern in keywords:
                    try:
                        if re.search(pattern, text, re.IGNORECASE):
                            return folder
                    except re.error:
                        print(f"Invalid regex pattern: {pattern}")
            else:
                for keyword in keywords:
                    if keyword.lower() in text_lower:
                        return folder
                        
        return "Unknown"

    @staticmethod
    def auto_classify(text: str, filename: str) -> str:
        """
        Attempts to automatically classify a PDF based on its content or filename.
        Returns the new category name, or 'Unknown' if no strong category found.
        """
        # 1. Check content for common document types
        doc_types = {
            "Invoice": ["invoice", "bill to", "tax invoice", "purchase order", "amount due", "total due"],
            "Receipt": ["receipt", "payment receipt", "transaction receipt", "receipt date"],
            "Contract": ["agreement", "contract", "lease agreement", "terms of service", "non-disclosure"],
            "Resume": ["resume", "curriculum vitae", "work experience", "education history"],
            "Bank Statement": ["bank statement", "account statement", "financial statement", "billing statement"],
            "Certificate": ["certificate", "certification", "certified to"],
            "Report": ["annual report", "weekly report", "monthly report", "project report", "audit report"],
            "Manual": ["user manual", "user guide", "instruction manual", "installation guide"],
            "Proposal": ["proposal", "business proposal", "project proposal"],
        }
        
        text_lower = text.lower()
        for category, keywords in doc_types.items():
            for kw in keywords:
                if kw in text_lower[:1500]:
                    return category
                    
        # 2. Look for metadata-like headers: Subject or Title
        subject_match = re.search(r'(?:subject|title|document type):\s*([a-zA-Z0-9\s\-]{3,30})', text, re.IGNORECASE)
        if subject_match:
            val = subject_match.group(1).strip()
            if val:
                return val.title()
                
        # 3. Look for company names in content (e.g. XYZ Corp/LLC)
        company_match = re.search(r'\b([A-Z][a-zA-Z0-9\s\&]{2,25})\s+(?:Corp|Corporation|Inc|Incorporated|LLC|Ltd|Limited)\b', text)
        if company_match:
            return company_match.group(1).strip()

        # 4. Fallback: Parse the filename for words that might be a category
        name_only = os.path.splitext(filename)[0]
        words = re.split(r'[\s_\-]+', name_only)
        interesting_words = [w for w in words if len(w) > 3 and not w.isdigit() and w.lower() not in ["copy", "compressed", "draft"]]
        if interesting_words:
            return interesting_words[0].title()

        return "Unknown"

    @staticmethod
    def organize_file(pdf_path: str, target_base_dir: str, rules: list[dict], action: str = 'copy', auto_create: bool = True) -> tuple[str or None, dict or None]:
        """
        Analyzes a PDF and moves/copies it to the appropriate subfolder in target_base_dir.
        If no matching rule is found and auto_create is True, automatically defines a new category/rule.
        Returns tuple: (target_path, new_rule_dict_or_none)
        """
        filename = os.path.basename(pdf_path)
        text = Organizer.extract_text(pdf_path)
        folder_name = Organizer.match_rules(text, rules)
        
        new_rule = None
        if folder_name == "Unknown" and auto_create:
            folder_name = Organizer.auto_classify(text, filename)
            if folder_name != "Unknown":
                new_rule = {
                    'folder': folder_name,
                    'keywords': [folder_name.lower()],
                    'is_regex': False
                }
                rules.append(new_rule)
                
        target_dir = os.path.join(target_base_dir, folder_name)
        os.makedirs(target_dir, exist_ok=True)
        
        target_path = os.path.join(target_dir, filename)
        
        # Handle file name collisions
        counter = 1
        name, ext = os.path.splitext(filename)
        while os.path.exists(target_path):
            target_path = os.path.join(target_dir, f"{name}_{counter}{ext}")
            counter += 1
            
        try:
            if action == 'move':
                shutil.move(pdf_path, target_path)
            else:
                shutil.copy2(pdf_path, target_path)
            return target_path, new_rule
        except Exception as e:
            print(f"Error organizing {pdf_path}: {e}")
            return None, None
