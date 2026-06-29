"""
Custom exceptions for Manufacturing RAG Chatbot
"""


class ChatbotException(Exception):
    """Base exception for chatbot"""

    pass


class PDFProcessingError(ChatbotException):
    """Exception raised during PDF processing"""

    pass


class EmbeddingError(ChatbotException):
    """Exception raised during embedding generation"""

    pass


class VectorStoreError(ChatbotException):
    """Exception raised during vector store operations"""

    pass


class RetrievalError(ChatbotException):
    """Exception raised during document retrieval"""

    pass


class LLMError(ChatbotException):
    """Exception raised during LLM operations"""

    pass


class ValidationError(ChatbotException):
    """Exception raised during validation"""

    pass


class FileUploadError(ChatbotException):
    """Exception raised during file upload"""

    pass


class NotFoundError(ChatbotException):
    """Exception raised when resource not found"""

    pass
