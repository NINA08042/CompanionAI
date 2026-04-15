import os
from typing import List, Dict, Any
from PyPDF2 import PdfReader
from docx import Document as DocxDocument
from ..utils.logger import log_info, log_error


class DocumentParser:
    """Document parsing helper for PDF, TXT, DOCX, and Markdown files."""
    
    # Text chunking configuration
    CHUNK_SIZE = 500  # Characters per chunk
    CHUNK_OVERLAP = 50  # Overlap between adjacent chunks
    
    @classmethod
    def parse_file(cls, file_path: str, file_type: str) -> List[Dict[str, Any]]:
        """
        Parse a file and return a list of text chunks.
        
        Args:
            file_path: File path.
            file_type: File type (pdf, txt, docx, md).
        
        Returns:
            A list of chunks, each containing content and metadata.
        """
        try:
            # Choose the parsing strategy based on the file type.
            if file_type == 'pdf':
                text = cls._parse_pdf(file_path)
            elif file_type == 'docx':
                text = cls._parse_docx(file_path)
            elif file_type in ('txt', 'md'):
                text = cls._parse_text(file_path)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")
            
            # Split the extracted text into chunks.
            chunks = cls._split_text(text)
            
            log_info(f"Document parsing completed: {file_path}, {len(chunks)} chunks created")
            return chunks
            
        except Exception as e:
            log_error(f"Document parsing failed: {file_path}, error: {str(e)}")
            raise
    
    @classmethod
    def _parse_pdf(cls, file_path: str) -> str:
        """Parse a PDF file."""
        text_parts = []
        
        with open(file_path, 'rb') as file:
            reader = PdfReader(file)
            for page_num, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
        
        return '\n'.join(text_parts)
    
    @classmethod
    def _parse_docx(cls, file_path: str) -> str:
        """Parse a DOCX file."""
        doc = DocxDocument(file_path)
        text_parts = []
        
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                text_parts.append(paragraph.text)
        
        return '\n'.join(text_parts)
    
    @classmethod
    def _parse_text(cls, file_path: str) -> str:
        """Parse a plain-text file (TXT or MD)."""
        encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as file:
                    return file.read()
            except UnicodeDecodeError:
                continue
        
        raise ValueError("Could not determine the file encoding")
    
    @classmethod
    def _split_text(cls, text: str) -> List[Dict[str, Any]]:
        """
        Split text into overlapping chunks.
        
        A simple sliding-window strategy is used and chunk boundaries are
        adjusted near sentence endings when possible.
        """
        if not text or not text.strip():
            return []
        
        # Normalize the input text before chunking.
        text = text.strip()
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(text):
            # Compute the tentative end position.
            end = start + cls.CHUNK_SIZE
            
            # If this is not the last chunk, try to split near a sentence boundary.
            if end < len(text):
                # Search for a sentence boundary near the current end position.
                boundary_chars = ['。', '！', '？', '.', '!', '?', '\n']
                best_end = end
                
                # Scan forward for the nearest sentence boundary, up to 50 characters.
                for i in range(min(50, len(text) - end)):
                    if text[end + i] in boundary_chars:
                        best_end = end + i + 1
                        break
                
                end = best_end
            else:
                end = len(text)
            
            # Extract the current chunk.
            chunk_text = text[start:end].strip()
            
            if chunk_text:
                chunks.append({
                    'content': chunk_text,
                    'metadata': {
                        'chunk_index': chunk_index,
                        'start_char': start,
                        'end_char': end
                    }
                })
                chunk_index += 1
            
            # Advance the start position while keeping the configured overlap.
            start = end - cls.CHUNK_OVERLAP if end < len(text) else end
        
        return chunks
